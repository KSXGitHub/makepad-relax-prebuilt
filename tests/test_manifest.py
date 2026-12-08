"""The asset table every other part of the release reads."""

from __future__ import annotations

import posixpath
import unittest
from pathlib import PurePosixPath

from lib import manifest, packaging
from lib.manifest import Asset, Link, Member, Prefix

TAG = "20261202.dec2c5b-0"
TARGET = "x86_64-unknown-linux-gnu"


class FileName(unittest.TestCase):
    def test_an_asset_is_named_after_the_tag_and_the_triple(self) -> None:
        asset = Asset(
            name="tool",
            prefix=Prefix.RELEASE_DIRECTORY,
            summary="",
            members=(Member("relax/tool", "bin/tool"),),
        )
        self.assertEqual(asset.file_name(TAG, TARGET), f"tool-{TAG}-{TARGET}.tar.gz")


class AssetByName(unittest.TestCase):
    def test_finds_an_asset_the_table_holds(self) -> None:
        found = manifest.asset_by_name("relax")
        self.assertIsNotNone(found)
        assert found is not None
        self.assertIs(found.prefix, Prefix.RELEASE_DIRECTORY)

    def test_answers_with_nothing_for_a_name_it_does_not_hold(self) -> None:
        self.assertIsNone(manifest.asset_by_name("makepad"))


class Programs(unittest.TestCase):
    def test_lists_what_sits_in_the_program_directory_and_nothing_else(self) -> None:
        asset = Asset(
            name="tool",
            prefix=Prefix.RELEASE_DIRECTORY,
            summary="",
            members=(
                Member("relax/tool", "libexec/tool"),
                Link("bin/tool", "../libexec/tool"),
                Member("relax/bin-notes", "share/bin/notes"),
            ),
        )
        self.assertEqual(packaging.programs_of(asset), ["bin/tool"])


class TableInvariants(unittest.TestCase):
    """What an edit to the table has to keep true."""

    def test_every_asset_has_its_own_name(self) -> None:
        names = [asset.name for asset in manifest.ASSETS]
        self.assertEqual(sorted(names), sorted(set(names)))

    def test_every_asset_holds_at_least_one_member(self) -> None:
        for asset in manifest.ASSETS:
            with self.subTest(asset.name):
                self.assertTrue(asset.members)

    def test_no_member_is_placed_outside_its_prefix(self) -> None:
        for asset in manifest.ASSETS:
            for member in asset.members:
                with self.subTest(f"{asset.name}:{member.dest}"):
                    self.assertFalse(member.dest.startswith("/"))
                    self.assertNotIn("..", member.dest.split("/"))

    def test_every_link_points_at_a_file_of_its_own_asset(self) -> None:
        for asset in manifest.ASSETS:
            files = {member.dest for member in asset.members if isinstance(member, Member)}
            for link in (member for member in asset.members if isinstance(member, Link)):
                with self.subTest(f"{asset.name}:{link.dest}"):
                    self.assertFalse(link.target.startswith("/"))
                    pointed_at = posixpath.normpath(posixpath.join(posixpath.dirname(link.dest), link.target))
                    self.assertIn(pointed_at, files)

    def test_every_asset_ships_at_least_one_program(self) -> None:
        for asset in manifest.ASSETS:
            with self.subTest(asset.name):
                self.assertTrue(packaging.programs_of(asset))

    def test_the_binary_sits_where_relax_looks_for_the_std_beside_it(self) -> None:
        # Relax searches the directory three levels above its executable, which
        # makes that directory the asset's prefix only while the executable
        # stays exactly three levels deep.
        self.assertEqual(len(PurePosixPath(manifest.RELAX_BINARY).parts), 3)
        relax = manifest.asset_by_name("relax")
        assert relax is not None
        destinations = {member.dest for member in relax.members}
        self.assertIn(manifest.RELAX_BINARY, destinations)
        self.assertIn(manifest.STD_DIRECTORY, destinations)

    def test_every_asset_says_what_it_holds(self) -> None:
        for asset in manifest.ASSETS:
            with self.subTest(asset.name):
                self.assertTrue(asset.summary.endswith("."))
