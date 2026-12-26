"""Progression and accounting tests run only against disposable, isolated databases."""

import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import call, patch

import pet_bridge as pb
from pet_life import BONDS, JOBS, SHOP, LifeStore, Profile, Unavailable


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
        p = Profile(updated=0, energy=6, love=99, inventory={"bun": 2, "bow": 1})
        with self.assertRaises(Unavailable):
            p.act("qianxiao", "start", "bakery", 1)
        p.act("qianxiao", "use", "bow", 2)
        self.assertEqual(p.love, 100)
        self.assertFalse(p.can_use(SHOP["bow"]))
        p.act("qianxiao", "use", "bun", 3)
        self.assertEqual(p.energy, 26)
        p.recover(6000)
        with self.assertRaises(Unavailable):
            p.act("qianxiao", "use", "bun", 6001)
        self.assertEqual(p.inventory["bun"], 1)

    def test_job_weights_unlocks_and_caps(self):
        p = Profile(updated=0, skills={"craft": 6})
        self.assertEqual([p.quote(JOBS[k]).skill_bonus for k in ("bakery", "art", "radio")], [10, 4, 0])
        with self.assertRaises(Unavailable):
            p.act("qianxiao", "start", "cake", 0)
        self.assertIn("解锁庆典蛋糕师", p.gain("craft", 3))
        p.act("qianxiao", "start", "cake", 0)
        self.assertEqual(p.wages, 52)
        p.gain("craft", 999)
        self.assertEqual(p.level("craft"), 10)
        self.assertEqual(p.agreed().pay, 52)
        for key, job in JOBS.items():
            self.assertNotEqual(job.primary, job.secondary)
            start = 3 * max(job.level, 3)
            q = Profile(updated=0, skills={job.primary: start, job.secondary: 3})
            self.assertEqual(q.quote(job).skill_bonus, start // 3 * 5 + 2)
            q.act("qingxue", "start", key, 0)
            q.act("qingxue", "claim", key, q.due)
            self.assertEqual(q.skills[job.primary], start + job.xp)

    def test_tier_perks_and_contract_lock(self):
        for tier, expected in zip(
            BONDS,
            [
                (120, 32, 1200, 3),
                (126, 32, 1200, 3),
                (132, 29, 1200, 3),
                (138, 29, 1080, 3),
                (144, 29, 1080, 4),
            ],
        ):
            p = Profile(updated=0, love=tier.threshold)
            p.act("qingxue", "start", "radio", 0)
            p.love = 100
            self.assertEqual((p.wages, 100 - p.energy, p.due, p.agreed().xp), expected)
            p.act("qingxue", "claim", "radio", p.due)
            self.assertEqual(p.skills["voice"], expected[3])
        p = Profile(updated=0, love=50, energy=7)
        p.act("qingxue", "start", "bakery", 0)
        self.assertEqual(p.energy, 0)

    def test_old_save_in_progress(self):
        old = dict(
            updated=self.now + 30,
            coins=27,
            energy=85,
            love=100,
            inventory={"milk": 2},
            job="bakery",
            due=self.now + 30,
            wages=18,
            touch_at=self.now + 100,
        )
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO profiles VALUES (?, ?)", ("qianxiao", json.dumps(old)))
        db.close()
        p = self.store.read()["qianxiao"]
        self.assertEqual((p.agreed().seconds, p.agreed().pay, p.skills), (30, 18, {}))
        self.now += 30
        self.store.perform("qianxiao", "claim", "bakery")
        q = self.store.read()["qianxiao"]
        self.assertEqual((q.coins, q.inventory, q.love, q.skills), (45, {"milk": 2}, 100, {"craft": 1}))

    def test_memory_round_daily_rewards_and_midnight(self):
        pet = "qianxiao"
        act = lambda a, k="": self.store.perform(pet, a, k)
        act("start", "bakery")
        self.now += 30
        act("claim", "bakery")
        act("buy", "bun")
        act("use", "bun")
        with self.assertRaises(Unavailable):
            act("chest")
        for _ in range(4):
            act("train", "ideas")
            deck = self.store.read()[pet].game["deck"]
            for key in sorted(set(deck)):
                pair = [i for i, c in enumerate(deck) if c == key]
                act("flip", pair[0])
                self.assertEqual(LifeStore(self.path, lambda: self.now).read()[pet].game["open"], pair[:1])
                with self.assertRaises(Unavailable):
                    act("flip", pair[0])
                act("flip", pair[1])
            with self.assertRaises(Unavailable):
                act("flip", 0)
        p = self.store.read()[pet]
        self.assertEqual((p.wins, p.coins, p.level("ideas"), p.chest_ready), (3, 95, 3, True))
        act("chest")
        with self.assertRaises(Unavailable):
            act("chest")
        self.now += 86400
        p = self.store.read()[pet]
        self.assertEqual((p.wins, p.tasks, p.collected, p.coins, p.love), (0, [], False, 130, 4))
        self.assertEqual(self.store.read()["qingxue"].skills, {})

    def test_training_stock_limit_and_food_preferences(self):
        p = Profile(updated=0, coins=100, skills={"voice": 28})
        p.act("qingxue", "buy", "songbook", 1)
        with self.assertRaises(Unavailable):
            p.act("qingxue", "buy", "songbook", 1)
        self.assertEqual(p.coins, 55)
        p.act("qingxue", "use", "songbook", 1)
        self.assertEqual(p.skills["voice"], 30)
        for key, pet, love in (("rice", "qingxue", 2), ("soda", "qingxue", 6), ("mousse", "qianxiao", 8)):
            p = Profile(updated=0, energy=0)
            p.act(pet, "buy", key, 1)
            p.act(pet, "use", key, 1)
            self.assertEqual((p.love, p.energy, p.tasks), (love, SHOP[key].energy, ["use"]))

    def test_activity_catalog_and_sprites(self):
        from life_panel import illustrations
        from pet_life import GAMES, JOB_PAGES, SHOP_PAGES

        icons = illustrations()
        for catalog, pages, size in ((JOBS, JOB_PAGES, 56), (SHOP, SHOP_PAGES, 76)):
            self.assertCountEqual(list(catalog), [key for page in pages.values() for key in page])
            for key in catalog:
                self.assertIsNotNone(icons[key, size].getbbox())
        for _, art, _ in GAMES.values():
            self.assertIsNotNone(icons[art, 76].getbbox())
        for pet in ("qingxue", "qianxiao"):
            for suffix in ["target", *map(str, range(8))]:
                self.assertEqual(icons[pet + suffix, 96].size, (96, 96))

    def test_training_items_and_unlocks(self):
        for key, item in SHOP.items():
            if not item.skill:
                continue
            skill = item.skill
            p = Profile(updated=0, skills={skill: 15}, love=100)
            job = next(k for k, j in JOBS.items() if j.primary == skill and j.level == 6)
            with self.assertRaises(Unavailable):
                p.act("qingxue", "start", job, 1)
            p.act("qingxue", "buy", key, 1)
            self.assertIn(JOBS[job].name, p.act("qingxue", "use", key, 1))
            self.assertEqual((p.coins, p.level(skill), p.inventory[key], p.tasks), (15, 6, 0, []))
            p.act("qingxue", "start", job, 1)
            p.coins = 90
            p.act("qingxue", "buy", key, 1)
            p.gain(skill, 100)
            for action in ("buy", "use"):
                with self.assertRaises(Unavailable):
                    p.act("qingxue", action, key, 1)
            self.assertEqual((p.coins, p.inventory[key]), (45, 1))

    def test_game_modes_share_daily_reward(self):
        p = Profile(updated=0)

        def act(action, key):
            return p.act("qingxue", action, key, 1)

        with patch("pet_life.random.sample", return_value=[0, 1, 3, 6]):
            act("lights", "ideas")
        for i in (6, 3, 1, 0):
            act("flip", i)
        self.assertEqual(p.game["result"], "win")
        act("slide", "voice")
        self.assertEqual(sorted(p.game["board"]), list(range(9)))
        p.game["board"] = [0, 1, 2, 3, 4, 5, 6, 8, 7]
        with self.assertRaises(Unavailable):
            act("flip", 0)
        self.assertEqual(p.game["turns"], 0)
        act("flip", 8)
        self.assertEqual(p.game["result"], "win")
        for mistakes in (2, 1, 0):
            act("math", "craft")
            for i in range(6):
                options = p.game["choices"]
                self.assertEqual(len(set(options)), 4)
                act("flip", (options.index(p.game["answer"]) + int(i < mistakes)) % 4)
            self.assertEqual(p.game["result"], "loss" if mistakes > 1 else "win")
        self.assertEqual((p.wins, p.coins, p.tasks), (3, 90, ["win"]))
        self.assertEqual(p.records, {"lights": 4, "slide": 1, "math": 6})
        self.assertEqual(p.skills, {"ideas": 3, "voice": 3, "craft": 3})

    def test_new_games_persist_and_expire(self):
        for mode, limit in (("lights", 12), ("slide", 60)):
            self.store.perform("qianxiao", mode, "voice")
            game = LifeStore(self.path, lambda: self.now).read()["qianxiao"].game
            p = Profile(updated=0, game=game)
            p.game["turns"] = limit - 1
            if mode == "slide":
                p.game["board"] = [0, 1, 2, 3, 4, 5, 6, 8, 7]
            p.act("qianxiao", "flip", 6, 1)
            self.assertEqual((p.game["result"], p.wins), ("loss", 0))
            self.store.perform("qianxiao", "quit", "")

    def test_puzzle_help_undo_and_rewards(self):
        for mode in ("lights", "slide"):
            pet = "qianxiao"

            def act(action, key=""):
                return self.store.perform_with_profile(pet, action, key)[1]

            p = act(mode, "voice")
            start = p.game["board"]
            with self.assertRaises(Unavailable):
                act("undo")
            p = act("hint")
            p = act("flip", p.game["hint"])
            self.assertNotIn("hint", p.game)
            p = act("undo")
            self.assertEqual((p.game["turns"], p.game["board"]), (0, start))
            for _ in range(15):
                p = act("hint")
                p = act("flip", p.game["hint"])
                if p.game["result"]:
                    break
            self.assertEqual(p.game["result"], "win")
            self.assertNotIn(mode, p.records)
            for action in ("undo", "hint"):
                with self.assertRaises(Unavailable):
                    act(action)
        self.assertEqual((p.wins, p.coins, p.skills), (2, 80, {"voice": 6}))

    def test_personal_best_and_stale_window(self):
        pet = "qingxue"
        self.store.perform(pet, "math", "ideas")
        g = self.store.read()[pet].game
        self.store.perform(pet, "flip", g["choices"].index(g["answer"]))
        with self.assertRaises(Unavailable):
            self.store.perform_with_profile(pet, "flip", 0, g)
        for mistakes in (1, 0, 1):
            g = self.store.read()[pet].game
            if g["result"]:
                self.store.perform(pet, "math", "ideas")
                g = self.store.read()[pet].game
            for i in range(g["turns"], 6):
                g = self.store.read()[pet].game
                answer = g["choices"].index(g["answer"])
                self.store.perform(pet, "flip", (answer + int(i == 5 and mistakes)) % 4)
            self.assertEqual(self.store.read()[pet].game["result"], "win")
        self.now += 86400
        self.assertEqual(self.store.read()[pet].records, {"math": 6})
        self.assertFalse(self.store.read()["qianxiao"].records)

    def test_out_of_turns_no_reward(self):
        p = Profile(updated=0)
        p.act("qingxue", "train", "voice", 1)
        del p.game["mode"]  # save from before game selection
        first = p.game["deck"][0]
        other = next(i for i, k in enumerate(p.game["deck"]) if k != first)
        for _ in range(12):
            p.act("qingxue", "flip", 0, 1)
            p.act("qingxue", "flip", other, 1)
        self.assertEqual((p.game["result"], p.coins, p.skills), ("loss", 60, {}))
        p.act("qingxue", "train", "craft", 2)
        self.assertEqual(p.game["turns"], 0)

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
