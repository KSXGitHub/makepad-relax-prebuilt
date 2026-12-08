"""Reading what a binary needs off `readelf`, whose output is the only record of it the release body gets."""

from __future__ import annotations

import unittest

from lib import elf_needs
from lib.elf_needs import ElfError

DYNAMIC = """
Dynamic section at offset 0x47d1b38 contains 33 entries:
  Tag        Type                         Name/Value
 0x0000000000000001 (NEEDED)             Shared library: [libssl.so.3]
 0x0000000000000001 (NEEDED)             Shared library: [libcrypto.so.3]
 0x0000000000000001 (NEEDED)             Shared library: [libc.so.6]
 0x000000000000000c (INIT)               0x1d000
 0x000000006ffffffb (FLAGS_1)            Flags: NOW PIE
"""
"""Trimmed from what `readelf --wide --dynamic` prints for the built `relax`."""

VERSIONS = """
Version symbols section '.gnu.version' contains 310 entries:
 Addr: 0x0000000000004b4e  Offset: 0x004b4e  Link: 6 (.dynsym)
  000:   0 (*local*)       2 (GLIBC_2.34)    0 (*local*)       0 (*local*)
  0fc:   3 (GLIBC_2.2.5)  19 (GLIBC_2.39)   1a (GLIBC_2.29)    0 (*local*)

Version needs section '.gnu.version_r' contains 3 entries:
 Addr: 0x0000000000004dc0  Offset: 0x004dc0  Link: 7 (.dynstr)
  000000: Version: 1  File: libgcc_s.so.1  Cnt: 1
  0x0010:   Name: GCC_4.2.0  Flags: none  Version: 33
  0x0020: Version: 1  File: libc.so.6  Cnt: 4
  0x0030:   Name: GLIBC_2.2.5  Flags: none  Version: 3
  0x0040:   Name: GLIBC_2.34  Flags: none  Version: 2
  0x0050:   Name: GLIBC_2.29  Flags: none  Version: 26
  0x0060:   Name: GLIBC_2.39  Flags: WEAK  Version: 25
"""
"""Trimmed from what `readelf --wide --version-info` prints for the built `relax`.
The symbols section names `GLIBC_2.39` too, and only the needs section says that
the requirement is weak."""


class NeededLibraries(unittest.TestCase):
    def test_lists_each_needed_library_in_the_order_the_binary_names_it(self) -> None:
        self.assertEqual(elf_needs.needed_libraries(DYNAMIC), ["libssl.so.3", "libcrypto.so.3", "libc.so.6"])

    def test_a_binary_that_needs_nothing_lists_nothing(self) -> None:
        self.assertEqual(elf_needs.needed_libraries("There is no dynamic section in this file.\n"), [])

    def test_reports_an_entry_it_cannot_read_a_library_from(self) -> None:
        for line in (
            " 0x1 (NEEDED)  Shared library: libc.so.6",
            " 0x1 (NEEDED)  Shared library: [libc.so.6",
            " 0x1 (NEEDED)  Shared library: []",
            " 0x1 (NEEDED)  Library soname: [libc.so.6]",
        ):
            with self.subTest(line), self.assertRaises(ElfError):
                elf_needs.needed_libraries(line)


class RequiredGlibc(unittest.TestCase):
    def test_a_weak_requirement_is_not_the_newest_one(self) -> None:
        self.assertEqual(elf_needs.required_glibc(VERSIONS), "2.34")

    def test_versions_compare_as_numbers_rather_than_as_text(self) -> None:
        versions = VERSIONS.replace("GLIBC_2.34  Flags: none", "GLIBC_2.4  Flags: none").replace(
            "GLIBC_2.29  Flags: none", "GLIBC_2.10  Flags: none"
        )
        self.assertEqual(elf_needs.required_glibc(versions), "2.10")

    def test_a_version_in_the_symbols_section_alone_is_no_requirement(self) -> None:
        only_symbols = VERSIONS[: VERSIONS.index("Version needs section")]
        with self.assertRaises(ElfError):
            elf_needs.required_glibc(only_symbols)

    def test_reports_a_glibc_version_that_is_not_numbered(self) -> None:
        with self.assertRaises(ElfError):
            elf_needs.required_glibc(VERSIONS.replace("GLIBC_2.2.5", "GLIBC_PRIVATE"))
