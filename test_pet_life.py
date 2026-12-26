"""Progression and accounting tests run only against disposable, isolated databases."""

import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import call, patch

import pet_bridge as pb
from pet_life import JOBS, SHOP, LifeStore, Profile, Unavailable


class LifeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "saved" / "test.db"
        self.now = 1_000_000
        self.store = LifeStore(self.path, lambda: self.now)

    def test_offline_shift_and_rest(self):
        self.store.perform("qingxue", "start", "radio")
        self.store.perform("qianxiao", "start", "bakery")
        for action in ("claim", "start"):
            with self.assertRaises(Unavailable):
                self.store.perform("qingxue", action, "radio")
        self.now += 30
        reopened = LifeStore(self.path, lambda: self.now)
        reopened.perform("qianxiao", "claim", "bakery")
        with self.assertRaises(Unavailable):
            self.store.perform("qianxiao", "claim", "bakery")
        self.assertEqual(reopened.read()["qianxiao"].coins, 75)
        self.assertEqual(reopened.read()["qingxue"].energy, 68)
        self.now += 1170 + 119
        self.assertEqual(reopened.read()["qingxue"].energy, 69)
        reopened.perform("qingxue", "claim", "radio")
        self.now += 1
        q = reopened.read()["qingxue"]
        self.assertEqual((q.coins, q.energy, q.job), (180, 70, ""))
        self.now += 1000000
        self.assertEqual(reopened.read()["qingxue"].energy, 100)

    def test_two_windows_claim_only_once(self):
        self.store.perform("qianxiao", "start", "art")
        self.now += 300

        def claim_pay(_):
            try:
                self.store.perform("qianxiao", "claim", "art")
                return True
            except Unavailable:
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(claim_pay, range(2))), 1)
        self.assertEqual(self.store.read()["qianxiao"].coins, 110)

    def test_inventory_and_preferences(self):
        for key in ("qingxue", "qianxiao"):
            self.store.perform(key, "buy", "bow")
            with self.assertRaises(Unavailable):
                self.store.perform(key, "buy", "flowers")
            self.assertEqual(self.store.read()[key].coins, 10)
            self.store.perform(key, "use", "bow")
            with self.assertRaises(Unavailable):
                self.store.perform(key, "use", "bow")
        result = self.store.read()
        self.assertEqual(result["qingxue"].love, 11)
        self.assertEqual(result["qianxiao"].love, 14)
        self.store.perform("qingxue", "buy", "bun")
        self.assertNotIn("bun", self.store.read()["qianxiao"].inventory)

    def test_touch_cooldown_rank_and_locked_wage(self):
        self.store.perform("qingxue", "touch")
        with self.assertRaises(Unavailable):
            self.store.perform("qingxue", "touch")
        self.now += 300
        self.store.perform("qingxue", "touch")
        self.assertEqual(self.store.read()["qingxue"].love, 4)
        p = Profile(updated=0, love=19)
        p.act("qingxue", "start", "radio", 0)
        p.act("qingxue", "touch", "", 1)
        self.assertEqual((p.rank, p.wages, p.wage(JOBS["radio"])), (1, 120, 126))

    def test_caps_and_insufficient_energy(self):
        p = Profile(updated=0, energy=7, love=99, inventory={"bun": 2, "bow": 1})
        with self.assertRaises(Unavailable):
            p.act("qianxiao", "start", "bakery", 1)
        p.act("qianxiao", "use", "bow", 2)
        self.assertEqual(p.love, 100)
        self.assertFalse(p.can_use(SHOP["bow"]))
        p.act("qianxiao", "use", "bun", 3)
        self.assertEqual(p.energy, 27)
        p.recover(6000)
        with self.assertRaises(Unavailable):
            p.act("qianxiao", "use", "bun", 6001)
        self.assertEqual(p.inventory["bun"], 1)

    def test_reactions_are_sent_only_to_running_target(self):
        with (
            patch.object(pb, "get_pet_hwnd", return_value=101),
            patch.object(pb, "qianxiao_hwnd", side_effect=[None, 102]),
            patch.object(pb.user32, "PostMessageW", return_value=1) as post,
        ):
            self.assertFalse(pb.life_reaction("qianxiao", "touch"))
            pb.life_reaction("qingxue", "start")
            pb.life_reaction("qianxiao", "gift")
            self.assertEqual(
                post.call_args_list, [call(101, pb.WM_COMMAND, 5002, 0), call(102, pb.WM_COMMAND, 5005, 0)]
            )


if __name__ == "__main__":
    unittest.main()
