"""What a built executable asks of the machine that runs it, read off `readelf`.

The release body states these, so that a consumer can tell before downloading
whether the binary starts on their machine. They are read off the binary on
every build rather than written down, because they move whenever upstream calls
a newer libc function or links another library.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .run import output
from .take import take_literal, take_until

NEEDED_MARKER = "(NEEDED)"
LIBRARY_FIELD = "Shared library: ["
VERSION_NEEDS_HEADER = "Version needs section"
SECTION_HEADER = "Version "
GLIBC_PREFIX = "GLIBC_"
WEAK_FLAG = "WEAK"


class ElfError(Exception):
    """`readelf` output that does not read the way this module expects."""


@dataclass(frozen=True)
class Needs:
    glibc: str
    """The newest glibc symbol version the binary cannot start without."""

    libraries: tuple[str, ...]
    """The shared libraries the binary names, in the order it names them."""


def needed_libraries(dynamic: str) -> list[str]:
    """The libraries `readelf --dynamic` lists as `NEEDED`.

    Each such line reads `0x... (NEEDED)  Shared library: [libssl.so.3]`.
    """
    found: list[str] = []
    for line in dynamic.splitlines():
        before = take_until(line, NEEDED_MARKER)
        if before is None:
            continue
        rest = before[1][len(NEEDED_MARKER) :].lstrip()
        field = take_literal(rest, LIBRARY_FIELD)
        name = take_until(field[1], "]") if field is not None else None
        if name is None or name[1] != "]" or not name[0]:
            raise ElfError(f"a NEEDED entry does not name one library: {line.strip()!r}")
        found.append(name[0])
    return found


def _version(name: str) -> tuple[int, ...]:
    numbers = name[len(GLIBC_PREFIX) :].split(".")
    if not all(number.isdigit() for number in numbers):
        raise ElfError(f"the binary needs {name}, which is not a numbered glibc version")
    return tuple(int(number) for number in numbers)


def required_glibc(versions: str) -> str:
    """The newest glibc version `readelf --version-info` says the binary requires.

    A requirement marked `WEAK` is not one: every symbol bound to it is a weak
    reference, which the program looks up at run time and does without when the
    libc lacks it, so the dynamic loader starts the binary on an older glibc
    all the same. Each entry of the needs section reads
    `0x0230:   Name: GLIBC_2.34  Flags: none  Version: 2`.
    """
    inside = False
    required: list[str] = []
    for line in versions.splitlines():
        if line.startswith(SECTION_HEADER):
            inside = line.startswith(VERSION_NEEDS_HEADER)
            continue
        words = line.split()
        if not inside or "Name:" not in words or "Flags:" not in words:
            continue
        name = words[words.index("Name:") + 1]
        flags = words[words.index("Flags:") + 1 : words.index("Version:") if "Version:" in words else None]
        if name.startswith(GLIBC_PREFIX) and WEAK_FLAG not in flags:
            required.append(name)
    if not required:
        raise ElfError("the binary requires no glibc version, which no dynamically linked binary does")
    return max(required, key=_version)[len(GLIBC_PREFIX) :]


def needs_of(binary: Path) -> Needs:
    return Needs(
        glibc=required_glibc(output(["readelf", "--wide", "--version-info", binary])),
        libraries=tuple(needed_libraries(output(["readelf", "--wide", "--dynamic", binary]))),
    )
