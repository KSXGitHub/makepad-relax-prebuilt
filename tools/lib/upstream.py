"""Reaching the Relax repository: resolving a branch to a commit, and fetching one commit.

Upstream has no tags, so a release is pinned to a commit id. Both the build and
`just bump` reach that commit by fetching it by id, which GitHub serves for any
commit reachable from a branch.
"""

from __future__ import annotations

from pathlib import Path

from .gitcmd import GitError, git_output
from .release import COMMIT_PATTERN
from .run import run
from .take import take_literal, take_while

HEX = frozenset("0123456789abcdef")
BRANCH_PREFIX = "refs/heads/"


class UpstreamError(Exception):
    """A branch upstream does not have, or a commit it does not serve."""


def commit_named(listing: str, ref: str) -> str | None:
    """The commit `git ls-remote` lists for exactly `ref`, or nothing.

    Each line of the listing reads `<commit id><tab><ref>`, and a ref is a
    match only when it is the whole of the rest of the line.
    """
    for line in listing.splitlines():
        digest = take_while(line, HEX)
        if digest is None or not COMMIT_PATTERN.fullmatch(digest[0]):
            continue
        separated = take_literal(digest[1], "\t")
        if separated is not None and separated[1] == ref:
            return digest[0]
    return None


def resolve(repository: str, ref: str) -> str:
    """The commit `ref` names upstream: a full commit id as it stands, else the tip of that branch."""
    if COMMIT_PATTERN.fullmatch(ref):
        return ref
    branch = f"{BRANCH_PREFIX}{ref}"
    try:
        listing = git_output(["ls-remote", repository, branch])
    except GitError as error:
        raise UpstreamError(str(error)) from error
    commit = commit_named(listing, branch)
    if commit is None:
        raise UpstreamError(f"{repository} has no branch {ref!r}, and {ref!r} is not a full commit id")
    return commit


def fetch_commit(repository: str, commit: str, directory: Path, *, with_files: bool) -> None:
    """Fetch one commit into a new repository at `directory`, and nothing before it.

    `with_files` decides whether the commit's tree comes too. Without it the
    fetch is a few hundred kilobytes, which is all reading the commit's date
    needs. With it the commit is checked out, which is what a build needs.
    """
    directory.mkdir(parents=True, exist_ok=True)
    run(["git", "init", "--quiet", directory])
    run(["git", "-C", directory, "remote", "add", "origin", repository])
    fetch: list[str | Path] = ["git", "-C", directory, "fetch", "--quiet", "--depth", "1", "--no-tags"]
    if not with_files:
        fetch.append("--filter=tree:0")
    run([*fetch, "origin", commit])
    if with_files:
        run(
            ["git", "-C", directory, "-c", "advice.detachedHead=false", "checkout", "--quiet", "--detach", "FETCH_HEAD"]
        )


def head_commit(directory: Path) -> str:
    return git_output(["rev-parse", "HEAD"], cwd=directory).strip()


def committed_at(directory: Path, revision: str = "HEAD") -> int:
    """The committer timestamp of `revision`, in seconds since the epoch."""
    return int(git_output(["log", "-1", "--format=%ct", revision], cwd=directory).strip())
