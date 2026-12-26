# -*- coding: utf-8 -*-
"""
Desktop Pet · Hand-Drawn Cute Bongo-Cat Desk Mode v2 (100% Real Artist-Drawn Arms & 5-Fingered Hands + 5 Desk Skins!)
- ZERO procedural sausage-pipe arms! Uses real artist-drawn Blue Archive SD sleeves, folds, navy cuffs & 5-fingered hands!
- Compact, cozy, chunky rounded 3-row anime mechanical keyboard + standalone gliding wireless mouse + custom desk drink!
- 5 complete 4x SSAA hand-drawn desk themes/skins:
    1. ice      (雪中客 · 冰晶蓝 + 冰美式)
    2. midnight (极夜霓虹 · 暗黑电竞 + 冷萃黑咖)
    3. sakura   (樱雪初晴 · 柔粉奶油 + 草莓奶昔)
    4. matcha   (抹茶拿铁 · 奶油绿 + 冰抹茶)
    5. cafe     (冬日暖咖 · 焦糖原木 + 焦糖热拿铁)
- 3 subtle character mood filters: classic (原色冰蓝), night (极夜冷调), warm (暖冬柔光).
"""

import math
import os
import time

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from live2d_rig import Live2DCharacterRig, OUTFIT_SKINS, OUTFIT_LEGACY_ALIAS, to_premul_u8, premul_over_u8

BASE_W = 360
BASE_H = 332
BUBBLE_PAD = 54
DESK_Y0 = 224.0
RIG_SIZE = 252  # 360x360 master rig scaled cleanly by 0.70 -> crisp 2x-supersampled character!
RIG_X = 58      # rig center x=180*0.7=126 -> canvas x=184
RIG_Y = 48      # face cleanly at y=74..194, real 5-fingered hands land at y=249..261!
SS = 4          # 4x supersampling for crisp hand-drawn cel-shaded props

# ---------------------------------------------------------------------------
# 5 Complete Hand-Drawn Desk + Keyboard + Mouse + Drink Skins!
# ---------------------------------------------------------------------------
DESK_SKINS = {
    "ice": {
        "name": "❄ 雪中客 · 冰晶蓝",
        "ink":         (38, 52, 73, 255),
        "desk_top":    (247, 251, 255, 255),
        "desk_band":   (232, 244, 255, 255),
        "desk_lip":    (200, 227, 248, 255),
        "desk_lip_sh": (156, 196, 230, 255),
        "kb_case":     (222, 236, 250, 255),
        "kb_base":     (172, 200, 230, 255),
        "kb_well":     (46, 66, 96, 255),
        "key_alpha":   (255, 255, 255, 255),
        "key_alpha_s": (212, 228, 245, 255),
        "key_mod":     (216, 235, 252, 255),
        "key_mod_s":   (170, 200, 232, 255),
        "key_acc":     (58, 120, 220, 255),
        "key_acc_s":   (38, 84, 168, 255),
        "glow":        (124, 218, 255, 255),
        "glow_hot":    (226, 249, 255, 255),
        "glow_s":      (72, 174, 238, 255),
        "mat_bg":      (204, 232, 250, 255),
        "mat_stitch":  (148, 192, 228, 255),
        "mat_emblem":  (245, 251, 255, 210),
        "mouse_top":   (248, 252, 255, 255),
        "mouse_sh":    (206, 224, 244, 255),
        "mouse_base":  (172, 202, 232, 255),
        "mouse_wheel": (58, 120, 220, 255),
        "hud_bg":      (22, 34, 54, 234),
        "hud_bd":      (124, 210, 250, 215),
        "hud_txt":     (236, 247, 255, 252),
        "drink_type":  "iced_coffee",
        "drink_main":  (92, 56, 40, 255),
        "drink_hi":    (128, 82, 58, 255),
        "drink_straw": (222, 242, 255, 255),
    },
    "midnight": {
        "name": "🌙 极夜霓虹 · 暗黑电竞",
        "ink":         (18, 24, 38, 255),
        "desk_top":    (36, 48, 70, 255),
        "desk_band":   (28, 38, 58, 255),
        "desk_lip":    (46, 70, 108, 255),
        "desk_lip_sh": (28, 46, 76, 255),
        "kb_case":     (28, 38, 56, 255),
        "kb_base":     (18, 26, 40, 255),
        "kb_well":     (14, 20, 32, 255),
        "key_alpha":   (56, 72, 100, 255),
        "key_alpha_s": (36, 48, 72, 255),
        "key_mod":     (44, 60, 88, 255),
        "key_mod_s":   (28, 40, 62, 255),
        "key_acc":     (56, 178, 245, 255),
        "key_acc_s":   (30, 122, 188, 255),
        "glow":        (90, 234, 255, 255),
        "glow_hot":    (220, 252, 255, 255),
        "glow_s":      (42, 178, 224, 255),
        "mat_bg":      (26, 38, 60, 255),
        "mat_stitch":  (74, 152, 214, 210),
        "mat_emblem":  (108, 216, 255, 190),
        "mouse_top":   (48, 62, 88, 255),
        "mouse_sh":    (34, 46, 68, 255),
        "mouse_base":  (24, 34, 52, 255),
        "mouse_wheel": (90, 232, 255, 255),
        "hud_bg":      (14, 22, 36, 242),
        "hud_bd":      (90, 226, 255, 230),
        "hud_txt":     (230, 248, 255, 255),
        "drink_type":  "iced_coffee",
        "drink_main":  (54, 34, 28, 255),
        "drink_hi":    (88, 56, 44, 255),
        "drink_straw": (110, 226, 255, 255),
    },
    "sakura": {
        "name": "🌸 樱雪初晴 · 柔粉奶油",
        "ink":         (74, 48, 64, 255),
        "desk_top":    (255, 249, 251, 255),
        "desk_band":   (255, 236, 243, 255),
        "desk_lip":    (248, 198, 218, 255),
        "desk_lip_sh": (232, 166, 194, 255),
        "kb_case":     (254, 228, 238, 255),
        "kb_base":     (234, 184, 206, 255),
        "kb_well":     (102, 66, 86, 255),
        "key_alpha":   (255, 253, 254, 255),
        "key_alpha_s": (244, 214, 226, 255),
        "key_mod":     (252, 212, 228, 255),
        "key_mod_s":   (232, 174, 198, 255),
        "key_acc":     (240, 126, 168, 255),
        "key_acc_s":   (204, 86, 132, 255),
        "glow":        (255, 164, 202, 255),
        "glow_hot":    (255, 240, 248, 255),
        "glow_s":      (236, 118, 166, 255),
        "mat_bg":      (253, 218, 232, 255),
        "mat_stitch":  (236, 168, 196, 255),
        "mat_emblem":  (255, 248, 251, 225),
        "mouse_top":   (255, 250, 252, 255),
        "mouse_sh":    (246, 210, 225, 255),
        "mouse_base":  (234, 182, 204, 255),
        "mouse_wheel": (240, 126, 168, 255),
        "hud_bg":      (62, 38, 54, 232),
        "hud_bd":      (252, 184, 212, 220),
        "hud_txt":     (255, 244, 249, 252),
        "drink_type":  "milkshake",
        "drink_main":  (246, 168, 194, 255),
        "drink_hi":    (255, 204, 222, 255),
        "drink_straw": (255, 134, 176, 255),
    },
    "matcha": {
        "name": "🍵 抹茶拿铁 · 奶油绿",
        "ink":         (48, 66, 52, 255),
        "desk_top":    (251, 253, 246, 255),
        "desk_band":   (236, 246, 228, 255),
        "desk_lip":    (194, 224, 182, 255),
        "desk_lip_sh": (156, 196, 144, 255),
        "kb_case":     (228, 240, 220, 255),
        "kb_base":     (180, 208, 170, 255),
        "kb_well":     (58, 78, 60, 255),
        "key_alpha":   (254, 254, 248, 255),
        "key_alpha_s": (222, 234, 212, 255),
        "key_mod":     (208, 232, 196, 255),
        "key_mod_s":   (166, 202, 152, 255),
        "key_acc":     (112, 172, 108, 255),
        "key_acc_s":   (78, 134, 78, 255),
        "glow":        (158, 236, 152, 255),
        "glow_hot":    (238, 255, 234, 255),
        "glow_s":      (108, 196, 106, 255),
        "mat_bg":      (210, 234, 200, 255),
        "mat_stitch":  (156, 196, 146, 255),
        "mat_emblem":  (250, 254, 246, 220),
        "mouse_top":   (252, 254, 248, 255),
        "mouse_sh":    (216, 232, 208, 255),
        "mouse_base":  (178, 208, 168, 255),
        "mouse_wheel": (112, 172, 108, 255),
        "hud_bg":      (34, 52, 38, 234),
        "hud_bd":      (166, 224, 156, 215),
        "hud_txt":     (244, 252, 242, 252),
        "drink_type":  "matcha",
        "drink_main":  (132, 178, 106, 255),
        "drink_hi":    (174, 212, 146, 255),
        "drink_straw": (244, 250, 236, 255),
    },
    "cafe": {
        "name": "☕ 冬日暖咖 · 焦糖原木",
        "ink":         (68, 48, 38, 255),
        "desk_top":    (246, 232, 214, 255),
        "desk_band":   (236, 216, 192, 255),
        "desk_lip":    (216, 178, 142, 255),
        "desk_lip_sh": (184, 142, 106, 255),
        "kb_case":     (238, 220, 198, 255),
        "kb_base":     (198, 168, 138, 255),
        "kb_well":     (76, 56, 44, 255),
        "key_alpha":   (255, 250, 242, 255),
        "key_alpha_s": (232, 214, 194, 255),
        "key_mod":     (232, 206, 178, 255),
        "key_mod_s":   (198, 166, 134, 255),
        "key_acc":     (176, 114, 72, 255),
        "key_acc_s":   (134, 82, 48, 255),
        "glow":        (255, 202, 132, 255),
        "glow_hot":    (255, 244, 224, 255),
        "glow_s":      (226, 152, 82, 255),
        "mat_bg":      (228, 202, 174, 255),
        "mat_stitch":  (186, 152, 120, 255),
        "mat_emblem":  (252, 244, 232, 215),
        "mouse_top":   (252, 246, 236, 255),
        "mouse_sh":    (230, 210, 188, 255),
        "mouse_base":  (198, 170, 142, 255),
        "mouse_wheel": (176, 114, 72, 255),
        "hud_bg":      (52, 36, 28, 234),
        "hud_bd":      (236, 190, 142, 215),
        "hud_txt":     (255, 246, 236, 252),
        "drink_type":  "latte",
        "drink_main":  (164, 110, 74, 255),
        "drink_hi":    (216, 172, 136, 255),
        "drink_straw": (244, 226, 202, 255),
    },
}

CHAR_MOODS = {
    "classic": "❄ 经典雪中客（原色冰蓝）",
    "night":   "🌙 极夜冷调（微蓝冷光）",
    "warm":    "🌸 暖冬柔光（暖粉微晕）",
}

# ---------------------------------------------------------------------------
# True 5-Row 65% Custom Mechanical Keyboard Layout (67 Individually Sculpted Keys!)
# Tuple: (kid, role, width_u, vks, legend_or_icon, hand_side)
# Total width per row = 15.5u -> 1:1 physical VK mapping for every real key!
# ---------------------------------------------------------------------------
CUSTOM_65_ROWS = [
    # Row 0: Esc, 1..0, -, =, Backspace, Del (15 keys, 15.5u)
    [
        ("ESC", "acc",   1.00, [0x1B, 0xC0],      "icon:esc",   "L"),
        ("1",   "alpha", 1.00, [0x31, 0x70],      "1",          "L"),
        ("2",   "alpha", 1.00, [0x32, 0x71],      "2",          "L"),
        ("3",   "alpha", 1.00, [0x33, 0x72],      "3",          "L"),
        ("4",   "alpha", 1.00, [0x34, 0x73],      "4",          "L"),
        ("5",   "alpha", 1.00, [0x35, 0x74],      "5",          "L"),
        ("6",   "alpha", 1.00, [0x36, 0x75],      "6",          "L"),
        ("7",   "alpha", 1.00, [0x37, 0x76],      "7",          "R"),
        ("8",   "alpha", 1.00, [0x38, 0x77],      "8",          "R"),
        ("9",   "alpha", 1.00, [0x39, 0x78],      "9",          "R"),
        ("0",   "alpha", 1.00, [0x30, 0x79],      "0",          "R"),
        ("-",   "alpha", 1.00, [0xBD, 0x7A],      "-",          "R"),
        ("=",   "alpha", 1.00, [0xBB, 0x7B],      "=",          "R"),
        ("BS",  "mod",   1.50, [0x08],            "icon:bs",    "R"),
        ("DEL", "mod",   1.00, [0x2E, 0x24],      "DL",         "R"),
    ],
    # Row 1: Tab, Q..P, [, ], \, PgUp (15 keys, 15.5u)
    [
        ("TAB", "mod",   1.40, [0x09],            "icon:tab",   "L"),
        ("Q",   "alpha", 1.00, [0x51],            "Q",          "L"),
        ("W",   "alpha", 1.00, [0x57],            "W",          "L"),
        ("E",   "alpha", 1.00, [0x45],            "E",          "L"),
        ("R",   "alpha", 1.00, [0x52],            "R",          "L"),
        ("T",   "alpha", 1.00, [0x54],            "T",          "L"),
        ("Y",   "alpha", 1.00, [0x59],            "Y",          "R"),
        ("U",   "alpha", 1.00, [0x55],            "U",          "R"),
        ("I",   "alpha", 1.00, [0x49],            "I",          "R"),
        ("O",   "alpha", 1.00, [0x4F],            "O",          "R"),
        ("P",   "alpha", 1.00, [0x50],            "P",          "R"),
        ("[",   "alpha", 1.00, [0xDB],            "[",          "R"),
        ("]",   "alpha", 1.00, [0xDD],            "]",          "R"),
        ("\\",  "mod",   1.10, [0xDC],            "\\",         "R"),
        ("PGU", "mod",   1.00, [0x21],            "PU",         "R"),
    ],
    # Row 2: Caps, A..L, ;, ', Enter, PgDn (14 keys, 15.5u)
    [
        ("CAP", "mod",   1.70, [0x14],            "CAP",        "L"),
        ("A",   "alpha", 1.00, [0x41],            "A",          "L"),
        ("S",   "alpha", 1.00, [0x53],            "S",          "L"),
        ("D",   "alpha", 1.00, [0x44],            "D",          "L"),
        ("F",   "alpha", 1.00, [0x46],            "F",          "L"),
        ("G",   "alpha", 1.00, [0x47],            "G",          "L"),
        ("H",   "alpha", 1.00, [0x48],            "H",          "R"),
        ("J",   "alpha", 1.00, [0x4A],            "J",          "R"),
        ("K",   "alpha", 1.00, [0x4B],            "K",          "R"),
        ("L",   "alpha", 1.00, [0x4C],            "L",          "R"),
        (";",   "alpha", 1.00, [0xBA],            ";",          "R"),
        ("'",   "alpha", 1.00, [0xDE],            "'",          "R"),
        ("ENT", "acc",   1.80, [0x0D],            "icon:ent",   "R"),
        ("PGD", "mod",   1.00, [0x22, 0x23],      "PD",         "R"),
    ],
    # Row 3: LShift, Z..M, ,, ., /, RShift, Up, Ins (14 keys, 15.5u)
    [
        ("SHF", "mod",   2.00, [0x10, 0xA0],      "icon:shf",   "L"),
        ("Z",   "alpha", 1.00, [0x5A],            "Z",          "L"),
        ("X",   "alpha", 1.00, [0x58],            "X",          "L"),
        ("C",   "alpha", 1.00, [0x43],            "C",          "L"),
        ("V",   "alpha", 1.00, [0x56],            "V",          "L"),
        ("B",   "alpha", 1.00, [0x42],            "B",          "L"),
        ("N",   "alpha", 1.00, [0x4E],            "N",          "R"),
        ("M",   "alpha", 1.00, [0x4D],            "M",          "R"),
        (",",   "alpha", 1.00, [0xBC],            ",",          "R"),
        (".",   "alpha", 1.00, [0xBE],            ".",          "R"),
        ("/",   "alpha", 1.00, [0xBF],            "/",          "R"),
        ("RSH", "mod",   1.50, [0xA1],            "icon:shf",   "R"),
        ("UP",  "acc",   1.00, [0x26],            "icon:up",    "R"),
        ("INS", "mod",   1.00, [0x2D],            "IN",         "R"),
    ],
    # Row 4: Ctrl, Win, Alt, Space, RAlt, Fn, Left, Down, Right (9 keys, 15.5u)
    [
        ("CTL", "mod",   1.30, [0x11, 0xA2],      "CT",         "L"),
        ("WIN", "mod",   1.20, [0x5B, 0x5C],      "icon:win",   "L"),
        ("ALT", "mod",   1.30, [0x12, 0xA4],      "AL",         "L"),
        ("SPC", "acc",   6.20, [0x20],            "icon:spc",   "L"),
        ("RAL", "mod",   1.25, [0xA5],            "AL",         "R"),
        ("FN",  "mod",   1.25, [0xA3],            "FN",         "R"),
        ("LFT", "acc",   1.00, [0x25],            "icon:lft",   "R"),
        ("DWN", "acc",   1.00, [0x28],            "icon:dwn",   "R"),
        ("RGT", "acc",   1.00, [0x27],            "icon:rgt",   "R"),
    ],
]

VK_TO_CHUNKY_ID = {}
LEFT_CHUNKY_KEYS = set()
RIGHT_CHUNKY_KEYS = set()
for _ri, _row in enumerate(CUSTOM_65_ROWS):
    for _ci, (_kid, _role, _w, _vks, _leg, _side) in enumerate(_row):
        for _vk in _vks:
            VK_TO_CHUNKY_ID[_vk] = _kid
        if _side == "L":
            LEFT_CHUNKY_KEYS.add(_kid)
        else:
            RIGHT_CHUNKY_KEYS.add(_kid)


# ---------------------------------------------------------------------------
# Compact Cute Desk Perspective (tight around the character's real hands!)
# u: 0..326 left->right along desk; v: 0..84 back->front across tabletop
# ---------------------------------------------------------------------------
def desk_pt(u: float, v: float, ss: float = 1.0):
    u_mid = 163.0
    persp = 0.94 + 0.08 * (v / 84.0)
    x = 17.0 + u_mid + (u - u_mid) * persp
    y = DESK_Y0 + v * 0.84 + u * 0.055
    return (x * ss, y * ss)


def poly_pts(uv_list, ss: float = 1.0):
    return [desk_pt(u, v, ss) for u, v in uv_list]


def premul_resize_pil(img: Image.Image, new_w: int, new_h: int) -> Image.Image:
    if img.size == (new_w, new_h):
        return img.convert("RGBA")
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    a = arr[:, :, 3:4] / 255.0
    pm = np.concatenate([arr[:, :, :3] * a, arr[:, :, 3:4]], axis=-1)
    pm_u8 = np.clip(np.round(pm), 0, 255).astype(np.uint8)
    res = np.asarray(
        Image.fromarray(pm_u8, "RGBA").resize((new_w, new_h), Image.Resampling.LANCZOS),
        dtype=np.float32,
    )
    ra = res[:, :, 3:4] / 255.0
    rgb = np.zeros_like(res[:, :, :3])
    valid = ra[:, :, 0] > (2.0 / 255.0)
    rgb[valid] = np.clip(res[:, :, :3][valid] / ra[valid], 0, 255)
    out_a = res[:, :, 3]
    out_a[~valid] = 0.0
    out = np.concatenate([np.round(rgb).astype(np.uint8), np.round(out_a[:, :, None]).astype(np.uint8)], axis=-1)
    return Image.fromarray(out, "RGBA")


def apply_char_mood(img: Image.Image, mood: str) -> Image.Image:
    if mood == "classic":
        return img
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    a = arr[:, :, 3:4] > 4
    if mood == "night":
        # Subtle crisp moonlit highlight without making warm anime skin look cold/blue
        mul = np.array([0.96, 0.98, 1.04], dtype=np.float32)
        add = np.array([-1.0, 0.0, 5.0], dtype=np.float32)
    else:  # warm
        # Soft cozy sakura / winter cafe warm glow!
        mul = np.array([1.04, 0.99, 0.95], dtype=np.float32)
        add = np.array([6.0, 2.0, 0.0], dtype=np.float32)
    rgb = arr[:, :, :3] * mul + add
    arr[:, :, :3] = np.where(a, np.clip(rgb, 0, 255), 0)
    return Image.fromarray(np.round(arr).astype(np.uint8), "RGBA")


def draw_soft_quad(draw: ImageDraw.ImageDraw, pts, fill, outline=None, width=0):
    draw.polygon(pts, fill=fill)
    if outline and width > 0:
        closed = list(pts) + [pts[0]]
        draw.line(closed, fill=outline, width=width, joint="curve")
        r = width * 0.48
        for px, py in pts:
            draw.ellipse([px - r, py - r, px + r, py + r], fill=outline)


def _load_keycap_font(px_size: int):
    for fn in ("segoeuib.ttf", "arialbd.ttf", "msyhbd.ttc", "consolab.ttf"):
        p = os.path.join(r"C:\Windows\Fonts", fn)
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, px_size)
            except Exception:
                pass
    return ImageFont.load_default()


def _blend_rgba(c1, c2, t: float, alpha_override=None):
    a = int(round(c1[3] * (1.0 - t) + c2[3] * t)) if alpha_override is None else int(alpha_override)
    return (
        max(0, min(255, int(round(c1[0] * (1.0 - t) + c2[0] * t)))),
        max(0, min(255, int(round(c1[1] * (1.0 - t) + c2[1] * t)))),
        max(0, min(255, int(round(c1[2] * (1.0 - t) + c2[2] * t)))),
        max(0, min(255, a)),
    )


def _draw_dashed_poly(draw: ImageDraw.ImageDraw, pts, fill, width: int, dash_len: float, gap_len: float):
    """Fine dashed embroidery stitching around the mousepad perimeter."""
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy)
        if L < 1.0:
            continue
        ux, uy = dx / L, dy / L
        pos = 0.0
        while pos < L:
            e = min(L, pos + dash_len)
            draw.line([(x0 + ux * pos, y0 + uy * pos), (x0 + ux * e, y0 + uy * e)], fill=fill, width=width)
            pos += dash_len + gap_len


def _draw_keycap_glyph(draw: ImageDraw.ImageDraw, kid: str, leg: str, cx: float, cy: float, kw_px: float, kh_px: float, col, font_1c, font_2c, ss: float):
    """Crisp 4x SSAA keycap legends, tactile homing bars & bespoke anime novelty icons!"""
    lw = max(1, int(round(1.05 * ss)))
    if leg.startswith("icon:"):
        ic = leg.split(":", 1)[1]
        r = min(kw_px, kh_px) * 0.25
        if ic == "esc":
            # Tiny 4-point snow crystal / star emblem on ESC novelty cap!
            draw.polygon([(cx, cy - r * 1.15), (cx + r * 0.42, cy), (cx, cy + r * 1.15), (cx - r * 0.42, cy)], fill=col)
            draw.polygon([(cx - r * 1.15, cy), (cx, cy - r * 0.42), (cx + r * 1.15, cy), (cx, cy + r * 0.42)], fill=col)
        elif ic == "spc":
            # Boutique novelty spacebar bar with centered diamond gem & hairline side wings!
            wing = kw_px * 0.28
            dr = kh_px * 0.22
            draw.line([(cx - wing, cy), (cx - dr * 1.8, cy)], fill=col, width=max(1, int(round(0.95 * ss))))
            draw.line([(cx + dr * 1.8, cy), (cx + wing, cy)], fill=col, width=max(1, int(round(0.95 * ss))))
            draw.polygon([(cx, cy - dr), (cx + dr * 1.2, cy), (cx, cy + dr), (cx - dr * 1.2, cy)], fill=col)
        elif ic == "ent":
            # Crisp return arrow (↵)
            rx, ry = kw_px * 0.22, kh_px * 0.16
            draw.line([(cx + rx, cy - ry), (cx + rx, cy + ry * 0.4), (cx - rx, cy + ry * 0.4)], fill=col, width=lw, joint="curve")
            draw.polygon([(cx - rx - 1.2 * ss, cy + ry * 0.4), (cx - rx + 1.6 * ss, cy + ry * 0.4 - 1.5 * ss), (cx - rx + 1.6 * ss, cy + ry * 0.4 + 1.5 * ss)], fill=col)
        elif ic == "bs":
            # Crisp backspace left arrow
            rx = kw_px * 0.22
            draw.line([(cx + rx, cy), (cx - rx * 0.7, cy)], fill=col, width=lw)
            draw.polygon([(cx - rx, cy), (cx - rx + 2.2 * ss, cy - 1.5 * ss), (cx - rx + 2.2 * ss, cy + 1.5 * ss)], fill=col)
        elif ic == "tab":
            rx = kw_px * 0.20
            draw.line([(cx - rx, cy), (cx + rx * 0.6, cy)], fill=col, width=lw)
            draw.polygon([(cx + rx, cy), (cx + rx - 2.0 * ss, cy - 1.4 * ss), (cx + rx - 2.0 * ss, cy + 1.4 * ss)], fill=col)
            draw.line([(cx + rx, cy - 1.6 * ss), (cx + rx, cy + 1.6 * ss)], fill=col, width=lw)
        elif ic == "shf":
            ry = kh_px * 0.22
            draw.polygon([(cx, cy - ry), (cx + ry * 1.15, cy + ry * 0.25), (cx - ry * 1.15, cy + ry * 0.25)], fill=col)
            draw.rectangle([cx - ry * 0.45, cy + ry * 0.2, cx + ry * 0.45, cy + ry * 0.95], fill=col)
        elif ic == "win":
            g = r * 0.85
            s_gap = max(1, int(round(0.45 * ss)))
            draw.rectangle([cx - g, cy - g, cx - s_gap, cy - s_gap], fill=col)
            draw.rectangle([cx + s_gap, cy - g, cx + g, cy - s_gap], fill=col)
            draw.rectangle([cx - g, cy + s_gap, cx - s_gap, cy + g], fill=col)
            draw.rectangle([cx + s_gap, cy + s_gap, cx + g, cy + g], fill=col)
        elif ic in ("up", "dwn", "lft", "rgt"):
            t = r * 0.92
            if ic == "up":
                pts = [(cx, cy - t), (cx + t, cy + t * 0.75), (cx - t, cy + t * 0.75)]
            elif ic == "dwn":
                pts = [(cx, cy + t), (cx + t, cy - t * 0.75), (cx - t, cy - t * 0.75)]
            elif ic == "lft":
                pts = [(cx - t, cy), (cx + t * 0.75, cy - t), (cx + t * 0.75, cy + t)]
            else:
                pts = [(cx + t, cy), (cx - t * 0.75, cy - t), (cx - t * 0.75, cy + t)]
            draw.polygon(pts, fill=col)
        return

    # Text legend (1-char alpha/num or 2-3 char compact mod)
    fnt = font_1c if len(leg) == 1 else font_2c
    bb = draw.textbbox((0, 0), leg, font=fnt)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.text((cx - tw * 0.5 - bb[0], cy - th * 0.52 - bb[1]), leg, font=fnt, fill=col)

    # Tactile homing bars on F and J keys (authentic mechanical keyboard detail!)
    if kid in ("F", "J"):
        hw = kw_px * 0.19
        hy = cy + kh_px * 0.27
        draw.line([(cx - hw, hy), (cx + hw, hy)], fill=col, width=max(1, int(round(0.85 * ss))))


def draw_sculpted_keycap(
    draw: ImageDraw.ImageDraw,
    u0, v0, u1, v1, ss,
    top_col, skirt_col, ink_col,
    kid: str, leg: str, role: str, skin: dict,
    font_1c, font_2c,
    ox_ss: float = 0.0, oy_ss: float = 0.0,
    sink_px: float = 0.0, pressed: bool = False,
):
    """
    Boutique 4x SSAA sculpted Cherry-profile PBT mechanical keycap!
    Features: plate contact shadow, dual-shaded 3D lower skirt, concave top dish with specular rim highlight,
    crisp subpixel legends & anime novelty icons, plus luminous switch-backlight bleed when pressed!
    """
    def pt(u, v, dy_ss=0.0):
        x, y = desk_pt(u, v, ss)
        return (x - ox_ss, y - oy_ss + dy_ss)

    lift = (3.5 - sink_px) * ss
    k_ink = max(1, int(round(1.05 * ss)))

    # 1. Switch-plate contact shadow (or luminous per-key RGB backlight bleed when pressed!)
    if pressed:
        gc = skin["glow"]
        h_pts = [pt(u0 - 0.8, v0 - 0.8, -0.8 * ss), pt(u1 + 0.8, v0 - 0.8, -0.8 * ss), pt(u1 + 0.8, v1 + 0.8, 0.5 * ss), pt(u0 - 0.8, v1 + 0.8, 0.5 * ss)]
        draw.polygon(h_pts, fill=(gc[0], gc[1], gc[2], 145))
        h2_pts = [pt(u0 - 0.35, v0 - 0.35, -1.0 * ss), pt(u1 + 0.35, v0 - 0.35, -1.0 * ss), pt(u1 + 0.35, v1 + 0.35, 0.2 * ss), pt(u0 - 0.35, v1 + 0.35, 0.2 * ss)]
        gh = skin["glow_hot"]
        draw.polygon(h2_pts, fill=(gh[0], gh[1], gh[2], 165))
    else:
        sh_pts = [pt(u0 + 0.3, v0 + 0.5, 1.0 * ss), pt(u1 + 0.5, v0 + 0.5, 1.0 * ss), pt(u1 + 0.5, v1 + 0.7, 1.2 * ss), pt(u0 + 0.3, v1 + 0.7, 1.2 * ss)]
        draw.polygon(sh_pts, fill=(10, 16, 28, 72))

    b_bl, b_br, b_fr, b_fl = pt(u0, v0), pt(u1, v0), pt(u1, v1), pt(u0, v1)
    ins_u = min(1.05, (u1 - u0) * 0.115)
    ins_v = min(1.05, (v1 - v0) * 0.13)
    t_bl = pt(u0 + ins_u, v0 + ins_v, -lift)
    t_br = pt(u1 - ins_u, v0 + ins_v, -lift)
    t_fr = pt(u1 - ins_u, v1 - ins_v, -lift)
    t_fl = pt(u0 + ins_u, v1 - ins_v, -lift)

    # 2. Dual-shaded 3D PBT keycap lower skirt (darker right flank for crisp 3D volume!)
    right_sh = _blend_rgba(skirt_col, ink_col, 0.22, 255)
    draw.polygon([b_bl, b_br, b_fr, b_fl], fill=skirt_col)
    draw.polygon([t_fl, t_fr, b_fr, b_fl], fill=skirt_col)
    draw.polygon([t_br, b_br, b_fr, t_fr], fill=right_sh)
    # Outer keycap contour
    draw.line([b_bl, b_br, b_fr, b_fl, b_bl], fill=ink_col, width=k_ink, joint="curve")

    # 3. Sculpted concave PBT top face + subtle satin dish shading + bright upper-left rim highlight!
    draw.polygon([t_bl, t_br, t_fr, t_fl], fill=top_col)
    # Soft lower concave scoop shade inside top face
    dish_sh = _blend_rgba(top_col, skirt_col, 0.34, 255)
    m_fl = (t_bl[0] * 0.32 + t_fl[0] * 0.68, t_bl[1] * 0.32 + t_fl[1] * 0.68)
    m_fr = (t_br[0] * 0.32 + t_fr[0] * 0.68, t_br[1] * 0.32 + t_fr[1] * 0.68)
    draw.polygon([m_fl, m_fr, t_fr, t_fl], fill=dish_sh)
    # Crisp upper-left satin specular rim highlight (makes every single key gleam cleanly!)
    hi_col = (255, 255, 255, 175) if top_col[0] + top_col[1] + top_col[2] > 320 else (180, 224, 255, 130)
    draw.line([t_fl, t_bl, t_br], fill=hi_col, width=max(1, int(round(0.85 * ss))))
    # Crisp fine top-cap bevel rim
    bevel_col = _blend_rgba(ink_col, skirt_col, 0.35, 210)
    draw.line([t_bl, t_br, t_fr, t_fl, t_bl], fill=bevel_col, width=max(1, int(round(0.75 * ss))), joint="curve")

    # 4. Crisp 4x SSAA Legend / Novelty Icon centered on sculpted top face!
    cx = (t_bl[0] + t_br[0] + t_fr[0] + t_fl[0]) * 0.25
    cy = (t_bl[1] + t_br[1] + t_fr[1] + t_fl[1]) * 0.25
    kw_px = math.hypot(t_br[0] - t_bl[0], t_br[1] - t_bl[1])
    kh_px = math.hypot(t_fl[0] - t_bl[0], t_fl[1] - t_bl[1])

    lum_top = 0.299 * top_col[0] + 0.587 * top_col[1] + 0.114 * top_col[2]
    if pressed:
        leg_col = (24, 38, 60, 245) if lum_top > 155 else (250, 254, 255, 250)
    elif role == "acc":
        leg_col = (250, 253, 255, 242)
    elif lum_top < 115:
        # Dark midnight keycaps get crisp glowing cool-cyan legends!
        leg_col = (176, 226, 255, 228)
    else:
        # Light PBT keycaps get classy muted dyesub legends!
        leg_col = _blend_rgba(ink_col, top_col, 0.28, 228)

    _draw_keycap_glyph(draw, kid, leg, cx, cy, kw_px, kh_px, leg_col, font_1c, font_2c, ss)


def draw_coiled_aviator_cable(draw: ImageDraw.ImageDraw, skin: dict, ss: float):
    """Hand-drawn braided coiled mechanical keyboard aviator cable (螺旋航空插头数据线) along desk back edge!"""
    ink = skin["ink"]
    braid = skin["key_acc"]
    braid_hi = skin["glow"]
    metal = (212, 224, 238, 255) if skin["desk_top"][0] > 120 else (130, 152, 182, 255)
    metal_sh = (138, 154, 178, 255) if skin["desk_top"][0] > 120 else (72, 92, 118, 255)

    # USB-C plug housing exiting keyboard rear-left port at (u=53, v=5.2)
    p0 = desk_pt(53.0, 5.4, ss)
    p1 = desk_pt(53.0, 1.5, ss)
    p2 = desk_pt(64.0, 1.5, ss)
    # Straight short lead from USB-C plug to aviator connector
    draw.line([p0, p1, p2], fill=ink, width=int(4.2 * ss), joint="curve")
    draw.line([p0, p1, p2], fill=braid, width=int(2.2 * ss), joint="curve")
    # USB-C strain-relief collar
    ux, uy = desk_pt(53.0, 4.7, ss)
    draw.rounded_rectangle([ux - 2.5 * ss, uy - 2.0 * ss, ux + 2.5 * ss, uy + 1.6 * ss], radius=1.1 * ss, fill=metal, outline=ink, width=int(1.15 * ss))

    # GX16 Anodized Metallic Aviator Connector Cylinder (u=64..80, v=1.5)
    av_l = desk_pt(64.0, 1.5, ss)
    av_r = desk_pt(79.5, 1.5, ss)
    draw.line([av_l, av_r], fill=ink, width=int(5.8 * ss))
    draw.line([av_l, av_r], fill=metal, width=int(3.7 * ss))
    draw.line([(av_l[0], av_l[1] - 0.85 * ss), (av_r[0], av_r[1] - 0.85 * ss)], fill=(255, 255, 255, 175), width=max(1, int(0.95 * ss)))
    for frac in (0.30, 0.50, 0.70):
        rx = av_l[0] + (av_r[0] - av_l[0]) * frac
        ry = av_l[1] + (av_r[1] - av_l[1]) * frac
        draw.line([(rx, ry - 2.0 * ss), (rx, ry + 2.0 * ss)], fill=metal_sh if frac != 0.50 else ink, width=max(1, int(1.05 * ss)))

    # 8 Crisp Overlapping Braided Spring Coils (u=81..114, v=1.5)
    n_coils = 8
    for i in range(n_coils):
        cu = 81.5 + i * 3.8
        cx, cy = desk_pt(cu, 1.5, ss)
        rx_c, ry_c = 2.4 * ss, 3.2 * ss
        draw.ellipse([cx - rx_c, cy - ry_c, cx + rx_c, cy + ry_c], fill=braid, outline=ink, width=int(1.2 * ss))
        draw.arc([cx - rx_c + 0.7 * ss, cy - ry_c + 0.5 * ss, cx + rx_c - 0.7 * ss, cy + ry_c - 0.5 * ss], start=200, end=330, fill=braid_hi, width=max(1, int(0.9 * ss)))

    # Trailing tail curving cleanly off back edge of desk
    t0 = desk_pt(112.0, 1.5, ss)
    t1 = desk_pt(118.0, -0.2, ss)
    draw.line([t0, t1], fill=ink, width=int(3.8 * ss))
    draw.line([t0, t1], fill=braid, width=int(2.0 * ss))


def draw_rotary_knob(draw: ImageDraw.ImageDraw, u: float, v: float, skin: dict, ss: float):
    """3D Anodized CNC Rotary Volume Knob (客制化金属音量旋钮) on upper-right bezel!"""
    ink = skin["ink"]
    cx, cy = desk_pt(u, v, ss)
    rx, ry = 5.4 * ss, 3.6 * ss
    # Drop shadow
    draw.ellipse([cx - rx + 0.8 * ss, cy - ry + 1.8 * ss, cx + rx + 1.2 * ss, cy + ry + 2.2 * ss], fill=(12, 20, 34, 80))
    # 3D Knurled cylindrical base skirt
    skirt_c = _blend_rgba(skin["key_acc_s"], ink, 0.25, 255)
    draw.ellipse([cx - rx, cy - ry + 1.2 * ss, cx + rx, cy + ry + 1.8 * ss], fill=skirt_c, outline=ink, width=int(1.3 * ss))
    # Top anodized metallic face lifted cleanly
    top_y = cy - 1.3 * ss
    top_c = _blend_rgba(skin["key_acc"], (255, 255, 255, 255), 0.22, 255)
    draw.ellipse([cx - rx * 0.94, top_y - ry * 0.88, cx + rx * 0.94, top_y + ry * 0.88], fill=top_c, outline=ink, width=int(1.2 * ss))
    # Brushed inner specular crescent + glowing position indicator dot!
    draw.arc([cx - rx * 0.68, top_y - ry * 0.62, cx + rx * 0.68, top_y + ry * 0.62], start=200, end=340, fill=(255, 255, 255, 195), width=max(1, int(1.0 * ss)))
    ix, iy = cx + rx * 0.36, top_y - ry * 0.12
    dr = 1.05 * ss
    draw.ellipse([ix - dr, iy - dr, ix + dr, iy + dr], fill=skin["glow_hot"])


def draw_desk_drink(draw: ImageDraw.ImageDraw, skin: dict, ss: float):
    """Cute cel-shaded themed desk drink (Iced Coffee / Milkshake / Matcha / Hot Latte) on left desk corner!"""
    ink = skin["ink"]
    cx, cy = desk_pt(19.5, 25.0, ss)
    # Coaster with subtle inner ring
    draw.ellipse(
        [cx - 16.5 * ss, cy - 4.4 * ss, cx + 16.5 * ss, cy + 6.8 * ss],
        fill=skin["mat_bg"], outline=ink, width=int(1.9 * ss),
    )
    draw.ellipse(
        [cx - 13.0 * ss, cy - 2.8 * ss, cx + 13.0 * ss, cy + 5.0 * ss],
        fill=None, outline=skin["mat_stitch"], width=max(1, int(1.0 * ss)),
    )

    bot_y = cy + 1.5 * ss
    top_y = cy - 30.5 * ss
    bw = 10.2 * ss
    tw = 13.4 * ss

    straw = [
        (cx - 2.2 * ss, top_y),
        (cx + 1.0 * ss, top_y),
        (cx - 4.8 * ss, top_y - 13.5 * ss),
        (cx - 8.0 * ss, top_y - 12.5 * ss),
    ]
    cup = [(cx - tw, top_y), (cx + tw, top_y), (cx + bw, bot_y), (cx - bw, bot_y)]
    draw.polygon(cup, fill=(244, 249, 255, 238))

    liq_top = top_y + 7.5 * ss
    lw_t, lw_b = tw - 2.4 * ss, bw - 1.4 * ss
    draw.polygon([(cx - lw_t, liq_top), (cx + lw_t, liq_top), (cx + lw_b, bot_y - 1.5 * ss), (cx - lw_b, bot_y - 1.5 * ss)], fill=skin["drink_main"])
    draw.polygon([(cx + 1 * ss, liq_top + 1 * ss), (cx + lw_t - 1 * ss, liq_top + 1 * ss), (cx + lw_b - 1 * ss, bot_y - 2 * ss), (cx + 1 * ss, bot_y - 2 * ss)], fill=skin["drink_hi"])

    if skin["drink_type"] in ("milkshake", "matcha", "latte"):
        for ox in (-6.8, -2, 3, 7.2):
            r = 4.0 * ss
            draw.ellipse([cx + ox * ss - r, liq_top - r * 0.7, cx + ox * ss + r, liq_top + r * 0.7], fill=(255, 252, 248, 245))
    else:
        for ix, iy, rd in [(-4.6, 10.5, 1.8), (1.0, 11.2, -1.4), (5.6, 10.0, 1.4)]:
            icx, icy = cx + ix * ss, top_y + iy * ss
            r = 2.8 * ss
            draw.polygon([(icx - r, icy - r + rd), (icx + r, icy - r - rd), (icx + r, icy + r - rd), (icx - r, icy + r + rd)], fill=(220, 242, 255, 215))

    draw.polygon([(cx - tw + 2.8 * ss, top_y + 4 * ss), (cx - tw + 5.2 * ss, top_y + 4 * ss), (cx - bw + 4 * ss, bot_y - 4 * ss), (cx - bw + 2 * ss, bot_y - 4 * ss)], fill=(255, 255, 255, 155))
    draw.line(cup + [cup[0]], fill=ink, width=int(2.0 * ss), joint="curve")
    draw.ellipse([cx - tw - 1.6 * ss, top_y - 3.6 * ss, cx + tw + 1.6 * ss, top_y + 3.6 * ss], fill=(246, 251, 255, 245), outline=ink, width=int(1.9 * ss))
    draw.polygon(straw, fill=skin["drink_straw"])
    draw.line(straw + [straw[0]], fill=ink, width=int(1.7 * ss), joint="curve")


def draw_mat_emblem(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, skin: dict):
    """Detailed snow-flower / botanical mousepad corner emblem with delicate inner ring & petal veins."""
    col = skin["mat_emblem"]
    # Outer faint decorative halo ring
    draw.ellipse([cx - r * 1.18, cy - r * 0.98, cx + r * 1.18, cy + r * 0.98], fill=None, outline=skin["mat_stitch"], width=max(1, int(0.8 * SS)))
    for ang in (0, 90, 180, 270):
        rad = math.radians(ang + 12)
        px = cx + math.cos(rad) * r * 0.62
        py = cy + math.sin(rad) * r * 0.50
        pr = r * 0.44
        draw.ellipse([px - pr, py - pr * 0.85, px + pr, py + pr * 0.85], fill=col)
    for ang in (45, 135, 225, 315):
        rad = math.radians(ang + 12)
        px = cx + math.cos(rad) * r * 0.52
        py = cy + math.sin(rad) * r * 0.42
        pr = r * 0.22
        draw.ellipse([px - pr, py - pr * 0.85, px + pr, py + pr * 0.85], fill=(col[0], col[1], col[2], 140))
    draw.ellipse([cx - r * 0.24, cy - r * 0.22, cx + r * 0.24, cy + r * 0.22], fill=skin["key_acc"])
    draw.ellipse([cx - r * 0.09, cy - r * 0.08, cx + r * 0.09, cy + r * 0.08], fill=(255, 255, 255, 220))


def build_mouse_sprite(skin: dict, state: str = "idle") -> Image.Image:
    """Boutique ergonomic wireless gaming mouse with knurled glowing scroll wheel, DPI LED & side thumb buttons (4x SSAA)."""
    mw, mh = 54, 42
    im = Image.new("RGBA", (mw * SS, mh * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    ink = skin["ink"]

    # Soft desk contact shadow + subtle front underglow accent
    d.ellipse([7 * SS, 14 * SS, 48 * SS, 38 * SS], fill=(16, 26, 44, 62))
    gc = skin["glow"]
    d.arc([7 * SS, 9 * SS, 47 * SS, 35 * SS], start=195, end=345, fill=(gc[0], gc[1], gc[2], 125), width=int(2.8 * SS))

    # Ergonomic lower base shell
    d.rounded_rectangle([7 * SS, 11 * SS, 47 * SS, 35 * SS], radius=12.5 * SS, fill=skin["mouse_base"], outline=ink, width=int(2.1 * SS))

    # Sculpted upper shell
    tx0, ty0, tx1, ty1 = 8 * SS, 5 * SS, 46 * SS, 30 * SS
    d.rounded_rectangle([tx0, ty0, tx1, ty1], radius=12 * SS, fill=skin["mouse_top"], outline=ink, width=int(2.0 * SS))

    mid_x = (tx0 + tx1) // 2
    btn_y = int(ty0 + (ty1 - ty0) * 0.50)

    # Active LMB / RMB luminous glow panels
    if state in ("lmb", "both"):
        d.pieslice([tx0 + 2 * SS, ty0 + 2 * SS, tx1 - 2 * SS, ty0 + 22 * SS], start=180, end=270, fill=skin["glow"])
        d.rectangle([tx0 + 2 * SS, ty0 + 10 * SS, mid_x - 1 * SS, btn_y], fill=skin["glow"])
    if state in ("rmb", "both"):
        d.pieslice([tx0 + 2 * SS, ty0 + 2 * SS, tx1 - 2 * SS, ty0 + 22 * SS], start=270, end=360, fill=skin["key_acc"])
        d.rectangle([mid_x + 1 * SS, ty0 + 10 * SS, tx1 - 2 * SS, btn_y], fill=skin["key_acc"])

    # Soft rear palm contour shade + glossy highlight strip
    d.arc([tx0 + 4 * SS, ty0 + 9 * SS, tx1 - 4 * SS, ty1 - 3 * SS], start=18, end=162, fill=skin["mouse_sh"], width=int(3.0 * SS))
    d.arc([tx0 + 5 * SS, ty0 + 3 * SS, tx1 - 5 * SS, ty1 - 8 * SS], start=205, end=255, fill=(255, 255, 255, 165), width=int(1.6 * SS))

    # Crisp split-button seam + scroll well recess
    d.line([(tx0 + 2 * SS, btn_y), (tx1 - 2 * SS, btn_y)], fill=ink, width=int(1.5 * SS))
    d.line([(mid_x, ty0 + 1 * SS), (mid_x, btn_y)], fill=ink, width=int(1.5 * SS))
    d.rounded_rectangle([mid_x - 3.0 * SS, ty0 + 3.2 * SS, mid_x + 3.0 * SS, ty0 + 12.2 * SS], radius=2.4 * SS, fill=skin["kb_well"])

    # Knurled glowing metallic scroll wheel (with 3 tiny grip ridges!)
    d.rounded_rectangle([mid_x - 2.1 * SS, ty0 + 4.0 * SS, mid_x + 2.1 * SS, ty0 + 11.4 * SS], radius=1.8 * SS, fill=skin["mouse_wheel"], outline=ink, width=int(1.2 * SS))
    for wy in (5.6, 7.6, 9.6):
        d.line([(mid_x - 1.3 * SS, ty0 + wy * SS), (mid_x + 1.3 * SS, ty0 + wy * SS)], fill=(255, 255, 255, 165), width=max(1, int(0.8 * SS)))

    # Tiny glowing DPI status LED right below scroll wheel + subtle logo diamond on palm rest
    dpi_y = btn_y + 2.8 * SS
    d.ellipse([mid_x - 1.2 * SS, dpi_y - 1.2 * SS, mid_x + 1.2 * SS, dpi_y + 1.2 * SS], fill=skin["glow_hot"])
    ly = btn_y + 7.2 * SS
    dr = 2.1 * SS
    d.polygon([(mid_x, ly - dr), (mid_x + dr * 0.75, ly), (mid_x, ly + dr), (mid_x - dr * 0.75, ly)], fill=skin["mouse_sh"])

    # Twin ergonomic side thumb buttons on left flank!
    d.rounded_rectangle([tx0 - 1.2 * SS, btn_y - 2.5 * SS, tx0 + 1.3 * SS, btn_y + 1.5 * SS], radius=0.9 * SS, fill=skin["key_acc"], outline=ink, width=int(1.0 * SS))
    d.rounded_rectangle([tx0 - 1.0 * SS, btn_y + 2.2 * SS, tx0 + 1.4 * SS, btn_y + 5.8 * SS], radius=0.9 * SS, fill=skin["key_mod"], outline=ink, width=int(1.0 * SS))

    d.rounded_rectangle([tx0, ty0, tx1, ty1], radius=12 * SS, fill=None, outline=ink, width=int(2.0 * SS))

    rot = im.rotate(-3.5, resample=Image.Resampling.BICUBIC, expand=False)
    return premul_resize_pil(rot, mw * 2, mh * 2)


def draw_slap_sparks(draw: ImageDraw.ImageDraw, cx: float, cy: float, side: str, skin: dict, scale: float):
    """Tiny crisp anime cel-shaded tap lines right next to the character's real 5-fingered hand!"""
    s = scale
    dir_x = -1 if side == "L" else 1
    for idx, (ox, oy, ang) in enumerate([(dir_x * 11, -7, -26), (dir_x * 14, 0, 4), (dir_x * 10, 7, 32)]):
        x0 = cx + ox * s
        y0 = cy + oy * s
        rad = math.radians(ang)
        x1 = x0 + dir_x * math.cos(rad) * 7.0 * s
        y1 = y0 + math.sin(rad) * 7.0 * s
        draw.line([(x0, y0), (x1, y1)], fill=skin["ink"], width=max(2, int(round(2.8 * s))))
        draw.line([(x0, y0), (x1, y1)], fill=skin["glow_hot"] if idx == 1 else skin["glow"], width=max(1, int(round(1.5 * s))))


class BongoDeskRenderer:
    """
    60 FPS True Live2D 2.5D Rig + 6 Real Character Outfits + 5 Hand-Drawn Desk Skins!
    Composites directly in premultiplied uint8 BGRA for silky smooth real-time animation!
    """

    def __init__(
        self,
        assets_dir: str,
        _unused_layout,
        font_main,
        font_small,
        font_tiny,
        skin_id: str = "ice",
        outfit_id: str = "chuxue",
    ):
        self.assets_dir = assets_dir
        self.font_main = font_main
        self.font_small = font_small
        self.font_tiny = font_tiny

        self.skin_id = skin_id if skin_id in DESK_SKINS else "ice"
        outfit_id = OUTFIT_LEGACY_ALIAS.get(outfit_id, outfit_id)
        self.outfit_id = outfit_id if outfit_id in OUTFIT_SKINS else "chuxue"

        # True 60 FPS Live2D 2.5D Rig + Physics Engine!
        self.live2d = Live2DCharacterRig(assets_dir, outfit_id=self.outfit_id)

        # Skin-specific 1x caches (built lazily & cached -> instant zero-lag skin switching!)
        self._skin_cache = {}
        self._active_until = 0.0
        self._last_draw = -1.0
        self.scale = 1.0
        self.canvas_w = BASE_W
        self.canvas_h = BASE_H

        # Premultiplied uint8 scaled caches for blazing 60fps Win32 rendering!
        self._desk_pm = None
        self._mouse_pm = {}
        self._keys_pm = {}
        self._key_centers = {}
        self._pill_cache = (None, None)   # (sig, (x, y, pm_u8))
        self._bub_cache = (None, None)    # (sig, (w, h, pm_u8))

        # Real-time hand & mouse 2-point Live2D tracking kinematics (in 1x canvas coordinates!)
        self.mouse_u = 250.0
        self.mouse_v = 36.0
        self.target_mouse_u = 250.0
        self.target_mouse_v = 36.0

        self.left_pos_x = 114.0
        self.left_pos_y = 250.0
        self.left_tgt_x = 114.0
        self.left_tgt_y = 250.0
        self.left_slap_until = 0.0
        self.left_slam_until = 0.0
        self.left_last_hit_t = 0.0

        mx0, my0 = desk_pt(self.mouse_u, self.mouse_v, 1.0)
        self.right_pos_x = mx0 - 1.0
        self.right_pos_y = my0 - 5.5
        self.right_key_x = 186.0
        self.right_key_y = 262.0
        self.right_slap_until = 0.0
        self.right_slam_until = 0.0
        self.right_on_keys_until = 0.0
        self.torso_lean_x = 0.0

        self._ensure_skin_built(self.skin_id)
        self._rebuild_scaled_assets()

    def _ensure_skin_built(self, skin_id: str):
        """Build 4x SSAA boutique 65% custom mechanical keyboard (67 sculpted keys + aviator cable + rotary knob) + stitched mousepad + wireless mouse."""
        if skin_id in self._skin_cache:
            return
        skin = DESK_SKINS[skin_id]
        ink = skin["ink"]
        ink_w = max(2, int(round(2.1 * SS)))
        is_dark = (skin["desk_top"][0] < 120)

        font_1c = _load_keycap_font(int(round(4.7 * SS)))
        font_2c = _load_keycap_font(int(round(3.6 * SS)))

        # 1. Static 4x SSAA Desk + Coiled Aviator Cable + CNC 65% Case + 67 Sculpted PBT Keys + Stitched Mousepad + Corner Drink
        buf = Image.new("RGBA", (BASE_W * SS, BASE_H * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(buf)

        # Desk front lip & underside shadow
        lip_h = 12.0 * SS
        p_fl, p_fr, p_br, p_bl = desk_pt(0, 84, SS), desk_pt(326, 84, SS), desk_pt(326, 0, SS), desk_pt(0, 0, SS)
        lip_fl = (p_fl[0], p_fl[1] + lip_h)
        lip_fr = (p_fr[0], p_fr[1] + lip_h)
        lip_mid_l = (p_fl[0], p_fl[1] + lip_h * 0.55)
        lip_mid_r = (p_fr[0], p_fr[1] + lip_h * 0.55)
        d.polygon([
            (lip_fl[0] + 2 * SS, lip_fl[1] + 2 * SS),
            (lip_fr[0] - 2 * SS, lip_fr[1] + 2 * SS),
            (lip_fr[0] - 4 * SS, lip_fr[1] + 7 * SS),
            (lip_fl[0] + 4 * SS, lip_fl[1] + 7 * SS),
        ], fill=(18, 28, 44, 48))
        d.polygon([p_fl, p_fr, lip_fr, lip_fl], fill=skin["desk_lip"])
        d.polygon([lip_mid_l, lip_mid_r, lip_fr, lip_fl], fill=skin["desk_lip_sh"])
        d.line([p_fl, lip_fl, lip_fr, p_fr], fill=ink, width=ink_w, joint="curve")

        # Tabletop surface + soft front highlight band
        draw_soft_quad(d, [p_bl, p_br, p_fr, p_fl], fill=skin["desk_top"], outline=ink, width=ink_w)
        d.polygon(poly_pts([(2, 62), (324, 62), (324, 83), (2, 83)], SS), fill=skin["desk_band"])
        d.line([p_bl, p_br, p_fr, p_fl, p_bl], fill=ink, width=ink_w, joint="curve")

        # Cozy Finely Stitched Mousepad (u=215..313, v=9..77)
        mp_pts = poly_pts([(215, 9), (313, 9), (313, 77), (215, 77)], SS)
        # Subtle mousepad cast edge thickness
        mp_sh = [(pt[0] + 0.5 * SS, pt[1] + 1.4 * SS) for pt in mp_pts]
        d.polygon(mp_sh, fill=(16, 26, 44, 52))
        draw_soft_quad(d, mp_pts, fill=skin["mat_bg"], outline=ink, width=max(2, int(round(1.7 * SS))))
        st_pts = poly_pts([(218.5, 12.5), (309.5, 12.5), (309.5, 73.5), (218.5, 73.5)], SS)
        _draw_dashed_poly(d, st_pts, fill=skin["mat_stitch"], width=max(1, int(round(1.1 * SS))), dash_len=3.2 * SS, gap_len=2.1 * SS)
        ex, ey = desk_pt(292.0, 61.5, SS)
        draw_mat_emblem(d, ex, ey, 9.6 * SS, skin)

        # Braided Coiled Aviator Cable along back-left of desk behind keyboard!
        draw_coiled_aviator_cable(d, skin, SS)

        # Boutique CNC 65% Custom Keyboard Chassis (u=38.5..210.5, v=4.8..77.5 -> clean top bezel clearance!)
        # 1) Soft luminous case underglow aura on tabletop
        gc = skin["glow"]
        ug_pts = [(pt[0], pt[1] + 4.8 * SS) for pt in poly_pts([(37.0, 5.8), (212.0, 5.8), (212.0, 79.2), (37.0, 79.2)], SS)]
        d.polygon(ug_pts, fill=(gc[0], gc[1], gc[2], 105 if is_dark else 62))
        sh_kb = [(pt[0] + 1.0 * SS, pt[1] + 6.0 * SS) for pt in poly_pts([(39.0, 73.0), (210.0, 73.0), (210.0, 78.2), (39.0, 78.2)], SS)]
        d.polygon(sh_kb, fill=(14, 22, 36, 68))

        # 2) Two-piece 3D CNC sloped base wall + front glowing accent strip
        kb_base_pts = [(pt[0], pt[1] + 4.4 * SS) for pt in poly_pts([(38.5, 4.8), (210.5, 4.8), (210.5, 77.5), (38.5, 77.5)], SS)]
        draw_soft_quad(d, kb_base_pts, fill=skin["kb_base"], outline=ink, width=max(2, int(round(1.85 * SS))))
        fl_strip = [(pt[0], pt[1] + 2.6 * SS) for pt in poly_pts([(48.0, 77.5), (201.0, 77.5)], SS)]
        d.line(fl_strip, fill=(gc[0], gc[1], gc[2], 215 if is_dark else 160), width=max(1, int(round(1.3 * SS))))

        # 3) Upper CNC Top Frame + Specular Rim Bevel
        kb_top_pts = poly_pts([(38.5, 4.8), (210.5, 4.8), (210.5, 77.5), (38.5, 77.5)], SS)
        draw_soft_quad(d, kb_top_pts, fill=skin["kb_case"], outline=ink, width=max(2, int(round(1.8 * SS))))
        rim_pts = poly_pts([(39.6, 76.2), (39.6, 5.9), (209.4, 5.9)], SS)
        rim_col = (255, 255, 255, 165) if not is_dark else (118, 174, 232, 130)
        d.line(rim_pts, fill=rim_col, width=max(1, int(round(1.0 * SS))))

        # 4) Top Bezel Boutique Accents: Recessed CNC Nameplate + 3 Glowing Status LEDs + 3D Rotary Volume Knob!
        # Sleek brushed nameplate badge (u=144..174, v=6.3..10.1 -> cleanly above Row 0 keycaps!)
        np_pts = poly_pts([(144, 6.3), (174, 6.3), (174, 10.1), (144, 10.1)], SS)
        np_fill = _blend_rgba(skin["kb_base"], skin["kb_case"], 0.35, 255)
        draw_soft_quad(d, np_pts, fill=np_fill, outline=ink, width=max(1, int(round(0.95 * SS))))
        nx_c, ny_c = desk_pt(159.0, 8.2, SS)
        d.line([desk_pt(147.0, 8.2, SS), desk_pt(155.5, 8.2, SS)], fill=skin["key_acc"], width=max(1, int(round(0.85 * SS))))
        d.line([desk_pt(162.5, 8.2, SS), desk_pt(171.0, 8.2, SS)], fill=skin["key_acc"], width=max(1, int(round(0.85 * SS))))
        dr_n = 1.45 * SS
        d.polygon([(nx_c, ny_c - dr_n), (nx_c + dr_n * 0.9, ny_c), (nx_c, ny_c + dr_n), (nx_c - dr_n * 0.9, ny_c)], fill=skin["glow_hot"] if is_dark else skin["key_acc"])

        # 3 Tiny Glowing Status LEDs (CAPS / LAYER / BT) at u=180.5, 185.2, 189.9, v=8.2
        for li, lu in enumerate((180.5, 185.2, 189.9)):
            lx, ly = desk_pt(lu, 8.2, SS)
            lr_g = 1.8 * SS
            lr_c = 0.95 * SS
            if li < 2:
                d.ellipse([lx - lr_g, ly - lr_g, lx + lr_g, ly + lr_g], fill=(gc[0], gc[1], gc[2], 125))
                d.ellipse([lx - lr_c, ly - lr_c, lx + lr_c, ly + lr_c], fill=skin["glow_hot"])
            else:
                d.ellipse([lx - lr_c, ly - lr_c, lx + lr_c, ly + lr_c], fill=skin["kb_well"])

        # 3D Knurled Anodized Rotary Volume Knob cleanly seated on upper-right bezel!
        draw_rotary_knob(d, 202.0, 8.4, skin, SS)

        # 5) Dark Sunken Anodized Switch Plate Well (u=41.0..208.0, v=13.2..75.2)
        well_pts = poly_pts([(41.0, 13.2), (208.0, 13.2), (208.0, 75.2), (41.0, 75.2)], SS)
        draw_soft_quad(d, well_pts, fill=skin["kb_well"], outline=ink, width=max(1, int(round(1.3 * SS))))
        d.line(poly_pts([(41.8, 74.6), (207.2, 74.6), (207.2, 13.8)], SS), fill=(255, 255, 255, 45), width=max(1, int(round(0.8 * SS))))

        # 6) 5 Crisp Rows of 67 Individually Sculpted Cherry-Profile PBT Keycaps!
        pressed_keys = {}
        key_centers = {}
        kb_u0, kb_u1 = 42.0, 207.0
        kb_v0, kb_v1 = 15.6, 74.2
        n_rows = len(CUSTOM_65_ROWS)
        row_gap_v = 1.05
        row_h_v = (kb_v1 - kb_v0 - row_gap_v * (n_rows - 1)) / n_rows
        key_gap_u = 0.78

        for ri, row in enumerate(CUSTOM_65_ROWS):
            v0 = kb_v0 + ri * (row_h_v + row_gap_v)
            v1 = v0 + row_h_v
            tot_u = sum(item[2] for item in row)
            avail_u = (kb_u1 - kb_u0) - key_gap_u * (len(row) - 1)
            cur_u = kb_u0
            for kid, role, wu, _vks, leg, _side in row:
                kw_u = (avail_u * wu) / tot_u
                u0, u1 = cur_u, cur_u + kw_u
                cur_u += kw_u + key_gap_u

                if role == "acc":
                    top_c, sk_c = skin["key_acc"], skin["key_acc_s"]
                elif role == "mod":
                    top_c, sk_c = skin["key_mod"], skin["key_mod_s"]
                else:
                    top_c, sk_c = skin["key_alpha"], skin["key_alpha_s"]

                draw_sculpted_keycap(
                    d, u0, v0, u1, v1, SS, top_c, sk_c, ink,
                    kid, leg, role, skin, font_1c, font_2c,
                    sink_px=0.0, pressed=False,
                )

                # Store exact 1x visual keycap top center for pixel-accurate fingertip targeting!
                cx_1, cy_1 = desk_pt((u0 + u1) * 0.5, (v0 + v1) * 0.5, 1.0)
                key_centers[kid] = (cx_1, cy_1 - 2.2)

                # Pre-render tight cropped glowing depressed 3D keycap overlay!
                corners = poly_pts([(u0, v0), (u1, v0), (u1, v1), (u0, v1)], 1.0)
                bx0 = max(0, int(math.floor(min(p[0] for p in corners))) - 5)
                by0 = max(0, int(math.floor(min(p[1] for p in corners))) - 8)
                bx1 = min(BASE_W, int(math.ceil(max(p[0] for p in corners))) + 5)
                by1 = min(BASE_H, int(math.ceil(max(p[1] for p in corners))) + 5)
                bw, bh = max(4, bx1 - bx0), max(4, by1 - by0)

                kbuf = Image.new("RGBA", (bw * SS, bh * SS), (0, 0, 0, 0))
                kd = ImageDraw.Draw(kbuf)
                p_top = skin["glow_hot"] if role == "acc" else skin["glow"]
                draw_sculpted_keycap(
                    kd, u0, v0, u1, v1, SS, p_top, skin["glow_s"], ink,
                    kid, leg, role, skin, font_1c, font_2c,
                    ox_ss=bx0 * SS, oy_ss=by0 * SS, sink_px=2.3, pressed=True,
                )
                pressed_keys[kid] = (bx0, by0, premul_resize_pil(kbuf, bw * 2, bh * 2))

        # Left corner themed drink
        draw_desk_drink(d, skin, SS)

        # Cache at 2x HD (720x664) so 100%/125%/150% scales are ALL razor-sharp without upscaling blur!
        desk_2x = premul_resize_pil(buf, BASE_W * 2, BASE_H * 2)
        mouse_2x = {st: build_mouse_sprite(skin, st) for st in ("idle", "lmb", "rmb", "both")}
        self._skin_cache[skin_id] = (desk_2x, mouse_2x, pressed_keys, key_centers)

    def set_outfit(self, oid: str):
        oid = OUTFIT_LEGACY_ALIAS.get(oid, oid)
        if oid in OUTFIT_SKINS and oid != self.outfit_id:
            self.outfit_id = oid
            self.live2d.set_outfit(oid)
            self.live2d.phys.impulse_tap(1.1, "S")

    def set_skin(self, skin_id: str):
        if skin_id in DESK_SKINS and skin_id != self.skin_id:
            self.skin_id = skin_id
            self._ensure_skin_built(skin_id)
            self._rebuild_scaled_assets()

    def set_scale(self, scale: float):
        if self.scale == float(scale):
            return
        self.scale = float(scale)
        self.canvas_w = int(round(BASE_W * self.scale))
        self.canvas_h = int(round(BASE_H * self.scale))
        self.live2d.set_work_size(max(120, int(round(RIG_SIZE * self.scale))))
        self._rebuild_scaled_assets()

    def _rebuild_scaled_assets(self):
        s = self.scale
        desk_2x, mouse_2x, pressed_keys, key_centers = self._skin_cache[self.skin_id]
        self._key_centers = key_centers
        self._desk_pm = to_premul_u8(np.array(premul_resize_pil(desk_2x, self.canvas_w, self.canvas_h)))
        self._mouse_pm = {
            st: to_premul_u8(np.array(premul_resize_pil(im, max(1, int(round(im.size[0] * 0.5 * s))), max(1, int(round(im.size[1] * 0.5 * s))))))
            for st, im in mouse_2x.items()
        }
        self._keys_pm = {}
        for kid, (kx, ky, kim) in pressed_keys.items():
            sc_k = premul_resize_pil(kim, max(1, int(round(kim.size[0] * 0.5 * s))), max(1, int(round(kim.size[1] * 0.5 * s))))
            self._keys_pm[kid] = (int(round(kx * s)), int(round(ky * s)), to_premul_u8(np.array(sc_k)))

    def notify_key_hit(self, vis_vk: int, side: str, now: float, kps: float = 0.0):
        """Aim the character's REAL 5-fingered left/right hand directly onto the exact pressed keycap!"""
        kid = VK_TO_CHUNKY_ID.get(vis_vk, "W")
        kx, ky = self._key_centers.get(kid, (118.0, 254.0))

        # Turbo double-fist smash ONLY on rapid Enter/Space combo (kps >= 6.2), otherwise pinpoint keycap tap!
        if side == "S" and kps >= 6.2:
            self.left_slam_until = now + 0.24
            self.right_slam_until = now + 0.24
            self.left_slap_until = now + 0.24
            self.right_slap_until = now + 0.24
            self.left_last_hit_t = now
            self.left_tgt_x, self.left_tgt_y = 128.0, 260.0
            self.right_key_x, self.right_key_y = 196.0, 260.0
            self.right_on_keys_until = now + 0.38
            self.live2d.phys.impulse_tap(1.45, "S")
            return

        # Route cleanly by visual keyboard half so her left & right hands ALWAYS touch the exact glowing keycap!
        use_left = (kid in LEFT_CHUNKY_KEYS) or (kid not in RIGHT_CHUNKY_KEYS and side == "L")
        if use_left:
            self.left_tgt_x = kx
            self.left_tgt_y = ky
            self.left_slap_until = now + 0.15
            self.left_last_hit_t = now
            self.live2d.phys.impulse_tap(0.85, "L")
        else:
            self.right_key_x = kx
            self.right_key_y = ky
            self.right_slap_until = now + 0.15
            self.right_on_keys_until = now + 0.68
            self.live2d.phys.impulse_tap(0.85, "R")

    def notify_key_hold(self, vis_vk: int, side: str, now: float):
        """Keep her real 5-fingered hand pressed cleanly onto a held key (e.g. WASD / Shift / Backspace)!"""
        kid = VK_TO_CHUNKY_ID.get(vis_vk)
        if not kid or kid not in self._key_centers:
            return
        # Keep slam targets intact while double-fist slamming!
        if now < self.left_slam_until:
            return
        kx, ky = self._key_centers[kid]
        use_left = (kid in LEFT_CHUNKY_KEYS) or (kid not in RIGHT_CHUNKY_KEYS and side == "L")
        if use_left:
            self.left_tgt_x = kx
            self.left_tgt_y = ky
            self.left_slap_until = max(self.left_slap_until, now + 0.08)
            self.left_last_hit_t = now
        else:
            self.right_key_x = kx
            self.right_key_y = ky
            self.right_slap_until = max(self.right_slap_until, now + 0.08)
            self.right_on_keys_until = max(self.right_on_keys_until, now + 0.45)

    def notify_mouse_click(self):
        # Immediately return right hand onto the wireless mouse when clicking!
        self.right_on_keys_until = 0.0
        self.live2d.phys.impulse_tap(0.65, "R")

    def update_cursor_norm(self, nx: float, ny: float, moved: bool, dt: float):
        """Glide the wireless mouse smoothly across the stitched mousepad & pull the character's REAL right hand with it!"""
        nx = max(0.0, min(1.0, nx))
        ny = max(0.0, min(1.0, ny))
        self.target_mouse_u = 232.0 + nx * 38.0
        self.target_mouse_v = 23.0 + ny * 26.0
        lerp = min(1.0, dt * 22.0)
        self.mouse_u += (self.target_mouse_u - self.mouse_u) * lerp
        self.mouse_v += (self.target_mouse_v - self.mouse_v) * lerp
        if moved:
            # Moving the mouse immediately guides her right hand back onto the mouse!
            self.right_on_keys_until = 0.0

    def should_draw(self, now: float, active: bool) -> bool:
        """Keep polling and simulating at full rate, skip only quiet desk redraws."""
        phys = self.live2d.phys
        sleeping = phys.motion and phys.motion.sleeping
        if active or (not sleeping and min(phys.eye_open_L, phys.eye_open_R) < 0.98):
            self._active_until = now + 0.35
        if now >= self._active_until and now - self._last_draw < (0.09 if sleeping else 0.045):
            return False
        self._last_draw = now
        return True

    def step_physics(self, dt: float, now: float, look_tx: float, look_ty: float, kps: float, talking: bool, forced_expr: str = None, clicking: bool = False):
        dt = min(0.04, max(0.002, dt))
        left_slap = now < self.left_slap_until
        left_slam = now < self.left_slam_until
        right_slap = now < self.right_slap_until
        right_slam = now < self.right_slam_until
        right_on_keys = now < self.right_on_keys_until

        # 1. Smooth snappy spring interpolation for Left Hand -> Exact pressed keycap (with hover lift between keys!)
        l_aim_x = self.left_tgt_x
        l_aim_y = self.left_tgt_y + (2.0 if (left_slap or left_slam) else -9.0)
        l_lerp = min(1.0, dt * 36.0)
        self.left_pos_x += (l_aim_x - self.left_pos_x) * l_lerp
        self.left_pos_y += (l_aim_y - self.left_pos_y) * l_lerp

        # 2. Smooth snappy tracking for Right Hand -> Gliding Wireless Mouse OR Exact Right-Side Keycap!
        mx, my = desk_pt(self.mouse_u, self.mouse_v, 1.0)
        if right_on_keys or right_slam:
            r_aim_x = self.right_key_x
            r_aim_y = self.right_key_y + (2.0 if (right_slap or right_slam) else -8.5)
            r_lerp = min(1.0, dt * 36.0)
        else:
            # Pixel-locked onto top of the gliding wireless mouse (dips 2.5px on LMB/RMB click!)
            r_aim_x = mx - 1.0
            r_aim_y = my - 5.5 + (2.5 if clicking else 0.0)
            r_lerp = min(1.0, dt * 34.0)
        self.right_pos_x += (r_aim_x - self.right_pos_x) * r_lerp
        self.right_pos_y += (r_aim_y - self.right_pos_y) * r_lerp

        # 3. Subtle organic torso reach lean toward extreme edge keys or mouse corners!
        left_active = left_slam or left_slap or ((now - self.left_last_hit_t) < 1.35)
        lean_l = (self.left_pos_x - 118.0) * 0.20 if left_active else 0.0
        lean_r = (self.right_pos_x - 246.0) * 0.10
        tgt_lean = max(-9.0, min(9.0, lean_l + lean_r))
        self.torso_lean_x += (tgt_lean - self.torso_lean_x) * min(1.0, dt * 12.0)

        target_wink = (forced_expr == "wink") or (kps >= 4.2 and kps < 6.8 and not left_slam)
        excited = (forced_expr in ("happy", "wink")) or (kps >= 2.2) or left_slap or right_slap
        target_blush = 0.85 if forced_expr in ("wink", "flustered", "smash") else (0.55 if kps >= 3.5 else 0.20)
        self.live2d.phys.step(dt, now, look_tx, look_ty, target_wink, target_blush, talking, excited)

    @staticmethod
    def _paste_pm(dst: np.ndarray, src: np.ndarray, x: int, y: int):
        H, W = dst.shape[:2]
        sh, sw = src.shape[:2]
        sx0, sy0 = max(0, -x), max(0, -y)
        dx0, dy0 = max(0, x), max(0, y)
        cw = min(sw - sx0, W - dx0)
        ch = min(sh - sy0, H - dy0)
        if cw > 0 and ch > 0:
            sub = dst[dy0:dy0 + ch, dx0:dx0 + cw]
            premul_over_u8(sub, src[sy0:sy0 + ch, sx0:sx0 + cw])

    def render_bgra_bytes(
        self,
        now: float,
        key_glow: dict,
        lmb_down: bool,
        rmb_down: bool,
        lmb_glow_until: float,
        rmb_glow_until: float,
        last_key_label: str,
        last_key_until: float,
        total_hits: int,
        kps: float,
        bubble_text: str,
        bubble_alpha: float,
        forced_expr: str = None,
    ) -> bytes:
        """Direct premultiplied uint8 RGBA -> Win32 BGRA pipeline for silky 60 FPS Live2D!"""
        s = self.scale
        skin = DESK_SKINS[self.skin_id]
        outfit = OUTFIT_SKINS[self.outfit_id]
        canvas_pm = np.zeros((self.canvas_h, self.canvas_w, 4), dtype=np.uint8)

        left_slap = now < self.left_slap_until
        left_slam = now < self.left_slam_until
        right_slap = now < self.right_slap_until
        right_slam = now < self.right_slam_until
        clicking = lmb_down or rmb_down or (now < lmb_glow_until) or (now < rmb_glow_until)

        left_poised = (now - self.left_last_hit_t) < 1.35 and self.left_last_hit_t > 0.0
        if self.live2d.phys.motion and self.live2d.phys.motion.rest_hand:
            left_poised = True
        left_mode = "slam" if left_slam else ("down" if (left_slap or left_poised) else "up")
        right_mode = "slam" if right_slam else "down"

        if forced_expr:
            mood_expr = forced_expr
        elif kps >= 6.8 or (left_slam and right_slam):
            mood_expr = "smash"
        elif kps >= 4.2:
            mood_expr = "wink"
        elif left_slap or right_slap or clicking:
            mood_expr = "happy"
        elif (now - max(self.left_slap_until, self.right_slap_until)) < 1.6:
            mood_expr = "focus"
        else:
            mood_expr = "calm"

        # 0. Delicate floating Live2D ambient snow/petal motes (direct OpenCV SIMD premul stamping -> 0.05ms!)
        pr, pg, pb = outfit["particle_col"]
        for px, py, _vx, _vy, psz, pph in self.live2d.phys.particles:
            a_f = (0.35 + 0.45 * abs(math.sin(now * 2.1 + pph))) * 0.74
            col_pm = (int(pr * a_f), int(pg * a_f), int(pb * a_f), int(255 * a_f))
            cx_p, cy_p, r_p = px * s, py * s, psz * s
            p1 = np.array([[cx_p, cy_p - r_p * 1.4], [cx_p + r_p * 0.55, cy_p], [cx_p, cy_p + r_p * 1.4], [cx_p - r_p * 0.55, cy_p]], dtype=np.int32)
            p2 = np.array([[cx_p - r_p * 1.4, cy_p], [cx_p, cy_p - r_p * 0.55], [cx_p + r_p * 1.4, cy_p], [cx_p, cy_p + r_p * 0.55]], dtype=np.int32)
            cv2.fillConvexPoly(canvas_pm, p1, col_pm, lineType=cv2.LINE_AA)
            cv2.fillConvexPoly(canvas_pm, p2, col_pm, lineType=cv2.LINE_AA)

        # Map 1x canvas hand targets cleanly into 360x360 master rig space!
        c2r = 360.0 / float(RIG_SIZE)
        left_tgt_rig = ((self.left_pos_x - RIG_X) * c2r, (self.left_pos_y - RIG_Y) * c2r)
        right_tgt_rig = ((self.right_pos_x - RIG_X) * c2r, (self.right_pos_y - RIG_Y) * c2r)

        # 1. True Modular Live2D 3-Sandwich Render:
        behind_pm, arms_pm, head_pm = self.live2d.render_modular_layers_pm(
            left_mode=left_mode,
            right_mode=right_mode,
            left_target_rig=left_tgt_rig,
            right_target_rig=right_tgt_rig,
            mood_expr=mood_expr,
            now=now,
            glow_rgb=skin["glow"][:3],
            torso_lean_x=self.torso_lean_x,
        )
        rx0 = int(round(RIG_X * s))
        ry0 = int(round(RIG_Y * s))
        self._paste_pm(canvas_pm, behind_pm, rx0, ry0)

        # 2. Middle Layer: 4x SSAA Hand-Drawn Themed Desk + Chunky 3-Row Keyboard + Mousepad + Drink!
        premul_over_u8(canvas_pm, self._desk_pm)

        # 3. Highlight Active Chunky 3D Keycaps!
        lit_kids = set()
        for vk, exp_t in key_glow.items():
            if exp_t > now:
                kid = VK_TO_CHUNKY_ID.get(vk)
                if kid and kid not in lit_kids and kid in self._keys_pm:
                    lit_kids.add(kid)
                    kx, ky, kpm = self._keys_pm[kid]
                    self._paste_pm(canvas_pm, kpm, kx, ky)

        # 4. Standalone BIG Gliding Wireless Mouse on Mousepad!
        mx, my = desk_pt(self.mouse_u, self.mouse_v, 1.0)
        l_on = lmb_down or (now < lmb_glow_until)
        r_on = rmb_down or (now < rmb_glow_until)
        m_key = "both" if (l_on and r_on) else ("lmb" if l_on else ("rmb" if r_on else "idle"))
        m_pm = self._mouse_pm[m_key]
        m_px = int(round(mx * s - m_pm.shape[1] * 0.5))
        m_py = int(round(my * s - m_pm.shape[0] * 0.55 + (1.5 * s if (l_on or r_on) else 0.0)))
        self._paste_pm(canvas_pm, m_pm, m_px, m_py)

        # 5. Foreground Arms Layer: REAL artist-drawn sleeves & 5-fingered hands draping cleanly OVER desk, keys & mouse!
        self._paste_pm(canvas_pm, arms_pm, rx0, ry0)

        # 6. Top Character Layer: 2.5D Head + Bangs + Swinging Crystal cleanly IN FRONT of shoulder joints!
        self._paste_pm(canvas_pm, head_pm, rx0, ry0)

        # 7. Fast SIMD Tap Sparks (tracked directly to actual live fingertips -> 0.02ms!)
        def _cv_sparks(cx_s, cy_s, side):
            dir_x = -1 if side == "L" else 1
            ink_c = skin["ink"]
            for idx, (ox, oy, ang) in enumerate([(dir_x * 11, -7, -26), (dir_x * 14, 0, 4), (dir_x * 10, 7, 32)]):
                x0 = int(round(cx_s + ox * s))
                y0 = int(round(cy_s + oy * s))
                rad = math.radians(ang)
                x1 = int(round(x0 + dir_x * math.cos(rad) * 7.0 * s))
                y1 = int(round(y0 + math.sin(rad) * 7.0 * s))
                cv2.line(canvas_pm, (x0, y0), (x1, y1), ink_c, max(2, int(round(2.8 * s))), cv2.LINE_AA)
                gc = skin["glow_hot"] if idx == 1 else skin["glow"]
                cv2.line(canvas_pm, (x0, y0), (x1, y1), gc, max(1, int(round(1.5 * s))), cv2.LINE_AA)

        if left_slap or left_slam:
            _cv_sparks(self.left_pos_x * s, (self.left_pos_y - 3.0) * s, "L")
        if right_slap or right_slam:
            _cv_sparks(self.right_pos_x * s, (self.right_pos_y - 3.0) * s, "R")
        elif clicking:
            _cv_sparks((mx + 4.0) * s, (my - 5.0) * s, "R")

        # 8. Cached Tight-Cropped Desk-Front Counter Pill (zero per-frame PIL overhead!)
        lbl = last_key_label if (last_key_label and now < last_key_until) else "READY"
        ratio = min(1.0, kps / 8.0)
        pill_sig = (self.skin_id, round(s, 3), total_hits, lbl[:5], int(round(ratio * 24)))
        if self._pill_cache[0] != pill_sig:
            px_c, py_c = desk_pt(166.0, 84.0, s)
            pw = int(round(160 * s))
            ph = int(round(18 * s))
            px0 = int(round(px_c - pw * 0.5))
            py0 = int(round(py_c + 1 * s))
            pim = Image.new("RGBA", (pw + 2, ph + 2), (0, 0, 0, 0))
            hd = ImageDraw.Draw(pim)
            hd.rounded_rectangle([0, 0, pw, ph], radius=max(4, int(round(7 * s))), fill=skin["hud_bg"], outline=skin["hud_bd"], width=1)
            icx, icy = int(round(10 * s)), ph // 2
            dr = max(2, int(round(3.5 * s)))
            hd.polygon([(icx, icy - dr), (icx + dr - 1, icy), (icx, icy + dr), (icx - dr + 1, icy)], fill=skin["glow"])
            cnt_str = f"{total_hits}" if total_hits < 10000 else f"{total_hits / 1000:.1f}k"
            hd.text((icx + int(round(7 * s)), int(round(3 * s))), cnt_str, font=self.font_small, fill=skin["hud_txt"])
            hd.text((int(round(60 * s)), int(round(3 * s))), lbl[:5], font=self.font_small, fill=skin["glow"])
            bx0 = int(round(105 * s))
            bw = pw - int(round(113 * s))
            by0 = ph // 2 - max(2, int(round(2 * s)))
            bh = max(3, int(round(4 * s)))
            hd.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=2, fill=(255, 255, 255, 38))
            if ratio > 0.02:
                fw = max(3, int(round(bw * ratio)))
                hd.rounded_rectangle([bx0, by0, bx0 + fw, by0 + bh], radius=2, fill=skin["glow_hot"] if ratio > 0.7 else skin["glow"])
            self._pill_cache = (pill_sig, (px0, py0, to_premul_u8(np.array(pim))))
        p_x0, p_y0, p_pm = self._pill_cache[1]
        self._paste_pm(canvas_pm, p_pm, p_x0, p_y0)

        # 9. Cached Tight-Cropped Speech Bubble!
        if bubble_text and bubble_alpha > 0.02:
            bub_sig = (self.skin_id, round(s, 3), bubble_text, int(round(bubble_alpha * 25)))
            if self._bub_cache[0] != bub_sig:
                tmp_d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
                bbox = tmp_d.textbbox((0, 0), bubble_text, font=self.font_main)
                tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
                pad_x, pad_y = int(round(12 * s)), int(round(7 * s))
                bbw = min(self.canvas_w - 10, tw + pad_x * 2)
                bbh = th + pad_y * 2
                bim = Image.new("RGBA", (bbw + 2, bbh + 8), (0, 0, 0, 0))
                bd = ImageDraw.Draw(bim)
                hbg, hbd, htx = skin["hud_bg"], skin["hud_bd"], skin["hud_txt"]
                a_bg, a_bd, a_tx = int(round(hbg[3] * bubble_alpha)), int(round(hbd[3] * bubble_alpha)), int(round(htx[3] * bubble_alpha))
                bd.rounded_rectangle([0, 0, bbw, bbh], radius=max(6, int(round(11 * s))), fill=(hbg[0], hbg[1], hbg[2], a_bg), outline=(hbd[0], hbd[1], hbd[2], a_bd), width=1)
                ccx = bbw // 2
                bd.polygon([(ccx - 5, bbh - 1), (ccx + 5, bbh - 1), (ccx, bbh + 5)], fill=(hbg[0], hbg[1], hbg[2], a_bg))
                bd.line([(ccx - 5, bbh), (ccx, bbh + 5), (ccx + 5, bbh)], fill=(hbd[0], hbd[1], hbd[2], a_bd), width=1)
                bd.text(((bbw - tw) // 2 - bbox[0], (bbh - th) // 2 - bbox[1]), bubble_text, font=self.font_main, fill=(htx[0], htx[1], htx[2], a_tx))
                self._bub_cache = (bub_sig, (bbw, bbh, to_premul_u8(np.array(bim))))
            bbw, bbh, b_pm = self._bub_cache[1]
            bbx0 = (self.canvas_w - bbw) // 2
            bby1 = int(round((BUBBLE_PAD - 5 + self.live2d.phys.bounce_y * 0.4) * s))
            bby0 = max(2, bby1 - bbh)
            self._paste_pm(canvas_pm, b_pm, bbx0, bby0)

        # Direct SIMD RGBA premul -> BGRA premul swap for Win32 UpdateLayeredWindow!
        if self.live2d.phys.motion:
            self.live2d.phys.motion.draw(canvas_pm, now, s)
        return cv2.cvtColor(canvas_pm, cv2.COLOR_RGBA2BGRA).tobytes()

    def render_pil(self, *args, **kwargs) -> Image.Image:
        """Convenience helper for QA PNG export."""
        raw = self.render_bgra_bytes(*args, **kwargs)
        arr = np.frombuffer(raw, dtype=np.uint8).reshape((self.canvas_h, self.canvas_w, 4))
        rgba_pm = np.empty_like(arr)
        rgba_pm[:, :, 0] = arr[:, :, 2]
        rgba_pm[:, :, 1] = arr[:, :, 1]
        rgba_pm[:, :, 2] = arr[:, :, 0]
        rgba_pm[:, :, 3] = arr[:, :, 3]
        from live2d_rig import from_premul_u8
        return Image.fromarray(from_premul_u8(rgba_pm), "RGBA")
