"""Windows smoke tests without an actual window, global input or config changes."""

import random
import runpy
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np


def test_patrol():
    random.seed(19)
    module = runpy.run_path(str(Path(__file__).with_name("qianxiao_desktop_pet.pyw")))
    cls = module["QianxiaoPetApp"]
    with patch.object(cls, "_load_config"), patch.object(cls, "_save_config"):
        p = cls()
        try:
            p._work_area = lambda x, y: (0, 0, 1920, 1040)
            p._poll_global_input = lambda now: None
            frames = []
            p._upload_layered = frames.append
            p._handle_command(4001)
            before = p.pos_y + p.foot_y_canvas
            p._handle_command(2022)
            assert p.roaming and p.pos_y + p.foot_y_canvas == before
            for scale in (3001, 3002, 3003, 3004):
                before = p.pos_y + p.foot_y_canvas
                p._handle_command(scale)
                assert abs(p.pos_y + p.foot_y_canvas - before) < 0.001
                for outfit in (2041, 2042, 2043):
                    p._handle_command(outfit)
                    for cmd in (1001, 1002, 1003, 1005, 1008):
                        p._handle_command(cmd)
                        p.state_t = 0.15
                        p._tick()
                        data = frames.pop()
                        rgba = np.frombuffer(data, dtype=np.uint8).reshape(p.canvas_h, p.canvas_w, 4)
                        assert rgba[0, 0, 3] == 0
                        assert rgba[:, :, 3].max() == 255
                        if cmd == 1001:
                            rows = np.where(rgba[:, :, 3] > 80)[0]
                            assert abs(rows.max() - p.foot_y_canvas) < 4
            p._handle_command(2011)
            p._handle_command(1008)
            x = p.pos_x
            for _ in range(30):
                p._advance(time.perf_counter(), 1 / 60)
            assert abs(x - p.pos_x) > 15
            p.last_input_t = time.perf_counter()
            p._tick()
            assert p.deck_alpha > 0 and p.patrol_target_x is None
            assert p._advance(time.perf_counter(), 0.01) == "working"
            p._handle_command(2001)
            p._choose_next_autonomous_state()
            assert p.state == "idle" and not p.cfg["auto_patrol"]
            p.pos_y = 100
            p._handle_command(2013)
            assert p.falling
            for _ in range(100):
                p._advance(time.perf_counter(), 1 / 60)
            assert p.pos_y + p.foot_y_canvas == 1040
            p.pos_y = 80
            with patch("patrol.get_visible_window_tops", return_value=[(0, 600, 1920, 980)]):
                p._handle_command(2012)
                for _ in range(100):
                    p._advance(time.perf_counter(), 1 / 60)
                assert p.pos_y + p.foot_y_canvas == 600
            p._handle_command(2021)
            p._tick()
            assert not p.roaming and len(frames[-1]) == p.canvas_w * p.canvas_h * 4
        finally:
            p._cleanup_gdi()


if __name__ == "__main__":
    test_patrol()
    print("Patrol smoke test passed.")
