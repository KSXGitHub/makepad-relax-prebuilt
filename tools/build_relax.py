#!/usr/bin/env python3
"""Build the `relax` binary and assemble it with its `std` sources into the staging tree.

Everything that decides the bytes is pinned: the source is one upstream commit,
the toolchain is the channel `rust-toolchain.toml` names, and the lock file is
generated offline from path dependencies alone. The build runs in a fixed
directory with paths remapped and `SOURCE_DATE_EPOCH` set to the commit date,
so repeating it produces the same bytes.

The binary is shipped as cargo's release profile leaves it, symbol table
included, because Relax reads its own symbols at run time.
"""

from __future__ import annotations

import shutil
import sys

from lib import layout, manifest, rust_build, rust_toolchain
from lib.console import say
from lib.gitcmd import GitError
from lib.run import CommandError, require, run

LOCK_FILE = "Cargo.lock"

LICENSES = ("LICENSE", "NOTICE")
"""Copied to the staging root. `NOTICE` names what Relax ported from rustc and
its standard library, and the licences of those ports."""


def lock(plan: layout.Layout, channel: str) -> None:
    """Write the lock file upstream does not commit, and refuse one that reaches outside the source tree."""
    run(["cargo", f"+{channel}", "generate-lockfile", "--offline"], cwd=plan.source)
    external = rust_build.external_packages((plan.source / LOCK_FILE).read_text(encoding="utf-8"))
    if external:
        listed = "\n    ".join(external)
        raise CommandError(
            f"{LOCK_FILE} resolves packages from outside the source tree, so it would "
            f"depend on the day it was generated:\n    {listed}"
        )


def build(plan: layout.Layout, target: str) -> None:
    source = plan.source
    if not (source / ".git").is_dir():
        raise CommandError(f"no checkout at {source}; fetch the source first")

    require("rustup", "install it from https://rustup.rs")
    toolchain = rust_toolchain.read(plan.repo)
    components = [flag for component in toolchain.components for flag in ("-c", component)]
    run(["rustup", "toolchain", "install", toolchain.channel, "--profile", "minimal", "--no-self-update", *components])
    run(["rustup", "target", "add", "--toolchain", toolchain.channel, target])

    lock(plan, toolchain.channel)
    environment = {
        "SOURCE_DATE_EPOCH": str(plan.source_date_epoch()),
        "CARGO_INCREMENTAL": "0",
        "CARGO_TARGET_DIR": str(plan.cargo_target),
        "RUSTFLAGS": rust_build.remap_flags(source),
    }
    run(
        [
            "cargo",
            f"+{toolchain.channel}",
            "build",
            "--release",
            "--frozen",
            "--target",
            target,
            "--package",
            rust_build.PACKAGE,
            "--bin",
            rust_build.BINARY,
        ],
        cwd=source,
        extra_env=environment,
    )
    assemble(plan, target)


def assemble(plan: layout.Layout, target: str) -> None:
    out = plan.relax_stage
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)

    staged = plan.stage / manifest.RELAX_STAGED
    shutil.copyfile(plan.cargo_target / target / "release" / rust_build.BINARY, staged)
    staged.chmod(0o755)
    shutil.copytree(plan.source / manifest.STD_DIRECTORY, out / "std", symlinks=True)
    for name in LICENSES:
        shutil.copyfile(plan.source / name, out / name)

    say(f"build-relax: assembled {out} for {target} from {plan.upstream_commit}")


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) > 1:
        say("usage: build_relax.py [target-triple]")
        return 2
    plan = layout.read()
    build(plan, arguments[0] if arguments and arguments[0] else rust_build.host_triple())
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (CommandError, GitError, rust_toolchain.ToolchainError, rust_build.LockError) as error:
        say(f"build-relax: {error}")
        sys.exit(1)
