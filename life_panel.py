"""The DeskVibe activities page shares the selected character with the pet console."""

import sqlite3
from functools import partial
from pathlib import Path

from PIL import Image

import pet_bridge as bridge
from pet_life import (
    BONDS,
    DAILIES,
    DAILY_WINS,
    JOBS,
    MAX_LEVEL,
    MAX_TURNS,
    NAMES,
    SHOP,
    SKILLS,
    XP_PER_LEVEL,
    LifeStore,
    Unavailable,
    local_day,
)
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
    heading,
    icon,
    label,
    pill,
)


def duration(seconds):
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def illustrations():
    """Decode the two atlases on a worker. Tk images belong to the UI thread."""
    result = {}
    regular = [key for key, job in JOBS.items() if not job.level]
    advanced = [key for key, job in JOBS.items() if job.level]
    sheets = {
        "life_icons.png": (*regular, *SHOP),
        "growth_icons.png": (*advanced, *SKILLS, "chest", "cards", "medal"),
    }
    for name, keys in sheets.items():
        try:
            with Image.open(Path(__file__).with_name("assets") / name) as sheet:
                for index, key in enumerate(keys):
                    row, col = divmod(index, 3)
                    x, y = sheet.width / 3, sheet.height / 3
                    bounds = (col * x, row * y, (col + 1) * x, (row + 1) * y)
                    if key == "pendant":
                        bounds = (x + 22, y * 2, 2 * x - 22, 3 * y)
                    sprite = sheet.crop(bounds)
                    for size in (76, 104) if key in SHOP else (56,):
                        tile = sprite.resize((size, size), Image.Resampling.LANCZOS)
                        result[key, size] = tile
        except OSError:
            continue
    return result


class LifePanel(ButtonCanvas):
    def __init__(self, parent, app):
        self.store = LifeStore()
        self.profiles = self.store.read()
        super().__init__(parent, app, "life")
        self.images = app.life_images
        self.buttons = {}
        self.page = "growth"
        self.advanced = {key: bool(p.job and JOBS[p.job].level) for key, p in self.profiles.items()}
        self.revealed = None
        self.hide_after = None
        self.feedback = {}
        self.last_draw = None
        self.next_read = 0
        self.timer = None
        self.bind("<Destroy>", self._stop)

    def _stop(self, event):
        if self.hide_after is not None:
            self.app.after_cancel(self.hide_after)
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
            if now >= self.next_read or local_day(now) > self.profiles[self.app.control_pet].day:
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
        if action == "tab":
            self.feedback.pop(pet, None)
            self.page = key
            self.invalidate()
            return
        if action == "jobs":
            self.advanced[pet] = key
            self.invalidate()
            return
        result = ""
        try:
            result = self.store.perform(pet, action, key)
        except Unavailable as error:
            self.app._set_status(str(error))
        except (OSError, sqlite3.Error, ValueError, TypeError):
            self.app._set_status("⚠ 无法更新养成存档，请检查磁盘或稍后重试。")
        else:
            if result:
                self.feedback[pet] = result
                self.app._set_status(f"{NAMES[pet]} · {result}")
            if action == "train":
                self.page = "game"
            elif action == "start":
                self.advanced[pet] = bool(JOBS[key].level)
            if action in ("touch", "start", "claim"):
                bridge.life_reaction(pet, action)
            elif action == "use":
                bridge.life_reaction(pet, "eat" if SHOP[key].energy else "gift")
            elif action == "chest":
                bridge.life_reaction(pet, "claim")
        self.refresh()
        if action == "flip":
            game = self.profiles[pet].game
            if game and result and game["result"] == "win":
                bridge.life_reaction(pet, "claim")
            if game and len(game["open"]) == 2 and not game["result"]:
                if self.hide_after is not None:
                    self.app.after_cancel(self.hide_after)
                self.revealed = (pet, game["turns"])
                self.hide_after = self.app.after(800, self._conceal)
                self.invalidate()

    def _conceal(self):
        self.revealed = self.hide_after = None
        self.invalidate()

    def _action(self, action, key, text, x, mid, width, color, enabled=True, base=None, uid_suffix=None):
        pet = self.app.control_pet
        uid = (pet, action, uid_suffix or key)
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
        self._details(pet, profile, edge + 16, w - 24, h - 16)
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
        next_goal = (
            f"  ·  {BONDS[rank + 1].threshold} 点升至{BONDS[rank + 1].name}" if rank + 1 < len(BONDS) else ""
        )
        label(self, 44, 202, f"{p.bond.name}  ·  薪酬 +{p.bond.pay}%{next_goal}", 13, SUB)
        wait = max(0, p.touch_at - now)
        title = "已满好感" if p.love >= 100 else f"摸头 {duration(wait)}" if wait else "摸摸头 +2"
        self._action("touch", "", title, end - 122, 201, 104, self.accent, not wait and p.love < 100)

    def _work(self, p, end, bottom, now):
        box(self, 24, 248, end, bottom, "white", 18, LINE)
        heading(self, 42, 277, "打工委托", 18, self.accent)
        advanced = self.advanced[self.app.control_pet]
        if p.job and bool(JOBS[p.job].level) != advanced:
            if now >= p.due:
                where = "可领薪"
            else:
                where = duration(p.due - now)
            label(self, end - 174, 277, where, 12, GREEN, True, "e")
        for i, title in enumerate(("日常", "进阶")):
            active = bool(i) == advanced
            self._action(
                "jobs",
                bool(i),
                title,
                end - 165 + 75 * i,
                277,
                68,
                self.accent,
                base=None if active else SOFT,
            )
        step = (bottom - 312) / 3
        jobs = [(key, j) for key, j in JOBS.items() if bool(j.level) == advanced]
        for i, (key, job) in enumerate(jobs):
            y = 303 + step * i
            b = y + step - 8
            mid = (y + b) / 2
            current = p.job == key
            ready = current and now >= p.due
            terms = p.agreed() if current else p.quote(job)
            locked = p.level(job.primary) < job.level
            box(self, 42, y, end - 18, b, MINT if ready else self.tint if current else "#f5f7ff", 15)
            self._picture(key, 56, 78, mid)
            label(self, 113, mid - 21, job.name, 15, INK, True)
            label(self, end - 125, mid - 21, f"+{terms.pay} 金币", 14, "#a26013", True, "e")
            time_text = "已完成" if ready else duration(p.due - now if current else terms.seconds)
            primary, secondary = SKILLS[job.primary], SKILLS[job.secondary]
            label(
                self, 113, mid, f"{time_text}  ·  体力 -{terms.cost}  ·  {primary}经验 +{terms.xp}", 12, SUB
            )
            info = f"主{primary}·副{secondary} +{terms.skill_bonus}%  好感 +{terms.bond_bonus}%"
            label(self, 113, mid + 20, info, 12, self.accent if not locked else MUTED)
            if current and not ready:
                progress = max(0, 1 - (p.due - now) / terms.seconds)
                if progress:
                    box(self, 57, b - 5, 57 + (end - 90) * progress, b - 2, self.accent, 2)
            if current:
                text = "领取薪酬" if ready else "打工中"
            elif locked:
                text = f"{primary} {job.level} 级"
            elif p.job:
                text = "忙碌中"
            else:
                text = "开始" if p.energy >= terms.cost else "体力不足"
            self._action(
                "claim" if ready else "start",
                key,
                text,
                end - 113,
                mid,
                82,
                self.accent,
                ready or (not p.job and not locked and p.energy >= terms.cost),
            )

    def _details(self, pet, p, left, end, bottom):
        box(self, left, 16, end, bottom, "white", 18, LINE)
        for i, (key, title) in enumerate(
            (("growth", "属性成长"), ("shop", "礼物商店"), ("game", "记忆挑战"))
        ):
            self._action(
                "tab",
                key,
                title,
                left + 20 + i * 100,
                51,
                93,
                self.accent,
                base=None if self.page == key else SOFT,
            )
        box(self, end - 155, 32, end - 18, 70, "#fff2d9", 18)
        label(self, end - 86, 51, f"{p.coins:,}  金币", 16, "#985207", True, "center")
        if self.page == "growth":
            self._growth(p, left, end, bottom)
            hint = "每 3 点经验升 1 级。主属性达到 3 级，解锁进阶委托。"
        elif self.page == "shop":
            self._shop(pet, p, left, end, bottom)
            hint = "买入后点「喂食」或「送礼」，最爱的物品额外增加 3 点好感。"
        else:
            self._game(pet, p, left, end, bottom)
            hint = (
                "今日胜场奖励已领完，可以继续自由练习。"
                if p.wins >= DAILY_WINS
                else f"在 {MAX_TURNS} 回合内找出 6 对相同图案，每次翻两张。"
            )
        msg = self.feedback.get(pet, hint)
        box(self, left + 20, bottom - 60, end - 20, bottom - 14, self.tint, 14)
        self.create_image(left + 41, bottom - 37, image=icon(self, "heart", self.accent, 18))
        label(self, left + 59, bottom - 37, msg, 13, SUB, limit=end - left - 86)

    def _shop(self, pet, p, left, end, bottom):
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

    def _growth(self, p, left, end, bottom):
        x = left + 20
        right = end - 20
        heading(self, x, 103, "能力训练", 17, self.accent)
        label(self, x + 110, 103, f"今日奖励剩余 {DAILY_WINS - p.wins} 次", 13, MUTED)
        label(self, right, 103, "主属性每级加薪 5%  ·  副属性每级加薪 2%", 13, SUB, anchor="e")
        mid = min(350, int(bottom * 0.51))
        width = (right - x - 20) / 3
        colors = (("#e1faf6", "#17796b"), ("#fff4dd", "#975511"), ("#ffebf4", ROSE))
        playing = p.game and not p.game["result"]
        for i, (key, name) in enumerate(SKILLS.items()):
            l = x + i * (width + 10)
            r = l + width
            base, accent = colors[i]
            box(self, l, 124, r, mid, base, 16)
            center = (l + r) / 2
            self._picture(key, 56, center - 40, 163)
            label(self, center - 2, 151, name, 17, INK, True)
            label(self, center - 2, 175, f"Lv. {p.level(key)}", 14, accent, True)
            full = p.level(key) == MAX_LEVEL
            xp = p.skills.get(key, 0) % XP_PER_LEVEL
            unit = (width - 42) / XP_PER_LEVEL
            for j in range(XP_PER_LEVEL):
                start = l + 16 + j * (unit + 5)
                box(self, start, 201, start + unit, 208, accent if full or j < xp else "white", 4)
            if mid >= 307:
                info = "已满级" if full else f"经验  {xp} / {XP_PER_LEVEL}"
                label(self, center, 224, info, 13, SUB, anchor="center")
            if mid >= 328:
                unlock = next(job for job in JOBS.values() if job.primary == key and job.level)
                stage = "已解锁" if p.level(key) >= unlock.level else f"{unlock.level} 级解锁"
                label(self, center, mid - 75, stage + " · " + unlock.name, 12, accent, anchor="center")
            active = playing and p.game["skill"] == key
            text = (
                "继续挑战"
                if active
                else "训练满级"
                if full
                else "自由练习"
                if p.wins >= DAILY_WINS
                else "翻牌训练"
            )
            if active:
                self._action(
                    "tab",
                    "game",
                    text,
                    l + 15,
                    mid - 32,
                    width - 30,
                    accent,
                    base="white",
                    uid_suffix="resume",
                )
            else:
                self._action(
                    "train",
                    key,
                    text,
                    l + 15,
                    mid - 32,
                    width - 30,
                    accent,
                    not full and not playing,
                    "white",
                )

        top = mid + 14
        base = bottom - 74
        split = x + int((right - x) * 0.55)
        box(self, x, top, split - 6, base, "#f6f8ff", 15)
        box(self, split + 6, top, right, base, self.tint, 15)
        heading(self, x + 15, top + 24, "好感加成", 16, self.accent)
        label(self, split - 19, top + 24, "保留前级特权", 12, MUTED, anchor="e")
        stride = (base - top - 51) / len(BONDS)
        for i, bond in enumerate(BONDS):
            y = top + 43 + (i + 0.5) * stride
            current = p.rank == i
            if current:
                box(self, x + 8, y - stride / 2 + 1, split - 14, y + stride / 2 - 1, "white", 9, LINE)
            fg = self.accent if current else INK if p.rank > i else MUTED
            perk = (
                "基础薪酬",
                f"薪酬 +{bond.pay}%",
                f"省体力 {bond.saving}%",
                f"工时 -{bond.faster}%",
                f"工作经验 +{bond.extra_xp}",
            )[i]
            label(self, x + 17, y, f"{bond.threshold}  {bond.name}", 13, fg, True)
            if i >= 2:
                label(self, x + 97, y, f"薪酬 +{bond.pay}%", 12, fg)
            label(self, split - 23, y, perk, 12, fg, anchor="e")
        tx = split + 21
        heading(self, tx, top + 24, "每日宝箱", 16, self.accent)
        if right - tx > 230:
            self._picture("chest", 56, right - 39, top + 38)
        for i, (key, title) in enumerate(DAILIES.items()):
            y = top + 51 + i * min(29, (base - top - 118) / 2)
            done = key in p.tasks
            self.create_image(
                tx + 9, y, image=icon(self, "check" if done else "dot", GREEN if done else MUTED, 17)
            )
            label(self, tx + 25, y, title, 13, GREEN if done else SUB)
        prize = "已领取" if p.collected else "领取 35 金币 · 好感 +3"
        self._action("chest", "", prize, tx, base - 29, right - tx - 15, self.accent, p.chest_ready)

    def _game(self, pet, p, left, end, bottom):
        x, r = left + 20, end - 20
        game = p.game
        if not game or game["result"]:
            center = (x + r) / 2
            self._picture("medal" if game and game["result"] == "win" else "cards", 56, center, 133)
            title = (
                "选择一项属性开始训练"
                if not game
                else (
                    f"配对成功！用了 {game['turns']} 回合"
                    if game["result"] == "win"
                    else "差一点点，再试一次吧"
                )
            )
            label(self, center, 191, title, 21, INK, True, "center")
            label(
                self,
                center,
                228,
                f"{MAX_TURNS} 回合内配齐 6 对图案。每次翻两张，配对成功会保留。",
                14,
                SUB,
                anchor="center",
            )
            text = f"每日前 {DAILY_WINS} 胜奖励 3 点属性经验和 10 金币   ·   今天已领奖 {p.wins} 次"
            label(self, center, 257, text, 14, self.accent, anchor="center")
            width = (r - x - 24) / 3
            for i, (key, name) in enumerate(SKILLS.items()):
                l = x + i * (width + 12)
                box(self, l, 299, l + width, bottom - 82, self.tint, 14)
                self._picture(key, 56, l + width / 2, (bottom + 171) / 2)
                title = f"练习{name}" if p.wins >= DAILY_WINS else f"训练{name}"
                self._action("train", key, title, l + 14, bottom - 116, width - 28, self.accent)
            return

        self._action("quit", "", "退出本局", x + 120, 104, 87, self.accent, base=SOFT)
        heading(self, x, 104, SKILLS[game["skill"]] + "训练", 17, self.accent)
        label(
            self,
            r,
            104,
            f"已配对 {len(game['matched']) // 2} / 6     剩余 {MAX_TURNS - game['turns']} 回合",
            14,
            SUB,
            anchor="e",
        )
        step_x, step_y = (r - x + 10) / 4, (bottom - 205) / 3
        for index, key in enumerate(game["deck"]):
            row, col = divmod(index, 4)
            l, y = x + col * step_x, 132 + row * step_y
            right, b = l + step_x - 10, y + step_y - 10
            matched = index in game["matched"]
            show = index in game["open"] and (len(game["open"]) == 1 or self.revealed == (pet, game["turns"]))
            uid = (pet, "flip", index)
            if uid not in self.buttons:
                self.buttons[uid] = PanelButton(str(index + 1), partial(self._act, pet, "flip", index))
            button = self.buttons[uid]
            button.configure(state="disabled" if matched or show else "normal")
            self.bounds[button] = (l, y, right, b)
            box(
                self,
                l,
                y,
                right,
                b,
                MINT if matched else "white" if show else self.tint,
                16,
                GREEN if matched else self.accent if show else LINE,
            )
            self._picture(
                key if matched or show else "cards",
                76 if matched or show else 56,
                (l + right) / 2,
                (y + b) / 2,
            )
            if matched:
                self.create_image(right - 15, y + 16, image=icon(self, "check", GREEN, 16))
            elif not show:
                label(self, l + 11, y + 16, str(index + 1), 12, self.accent)
