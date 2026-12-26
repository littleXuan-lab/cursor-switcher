# -*- coding: utf-8 -*-
"""
Desktop Pet · 60 FPS Live2D 2.5D Rig, Physics Engine & Real Character Outfits!
- Continuous 60fps chest breathing (scaleY/scaleX/shoulder float)
- Real-time 2.5D cursor-tracking head turn (ParamAngleX/Y/Z + 3D perspective cheek foreshortening)
- True multi-plane depth parallax: Back Hair (-0.35x + wave-mesh sway) < Torso (0x) < Head (+1.0x) < Front Bangs (+1.45x + spring lag)
- Independent 60fps floating jewel irises inside clipped sclera masks (ParamEyeBallX/Y)
- Smooth continuous 0..1 eyelid closing/blinking/winking (ParamEyeLOpen / ParamEyeROpen)
- Real 2nd-order gravity pendulum on the dangling diamond hairpin crystal (around (103, 92))
- Dynamic lip-sync mouth & reactive anime blush
- 6 REAL semantic character outfits (Urban White/Blue, Midnight Cyber Black/Cyan, Sakura School Ribbon,
  Matcha Cream Hoodie, Crimson-Gold Festive Winter Coat, Starlight Violet Cyber) with 4x SSAA custom chest accessories!
"""

import json
import math
import os
import random
import time

import cv2
import numpy as np
from PIL import Image, ImageDraw

# A few hundred pixels per side. Thread dispatch costs more than the small warps.
cv2.setNumThreads(1)

RIG_N = 360  # Master Live2D rig resolution

# ---------------------------------------------------------------------------
# 6 Real Character Outfits (Semantic per-garment tailoring + custom accessories!)
# RGB tuples define target tint for:
#   jacket   (label 1 - white flight jacket -> re-shaded preserving original folds & cel shadows!)
#   stripe   (label 2 - cobalt stripes & inner standing collar)
#   inner    (label 3 - dark navy turtleneck & sleeve cuffs)
#   hairband (label 4 - crown ribbon hairband)
#   crystal  (dangling diamond gem hue target!)
# ---------------------------------------------------------------------------
OUTFIT_SKINS = {
    "chuxue": {
        "name":         "🧶 初雪 · 露肩麻花针织毛衣",
        "pack":         "chuxue",
        "recolor":      False,
        "accessory":    "none",
        "crystal_rgb":  None,
        "particle_col": (176, 232, 255),
    },
    "qingwan": {
        "name":         "⛵ 晴湾 · 冰蓝水手服 JK",
        "pack":         "qingwan",
        "recolor":      False,
        "accessory":    "none",
        "crystal_rgb":  (110, 210, 255),
        "particle_col": (148, 224, 255),
    },
    "maid": {
        "name":         "🖤 雪域女仆装（蕾丝发箍）",
        "pack":         "maid",
        "recolor":      False,
        "accessory":    "none",
        "crystal_rgb":  (124, 222, 255),
        "particle_col": (182, 234, 255),
    },
    "sakura_maid": {
        "name":         "🌸 樱雪草莓女仆装（樱粉发箍）",
        "pack":         "sakura_maid",
        "recolor":      False,
        "accessory":    "none",
        "crystal_rgb":  (255, 168, 206),
        "particle_col": (255, 192, 218),
    },
    "zhudeng": {
        "name":         "🏮 朱灯 · 国风红金冬袄",
        "pack":         "zhudeng",
        "recolor":      False,
        "accessory":    "none",
        "crystal_rgb":  (255, 212, 116),
        "particle_col": (255, 214, 140),
    },
    "urban": {
        "name":         "❄ 冰咖啡 · 都市白蓝飞行夹克",
        "recolor":      False,
        "accessory":    "none",
        "crystal_rgb":  None,
        "particle_col": (160, 232, 255),
    },
    "cyber": {
        "name":         "🌙 极夜黑青机能夹克",
        "recolor":      True,
        "jacket":       (52, 62, 82),
        "jacket_hi":    (88, 102, 130),
        "stripe":       (74, 218, 255),
        "inner":        (30, 36, 50),
        "hairband":     (32, 102, 128),
        "crystal_rgb":  (96, 236, 255),
        "accessory":    "cyber_badge",
        "particle_col": (110, 238, 255),
    },
}

# Migrate legacy jacket-only outfit IDs cleanly to their closest real non-jacket silhouettes
OUTFIT_LEGACY_ALIAS = {
    "sakura":    "sakura_maid",
    "matcha":    "chuxue",
    "crimson":   "zhudeng",
    "starlight": "maid",
}


def recolor_garment_body(body_rgba: np.ndarray, gmask: np.ndarray, outfit: dict, apply_accessory: bool = True) -> np.ndarray:
    """
    Re-tailor the character's jacket, stripes, turtleneck/cuffs & hairband while preserving 100% of
    her hand-drawn cel-shading folds, highlights, and dark #263449 ink contours!
    """
    if not outfit.get("recolor", False):
        return body_rgba.copy()

    out = body_rgba.copy()
    rgb = body_rgba[:, :, :3].astype(np.float32)
    lum = (0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]) / 255.0

    # Helper: map original garment brightness onto target [shadow -> base -> highlight] cleanly
    def paint_region(mask_bool, target_rgb, hi_rgb=None, lum_pivot=0.82, preserve_ink=True):
        if not np.any(mask_bool):
            return
        # Protect dark ink contour lines inside the mask (lum < 0.24 stays dark outline!)
        if preserve_ink:
            m = mask_bool & (lum > 0.22)
        else:
            m = mask_bool
        if not np.any(m):
            return
        t = np.array(target_rgb, dtype=np.float32)
        h = np.array(hi_rgb, dtype=np.float32) if hi_rgb is not None else np.clip(t * 1.18 + 14.0, 0, 255)
        sh = np.clip(t * 0.72, 0, 255)
        l_vals = lum[m]
        # Normalize local brightness around pivot so original 2-tone anime cel shadows stay razor sharp!
        rel = np.clip((l_vals - (lum_pivot - 0.30)) / 0.45, 0.0, 1.0)
        # Blend shadow -> base -> highlight
        low = rel < 0.55
        res = np.empty((len(l_vals), 3), dtype=np.float32)
        w_low = np.clip(rel[low] / 0.55, 0.0, 1.0)[:, None]
        w_hi = np.clip((rel[~low] - 0.55) / 0.45, 0.0, 1.0)[:, None]
        res[low] = sh[None, :] * (1.0 - w_low) + t[None, :] * w_low
        res[~low] = t[None, :] * (1.0 - w_hi) + h[None, :] * w_hi
        out[m, :3] = np.clip(np.round(res), 0, 255).astype(np.uint8)

    paint_region(gmask == 1, outfit["jacket"], outfit.get("jacket_hi"), lum_pivot=0.86)
    paint_region(gmask == 2, outfit["stripe"], None, lum_pivot=0.52)

    # Smooth matte knit shader for turtleneck & sleeve cuffs (label 3) -> zero rib speckle!
    m3 = (gmask == 3) & (lum > 0.12)
    if np.any(m3):
        t3 = np.array(outfit["inner"], dtype=np.float32)
        rel3 = np.clip((lum[m3] - 0.14) / 0.28, 0.0, 1.0)[:, None]
        # Crisp subtle knit rib contrast from 0.72x to 1.14x of target inner color
        res3 = np.clip(t3[None, :] * (0.72 + 0.42 * rel3), 0, 255)
        out[m3, :3] = np.round(res3).astype(np.uint8)

    paint_region(gmask == 4, outfit["hairband"], None, lum_pivot=0.40)

    # Composite custom hand-drawn cel-shaded outfit accessory onto her collar/chest ONLY on torso!
    acc = outfit.get("accessory", "none") if apply_accessory else "none"
    if acc != "none":
        pil = Image.fromarray(out, "RGBA")
        _draw_outfit_accessory(pil, acc)
        out = np.array(pil)
    return out


def recolor_crystal(crystal_rgba: np.ndarray, target_rgb) -> np.ndarray:
    """Re-tint the swinging diamond crystal pendant gem to match active outfit!"""
    if target_rgb is None:
        return crystal_rgba.copy()
    out = crystal_rgba.copy()
    rgb = crystal_rgba[:, :, :3].astype(np.float32)
    a = crystal_rgba[:, :, 3] > 20
    lum = (0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]) / 255.0
    # Only tint blue gem interior (exclude dark #263449 ink outline & bright white specular facets)
    is_gem = a & (rgb[:, :, 2] > rgb[:, :, 0] + 15.0) & (lum > 0.25)
    if np.any(is_gem):
        t = np.array(target_rgb, dtype=np.float32)
        l_v = np.clip(lum[is_gem], 0.2, 1.0)[:, None]
        # Preserve crystalline bright highlight facets
        new_c = np.where(l_v > 0.82, t * 0.45 + 255.0 * 0.55, t * (0.55 + 0.65 * l_v))
        out[is_gem, :3] = np.clip(np.round(new_c), 0, 255).astype(np.uint8)
    return out


def _draw_outfit_accessory(pil_rig: Image.Image, acc: str):
    """4x SSAA crisp hand-inked cel-shaded collar/chest accessories for each outfit (on 360x360 rig)."""
    ink = (38, 52, 73, 255)
    # Render accessory cleanly on a local 140x120 4x supersampled canvas centered at (180, 224)
    ox, oy = 110, 180
    lw, lh = 140, 100
    ss = 4
    buf = Image.new("RGBA", (lw * ss, lh * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(buf)
    cx, cy = (180 - ox) * ss, (214 - oy) * ss  # right under her chin on the turtleneck collar!

    if acc == "sakura_bow":
        # Adorable anime school-uniform sakura-pink ribbon bow with twin tails!
        pink = (246, 128, 174, 255)
        pink_sh = (212, 88, 138, 255)
        pink_hi = (255, 176, 208, 255)
        # Ribbon tails
        ltail = [(cx - 3 * ss, cy + 4 * ss), (cx - 14 * ss, cy + 22 * ss), (cx - 6 * ss, cy + 25 * ss), (cx + 1 * ss, cy + 6 * ss)]
        rtail = [(cx + 3 * ss, cy + 4 * ss), (cx + 14 * ss, cy + 22 * ss), (cx + 6 * ss, cy + 25 * ss), (cx - 1 * ss, cy + 6 * ss)]
        for tpts in (ltail, rtail):
            d.polygon(tpts, fill=pink_sh)
            d.line(tpts + [tpts[0]], fill=ink, width=int(2.2 * ss), joint="curve")
        # Left & Right puffy bow wings
        lwing = [(cx, cy), (cx - 19 * ss, cy - 9 * ss), (cx - 21 * ss, cy + 7 * ss), (cx, cy + 5 * ss)]
        rwing = [(cx, cy), (cx + 19 * ss, cy - 9 * ss), (cx + 21 * ss, cy + 7 * ss), (cx, cy + 5 * ss)]
        for wpts in (lwing, rwing):
            d.polygon(wpts, fill=pink)
            d.line(wpts + [wpts[0]], fill=ink, width=int(2.4 * ss), joint="curve")
        # Bow center knot + pearl highlight
        d.rounded_rectangle([cx - 5.5 * ss, cy - 4.5 * ss, cx + 5.5 * ss, cy + 6.5 * ss], radius=3 * ss, fill=pink_hi, outline=ink, width=int(2.2 * ss))
        d.ellipse([cx - 2 * ss, cy - 1 * ss, cx + 2 * ss, cy + 3 * ss], fill=(255, 250, 252, 255))

    elif acc == "crimson_clasp":
        # Festive Chinese winter gold frog-button clasp (金色盘扣) + snow-white fluffy fur trim on collar!
        gold = (246, 200, 92, 255)
        gold_sh = (206, 152, 52, 255)
        # Fluffy white snow-fur collar puffs on left & right lapel!
        for fx, fy, fr in [(-24, -6, 7), (-17, 0, 6.5), (24, -6, 7), (17, 0, 6.5)]:
            px, py = cx + fx * ss, cy + fy * ss
            d.ellipse([px - fr * ss, py - fr * ss, px + fr * ss, py + fr * ss], fill=(252, 250, 248, 255), outline=ink, width=int(2.0 * ss))
        # Gold frog-button bar & twin knots across chest
        by = cy + 12 * ss
        d.line([(cx - 13 * ss, by), (cx + 13 * ss, by)], fill=ink, width=int(5.2 * ss))
        d.line([(cx - 13 * ss, by), (cx + 13 * ss, by)], fill=gold, width=int(2.8 * ss))
        for kx in (-12, 0, 12):
            r = (4.2 if kx == 0 else 3.4) * ss
            d.ellipse([cx + kx * ss - r, by - r, cx + kx * ss + r, by + r], fill=gold if kx != 0 else gold_sh, outline=ink, width=int(2.0 * ss))

    elif acc == "cyber_badge":
        # Sleek glowing neon-cyan tech collar core + twin glowing zipper accents
        cyan = (96, 236, 255, 255)
        by = cy + 12 * ss
        pts = [(cx, by - 7 * ss), (cx + 7 * ss, by), (cx, by + 7 * ss), (cx - 7 * ss, by)]
        d.polygon(pts, fill=cyan)
        d.line(pts + [pts[0]], fill=ink, width=int(2.2 * ss), joint="curve")
        d.ellipse([cx - 2.5 * ss, by - 2.5 * ss, cx + 2.5 * ss, by + 2.5 * ss], fill=(240, 253, 255, 255))

    elif acc == "star_brooch":
        # Luminous silver-lilac 4-point star brooch at collar!
        by = cy + 11 * ss
        r, w = 9.5 * ss, 3.2 * ss
        pts = [
            (cx, by - r), (cx + w, by - w), (cx + r, by), (cx + w, by + w),
            (cx, by + r), (cx - w, by + w), (cx - r, by), (cx - w, by - w),
        ]
        d.polygon(pts, fill=(224, 206, 255, 255))
        d.line(pts + [pts[0]], fill=ink, width=int(2.0 * ss), joint="curve")
        d.ellipse([cx - 2.5 * ss, by - 2.5 * ss, cx + 2.5 * ss, by + 2.5 * ss], fill=(255, 255, 255, 255))

    elif acc == "matcha_pin":
        # Cute little 4-leaf matcha clover lapel pin on right chest
        px, py = cx + 24 * ss, cy + 18 * ss
        r = 4.2 * ss
        for ang in (45, 135, 225, 315):
            lx = px + math.cos(math.radians(ang)) * 3.8 * ss
            ly = py + math.sin(math.radians(ang)) * 3.8 * ss
            d.ellipse([lx - r, ly - r, lx + r, ly + r], fill=(116, 188, 112, 255), outline=ink, width=int(1.8 * ss))
        d.ellipse([px - 2.2 * ss, py - 2.2 * ss, px + 2.2 * ss, py + 2.2 * ss], fill=(246, 232, 146, 255), outline=ink, width=int(1.4 * ss))

    down = buf.resize((lw, lh), Image.Resampling.LANCZOS)
    pil_rig.alpha_composite(down, (ox, oy))


# ---------------------------------------------------------------------------
# Ultra-Fast C++ SIMD Premultiplied-Alpha Live2D Warping Primitives (~0.3ms!)
# ---------------------------------------------------------------------------
def to_premul_u8(rgba: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(rgba, cv2.COLOR_RGBA2mRGBA)


def from_premul_u8(pm: np.ndarray) -> np.ndarray:
    out = np.zeros_like(pm)
    a = pm[:, :, 3]
    v = a > 2
    af = a[v].astype(np.float32)[:, None] / 255.0
    out[v, :3] = np.clip(np.round(pm[v, :3].astype(np.float32) / af), 0, 255).astype(np.uint8)
    out[v, 3] = a[v]
    return out


def premul_over_u8(dst_pm: np.ndarray, src_pm: np.ndarray):
    """Composite premultiplied RGBA in place, including the destination alpha."""
    if not src_pm.size:
        return
    alpha = cv2.extractChannel(src_pm, 3)
    x, y, w, h = cv2.boundingRect(alpha)
    if not w:
        return
    dst = dst_pm[y:y+h, x:x+w]
    inv = cv2.bitwise_not(alpha[y:y+h, x:x+w])
    cv2.multiply(dst, cv2.merge([inv] * 4), dst=dst, scale=1.0 / 255)
    cv2.add(dst, src_pm[y:y+h, x:x+w], dst=dst)


def warp_affine_pm(pm_u8: np.ndarray, M: np.ndarray, dsize) -> np.ndarray:
    return cv2.warpAffine(pm_u8, M, dsize, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


def warp_limb_to_target_pm(
    arm_pm: np.ndarray,
    shoulder_src: tuple,
    hand_src: tuple,
    shoulder_dst: tuple,
    target_dst: tuple,
    dsize: tuple,
    min_stretch: float = 0.72,
    max_stretch: float = 1.56,
) -> np.ndarray:
    """
    True Live2D 2-Point Shoulder-to-Target Limb Deformer on a REAL artist-drawn sleeve + 5-fingered hand!
    - Locks shoulder_src -> shoulder_dst (zero armpit tear!)
    - Rotates cleanly around shoulder to aim directly at target_dst (exact pressed keycap OR gliding wireless mouse!)
    - Scales along arm length axis by s_len while preserving sleeve width (volume-preserving s_wid = s_len^-0.22)!
    """
    v0x = hand_src[0] - shoulder_src[0]
    v0y = hand_src[1] - shoulder_src[1]
    L0 = math.hypot(v0x, v0y)
    if L0 < 2.0:
        return arm_pm.copy()
    th0 = math.atan2(v0y, v0x)

    v1x = target_dst[0] - shoulder_dst[0]
    v1y = target_dst[1] - shoulder_dst[1]
    L1 = math.hypot(v1x, v1y)
    th1 = math.atan2(v1y, v1x)

    s_len = max(min_stretch, min(max_stretch, L1 / L0))
    s_wid = 1.0 / (s_len ** 0.22)

    c0, s0 = math.cos(-th0), math.sin(-th0)
    c1, s1 = math.cos(th1), math.sin(th1)
    # A = R(th1) @ diag(s_len, s_wid) @ R(-th0)
    a00 = c1 * s_len * c0 - s1 * s_wid * s0
    a01 = -c1 * s_len * s0 - s1 * s_wid * c0
    a10 = s1 * s_len * c0 + c1 * s_wid * s0
    a11 = -s1 * s_len * s0 + c1 * s_wid * c0

    tx = shoulder_dst[0] - (a00 * shoulder_src[0] + a01 * shoulder_src[1])
    ty = shoulder_dst[1] - (a10 * shoulder_src[0] + a11 * shoulder_src[1])
    M = np.float32([[a00, a01, tx], [a10, a11, ty]])
    return cv2.warpAffine(arm_pm, M, dsize, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


def warp_hair_wave_pm(pm_u8: np.ndarray, xx: np.ndarray, yy: np.ndarray, sway_px: float, dx: float, dy: float, rot_deg: float, pivot_xy, sc: float) -> np.ndarray:
    """Fast SIMD Live2D curved hair pendulum wave-mesh deformation using pre-allocated grids!"""
    rad = math.radians(-rot_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    px, py = pivot_xy

    rx = xx - (dx + px)
    ry = yy - (dy + py)
    ux = rx * ca + ry * sa + px
    uy = -rx * sa + ry * ca + py

    # Quadratic pendulum bend growing cleanly from crown root (y=50*sc -> 0%) to lower tips (y=270*sc -> 100%)
    bend_t = np.clip((uy - 50.0 * sc) * (1.0 / (220.0 * sc)), 0.0, 1.2)
    wave = sway_px * (bend_t * bend_t)
    bun_t = np.clip((48.0 * sc - uy) * (1.0 / (48.0 * sc)), 0.0, 1.0)
    wave -= (sway_px * 0.45) * (bun_t * bun_t)

    ux -= wave
    return cv2.remap(pm_u8, ux, uy,
                     interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


# ---------------------------------------------------------------------------
# 2nd-Order Live2D Physics Controller (60 FPS Smooth Springs & Pendulums!)
# ---------------------------------------------------------------------------
class Live2DPhysics:
    def __init__(self):
        # Head 2.5D pose parameters (-1..+1 normalized)
        self.head_x = 0.0
        self.head_vx = 0.0
        self.head_y = 0.0
        self.head_vy = 0.0
        self.head_z = 0.0
        self.head_vz = 0.0

        # Smooth eye tracking (-1..+1)
        self.eye_x = 0.0
        self.eye_y = 0.0

        # Continuous smooth eyelids (0.0=closed .. 1.0=open)
        self.motion = None
        self.eye_open_L = 1.0
        self.eye_open_R = 1.0
        self.next_blink_t = time.perf_counter() + 2.6
        self.blink_phase = -1.0  # >=0 while blinking (0..0.18s)
        self.double_blink = False

        # Hair & Crystal Pendulums
        self.hair_sway = 0.0
        self.hair_v = 0.0
        self.bangs_sway = 0.0
        self.bangs_v = 0.0
        self.cryst_deg = 0.0
        self.cryst_omega = 0.0

        # Smooth elastic bounce & cheek blush & mouth openness
        self.bounce_y = 0.0
        self.bounce_vy = 0.0
        self.blush = 0.15
        self.mouth_open = 0.0
        self.glow_energy = 0.0

        # Gentle floating ambient snow/petal particles [(x, y, vx, vy, size, phase)]
        self.particles = [
            [random.uniform(35, 325), random.uniform(55, 220), random.uniform(-6, 6), random.uniform(-14, -6), random.uniform(1.6, 3.0), random.uniform(0, 6.28)]
            for _ in range(9)
        ]

    def impulse_tap(self, strength: float = 1.0, side: str = "L"):
        """Inject organic spring impulse on keystroke/click -> makes hair, bangs & crystal dance naturally!"""
        self.bounce_vy += 46.0 * strength
        dir_x = -1.0 if side == "L" else (1.0 if side == "R" else random.choice([-1.0, 1.0]))
        self.cryst_omega += dir_x * 135.0 * strength
        self.hair_v += dir_x * 26.0 * strength
        self.bangs_v += dir_x * 18.0 * strength
        self.glow_energy = min(1.0, self.glow_energy + 0.45 * strength)

    def step(self, dt: float, now: float, look_tx: float, look_ty: float, target_wink: bool, target_blush: float, talking: bool, excited: bool):
        dt = min(0.04, max(0.002, dt))
        prev_hx = self.head_x
        prev_hz = self.head_z

        # 1. Head 2.5D spring tracking toward desktop cursor (-1..+1)
        # Gentle natural idle micro-sway layered on top of cursor look!
        idle_x = math.sin(now * 0.72) * 0.08
        idle_y = math.sin(now * 1.15) * 0.06
        tx = max(-1.0, min(1.0, look_tx + idle_x))
        ty = max(-1.0, min(1.0, look_ty + idle_y))
        tz = tx * 4.4 + math.sin(now * 0.95) * 1.1  # subtle cute tilt in degrees!
        if self.motion:
            tz += self.motion.tilt

        k_h, d_h = 68.0, 12.5
        self.head_vx += ((tx - self.head_x) * k_h - self.head_vx * d_h) * dt
        self.head_x += self.head_vx * dt
        self.head_vy += ((ty - self.head_y) * k_h - self.head_vy * d_h) * dt
        self.head_y += self.head_vy * dt
        self.head_vz += ((tz - self.head_z) * 52.0 - self.head_vz * 11.0) * dt
        self.head_z += self.head_vz * dt

        # 2. Snappier smooth eyeball tracking (eyes always lead the head in real Live2D!)
        eye_lerp = min(1.0, dt * 16.0)
        self.eye_x += (tx - self.eye_x) * eye_lerp
        self.eye_y += (ty - self.eye_y) * eye_lerp

        # 3. Continuous smooth eyelid blink & wink!
        if self.blink_phase < 0.0 and now >= self.next_blink_t and not target_wink:
            self.blink_phase = 0.0
            self.double_blink = (random.random() < 0.22)
        blink_val = 1.0
        if self.blink_phase >= 0.0:
            self.blink_phase += dt
            dur = 0.16
            if self.blink_phase < dur:
                # Smooth cosine close & open (0.0 at midpoint -> silky natural blink!)
                u = self.blink_phase / dur
                blink_val = 0.5 + 0.5 * math.cos(u * 2.0 * math.pi)
            elif self.double_blink and self.blink_phase < dur * 2.2:
                u2 = max(0.0, (self.blink_phase - dur * 1.15) / dur)
                blink_val = 0.5 + 0.5 * math.cos(min(1.0, u2) * 2.0 * math.pi)
            else:
                self.blink_phase = -1.0
                self.next_blink_t = now + random.uniform(2.8, 5.4)

        if self.motion:
            blink_val *= 1.0 - self.motion.lids
        tgt_L = blink_val
        tgt_R = 0.0 if target_wink else blink_val
        el = min(1.0, dt * 24.0)
        self.eye_open_L += (tgt_L - self.eye_open_L) * el
        self.eye_open_R += (tgt_R - self.eye_open_R) * el

        # 4. Secondary Pendulums (Back Hair, Front Bangs, Dangling Crystal!) excited by head velocity & breathing!
        dhx = (self.head_x - prev_hx) / dt
        dhz = (self.head_z - prev_hz) / dt

        # Back hair pendulum (soft, flowing, longer period)
        hair_acc = -48.0 * self.hair_sway - 5.2 * self.hair_v - dhx * 18.0 + math.sin(now * 1.8) * 14.0
        self.hair_v += hair_acc * dt
        self.hair_sway = max(-9.0, min(9.0, self.hair_sway + self.hair_v * dt))

        # Front bangs secondary bounce (snappier, smaller amplitude)
        bang_acc = -95.0 * self.bangs_sway - 9.5 * self.bangs_v - dhx * 10.0
        self.bangs_v += bang_acc * dt
        self.bangs_sway = max(-4.0, min(4.0, self.bangs_sway + self.bangs_v * dt))

        # Crystal diamond gravity pendulum (lively crisp jewelry swing around (103, 92)!)
        # Gravity pulls crystal straight down -> equilibrium angle cancels head_z tilt!
        cryst_acc = -82.0 * (self.cryst_deg + self.head_z * 0.9) - 4.2 * self.cryst_omega - dhz * 12.0 - dhx * 45.0
        self.cryst_omega += cryst_acc * dt
        self.cryst_deg = max(-22.0, min(22.0, self.cryst_deg + self.cryst_omega * dt))

        # 5. Elastic vertical tap/slam bounce
        b_acc = -240.0 * self.bounce_y - 19.0 * self.bounce_vy
        self.bounce_vy += b_acc * dt
        self.bounce_y = max(-3.0, min(9.0, self.bounce_y + self.bounce_vy * dt))

        # 6. Smooth cheek blush, bounce glow & lip-sync mouth openness
        self.blush += (target_blush - self.blush) * min(1.0, dt * 6.0)
        self.glow_energy = max(0.0, self.glow_energy - dt * 2.2)
        if talking:
            # Natural multi-harmonic speech lip-sync!
            tgt_m = 0.25 + 0.65 * abs(math.sin(now * 13.5) * math.cos(now * 5.2))
        elif excited:
            tgt_m = 0.65
        else:
            tgt_m = 0.0
        self.mouth_open += (tgt_m - self.mouth_open) * min(1.0, dt * 18.0)

        # 7. Ambient gentle floating snow/petal particles
        for p in self.particles:
            p[0] += (p[2] + math.sin(now * 1.4 + p[5]) * 5.0) * dt
            p[1] += p[3] * dt
            if p[1] < 46.0:
                p[1] = random.uniform(210.0, 232.0)
                p[0] = random.uniform(42.0, 318.0)
            if p[0] < 24.0:
                p[0] = 336.0
            elif p[0] > 336.0:
                p[0] = 24.0


# ---------------------------------------------------------------------------
# Live2D Character Rig Renderer (Operates at work_n=252 -> ~2.5ms/frame!)
# ---------------------------------------------------------------------------
class Live2DCharacterRig:
    def __init__(self, assets_dir: str, outfit_id: str = "chuxue"):
        self.assets_dir = assets_dir
        self.l2d_dir = os.path.join(assets_dir, "live2d")
        self.outfits_dir = os.path.join(assets_dir, "outfits")
        outfit_id = OUTFIT_LEGACY_ALIAS.get(outfit_id, outfit_id)
        self.outfit_id = outfit_id if outfit_id in OUTFIT_SKINS else "chuxue"
        self.phys = Live2DPhysics()

        with open(os.path.join(self.l2d_dir, "rig_meta.json"), "r", encoding="utf-8") as f:
            self.meta = json.load(f)

        self.skin_col = tuple(int(c) for c in self.meta["skin_col"])
        self.eye_L = tuple(self.meta["eye_L"])
        self.eye_R = tuple(self.meta["eye_R"])
        self.cryst_pivot = tuple(self.meta["crystal_pivot"])
        self.neck_pivot = tuple(self.meta["neck_pivot"])

        # Load master 360x360 Live2D head parts
        def _load(fn):
            return np.array(Image.open(os.path.join(self.l2d_dir, fn)).convert("RGBA"))

        self.raw_back_hair = _load("back_hair.webp")
        self.raw_head_base = _load("head_base.webp")
        self.raw_sclera_L = _load("sclera_L.webp")[:, :, 3] > 80
        self.raw_sclera_R = _load("sclera_R.webp")[:, :, 3] > 80
        self.raw_iris_L = _load("iris_L.webp")
        self.raw_iris_R = _load("iris_R.webp")
        self.raw_bangs = _load("bangs_front.webp")
        self.raw_crystal = _load("crystal.webp")

        # Load modular armless torso + 6 independent real artist-drawn arms + garment masks!
        self.limb_anchors = self.meta.get("limbs", {
            "shoulder_L": [135.0, 224.0],
            "shoulder_R": [225.0, 224.0],
            "hand_L_down": [90.2, 298.0],
            "hand_R_down": [272.2, 298.0],
            "hand_L_up": [82.7, 207.0],
            "hand_R_up": [276.3, 207.0],
            "hand_L_slam": [103.2, 258.0],
            "hand_R_slam": [255.8, 258.0],
        })
        self.raw_torso = _load("torso_armless.webp")
        self.raw_gmask_torso = np.array(Image.open(os.path.join(self.l2d_dir, "gmask_torso_armless.png")).convert("L"))
        self.raw_arms = {}
        self.raw_gmask_arms = {}
        for side in ("L", "R"):
            for mode in ("down", "up", "slam"):
                ak = f"arm_{side}_{mode}"
                self.raw_arms[ak] = _load(f"{ak}.webp")
                self.raw_gmask_arms[ak] = np.array(Image.open(os.path.join(self.l2d_dir, f"gmask_{ak}.png")).convert("L"))

        # Load master 360x360 real-arm bodies + semantic garment masks (kept for legacy render_character_layers)
        self.raw_bodies = {}
        self.raw_gmasks = {}
        for lk in ("up", "down", "slam"):
            for rk in ("up", "down", "slam"):
                k = f"L_{lk}_R_{rk}"
                bp = os.path.join(assets_dir, f"body_{k}.webp")
                gp = os.path.join(self.l2d_dir, f"gmask_{k}.png")
                if os.path.exists(bp) and os.path.exists(gp):
                    self.raw_bodies[k] = np.array(Image.open(bp).convert("RGBA"))
                    self.raw_gmasks[k] = np.array(Image.open(gp).convert("L"))

        # Load smash & flustered special comic eye/mouth overlays (for >口< turbo smash & >_< flustered!)
        self.raw_special_faces = {}
        for name in ("smash", "flustered"):
            fp = os.path.join(assets_dir, f"face_{name}.webp")
            if os.path.exists(fp):
                self.raw_special_faces[name] = np.array(Image.open(fp).convert("RGBA"))

        # Cached re-tailored outfits (lazy-built -> instant switching!)
        self._outfit_cache = {}
        self._scaled_cache = {}
        self.work_size = 252
        self._ensure_outfit(self.outfit_id)
        self.set_work_size(252)

    def _ensure_outfit(self, oid: str):
        if oid in self._outfit_cache:
            return
        outfit = OUTFIT_SKINS[oid]
        pack_name = outfit.get("pack")
        pack_dir = os.path.join(self.outfits_dir, pack_name) if pack_name else None

        if pack_dir and os.path.isdir(pack_dir):
            # Load genuine artist-drawn non-jacket outfit pack (torso, 6 real arms, crown back_hair, optional 2.5D headwear, exact anchors!)
            def _lp(fn):
                return np.array(Image.open(os.path.join(pack_dir, fn)).convert("RGBA"))

            torso_o = _lp("torso_armless.webp")
            arms_o = {
                f"arm_{side}_{mode}": _lp(f"arm_{side}_{mode}.webp")
                for side in ("L", "R") for mode in ("down", "up", "slam")
            }
            bh = _lp("back_hair.webp") if os.path.exists(os.path.join(pack_dir, "back_hair.webp")) else self.raw_back_hair.copy()
            hw_p = os.path.join(pack_dir, "headwear.webp")
            headwear_o = _lp("headwear.webp") if os.path.exists(hw_p) else None
            cryst = recolor_crystal(self.raw_crystal, outfit.get("crystal_rgb"))
            anc_p = os.path.join(pack_dir, "anchors.json")
            if os.path.exists(anc_p):
                with open(anc_p, "r", encoding="utf-8") as f:
                    anchors_o = json.load(f)
            else:
                anchors_o = self.limb_anchors
            self._outfit_cache[oid] = (torso_o, arms_o, {}, bh, cryst, headwear_o, anchors_o)
            return

        # 1. Re-tailor modular armless flight-jacket torso + 6 independent real arms
        torso_o = recolor_garment_body(self.raw_torso, self.raw_gmask_torso, outfit, apply_accessory=True)
        arms_o = {
            ak: recolor_garment_body(a_arr, self.raw_gmask_arms[ak], outfit, apply_accessory=False)
            for ak, a_arr in self.raw_arms.items()
        }

        # 2. Legacy full-body combos (kept for backward compatibility)
        bodies_o = {}
        yy, xx = np.mgrid[0:RIG_N, 0:RIG_N]
        is_head_clear = (yy < 192) & (xx >= 116) & (xx <= 244)
        for k, b_arr in self.raw_bodies.items():
            recolored = recolor_garment_body(b_arr, self.raw_gmasks[k], outfit, apply_accessory=True)
            recolored[is_head_clear] = 0
            bodies_o[k] = recolored

        # 3. Re-tint crown hairband on back_hair & dangling crystal gem!
        bh = recolor_garment_body(self.raw_back_hair, self.raw_gmasks["L_down_R_down"], outfit, apply_accessory=False)
        cryst = recolor_crystal(self.raw_crystal, outfit.get("crystal_rgb"))
        self._outfit_cache[oid] = (torso_o, arms_o, bodies_o, bh, cryst, None, self.limb_anchors)

    def set_outfit(self, oid: str):
        oid = OUTFIT_LEGACY_ALIAS.get(oid, oid)
        if oid in OUTFIT_SKINS and oid != self.outfit_id:
            self.outfit_id = oid
            self._ensure_outfit(oid)
            self._rebuild_scaled()

    def set_work_size(self, n: int):
        n = max(120, int(round(n)))
        self.work_size = n
        self._rebuild_scaled()

    def _scale_rgba(self, arr: np.ndarray, n: int) -> np.ndarray:
        if arr.shape[0] == n and arr.shape[1] == n:
            return arr
        f = arr.astype(np.float32)
        a = f[:, :, 3:4] / 255.0
        pm = np.concatenate([f[:, :, :3] * a, f[:, :, 3:4]], axis=-1)
        res = cv2.resize(pm, (n, n), interpolation=cv2.INTER_AREA if n < arr.shape[0] else cv2.INTER_CUBIC)
        ra = res[:, :, 3:4] / 255.0
        rgb = np.zeros_like(res[:, :, :3])
        v = ra[:, :, 0] > (2.0 / 255.0)
        rgb[v] = np.clip(res[:, :, :3][v] / ra[v], 0, 255)
        oa = res[:, :, 3]
        oa[~v] = 0.0
        return np.concatenate([np.round(rgb).astype(np.uint8), np.round(oa[:, :, None]).astype(np.uint8)], axis=-1)

    def _rebuild_scaled(self):
        n = self.work_size
        self._rest_face = None
        self.sc = n / float(RIG_N)
        torso_o, arms_o, bodies_o, bh, cryst, headwear_o, anchors_o = self._outfit_cache[self.outfit_id]
        self.cur_limb_anchors = anchors_o

        # Pre-allocate grid & premultiplied uint8 caches for blazing 60fps!
        yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
        # Broadcast two coordinate vectors instead of transforming two dense grids.
        self._grid_xx = xx[:1, :].copy()
        self._grid_yy = yy[:, :1].copy()
        self._glow_ramp = np.clip((np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None] - 0.32) / 0.55, 0.0, 1.0)

        self.s_back_hair_pm = to_premul_u8(self._scale_rgba(bh, n))
        self.s_head_base_pm = to_premul_u8(self._scale_rgba(self.raw_head_base, n))
        self.s_iris_L_pm = to_premul_u8(self._scale_rgba(self.raw_iris_L, n))
        self.s_iris_R_pm = to_premul_u8(self._scale_rgba(self.raw_iris_R, n))
        self.s_sclera_L = cv2.resize(self.raw_sclera_L.astype(np.uint8) * 255, (n, n), interpolation=cv2.INTER_LINEAR) > 100
        self.s_sclera_R = cv2.resize(self.raw_sclera_R.astype(np.uint8) * 255, (n, n), interpolation=cv2.INTER_LINEAR) > 100
        # Tight face ROI bounds (covers both eyes + cheeks + mouth -> 9x faster 60fps eye/lid/mouth rendering!)
        self._fx0 = max(0, int(math.floor(110.0 * self.sc)))
        self._fy0 = max(0, int(math.floor(124.0 * self.sc)))
        self._fx1 = min(n, int(math.ceil(250.0 * self.sc)))
        self._fy1 = min(n, int(math.ceil(200.0 * self.sc)))
        self._iris_L_roi = self.s_iris_L_pm[self._fy0:self._fy1, self._fx0:self._fx1].copy()
        self._iris_R_roi = self.s_iris_R_pm[self._fy0:self._fy1, self._fx0:self._fx1].copy()
        self._sclera_L_roi = self.s_sclera_L[self._fy0:self._fy1, self._fx0:self._fx1].copy()
        self._sclera_R_roi = self.s_sclera_R[self._fy0:self._fy1, self._fx0:self._fx1].copy()
        self.s_bangs_pm = to_premul_u8(self._scale_rgba(self.raw_bangs, n))
        self.s_headwear_pm = to_premul_u8(self._scale_rgba(headwear_o, n)) if headwear_o is not None else None
        self.s_crystal_pm = to_premul_u8(self._scale_rgba(cryst, n))

        # Modular armless torso (trimmed smoothly below desk surface) + 6 scaled premul independent real-art arms!
        rx = xx / self.sc
        ry = yy / self.sc
        desk_cut = 266.0 + (rx - 60.0) * 0.055
        sc_torso = self._scale_rgba(torso_o, n)
        sc_torso[ry > desk_cut + 22.0] = 0
        self.s_torso_armless_pm = to_premul_u8(sc_torso)
        self.s_arms_pm = {ak: to_premul_u8(self._scale_rgba(a_arr, n)) for ak, a_arr in arms_o.items()}

        self.s_special_faces = {}
        for fn, farr in self.raw_special_faces.items():
            fw = max(1, int(round(farr.shape[1] * self.sc)))
            fh = max(1, int(round(farr.shape[0] * self.sc)))
            self.s_special_faces[fn] = np.array(Image.fromarray(farr, "RGBA").resize((fw, fh), Image.Resampling.LANCZOS))

        # Split scaled outfit bodies into premultiplied back torso+raised-arms & front cuffs+hands (legacy)
        self.s_bodies_back_pm = {}
        self.s_hands_front_pm = {}

        for k, barr in bodies_o.items():
            sc_b = self._scale_rgba(barr, n)
            lk, rk = k.split("_")[1], k.split("_")[3]

            back = sc_b.copy()
            back[ry > desk_cut + 22.0] = 0

            front = np.zeros_like(sc_b)
            if lk in ("down", "slam"):
                y0 = 222.0 if lk == "slam" else 248.0
                lm = (rx < 134.0) & (ry >= y0)
                front[lm] = sc_b[lm]
            if rk in ("down", "slam"):
                y0 = 222.0 if rk == "slam" else 248.0
                rm = (rx > 226.0) & (ry >= y0)
                front[rm] = sc_b[rm]

            self.s_bodies_back_pm[k] = to_premul_u8(back)
            self.s_hands_front_pm[k] = to_premul_u8(front)

    def _draw_live_eyes_mouth_blush_pm(self, head_pm: np.ndarray, mood_expr: str) -> np.ndarray:
        """Ultra-fast ROI-cropped Live2D eyes, smooth 0..1 eyelids, blush & lip-sync mouth (~1.2ms!)"""
        sc = self.sc
        out = head_pm.copy()

        if mood_expr in ("smash", "flustered") and mood_expr in self.s_special_faces:
            sf = to_premul_u8(self.s_special_faces[mood_expr])
            oy, ox = int(round(78 * sc)), int(round(114 * sc))
            sh, sw = sf.shape[:2]
            sub = out[oy:oy + sh, ox:ox + sw]
            premul_over_u8(sub, sf)
            return out

        fx0, fy0, fx1, fy1 = self._fx0, self._fy0, self._fx1, self._fy1
        rw, rh = fx1 - fx0, fy1 - fy0
        face_sub = out[fy0:fy1, fx0:fx1]

        # 1. Float Left & Right jewel icy-blue irises inside tight face ROI (9x faster SIMD!)
        ix_shift = self.phys.eye_x * 4.4 * sc
        iy_shift = self.phys.eye_y * 2.4 * sc
        M_iris = np.float32([[1.0, 0.0, ix_shift], [0.0, 1.0, iy_shift]])

        for iris_roi, sclera_roi in ((self._iris_L_roi, self._sclera_L_roi), (self._iris_R_roi, self._sclera_R_roi)):
            moved = warp_affine_pm(iris_roi, M_iris, (rw, rh))
            moved[~sclera_roi] = 0
            premul_over_u8(face_sub, moved)

        # Cache only the neutral overlay. The irises above still follow the
        # pointer, and blinking, speech and expressions still render every frame.
        phys = self.phys
        resting = (mood_expr == "calm" and min(phys.eye_open_L, phys.eye_open_R) >= 0.98
                   and phys.mouth_open <= 0.22)
        blush = round(min(1.0, (phys.blush - 0.15) * 1.1) * 92) if phys.blush > 0.18 else 0
        if resting and self._rest_face is not None and self._rest_face[0] == blush:
            premul_over_u8(face_sub, self._rest_face[1])
            return out

        # 2. Continuous 60fps Eyelids, Blush & Dynamic Mouth strictly inside tight (rw x rh) face ROI!
        # Supersample eyelashes so closed eyes remain smooth at 75% scale.
        sc *= 3
        fx0 *= 3
        fy0 *= 3
        ov = Image.new("RGBA", (rw*3, rh*3), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        ink = (38, 52, 73, 255)
        skin_lid = (self.skin_col[0], self.skin_col[1], self.skin_col[2], 255)

        for (ex, ey), open_v, side_s in ((self.eye_L, self.phys.eye_open_L, -1), (self.eye_R, self.phys.eye_open_R, 1)):
            if open_v < 0.98:
                ecx, ecy = ex * sc - fx0, ey * sc - fy0
                ew = 19.2 * sc
                eh_top = 15.5 * sc
                eh_bot = 11.5 * sc
                close_t = 1.0 - max(0.0, min(1.0, open_v))
                lid_y = (ecy - 11.5 * sc) + close_t * (11.5 * sc + eh_bot * 0.65)
                d.rectangle([ecx - ew, ecy - eh_top, ecx + ew, lid_y], fill=skin_lid)
                if open_v < 0.22:
                    d.ellipse([ecx - ew * 1.12, ecy - eh_top, ecx + ew * 1.12, ecy + eh_bot * 1.4], fill=skin_lid)
                curve_dir = -1.0 if (mood_expr in ("wink", "happy") and open_v < 0.35) else 1.0
                pts = []
                for k in range(9):
                    u = (k / 8.0) * 2.0 - 1.0
                    lx = ecx + u * (16.8 * sc)
                    arch = (1.0 - u * u) * (3.6 * sc * close_t) * curve_dir
                    pts.append((lx, lid_y + arch))
                d.line(pts, fill=ink, width=max(2, int(round(3.2 * sc))), joint="curve")
                ox_end = ecx + side_s * (19.0 * sc)
                oy_end = lid_y - 1.8 * sc
                d.line([pts[0 if side_s < 0 else -1], (ox_end, oy_end)], fill=ink, width=max(2, int(round(2.4 * sc))))

        if blush:
            tint = Image.new("RGBA", ov.size)
            cheeks = ImageDraw.Draw(tint)
            for bx_raw in (134.0, 226.0):
                bcx, bcy = bx_raw * sc - fx0, 169.0 * sc - fy0
                rx, ry = 13.5 * sc, 6.2 * sc
                # Composite rather than cutting translucent holes through a closed eyelid.
                cheeks.ellipse([bcx-rx,bcy-ry,bcx+rx,bcy+ry],fill=(255,134,152,blush))
            ov.alpha_composite(tint)

        mcx, mcy = 180.0 * sc - fx0, 181.5 * sc - fy0
        m_open = self.phys.mouth_open
        if mood_expr in ("happy", "wink") or m_open > 0.22:
            mw = (7.2 + 1.8 * m_open) * sc
            mh = (4.5 + 5.2 * max(m_open, 0.35 if mood_expr in ("happy", "wink") else 0.0)) * sc
            d.chord([mcx - mw, mcy - mh * 0.55, mcx + mw, mcy + mh * 1.05], start=0, end=180, fill=(214, 108, 120, 255))
            d.chord([mcx - mw * 0.72, mcy + mh * 0.12, mcx + mw * 0.72, mcy + mh * 0.98], start=0, end=180, fill=(248, 162, 168, 255))
            d.arc([mcx - mw, mcy - mh * 0.55, mcx + mw, mcy + mh * 1.05], start=0, end=180, fill=ink, width=max(1, int(round(1.9 * sc))))
            d.line([(mcx - mw, mcy + mh * 0.22), (mcx + mw, mcy + mh * 0.22)], fill=ink, width=max(1, int(round(1.8 * sc))))
        elif mood_expr == "focus":
            mw = 4.6 * sc
            d.line([(mcx - mw, mcy + 1.5 * sc), (mcx + mw, mcy + 1.5 * sc)], fill=ink, width=max(1, int(round(1.8 * sc))))
        else:
            mw = 5.2 * sc
            d.arc([mcx - mw, mcy - 1.5 * sc, mcx + mw, mcy + 5.5 * sc], start=20, end=160, fill=ink, width=max(1, int(round(1.8 * sc))))

        ov_pm = to_premul_u8(np.array(ov.resize((rw, rh), Image.Resampling.LANCZOS)))
        if resting:
            self._rest_face = (blush, ov_pm)
        premul_over_u8(face_sub, ov_pm)
        return out

    def render_character_layers(
        self,
        body_key: str,
        mood_expr: str,
        now: float,
        glow_rgb=(124, 218, 255),
    ):
        """
        Ultra-fast 60 FPS Live2D 5-Plane Composition (~6ms/frame!) ->
        Returns (back_character_PIL, front_hands_PIL) of size (work_size x work_size)!
        """
        n = self.work_size
        sc = self.sc
        p = self.phys

        breath = math.sin(now * 1.95)
        breath_y = -1.4 * breath * sc
        tap_y = p.bounce_y * sc

        # PLANE 0: Back Ponytail & Cascading Hair (-0.42x Opposite Parallax + Wave-Mesh Sway!)
        bh_dx = (-p.head_x * 4.2) * sc
        bh_dy = (-p.head_y * 2.2) * sc + breath_y * 0.7 + tap_y * 0.8
        bh_rot = p.head_z * 0.42
        back_pm = warp_hair_wave_pm(
            self.s_back_hair_pm, self._grid_xx, self._grid_yy,
            sway_px=p.hair_sway * sc, dx=bh_dx, dy=bh_dy, rot_deg=bh_rot,
            pivot_xy=(self.neck_pivot[0] * sc, self.neck_pivot[1] * sc), sc=sc,
        )

        # PLANE 1: Real Artist-Drawn Outfit Torso + Arms (Continuous Breathing Deformer!)
        torso_pm = self.s_bodies_back_pm.get(body_key, self.s_bodies_back_pm["L_up_R_down"])
        hands_pm = self.s_hands_front_pm.get(body_key, self.s_hands_front_pm["L_up_R_down"])

        b_sx = 1.0 + 0.007 * breath
        b_sy = 1.0 + 0.015 * breath
        tx_b = p.head_x * 1.1 * sc
        wp_x, wp_y = 180.0 * sc, 276.0 * sc
        M_torso = np.float32([
            [b_sx, 0.0, wp_x * (1.0 - b_sx) + tx_b],
            [0.0, b_sy, wp_y * (1.0 - b_sy) + tap_y],
        ])
        premul_over_u8(back_pm, warp_affine_pm(torso_pm, M_torso, (n, n)))
        hands_warped_pm = warp_affine_pm(hands_pm, M_torso, (n, n))

        # PLANE 2: Head Base + Floating Irises + Smooth Eyelids + Mouth (2.5D Turn + Neck Tilt!)
        head_live_pm = self._draw_live_eyes_mouth_blush_pm(self.s_head_base_pm, mood_expr)
        nx_p, ny_p = self.neck_pivot[0] * sc, self.neck_pivot[1] * sc
        h_dx = p.head_x * 2.4 * sc
        h_dy = p.head_y * 2.0 * sc + breath_y + tap_y
        M_head = cv2.getRotationMatrix2D((nx_p, ny_p), -p.head_z, 1.0)
        M_head[0, 2] += h_dx
        M_head[1, 2] += h_dy
        premul_over_u8(back_pm, warp_affine_pm(head_live_pm, M_head, (n, n)))

        # PLANE 3: Front Bangs + Ice-Blue Streak (+1.35x Crisp Ghost-Free Depth Parallax + Secondary Bounce!)
        b_dx = (p.head_x * 3.3 + p.bangs_sway * 0.45) * sc
        b_dy = (p.head_y * 2.6) * sc + breath_y * 1.08 + tap_y * 1.04
        M_bangs = cv2.getRotationMatrix2D((nx_p, ny_p), -p.head_z * 1.05, 1.0)
        M_bangs[0, 2] += b_dx
        M_bangs[1, 2] += b_dy
        premul_over_u8(back_pm, warp_affine_pm(self.s_bangs_pm, M_bangs, (n, n)))

        # PLANE 4: Real Gravity-Pendulum Dangling Diamond Crystal!
        cpx_0, cpy_0 = self.cryst_pivot[0] * sc, self.cryst_pivot[1] * sc
        cpx_w = M_bangs[0, 0] * cpx_0 + M_bangs[0, 1] * cpy_0 + M_bangs[0, 2]
        cpy_w = M_bangs[1, 0] * cpx_0 + M_bangs[1, 1] * cpy_0 + M_bangs[1, 2]
        M_cryst = cv2.getRotationMatrix2D((cpx_0, cpy_0), -(p.head_z * 1.05 + p.cryst_deg), 1.0)
        M_cryst[0, 2] += (cpx_w - cpx_0)
        M_cryst[1, 2] += (cpy_w - cpy_0)
        premul_over_u8(back_pm, warp_affine_pm(self.s_crystal_pm, M_cryst, (n, n)))

        # LIVE2D AMBIENT FINISH: Soft Reactive Keyboard Bounce-Glow on Lower Face/Bangs (in premul space!)
        if p.glow_energy > 0.04:
            gw = self._glow_ramp * (0.14 * p.glow_energy)
            a_f = back_pm[:, :, 3:4].astype(np.float32) * (1.0 / 255.0)
            g_add = np.array(glow_rgb, dtype=np.float32)[None, None, :] * (gw[:, :, None] * a_f)
            back_pm[:, :, :3] = np.clip(back_pm[:, :, :3].astype(np.float32) + g_add, 0, 255).astype(np.uint8)

        return Image.fromarray(from_premul_u8(back_pm), "RGBA"), Image.fromarray(from_premul_u8(hands_warped_pm), "RGBA")

    def render_character_layers_pm(
        self,
        body_key: str,
        mood_expr: str,
        now: float,
        glow_rgb=(124, 218, 255),
    ):
        """Zero-overhead premultiplied uint8 version (~12ms/frame -> silky 60fps!)."""
        n = self.work_size
        sc = self.sc
        p = self.phys

        breath = math.sin(now * 1.95)
        breath_y = -1.4 * breath * sc
        tap_y = p.bounce_y * sc

        bh_dx = (-p.head_x * 4.2) * sc
        bh_dy = (-p.head_y * 2.2) * sc + breath_y * 0.7 + tap_y * 0.8
        bh_rot = p.head_z * 0.42
        back_pm = warp_hair_wave_pm(
            self.s_back_hair_pm, self._grid_xx, self._grid_yy,
            sway_px=p.hair_sway * sc, dx=bh_dx, dy=bh_dy, rot_deg=bh_rot,
            pivot_xy=(self.neck_pivot[0] * sc, self.neck_pivot[1] * sc), sc=sc,
        )

        torso_pm = self.s_bodies_back_pm.get(body_key, self.s_bodies_back_pm["L_up_R_down"])
        hands_pm = self.s_hands_front_pm.get(body_key, self.s_hands_front_pm["L_up_R_down"])

        b_sx = 1.0 + 0.007 * breath
        b_sy = 1.0 + 0.015 * breath
        tx_b = p.head_x * 1.1 * sc
        wp_x, wp_y = 180.0 * sc, 276.0 * sc
        M_torso = np.float32([
            [b_sx, 0.0, wp_x * (1.0 - b_sx) + tx_b],
            [0.0, b_sy, wp_y * (1.0 - b_sy) + tap_y],
        ])
        premul_over_u8(back_pm, warp_affine_pm(torso_pm, M_torso, (n, n)))
        hands_warped_pm = warp_affine_pm(hands_pm, M_torso, (n, n))

        head_live_pm = self._draw_live_eyes_mouth_blush_pm(self.s_head_base_pm, mood_expr)
        nx_p, ny_p = self.neck_pivot[0] * sc, self.neck_pivot[1] * sc
        h_dx = p.head_x * 2.4 * sc
        h_dy = p.head_y * 2.0 * sc + breath_y + tap_y
        M_head = cv2.getRotationMatrix2D((nx_p, ny_p), -p.head_z, 1.0)
        M_head[0, 2] += h_dx
        M_head[1, 2] += h_dy
        premul_over_u8(back_pm, warp_affine_pm(head_live_pm, M_head, (n, n)))

        b_dx = (p.head_x * 3.3 + p.bangs_sway * 0.45) * sc
        b_dy = (p.head_y * 2.6) * sc + breath_y * 1.08 + tap_y * 1.04
        M_bangs = cv2.getRotationMatrix2D((nx_p, ny_p), -p.head_z * 1.05, 1.0)
        M_bangs[0, 2] += b_dx
        M_bangs[1, 2] += b_dy
        premul_over_u8(back_pm, warp_affine_pm(self.s_bangs_pm, M_bangs, (n, n)))

        cpx_0, cpy_0 = self.cryst_pivot[0] * sc, self.cryst_pivot[1] * sc
        cpx_w = M_bangs[0, 0] * cpx_0 + M_bangs[0, 1] * cpy_0 + M_bangs[0, 2]
        cpy_w = M_bangs[1, 0] * cpx_0 + M_bangs[1, 1] * cpy_0 + M_bangs[1, 2]
        M_cryst = cv2.getRotationMatrix2D((cpx_0, cpy_0), -(p.head_z * 1.05 + p.cryst_deg), 1.0)
        M_cryst[0, 2] += (cpx_w - cpx_0)
        M_cryst[1, 2] += (cpy_w - cpy_0)
        premul_over_u8(back_pm, warp_affine_pm(self.s_crystal_pm, M_cryst, (n, n)))

        if p.glow_energy > 0.04:
            gw = self._glow_ramp * (0.14 * p.glow_energy)
            a_f = back_pm[:, :, 3:4].astype(np.float32) * (1.0 / 255.0)
            g_add = np.array(glow_rgb, dtype=np.float32)[None, None, :] * (gw[:, :, None] * a_f)
            back_pm[:, :, :3] = np.clip(back_pm[:, :, :3].astype(np.float32) + g_add, 0, 255).astype(np.uint8)

        return back_pm, hands_warped_pm

    def render_modular_layers_pm(
        self,
        left_mode: str,
        right_mode: str,
        left_target_rig: tuple,
        right_target_rig: tuple,
        mood_expr: str,
        now: float,
        glow_rgb=(124, 218, 255),
        torso_lean_x: float = 0.0,
    ):
        """
        True 60 FPS Modular Live2D 3-Sandwich Renderer with Real-Art 2-Point Limb Tracking!
        - left_target_rig / right_target_rig are target contact coordinates in 360x360 master rig space!
        Returns:
          (behind_desk_pm, arms_over_desk_pm, head_over_arms_pm)
        Sandwich order on desk canvas:
          1. behind_desk_pm     (wave-mesh back_hair + breathing/leaning armless torso + outfit accessory)
          2. [Desk + Chunky 3D Keyboard + Glowing Pressed Keycaps + Gliding Wireless Mouse]
          3. arms_over_desk_pm  (REAL artist-drawn sleeves & 5-fingered hands aimed PIXEL-EXACTLY at keys/mouse!)
          4. head_over_arms_pm  (2.5D head turn + floating jewel irises + smooth eyelids + bangs + pendulum crystal)
        """
        n = self.work_size
        sc = self.sc
        p = self.phys

        breath = math.sin(now * 1.95)
        breath_y = -1.4 * breath * sc
        tap_y = (p.bounce_y + (p.motion.lift if p.motion else 0.0)) * sc
        lean_px = max(-9.5, min(9.5, torso_lean_x)) * sc

        # ------------------------------------------------------------------
        # LAYER 1 (BEHIND DESK): Back Hair (Wave-Mesh) + Armless Torso (Breathing + Lean)
        # ------------------------------------------------------------------
        bh_dx = (-p.head_x * 4.2) * sc + lean_px * 0.55
        bh_dy = (-p.head_y * 2.2) * sc + breath_y * 0.7 + tap_y * 0.8
        bh_rot = p.head_z * 0.42
        behind_pm = warp_hair_wave_pm(
            self.s_back_hair_pm, self._grid_xx, self._grid_yy,
            sway_px=p.hair_sway * sc, dx=bh_dx, dy=bh_dy, rot_deg=bh_rot,
            pivot_xy=(self.neck_pivot[0] * sc, self.neck_pivot[1] * sc), sc=sc,
        )

        b_sx = 1.0 + 0.007 * breath
        b_sy = 1.0 + 0.015 * breath
        tx_b = p.head_x * 1.1 * sc + lean_px
        wp_x, wp_y = 180.0 * sc, 276.0 * sc
        M_torso = np.float32([
            [b_sx, 0.0, wp_x * (1.0 - b_sx) + tx_b],
            [0.0, b_sy, wp_y * (1.0 - b_sy) + tap_y],
        ])
        premul_over_u8(behind_pm, warp_affine_pm(self.s_torso_armless_pm, M_torso, (n, n)))

        # Compute exact live deformed shoulder anchors from M_torso so sleeves stay 100% locked to active outfit!
        anc = self.cur_limb_anchors
        sL_raw = anc["shoulder_L"]
        sR_raw = anc["shoulder_R"]
        sL_src = (sL_raw[0] * sc, sL_raw[1] * sc)
        sR_src = (sR_raw[0] * sc, sR_raw[1] * sc)
        sL_dst = (M_torso[0, 0] * sL_src[0] + M_torso[0, 2], M_torso[1, 1] * sL_src[1] + M_torso[1, 2])
        sR_dst = (M_torso[0, 0] * sR_src[0] + M_torso[0, 2], M_torso[1, 1] * sR_src[1] + M_torso[1, 2])

        # ------------------------------------------------------------------
        # LAYER 2 (OVER DESK / KEYBOARD / MOUSE): Independent Real-Art Arms Aimed at Exact Targets!
        # ------------------------------------------------------------------
        arms_pm = np.zeros((n, n, 4), dtype=np.uint8)

        def _render_arm(side: str, mode: str, s_src: tuple, s_dst: tuple, tgt_rig: tuple):
            ak = f"arm_{side}_{mode}"
            arm_src_pm = self.s_arms_pm[ak]
            if mode == "up":
                w_deg = math.sin(now * 2.6 + (0.0 if side == "L" else 1.4)) * 3.8
                if side == "L" and p.motion:
                    w_deg += p.motion.wave
                M_up = cv2.getRotationMatrix2D(s_src, w_deg, 1.0)
                M_up[0, 2] += (s_dst[0] - s_src[0])
                M_up[1, 2] += (s_dst[1] - s_src[1])
                return warp_affine_pm(arm_src_pm, M_up, (n, n))
            else:
                h_raw = anc[f"hand_{side}_{mode}"]
                h_src = (h_raw[0] * sc, h_raw[1] * sc)
                t_dst = (tgt_rig[0] * sc, tgt_rig[1] * sc)
                dx_reach = t_dst[0] - s_dst[0]
                sh_nudge = max(-5.5 * sc, min(5.5 * sc, dx_reach * 0.05))
                s_eff = (s_dst[0] + sh_nudge, s_dst[1] + abs(sh_nudge) * 0.16)
                return warp_limb_to_target_pm(
                    arm_src_pm, s_src, h_src, s_eff, t_dst, (n, n),
                    min_stretch=0.70, max_stretch=(1.32 if mode == "slam" else 1.48),
                )

        premul_over_u8(arms_pm, _render_arm("L", left_mode, sL_src, sL_dst, left_target_rig))
        premul_over_u8(arms_pm, _render_arm("R", right_mode, sR_src, sR_dst, right_target_rig))

        # ------------------------------------------------------------------
        # LAYER 3 (OVER SHOULDERS): 2.5D Head + Floating Irises + Smooth Eyelids + Front Bangs + Outfit Headwear + Crystal!
        # ------------------------------------------------------------------
        head_pm = np.zeros((n, n, 4), dtype=np.uint8)
        head_live_pm = self._draw_live_eyes_mouth_blush_pm(self.s_head_base_pm, mood_expr)
        nx_p, ny_p = self.neck_pivot[0] * sc, self.neck_pivot[1] * sc
        h_dx = p.head_x * 2.4 * sc + lean_px * 0.85
        h_dy = p.head_y * 2.0 * sc + breath_y + tap_y
        M_head = cv2.getRotationMatrix2D((nx_p, ny_p), -p.head_z, 1.0)
        M_head[0, 2] += h_dx
        M_head[1, 2] += h_dy
        premul_over_u8(head_pm, warp_affine_pm(head_live_pm, M_head, (n, n)))

        b_dx = (p.head_x * 3.3 + p.bangs_sway * 0.45) * sc + lean_px * 0.90
        b_dy = (p.head_y * 2.6) * sc + breath_y * 1.08 + tap_y * 1.04
        M_bangs = cv2.getRotationMatrix2D((nx_p, ny_p), -p.head_z * 1.05, 1.0)
        M_bangs[0, 2] += b_dx
        M_bangs[1, 2] += b_dy
        premul_over_u8(head_pm, warp_affine_pm(self.s_bangs_pm, M_bangs, (n, n)))

        # Optional 2.5D outfit headwear (e.g., frilly white lace maid headband riding cleanly with bangs & head tilt!)
        if self.s_headwear_pm is not None:
            premul_over_u8(head_pm, warp_affine_pm(self.s_headwear_pm, M_bangs, (n, n)))

        cpx_0, cpy_0 = self.cryst_pivot[0] * sc, self.cryst_pivot[1] * sc
        cpx_w = M_bangs[0, 0] * cpx_0 + M_bangs[0, 1] * cpy_0 + M_bangs[0, 2]
        cpy_w = M_bangs[1, 0] * cpx_0 + M_bangs[1, 1] * cpy_0 + M_bangs[1, 2]
        M_cryst = cv2.getRotationMatrix2D((cpx_0, cpy_0), -(p.head_z * 1.05 + p.cryst_deg), 1.0)
        M_cryst[0, 2] += (cpx_w - cpx_0)
        M_cryst[1, 2] += (cpy_w - cpy_0)
        premul_over_u8(head_pm, warp_affine_pm(self.s_crystal_pm, M_cryst, (n, n)))

        # Soft reactive keyboard bounce-glow on lower chin/cheeks/bangs!
        if p.glow_energy > 0.04:
            gw = self._glow_ramp * (0.14 * p.glow_energy)
            a_f = head_pm[:, :, 3:4].astype(np.float32) * (1.0 / 255.0)
            g_add = np.array(glow_rgb, dtype=np.float32)[None, None, :] * (gw[:, :, None] * a_f)
            head_pm[:, :, :3] = np.clip(head_pm[:, :, :3].astype(np.float32) + g_add, 0, 255).astype(np.uint8)

        return behind_pm, arms_pm, head_pm
