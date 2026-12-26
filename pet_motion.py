"""Shared, time-based reactions for the two DeskVibe pets. Coordinates are in 1x pixels."""

import math
import random

LINES = {
    "qingxue": {
        "pat": ("嗯……再摸一下就好。", "头发要乱啦，帮我理理？", "好舒服，想偷个懒了。"),
        "poke": ("咦？脸上有雪花吗？", "被你发现我在发呆啦。"),
    },
    "qianxiao": {
        "pat": ("嘿嘿，再来一下嘛！", "帽子歪了也没关系～", "千筱充满电啦！"),
        "poke": ("哇！差点笑出声！", "不许偷戳，换我啦！"),
    },
}


def smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


class PetMotion:
    def __init__(self, pet, now):
        self.pet = pet
        self.side = -1 if pet == "qingxue" else 1
        self.last_activity = now
        self.next_glance = now + random.uniform(9, 15)
        self.near_since = None
        self.greet_after = now
        self.greeted = False
        self.anchor = None
        self.direction = 0
        self.stroke_time = 0
        self.pat_after = now
        self.kind = ""
        self.start = now
        self.sign = self.side
        self.last_x = None
        self.sleeping = False
        self.rest_hand = False
        self.lids = self.tilt = self.lift = self.wave = 0.0
        self.drag_swing = 0
        self.expression = None
        self.look_x = self.look_y = None

    @staticmethod
    def local(app, point, desk):
        scale = app.cfg["scale"]
        x = (point[0] - app.pos_x - app.canvas_w / 2) / scale
        y = (point[1] - app.pos_y) / scale
        if not desk:
            # Normalize both patrol silhouettes to the desk's head range.
            y = 65 + (y - app.bubble_pad / scale) * 1.22
            x *= 1.35
        return x, y

    def play(self, kind, now, x=0):
        self.kind = kind
        self.start = now
        self.sign = self.side if abs(x) < 6 else (1 if x > 0 else -1)
        if kind != "glance":
            self.last_activity = now
            self.next_glance = now + random.uniform(10, 17)
            self.greet_after = now + 12
        if kind == "pat":
            self.pat_after = now + 2.3

    def click(self, app, now, desk):
        x, y = self.local(app, app.down_screen, desk)
        if abs(x) > 89 or not 46 <= y <= 202:
            return False
        kind = "pat" if y < 134 else "poke"
        self.play(kind, now, x)
        if desk:
            app.desk_expr_until = now
        else:
            app.set_state("waving" if kind == "pat" else "jumping", 1.25)
        app.show_bubble(random.choice(LINES[self.pet][kind]), 2.2)
        return True

    def _stroke(self, x, now):
        # Require a deliberate sweep and reversal, not a single pass over the window.
        if self.anchor is None or now - self.stroke_time > 0.85:
            self.anchor, self.direction, self.stroke_time = x, 0, now
        else:
            delta = x - self.anchor
            if abs(delta) >= 30:
                direction = 1 if delta > 0 else -1
                reversed_dir = self.direction == -direction
                self.anchor, self.direction, self.stroke_time = x, direction, now
                if reversed_dir and now >= self.pat_after:
                    self.play("pat", now, x)
                    return True
        return False

    def update(self, app, now, dt, point, moved, desk):
        tracking = app.cfg.get("eye_tracking", True)
        x, y = self.local(app, point, desk) if point else (999, 999)
        speed = 0
        if point:
            if self.last_x is not None:
                speed = (point[0] - self.last_x) / (dt * app.cfg["scale"])
            self.last_x = point[0]
        override = desk and now < app.desk_expr_until
        typing = app.cfg.get("keymap_enabled", True) and (
            now - app.last_input_t < 0.35 or app.prev_vks_down or app.prev_lmb or app.prev_rmb
        )
        busy = typing or app.mouse_down or override or now < app.bubble_until
        if moved or busy:
            if self.sleeping and not busy:
                self.play("wake", now)
            self.last_activity = now
        if (moved and self.kind == "glance") or (typing and self.kind in ("glance", "hello", "wake")):
            self.kind = ""
        if app.dragging:
            self.kind = "drag"
        elif self.kind == "drag":
            self.play("drop", now)
        idle = now - self.last_activity
        self.sleeping = desk and idle >= 90
        self.rest_hand = idle > 6 or (self.kind == "pat" and now - self.start < 1.65)
        available = (
            tracking
            and point
            and not busy
            and (
                desk
                or (
                    app.state in ("idle", "waiting")
                    and not app.falling
                    and app.landing_hold <= 0
                    and not app.cfg.get("bongo_lock")
                    and now - app.last_input_t > 2.8
                )
            )
        )
        near = abs(x) < 110 and 44 < y < 207
        event = None
        if not near or not tracking:
            self.near_since = None
            self.greeted = False
        if available and near and moved and self.near_since is None:
            self.near_since = now
        if available and abs(x) < 79 and 50 < y < 134:
            if self._stroke(x, now):
                event = "pat"
        else:
            self.anchor = None
        if available and self.near_since is not None and not self.greeted and now - self.near_since > 0.42:
            self.greeted = True
            if now >= self.greet_after and idle < 2:
                event = "hello"
                self.play(event, now, x)
        if not desk:
            if event:
                app.set_state("waving", 1.3)
            self.sleeping = False
            if app.bongo_desk:
                app.bongo_desk.live2d.phys.motion = None
            return
        if self.sleeping:
            self.kind = ""
        if 8 < idle < 72 and now >= self.next_glance:
            self.play("glance", now, random.choice((-30, 30)))
            self.next_glance = now + random.uniform(12, 22)
        phys = app.bongo_desk.live2d.phys
        phys.motion = self
        self._pose(now, dt, idle, speed, override)

    def _pose(self, now, dt, idle, speed, override):
        t = now - self.start
        self.expression = None
        self.look_x = self.look_y = None
        tilt = lift = wave = lids = 0
        self.drag_swing += (max(-1, min(1, speed / 950)) - self.drag_swing) * min(1, dt * 9)
        kind = self.kind
        if self.sleeping:
            phase = math.sin(now * 1.6)
            lids = 1
            tilt = self.side * (7 + phase * 1.3)
            lift = 12 + phase * 2.5
            self.look_x, self.look_y = 0, 0.7
        elif kind == "drag":
            tilt = -self.drag_swing * 10 + math.sin(now * 6) * 2
            self.expression = "flustered"
            lift = -4
        elif kind == "drop" and t < 0.7:
            lift = 11 * math.exp(-5 * t) * math.sin(t * 17)
        elif kind == "pat" and t < 1.65:
            a = smooth(t / 0.16) * smooth((1.65 - t) / 0.42)
            tilt = self.sign * 7 * a
            lift = (6 + 3 * math.sin(t * 9)) * a
            lids = a
            self.expression = "happy"
            self.look_x, self.look_y = 0, -0.3
        elif kind == "poke" and t < 1.05:
            tilt = -self.sign * 11 * smooth((1.05 - t) / 0.8)
            lift = -5 * math.sin(min(1, t / 0.6) * math.pi)
            self.expression = "wink" if self.side > 0 else "happy"
        elif kind in ("hello", "wake") and t < 1.65:
            a = smooth(t / 0.32) * smooth((1.65 - t) / 0.48)
            wave = a * (10 + 16 * math.sin(t * (13 if self.side > 0 else 10)))
            tilt = self.sign * 6 * a
            lift = -5 * a
            self.expression = "wink" if 0.32 < t < 0.68 else "happy"
        elif kind == "glance" and t < 2.1:
            a = smooth(t / 0.38) * smooth((2.1 - t) / 0.5)
            self.look_x, self.look_y = self.sign * 0.88 * a, -0.48 * a
            tilt = self.sign * 4 * a
        elif idle > 75:
            a = smooth((idle - 75) / 15)
            lids = a * (0.75 + 0.25 * math.sin(now * 2))
            tilt = self.side * 5 * a
            lift = 8 * a
        if override and kind not in ("pat", "drop", "hello"):
            self.expression = None
            wave = tilt = lift = lids = 0
            self.look_x = self.look_y = None
        self.tilt = tilt
        self.lift += (lift - self.lift) * min(1, dt * 15)
        self.lids = lids
        self.wave = wave

    def gaze(self, x, y, tracking):
        if self.look_x is not None:
            return self.look_x, self.look_y
        return (x, y) if tracking else (0, 0)

    def draw(self, canvas, now, scale):
        """Small vector accents on the existing premultiplied RGBA surface."""
        age = now - self.start
        if not self.sleeping and not (self.kind == "pat" and 0 <= age < 1.55):
            return
        import cv2
        import numpy as np

        if self.sleeping:
            for i in range(3):
                phase = ((now / 3.2) + i / 3) % 1
                x = (257 + phase * 25 + math.sin(phase * 6) * 4) * scale
                y = (108 - phase * 62) * scale
                size = (3 + 6 * phase) * scale
                points = np.array(
                    [(x - size, y - size), (x + size, y - size), (x - size, y + size), (x + size, y + size)],
                    np.int32,
                )
                for width, color in ((4, (255, 255, 255, 255)), (2, (103, 105, 193, 255))):
                    cv2.polylines(canvas, [points], False, color, max(1, round(width * scale)), cv2.LINE_AA)
            return
        for direction, delay in ((-1, 0), (1, 0.2), (-1, 0.43)):
            t = (age - delay) / 1.1
            if not 0 < t < 1:
                continue
            radius = (8 + 2 * direction) * min(1, 5 * t, 4 * (1 - t)) * scale
            if radius < 1:
                continue
            x = (184 + direction * (75 + 12 * math.sin(t * 3.14))) * scale
            y = (111 - 58 * t + delay * 12) * scale
            heart = np.array(
                [
                    [0, 1],
                    [-0.95, 0],
                    [-1, -0.48],
                    [-0.7, -0.82],
                    [-0.34, -0.82],
                    [0, -0.5],
                    [0.34, -0.82],
                    [0.7, -0.82],
                    [1, -0.48],
                    [0.95, 0],
                ]
            )
            pts = (heart * radius + [x, y]).round().astype(np.int32)
            cv2.polylines(canvas, [pts], True, (255, 255, 255, 255), max(2, round(3 * scale)), cv2.LINE_AA)
            cv2.fillPoly(canvas, [pts], (255, 101, 151, 255), cv2.LINE_AA)
