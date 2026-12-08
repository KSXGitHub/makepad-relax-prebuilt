"""The parser primitives every hand-written scanner here is built from."""

from __future__ import annotations

import unittest

from lib.take import take_literal, take_run, take_until, take_while

DIGITS = frozenset("0123456789")


class TakeWhile(unittest.TestCase):
    def test_takes_the_longest_run_and_leaves_the_rest(self) -> None:
        self.assertEqual(take_while("123abc", DIGITS), ("123", "abc"))

    def test_takes_the_whole_string(self) -> None:
        self.assertEqual(take_while("123", DIGITS), ("123", ""))

    def test_declines_rather_than_taking_nothing(self) -> None:
        self.assertIsNone(take_while("abc", DIGITS))
        self.assertIsNone(take_while("", DIGITS))


class TakeLiteral(unittest.TestCase):
    def test_takes_the_prefix(self) -> None:
        self.assertEqual(take_literal("host: x86_64", "host: "), ("host: ", "x86_64"))

    def test_declines_a_string_that_starts_otherwise(self) -> None:
        self.assertIsNone(take_literal("target: x86_64", "host: "))

    def test_an_exhausted_string_leaves_an_empty_remainder(self) -> None:
        self.assertEqual(take_literal("abc", "abc"), ("abc", ""))


class TakeRun(unittest.TestCase):
    def test_takes_repetitions_of_the_one_character(self) -> None:
        self.assertEqual(take_run("```code", "`"), ("```", "code"))

    def test_declines_when_the_character_is_not_first(self) -> None:
        self.assertIsNone(take_run("code```", "`"))


class TakeUntil(unittest.TestCase):
    def test_leaves_the_marker_in_the_remainder(self) -> None:
        self.assertEqual(take_until("name: value", ":"), ("name", ": value"))

    def test_a_marker_at_the_start_takes_nothing_and_still_succeeds(self) -> None:
        self.assertEqual(take_until(":value", ":"), ("", ":value"))

    def test_declines_when_the_marker_is_absent(self) -> None:
        self.assertIsNone(take_until("name value", ":"))
