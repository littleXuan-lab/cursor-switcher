"""DeskVibe pet controls. One drawing surface avoids a HWND per label and button."""

import tkinter as tk

from PIL import Image, ImageDraw, ImageFont, ImageTk


class PanelButton:
    """A focusable action on the pet panel. Geometry is set by each layout pass."""

    def __init__(self, text, command=None, bg="#eef2f8", fg="#0f172a", bold=False):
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


class PetPanel(tk.Canvas):
    """Draw the current state once per change. Pointer and keyboard share the same actions."""

    def __init__(self, parent, app):
        super().__init__(
            parent, bg="#f4f6fb", bd=0, highlightthickness=0, takefocus=lambda _: int(app.current_view == "pet")
        )
        self.app = app
        self.bounds = {}
        self.pressed = self.hovered = self.focused = None
        self._redraw_id = None
        self._right_id = None
        self.icons = {}
        self._pixels_per_point = self.winfo_fpixels("1p")
        try:
            self.emoji = ImageFont.truetype("seguiemj.ttf", 16)
        except OSError:
            self.emoji = None
        self.qingxue = self._portrait(app.pet_assets["qingxue"], 98)
        self.qianxiao = self._portrait(app.pet_assets["qianxiao"], 68)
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
        font = (font[0], -min(font[1] * 2, round(font[1] * self._pixels_per_point)), *font[2:])
        item = self.create_text(x, y, text=text, fill=color, font=font, anchor=anchor)
        left, _, right, _ = self.bbox(item)
        if width and right - left > width - 4:
            self.itemconfigure(item, font=(font[0], min(-10, font[1] + 2), *font[2:]))
            left, _, right, _ = self.bbox(item)
        if icon and (not width or right - left + 26 <= width):
            dx = 24 if anchor == "w" else 12
            self.move(item, dx, 0)
            self.create_image(left + dx - 13, y, image=self._icon(glyph, color))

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
        self.create_rectangle(x, y, x + width, y + height, fill=opt["bg"], outline="")
        color = "#939ca9" if opt["state"] == "disabled" else opt["fg"]
        self._text(x + width / 2, y + height / 2, opt["text"], color, opt["font"], width=width)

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
        font = "Microsoft YaHei UI"
        body, bold = (font, 8), (font, 9, "bold")
        dark, muted = "#0f172a", "#64748b"
        # Reserve space for all six presets even at the minimum window height.
        compact = h < 650
        hero_h, q_h = (176, 142) if compact else (195, 155)
        top = 16
        q_top = top + hero_h + 8
        combos = q_top + q_h + 8
        for key, y, height, color in (("qingxue", top, hero_h, "#4f46e5"), ("qianxiao", q_top, q_h, "#be185d")):
            active = key == a.control_pet
            self.create_rectangle(
                20,
                y,
                520,
                y + height,
                fill="white",
                outline=color if active else "#dde3ee",
                width=2 if active else 1,
            )
            self.bounds[a.pet_cards[key]] = (20, y, 520, y + height)
        self.create_rectangle(35, 38, 143, 146, fill="#eff6ff", outline="#bfdbfe")
        if self.qingxue:
            self.create_image(89, 92, image=self.qingxue)
        self._text(157, 41, "顾晴雪", dark, (font, 12, "bold"), "w")
        self._button(a.pet_status_pill, 405, 28, 99, 28)
        for i, text in enumerate(
            ("60FPS Live2D 桌宠 · 键鼠敲击同步", "7 套服装 × 5 套手绘桌台 · 全身巡逻双形态")
        ):
            self._text(157, 70 + i * 21, text, muted, body, "w", 348)
        self._button(a.pet_start_btn, 157, 111, 149, 36 if compact else 42)
        self._button(a.pet_stop_btn, 314, 111, 138, 36 if compact else 42)
        mode_y = 153 if compact else 161
        self._row(a._pet_view_btns.values(), 37, mode_y, 466, top + hero_h - mode_y - 7, 2)

        self.create_rectangle(33, q_top + 40, 105, q_top + 112, fill="#fff1f5", outline="")
        if self.qianxiao:
            self.create_image(69, q_top + 76, image=self.qianxiao)
        self._text(118, q_top + 29, "千筱", dark, (font, 12, "bold"), "w")
        self._button(a.qianxiao_status, 190, q_top + 14, 78, 30)
        self._button(a.qianxiao_start, 324, q_top + 9, 106, 39)
        self._button(a.qianxiao_stop, 436, q_top + 9, 70, 39)
        self._row(a.qianxiao_outfits, 119, q_top + 54, 306, 36 if compact else 42, 3, 4)
        self._button(a.more, 430, q_top + 54, 76, 36 if compact else 42)
        self._row([*a.qianxiao_modes.values(), a.patrol_now], 119, q_top + q_h - 48, 387, 40, 3, 4)

        self.create_rectangle(20, combos, 520, h - 16, fill="white", outline="#dde3ee")
        self._text(35, combos + 24, "✨ 一键套装联动（点击同步换光标 + 服装 + 桌台）", dark, bold, "w", 470)
        rows = (len(a.combo_buttons) + 1) // 2
        step = (h - 24 - combos - 47) / rows
        for idx, (button, combo) in enumerate(a.combo_buttons):
            row, col = divmod(idx, 2)
            x, y = 38 + 236 * col, combos + 47 + row * step
            accent = combo["accent"]
            self.bounds[button] = (x, y, x + 228, y + step - 5)
            self.create_rectangle(x, y, x + 228, y + step - 5, fill="#eef2f8", outline="#dde3ee")
            self.create_rectangle(x, y, x + 228, y + 4, fill=accent, outline="")
            ty = y + 20 if step >= 60 else y + step / 2
            self._text(x + 6, ty, combo["name"], accent, bold, "w", 145)
            self.create_rectangle(x + 158, ty - 13, x + 221, ty + 13, fill=accent, outline="")
            self._text(x + 189, ty, "套用 ›", "white", (font, 8, "bold"))
            if step >= 60:
                self._text(x + 6, ty + 24, combo["desc"], "#475569", body, "w", 216)

    def _right(self, w, h):
        a = self.app
        font = "Microsoft YaHei UI"
        x, width = 556, w - 598
        self.create_rectangle(534, 16, w - 20, h - 16, fill="white", outline="#dde3ee")
        self._text(x, 51, "当前控制", "#0f172a", (font, 9, "bold"), "w")
        for i, button in enumerate(a.pet_selectors.values()):
            button.place(x=x + 90 + i * 94, y=31, width=88, height=40)

        # Reserve two outfit rows for Qingxue and keep the footer reachable.
        row_h = min(46, (h - 32 - 66 - 56 - 4 * 36 - 5 * 9 - 12) // 7)
        y = 83
        groups = (
            ("", a._outfit_btns, 4),
            ("🖥 手绘桌台皮肤（5 套）", a._skin_btns, 5),
            ("🔍 桌宠显示大小", a._pet_scale_btns, 4),
            ("🎭 快捷互动动作", a._action_btns, 5),
            ("⚙ 行为与显示开关", a._toggle_btns, 3),
        )
        for heading, buttons, cols in groups:
            if heading:
                self._text(x, y + 16, heading, "#0f172a", (font, 9, "bold"), "w")
                y += 36
            self._row(buttons.values(), x, y, width, row_h, cols)
            rows = (len(buttons) + cols - 1) // cols
            y += rows * row_h + (rows - 1) * 6 + 9
        self._button(a.folder_button, x, h - 68, 196, 36)
        if a.control_pet == "qingxue":
            self._button(a._legacy_button, x + width - 218, h - 68, 218, 36)
