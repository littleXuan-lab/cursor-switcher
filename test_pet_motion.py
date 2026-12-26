"""Behavior checks using a simulated clock and cursor, without OS input or a live window."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from pet_motion import PetMotion


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.motion = PetMotion("qingxue", 100)
        self.phys = SimpleNamespace(motion=None)
        self.pet = SimpleNamespace(
            cfg={"scale": 1, "eye_tracking": True, "keymap_enabled": True},
            canvas_w=360,
            bubble_pad=64,
            pos_x=0,
            pos_y=0,
            mouse_down=False,
            dragging=False,
            last_input_t=0,
            prev_lmb=False,
            prev_rmb=False,
            prev_vks_down=set(),
            desk_expr_until=0,
            state="idle",
            landing_hold=0,
            falling=False,
            bubble_until=0,
            bongo_desk=SimpleNamespace(live2d=SimpleNamespace(phys=self.phys)),
            set_state=Mock(),
            show_bubble=Mock(),
        )

    def tick(self, t, x=500, y=100, desk=True, moved=False):
        self.motion.update(self.pet, 100 + t, 1 / 60, (x, y), moved, desk)

    def test_head_cheek_and_ordinary_click_at_every_scale(self):
        for pet in ("qingxue", "qianxiao"):
            m = PetMotion(pet, 100)
            for scale in (0.75, 1, 1.25, 1.5):
                self.pet.cfg["scale"] = scale
                self.pet.pos_x, self.pet.pos_y = -650, 150
                for desk in (True, False):
                    self.pet.canvas_w = 360 * scale if desk else 276
                    for y, kind in ((90, "pat"), (155, "poke"), (245, None)):
                        dy = y * scale if desk else 64 + scale * (y - 65) / 1.22
                        self.pet.down_screen = (-650 + self.pet.canvas_w / 2, 150 + dy)
                        self.assertEqual(m.click(self.pet, 101, desk), bool(kind))
                        if kind:
                            self.assertEqual(m.kind, kind)
                            if not desk:
                                self.pet.set_state.assert_called_with(
                                    "waving" if kind == "pat" else "jumping", 1.25
                                )

    def test_hover_greets_once_no_speech(self):
        self.tick(1, 210, moved=True)
        self.tick(1.2, 210)
        self.assertFalse(self.motion.kind)
        self.tick(1.6, 210)
        self.assertEqual(self.motion.kind, "hello")
        self.tick(2.1, 210)
        self.assertEqual(self.motion.expression, "wink")
        self.tick(4, 210)
        self.assertIsNone(self.motion.expression)
        self.tick(5, 500, moved=True)
        self.tick(6, 210, moved=True)
        self.tick(7, 210)
        self.assertEqual(self.motion.start, 101.6)
        self.pet.show_bubble.assert_not_called()

    def test_strokes_require_reversal_and_respect_tracking(self):
        for tracking in (False, True):
            self.pet.cfg["eye_tracking"] = tracking
            self.tick(1, 130, moved=True)
            self.tick(1.13, 215, moved=True)
            self.assertNotEqual(self.motion.kind, "pat")
            self.tick(1.28, 159, moved=True)
            self.assertEqual(self.motion.kind == "pat", tracking)
            if not tracking:
                self.assertEqual(self.motion.gaze(0.9, 0.6, False), (0, 0))
        self.tick(1.52, 214, moved=True)
        self.assertEqual(self.motion.start, 101.28)
        self.assertAlmostEqual(self.motion.lids, 1)

    def test_doze_and_wake_on_input(self):
        self.tick(80)
        self.assertGreater(self.motion.lids, 0)
        self.tick(92)
        self.assertTrue(self.motion.sleeping and self.motion.rest_hand)
        self.assertEqual(self.motion.lids, 1)
        self.tick(93, moved=True)
        self.assertEqual(self.motion.kind, "wake")
        self.tick(185)
        self.pet.last_input_t = 286
        self.tick(186)
        self.assertFalse(self.motion.sleeping)
        self.assertIsNone(self.motion.expression)
        self.assertEqual(self.motion.lids, 0)
        self.assertFalse(self.motion.rest_hand)

    def test_drag_takes_priority_then_soft_landing(self):
        self.pet.dragging = self.pet.mouse_down = True
        self.tick(1, 120, moved=True)
        self.tick(1.1, 200, moved=True)
        self.assertEqual(self.motion.kind, "drag")
        self.assertGreater(self.motion.drag_swing, 0)
        self.pet.dragging = self.pet.mouse_down = False
        self.tick(1.3, 190)
        self.assertEqual(self.motion.kind, "drop")
        self.tick(1.4, 190)
        self.assertGreater(self.motion.lift, 0)

    def test_patrol_respects_current_action_and_detaches_desk_motion(self):
        self.tick(95)
        self.assertIs(self.phys.motion, self.motion)
        self.pet.state = "run_left"
        self.tick(96, 180, desk=False, moved=True)
        self.tick(97, 180, desk=False)
        self.pet.set_state.assert_not_called()
        self.assertIsNone(self.phys.motion)
        self.pet.state = "idle"
        self.tick(112, 180, desk=False, moved=True)
        self.tick(112.6, 180, desk=False)
        self.pet.set_state.assert_called_once_with("waving", 1.3)
