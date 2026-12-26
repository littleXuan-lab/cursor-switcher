"""Run with Python on Windows. Doesn't create a window or change cursor settings."""
import random
from pathlib import Path

from PIL import ImageFont

from bongo_desk_mode import BongoDeskRenderer


def test_qianxiao():
    assets = Path(__file__).resolve().parent / "bongo_assets"
    random.seed(17)
    fonts = [ImageFont.truetype("msyh.ttc", size) for size in (13, 10, 9)]
    renderer = BongoDeskRenderer(str(assets), None, *fonts)
    # Idle skips only redraws. Input and blinking must wake the very next tick.
    assert renderer.should_draw(1.0, False)
    assert not renderer.should_draw(1.016, False)
    assert renderer.should_draw(1.032, True)
    assert renderer.should_draw(1.048, False)
    assert renderer.should_draw(2.0, False)
    assert not renderer.should_draw(2.016, False)
    renderer.live2d.phys.eye_open_L = 0.75
    assert renderer.should_draw(2.032, False)
    renderer.live2d.phys.eye_open_L = 1.0
    cases = [
        ("pink_coat", "sakura", "calm", 1.0),
        ("xmas_snow", "cafe", "wink", 1.5),
        ("berry_maid", "midnight", "happy", 0.75),
        ("pink_coat", "ice", "smash", 1.25),
        ("xmas_snow", "matcha", "flustered", 1.0),
    ]
    for i, (outfit, skin, expression, scale) in enumerate(cases):
        renderer.set_outfit(outfit)
        renderer.set_skin(skin)
        renderer.set_scale(scale)
        assert renderer.live2d.outfit_id == outfit
        assert renderer.skin_id == skin
        now = 10.0 + i * 3
        if i > 1:
            renderer.notify_key_hit(65, "L", now, 3)
            renderer.notify_key_hit(74, "R", now, 3)
        for _ in range(5):
            now += 1 / 60
            renderer.step_physics(1 / 60, now, 0.2, -0.1, 2, False, expression)
        frame = renderer.render_pil(
            now=now, key_glow={}, lmb_down=False, rmb_down=False,
            lmb_glow_until=0, rmb_glow_until=0, last_key_label="", last_key_until=0,
            total_hits=0, kps=0, bubble_text="", bubble_alpha=0, forced_expr=expression,
        )
        assert frame.size == (round(360 * scale), round(332 * scale))
        assert frame.getpixel((0, 0))[3] == 0
        assert frame.getpixel((round(184 * scale), round(146 * scale)))[3] > 240


if __name__ == "__main__":
    test_qianxiao()
    print("Qianxiao smoke test passed.")
