"""Shared drawing primitives for the two DeskVibe workspaces."""

import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

BG = "#f4f6fa"
INK = "#19223a"
SUB = "#53627b"
MUTED = "#697894"
LINE = "#dfe5ee"
SOFT = "#f0f3f9"
VIOLET = "#5748e6"
TINT = "#eeecff"
GREEN = "#078463"
MINT = "#e1f7ef"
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


def icon(widget, name, color=VIOLET, size=18):
    """Cache the supersampled line art per Tk interpreter."""
    root = widget.winfo_toplevel()
    if not hasattr(root, "_dv_icons"):
        root._dv_icons = {}
    key = name, color, size
    if key in root._dv_icons:
        return root._dv_icons[key]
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
        d.rounded_rectangle((0, 0, 95, 95), radius=25, fill=VIOLET)
        d.polygon([(20, 17), (75, 39), (51, 48), (41, 72)], fill="white")
        d.line((44, 42, 74, 74), fill="white", width=10)
        d.polygon(
            [(71, 10), (74, 19), (83, 22), (74, 25), (71, 34), (68, 25), (59, 22), (68, 19)], fill="#92f5df"
        )
    elif name == "cursor":
        path((4, 3), (21, 10), (13, 13), (10, 21), (4, 3))
        path((13, 13), (21, 21))
    elif name == "paw":
        for x, y in [(4, 11), (9, 6), (15, 6), (20, 11)]:
            dot(x, y, 2.45)
        d.rounded_rectangle((23, 53, 73, 84), radius=15, fill=color)
        dot(12, 15, 4.2)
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
        self.fill, self.ink, self.weight, self.size, self.edge = fill, ink, weight, size, edge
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
            and not any(key != view and f".{key}Page." in str(self) for key in ("cursor", "pet"))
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
            fill = "#4737cd" if fill == VIOLET else "#e6e9fa"
        ink = "#9ba6ba" if self.disabled else self.ink
        edge = VIOLET if self.focus_get() is self and not self.nav else self.edge
        box(self, 1, 1, w - 1, h - 1, fill, 9, edge)
        if self.nav and self.selected:
            self.create_rectangle(13, h - 3, w - 13, h, fill=VIOLET, outline="")
        t = label(self, w / 2, h / 2, self.text, self.size, ink, self.weight, "center")
        left, _, _, _ = self.bbox(t)
        if self.glyph:
            self.move(t, 12, 0)
            self.create_image(left - 4 if self.text else w / 2, h / 2, image=icon(self, self.glyph, ink, 18))
        if self.dot:
            self.create_image(w - 9, h / 2, image=icon(self, "dot", GREEN, 13))


class ThemeCard(tk.Canvas):
    def __init__(self, parent, theme, previews, select, apply, patrol=None):
        super().__init__(
            parent,
            bg=BG,
            height=188,
            width=1,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            takefocus=lambda _: int(self.winfo_viewable() and self.winfo_toplevel().current_view == "cursor"),
        )
        self.theme, self.previews = theme, previews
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
        return VIOLET if self.selected or self.focused else "#aea5f4" if self.hover else LINE

    def paint(self, event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20:
            return
        self.delete("all")
        self.targets.clear()
        t = self.theme
        edge = self._edge()
        box(self, 2, 3, w - 2, h - 1, "#e7ebf3", 15)
        box(self, 2, 2, w - 2, h - 3, "white", 15, edge, 2 if self.selected else 1, tags="edge")
        y = h - 80
        box(self, 13, 13, w - 13, y, t.preview_bg, 10)
        # Dot grid leaves the cursor silhouettes unobstructed.
        bg = self.winfo_rgb(t.preview_bg)
        dark = sum(bg) < 90000
        tint = "#" + "".join(f"{round(c / 257 * 0.89 + (255 if dark else 90) * 0.11):02x}" for c in bg)
        for x in range(25, w - 18, 16):
            for j in range(25, y - 5, 16):
                self.create_oval(x - 1, j - 1, x + 1, j + 1, fill=tint, outline="")
        spacing = min(67, (w - 42) / 5)
        for i, photo in enumerate(self.previews):
            x = w / 2 + (i - 2) * spacing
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
            box(self, x - width, y + 19, x, y + 57, fill, 9)
            label(self, x - width / 2, y + 38, title, 14, ink, True, "center")
            self.targets.append((x - width, y + 19, x, y + 57, callback))
            x -= width + 6

        if self.patrol:
            action("联动巡逻", 80, self.patrol, TINT, VIOLET)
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
            y + 25,
            title,
            15 if self.patrol and w < 355 else 17,
            INK,
            True,
            limit=x - 25 - (70 if self.patrol else 0),
        )
        category = {"builtin": "内置原创", "custom": "本地导入", "opensource": "开源精选", "system": "系统自带"}
        motion = "动态" if any(p.lower().endswith(".ani") for p in t.cursors.values()) else "静态"
        label(self, 19, y + 51, category.get(t.category, "主题") + "  ·  " + motion, 13, MUTED)
        if self.patrol:
            # The linked theme also has a separate, cursor-only action.
            box(self, x - 66, y + 19, x, y + 57, SOFT, 9)
            label(self, x - 33, y + 38, "仅光标", 13, SUB, True, "center")
            self.targets.append((x - 66, y + 19, x, y + 57, self.apply))
