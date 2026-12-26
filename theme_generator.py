"""
内置原创高清鼠标样式生成器
- 使用 4x 超采样抗锯齿（像素风使用最近邻锐利渲染）生成 6 套全套 15 角色 .cur 光标文件
- 输出标准 32-bit BGRA DIB 格式的 Windows .cur 文件，包含精确热点坐标 (hotspot)
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image, ImageDraw, ImageFilter

RGBA = Tuple[int, int, int, int]


def write_cur_file(
    images_with_hotspots: List[Tuple[Image.Image, Tuple[int, int]]], out_path: Path
) -> None:
    """
    将一张或多张 RGBA Image 写入标准 Windows .cur 文件（32-bit BGRA DIB 格式）。
    兼容所有 Windows 10/11 DPI 缩放与原生 LoadImageW / Pillow 解析。
    """
    entries = []
    payloads = []
    count = len(images_with_hotspots)
    header_size = 6 + 16 * count
    current_offset = header_size

    for img, (hx, hy) in images_with_hotspots:
        rgba = img.convert("RGBA")
        w, h = rgba.size
        # 32-bit BGRA DIB（Windows 光标自底向上存储）
        flipped = rgba.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        bgra = flipped.tobytes("raw", "BGRA")

        # 1-bit AND 掩码（行 4 字节对齐，alpha == 0 时为 1，否则 0）
        row_bytes = ((w + 31) // 32) * 4
        and_mask = bytearray(row_bytes * h)
        pix = flipped.load()
        for y in range(h):
            for x in range(w):
                if pix[x, y][3] < 16:
                    and_mask[y * row_bytes + (x >> 3)] |= 0x80 >> (x & 7)

        dib_header = struct.pack(
            "<IiiHHIIiiII",
            40,          # biSize
            w,           # biWidth
            h * 2,       # biHeight (XOR + AND)
            1,           # biPlanes
            32,          # biBitCount
            0,           # biCompression (BI_RGB)
            len(bgra) + len(and_mask),
            0,
            0,
            0,
            0,
        )
        blob = dib_header + bgra + bytes(and_mask)
        b_w = 0 if w >= 256 else w
        b_h = 0 if h >= 256 else h
        entry = struct.pack(
            "<BBBBHHII",
            b_w,
            b_h,
            0,
            0,
            int(hx),
            int(hy),
            len(blob),
            current_offset,
        )
        entries.append(entry)
        payloads.append(blob)
        current_offset += len(blob)

    header = struct.pack("<HHH", 0, 2, count)  # type=2 表示 .cur 光标
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as f:
        f.write(header)
        for e in entries:
            f.write(e)
        for p in payloads:
            f.write(p)


def _scale_pts(pts: List[Tuple[float, float]], s: float) -> List[Tuple[float, float]]:
    return [(x * s, y * s) for x, y in pts]


def _add_soft_glow(im: Image.Image, glow_color: RGBA, radius: float = 5.0) -> Image.Image:
    """为矢量光标添加柔和外发光或阴影层。"""
    alpha = im.split()[3]
    glow_layer = Image.new("RGBA", im.size, glow_color[:3] + (0,))
    glow_alpha = alpha.filter(ImageFilter.GaussianBlur(radius=radius))
    # 缩放发光不透明度
    factor = glow_color[3] / 255.0
    glow_alpha = glow_alpha.point(lambda p: int(p * factor))
    glow_layer.putalpha(glow_alpha)
    out = Image.alpha_composite(glow_layer, im)
    return out


# ==============================================================================
# 矢量光标绘制原语（基于 32x32 逻辑坐标系，4x 超采样渲染）
# ==============================================================================

def _draw_smooth_cursor(role: str, palette: Dict[str, RGBA], out_size: int = 48) -> Tuple[Image.Image, Tuple[int, int]]:
    """绘制柔和高清抗锯齿光标，返回 (RGBA Image, (hotspot_x, hotspot_y))。"""
    ss = 4
    S = out_size * ss
    u = S / 32.0  # 1 逻辑单位对应的像素

    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    fill = palette["fill"]
    fill2 = palette["fill2"]
    stroke = palette["stroke"]
    accent = palette["accent"]
    glow = palette.get("glow", (0, 0, 0, 55))
    sw = max(2, int(round(1.65 * u)))

    # 默认热点（32 逻辑坐标）
    hx_l, hy_l = 4.0, 3.0

    def draw_arrow(offset_x: float = 0.0, offset_y: float = 0.0, scale: float = 1.0):
        pts_raw = [
            (4.0, 3.0),
            (4.0, 24.5),
            (9.4, 19.6),
            (13.2, 27.6),
            (16.6, 26.0),
            (12.8, 18.2),
            (19.6, 17.8),
        ]
        pts = [((x * scale + offset_x) * u, (y * scale + offset_y) * u) for x, y in pts_raw]
        d.polygon(pts, fill=fill)
        # 内侧高光面（左半边微亮）
        inner = [
            ((4.0 * scale + offset_x) * u, (3.0 * scale + offset_y) * u),
            ((4.0 * scale + offset_x) * u, (24.5 * scale + offset_y) * u),
            ((9.4 * scale + offset_x) * u, (19.6 * scale + offset_y) * u),
            ((11.0 * scale + offset_x) * u, (14.0 * scale + offset_y) * u),
        ]
        d.polygon(inner, fill=fill2)
        d.line(pts + [pts[0]], fill=stroke, width=sw, joint="curve")
        # 节点小圆修补尖角/拐角
        r_cap = sw * 0.48
        for px, py in pts:
            d.ellipse((px - r_cap, py - r_cap, px + r_cap, py + r_cap), fill=stroke)

    if role == "Arrow":
        draw_arrow()
        # 如果主题带装饰亮点（如樱花点/星点），在箭头中心点一颗微光
        if palette.get("dot_accent"):
            cx, cy, r = 9.2 * u, 13.4 * u, 1.5 * u
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=accent)
        hx_l, hy_l = 4.0, 3.0

    elif role == "Help":
        draw_arrow(scale=0.88)
        # 右下角圆润问号徽章
        cx, cy, r = 23.0 * u, 23.0 * u, 6.2 * u
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=accent, outline=stroke, width=sw)
        # 问号弧 + 点
        d.arc(
            (cx - 2.6 * u, cy - 3.6 * u, cx + 2.6 * u, cy + 0.6 * u),
            start=190, end=50, fill=palette["badge_fg"], width=max(2, int(1.6 * u))
        )
        d.line(
            [(cx, cy + 0.4 * u), (cx, cy + 1.8 * u)],
            fill=palette["badge_fg"], width=max(2, int(1.6 * u))
        )
        dr = 1.0 * u
        d.ellipse((cx - dr, cy + 2.7 * u - dr, cx + dr, cy + 2.7 * u + dr), fill=palette["badge_fg"])
        hx_l, hy_l = 3.5, 2.6

    elif role == "AppStarting":
        draw_arrow(scale=0.86)
        # 右下角精致加载圆环
        cx, cy, r = 22.8 * u, 22.8 * u, 5.8 * u
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill2, outline=stroke, width=max(2, int(1.3 * u)))
        d.arc(
            (cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72),
            start=-40, end=200, fill=accent, width=max(2, int(2.2 * u))
        )
        hx_l, hy_l = 3.5, 2.6

    elif role == "Wait":
        # 居中双色光环加载圈
        cx, cy, r = 16.0 * u, 16.0 * u, 10.5 * u
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=stroke, width=max(3, int(3.8 * u)))
        d.arc((cx - r, cy - r, cx + r, cy + r), start=-90, end=140, fill=accent, width=max(3, int(3.4 * u)))
        d.arc((cx - r, cy - r, cx + r, cy + r), start=165, end=245, fill=fill, width=max(3, int(3.4 * u)))
        ir = 3.2 * u
        d.ellipse((cx - ir, cy - ir, cx + ir, cy + ir), fill=fill2, outline=stroke, width=max(2, int(1.3 * u)))
        hx_l, hy_l = 16.0, 16.0

    elif role == "Crosshair":
        cx, cy = 16.0 * u, 16.0 * u
        arm_in, arm_out = 4.2 * u, 12.5 * u
        w_out = max(3, int(3.8 * u))
        w_in = max(2, int(1.8 * u))
        for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            p1 = (cx + dx * arm_in, cy + dy * arm_in)
            p2 = (cx + dx * arm_out, cy + dy * arm_out)
            d.line([p1, p2], fill=stroke, width=w_out)
            d.line([p1, p2], fill=fill, width=w_in)
        r = 1.8 * u
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=accent, outline=stroke, width=max(1, int(1.0 * u)))
        hx_l, hy_l = 16.0, 16.0

    elif role == "IBeam":
        cx = 16.0 * u
        top, bot = 4.5 * u, 27.5 * u
        cap = 4.5 * u
        w_out = max(3, int(4.0 * u))
        w_in = max(2, int(1.9 * u))
        segs = [
            [(cx, top), (cx, bot)],
            [(cx - cap, top), (cx + cap, top)],
            [(cx - cap, bot), (cx + cap, bot)],
        ]
        for seg in segs:
            d.line(seg, fill=stroke, width=w_out)
        for seg in segs:
            d.line(seg, fill=fill, width=w_in)
        # 中央微亮装饰短横
        d.line([(cx - 1.8 * u, 16.0 * u), (cx + 1.8 * u, 16.0 * u)], fill=accent, width=max(2, int(1.5 * u)))
        hx_l, hy_l = 16.0, 16.0

    elif role == "NWPen":
        # 斜向精致钢笔
        pts = _scale_pts(
            [(5.0, 5.0), (11.5, 7.2), (26.5, 22.2), (22.2, 26.5), (7.2, 11.5)], u
        )
        d.polygon(pts, fill=fill)
        tip = _scale_pts([(5.0, 5.0), (11.5, 7.2), (7.2, 11.5)], u)
        d.polygon(tip, fill=accent)
        d.line(pts + [pts[0]], fill=stroke, width=sw, joint="curve")
        hx_l, hy_l = 5.0, 5.0

    elif role == "No":
        cx, cy, r = 16.0 * u, 16.0 * u, 10.5 * u
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill2, outline=stroke, width=max(3, int(2.6 * u)))
        r2 = 7.4 * u
        d.ellipse((cx - r2, cy - r2, cx + r2, cy + r2), outline=(239, 68, 68, 255), width=max(3, int(2.8 * u)))
        off = r2 * 0.68
        d.line([(cx - off, cy - off), (cx + off, cy + off)], fill=(239, 68, 68, 255), width=max(3, int(2.8 * u)))
        hx_l, hy_l = 16.0, 16.0

    elif role in ("SizeNS", "SizeWE", "SizeNWSE", "SizeNESW"):
        # 双向箭头，先画竖向再按角色旋转
        tmp = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        pts = _scale_pts([
            (16.0, 3.0), (22.0, 10.2), (18.2, 10.2),
            (18.2, 21.8), (22.0, 21.8), (16.0, 29.0),
            (10.0, 21.8), (13.8, 21.8), (13.8, 10.2), (10.0, 10.2),
        ], u)
        td.polygon(pts, fill=fill)
        td.line(pts + [pts[0]], fill=stroke, width=sw, joint="curve")
        angle = {"SizeNS": 0, "SizeWE": 90, "SizeNWSE": 45, "SizeNESW": -45}[role]
        if angle:
            tmp = tmp.rotate(angle, resample=Image.Resampling.BICUBIC)
        img = tmp
        hx_l, hy_l = 16.0, 16.0

    elif role == "SizeAll":
        cx, cy = 16.0 * u, 16.0 * u
        # 四向十字箭头
        for angle in (0, 90, 180, 270):
            tmp = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            td = ImageDraw.Draw(tmp)
            pts = _scale_pts([(16.0, 3.0), (21.2, 9.2), (18.0, 9.2), (18.0, 16.0), (14.0, 16.0), (14.0, 9.2), (10.8, 9.2)], u)
            td.polygon(pts, fill=fill)
            td.line(pts + [pts[0]], fill=stroke, width=sw)
            if angle:
                tmp = tmp.rotate(angle, resample=Image.Resampling.BICUBIC)
            img = Image.alpha_composite(img, tmp)
        d = ImageDraw.Draw(img)
        r = 3.0 * u
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=accent, outline=stroke, width=max(2, int(1.3 * u)))
        hx_l, hy_l = 16.0, 16.0

    elif role == "UpArrow":
        pts = _scale_pts([
            (16.0, 3.0), (24.5, 14.5), (19.0, 14.5),
            (19.0, 28.0), (13.0, 28.0), (13.0, 14.5), (7.5, 14.5),
        ], u)
        d.polygon(pts, fill=fill)
        d.line(pts + [pts[0]], fill=stroke, width=sw, joint="curve")
        hx_l, hy_l = 16.0, 3.0

    elif role == "Hand":
        # 现代圆润点击手型指针（食指在 x=12.5, y=3.5）
        palm = _scale_pts([
            (10.5, 4.0), (13.8, 4.0), (14.5, 11.8),
            (17.2, 10.6), (18.5, 11.4), (19.0, 12.6),
            (21.4, 11.8), (22.8, 12.8), (23.0, 14.2),
            (25.0, 14.2), (25.8, 16.2), (25.0, 22.8),
            (22.5, 27.6), (11.5, 27.6), (7.6, 22.0),
            (6.0, 16.8), (7.4, 15.2), (10.2, 16.8), (10.2, 5.2),
        ], u)
        d.polygon(palm, fill=fill)
        d.line(palm + [palm[0]], fill=stroke, width=sw, joint="curve")
        # 关节线 + 食指指尖高光
        for fx in (14.6, 18.8, 22.4):
            d.line([(fx * u, 13.5 * u), (fx * u, 18.2 * u)], fill=stroke, width=max(2, int(1.1 * u)))
        d.ellipse((10.8 * u, 4.6 * u, 13.6 * u, 7.2 * u), fill=accent)
        hx_l, hy_l = 12.0, 4.0

    # 添加轻微外发光 / 投影让光标在浅色和深色壁纸上都层次清晰
    img = _add_soft_glow(img, glow, radius=2.6 * ss)
    final_img = img.resize((out_size, out_size), Image.Resampling.LANCZOS)
    hx = max(0, min(out_size - 1, int(round(hx_l * out_size / 32.0))))
    hy = max(0, min(out_size - 1, int(round(hy_l * out_size / 32.0))))
    return final_img, (hx, hy)


# ==============================================================================
# 复古像素风（16x16 逻辑栅格，最近邻放大无模糊！）
# ==============================================================================

PIXEL_TEMPLATES: Dict[str, List[str]] = {
    "Arrow": [
        "S...............",
        "SS..............",
        "SFS.............",
        "SFFS............",
        "SFFFS...........",
        "SFAFFS..........",
        "SFFAFFS.........",
        "SFFFFFFS........",
        "SFFFFFFFS.......",
        "SFFFFFFFFS......",
        "SFFFFFSSSSS.....",
        "SFFSSFS.........",
        "SFS..SFS........",
        "SS....SFS.......",
        "S.....SFS.......",
        ".......SS.......",
    ],
    "Hand": [
        ".....SSS........",
        "....SFFFS.......",
        "....SFAFS.......",
        "....SFFFS.......",
        "....SFFFS.......",
        "....SFFFSSS.....",
        ".SS.SFFFSFFS....",
        "SFFS.SFFSFFSS...",
        "SFFFSFFFFSFFFS..",
        ".SFFFFFFFFFFFS..",
        "..SFFFFFFFFFFS..",
        "..SFFFFFFFFFFS..",
        "...SFFFFFFFFS...",
        "...SFFFFFFFFS...",
        "....SFFFFFFS....",
        "....SSSSSSSS....",
    ],
    "Wait": [
        "....SSSSSSSS....",
        "..SSFFFFFFFFSS..",
        ".SFFSSAAAAASSFS.",
        ".SFS..SAAAAS.FS.",
        "SFS....SSSS..SFS",
        "SFS..........SFS",
        "SFA....SS....AFS",
        "SFA...SAAS...AFS",
        "SFA...SAAS...AFS",
        "SFA....SS....AFS",
        "SFS..........SFS",
        "SFS..SSSS....SFS",
        ".SFS.SAAAAS..FS.",
        ".SFSSAAAAASSFFS.",
        "..SSFFFFFFFFSS..",
        "....SSSSSSSS....",
    ],
    "IBeam": [
        "....SSSSSSSS....",
        "....SFFFFFFS....",
        ".......SS.......",
        "......SFFS......",
        "......SFFS......",
        "......SFFS......",
        "......SFFS......",
        ".....SFAAFS.....",
        "......SFFS......",
        "......SFFS......",
        "......SFFS......",
        "......SFFS......",
        "......SFFS......",
        ".......SS.......",
        "....SFFFFFFS....",
        "....SSSSSSSS....",
    ],
    "No": [
        "....SSSSSSSS....",
        "..SSRRRRRRRRSS..",
        ".SRRSSFFFFSSRRS.",
        ".SRRSFFFFFFSRRS.",
        "SRRSFFRFFFFFSRRS",
        "SRRSFFRRFFFFSRRS",
        "SRRSFFFRRFFFSRRS",
        "SRRSFFFFRRFFSRRS",
        "SRRSFFFFFRRFSRRS",
        "SRRSFFFFFFRRSRRS",
        "SRRSFFFFFFFRSRRS",
        "SRRSFFFFFFFFSRRS",
        ".SRRSFFFFFFSRRS.",
        ".SRRSSFFFFSSRRS.",
        "..SSRRRRRRRRSS..",
        "....SSSSSSSS....",
    ],
    "Crosshair": [
        ".......SS.......",
        "......SFFS......",
        "......SFFS......",
        "......SFFS......",
        "......SFFS......",
        ".......SS.......",
        ".SSSSS....SSSSS.",
        "SFFFFS.AA.SFFFFS",
        "SFFFFS.AA.SFFFFS",
        ".SSSSS....SSSSS.",
        ".......SS.......",
        "......SFFS......",
        "......SFFS......",
        "......SFFS......",
        "......SFFS......",
        ".......SS.......",
    ],
}


def _draw_pixel_cursor(role: str, palette: Dict[str, RGBA], out_size: int = 32) -> Tuple[Image.Image, Tuple[int, int]]:
    tpl = PIXEL_TEMPLATES.get(role)
    if tpl is None:
        # 其余角色使用锐利低锯齿版本（最近邻降采样实现统一像素风）
        im, (hx, hy) = _draw_smooth_cursor(role, palette, out_size=16)
        im_px = im.resize((out_size, out_size), Image.Resampling.NEAREST)
        scale = out_size / 16.0
        return im_px, (int(hx * scale), int(hy * scale))

    grid = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    px = grid.load()
    cmap = {
        "S": palette["stroke"],
        "F": palette["fill"],
        "A": palette["accent"],
        "R": (239, 68, 68, 255),
    }
    for y, row in enumerate(tpl):
        for x, ch in enumerate(row):
            if ch in cmap:
                px[x, y] = cmap[ch]

    im_px = grid.resize((out_size, out_size), Image.Resampling.NEAREST)
    hotspots_16 = {
        "Arrow": (0, 0),
        "Hand": (6, 1),
        "Wait": (8, 8),
        "IBeam": (8, 8),
        "No": (8, 8),
        "Crosshair": (8, 8),
    }
    hx16, hy16 = hotspots_16.get(role, (8, 8))
    scale = out_size / 16.0
    return im_px, (int(hx16 * scale), int(hy16 * scale))


# ==============================================================================
# 6 套内置高颜值主题定义
# ==============================================================================

BUILTIN_THEMES = [
    {
        "id": "builtin_cyber_neon",
        "name": "赛博霓虹",
        "description": "深空暗核搭配青紫霓虹描边，深色桌面绝配",
        "accent": "#06b6d4",
        "preview_bg": "#0f172a",
        "style": "smooth",
        "palette": {
            "fill": (15, 23, 42, 255),
            "fill2": (30, 41, 72, 255),
            "stroke": (34, 211, 238, 255),
            "accent": (192, 132, 252, 255),
            "badge_fg": (15, 23, 42, 255),
            "glow": (34, 211, 238, 125),
            "dot_accent": True,
        },
    },
    {
        "id": "builtin_sakura_cream",
        "name": "樱花奶霜",
        "description": "柔和樱花粉与暖白高光，温柔清新治愈系",
        "accent": "#ec4899",
        "preview_bg": "#fdf2f8",
        "style": "smooth",
        "palette": {
            "fill": (255, 209, 224, 255),
            "fill2": (255, 236, 243, 255),
            "stroke": (219, 86, 136, 255),
            "accent": (244, 114, 182, 255),
            "badge_fg": (255, 255, 255, 255),
            "glow": (244, 114, 182, 85),
            "dot_accent": True,
        },
    },
    {
        "id": "builtin_obsidian_gold",
        "name": "暗夜黑金",
        "description": "磨砂曜石黑配香槟金镶边，高级利落耐看",
        "accent": "#d97706",
        "preview_bg": "#1e293b",
        "style": "smooth",
        "palette": {
            "fill": (24, 24, 27, 255),
            "fill2": (46, 46, 52, 255),
            "stroke": (245, 200, 96, 255),
            "accent": (251, 191, 36, 255),
            "badge_fg": (24, 24, 27, 255),
            "glow": (245, 185, 66, 95),
            "dot_accent": False,
        },
    },
    {
        "id": "builtin_frost_crystal",
        "name": "冰蓝星辰",
        "description": "清透冰川蓝配深海蓝描边，干净通透不刺眼",
        "accent": "#0ea5e9",
        "preview_bg": "#f0f9ff",
        "style": "smooth",
        "palette": {
            "fill": (186, 230, 253, 255),
            "fill2": (232, 247, 255, 255),
            "stroke": (2, 132, 199, 255),
            "accent": (56, 189, 248, 255),
            "badge_fg": (255, 255, 255, 255),
            "glow": (56, 189, 248, 90),
            "dot_accent": True,
        },
    },
    {
        "id": "builtin_retro_pixel",
        "name": "复古像素",
        "description": "16-bit 锐利像素风，复古极客又可爱",
        "accent": "#8b5cf6",
        "preview_bg": "#eef2ff",
        "style": "pixel",
        "palette": {
            "fill": (255, 255, 255, 255),
            "fill2": (238, 242, 255, 255),
            "stroke": (49, 46, 129, 255),
            "accent": (139, 92, 246, 255),
            "badge_fg": (255, 255, 255, 255),
            "glow": (49, 46, 129, 0),
            "dot_accent": False,
        },
    },
    {
        "id": "builtin_matcha_mint",
        "name": "森系抹茶",
        "description": "低饱和抹茶绿与奶白高光，长时间办公护眼",
        "accent": "#10b981",
        "preview_bg": "#ecfdf5",
        "style": "smooth",
        "palette": {
            "fill": (167, 243, 208, 255),
            "fill2": (220, 252, 231, 255),
            "stroke": (5, 150, 105, 255),
            "accent": (16, 185, 129, 255),
            "badge_fg": (255, 255, 255, 255),
            "glow": (16, 185, 129, 80),
            "dot_accent": False,
        },
    },
]

ALL_ROLES = [
    "Arrow", "Help", "AppStarting", "Wait", "Crosshair",
    "IBeam", "NWPen", "No", "SizeNS", "SizeWE",
    "SizeNWSE", "SizeNESW", "SizeAll", "UpArrow", "Hand",
]


def ensure_builtin_themes(themes_dir: Path, force: bool = False) -> None:
    """确保内置 6 套原创光标主题已生成到 themes_dir。"""
    themes_dir.mkdir(parents=True, exist_ok=True)
    for spec in BUILTIN_THEMES:
        tdir = themes_dir / spec["id"]
        manifest_path = tdir / "theme.json"
        if manifest_path.exists() and not force:
            continue
        tdir.mkdir(parents=True, exist_ok=True)
        cursors_rel: Dict[str, str] = {}
        is_pixel = spec["style"] == "pixel"
        for role in ALL_ROLES:
            fname = f"{role}.cur"
            if is_pixel:
                im32, hs32 = _draw_pixel_cursor(role, spec["palette"], out_size=32)
                im48, hs48 = _draw_pixel_cursor(role, spec["palette"], out_size=48)
                write_cur_file([(im32, hs32), (im48, hs48)], tdir / fname)
            else:
                im32, hs32 = _draw_smooth_cursor(role, spec["palette"], out_size=32)
                im48, hs48 = _draw_smooth_cursor(role, spec["palette"], out_size=48)
                write_cur_file([(im32, hs32), (im48, hs48)], tdir / fname)
            cursors_rel[role] = fname

        manifest = {
            "id": spec["id"],
            "name": spec["name"],
            "description": spec["description"],
            "category": "builtin",
            "accent": spec["accent"],
            "preview_bg": spec["preview_bg"],
            "cursors": cursors_rel,
        }
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )


if __name__ == "__main__":
    base = Path(__file__).resolve().parent / "themes"
    ensure_builtin_themes(base, force=True)
    print(f"Generated {len(BUILTIN_THEMES)} built-in cursor themes in {base}")
