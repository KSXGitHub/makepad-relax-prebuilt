"""Rendering the body of a GitHub release from the metadata the build wrote.

These are not release notes and do not try to be. Nothing here narrates a
change: what changed upstream belongs to Relax and is reached through the commit
this body links, and what changed between two build revisions of one commit is
in this repository's commit log. What a consumer cannot get anywhere else is an
inventory, and that is what this renders: every asset, what the binary needs
from the machine, how to install it, what the build read, and how to check what
was downloaded.

The asset table is the one `tools/lib/manifest.py` holds, so it is generated
rather than kept in step by hand.
"""

from __future__ import annotations

from typing import Any

from . import manifest

RELAX_REPOSITORY = "https://github.com/makepad/relax"


def human_size(size: int) -> str:
    """A size a reader can compare at a glance, in the unit that suits it."""
    return f"{size / 1e6:.1f} MB" if size >= 1_000_000 else f"{size / 1e3:.0f} kB"


def paragraph(*sentences: str) -> str:
    """One paragraph of the body, out of the fragments it is wrapped into here.

    GitHub renders a release body the way it renders a comment, where a newline
    inside a paragraph is a hard line break and reaches the page as a `<br>`. A
    paragraph therefore has to arrive as a single line, and joining the
    fragments is what lets the source stay wrapped while the output is not.
    """
    return " ".join(sentences)


def render(metadata: dict[str, Any]) -> str:
    """The markdown body of one release.

    Each element of `lines` is one line of the output, so prose goes through
    `paragraph` and a bare string is something that has to stand on a line of
    its own: a heading, a table row, a bullet, a fence or a blank.
    """
    commit = metadata["relax_commit"]
    tag = metadata["tag"]
    first_asset = metadata["assets"][0]
    libraries = ", ".join(f"`{library}`" for library in metadata["libraries"])
    lines = [
        paragraph(
            f"Built from Relax commit [`{commit}`]({RELAX_REPOSITORY}/commit/{commit}).",
            f"`pkgver` {metadata['pkgver']}, `pkgrel` {metadata['pkgrel']}.",
        ),
        "",
        "| asset | size | holds |",
        "| --- | --- | --- |",
    ]
    for asset in metadata["assets"]:
        lines.append(f"| `{asset['file']}` | {human_size(asset['size'])} | {asset['summary']} |")
    lines += [
        "",
        paragraph(
            f"The binary runs on `{metadata['target']}` with glibc {metadata['glibc']} or newer,",
            f"and loads {libraries}.",
            "Relax reads its `std` sources at run time from the directory the archive",
            "unpacks them into, so keep the unpacked tree together and run the `relax`",
            "inside it, through `bin/relax` or a link to that.",
        ),
        "",
        "## Installing",
        "",
        "```bash",
        f"curl -fsSLO https://github.com/{metadata['repository']}/releases/download/{tag}/install.py",
        "python3 install.py",
        'export PATH="$HOME/.local/share/makepad-relax/bin:$PATH"',
        "```",
        "",
        paragraph(
            f"The `install.py` uploaded here installs `{tag}`.",
            "Passing `--release latest` asks for the newest release instead,",
            "and `--home` installs somewhere other than `~/.local/share/makepad-relax`.",
            "Each release goes into a directory of its own there, named after its tag,",
            "and `bin/relax` is repointed at the release installed last.",
        ),
        "",
        paragraph("Unpacking an archive by hand works too, into any directory:"),
        "",
        "```bash",
        f"mkdir -p relax-{tag}",
        f"tar -xzf {first_asset['file']} -C relax-{tag}",
        f"relax-{tag}/bin/relax --version",
        "```",
        "",
        "## Build inputs",
        "",
        f"- Relax commit: `{commit}`",
        f"- Rust toolchain: `{metadata['rust_channel']}`",
        f"- Target: `{metadata['target']}`",
        f"- `SOURCE_DATE_EPOCH`: `{metadata['source_date_epoch']}`",
        "",
        paragraph(
            f"`{manifest.CHECKSUMS}` holds the checksum of every archive and of",
            f"`{manifest.INSTALLER}`, in the format `sha256sum --check` reads.",
            f"`{manifest.RELEASE_METADATA}` describes the same archives, and is what",
            f"`{manifest.INSTALLER}` reads to find them.",
        ),
        "",
        paragraph(
            "Every uploaded file also has a GitHub build provenance attestation. It records",
            "the workflow run that produced the file, and is bound to the file's digest",
            "rather than its name, so a renamed download still verifies:",
        ),
        "",
        "```bash",
        f"gh attestation verify <file> --repo {metadata['repository']}",
        "```",
    ]
    return "\n".join(lines) + "\n"
