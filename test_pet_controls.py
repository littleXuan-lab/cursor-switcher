"""Windows UI regression tests. Intercept outgoing commands before they reach either pet."""
import gc
import threading
import time
import tkinter as tk
import unittest
from unittest.mock import call, patch

import app
import pet_bridge as pb


class PetControlsTest(unittest.TestCase):
    def setUp(self):
        # Build the actual controls without starting pets or loading the user's cursor settings.
        ui = app.CursorSwitcherApp.__new__(app.CursorSwitcherApp)
        tk.Tk.__init__(ui)
        ui.withdraw()
        self.addCleanup(self.close)
        self.ui = ui
        ui.current_view = "pet"
        ui._nav_btns = {"pet": tk.Button(ui)}
        ui.status_label = tk.Label(ui)
        ui.pet_page = tk.Frame(ui)
        for name, value in (("get_pet_hwnd", 101), ("qianxiao_hwnd", 102),
                            ("is_bundled_pet_responsive", True)):
            stub = patch.object(pb, name, return_value=value)
            stub.start()
            self.addCleanup(stub.stop)
        configs = {
            "qingxue": dict(pet_view="bongo_desk", outfit_id="maid", scale=1, desk_skin="midnight"),
            "qianxiao": dict(pet_view="full_pet", outfit_id="berry_maid", scale=1.25, desk_skin="ice"),
        }
        cfg = patch.object(pb, "read_pet_config", side_effect=configs.__getitem__)
        cfg.start()
        self.addCleanup(cfg.stop)
        ping = patch.object(pb.user32, "SendMessageTimeoutW", side_effect=self.ping)
        ping.start()
        self.addCleanup(ping.stop)
        post = patch.object(pb.user32, "PostMessageW", return_value=1)
        self.post = post.start()
        self.addCleanup(post.stop)
        ui._init_pet_state()
        ui._build_pet_page()
        for worker in ui._pet_workers.values():
            self.addCleanup(worker.shutdown)
        self.addCleanup(self.cancel_callbacks)
        ui._refresh_pet_ui()

    def close(self):
        self.ui.destroy()
        del self.ui
        gc.collect()

    def cancel_callbacks(self):
        for callback in self.ui.tk.call("after", "info"):
            self.ui.after_cancel(callback)

    def wait_for_result(self):
        deadline = time.monotonic() + 3
        while self.ui._latest_pet_job is not None:
            self.assertLess(time.monotonic(), deadline)
            self.ui.update()
            time.sleep(0.005)

    @staticmethod
    def ping(hwnd, message, wp, lp, flags, timeout, result):
        result._obj.value = 0x5151
        return 1

    def test_target_switch_and_state_refresh(self):
        ui = self.ui
        ui.pet_selectors["qianxiao"].invoke()
        ui._refresh_pet_ui()
        self.post.assert_not_called()
        self.assertEqual(set(ui._outfit_btns), {"pink_coat", "xmas_snow", "berry_maid"})
        self.assertEqual(ui._pet_scale_btns[1.25].cget("bg"), app.PRIMARY)
        self.assertEqual(ui._pet_view_btns["bongo_desk"].cget("bg"), app.PRIMARY)
        self.assertEqual(ui.qianxiao_modes["full_pet"].cget("bg"), app.PRIMARY)
        ui.qianxiao_modes["full_pet"].invoke()
        ui._pet_scale_btns[1.5].invoke()
        self.wait_for_result()
        ui._pet_view_btns["bongo_desk"].invoke()
        self.wait_for_result()
        self.assertIn("敲键盘桌台", ui.status_label.cget("text"))
        ui._pet_scale_btns[1.25].invoke()
        self.wait_for_result()
        self.assertEqual(self.post.call_args_list, [
            call(102, pb.WM_COMMAND, 2022, 0), call(102, pb.WM_COMMAND, 3004, 0),
            call(101, pb.WM_COMMAND, 2021, 0), call(101, pb.WM_COMMAND, 3003, 0),
        ])

    def test_slow_launch_does_not_block_selection_or_retarget_queued_commands(self):
        ui = self.ui
        gate = threading.Event()
        started = threading.Event()
        ui._select_pet("qianxiao")
        original = ui._outfit_btns["pink_coat"]

        def slow_pet(*commands):
            started.set()
            return gate.wait(3)

        with patch.object(pb, "control_qianxiao", side_effect=slow_pet) as send:
            try:
                original.invoke()
                self.assertTrue(started.wait(1))
                self.assertFalse(ui._latest_pet_job.done())
                ui._skin_btns["ice"].invoke()
                pending = ui._latest_pet_job
                ui._select_pet("qingxue")
                ui._skin_btns["ice"].invoke()
                self.wait_for_result()
                self.post.assert_called_once_with(101, pb.WM_COMMAND, 2031, 0)
                self.assertFalse(pending.done())
            finally:
                gate.set()
            self.assertTrue(pending.result(timeout=1))
            self.assertEqual(send.call_args_list, [call(2041), call(2032)])
        ui._select_pet("qianxiao")
        self.assertIs(original, ui._outfit_btns["pink_coat"])

    def test_all_right_panel_commands(self):
        ui = self.ui
        for key, hwnd, outfits, skins in (
            ("qianxiao", 102, [2041, 2042, 2043], [2032, 2033, 2031, 2034, 2035]),
            ("qingxue", 101, list(range(2041, 2048)), [2031, 2032, 2033, 2034, 2035]),
        ):
            self.post.reset_mock()
            ui.pet_selectors[key].invoke()
            for group in (ui._outfit_btns, ui._skin_btns, ui._pet_scale_btns,
                          ui._action_btns, ui._toggle_btns):
                for button in group.values():
                    button.invoke()
            self.wait_for_result()
            expected = outfits + skins + [3001, 3002, 3003, 3004, 1002, 1003, 1005, 1008, 4001,
                                          2002, 2003, 2004, 2006, 2008, 2007]
            self.assertEqual(self.post.call_args_list,
                             [call(hwnd, pb.WM_COMMAND, cmd, 0) for cmd in expected])


if __name__ == "__main__":
    unittest.main()
