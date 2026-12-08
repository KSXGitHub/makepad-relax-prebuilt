"""The release identifier: the `pkgver`, `pkgrel` and `upstream-commit` files, and the tag they form.

Relax publishes no versions: upstream has no tags, and every crate in it says
`0.1.0`. A release here is therefore built from one upstream commit, pinned in
full by `upstream-commit`, and `pkgver` names that commit in a form that sorts
by date: the commit's committer date in UTC, a dot, and the first seven hex
digits of its id. `pkgrel` is the build revision, so that a packaging fix can be
shipped for a commit that has already been released. The tag
`20261202.dec2c5b-1` is the second build of commit `dec2c5b`, committed on
2 December 2026.

Both halves of `pkgver` are facts about the commit. The commit id half is
checked here against `upstream-commit`, and the date half is checked when the
source is fetched, which is the first point at which the commit itself is at
hand.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

PKGVER_FILE = "pkgver"
PKGREL_FILE = "pkgrel"
UPSTREAM_COMMIT_FILE = "upstream-commit"

DATE_FORMAT = "%Y%m%d"
SHORT_COMMIT_LENGTH = 7

# A pkgver holds no hyphen, which keeps the one in a tag unambiguous: everything
# before the last one is the pkgver. The date is checked again as a calendar
# date in `validate`, which an anchored pattern cannot do.
PKGVER_PATTERN = re.compile(r"\A(?P<date>[0-9]{8})\.(?P<commit>[0-9a-f]{7})\Z")
PKGREL_PATTERN = re.compile(r"\A(0|[1-9][0-9]*)\Z")
COMMIT_PATTERN = re.compile(r"\A[0-9a-f]{40}\Z")


class ReleaseError(Exception):
    """A `pkgver` / `pkgrel` pair, a commit id, or a tag, that does not hold the required shape."""


@dataclass(frozen=True)
class Release:
    """The pair that identifies one release."""

    pkgver: str
    pkgrel: str

    @property
    def tag(self) -> str:
        """The git tag, the release name, and the version part of every asset name."""
        return f"{self.pkgver}-{self.pkgrel}"

    @property
    def short_commit(self) -> str:
        """The abbreviated id of the upstream commit, as `pkgver` spells it."""
        return self.pkgver.rpartition(".")[2]


def validate(pkgver: str, pkgrel: str) -> Release:
    """Check the two fields and pair them up."""
    matched = PKGVER_PATTERN.fullmatch(pkgver)
    if matched is None:
        raise ReleaseError(f"pkgver must be <YYYYMMDD>.<7 hex digits>; got {pkgver!r}")
    try:
        datetime.strptime(matched["date"], DATE_FORMAT)
    except ValueError as error:
        raise ReleaseError(f"pkgver must begin with a calendar date; got {pkgver!r}") from error
    if not PKGREL_PATTERN.fullmatch(pkgrel):
        raise ReleaseError(f"pkgrel must be a non-negative integer without leading zeroes; got {pkgrel!r}")
    return Release(pkgver=pkgver, pkgrel=pkgrel)


def validate_commit(commit: str, identity: Release) -> str:
    """Check that `commit` is a full commit id and the one `pkgver` abbreviates."""
    if not COMMIT_PATTERN.fullmatch(commit):
        raise ReleaseError(f"{UPSTREAM_COMMIT_FILE} must hold a full 40-digit lowercase commit id; got {commit!r}")
    if not commit.startswith(identity.short_commit):
        raise ReleaseError(
            f"pkgver {identity.pkgver} names commit {identity.short_commit}, but {UPSTREAM_COMMIT_FILE} holds {commit}"
        )
    return commit


def pkgver_of(commit: str, committed_at: int) -> str:
    """The pkgver of an upstream commit, from its id and its committer timestamp."""
    date = datetime.fromtimestamp(committed_at, tz=UTC).strftime(DATE_FORMAT)
    return f"{date}.{commit[:SHORT_COMMIT_LENGTH]}"


def read_file(root: Path, name: str) -> str:
    try:
        text = (root / name).read_text(encoding="utf-8")
    except OSError as error:
        raise ReleaseError(f"cannot read {name}: {error}") from error
    stripped = text.strip()
    if text != stripped + "\n" or "\n" in stripped:
        raise ReleaseError(f"{name} must hold one line and end with a newline")
    return stripped


def read_release(root: Path) -> Release:
    """Read `pkgver` and `pkgrel` from a checkout."""
    return validate(read_file(root, PKGVER_FILE), read_file(root, PKGREL_FILE))


def read_upstream_commit(root: Path, identity: Release) -> str:
    """Read `upstream-commit` from a checkout, and check `pkgver` abbreviates it."""
    return validate_commit(read_file(root, UPSTREAM_COMMIT_FILE), identity)


def parse_tag(tag: str) -> Release:
    """Split a tag into the pair that produced it."""
    pkgver, separator, pkgrel = tag.rpartition("-")
    if not separator:
        raise ReleaseError(f"a release tag is <pkgver>-<pkgrel>; got {tag!r}")
    return validate(pkgver, pkgrel)


def strip_ref_prefix(ref: str) -> str:
    """Reduce `refs/tags/20261202.dec2c5b-1` to `20261202.dec2c5b-1`, and leave a bare tag alone."""
    prefix = "refs/tags/"
    return ref[len(prefix) :] if ref.startswith(prefix) else ref
