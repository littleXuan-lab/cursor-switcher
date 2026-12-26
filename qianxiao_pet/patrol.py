"""Qianxiao roaming motion, using the same work-area and landing rules as Qingxue."""

import ctypes
from ctypes import wintypes
import math
import random
import time
from PIL import Image, ImageDraw
from full_body import FullBody

HWND = ctypes.c_void_p
user32 = ctypes.windll.user32
user32.IsWindowVisible.argtypes = [HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsIconic.argtypes = [HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL

try:
    dwmapi = ctypes.windll.dwmapi
    dwmapi.DwmGetWindowAttribute.argtypes = [HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long
except Exception:
    dwmapi = None

DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14


def get_visible_window_tops(exclude_hwnd, min_width: int = 180):
    """Return list of (left, top, right, bottom) for real visible non-cloaked top-level windows."""
    rects = []

    def _cb(hwnd, _lparam):
        if hwnd == exclude_hwnd:
            return True
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        if dwmapi is not None:
            cloaked = wintypes.DWORD(0)
            if (
                dwmapi.DwmGetWindowAttribute(
                    hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
                )
                == 0
            ):
                if cloaked.value != 0:
                    return True
        rc = wintypes.RECT()
        got = False
        if dwmapi is not None:
            if (
                dwmapi.DwmGetWindowAttribute(
                    hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rc), ctypes.sizeof(rc)
                )
                == 0
            ):
                got = True
        if not got:
            if not user32.GetWindowRect(hwnd, ctypes.byref(rc)):
                return True
        w = rc.right - rc.left
        h = rc.bottom - rc.top
        if w >= min_width and h >= 80:
            rects.append((rc.left, rc.top, rc.right, rc.bottom))
        return True

    cb = WNDENUMPROC(_cb)
    user32.EnumWindows(cb, 0)
    return rects


def find_landing_surface_y(
    exclude_hwnd, foot_x: float, foot_y: float, wa_bottom: int, snap_only: bool = False
):
    """
    Find a landing Y coordinate for the pet's feet.
    - If snap_only=True (free mode): lightly snap if dropped within +-22px of a visible window top or taskbar.
    - If snap_only=False (window_gravity mode): land on the highest visible window top below feet, or taskbar.
    """
    windows = get_visible_window_tops(exclude_hwnd)
    if snap_only:
        best_y = None
        best_dist = 23.0
        # Check taskbar top edge
        if abs(foot_y - wa_bottom) < best_dist:
            best_dist = abs(foot_y - wa_bottom)
            best_y = float(wa_bottom)
        for wl, wt, wr, _wb in windows:
            if (wl + 24) <= foot_x <= (wr - 24):
                d = abs(foot_y - wt)
                if d < best_dist:
                    best_dist = d
                    best_y = float(wt)
        return best_y
    else:
        # Gravity: pick highest window top at or below current feet (within top-down order), else taskbar
        best_y = float(wa_bottom)
        for wl, wt, wr, _wb in windows:
            if (wl + 24) <= foot_x <= (wr - 24) and wt >= (foot_y - 12) and wt < best_y:
                best_y = float(wt)
        return best_y


KEY_ROWS_LAYOUT = [
    # Row 0: Esc, 1..0, Backspace (12 keys)
    [
        (0x1B, "ESC", "L", 1.0),
        (0x31, "1", "L", 1.0),
        (0x32, "2", "L", 1.0),
        (0x33, "3", "L", 1.0),
        (0x34, "4", "L", 1.0),
        (0x35, "5", "L", 1.0),
        (0x36, "6", "R", 1.0),
        (0x37, "7", "R", 1.0),
        (0x38, "8", "R", 1.0),
        (0x39, "9", "R", 1.0),
        (0x30, "0", "R", 1.0),
        (0x08, "BS", "R", 1.5),
    ],
    # Row 1: Tab, Q..P, [ (12 keys)
    [
        (0x09, "TAB", "L", 1.3),
        (0x51, "Q", "L", 1.0),
        (0x57, "W", "L", 1.0),
        (0x45, "E", "L", 1.0),
        (0x52, "R", "L", 1.0),
        (0x54, "T", "L", 1.0),
        (0x59, "Y", "R", 1.0),
        (0x55, "U", "R", 1.0),
        (0x49, "I", "R", 1.0),
        (0x4F, "O", "R", 1.0),
        (0x50, "P", "R", 1.0),
        (0xDB, "[", "R", 1.2),
    ],
    # Row 2: Caps, A..L, ;, Enter (12 keys)
    [
        (0x14, "CAP", "L", 1.5),
        (0x41, "A", "L", 1.0),
        (0x53, "S", "L", 1.0),
        (0x44, "D", "L", 1.0),
        (0x46, "F", "L", 1.0),
        (0x47, "G", "L", 1.0),
        (0x48, "H", "R", 1.0),
        (0x4A, "J", "R", 1.0),
        (0x4B, "K", "R", 1.0),
        (0x4C, "L", "R", 1.0),
        (0xBA, ";", "R", 1.0),
        (0x0D, "ENT", "S", 1.6),
    ],
    # Row 3: Shift, Z..M, Space, Arrows (10 keys)
    [
        (0x10, "SHF", "L", 1.6),
        (0x5A, "Z", "L", 1.0),
        (0x58, "X", "L", 1.0),
        (0x43, "C", "L", 1.0),
        (0x56, "V", "L", 1.0),
        (0x42, "B", "L", 1.0),
        (0x20, "SPACE", "S", 2.9),
        (0x4E, "N", "R", 1.0),
        (0x4D, "M", "R", 1.0),
        (0x27, "→", "R", 1.0),
    ],
]


class PatrolMixin:
    def _init_patrol(self):
        self.full_body = None
        self._check_surface_at = 0
        self.last_input_t = self.deck_alpha = 0.0
        self.last_side = "S"
        self.foot_y_canvas = self.canvas_h - round(6 * self.cfg["scale"])
        self.bubble_pad = 64
        self._reset_motion()
        self._resize_view()

    @property
    def roaming(self):
        return self.cfg["pet_view"] == "full_pet"

    def _reset_motion(self):
        self.vy = self.landing_hold = 0.0
        self.falling = False
        self.patrol_target_x = self.patrol_target_y = None
        self.last_input_t = 0.0
        self.deck_alpha = 0.0
        self.set_state("idle", 4.5)

    def _bounds(self):
        return self._work_area(
            round(self.pos_x + self.canvas_w / 2), round(self.pos_y + self.foot_y_canvas - 12)
        )

    def _resize_view(self):
        scale = self.cfg["scale"]
        center = self.pos_x + self.canvas_w / 2
        feet = self.pos_y + self.foot_y_canvas
        self._reset_motion()
        if self.roaming:
            if self.full_body is None:
                self.full_body = FullBody(self.bongo_desk.live2d)
            self.canvas_w = max(276, round(192 * scale) + 24)
            self.canvas_h = self.bubble_pad + round(208 * scale) + 54
            self.foot_y_canvas = self.bubble_pad + round(198 * scale)
        else:
            self.canvas_w = self.bongo_desk.canvas_w
            self.canvas_h = self.bongo_desk.canvas_h
            self.foot_y_canvas = self.canvas_h - round(6 * scale)
        self.pos_x, self.pos_y = center - self.canvas_w / 2, feet - self.foot_y_canvas
        self._clamp()
        if self.roaming and self.cfg["move_mode"] != "free":
            self._drop()
        if self.hwnd:
            self._recreate_dib_buffer()

    def _clamp(self):
        l, t, r, b = self._bounds()
        self.pos_x = max(l + 8, min(r - self.canvas_w - 8, self.pos_x))
        self.pos_y = max(t + 8, min(b - self.foot_y_canvas, self.pos_y))

    def _drop(self):
        self._reset_motion()
        self._clamp()
        cx = self.pos_x + self.canvas_w / 2
        cy = self.pos_y + self.foot_y_canvas
        _, top, _, bottom = self._bounds()
        mode = self.cfg["move_mode"]
        surface = (
            bottom
            if mode == "taskbar"
            else find_landing_surface_y(self.hwnd, cx, cy, bottom, snap_only=(mode == "free"))
        )
        if surface is None:
            surface = cy
        if surface < top + self.foot_y_canvas:
            surface = bottom
        self.fall_target_y = surface - self.foot_y_canvas
        if mode != "free" and self.pos_y < self.fall_target_y - 4:
            self.falling = True
        else:
            self.pos_y = self.fall_target_y
            self.landing_hold = 0.15

    def _advance(self, now, dt):
        self.state_t += dt
        if self.dragging:
            return "held"
        if self.mouse_down:
            return "idle"
        if self.falling:
            self.vy += 2100 * dt
            self.pos_y = min(self.fall_target_y, self.pos_y + self.vy * dt)
            if self.pos_y >= self.fall_target_y:
                self.falling = False
                if self.patrol_target_x is not None:
                    self.patrol_target_y = self.pos_y
                self.landing_hold = 0.16
            return "held"
        if self.landing_hold > 0:
            self.landing_hold -= dt
            return "landing"
        typing = self.cfg["keymap_enabled"] and (
            self.cfg["bongo_lock"] or (self.last_input_t and now - self.last_input_t < 2.8)
        )
        if typing and self.state not in ("jumping", "waving", "failed"):
            if self.patrol_target_x is not None:
                self.patrol_target_x = self.patrol_target_y = None
                self.set_state("idle", 4.0)
            self.next_decision_t = now + 4
            return "working"
        if self.state in ("run_left", "run_right") and self.patrol_target_x is not None:
            dx, dy = self.patrol_target_x - self.pos_x, self.patrol_target_y - self.pos_y
            dist = math.hypot(dx, dy)
            step = 148 * self.cfg["scale"] * dt
            if dist <= step + 1:
                self.pos_x, self.pos_y = self.patrol_target_x, self.patrol_target_y
                self.patrol_target_x = self.patrol_target_y = None
                self._choose_next_autonomous_state()
            else:
                self.pos_x += dx * step / dist
                self.pos_y += dy * step / dist
            self._clamp()
            if self.cfg["move_mode"] == "window" and now >= self._check_surface_at:
                self._check_surface_at = now + 0.15
                cy = self.pos_y + self.foot_y_canvas
                surface = find_landing_surface_y(
                    self.hwnd, self.pos_x + self.canvas_w / 2, cy, self._bounds()[3]
                )
                if surface > cy + 12:
                    self._drop()
        elif now >= self.next_decision_t:
            self._choose_next_autonomous_state()
        return self.state

    def _render_roaming(self, now, dt, bubble_alpha, look_x, look_y):
        action = self._advance(now, dt)
        if action in ("run_left", "run_right"):
            look_x, look_y = (1 if action == "run_right" else -1), 0
        elif not self.cfg["eye_tracking"]:
            look_x = look_y = 0
        expression = {
            "waving": "wink",
            "jumping": "happy",
            "failed": "flustered",
            "working": "focus",
            "held": "happy",
            "review": "focus",
        }.get(action, "calm")
        rig = self.bongo_desk.live2d
        rig.phys.step(
            dt,
            now,
            look_x,
            look_y,
            expression == "wink",
            0.7 if expression in ("happy", "flustered", "wink") else 0.15,
            bubble_alpha > 0.35,
            expression == "happy",
        )
        since = now - self.last_input_t if self.last_input_t else float("inf")
        deck = (
            self.cfg["keymap_enabled"]
            and self.cfg["show_keydeck"]
            and (self.cfg["bongo_lock"] or since < 3.4)
        )
        self.deck_alpha = max(0, min(1, self.deck_alpha + dt * (7.5 if deck else -4)))
        overlay = (
            self._overlay(now, bubble_alpha) if self.deck_alpha > 0.02 or bubble_alpha > 0.02 else None
        )
        tap = max(0, 1 - since / 0.16)
        if action == "working" and since > 2.8:
            tap = 0.5 + 0.5 * math.sin(now * 16)
        frame = self.full_body.render(
            self.canvas_w,
            self.canvas_h,
            self.foot_y_canvas,
            self.cfg["scale"],
            action,
            self.state_t,
            now,
            expression,
            overlay,
            self.last_side,
            tap,
        )
        self._upload_layered(frame)

    def _overlay(self, now, bubble_alpha):
        overlay = Image.new("RGBA", (self.canvas_w, self.canvas_h))
        if self.deck_alpha > 0.02:
            self._draw_bongo_deck(overlay, now, self.deck_alpha)
        if bubble_alpha > 0.02:
            d = ImageDraw.Draw(overlay)
            text = self.bubble_text
            lines = [""]
            for char in text:
                if d.textlength(lines[-1] + char, font=self.font) > self.canvas_w - 36:
                    lines.append("")
                lines[-1] += char
            text = "\n".join(lines)
            x = self.canvas_w // 2
            y = self.bubble_pad - 25
            bbox = d.multiline_textbbox((x, y), text, anchor="mm", font=self.font, align="center")
            d.rounded_rectangle(
                (bbox[0] - 10, bbox[1] - 6, bbox[2] + 10, bbox[3] + 6),
                radius=10,
                fill=(47, 32, 63, round(230 * bubble_alpha)),
            )
            d.multiline_text(
                (x, y),
                text,
                font=self.font,
                anchor="mm",
                align="center",
                fill=(255, 244, 251, round(255 * bubble_alpha)),
            )
        return overlay

    def set_state(self, new_state: str, duration_hint: float = None):
        if new_state not in ("run_left", "run_right"):
            self.patrol_target_x = self.patrol_target_y = None
        if new_state == "jumping":
            duration_hint = 0.65
        self.state = new_state
        self.state_t = 0.0
        if duration_hint is not None:
            self.next_decision_t = time.perf_counter() + duration_hint

    def _start_patrol(self, direction: str = None):
        cx = self.pos_x + self.canvas_w / 2.0
        cy = self.pos_y + self.foot_y_canvas - 20
        wa_l, wa_t, wa_r, wa_b = self._work_area(int(cx), int(cy))
        min_x = wa_l + 24
        max_x = max(min_x + 40, wa_r - self.canvas_w - 24)
        min_y = wa_t + 20
        max_y = max(min_y + 40, wa_b - self.foot_y_canvas)
        span_x = max_x - min_x
        mode = self.cfg.get("move_mode", "free")

        if direction == "left":
            target_x = max(min_x, self.pos_x - random.uniform(220, 480))
        elif direction == "right":
            target_x = min(max_x, self.pos_x + random.uniform(220, 480))
        else:
            target_x = self.pos_x
            for _ in range(6):
                cand = random.uniform(min_x, max_x)
                if abs(cand - self.pos_x) >= min(200.0, span_x * 0.35):
                    target_x = cand
                    break
            else:
                target_x = min_x if (self.pos_x - min_x) > (max_x - self.pos_x) else max_x

        if mode == "free":
            # Roam freely anywhere across the desktop (gentle 2D diagonal jog!)
            dy_range = min(340.0, (max_y - min_y) * 0.45)
            target_y = min(max_y, max(min_y, self.pos_y + random.uniform(-dy_range, dy_range)))
        elif mode == "taskbar":
            target_y = float(max_y)
        else:
            # window mode: walk horizontally along current perch/surface
            target_y = self.pos_y

        if math.hypot(target_x - self.pos_x, target_y - self.pos_y) < 35:
            self.set_state("idle", random.uniform(4.5, 8.5))
            return

        self.patrol_target_x = target_x
        self.patrol_target_y = target_y
        self.set_state("run_right" if target_x >= self.pos_x else "run_left", 15.0)

    def _choose_next_autonomous_state(self):
        if not self.cfg.get("auto_patrol", True):
            self.set_state("idle", 6.0)
            return

        roll = random.random()
        if self.state in ("run_right", "run_left"):
            # After walking, rest or do a cute action
            if roll < 0.55:
                self.set_state("idle", random.uniform(5.0, 10.0))
            elif roll < 0.78:
                self.set_state("working", random.uniform(6.0, 10.0))
            elif roll < 0.90:
                self.set_state("waiting", random.uniform(4.5, 7.5))
            else:
                self.set_state("jumping", 2.0)
        elif self.state == "idle":
            if roll < 0.42:
                self._start_patrol()
            elif roll < 0.64:
                self.set_state("working", random.uniform(6.0, 11.0))
            elif roll < 0.80:
                self.set_state("waiting", random.uniform(4.5, 7.5))
            elif roll < 0.92:
                self.set_state("review", random.uniform(4.0, 6.5))
            else:
                self.set_state("jumping", 2.0)
        else:
            if roll < 0.65:
                self.set_state("idle", random.uniform(5.0, 9.5))
            else:
                self._start_patrol()

    def _draw_bongo_deck(self, overlay: Image.Image, now: float, deck_alpha: float):
        """Render a crisp frosted acrylic 60% mini mechanical keyboard + mini mouse + counter."""
        if deck_alpha <= 0.02:
            return
        d = ImageDraw.Draw(overlay)
        dock_w = min(self.canvas_w - 10, 248)
        dock_h = 46
        x0 = (self.canvas_w - dock_w) // 2
        y0 = min(self.canvas_h - dock_h - 2, self.foot_y_canvas + 5)
        x1 = x0 + dock_w
        if self.pos_y + y0 + dock_h > self._bounds()[3]:
            y0 = self.foot_y_canvas - dock_h
        y1 = y0 + dock_h

        a_bg = int(round(224 * deck_alpha))
        a_bd = int(round(190 * deck_alpha))

        # Frosted dark ice-navy acrylic dock
        d.rounded_rectangle(
            [x0, y0, x1, y1],
            radius=9,
            fill=(16, 25, 42, a_bg),
            outline=(125, 206, 248, a_bd),
            width=1,
        )

        # Left area: 4-row mini mechanical keyboard (166px wide)
        kb_x0 = x0 + 7
        kb_y0 = y0 + 5
        kb_w = 162
        row_h = 8
        row_gap = 2
        key_gap = 2

        for r_idx, row_keys in enumerate(KEY_ROWS_LAYOUT):
            total_u = sum(item[3] for item in row_keys)
            avail_w = kb_w - key_gap * (len(row_keys) - 1)
            cur_x = float(kb_x0)
            ky0 = kb_y0 + r_idx * (row_h + row_gap)
            ky1 = ky0 + row_h
            for vk, _lbl, side, u in row_keys:
                kw = (avail_w * u) / total_u
                kx0 = int(round(cur_x))
                kx1 = int(round(cur_x + kw))
                cur_x += kw + key_gap

                glow_exp = self.desk_key_glow.get(vk, 0.0)
                glow = max(0.0, min(1.0, (glow_exp - now) / 0.16)) if glow_exp > now else 0.0
                if glow > 0.05:
                    # Bright icy-cyan / snow-white glow on pressed keycap!
                    if side == "S":
                        fill = (
                            int(150 + 100 * glow),
                            int(225 + 28 * glow),
                            255,
                            int(round((200 + 55 * glow) * deck_alpha)),
                        )
                    else:
                        fill = (
                            int(70 + 130 * glow),
                            int(180 + 62 * glow),
                            255,
                            int(round((195 + 60 * glow) * deck_alpha)),
                        )
                else:
                    fill = (38, 56, 84, int(round(220 * deck_alpha)))

                d.rounded_rectangle([kx0, ky0, max(kx0 + 2, kx1), ky1], radius=2, fill=fill)

        # Divider line between keyboard & mouse/counter
        div_x = kb_x0 + kb_w + 5
        d.line(
            [(div_x, y0 + 6), (div_x, y1 - 6)],
            fill=(125, 206, 248, int(round(80 * deck_alpha))),
            width=1,
        )

        # Right-top: Sleek mini mouse icon (22x26) showing LMB / RMB glow
        mx0 = div_x + 6
        my0 = y0 + 5
        mw, mh = 20, 26
        mx1, my1 = mx0 + mw, my0 + mh
        mid_x = mx0 + mw // 2
        split_y = my0 + 11

        d.rounded_rectangle(
            [mx0, my0, mx1, my1],
            radius=8,
            fill=(30, 45, 70, int(round(230 * deck_alpha))),
            outline=(135, 208, 245, int(round(160 * deck_alpha))),
            width=1,
        )
        # Left button glow
        l_glow = (
            max(0.0, min(1.0, (self.lmb_glow_until - now) / 0.16)) if self.lmb_glow_until > now else 0.0
        )
        if l_glow > 0.05:
            d.rounded_rectangle(
                [mx0 + 1, my0 + 1, mid_x - 1, split_y],
                radius=4,
                fill=(120, 222, 255, int(round(240 * l_glow * deck_alpha))),
            )
        # Right button glow
        r_glow = (
            max(0.0, min(1.0, (self.rmb_glow_until - now) / 0.16)) if self.rmb_glow_until > now else 0.0
        )
        if r_glow > 0.05:
            d.rounded_rectangle(
                [mid_x + 1, my0 + 1, mx1 - 1, split_y],
                radius=4,
                fill=(155, 232, 255, int(round(240 * r_glow * deck_alpha))),
            )
        # Mouse button divider & tiny scroll wheel
        d.line(
            [(mx0 + 2, split_y), (mx1 - 2, split_y)],
            fill=(125, 206, 248, int(round(130 * deck_alpha))),
            width=1,
        )
        d.line(
            [(mid_x, my0 + 2), (mid_x, split_y)],
            fill=(125, 206, 248, int(round(130 * deck_alpha))),
            width=1,
        )
        d.rounded_rectangle(
            [mid_x - 1, my0 + 4, mid_x + 1, my0 + 9],
            radius=1,
            fill=(220, 245, 255, int(round(210 * deck_alpha))),
        )

        # Right-side: Live key label pill + session hit counter (❄ count)
        tx = mx1 + 5
        a_txt = int(round(248 * deck_alpha))
        a_sub = int(round(195 * deck_alpha))
        # Last key badge (top right)
        lbl = self.last_key_label if (self.last_key_label and now < self.last_key_until) else "READY"
        d.text((tx, y0 + 6), lbl[:5], font=self.font_small, fill=(140, 224, 255, a_txt))
        # Live hit count with crisp drawn mini ice-diamond icon (zero missing-font tofu!)
        cnt_str = f"{self.total_hits}" if self.total_hits < 10000 else f"{self.total_hits / 1000:.1f}k"
        icx, icy = tx + 3, y0 + 26
        d.polygon(
            [(icx, icy - 4), (icx + 3, icy), (icx, icy + 4), (icx - 3, icy)],
            fill=(135, 222, 255, a_txt),
        )
        d.text((tx + 9, y0 + 20), cnt_str, font=self.font_tiny, fill=(225, 242, 255, a_sub))

        # Mini KPS speed bar right under mouse/counter
        kps = len(self.recent_hits) / 1.5
        bar_x0 = div_x + 6
        bar_y0 = y1 - 8
        bar_w = x1 - bar_x0 - 7
        d.rounded_rectangle(
            [bar_x0, bar_y0, bar_x0 + bar_w, bar_y0 + 3],
            radius=1,
            fill=(32, 48, 72, int(round(200 * deck_alpha))),
        )
        fill_ratio = min(1.0, kps / 8.0)
        if fill_ratio > 0.02:
            fw = max(3, int(round(bar_w * fill_ratio)))
            bar_col = (
                (180, 242, 255, int(round(245 * deck_alpha)))
                if fill_ratio > 0.7
                else (96, 205, 255, int(round(235 * deck_alpha)))
            )
            d.rounded_rectangle([bar_x0, bar_y0, bar_x0 + fw, bar_y0 + 3], radius=1, fill=bar_col)
