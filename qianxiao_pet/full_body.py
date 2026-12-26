"""Articulated Qianxiao patrol renderer. Positions use the desk rig's 360-unit width."""

import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from live2d_rig import premul_over_u8, to_premul_u8, warp_affine_pm

# Atlas slots, each containing a front boot, a turned boot and a relaxed arm.
SLOTS = {
    "pink_coat": (0, 250, 500),
    "xmas_snow": (500, 748, 1000),
    "berry_maid": (1000, 1270, 1536),
}
SOLE = 440


class FullBody:
    def __init__(self, rig):
        self.rig = rig
        with Image.open(Path(rig.assets_dir) / "patrol_parts.png") as atlas:
            self.atlas = np.array(atlas.convert("RGBA"))
        self.cache_key = None

    def _part(self, x0, y0, x1, y1, width, height):
        rgba = self.atlas[y0:y1, x0:x1].copy()
        alpha = rgba[:, :, 3]
        x, y, w, h = cv2.boundingRect((alpha > 100).astype(np.uint8))
        alpha[:] = np.clip((alpha.astype(float) - 14) * 255 / 230, 0, 255)
        pm = to_premul_u8(rgba[y : y + h, x : x + w])
        return cv2.resize(
            pm, (round(width * self.k), round(height * self.k)), interpolation=cv2.INTER_AREA
        )

    def _prepare(self, scale):
        rig = self.rig
        key = (scale, rig.outfit_id)
        if key == self.cache_key:
            return
        # The existing head, iris and hand layers stay at desk resolution.
        self.k = rig.sc
        self.zoom = scale * 0.45 / self.k
        left, split, right = SLOTS[rig.outfit_id]
        self.front = self._part(left, 0, split, 595, 43, 158)
        self.side = self._part(split, 0, right, 595, 48, 158)
        self.sleeve = self._part(left, 595, right, 1024, 51, 112)
        self.laptop = self._make_laptop(rig.outfit_id)
        self.cache_key = key

    def _make_laptop(self, outfit):
        ink = "#513955"
        lid, edge = {
            "pink_coat": ("#ffd3e1", "#da8eac"),
            "xmas_snow": ("#eb96a2", "#b94a67"),
            "berry_maid": ("#dbc2ed", "#a282bd"),
        }[outfit]
        tile = Image.new("RGBA", (336, 188))
        d = ImageDraw.Draw(tile)
        d.rounded_rectangle((16, 6, 320, 174), 20, fill=edge, outline=ink, width=8)
        d.rounded_rectangle((24, 14, 312, 151), 14, fill=lid)
        d.line((42, 20, 281, 20), fill="#fff7ed", width=5)
        d.rounded_rectangle((2, 161, 333, 185), 10, fill=edge, outline=ink, width=7)
        d.rounded_rectangle((134, 160, 202, 171), 5, fill=ink)
        for x in (155, 181):
            d.ellipse((x - 17, 65, x + 17, 99), fill="#fff9f4")
        d.polygon([(139, 87), (197, 87), (168, 118)], fill="#fff9f4")
        for x, y, size in [(56, 54, 12), (76, 72, 6), (272, 128, 10)]:
            d.polygon(
                [
                    (x - size, y),
                    (x - 3, y - 3),
                    (x, y - size * 1.5),
                    (x + 3, y - 3),
                    (x + size, y),
                    (x + 3, y + 3),
                    (x, y + size * 1.5),
                    (x - 3, y + 3),
                ],
                fill="white",
            )
        return cv2.resize(
            to_premul_u8(np.asarray(tile)),
            (round(168 * self.k), round(94 * self.k)),
            interpolation=cv2.INTER_AREA,
        )

    def render(
        self,
        width,
        height,
        foot_y,
        scale,
        action,
        elapsed,
        now,
        expression,
        overlay=None,
        tap_side="",
        tap=0.0,
    ):
        self._prepare(scale)
        rig, k = self.rig, self.k
        phys = rig.phys
        # A stride advances two alternating contacts at 148 screen pixels/sec.
        facing = {"run_left": -1, "run_right": 1}.get(action, 0)
        phase = elapsed * math.tau * 1.6
        stride = math.sin(phase)
        hop = action == "jumping"
        air = math.sin(math.pi * min(elapsed / 0.62, 1)) if hop else 0
        if action == "held":
            air = 0.45
        bounce = -9 * math.cos(phase) ** 2 if facing else 0
        bounce += -58 * air + (10 if action == "landing" else 0)
        breath = math.sin(now * 2.4) * 2
        lean = facing * 8
        if action == "review":
            lean = 9 * math.sin(now * 2)
        typing = action == "working"
        if typing:
            bounce += tap * 4
        # Work at rig resolution for clean small-size outlines. Leave space above for jumping.
        buf = np.zeros((round(540 * k), round(400 * k), 4), np.uint8)

        def draw(part, anchor, target, angle=0, mirror=False, sy=1):
            a = math.radians(angle)
            c, s = math.cos(a), math.sin(a)
            rot = np.float32([[c, -s], [s, c]]) @ np.diag([-1 if mirror else 1, sy])
            tx, ty = target
            dest = np.array([tx + 20, ty + 80]) * k
            matrix = np.column_stack((rot, dest - rot @ np.array(anchor)))
            # Warp just the projected part, including a margin for bilinear filtering.
            h, w = part.shape[:2]
            center = rot @ (w * 0.5, h * 0.5) + matrix[:, 2]
            radius = np.abs(rot) @ (w * 0.5 + 1, h * 0.5 + 1)
            x0, y0 = np.maximum(0, np.floor(center - radius)).astype(int)
            x1, y1 = np.minimum(buf.shape[1::-1], np.ceil(center + radius)).astype(int)
            if x0 >= x1 or y0 >= y1:
                return
            matrix[:, 2] -= (x0, y0)
            layer = warp_affine_pm(part, matrix, (x1 - x0, y1 - y0))
            premul_over_u8(buf[y0:y1, x0:x1], layer)

        root = (180 * k, 196 * k)
        tilt = phys.head_z + facing * 3
        if action == "waiting":
            tilt += 7
        if action == "failed":
            tilt -= 9
        neck = (180 + lean + phys.head_x * 2, 196 + bounce + breath + phys.head_y * 2)
        draw(rig.s_back_hair_pm, root, neck, tilt * 0.45 + phys.hair_sway * 0.38 - facing * 5)

        # Swing from the hips. A planted boot reaches the floor while its partner lifts.
        for side in (-1, 1):
            leg = self.side if facing else self.front
            hip_x = 180 + side * (9 if facing else 23)
            hip_y = 294 + bounce
            angle = -side * (facing * stride * 20 if facing else air * 18)
            lift = max(0, side * math.cos(phase)) * 30 if facing else 0
            reach = SOLE - hip_y - lift
            if air:
                reach = 146 - air * 13
            leg_scale = (reach - abs(math.sin(math.radians(angle))) * 15) / (
                146 * math.cos(math.radians(angle))
            )
            draw(
                leg,
                (leg.shape[1] * 0.41 if facing else leg.shape[1] * 0.5, 12 * k),
                (hip_x, hip_y),
                angle,
                facing > 0,
                leg_scale,
            )

        draw(
            rig.s_full_torso_pm,
            root,
            (180 + lean * 0.55, 196 + bounce + breath),
            facing * 2,
            sy=1 - breath / 130,
        )
        for side, label in ((-1, "L"), (1, "R")):
            shoulder = (180 + side * 44 + lean * 0.55, 221 + bounce + breath)
            src = ((180 + side * 44) * k, 221 * k)
            if action == "waving" and side == -1:
                continue
            if typing:
                hit = tap if tap_side in (label, "S") else 0
                draw(rig.s_arms_pm["arm_" + label + "_down"], src, shoulder, side * (53 + hit * 9))
            else:
                swing = side * facing * stride * 22 if facing else 0
                angle = -side * (9 + air * 43 + 2 * math.sin(now * 2)) + swing
                draw(self.sleeve, (self.sleeve.shape[1] * 0.63, 16 * k), shoulder, angle, side == 1)
        head = rig._draw_live_eyes_mouth_blush_pm(rig.s_head_base_pm, expression)
        draw(head, root, neck, tilt)
        if action == "waving":
            draw(
                rig.s_arms_pm["arm_L_up"],
                (136 * k, 221 * k),
                (136, 221 + bounce + breath),
                -24 + 12 * math.sin(elapsed * 14),
            )
        if typing:
            draw(self.laptop, (self.laptop.shape[1] / 2, 0), (180, 279))
        w, h = round(buf.shape[1] * self.zoom), round(buf.shape[0] * self.zoom)
        small = cv2.resize(buf, (w, h), interpolation=cv2.INTER_AREA)
        out = np.zeros((height, width, 4), np.uint8)
        x, y = (width - w) // 2, foot_y - round((SOLE + 80) * k * self.zoom)
        out[y : y + h, x : x + w] = small
        if overlay is not None:
            premul_over_u8(out, to_premul_u8(np.asarray(overlay)))
        return cv2.cvtColor(out, cv2.COLOR_RGBA2BGRA).tobytes()
