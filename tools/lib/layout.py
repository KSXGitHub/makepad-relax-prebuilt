"""Where the build puts things, and which release it is building.

The build directory is an input to the build rather than scratch space, because
a compiler writes the paths it was given into what it produces. `--remap-path-prefix`
rewrites the paths rustc records for its own use, but not the value of
`env!("CARGO_MANIFEST_DIR")`, and Relax compiles that in as the last place it
looks for its `std` sources. Building elsewhere therefore produces different
checksums, which is why `build_root` has a fixed default rather than a temporary
directory.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from . import release
from .gitcmd import git_output

# Not a temporary directory despite living under /var/tmp: the path is written
# into the binary, so it is fixed on purpose and shared between runs.
BUILD_ROOT_DEFAULT = Path("/var/tmp/makepad-relax-prebuilt")  # noqa: S108
RELAX_REPO_DEFAULT = "https://github.com/makepad/relax"


@dataclass(frozen=True)
class Layout:
    repo: Path
    """The checkout this build is driven from."""

    release: release.Release
    """What `pkgver` and `pkgrel` say."""

    upstream_commit: str
    """The full id of the Relax commit `upstream-commit` pins."""

    build_root: Path
    """Holds the Relax checkout, the cargo target directory and the smoke test's packages."""

    relax_repo: str
    """Where the Relax source is fetched from."""

    @property
    def version_root(self) -> Path:
        """Named after `pkgver` alone, so every build revision of one commit builds at one path."""
        return self.build_root / f"v{self.release.pkgver}"

    @property
    def source(self) -> Path:
        """The Relax checkout, at the commit this release is built from."""
        return self.version_root / "src"

    @property
    def cargo_target(self) -> Path:
        return self.version_root / "target"

    @property
    def stage(self) -> Path:
        """Where the build assembles its tree before packaging."""
        return self.repo / "build"

    @property
    def relax_stage(self) -> Path:
        return self.stage / "relax"

    @property
    def dist(self) -> Path:
        """What gets uploaded."""
        return self.repo / "dist"

    def source_date_epoch(self) -> int:
        """The upstream commit's committer date, which every mtime in every asset gets.

        It depends on the upstream commit alone, so it does not move between
        build revisions of one commit.
        """
        return int(git_output(["log", "-1", "--format=%ct"], cwd=self.source).strip())


def repository_root() -> Path:
    """The checkout this module lives in, found by climbing out of `tools/lib`.

    The climb is checked rather than trusted: moving this module without
    changing the count would otherwise read `pkgver` from the wrong directory,
    or from none, and the failure would arrive somewhere else.
    """
    root = Path(__file__).resolve().parents[2]
    if not (root / release.PKGVER_FILE).is_file():
        raise release.ReleaseError(
            f"{root} holds no {release.PKGVER_FILE}; this module has moved and the climb out of it has not"
        )
    return root


def read(repo: Path | None = None) -> Layout:
    root = repository_root() if repo is None else repo
    identity = release.read_release(root)
    configured_root = os.environ.get("BUILD_ROOT")
    return Layout(
        repo=root,
        release=identity,
        upstream_commit=release.read_upstream_commit(root, identity),
        build_root=Path(configured_root) if configured_root else BUILD_ROOT_DEFAULT,
        relax_repo=os.environ.get("RELAX_REPO") or RELAX_REPO_DEFAULT,
    )
