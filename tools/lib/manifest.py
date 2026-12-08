"""Which built file goes into which release asset, and where that asset unpacks.

Each asset unpacks at a *prefix*, and every path inside it is already correct
relative to that prefix, so installing is an extraction and nothing more.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Prefix(Enum):
    """The directory an asset unpacks at."""

    RELEASE_DIRECTORY = "release-directory"
    """A directory named after the release's tag, which `install.py` makes
    inside the directory it installs into. Every release unpacks into one of its
    own, so installing a release never rewrites a file that a running `relax` of
    another release reads its `std` from."""


@dataclass(frozen=True)
class Member:
    """One file or directory copied out of the build tree into an asset.

    `source` is relative to the build directory, whose `relax/` subtree the
    build script assembles. `dest` is relative to the asset's prefix.
    """

    source: str
    dest: str


@dataclass(frozen=True)
class Link:
    """A relative symbolic link written into an asset.

    `dest` is relative to the asset's prefix, and `target` is what the link
    holds, relative to the directory `dest` sits in.
    """

    dest: str
    target: str


@dataclass(frozen=True)
class Asset:
    """One uploaded archive."""

    name: str
    prefix: Prefix
    summary: str
    members: tuple[Member | Link, ...]

    def file_name(self, tag: str, target: str) -> str:
        return f"{self.name}-{tag}-{target}.tar.gz"


RELAX_BINARY = "target/release/relax"
"""Where the executable sits in its asset. Relax looks for its `std` sources at
`STD_DIRECTORY` under the directory three levels above its own
executable, with symbolic links resolved, which is where `cargo build --release`
leaves the executable in an upstream checkout. Keeping that place puts the `std`
of the asset where the lookup finds it."""

STD_DIRECTORY = "libs/relax/compiler/std"
"""Where `std` sits, both in an upstream checkout and in the asset, because the
lookup `RELAX_BINARY` describes searches for this path."""

RELAX_STAGED = "relax/relax"
"""Where the build script leaves the executable, relative to the build directory."""

PROGRAM_DIRECTORY = "bin"
"""The directory of an asset that holds its programs. `release.json` lists every
entry in it, and `install.py` links each one into the `bin` of the directory it
installs into."""

ASSETS: tuple[Asset, ...] = (
    Asset(
        name="relax",
        prefix=Prefix.RELEASE_DIRECTORY,
        summary="The `relax` JIT, and the `std` sources it compiles every program against.",
        members=(
            Member(RELAX_STAGED, RELAX_BINARY),
            Member("relax/std", STD_DIRECTORY),
            Link(f"{PROGRAM_DIRECTORY}/relax", f"../{RELAX_BINARY}"),
            Member("relax/LICENSE", "share/licenses/relax/LICENSE"),
            Member("relax/NOTICE", "share/licenses/relax/NOTICE"),
        ),
    ),
)

RELEASE_METADATA = "release.json"
"""Names every asset of a release, its prefix and its checksum. Read by
`install.py`, which therefore hardcodes none of this."""

CHECKSUMS = "SHA256SUMS"
"""Every uploaded file's checksum, in the format `sha256sum --check` reads."""

INSTALLER = "install.py"
"""Uploaded beside the archives so that a release is enough on its own."""


def asset_by_name(name: str) -> Asset | None:
    for asset in ASSETS:
        if asset.name == name:
            return asset
    return None
