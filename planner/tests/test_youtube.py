from unittest import TestCase

from planner.tools.youtube import minutes


class DurationTests(TestCase):
    def test_rounds_fractional_minutes_up_for_budgeting(self):
        for duration, expected in (
            ("PT1S", 1), ("PT30S", 1), ("PT60S", 1),
            ("PT1M1S", 2), ("PT1H2M30S", 63), ("P1DT1S", 1441),
        ):
            with self.subTest(duration=duration):
                self.assertEqual(minutes(duration), expected)

    def test_missing_duration(self):
        self.assertEqual(minutes(None), 0)
