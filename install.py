#!/usr/bin/env python3
"""Install a prebuilt Relax from a release of this repository.

Every release unpacks into a directory of its own, named after its tag, inside
one installation directory, and each program it ships is linked into that
directory's `bin`. Installing a newer release therefore repoints the links and
leaves the files an older `relax` may still be reading alone. The release
describes itself in `release.json`: this script reads which assets exist, which
programs each one holds and what each one's checksum is, and hardcodes none of
it.

    install.py --list
    install.py
    install.py --release latest
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, TypeVar

DEFAULT_REPOSITORY = "KSXGitHub/makepad-relax-prebuilt"
RELEASE_METADATA = "release.json"
INSTALLATION_NAME = "makepad-relax"

RELEASE_DIRECTORY = "release-directory"

LATEST = "latest"

MACHINE_ALIASES = {"amd64": "x86_64", "arm64": "aarch64"}
"""What `platform.machine()` reports on some systems, against the name a target triple uses."""

PINNED_RELEASE: str | None = None
"""The release to install when `--release` is not given, or `None` for the newest.

An `install.py` downloaded from a release carries that release's tag here, so
it installs the release it came from rather than whatever is newest. Passing
`--release latest` asks for the newest either way.
"""


def say(message: str = "") -> None:
    """Tell the person something.

    Narration goes to stderr so that a caller redirecting stdout catches only
    what it asked for. `--list` is the exception: its listing is the answer to
    the question, so it goes to stdout.
    """
    sys.stderr.write(f"{message}\n")
    sys.stderr.flush()


class InstallError(Exception):
    """Something the caller has to fix: a release for another machine, a bad checksum, a read-only directory."""


@dataclass(frozen=True)
class AssetDescription:
    name: str
    file: str
    prefix: str
    summary: str
    programs: tuple[str, ...]
    sha256: str
    size: int


@dataclass(frozen=True)
class ReleaseDescription:
    tag: str
    target: str
    relax_commit: str
    glibc: str
    libraries: tuple[str, ...]
    assets: tuple[AssetDescription, ...]


FieldType = TypeVar("FieldType")


def _field(source: dict[str, Any], key: str, kind: type[FieldType]) -> FieldType:
    if key not in source:
        raise InstallError(f"{RELEASE_METADATA} has no {key!r}")
    value = source[key]
    if not isinstance(value, kind):
        raise InstallError(f"{RELEASE_METADATA} field {key!r} should be {kind.__name__}")
    return value


def _strings(source: dict[str, Any], key: str) -> tuple[str, ...]:
    listed = _field(source, key, list)
    if not all(isinstance(entry, str) for entry in listed):
        raise InstallError(f"{RELEASE_METADATA} field {key!r} should be a list of strings")
    return tuple(listed)


def parse_release(text: str) -> ReleaseDescription:
    document = json.loads(text)
    if not isinstance(document, dict):
        raise InstallError(f"{RELEASE_METADATA} is not an object")
    raw_assets = _field(document, "assets", list)
    if not all(isinstance(entry, dict) for entry in raw_assets):
        raise InstallError(f"{RELEASE_METADATA} field 'assets' should be a list of objects")
    assets = tuple(
        AssetDescription(
            name=_field(entry, "name", str),
            file=_field(entry, "file", str),
            prefix=_field(entry, "prefix", str),
            summary=_field(entry, "summary", str),
            programs=_strings(entry, "programs"),
            sha256=_field(entry, "sha256", str),
            size=_field(entry, "size", int),
        )
        for entry in raw_assets
    )
    return ReleaseDescription(
        tag=_field(document, "tag", str),
        target=_field(document, "target", str),
        relax_commit=_field(document, "relax_commit", str),
        glibc=_field(document, "glibc", str),
        libraries=_strings(document, "libraries"),
        assets=assets,
    )


def installation_directory(override: Path | None) -> Path:
    """Where releases are installed: `--home`, else under the XDG data directory."""
    if override is not None:
        return override
    xdg = os.environ.get("XDG_DATA_HOME")
    # The XDG specification has a relative path in the variable ignored.
    if xdg and Path(xdg).is_absolute():
        return Path(xdg) / INSTALLATION_NAME
    return Path.home() / ".local" / "share" / INSTALLATION_NAME


def check_platform(target: str) -> None:
    """Refuse a release whose binaries this machine cannot run."""
    architecture, _, rest = target.partition("-")
    machine = platform.machine().lower()
    machine = MACHINE_ALIASES.get(machine, machine)
    system = "linux" if "-linux-" in f"-{rest}-" else None
    if machine != architecture or sys.platform != system:
        raise InstallError(
            f"this release is built for {target}, which does not run on {sys.platform} {platform.machine()}"
        )


def fetch(url: str) -> bytes:
    try:
        with urllib.request.urlopen(url) as response:
            body: bytes = response.read()
            return body
    except urllib.error.HTTPError as error:
        raise InstallError(f"{url} answered {error.code} {error.reason}") from error
    except urllib.error.URLError as error:
        raise InstallError(f"{url} could not be reached: {error.reason}") from error


def latest_tag(repository: str) -> str:
    document = json.loads(fetch(f"https://api.github.com/repos/{repository}/releases/latest"))
    if not isinstance(document, dict):
        raise InstallError("the GitHub release API returned something unexpected")
    return _field(document, "tag_name", str)


class Source:
    """Where the release's files are read from."""

    def __init__(self, repository: str, tag: str | None, directory: Path | None) -> None:
        self.directory = directory
        self.repository = repository
        if directory is not None:
            self.tag = tag or ""
        else:
            self.tag = tag or latest_tag(repository)

    def read_bytes(self, name: str) -> bytes:
        """The content of the named release file."""
        if self.directory is None:
            return fetch(f"https://github.com/{self.repository}/releases/download/{self.tag}/{name}")
        local = self.directory / name
        if not local.is_file():
            raise InstallError(f"{local} does not exist")
        return local.read_bytes()

    def copy_to(self, name: str, destination: Path) -> Path:
        """Put the named release file at `destination` and return it."""
        destination.write_bytes(self.read_bytes(name))
        return destination


def human_size(size: int) -> str:
    """A size a reader can compare at a glance, in the unit that suits it."""
    return f"{size / 1e6:.1f} MB" if size >= 1_000_000 else f"{size / 1e3:.0f} kB"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _inside(path: str, prefix: Path) -> bool:
    return os.path.normpath(path).startswith(str(prefix) + os.sep)


def safe_members(archive: tarfile.TarFile, prefix: Path) -> list[tarfile.TarInfo]:
    """Every member of the archive, once each one is known to stay under `prefix`.

    An archive from a release of this repository holds only regular files,
    directories and relative symlinks that point inside it, so anything else is
    a reason to stop rather than something to skip quietly.
    """
    members: list[tarfile.TarInfo] = []
    for member in archive.getmembers():
        if not (member.isfile() or member.isdir() or member.issym()):
            raise InstallError(f"{member.name} is neither a file, a directory nor a symlink")
        if not _inside(str(prefix / member.name), prefix):
            raise InstallError(f"{member.name} would be written outside {prefix}")
        if member.issym():
            if os.path.isabs(member.linkname):
                raise InstallError(f"{member.name} points at the absolute path {member.linkname}")
            if not _inside(str(prefix / PurePosixPath(member.name).parent / member.linkname), prefix):
                raise InstallError(f"{member.name} points outside {prefix}")
        members.append(member)
    return members


def install_asset(asset: AssetDescription, source: Source, prefix: Path) -> None:
    """Check one asset against its recorded checksum and unpack it at `prefix`."""
    say(f"  {asset.name}: {human_size(asset.size)}")
    with tempfile.TemporaryDirectory() as scratch:
        archive_path = source.copy_to(asset.file, Path(scratch) / asset.file)
        actual = sha256_of(archive_path)
        if actual != asset.sha256:
            raise InstallError(f"{asset.file} hashes to {actual}, not the {asset.sha256} the release records")
        prefix.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive_path, "r:gz") as archive:
            # `safe_members` reports a bad member by name; `filter="data"`
            # is the interpreter's own guard behind it.
            archive.extractall(prefix, members=safe_members(archive, prefix.resolve()), filter="data")


def install_release(description: ReleaseDescription, source: Source, home: Path) -> Path:
    """Unpack every asset into the release's own directory, and return that directory.

    The assets are unpacked into a directory beside it and renamed into place,
    so the release's directory exists only once everything in it does, and an
    interrupted run leaves nothing that a later one would take for installed.
    """
    destination = home / description.tag
    if destination.is_dir():
        say(f"  {description.tag} is already in {home}")
        return destination
    partial = home / f".{description.tag}.partial"
    shutil.rmtree(partial, ignore_errors=True)
    for asset in description.assets:
        if asset.prefix != RELEASE_DIRECTORY:
            raise InstallError(f"{asset.name} unpacks at the unknown prefix {asset.prefix!r}")
        install_asset(asset, source, partial)
    partial.rename(destination)
    return destination


def link_program(home: Path, tag: str, program: str) -> Path:
    """Point `<home>/bin/<name>` at one program of the release in `<home>/<tag>`.

    The link is relative, so the installation directory can be moved as a
    whole. It is written beside its final name and renamed over it, so a
    `relax` starting at that moment finds either the old link or the new one.
    """
    if not (home / tag / program).exists():
        raise InstallError(f"{tag} lists the program {program}, which it does not hold")
    name = PurePosixPath(program).name
    link = home / "bin" / name
    link.parent.mkdir(parents=True, exist_ok=True)
    staged = link.with_name(f".{name}.{os.getpid()}")
    staged.unlink(missing_ok=True)
    staged.symlink_to(Path("..") / tag / program)
    os.replace(staged, link)
    say(f"  linked {link} -> {os.readlink(link)}")
    return link


def other_releases(home: Path, tag: str) -> list[str]:
    """The release directories in `home` besides `tag`'s, which an earlier install left."""
    return sorted(
        entry.name
        for entry in home.iterdir()
        if entry.is_dir() and entry.name not in {tag, "bin"} and not entry.name.startswith(".")
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", action="store_true", help="print what the release holds and stop")
    parser.add_argument(
        "--release",
        default=PINNED_RELEASE,
        metavar="TAG",
        help=f"which release to install, or {LATEST} for the newest (default: {PINNED_RELEASE or LATEST})",
    )
    parser.add_argument("--repository", default=DEFAULT_REPOSITORY, help="owner/name to download from")
    parser.add_argument(
        "--from-dir",
        type=Path,
        default=None,
        metavar="DIR",
        help="read the release from a directory instead of downloading it",
    )
    parser.add_argument(
        "--home",
        type=Path,
        default=None,
        metavar="DIR",
        help=f"the installation directory (default: $XDG_DATA_HOME/{INSTALLATION_NAME}, "
        f"else ~/.local/share/{INSTALLATION_NAME})",
    )
    parser.add_argument("--dry-run", action="store_true", help="say what would be installed and stop")
    arguments = parser.parse_args(argv)

    wanted_tag = None if arguments.release == LATEST else arguments.release
    source = Source(arguments.repository, wanted_tag, arguments.from_dir)
    description = parse_release(source.read_bytes(RELEASE_METADATA).decode("utf-8"))

    if arguments.list:
        sys.stdout.write(f"{description.tag} for {description.target}, built from Relax {description.relax_commit}\n")
        sys.stdout.write(f"  needs glibc {description.glibc} or newer and {', '.join(description.libraries)}\n")
        for asset in description.assets:
            sys.stdout.write(f"  {asset.name:<16} {human_size(asset.size):>9}  {asset.summary}\n")
        return 0

    check_platform(description.target)
    home = installation_directory(arguments.home).absolute()
    say(f"installing {description.tag} for {description.target} into {home / description.tag}")
    if arguments.dry_run:
        for asset in description.assets:
            say(f"  {asset.name}: {human_size(asset.size)}")
        return 0

    install_release(description, source, home)
    for asset in description.assets:
        for program in asset.programs:
            link_program(home, description.tag, program)

    say()
    older = other_releases(home, description.tag)
    if older:
        say(f"{home} also holds {', '.join(older)}; delete each once nothing runs it")
    say(f"put {home / 'bin'} on PATH, then `relax --help`")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except InstallError as error:
        say(f"install: {error}")
        sys.exit(1)
