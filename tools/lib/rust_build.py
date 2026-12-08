"""What the Rust half of the build has to work out before cargo runs.

The host triple, the lock file check and the `--remap-path-prefix` flags are
decisions about what the published binary contains, so they sit here rather than
in a command, where a test can reach them.
"""

from __future__ import annotations

import os
import subprocess
import tomllib
from pathlib import Path

from .take import take_literal

HOST_FIELD = "host: "

PACKAGE = "relax-runner"
"""The upstream package that holds the `relax` binary."""

BINARY = "relax"
"""The binary `PACKAGE` builds, which is the only program a release ships."""

REMAPPED_TO = {
    "source": "/build/relax",
    "cargo home": "/build/cargo",
    "rustup home": "/build/rustup",
}
"""Where each real directory is made to look like it was, so that two machines
with different home directories produce the same bytes. The rustup home is here
because the standard library's sources sit under the toolchain, and a panic
location inside them would otherwise name the home directory of whoever built
the binary."""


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


def _home(variable: str, fallback: str) -> Path:
    configured = os.environ.get(variable)
    return Path(configured) if configured else Path.home() / fallback


def remap_flags(source: Path) -> str:
    """The `--remap-path-prefix` flags the Rust build runs with."""
    real = {
        "source": source,
        "cargo home": _home("CARGO_HOME", ".cargo"),
        "rustup home": _home("RUSTUP_HOME", ".rustup"),
    }
    return " ".join(f"--remap-path-prefix={real[name]}={fixed}" for name, fixed in REMAPPED_TO.items())
