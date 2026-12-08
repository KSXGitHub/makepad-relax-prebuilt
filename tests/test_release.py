"""The release identifier: what `pkgver`, `pkgrel` and `upstream-commit` may hold, and the tag they form."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from lib import layout, release
from lib.release import ReleaseError

COMMIT = "dec2c5b01e9ff22d2a34e34bd08b5202b5997109"
COMMITTED_AT = 1796180159
"""`COMMIT`'s committer timestamp: 2026-12-02T02:55:59 in UTC."""


@contextmanager
def local_time_zone(zone: str) -> Iterator[None]:
    """Run the body with the process's local time zone set to `zone`, a POSIX `TZ` string."""
    try:
        with mock.patch.dict(os.environ, {"TZ": zone}):
            time.tzset()
            yield
    finally:
        time.tzset()


class Validate(unittest.TestCase):
    def test_accepts_a_date_and_a_commit_and_a_non_negative_revision(self) -> None:
        self.assertEqual(
            release.validate("20261202.dec2c5b", "0"), release.Release(pkgver="20261202.dec2c5b", pkgrel="0")
        )
        self.assertEqual(release.validate("20261202.dec2c5b", "10").pkgrel, "10")

    def test_rejects_a_pkgver_of_another_shape(self) -> None:
        for pkgver in (
            "0.15.0",
            "20261202",
            "20261202.dec2c5",
            "20261202.dec2c5b0",
            "20261202.DEC2C5B",
            "2026-12-02.dec2c5b",
            "20261202-dec2c5b",
            "",
        ):
            with self.subTest(pkgver), self.assertRaises(ReleaseError):
                release.validate(pkgver, "0")

    def test_rejects_a_date_that_is_not_on_the_calendar(self) -> None:
        for pkgver in ("20261302.dec2c5b", "20260230.dec2c5b", "20261200.dec2c5b"):
            with self.subTest(pkgver), self.assertRaises(ReleaseError):
                release.validate(pkgver, "0")

    def test_rejects_a_pkgrel_with_a_leading_zero_or_a_sign(self) -> None:
        for pkgrel in ("01", "-1", "+1", "1.0", ""):
            with self.subTest(pkgrel), self.assertRaises(ReleaseError):
                release.validate("20261202.dec2c5b", pkgrel)


class ValidateCommit(unittest.TestCase):
    identity = release.Release(pkgver="20261202.dec2c5b", pkgrel="0")

    def test_accepts_the_commit_pkgver_abbreviates(self) -> None:
        self.assertEqual(release.validate_commit(COMMIT, self.identity), COMMIT)

    def test_rejects_another_commit(self) -> None:
        with self.assertRaises(ReleaseError):
            release.validate_commit("e8cb16352853edaae9ddf2709ae635a28d876353", self.identity)

    def test_rejects_an_id_that_is_not_full_and_lowercase(self) -> None:
        for commit in ("dec2c5b", COMMIT.upper(), COMMIT + "0", f" {COMMIT}"):
            with self.subTest(commit), self.assertRaises(ReleaseError):
                release.validate_commit(commit, self.identity)


class PkgverOf(unittest.TestCase):
    def test_names_the_commit_by_its_date_in_utc_and_its_abbreviated_id(self) -> None:
        self.assertEqual(release.pkgver_of(COMMIT, COMMITTED_AT), "20261202.dec2c5b")

    def test_the_date_is_the_one_in_utc_whatever_the_local_time_zone(self) -> None:
        # 02:55:59 on 2 December in UTC is still 1 December eight hours west of
        # it, and 23:30 on 1 December in UTC is already 2 December seven hours
        # east of it.
        for zone in ("WEST+8", "EAST-7"):
            with local_time_zone(zone):
                self.assertEqual(release.pkgver_of(COMMIT, COMMITTED_AT), "20261202.dec2c5b", zone)
                self.assertEqual(release.pkgver_of(COMMIT, 1796167800), "20261201.dec2c5b", zone)

    def test_what_it_makes_validates_and_abbreviates_the_commit(self) -> None:
        identity = release.validate(release.pkgver_of(COMMIT, COMMITTED_AT), "0")
        self.assertEqual(release.validate_commit(COMMIT, identity), COMMIT)


class Identifiers(unittest.TestCase):
    def test_the_tag_joins_the_pair(self) -> None:
        self.assertEqual(release.Release(pkgver="20261202.dec2c5b", pkgrel="2").tag, "20261202.dec2c5b-2")

    def test_the_short_commit_is_what_follows_the_date(self) -> None:
        self.assertEqual(release.Release(pkgver="20261202.dec2c5b", pkgrel="2").short_commit, "dec2c5b")


class ParseTag(unittest.TestCase):
    def test_splits_at_the_last_hyphen(self) -> None:
        self.assertEqual(
            release.parse_tag("20261202.dec2c5b-2"), release.Release(pkgver="20261202.dec2c5b", pkgrel="2")
        )

    def test_rejects_a_tag_with_no_revision(self) -> None:
        with self.assertRaises(ReleaseError):
            release.parse_tag("20261202.dec2c5b")

    def test_rejects_a_tag_whose_halves_do_not_validate(self) -> None:
        for tag in ("v20261202.dec2c5b-2", "20261202.dec2c5b-02", "master-1", "0.15.0-0"):
            with self.subTest(tag), self.assertRaises(ReleaseError):
                release.parse_tag(tag)


class StripRefPrefix(unittest.TestCase):
    def test_reduces_a_tag_ref_to_the_tag(self) -> None:
        self.assertEqual(release.strip_ref_prefix("refs/tags/20261202.dec2c5b-1"), "20261202.dec2c5b-1")

    def test_leaves_anything_else_alone(self) -> None:
        self.assertEqual(release.strip_ref_prefix("20261202.dec2c5b-1"), "20261202.dec2c5b-1")
        self.assertEqual(release.strip_ref_prefix("refs/heads/master"), "refs/heads/master")


class ReadRelease(unittest.TestCase):
    def test_reads_a_checkout(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / release.PKGVER_FILE).write_text("20261202.dec2c5b\n", encoding="utf-8")
            (root / release.PKGREL_FILE).write_text("3\n", encoding="utf-8")
            (root / release.UPSTREAM_COMMIT_FILE).write_text(f"{COMMIT}\n", encoding="utf-8")
            identity = release.read_release(root)
            self.assertEqual(identity.tag, "20261202.dec2c5b-3")
            self.assertEqual(release.read_upstream_commit(root, identity), COMMIT)

    def test_requires_one_line_ending_in_a_newline(self) -> None:
        for content in ("20261202.dec2c5b", "20261202.dec2c5b\n\n", " 20261202.dec2c5b\n", "a\nb\n"):
            with self.subTest(content), tempfile.TemporaryDirectory() as scratch:
                root = Path(scratch)
                (root / release.PKGVER_FILE).write_text(content, encoding="utf-8")
                with self.assertRaises(ReleaseError):
                    release.read_file(root, release.PKGVER_FILE)

    def test_reports_a_file_that_is_not_there(self) -> None:
        with tempfile.TemporaryDirectory() as scratch, self.assertRaises(ReleaseError):
            release.read_file(Path(scratch), release.PKGVER_FILE)


class Checkout(unittest.TestCase):
    """The files this repository holds, which every build and every hook reads."""

    def test_the_checkout_pins_a_commit_its_pkgver_names(self) -> None:
        root = layout.repository_root()
        identity = release.read_release(root)
        self.assertEqual(release.read_upstream_commit(root, identity)[:7], identity.short_commit)
