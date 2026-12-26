"""DeskVibe pet controls. One drawing surface avoids a HWND per label and button."""

import tkinter as tk

from PIL import Image, ImageDraw, ImageFont, ImageTk

from ui_style import (
    BG,
    BLUSH,
    FONT,
    INK,
    LINE,
    MUTED,
    ROSE,
    SOFT,
    SUB,
    VIOLET,
    box,
    character_art,
    heading,
    icon,
    label,
    pill,
    sparkle,
)


class PanelButton:
    """A focusable action on the pet panel. Geometry is set by each layout pass."""

    def __init__(self, text, command=None, bg=SOFT, fg=INK, bold=False):
        self.command = command
        self.options = {
            "text": text,
            "bg": bg,
            "fg": fg,
            "state": "normal",
            "font": ("Microsoft YaHei UI", 9, "bold" if bold else "normal"),
        }

    def configure(self, **options):
        self.options.update(options)

    def cget(self, key):
        return self.options[key]

    def invoke(self):
        if self.command and self.options["state"] != "disabled":
            self.command()


class ButtonCanvas(tk.Canvas):
    """Draw the current state once per change. Pointer and keyboard share the same actions."""

    def __init__(self, parent, app, view):
        super().__init__(
            parent, bg=BG, bd=0, highlightthickness=0, takefocus=lambda _: int(app.current_view == view)
        )
        self.app = app
        self.bounds = {}
        self.pressed = self.hovered = self.focused = None
        self.bind("<Configure>", self.invalidate)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<FocusIn>", self._focus)
        self.bind("<FocusOut>", self._blur)
        self.bind("<Tab>", self._tab)
        self.bind("<Shift-Tab>", self._tab)
        self.bind("<space>", self._activate)
        self.bind("<Return>", self._activate)

    def _hit(self, event):
        for action in reversed(self.bounds):
            x, y, r, b = self.bounds[action]
            if x <= event.x < r and y <= event.y < b:
                return action if action.cget("state") != "disabled" else None

    def _motion(self, event):
        target = self._hit(event)
        if target != self.hovered:
            self.hovered = target
            self.configure(cursor="hand2" if target else "")
            self._outline()

    def _leave(self, event):
        self.hovered = None
        self._outline()

    def _press(self, event):
        self.pressed = self._hit(event)
        if self.pressed:
            self.focus_set()
            self.focused = self.pressed
            self._outline()

    def _release(self, event):
        button, self.pressed = self.pressed, None
        self._outline()
        if button and button is self._hit(event):
            button.invoke()

    def _outline(self):
        self.delete("feedback")
        for action, color in ((self.hovered, "#94a3b8"), (self.focused, "#4f46e5")):
            if action and action in self.bounds:
                x, y, r, b = self.bounds[action]
                self.create_rectangle(
                    x + 1,
                    y + 1,
                    r - 1,
                    b - 1,
                    outline=color,
                    width=2 if action is self.pressed else 1,
                    tags="feedback",
                )

    def _enabled(self):
        return [button for button in self.bounds if button.cget("state") != "disabled"]

    def _focus(self, event):
        if not self.focused:
            self.focused = next(iter(self._enabled()), None)
            self._outline()

    def _blur(self, event):
        self.focused = self.pressed = None
        self._outline()

    def _tab(self, event):
        enabled = self._enabled()
        if self.focused in enabled:
            index = enabled.index(self.focused) + (-1 if event.state & 1 else 1)
            if 0 <= index < len(enabled):
                self.focused = enabled[index]
                self._outline()
                return "break"

    def _activate(self, event):
        if self.focused in self.bounds:
            self.focused.invoke()
        return "break"

class PetPanel(ButtonCanvas):
    def __init__(self, parent, app):
        super().__init__(parent, app, "pet")
        self._redraw_id = None
        self._right_id = None
        self.icons = {}
        try:
            self.emoji = ImageFont.truetype("seguiemj.ttf", 16)
        except OSError:
            self.emoji = None
        art = character_art(self)
        self.qingxue = art.get(("qingxue", 112)) or self._portrait(app.pet_assets["qingxue"], 106)
        self.qianxiao = art.get(("qianxiao", 112)) or self._portrait(app.pet_assets["qianxiao"], 96)

    def _portrait(self, path, size):
        try:
            with Image.open(path) as source:
                im = source.convert("RGBA")
                im.thumbnail((size, size), Image.Resampling.LANCZOS)
                return ImageTk.PhotoImage(im, master=self)
        except OSError:
            return None

    def _icon(self, glyph, color):
        # Avoid Tk's system-wide font fallback search for each emoji.
        key = glyph, color
        if key not in self.icons:
            im = Image.new("RGBA", (24, 24))
            draw = ImageDraw.Draw(im)
            l, t, r, b = draw.textbbox((0, 0), glyph, font=self.emoji)
            draw.text((12 - (l + r) // 2, 12 - (t + b) // 2), glyph, font=self.emoji, fill=color)
            self.icons[key] = ImageTk.PhotoImage(im, master=self)
        return self.icons[key]

    def _text(self, x, y, text, color, font, anchor="center", width=None):
        glyph, _, label = text.partition(" ")
        icon = bool(label and len(glyph) == 1 and ord(glyph) >= 0x2000 and self.emoji)
        if icon:
            text = label
        # Physical layout uses pixels. Cap the font on very high DPI monitors.
        font = (font[0], -(font[1] + 6), *font[2:])
        item = self.create_text(x, y, text=text, fill=color, font=font, anchor=anchor)
        left, _, right, _ = self.bbox(item)
        if width and right - left > width - 4:
            self.itemconfigure(item, font=(font[0], min(-10, font[1] + 2), *font[2:]))
            left, _, right, _ = self.bbox(item)
        if icon and (not width or right - left + 26 <= width):
            dx = 24 if anchor == "w" else 12
            self.move(item, dx, 0)
            self.create_image(left + dx - 13, y, image=self._icon(glyph, color))

    def invalidate(self, event=None):
        if self._right_id is not None:
            self.app.after_cancel(self._right_id)
            self._right_id = None
        if self._redraw_id is None:
            self._redraw_id = self.app.after_idle(self._draw)

    def _button(self, button, x, y, width, height):
        opt = button.options
        if button.command:
            self.bounds[button] = (x, y, x + width, y + height)
        disabled = opt["state"] == "disabled"
        text = opt["text"]
        fg = "#939fb3" if disabled else opt["fg"]
        fill = BG if disabled else opt["bg"]
        accent = ROSE if self.pink else VIOLET
        if fill == VIOLET:
            fill = accent
        elif self.pink and fill == SOFT:
            fill = "#fff2f8"
        center = y + height / 2
        if button in self.app._toggle_btns.values():
            on = opt["checked"]
            box(self, x, y, x + width, y + height, BLUSH if self.pink else BG, 13)
            label(self, x + 12, center, text, 14, SUB)
            right = x + width - 12
            switch = icon(self, "on" if on else "off", accent if on else "#bdc7da", 34)
            self.create_image(right - 17, center, image=switch)
            return
        if not button.command:
            box(self, x, y, x + width, y + height, fill, 13)
            label(self, x + width / 2, center, text, 13, fg, anchor="center")
            return
        if fill in (VIOLET, ROSE):
            pill(self, x, y, width, height, fill)
        else:
            box(self, x, y, x + width, y + height, fill, 18)
        self._text(
            x + width / 2, center, text, fg, (FONT, 8 if width < 94 else 9, *opt["font"][2:]), width=width - 4
        )

    def _row(self, buttons, x, y, width, height, cols, gap=6):
        step = (width + gap) / cols
        for i, button in enumerate(buttons):
            row, col = divmod(i, cols)
            self._button(button, x + col * step, y + row * (height + gap), step - gap, height)

    def _draw(self):
        self._redraw_id = None
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2 or h < 2:
            return
        if getattr(self, "_last_size", None) != (w, h):
            self._pills = {}
            self._last_size = (w, h)
        self.delete("all")
        self.bounds.clear()
        self._left(h)
        if self.app.current_view == "cursor":
            self._right_id = self.app.after(40, self._draw_controls)
        else:
            self._draw_controls()

    def finish_layout(self):
        # A click during preparation should present the complete page immediately.
        if self._right_id is not None:
            self.app.after_cancel(self._right_id)
            self._right_id = None
            self._draw_controls()

    def _draw_controls(self):
        self._right_id = None
        self._right(self.winfo_width(), self.winfo_height())
        if self.focused not in self._enabled():
            self.focused = None
        self.hovered = None
        self._outline()

    def _left(self, h):
        a = self.app
        outer = 24
        end = 496
        compact = h < 665
        card_h = 151 if compact else 166
        cards = [
            ("qingxue", self.qingxue, a.pet_status_pill, a.pet_start_btn, a.pet_stop_btn),
            ("qianxiao", self.qianxiao, a.qianxiao_status, a.qianxiao_start, a.qianxiao_stop),
        ]
        for i, (key, portrait, status, start, stop) in enumerate(cards):
            self.pink = key == "qianxiao"
            top = 16 + i * (card_h + 14)
            selected = a.control_pet == key
            box(self, outer, top + 3, end, top + card_h + 3, "#d4dffa", 19)
            box(
                self,
                outer,
                top,
                end,
                top + card_h,
                "white",
                16,
                (ROSE if i else VIOLET) if selected else LINE,
                2 if selected else 1,
            )
            self.bounds[a.pet_cards[key]] = (outer, top, end, top + card_h)
            mid = top + card_h / 2
            box(self, 34, mid - 66, 152, mid + 66, "#ffb7d9" if i else "#94ceff", 15)
            if portrait:
                self.create_image(93, mid, image=portrait)
            sparkle(self, 44, mid - 53, 10, "white")
            sparkle(self, 142, mid + 53, 7, "white")
            label(self, 168, top + 34, a.pet_cards[key].cget("text"), 20, INK, True)
            self._button(status, 238, top + 21, 66, 26)
            self._button(start, 318, top + 16, 94, 36)
            self._button(stop, 419, top + 16, 60, 36)
            row_y = top + card_h - 52
            if i:
                self._row([*a.qianxiao_modes.values(), a.patrol_now], 168, row_y, 311, 36, 3, 5)
                self._row(a.qianxiao_outfits, 168, top + card_h / 2 - 16, 248, 32, 3, 4)
                self._button(a.more, 420, top + card_h / 2 - 16, 59, 32)
            else:
                label(self, 168, top + card_h / 2, "7 套服装    ·    5 款桌台    ·    键鼠同步", 14, SUB)
                self._row(a._pet_view_btns.values(), 168, row_y, 311, 36, 2, 6)

        self._combos(16 + 2 * (card_h + 14), h - 22)

    def _combos(self, top, bottom):
        a = self.app
        pink = a.control_pet == "qianxiao"
        accent, fill = (ROSE, BLUSH) if pink else (VIOLET, BG)
        name = a.pet_cards[a.control_pet].cget("text")
        count = len(a.combo_buttons)
        box(self, 24, top, 496, bottom, "white", 16, LINE)
        self.create_image(52, top + 27, image=icon(self, "link", accent, 20))
        label(self, 71, top + 27, f"{name} · 联动套装", 18, INK, True)
        label(self, 478, top + 27, f"{count} 套  ·  同步光标、服装和桌台", 13, accent, anchor="e")
        if not count:
            return

        # Keep each outfit and its desk visible even at minimum window height.
        cols = 1 if count <= 3 else 2
        rows = (count + cols - 1) // cols
        step = (bottom - top - 58) / rows
        themes = {theme.id: theme.name for theme in getattr(a, "themes", ())}
        for idx, (button, combo) in enumerate(a.combo_buttons):
            row, col = divmod(idx, cols)
            wide = cols == 1 or (idx == count - 1 and col == 0)
            x = 40 + col * 224
            end = x + (440 if wide else 216)
            y = top + 50 + row * step
            b = y + step - 6
            mid = (y + b) / 2
            self.bounds[button] = (x, y, end, b)
            box(self, x, y, end, b, fill, 14)
            self.create_image(x + 20, mid, image=icon(self, "outfit", combo["accent"], 20))
            self.create_image(end - 17, mid, image=icon(self, "arrow", accent, 16))
            cursor = themes.get(combo["cursor_id"], "缺少主题")
            if wide:
                label(self, x + 39, mid, combo["name"], 15, INK, True)
                label(self, x + 120, mid, "桌台  " + combo["skin"], 13, SUB)
                label(self, x + 243, mid, "光标  " + cursor, 13, SUB, limit=164)
            else:
                title_y = mid - 10 if step >= 52 else mid
                label(self, x + 37, title_y, combo["name"], 14, INK, True)
                label(self, x + 114, title_y, combo["skin"], 13, SUB)
                if step >= 52:
                    label(self, x + 37, mid + 10, "光标  " + cursor, 12, MUTED, limit=147)

    def _right(self, w, h):
        a = self.app
        self.pink = a.control_pet == "qianxiao"
        accent = ROSE if self.pink else VIOLET
        x = 536
        width = w - x - 46
        box(self, 512, 16, w - 24, h - 18, "white", 16, LINE)
        label(self, x, 60, "角色控制", 21, INK, True)
        label(self, x + 102, 61, "当前 · " + a.pet_cards[a.control_pet].cget("text"), 14, accent)
        for i, button in enumerate(a.pet_selectors.values()):
            button.place(x=w - 236 + i * 96, y=41, width=92, height=38)
        self.create_line(x, 97, w - 46, 97, fill=LINE)

        groups = [
            ("角色服装", "outfit", a._outfit_btns, min(4, len(a._outfit_btns))),
            ("桌台皮肤", "desk", a._skin_btns, 5),
            ("显示大小", "scale", a._pet_scale_btns, 4),
            ("快捷互动", "heart", a._action_btns, 5),
            ("行为与显示", "settings", a._toggle_btns, 3),
        ]
        y = 104
        nrows = sum((len(group) + cols - 1) // cols for _, _, group, cols in groups)
        free = h - 104 - 92
        heading_h = min(45, int((free - 34 * nrows - 12) / 5))
        row_h = min(48, (free - heading_h * 5 - 6 * (nrows - 5)) / nrows)
        for title, glyph, buttons, cols in groups:
            heading(self, x, y + heading_h * 0.53, title, 16, accent, glyph)
            y += heading_h
            self._row(buttons.values(), x, y, width, row_h, cols, 7)
            rows = (len(buttons) + cols - 1) // cols
            y += rows * row_h + (rows - 1) * 7
        self.create_line(x, h - 81, w - 46, h - 81, fill=LINE)
        self._button(a.folder_button, x, h - 70, 173, 36)
        if a.control_pet == "qingxue":
            self._button(a._legacy_button, w - 244, h - 70, 198, 36)
