#!/usr/bin/env python3
"""Put the Relax source for this release where the build reads it.

The checkout is the pinned upstream commit and nothing before it, and is left
alone when it is already at that commit so that a rebuild does not refetch it.
This is also where the date half of `pkgver` is checked, because the commit's
date is not known until the commit has been fetched.
"""

from __future__ import annotations

import shutil
import sys

from lib import layout, release, upstream
from lib.console import say
from lib.gitcmd import GitError
from lib.run import CommandError


def main() -> int:
    plan = layout.read()
    commit = plan.upstream_commit
    source = plan.source

    at_commit = ""
    if (source / ".git").exists():
        try:
            at_commit = upstream.head_commit(source)
        except GitError:
            at_commit = ""

    if at_commit == commit:
        say(f"fetch-source: {source} is already at {commit}")
    else:
        shutil.rmtree(source, ignore_errors=True)
        upstream.fetch_commit(plan.relax_repo, commit, source, with_files=True)

    expected = release.pkgver_of(commit, upstream.committed_at(source))
    if expected != plan.release.pkgver:
        raise CommandError(
            f"{commit} makes the pkgver {expected}, but pkgver says {plan.release.pkgver}; "
            f"`just bump {commit}` writes the right one"
        )
    say(f"fetch-source: {plan.release.pkgver} is commit {commit}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (CommandError, GitError) as error:
        say(f"fetch-source: {error}")
        sys.exit(1)
