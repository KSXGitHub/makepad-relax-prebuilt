"""The Rust toolchain a release is built with, read from `rust-toolchain.toml`.

Upstream says only that Relax builds with a stable Rust and pins no release of
it, so the pin is this repository's, in the file rustup itself reads. The file
is TOML, so it is parsed as TOML, and this is the only place that knows where in
the file to look.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

FILE_NAME = "rust-toolchain.toml"


class ToolchainError(Exception):
    """A `rust-toolchain.toml` that does not say what the build needs."""


@dataclass(frozen=True)
class Toolchain:
    channel: str
    """The rustup channel, such as `1.100.1`."""

    components: tuple[str, ...]
    """The rustup components the build needs beyond the minimal profile."""


def read(root: Path) -> Toolchain:
    try:
        with (root / FILE_NAME).open("rb") as handle:
            document = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ToolchainError(f"cannot read {root / FILE_NAME}: {error}") from error

    table = document.get("toolchain")
    if not isinstance(table, dict):
        raise ToolchainError(f"{FILE_NAME} has no [toolchain] table")
    channel = table.get("channel")
    if not isinstance(channel, str) or not channel:
        raise ToolchainError(f"{FILE_NAME} names no toolchain.channel")
    listed = table.get("components", [])
    if not isinstance(listed, list) or not all(isinstance(entry, str) for entry in listed):
        raise ToolchainError(f"{FILE_NAME} has a toolchain.components that is not a list of strings")
    return Toolchain(channel=channel, components=tuple(listed))
