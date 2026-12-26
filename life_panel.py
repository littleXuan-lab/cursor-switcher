"""The DeskVibe activities page shares the selected character with the pet console."""

import sqlite3
from functools import partial
from pathlib import Path

from PIL import Image, ImageTk

import pet_bridge as bridge
from pet_life import BONDS, JOBS, NAMES, SHOP, LifeStore, Unavailable
from pet_panel import ButtonCanvas, PanelButton
from ui_style import (
    BG,
    BLUSH,
    GREEN,
    INK,
    LINE,
    MINT,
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
)


def duration(seconds):
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def illustrations(widget):
    result = {}
    try:
        with Image.open(Path(__file__).with_name("assets") / "life_icons.png") as sheet:
            # The artist's nine icons are arranged in three equal rows.
            for index, key in enumerate((*JOBS, *SHOP)):
                row, col = divmod(index, 3)
                x, y = sheet.width / 3, sheet.height / 3
                bounds = (col * x, row * y, (col + 1) * x, (row + 1) * y)
                if key == "pendant":
                    bounds = (x + 22, y * 2, 2 * x - 22, 3 * y)
                sprite = sheet.crop(bounds)
                for size in (56,) if row == 0 else (76, 104):
                    tile = sprite.resize((size, size), Image.Resampling.LANCZOS)
                    result[key, size] = ImageTk.PhotoImage(tile, master=widget)
    except OSError:
        pass
    for pet in NAMES:
        image = character_art(widget).get((pet, 56))
        if image:
            result[pet, 56] = image
    return result


class LifePanel(ButtonCanvas):
    def __init__(self, parent, app):
        self.store = LifeStore()
        self.profiles = self.store.read()
        super().__init__(parent, app, "life")
        self.images = app.life_images or illustrations(self)
        app.life_images = self.images
        self.buttons = {}
        self.feedback = {}
        self.last_draw = None
        self.next_read = 0
        self.timer = None
        self.bind("<Destroy>", self._stop)

    def _stop(self, event):
        if self.timer is not None:
            self.app.after_cancel(self.timer)
            self.timer = None

    def refresh(self):
        try:
            self.profiles = self.store.read()
        except (sqlite3.Error, ValueError, TypeError):
            self.app._set_status("⚠ 养成存档读取失败，请稍后重试。")
        self.next_read = self.store.clock() + 15
        self.invalidate()
        if self.timer is None:
            self.timer = self.app.after(1000, self._tick)

    def _tick(self):
        now = int(self.store.clock())
        self.timer = self.app.after(1000, self._tick)
        if self.app.current_view == "life" and self.app._presented:
            if now >= self.next_read:
                self.refresh()
            else:
                self._draw(now)
        else:
            self._badge(now)

    def _badge(self, now):
        ready = any(p.job and now >= p.due for p in self.profiles.values())
        self.app._nav_btns["life"].set(dot=ready)

    def invalidate(self, event=None):
        self.last_draw = None
        self._draw(int(self.store.clock()))

    def _act(self, pet, action, key):
        if self.app.current_view != "life" or self.app.control_pet != pet:
            return
        try:
            result = self.store.perform(pet, action, key)
        except Unavailable as error:
            self.app._set_status(str(error))
        except (OSError, sqlite3.Error, ValueError, TypeError):
            self.app._set_status("⚠ 无法更新养成存档，请检查磁盘或稍后重试。")
        else:
            self.feedback[pet] = result
            self.app._set_status(f"{NAMES[pet]} · {result}")
            if action != "buy":
                reaction = action
                if action == "use":
                    reaction = "eat" if SHOP[key].energy else "gift"
                bridge.life_reaction(pet, reaction)
        self.refresh()

    def _action(self, action, key, text, x, mid, width, color, enabled=True, base=None):
        pet = self.app.control_pet
        uid = (pet, action, key)
        if uid not in self.buttons:
            self.buttons[uid] = PanelButton(text, partial(self._act, pet, action, key))
        button = self.buttons[uid]
        button.configure(text=text, state="normal" if enabled else "disabled")
        self.bounds[button] = (x, mid - 17, x + width, mid + 17)
        if not enabled or base:
            box(self, x, mid - 17, x + width, mid + 17, base if enabled else "#e6eaf3", 17)
        else:
            pill(self, x, mid - 17, width, 34, color)
        fg = (color if base else "white") if enabled else "#7483a0"
        if action == "buy":
            coin_x = x + width / 2 - 27
            self.create_oval(
                coin_x - 6, mid - 6, coin_x + 6, mid + 6, fill="#ffd051" if enabled else "#b4bdd1", outline=fg
            )
            self.create_line(coin_x, mid - 3, coin_x, mid + 3, fill="#a85e10" if enabled else fg, width=2)
        label(self, x + width / 2 + (8 if action == "buy" else 0), mid, text, 13, fg, True, "center")

    def _picture(self, key, size, x, y):
        pic = self.images.get((key, size))
        self.create_image(x, y, image=pic or icon(self, "heart", ROSE, 24))

    def _draw(self, now):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 800 or h < 500 or self.app.current_view != "life":
            return
        pet = self.app.control_pet
        profile = self.profiles[pet]
        profile.recover(now)
        signature = (
            w,
            h,
            pet,
            profile.energy,
            max(0, profile.due - now),
            max(0, profile.touch_at - now),
            tuple(p.due > now for p in self.profiles.values()),
        )
        if signature == self.last_draw:
            return
        if (w, h) != getattr(self, "_pill_size", None):
            self._pills = {}
            self._pill_size = (w, h)
        self.last_draw = signature
        self.delete("all")
        self.bounds.clear()
        self.accent, self.tint = (ROSE, BLUSH) if pet == "qianxiao" else (VIOLET, BG)
        edge = min(522, int(w * 0.39))
        self._profile(pet, profile, edge, now)
        self._work(profile, edge, h - 16, now)
        self._shop(pet, profile, edge + 16, w - 24, h - 16)
        if self.focused not in self._enabled():
            self.focused = None
        self._outline()
        self._badge(now)

    def _profile(self, pet, p, end, now):
        box(self, 24, 16, end, 234, "white", 18, LINE)
        width = (end - 70) / 2
        for idx, (key, name) in enumerate(NAMES.items()):
            color, fill = (ROSE, BLUSH) if key == "qianxiao" else (VIOLET, BG)
            x = 42 + idx * (width + 10)
            active = key == pet
            other = self.profiles[key]
            status = "可领薪" if other.job and now >= other.due else "打工中" if other.job else "休息中"
            uid = ("select", key)
            if uid not in self.buttons:
                self.buttons[uid] = PanelButton(name, partial(self.app._select_pet, key))
            self.bounds[self.buttons[uid]] = (x, 32, x + width, 106)
            box(self, x, 32, x + width, 106, fill, 14, color if active else "", 2)
            self._picture(key, 56, x + 37, 69)
            label(self, x + 76, 56, name, 17, INK, True)
            label(self, x + 76, 82, status, 13, GREEN if status == "可领薪" else SUB)
            if active:
                self.create_image(x + width - 18, 50, image=icon(self, "check", color, 16))

        for y, text, value, color, glyph in (
            (132, "好感度", p.love, ROSE, "heart"),
            (163, "体力", p.energy, GREEN, "play"),
        ):
            self.create_image(53, y, image=icon(self, glyph, color, 17))
            label(self, 69, y, text, 14, INK, True)
            box(self, 125, y - 5, end - 101, y + 5, SOFT, 6)
            if value:
                box(self, 125, y - 5, 125 + (end - 226) * value / 100, y + 5, color, 6)
            label(self, end - 21, y, f"{value} / 100", 14, color, True, "e")
        rank = p.rank
        next_goal = f"  ·  {BONDS[rank + 1][0]} 点升至{BONDS[rank + 1][1]}" if rank + 1 < len(BONDS) else ""
        label(self, 44, 202, f"{BONDS[rank][1]}  ·  薪酬 +{rank * 5}%{next_goal}", 13, SUB)
        wait = max(0, p.touch_at - now)
        title = "已满好感" if p.love >= 100 else f"摸头 {duration(wait)}" if wait else "摸摸头 +2"
        self._action("touch", "", title, end - 122, 201, 104, self.accent, not wait and p.love < 100)

    def _work(self, p, end, bottom, now):
        box(self, 24, 248, end, bottom, "white", 18, LINE)
        heading(self, 42, 277, "打工委托", 18, self.accent)
        label(self, end - 20, 277, "休息时每分钟恢复 1 点体力", 13, MUTED, anchor="e")
        step = (bottom - 312) / 3
        for i, (key, job) in enumerate(JOBS.items()):
            y = 303 + step * i
            b = y + step - 8
            mid = (y + b) / 2
            current = p.job == key
            ready = current and now >= p.due
            box(self, 42, y, end - 18, b, MINT if ready else self.tint if current else "#f5f7ff", 15)
            self._picture(key, 56, 81, mid)
            label(self, 119, mid - 12, job.name, 16, INK, True)
            wage = p.wages if current else p.wage(job)
            remaining = max(0, p.due - now) if current else job.seconds
            time_text = "已完成" if ready else duration(remaining)
            label(
                self,
                119,
                mid + 13,
                f"{time_text}  ·  体力 -{job.cost}  ·  +{wage} 金币",
                12 if end < 455 else 13,
                SUB,
            )
            if current and not ready:
                progress = max(0, 1 - remaining / job.seconds)
                if progress:
                    box(self, 57, b - 5, 57 + (end - 90) * progress, b - 2, self.accent, 2)
            text = (
                "领取薪酬"
                if ready
                else "打工中"
                if current
                else "忙碌中"
                if p.job
                else ("开始" if p.energy >= job.cost else "体力不足")
            )
            self._action(
                "claim" if ready else "start",
                key,
                text,
                end - 113,
                mid,
                82,
                self.accent,
                ready or (not p.job and p.energy >= job.cost),
            )

    def _shop(self, pet, p, left, end, bottom):
        box(self, left, 16, end, bottom, "white", 18, LINE)
        heading(self, left + 21, 51, "礼物商店", 20, self.accent)
        label(self, left + 145, 52, f"{NAMES[pet]}的背包  ·  {sum(p.inventory.values())} 件", 14, SUB)
        box(self, end - 155, 32, end - 18, 70, "#fff2d9", 18)
        label(self, end - 86, 51, f"{p.coins:,}  金币", 16, "#985207", True, "center")
        col_w = (end - left - 28) / 3
        row_h = (bottom - 145) / 2
        size = 104 if row_h >= 238 else 76
        for i, (key, item) in enumerate(SHOP.items()):
            row, col = divmod(i, 3)
            x, y = left + 20 + col * col_w, 85 + row * row_h
            r, b = x + col_w - 12, y + row_h - 12
            center = (x + r) / 2
            favorite = item.favorite == pet
            bg = self.tint if favorite else "#f6f8ff"
            box(self, x, y, r, b, bg, 16)
            qty = p.inventory.get(key, 0)
            if favorite:
                label(self, x + 12, y + 17, "最爱", 12, self.accent, True)
            label(self, r - 13, y + 17, f"×{qty}", 13, SUB, True, "e")
            self._picture(key, size, center, (y + b - 88) / 2)
            label(self, center, b - 90, item.name, 16, INK, True, "center")
            effect = (f"体力 +{item.energy}   " if item.energy else "") + f"好感 +{item.affection(pet)}"
            label(self, center, b - 66, effect, 13, SUB, anchor="center")
            width = (r - x - 30) / 2
            self._action(
                "buy", key, f"购买 {item.price}", x + 12, b - 31, width, self.accent, p.coins >= item.price
            )
            self._action(
                "use",
                key,
                "喂食" if item.energy else "送礼",
                center + 3,
                b - 31,
                width,
                self.accent,
                qty and p.can_use(item),
                "white",
            )
        msg = self.feedback.get(pet, "买入后点「喂食」或「送礼」，最爱的物品额外增加 3 点好感。")
        box(self, left + 20, bottom - 60, end - 20, bottom - 14, self.tint, 14)
        self.create_image(left + 41, bottom - 37, image=icon(self, "heart", self.accent, 18))
        label(self, left + 59, bottom - 37, msg, 13, SUB, limit=end - left - 86)
