#!/usr/bin/env python3
"""Pin another upstream commit: write `upstream-commit`, and the `pkgver` that names it.

Both halves of `pkgver` are facts about the commit, its date and its id, so they
are read off the commit rather than typed. `pkgrel` restarts at `0` when the
commit changes and is left alone when it does not.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

from lib import layout, release, upstream
from lib.console import say
from lib.gitcmd import GitError
from lib.run import CommandError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ref", nargs="?", default="main", help="an upstream branch, or a full commit id")
    arguments = parser.parse_args(argv)

    root = layout.repository_root()
    repository = os.environ.get("RELAX_REPO") or layout.RELAX_REPO_DEFAULT
    commit = upstream.resolve(repository, arguments.ref)
    with tempfile.TemporaryDirectory() as scratch:
        upstream.fetch_commit(repository, commit, Path(scratch), with_files=False)
        pkgver = release.pkgver_of(commit, upstream.committed_at(Path(scratch), "FETCH_HEAD"))

    try:
        unchanged = release.read_file(root, release.UPSTREAM_COMMIT_FILE) == commit
        pkgrel = release.read_file(root, release.PKGREL_FILE) if unchanged else "0"
    except release.ReleaseError:
        pkgrel = "0"
    identity = release.validate(pkgver, pkgrel)

    for name, content in (
        (release.UPSTREAM_COMMIT_FILE, commit),
        (release.PKGVER_FILE, identity.pkgver),
        (release.PKGREL_FILE, identity.pkgrel),
    ):
        (root / name).write_text(f"{content}\n", encoding="utf-8")
    origin = "" if arguments.ref == commit else f", the tip of {arguments.ref},"
    say(f"bump: pinned {commit}{origin} so the release is {identity.tag}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (CommandError, GitError, upstream.UpstreamError, release.ReleaseError) as error:
        say(f"bump: {error}")
        sys.exit(1)
