import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "prototypes/i0"))
from scheduler import Scheduler


class SchedulerTests(unittest.TestCase):
    def test_A04_01_fast_refresh_and_recovery(self):
        for interval in (500, 200, 100):
            with self.subTest(interval=interval):
                s = Scheduler()
                stale = []
                for i in range(30):
                    s.observe(i, i * interval, changed=True)
                    stale.append(s.take("target"))
                    self.assertLessEqual(sum(v is not None for v in s.mailboxes.values()), 2)
                    self.assertLessEqual(len(s.history), 8)
                now = 29 * interval
                for token in reversed(stale[:-1]):
                    self.assertFalse(s.commit(token, "old", now))
                self.assertTrue(s.commit(stale[-1], "target appeared", now + 50))
                self.assertEqual(s.display("target", now + 50), "target appeared")

    def test_A04_02_out_of_order_same_revision(self):
        s = Scheduler()
        s.observe(1, 0)
        old = s.take("full")
        s.observe(2, 10)
        new = s.take("full")
        self.assertTrue(s.commit(new, "new", 20))
        self.assertFalse(s.commit(old, "old", 30))
        self.assertEqual(s.display("full", 30), "new")

    def test_A04_03_display_revalidates(self):
        s = Scheduler()
        s.observe(1, 0)
        token = s.take("target")
        self.assertTrue(s.commit(token, "same portrait", 10))
        s.observe(2, 20, changed=True, stable=False)
        self.assertIsNone(s.display("target", 20))
        self.assertFalse(s.current(token, 20))

    def test_A04_04_epoch_view_isolation(self):
        s = Scheduler()
        s.observe(1, 0)
        old = s.take("full")
        s.switch("teammate", 10)
        s.observe(1, 20)
        self.assertFalse(s.commit(old, "self", 30))
        s.switch("teammate", 40)  # a source switch even with the same view
        self.assertEqual(s.epoch, 3)

    def test_A04_05_unreliable_timeout_and_duplicate(self):
        s = Scheduler(ttl_ms=100)
        s.observe(1, 0)
        token = s.take("target")
        self.assertTrue(s.commit(token, "target", 10))
        self.assertFalse(s.observe(1, 99))
        self.assertIsNone(s.display("target", 101))
        s.observe(2, 110, reliable=False)
        self.assertIsNone(s.take("target"))
        s.observe(3, 120)
        self.assertTrue(s.commit(s.take("target"), "recovered", 130))

    def test_A04_06_bounds_and_bad_input(self):
        with self.assertRaises(ValueError):
            Scheduler(history_size=0)
        s = Scheduler(history_size=2)
        for i in range(100):
            s.observe(i, i)
        self.assertEqual(len(s.history), 2)
        self.assertEqual(s.take("full").frame, 99)
        self.assertIsNone(s.take("full"))
        with self.assertRaises(ValueError):
            s.observe(100, 1)

    def test_unstable_frame_invalidates_unfinished_work(self):
        s = Scheduler()
        s.observe(1, 0)
        old = s.take("full")
        s.observe(2, 10, stable=False)
        self.assertIsNone(s.take("target"))
        s.observe(3, 20)
        self.assertFalse(s.commit(old, "before animation", 30))

    def test_stable_new_frame_does_not_starve_slow_result(self):
        s = Scheduler()
        s.observe(1, 0)
        token = s.take("full")
        s.observe(2, 10)
        self.assertTrue(s.commit(token, "same revision", 20))


if __name__ == "__main__":
    unittest.main()
