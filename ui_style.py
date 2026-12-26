"""Shared drawing primitives for the two DeskVibe workspaces."""

import tkinter as tk
from pathlib import Path

from PIL import Image, ImageDraw, ImageTk

APP_ICON = Path(__file__).resolve().parent / "assets" / "deskvibe.ico"

BG = "#edf3ff"
INK = "#2a355e"
SUB = "#475a85"
MUTED = "#65769a"
LINE = "#ccdafa"
SOFT = "#eef3ff"
VIOLET = "#4967e8"
TINT = "#e5ebff"
GREEN = "#067d74"
GOLD = "#a96014"
MINT = "#d4f9ee"
ROSE = "#ca427c"
BLUSH = "#ffebf4"
SKY = "#c2e8ff"
SAKURA = "#ffe1f0"
FONT = "Microsoft YaHei UI"


def font(size=14, bold=False):
    return (FONT, -size, "bold" if bold else "normal")


def box(canvas, x, y, r, b, fill, radius=9, edge="", stroke=1, **kw):
    d = min(radius, (r - x) / 2, (b - y) / 2)
    return canvas.create_polygon(
        x + d,
        y,
        r - d,
        y,
        r,
        y,
        r,
        y + d,
        r,
        b - d,
        r,
        b,
        r - d,
        b,
        x + d,
        b,
        x,
        b,
        x,
        b - d,
        x,
        y + d,
        x,
        y,
        smooth=True,
        splinesteps=16,
        outline=edge,
        width=stroke,
        fill=fill,
        **kw,
    )


def sparkle(c, x, y, size, color):
    s, d = size, size * 0.24
    c.create_polygon(
        x,
        y - s,
        x + d,
        y - d,
        x + s,
        y,
        x + d,
        y + d,
        x,
        y + s,
        x - d,
        y + d,
        x - s,
        y,
        x - d,
        y - d,
        fill=color,
    )


_PILL_GRADIENTS = {
    VIOLET: ("#476ff0", "#7054df"),
    ROSE: ("#e34e89", "#b44096"),
    GREEN: ("#09887c", "#147479"),
    GOLD: ("#c16c14", "#a55623"),
}


def pill(c, x, y, width, height, fill, edge=""):
    """Rounded action chips. Cache the antialiased gradients by rendered size."""
    w, h = round(width), round(height)
    if fill not in _PILL_GRADIENTS or min(w, h) < 6:
        return box(c, x, y, x + width, y + height, fill, 22, edge)
    # A canvas owns only its current button textures, including during resizing.
    if not hasattr(c, "_pills"):
        c._pills = {}
    key = w, h, fill, edge
    if key not in c._pills:
        start, end = _PILL_GRADIENTS[fill]
        gradient = Image.linear_gradient("L").rotate(90).resize((w, h))
        im = Image.composite(Image.new("RGB", (w, h), end), Image.new("RGB", (w, h), start), gradient)
        mask = Image.new("L", (w * 3, h * 3))
        ImageDraw.Draw(mask).rounded_rectangle((1, 1, w * 3 - 2, h * 3 - 2), radius=h * 1.5, fill=255)
        im.putalpha(mask.resize((w, h), Image.Resampling.LANCZOS))
        if edge:
            ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), radius=h / 2, outline=edge)
        c._pills[key] = ImageTk.PhotoImage(im, master=c)
    return c.create_image(x, y, image=c._pills[key], anchor="nw")


def heading(c, x, y, text, size=16, accent=VIOLET, glyph=None):
    if glyph:
        c.create_image(x + 9, y, image=icon(c, glyph, accent, 19))
        return label(c, x + 25, y, text, size, INK, True)
    sparkle(c, x + 7, y, 8, accent)
    sparkle(c, x + 13, y - 6, 3, "#ff88ba")
    label(c, x + 22, y, text, size, INK, True)


def character_art(widget):
    """Keep one set of display-sized crops per window. Never decode art on a tab switch."""
    root = widget.winfo_toplevel()
    if hasattr(root, "_dv_art"):
        return root._dv_art
    photos = {}
    try:
        with Image.open(Path(__file__).parent / "assets" / "skyline.png") as src:
            header = src.resize((516, 172), Image.Resampling.LANCZOS).convert("RGBA")
            # Blend the edges into the two solid navigation backgrounds.
            alpha = Image.new("L", (516, 1))
            alpha.putdata([min(255, 3 * min(x, 515 - x)) for x in range(516)])
            header.putalpha(alpha.resize(header.size))
            photos["header"] = ImageTk.PhotoImage(header, master=root)
            for name, bounds in (("qingxue", (560, 38, 1100, 648)), ("qianxiao", (1110, 38, 1650, 648))):
                for width, height in ((56, 63), (84, 95), (112, 126)):
                    image = src.resize((width, height), Image.Resampling.LANCZOS, box=bounds).convert("RGBA")
                    mask = Image.new("L", image.size)
                    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius=13, fill=255)
                    image.putalpha(mask)
                    photos[name, width] = ImageTk.PhotoImage(image, master=root)
    except OSError:
        # Controls remain available even in a source-only installation.
        pass
    root._dv_art = photos
    return photos


class SkyHeader(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, bg=SKY, height=126, bd=0, highlightthickness=0)
        self.banner = character_art(self).get("header")
        self.bind("<Configure>", self._draw)

    def _draw(self, event):
        w, cx = event.width, event.width // 2
        self.delete("all")
        self.create_rectangle(cx, 0, w, 126, fill=SAKURA, outline="")
        if self.banner:
            self.create_image(cx, 64, image=self.banner)
        # Small comet trails bridge the illustration and the navigation.
        for x, y in ((cx - 260, 44), (cx + 210, 81)):
            if 301 < x < w - 302:
                self.create_polygon(x, y - 1, min(x + 96, w - 290), y - 36, x, y + 1, fill="white")
                sparkle(self, x, y, 7, "white")
        for direction in (1, -1):
            for dx, y, r in ((315, 29, 8), (292, 46, 4), (348, 96, 5), (260, 95, 9), (230, 21, 4)):
                x = cx + direction * dx
                if 298 < x < w - 298:
                    sparkle(self, x, y, r, "white")
        self.create_image(48, 40, image=icon(self, "logo", size=48))
        x = 79
        for part, color in (("Desk", "#385acd"), ("Vibe", ROSE)):
            opts = dict(anchor="w", font=("Segoe UI Black", -36, "italic"), text=part)
            for dx, dy in ((2, 2), (-2, -2), (-2, 2), (2, -2)):
                self.create_text(x + dx, 36 + dy, fill="white", **opts)
            word = self.create_text(x, 36, fill=color, **opts)
            x = self.bbox(word)[2] - 1
        sparkle(self, x + 12, 24, 10, "white")
        sparkle(self, x + 22, 39, 5, "#ff7fac")
        self.create_line(0, 125, w, 125, fill="white", width=2)


def icon(widget, name, color=VIOLET, size=18):
    """Cache the supersampled line art per Tk interpreter."""
    root = widget.winfo_toplevel()
    if not hasattr(root, "_dv_icons"):
        root._dv_icons = {}
    key = name, color, size
    if key in root._dv_icons:
        return root._dv_icons[key]
    if name == "logo":
        try:
            with Image.open(APP_ICON) as source:
                logo = source.ico.getimage((size, size)).copy()
            root._dv_icons[key] = ImageTk.PhotoImage(logo, master=root)
            return root._dv_icons[key]
        except OSError:
            pass  # Use the vector fallback if the icon file is missing.
    img = Image.new("RGBA", (96, 96))
    d = ImageDraw.Draw(img)

    def path(*points, width=8):
        coords = [(4 * x, 4 * y) for x, y in points]
        d.line(coords, fill=color, width=width, joint="curve")
        for x, y in coords:
            v = width // 2
            d.ellipse((x - v, y - v, x + v, y + v), fill=color)

    def dot(x, y, rad):
        d.ellipse(((x - rad) * 4, (y - rad) * 4, (x + rad) * 4, (y + rad) * 4), fill=color)

    if name == "logo":
        d.rounded_rectangle((0, 0, 95, 95), radius=30, fill="white")
        d.rounded_rectangle((5, 5, 90, 90), radius=26, fill=VIOLET)
        d.polygon([(11, 52), (82, 14), (74, 43), (19, 76)], fill="#619bff")
        d.polygon([(20, 17), (75, 39), (51, 48), (41, 72)], fill="white")
        d.line((44, 42, 74, 74), fill="white", width=10)
        d.polygon(
            [(71, 10), (74, 19), (83, 22), (74, 25), (71, 34), (68, 25), (59, 22), (68, 19)], fill="#ffb3d4"
        )
    elif name == "cursor":
        path((4, 3), (21, 10), (13, 13), (10, 21), (4, 3))
        path((13, 13), (21, 21))
    elif name == "paw":
        for x, y in [(4, 11), (9, 6), (15, 6), (20, 11)]:
            dot(x, y, 2.45)
        d.rounded_rectangle((23, 53, 73, 84), radius=15, fill=color)
        dot(12, 15, 4.2)
    elif name == "outfit":
        path(
            (8, 3),
            (3, 6),
            (1, 11),
            (5, 13),
            (7, 10),
            (7, 21),
            (17, 21),
            (17, 10),
            (19, 13),
            (23, 11),
            (21, 6),
            (16, 3),
            (8, 3),
        )
        d.arc((32, 0, 64, 27), 0, 180, fill=color, width=7)
    elif name == "desk":
        d.rounded_rectangle((7, 11, 89, 66), radius=10, outline=color, width=8)
        path((12, 17), (12, 21))
        path((7, 21), (17, 21))
    elif name == "scale":
        path((4, 10), (4, 4), (10, 4))
        path((14, 20), (20, 20), (20, 14))
        path((4, 4), (20, 20))
    elif name == "settings":
        for y, x in ((7, 8), (17, 16)):
            path((3, y), (21, y))
            dot(x, y, 3.6)
    elif name == "heart":
        d.ellipse((6, 13, 50, 57), fill=color)
        d.ellipse((46, 13, 90, 57), fill=color)
        d.polygon([(9, 47), (48, 84), (87, 47), (48, 35)], fill=color)
    elif name == "restore":
        d.arc((12, 13, 83, 83), start=196, end=520, fill=color, width=8)
        path((3, 4), (3, 10), (9, 10))
    elif name == "plus":
        path((12, 4), (12, 20))
        path((4, 12), (20, 12))
    elif name == "search":
        d.ellipse((12, 12, 72, 72), outline=color, width=8)
        path((16, 16), (21, 21))
    elif name == "close":
        path((6, 6), (18, 18))
        path((6, 18), (18, 6))
    elif name == "folder":
        path((2, 6), (2, 19), (4, 20), (20, 20), (22, 18), (22, 8), (20, 6), (12, 6), (10, 4), (4, 4), (2, 6))
        path((2, 10), (22, 10))
    elif name == "check":
        path((4, 12), (9, 17), (20, 6))
    elif name == "trash":
        path((3, 6), (21, 6))
        path((6, 6), (7, 21), (17, 21), (18, 6))
        path((9, 6), (9, 3), (15, 3), (15, 6))
    elif name == "link":
        d.arc((5, 31, 57, 83), 50, 253, fill=color, width=8)
        d.arc((39, 13, 91, 65), 230, 433, fill=color, width=8)
        path((9, 15), (15, 9))
    elif name == "play":
        d.polygon([(25, 12), (82, 48), (25, 84)], fill=color)
    elif name in ("on", "off"):
        d.rounded_rectangle((0, 20, 95, 75), radius=28, fill=color)
        x = 67 if name == "on" else 28
        d.ellipse((x - 20, 28, x + 20, 68), fill="white")
    elif name == "dot":
        dot(12, 12, 6)
    elif name == "arrow":
        path((4, 12), (20, 12))
        path((14, 6), (20, 12), (14, 18))
    photo = ImageTk.PhotoImage(img.resize((size, size), Image.Resampling.LANCZOS), master=root)
    root._dv_icons[key] = photo
    return photo


def label(c, x, y, text, size=14, color=INK, bold=False, anchor="w", limit=None, **kw):
    item = c.create_text(x, y, text=text, fill=color, font=font(size, bold), anchor=anchor, **kw)
    if limit and text:
        left, _, right, _ = c.bbox(item)
        if right - left > limit:
            lo, hi = 0, len(text)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                c.itemconfigure(item, text=text[:mid] + "…")
                left, _, right, _ = c.bbox(item)
                if right - left <= limit:
                    lo = mid
                else:
                    hi = mid - 1
            c.itemconfigure(item, text=text[:lo] + "…")
    return item


class Action(tk.Canvas):
    """Compact keyboard-accessible button, with a persistent selection style."""

    def __init__(
        self,
        parent,
        text,
        command,
        width=100,
        height=36,
        *,
        glyph=None,
        base="white",
        fill=SOFT,
        ink=SUB,
        weight=False,
        size=14,
        edge="",
        nav=False,
    ):
        super().__init__(
            parent,
            bg=base,
            width=width,
            height=height,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            takefocus=self._can_focus,
        )
        self.command, self.text, self.glyph = command, text, glyph
        self.fill, self.ink, self.weight, self.size, self.edge = (fill, ink, weight, size, edge)
        self.nav = nav
        self.selected = self.hover = self.disabled = self.dot = False
        self.bind("<Configure>", self.paint)
        self.bind("<FocusIn>", self.paint)
        self.bind("<FocusOut>", self.paint)
        self.bind("<Enter>", lambda e: self.set(hover=True))
        self.bind("<Leave>", lambda e: self.set(hover=False))
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<Return>", lambda e: self.invoke())
        self.bind("<space>", lambda e: self.invoke())

    def _can_focus(self, _):
        view = self.winfo_toplevel().current_view
        return int(
            not self.disabled
            and self.winfo_viewable()
            and not any(key != view and f".{key}Page." in str(self) for key in ("cursor", "pet", "life"))
        )

    def _click(self, e):
        if 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
            self.invoke()

    def invoke(self):
        if not self.disabled:
            self.command()

    def set(self, **kw):
        if any(getattr(self, k) != v for k, v in kw.items()):
            for k, v in kw.items():
                setattr(self, k, v)
            if "disabled" in kw:
                self.configure(cursor="arrow" if self.disabled else "hand2")
            self.paint()

    def paint(self, event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2:
            return
        self.delete("all")
        hover = self.hover and not self.disabled
        fill = self.fill
        if hover:
            fill = {VIOLET: "#3652cf", ROSE: "#ad3166"}.get(fill, "#e2eaff")
        ink = "#9ba6ba" if self.disabled else self.ink
        edge = VIOLET if self.focus_get() is self and not self.nav else self.edge
        if self.nav:
            fill = VIOLET if self.selected else "white" if hover else "#e6f5ff"
            ink = "white" if self.selected else INK
            edge = "white" if self.focus_get() is not self else INK
        if self.nav and self.selected and self.hover:
            fill = "#3652cf"
        if self.nav or self.fill in (VIOLET, ROSE):
            pill(self, 1, 1, w - 2, h - 2, fill, edge)
        else:
            box(self, 1, 1, w - 1, h - 1, fill, 18, edge)
        t = label(self, w / 2, h / 2, self.text, self.size, ink, self.weight, "center")
        left, _, _, _ = self.bbox(t)
        if self.glyph:
            self.move(t, 12, 0)
            self.create_image(left - 4 if self.text else w / 2, h / 2, image=icon(self, self.glyph, ink, 18))
        if self.dot:
            self.create_image(
                w - 13, h / 2, image=icon(self, "dot", "#7fffe5" if self.selected else GREEN, 14)
            )


class ThemeCard(tk.Canvas):
    def __init__(
        self, parent, theme, previews, select, apply, patrol=None, character=None, compact_previews=None
    ):
        super().__init__(
            parent,
            bg=BG,
            height=174,
            width=1,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            takefocus=lambda _: int(self.winfo_viewable() and self.winfo_toplevel().current_view == "cursor"),
        )
        self.theme, self.previews = theme, previews
        self.narrow_previews = None
        self.compact_previews = compact_previews
        self.character = character
        self.portrait = character_art(self).get((character, 84)) if character else None
        self.accent = ROSE if character == "qianxiao" else VIOLET
        self.select, self.apply, self.patrol = select, apply, patrol
        self.active = self.selected = self.hover = self.focused = False
        self.targets = []
        self.bind("<Configure>", self.paint)
        self.bind("<Enter>", lambda e: self.set(hover=True))
        self.bind("<Leave>", lambda e: self.set(hover=False))
        self.bind("<FocusIn>", lambda e: self.set(focused=True))
        self.bind("<FocusOut>", lambda e: self.set(focused=False))
        self.pressed = None
        self.bind("<Button-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Double-Button-1>", self._double)
        self.bind("<space>", lambda e: self.select())
        self.bind("<Return>", lambda e: self.apply())

    def _at(self, e):
        for x, y, r, b, action in self.targets:
            if x <= e.x <= r and y <= e.y <= b:
                return action

    def _press(self, e):
        self.pressed = self._at(e)
        if not self.pressed:
            self.select()

    def _release(self, e):
        pressed, self.pressed = self.pressed, None
        if pressed and self._at(e) is pressed:
            pressed()

    def _double(self, e):
        self.pressed = None
        if not self._at(e):
            self.apply()

    def set(self, **kw):
        if any(getattr(self, k) != v for k, v in kw.items()):
            for k, v in kw.items():
                setattr(self, k, v)
            if "active" in kw:
                self.paint()
            else:
                self.itemconfigure("edge", outline=self._edge(), width=2 if self.selected else 1)

    def _edge(self):
        return self.accent if self.selected or self.focused else "#98abfc" if self.hover else LINE

    def paint(self, event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20:
            return
        self.delete("all")
        self.targets.clear()
        t = self.theme
        edge = self._edge()
        box(self, 2, 4, w - 2, h - 1, "#d4dffa", 19)
        box(self, 2, 2, w - 2, h - 5, "white", 19, edge, 2 if self.selected else 1, tags="edge")
        y = h - 66
        stage = {"qingxue": "#dff3ff", "qianxiao": "#ffe5f2"}.get(self.character, t.preview_bg)
        box(self, 13, 13, w - 13, y, stage, 14)
        bg = self.winfo_rgb(stage)
        dark = sum(bg) < 90000
        tint = "#" + "".join(f"{round(c / 257 * 0.8 + (255 if dark else 100) * 0.2):02x}" for c in bg)
        left = 101 if self.portrait else 13
        if self.portrait:
            self.create_image(13, 13, anchor="nw", image=self.portrait)
        for dx, dy, r in ((16, 22, 7), (26, 14, 3), (48, 76, 4), (75, 15, 3)):
            sparkle(self, left + dx, 13 + dy, r, tint)
            sparkle(self, w - 13 - dx, y - dy, r, tint)
        spacing = min(70, (w - left - 23) / 5)
        previews = self.previews
        if self.compact_previews and spacing < 45:
            if self.narrow_previews is None:
                self.narrow_previews = self.compact_previews()
            previews = self.narrow_previews
        for i, photo in enumerate(previews):
            x = (w - 13 + left) / 2 + (i - 2) * spacing
            if photo:
                self.create_image(x, (y + 13) / 2, image=photo)
            else:
                label(self, x, (y + 13) / 2, "·", 18, MUTED, False, "center")
        if self.active:
            box(self, w - 43, 19, w - 19, 43, GREEN, 12)
            self.create_image(w - 31, 31, image=icon(self, "check", "white", 15))

        x = w - 18

        def action(title, width, callback, fill, ink):
            nonlocal x
            pill(self, x - width, y + 12, width, 38, fill)
            label(self, x - width / 2, y + 31, title, 14, ink, True, "center")
            self.targets.append((x - width, y + 12, x, y + 50, callback))
            x -= width + 6

        if self.patrol:
            action("联动巡逻", 80, self.patrol, self.accent, "white")
        else:
            action(
                "已应用" if self.active else "应用",
                74,
                self.apply,
                MINT if self.active else TINT,
                GREEN if self.active else VIOLET,
            )
        title = t.name.removesuffix("动态") if self.patrol and w < 355 else t.name
        label(
            self,
            19,
            y + 20,
            title,
            15 if self.patrol and w < 355 else 17,
            INK,
            True,
            limit=x - 25 - (70 if self.patrol else 0),
        )
        category = {
            "builtin": "内置原创",
            "custom": "本地导入",
            "opensource": "开源精选",
            "system": "系统自带",
        }
        motion = "动态" if any(p.lower().endswith(".ani") for p in t.cursors.values()) else "静态"
        label(self, 19, y + 43, category.get(t.category, "主题") + "  ·  " + motion, 13, MUTED)
        if self.patrol:
            # The linked theme also has a separate, cursor-only action.
            box(self, x - 66, y + 12, x, y + 50, SOFT, 16)
            label(self, x - 33, y + 31, "仅光标", 13, SUB, True, "center")
            self.targets.append((x - 66, y + 12, x, y + 50, self.apply))
