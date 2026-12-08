"""What the Rust half of the build has to work out before cargo runs.

The host triple, the lock file check and the environment cargo runs in are
decisions about what the published binary contains, so they sit here rather than
in a command, where a test can reach them.
"""

from __future__ import annotations

import subprocess
import tomllib
from pathlib import Path

from .take import take_literal

HOST_FIELD = "host: "

PACKAGE = "relax-runner"
"""The upstream package that holds the `relax` binary."""

BINARY = "relax"
"""The binary `PACKAGE` builds, which is the only program a release ships."""


class LockError(Exception):
    """A `Cargo.lock` that cannot be read, or that resolves a package from outside the source tree."""


def host_triple() -> str:
    """The triple `rustc` reports for itself, read off its `key: value` output."""
    output = subprocess.run(["rustc", "-vV"], capture_output=True, text=True, check=True).stdout
    for line in output.splitlines():
        field = take_literal(line, HOST_FIELD)
        if field is not None:
            return field[1].strip()
    raise SystemExit("rust-build: rustc reports no host triple")


def external_packages(lock: str) -> list[str]:
    """Every package in a `Cargo.lock` that comes from a registry or a git repository.

    Upstream commits no `Cargo.lock`, so the build generates one offline. That
    is reproducible only while every package is a path dependency, which a lock
    file shows by giving none of them a `source`. A package with one would be
    resolved against whatever the registry held on the day of the build.
    """
    try:
        document = tomllib.loads(lock)
    except tomllib.TOMLDecodeError as error:
        raise LockError(f"Cargo.lock is not TOML: {error}") from error
    packages = document.get("package", [])
    if not isinstance(packages, list) or not all(isinstance(entry, dict) for entry in packages):
        raise LockError("Cargo.lock has a `package` that is not an array of tables")
    return sorted(
        f"{entry.get('name')} {entry.get('version')} from {entry['source']}" for entry in packages if "source" in entry
    )


def build_environment(source_date_epoch: int, target_directory: Path) -> dict[str, str]:
    """What cargo's environment holds while it builds `relax`, over the caller's.

    Relax's build scripts hash `CARGO_ENCODED_RUSTFLAGS` into a source stamp
    that the binary carries, so every flag cargo gives rustc is part of the
    published bytes. An empty `CARGO_ENCODED_RUSTFLAGS` makes cargo give none,
    and outranks `RUSTFLAGS` and the `rustflags` of every cargo configuration
    file, the one in the builder's home directory included. A
    `--remap-path-prefix` flag spells out the directory it remaps, so two
    machines with different home directories would hash different flags.

    `CARGO_INCREMENTAL=0` overrides the `incremental = true` of upstream's
    release profile, so a build reuses nothing an earlier one left in the
    target directory.
    """
    return {
        "SOURCE_DATE_EPOCH": str(source_date_epoch),
        "CARGO_INCREMENTAL": "0",
        "CARGO_TARGET_DIR": str(target_directory),
        "CARGO_ENCODED_RUSTFLAGS": "",
    }
