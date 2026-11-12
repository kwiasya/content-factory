"""ResolveDriver.trim_item_end_verified against a fake still that models the S11 png probe. No Resolve."""

import unittest
from unittest import mock

from cf.resolve_driver import ResolveDriver, ResolveError


class FakeStill:
    """A png laid at 108100 with Resolve's 5 s default: 150 frames, nothing left past the end edit."""

    def __init__(self, start=108100, end=108250, honours_set=True):
        self.start, self.end, self.right, self.honours_set = start, end, 0, honours_set
        self.calls = []

    def GetStart(self):
        return self.start

    def GetEnd(self):
        return self.end

    def GetRightOffset(self):
        return self.right

    def SetRightOffset(self, n):
        self.calls.append(n)
        if self.honours_set:
            self.end -= n - self.right
            self.right = n
        return True


class TrimItemEndTest(unittest.TestCase):
    def setUp(self):
        self.d = ResolveDriver()
        patcher = mock.patch.object(ResolveDriver, "_require_safe_project", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_still_is_trimmed_to_the_planned_end(self):
        still = FakeStill()
        self.assertEqual(self.d.trim_item_end_verified(still, 108145), 108145)
        self.assertEqual((still.calls, still.start, still.end), ([105], 108100, 108145))

    def test_nothing_to_do_when_the_end_is_already_there(self):
        still = FakeStill(end=108145)
        self.assertEqual(self.d.trim_item_end_verified(still, 108145), 108145)
        self.assertEqual(still.calls, [])

    def test_refuses_to_extend_a_still_shorter_than_planned(self):
        still = FakeStill()
        with self.assertRaisesRegex(ResolveError, "shorter than planned"):
            self.d.trim_item_end_verified(still, 108300)
        with self.assertRaises(ResolveError):
            self.d.trim_item_end_verified(still, 108100)
        self.assertEqual(still.calls, [])

    def test_a_trim_that_does_not_read_back_fails(self):
        still = FakeStill(honours_set=False)
        with self.assertRaisesRegex(ResolveError, "trim to 108145: returned True, end reads 108250"):
            self.d.trim_item_end_verified(still, 108145)


if __name__ == "__main__":
    unittest.main()
