"""Reading the commit a branch names out of `git ls-remote`."""

from __future__ import annotations

import unittest

from lib import upstream

MAIN = "dec2c5b01e9ff22d2a34e34bd08b5202b5997109"
OTHER = "e8cb16352853edaae9ddf2709ae635a28d876353"


class CommitNamed(unittest.TestCase):
    def test_finds_the_commit_of_the_ref_asked_for(self) -> None:
        listing = f"{OTHER}\trefs/heads/mainline\n{MAIN}\trefs/heads/main\n"
        self.assertEqual(upstream.commit_named(listing, "refs/heads/main"), MAIN)

    def test_a_ref_that_only_begins_with_the_one_asked_for_is_another_ref(self) -> None:
        listing = f"{OTHER}\trefs/heads/main-next\n"
        self.assertIsNone(upstream.commit_named(listing, "refs/heads/main"))

    def test_answers_with_nothing_for_an_empty_listing(self) -> None:
        self.assertIsNone(upstream.commit_named("", "refs/heads/main"))

    def test_passes_over_a_line_that_does_not_start_with_a_full_commit_id(self) -> None:
        listing = f"{MAIN[:7]}\trefs/heads/main\n{MAIN} refs/heads/main\n"
        self.assertIsNone(upstream.commit_named(listing, "refs/heads/main"))


class Resolve(unittest.TestCase):
    def test_a_full_commit_id_is_taken_as_it_stands_without_asking_upstream(self) -> None:
        self.assertEqual(upstream.resolve("https://invalid.example/relax", MAIN), MAIN)
