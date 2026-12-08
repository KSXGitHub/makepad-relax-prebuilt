#!/usr/bin/env python3
"""Install what is in dist/ into a scratch directory and run programs through it.

What this proves is that the installed `relax` runs, tests and checks a package
against the `std` it was shipped with, fetches a crates.io dependency on its own,
and needs neither the build tree nor a Rust toolchain to do it.

The binary compiles in the path of the checkout it was built from as the last
place to look for `std`, so while that checkout is in place, an installation that
lost its own `std` would still run. The checkout is moved aside for the whole
run, and the run ends by moving the installed `std` aside too and requiring
that `relax` then fails, which shows the `std` it had been reading was the
installed one.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from lib import layout, manifest
from lib.console import say
from lib.run import CommandError, run

TIMEOUT = 900
"""Seconds one `relax` command may take. A cold run of these packages takes a
few seconds, so this only ends a hang."""

WITHHELD = (
    "RELAX_STD",
    "RELAX_STD_AUTO",
    "RELAX_LOADER",
    "RELAX_HOME",
    "RELAX_OFFLINE",
    "CARGO_NET_OFFLINE",
    "CARGO_HOME",
    "RUSTUP_HOME",
    "RUSTUP_TOOLCHAIN",
)
"""Variables that would point `relax` at something other than the installation,
or keep it from fetching the dependency this run asks for."""

TOOLCHAIN_PROGRAMS = ("cargo", "rustc")
"""A directory holding one of these is left off `PATH`, so a run that reached for
a Rust toolchain fails rather than quietly using the one that built `relax`."""

HELLO_MANIFEST = """[package]
name = "hello"
version = "0.1.0"
edition = "2021"
"""

HELLO_MAIN = """use std::collections::BTreeMap;

fn tally(text: &str) -> BTreeMap<char, usize> {
    let mut counts = BTreeMap::new();
    for character in text.chars().filter(|character| character.is_alphabetic()) {
        *counts.entry(character).or_insert(0) += 1;
    }
    counts
}

fn main() {
    let counts = tally("hello relax");
    let rendered: Vec<String> = counts.iter().map(|(character, count)| format!("{character}{count}")).collect();
    println!("{}", rendered.join(" "));
}

#[cfg(test)]
mod tests {
    #[test]
    fn counts_each_letter() {
        assert_eq!(super::tally("aab").get(&'a'), Some(&2));
    }
}
"""

HELLO_OUTPUT = "a1 e2 h1 l3 o1 r1 x1\n"

DEPENDENT_MANIFEST = """[package]
name = "dependent"
version = "0.1.0"
edition = "2021"

[dependencies]
itoa = "=1.0.15"
"""

DEPENDENT_MAIN = """fn main() {
    let mut buffer = itoa::Buffer::new();
    println!("{}", buffer.format(1_234_567_u64));
}
"""

DEPENDENT_OUTPUT = "1234567\n"


def write_package(root: Path, name: str, cargo_toml: str, main: str) -> Path:
    package = root / name
    (package / "src").mkdir(parents=True)
    (package / "Cargo.toml").write_text(cargo_toml, encoding="utf-8")
    (package / "src" / "main.rs").write_text(main, encoding="utf-8")
    return package


def toolchain_free_path(installed: Path) -> str:
    kept = [
        entry
        for entry in os.environ.get("PATH", "").split(os.pathsep)
        if entry and not any((Path(entry) / program).exists() for program in TOOLCHAIN_PROGRAMS)
    ]
    return os.pathsep.join([str(installed), *kept])


def relax_environment(installed: Path, scratch: Path) -> dict[str, str]:
    environment = {name: value for name, value in os.environ.items() if name not in WITHHELD}
    environment["PATH"] = toolchain_free_path(installed)
    # A home of its own, so that neither a cargo registry nor a Relax store
    # left by another run can stand in for what this run has to fetch.
    environment["HOME"] = str(scratch / "user")
    # A failing run leaves a session log in the temporary directory, and the
    # run that moves `std` aside fails on purpose.
    environment["TMPDIR"] = str(scratch / "tmp")
    for directory in ("user", "tmp"):
        (scratch / directory).mkdir()
    return environment


def relax(arguments: list[str], *, cwd: Path, environment: Mapping[str, str]) -> subprocess.CompletedProcess[str]:
    """Run the installed `relax`, found on the `PATH` of `environment`, and capture what it prints."""
    say(f"+ relax {' '.join(arguments)}")
    program = shutil.which("relax", path=environment["PATH"])
    if program is None:
        raise CommandError("relax is not on the PATH the installation put it on")
    # Its narration goes to our stderr, which is where narration goes; its
    # standard output is what the program printed, and that is what is checked.
    return subprocess.run(
        [program, *arguments],
        cwd=cwd,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=sys.stderr,
        text=True,
        timeout=TIMEOUT,
    )


def expect_output(arguments: list[str], expected: str | None, *, cwd: Path, environment: Mapping[str, str]) -> None:
    result = relax(arguments, cwd=cwd, environment=environment)
    if result.returncode != 0:
        raise CommandError(f"relax {' '.join(arguments)} exited {result.returncode}")
    if expected is not None and result.stdout != expected:
        raise CommandError(f"relax {' '.join(arguments)} printed {result.stdout!r}, not {expected!r}")


@contextmanager
def moved_aside(path: Path) -> Iterator[None]:
    """Move `path` aside for the duration, and back afterwards.

    A run that was killed before it could move the path back leaves it aside,
    which the next run notices and undoes before it starts.
    """
    aside = path.with_name(f"{path.name}.moved-aside-by-smoke-test")
    if aside.exists():
        if path.exists():
            raise CommandError(f"both {path} and {aside} exist; remove the one that is not wanted")
        aside.rename(path)
        say(f"smoke-test: moved {path} back from where an interrupted run left it")
    if not path.exists():
        yield
        return
    path.rename(aside)
    try:
        yield
    finally:
        aside.rename(path)


def check(plan: layout.Layout, work: Path) -> None:
    home = work / "installation"
    # dist/ holds the installer a release uploads, which differs from the
    # checkout's copy in the release it installs by default. Running that one
    # means the file a consumer downloads is the file this check exercises.
    installer = plan.dist / manifest.INSTALLER
    run([sys.executable, installer, "--from-dir", plan.dist, "--home", home])

    environment = relax_environment(home / "bin", work)
    packages = work / "packages"

    with moved_aside(plan.source):
        version = relax(["--version"], cwd=work, environment=environment)
        if version.returncode != 0 or not version.stdout.startswith("relax "):
            raise CommandError(f"relax --version exited {version.returncode} and printed {version.stdout!r}")

        hello = write_package(packages, "hello", HELLO_MANIFEST, HELLO_MAIN)
        expect_output(["run", "--quiet", "--unattended", "hello"], HELLO_OUTPUT, cwd=hello, environment=environment)
        expect_output(["test", "hello"], None, cwd=hello, environment=environment)
        expect_output(["check", "hello"], None, cwd=hello, environment=environment)

        dependent = write_package(packages, "dependent", DEPENDENT_MANIFEST, DEPENDENT_MAIN)
        expect_output(
            ["run", "--quiet", "--unattended", "dependent"], DEPENDENT_OUTPUT, cwd=dependent, environment=environment
        )

        # A package of its own, because one that has run before may replay
        # compiled code from its cache without reading `std` at all.
        bereft = write_package(packages, "bereft", HELLO_MANIFEST.replace("hello", "bereft"), HELLO_MAIN)
        installed_std = home / plan.release.tag / manifest.STD_DIRECTORY
        with moved_aside(installed_std):
            result = relax(["run", "--quiet", "--unattended", "bereft"], cwd=bereft, environment=environment)
        if result.returncode == 0:
            raise CommandError(f"relax still ran a package with {installed_std} moved aside, so it read another std")

    say("smoke-test: the installed relax ran, tested and checked a package against the std it was shipped with")


def main() -> int:
    plan = layout.read()
    if not plan.dist.is_dir():
        raise CommandError(f"no {plan.dist}; package the build first")
    work = Path(tempfile.mkdtemp())
    try:
        check(plan, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (CommandError, subprocess.TimeoutExpired) as error:
        say(f"smoke-test: {error}")
        sys.exit(1)
