# -*- coding: utf-8 -*-
"""Qianxiao desktop rig. All anchors are measured in a 360-unit square."""

import json
import math
import os
import random
import time

import cv2
import numpy as np
from PIL import Image, ImageDraw

# A few hundred pixels per side. Thread dispatch costs more than the small warps.
cv2.setNumThreads(1)

RIG_N = 360  # Master Live2D rig resolution

# ---------------------------------------------------------------------------
OUTFIT_SKINS = {
    "pink_coat": {
        "name":         "🎀 粉绒蝴蝶结大衣 & 贝雷帽（经典）",
        "pack":         "pink_coat",
        "particle_col": (255, 196, 222),
    },
    "xmas_snow": {
        "name":         "🎄 圣诞雪晶礼裙 & 蝴蝶结铃铛",
        "pack":         "xmas_snow",
        "particle_col": (255, 224, 152),
    },
    "berry_maid": {
        "name":         "🍓 莓果蕾丝女仆装 & 蕾丝发箍",
        "pack":         "berry_maid",
        "particle_col": (255, 182, 214),
    },
}

OUTFIT_LEGACY_ALIAS = {}


def to_premul_u8(rgba: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(rgba, cv2.COLOR_RGBA2mRGBA)


def from_premul_u8(pm: np.ndarray) -> np.ndarray:
    out = np.zeros_like(pm)
    a = pm[:, :, 3]
    v = a > 2
    af = a[v].astype(np.float32)[:, None] / 255.0
    out[v, :3] = np.clip(np.round(pm[v, :3].astype(np.float32) / af), 0, 255).astype(np.uint8)
    out[v, 3] = a[v]
    return out


def premul_over_u8(dst_pm: np.ndarray, src_pm: np.ndarray):
    """Composite premultiplied RGBA in place, including the destination alpha."""
    if not src_pm.size:
        return
    alpha = cv2.extractChannel(src_pm, 3)
    x, y, w, h = cv2.boundingRect(alpha)
    if not w:
        return
    dst = dst_pm[y:y+h, x:x+w]
    inv = cv2.bitwise_not(alpha[y:y+h, x:x+w])
    cv2.multiply(dst, cv2.merge([inv] * 4), dst=dst, scale=1.0 / 255)
    cv2.add(dst, src_pm[y:y+h, x:x+w], dst=dst)


def warp_affine_pm(pm_u8: np.ndarray, M: np.ndarray, dsize) -> np.ndarray:
    return cv2.warpAffine(pm_u8, M, dsize, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


def warp_limb_to_target_pm(
    arm_pm: np.ndarray,
    shoulder_src: tuple,
    hand_src: tuple,
    shoulder_dst: tuple,
    target_dst: tuple,
    dsize: tuple,
    min_stretch: float = 0.72,
    max_stretch: float = 1.56,
) -> np.ndarray:
    """
    True Live2D 2-Point Shoulder-to-Target Limb Deformer on a REAL artist-drawn sleeve + 5-fingered hand!
    - Locks shoulder_src -> shoulder_dst (zero armpit tear!)
    - Rotates cleanly around shoulder to aim directly at target_dst (exact pressed keycap OR gliding wireless mouse!)
    - Scales along arm length axis by s_len while preserving sleeve width (volume-preserving s_wid = s_len^-0.22)!
    """
    v0x = hand_src[0] - shoulder_src[0]
    v0y = hand_src[1] - shoulder_src[1]
    L0 = math.hypot(v0x, v0y)
    if L0 < 2.0:
        return arm_pm.copy()
    th0 = math.atan2(v0y, v0x)

    v1x = target_dst[0] - shoulder_dst[0]
    v1y = target_dst[1] - shoulder_dst[1]
    L1 = math.hypot(v1x, v1y)
    th1 = math.atan2(v1y, v1x)

    s_len = max(min_stretch, min(max_stretch, L1 / L0))
    s_wid = 1.0 / (s_len ** 0.22)

    c0, s0 = math.cos(-th0), math.sin(-th0)
    c1, s1 = math.cos(th1), math.sin(th1)
    # A = R(th1) @ diag(s_len, s_wid) @ R(-th0)
    a00 = c1 * s_len * c0 - s1 * s_wid * s0
    a01 = -c1 * s_len * s0 - s1 * s_wid * c0
    a10 = s1 * s_len * c0 + c1 * s_wid * s0
    a11 = -s1 * s_len * s0 + c1 * s_wid * c0

    tx = shoulder_dst[0] - (a00 * shoulder_src[0] + a01 * shoulder_src[1])
    ty = shoulder_dst[1] - (a10 * shoulder_src[0] + a11 * shoulder_src[1])
    M = np.float32([[a00, a01, tx], [a10, a11, ty]])
    return cv2.warpAffine(arm_pm, M, dsize, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


def warp_hair_wave_pm(pm_u8: np.ndarray, xx: np.ndarray, yy: np.ndarray, sway_px: float, dx: float, dy: float, rot_deg: float, pivot_xy, sc: float) -> np.ndarray:
    """Fast SIMD Live2D curved hair pendulum wave-mesh deformation using pre-allocated grids!"""
    rad = math.radians(-rot_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    px, py = pivot_xy

    rx = xx - (dx + px)
    ry = yy - (dy + py)
    ux = rx * ca + ry * sa + px
    uy = -rx * sa + ry * ca + py

    # Quadratic pendulum bend growing cleanly from crown root (y=50*sc -> 0%) to lower tips (y=270*sc -> 100%)
    bend_t = np.clip((uy - 50.0 * sc) * (1.0 / (220.0 * sc)), 0.0, 1.2)
    wave = sway_px * (bend_t * bend_t)
    bun_t = np.clip((48.0 * sc - uy) * (1.0 / (48.0 * sc)), 0.0, 1.0)
    wave -= (sway_px * 0.45) * (bun_t * bun_t)

    ux -= wave
    return cv2.remap(pm_u8, ux, uy,
                     interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


# ---------------------------------------------------------------------------
# 2nd-Order Live2D Physics Controller (60 FPS Smooth Springs & Pendulums!)
# ---------------------------------------------------------------------------
class Live2DPhysics:
    def __init__(self):
        # Head 2.5D pose parameters (-1..+1 normalized)
        self.head_x = 0.0
        self.head_vx = 0.0
        self.head_y = 0.0
        self.head_vy = 0.0
        self.head_z = 0.0
        self.head_vz = 0.0

        # Smooth eye tracking (-1..+1)
        self.eye_x = 0.0
        self.eye_y = 0.0

        # Continuous smooth eyelids (0.0=closed .. 1.0=open)
        self.motion = None
        self.eye_open_L = 1.0
        self.eye_open_R = 1.0
        self.next_blink_t = time.perf_counter() + 2.6
        self.blink_phase = -1.0  # >=0 while blinking (0..0.18s)
        self.double_blink = False

        # Braid motion
        self.hair_sway = 0.0
        self.hair_v = 0.0

        # Smooth elastic bounce & cheek blush & mouth openness
        self.bounce_y = 0.0
        self.bounce_vy = 0.0
        self.blush = 0.15
        self.mouth_open = 0.0
        self.glow_energy = 0.0

        # Gentle floating ambient snow/petal particles [(x, y, vx, vy, size, phase)]
        self.particles = [
            [random.uniform(35, 325), random.uniform(55, 220), random.uniform(-6, 6), random.uniform(-14, -6), random.uniform(1.6, 3.0), random.uniform(0, 6.28)]
            for _ in range(9)
        ]

    def impulse_tap(self, strength: float = 1.0, side: str = "L"):
        """Apply bounce and braid motion on a key press or click."""
        self.bounce_vy += 46.0 * strength
        dir_x = -1.0 if side == "L" else (1.0 if side == "R" else random.choice([-1.0, 1.0]))
        self.hair_v += dir_x * 26.0 * strength
        self.glow_energy = min(1.0, self.glow_energy + 0.45 * strength)

    def step(self, dt: float, now: float, look_tx: float, look_ty: float, target_wink: bool, target_blush: float, talking: bool, excited: bool):
        dt = min(0.04, max(0.002, dt))
        prev_hx = self.head_x

        # 1. Head 2.5D spring tracking toward desktop cursor (-1..+1)
        # Gentle natural idle micro-sway layered on top of cursor look!
        idle_x = math.sin(now * 0.72) * 0.08
        idle_y = math.sin(now * 1.15) * 0.06
        tx = max(-1.0, min(1.0, look_tx + idle_x))
        ty = max(-1.0, min(1.0, look_ty + idle_y))
        tz = tx * 4.4 + math.sin(now * 0.95) * 1.1  # subtle cute tilt in degrees!
        if self.motion:
            tz += self.motion.tilt

        k_h, d_h = 68.0, 12.5
        self.head_vx += ((tx - self.head_x) * k_h - self.head_vx * d_h) * dt
        self.head_x += self.head_vx * dt
        self.head_vy += ((ty - self.head_y) * k_h - self.head_vy * d_h) * dt
        self.head_y += self.head_vy * dt
        self.head_vz += ((tz - self.head_z) * 52.0 - self.head_vz * 11.0) * dt
        self.head_z += self.head_vz * dt

        # 2. Snappier smooth eyeball tracking (eyes always lead the head in real Live2D!)
        eye_lerp = min(1.0, dt * 16.0)
        self.eye_x += (tx - self.eye_x) * eye_lerp
        self.eye_y += (ty - self.eye_y) * eye_lerp

        # 3. Continuous smooth eyelid blink & wink!
        if self.blink_phase < 0.0 and now >= self.next_blink_t and not target_wink:
            self.blink_phase = 0.0
            self.double_blink = (random.random() < 0.22)
        blink_val = 1.0
        if self.blink_phase >= 0.0:
            self.blink_phase += dt
            dur = 0.16
            if self.blink_phase < dur:
                # Smooth cosine close & open (0.0 at midpoint -> silky natural blink!)
                u = self.blink_phase / dur
                blink_val = 0.5 + 0.5 * math.cos(u * 2.0 * math.pi)
            elif self.double_blink and self.blink_phase < dur * 2.2:
                u2 = max(0.0, (self.blink_phase - dur * 1.15) / dur)
                blink_val = 0.5 + 0.5 * math.cos(min(1.0, u2) * 2.0 * math.pi)
            else:
                self.blink_phase = -1.0
                self.next_blink_t = now + random.uniform(2.8, 5.4)

        if self.motion:
            blink_val *= 1.0 - self.motion.lids
        tgt_L = blink_val
        tgt_R = 0.0 if target_wink else blink_val
        el = min(1.0, dt * 24.0)
        self.eye_open_L += (tgt_L - self.eye_open_L) * el
        self.eye_open_R += (tgt_R - self.eye_open_R) * el

        # 4. Secondary Pendulums (Back Hair, Front Bangs, Dangling Crystal!) excited by head velocity & breathing!
        dhx = (self.head_x - prev_hx) / dt

        # Back hair pendulum (soft, flowing, longer period)
        hair_acc = -48.0 * self.hair_sway - 5.2 * self.hair_v - dhx * 18.0 + math.sin(now * 1.8) * 14.0
        self.hair_v += hair_acc * dt
        self.hair_sway = max(-9.0, min(9.0, self.hair_sway + self.hair_v * dt))

        # 5. Elastic vertical tap/slam bounce
        b_acc = -240.0 * self.bounce_y - 19.0 * self.bounce_vy
        self.bounce_vy += b_acc * dt
        self.bounce_y = max(-3.0, min(9.0, self.bounce_y + self.bounce_vy * dt))

        # 6. Smooth cheek blush, bounce glow & lip-sync mouth openness
        self.blush += (target_blush - self.blush) * min(1.0, dt * 6.0)
        self.glow_energy = max(0.0, self.glow_energy - dt * 2.2)
        if talking:
            # Natural multi-harmonic speech lip-sync!
            tgt_m = 0.25 + 0.65 * abs(math.sin(now * 13.5) * math.cos(now * 5.2))
        elif excited:
            tgt_m = 0.65
        else:
            tgt_m = 0.0
        self.mouth_open += (tgt_m - self.mouth_open) * min(1.0, dt * 18.0)

        # 7. Ambient gentle floating snow/petal particles
        for p in self.particles:
            p[0] += (p[2] + math.sin(now * 1.4 + p[5]) * 5.0) * dt
            p[1] += p[3] * dt
            if p[1] < 46.0:
                p[1] = random.uniform(210.0, 232.0)
                p[0] = random.uniform(42.0, 318.0)
            if p[0] < 24.0:
                p[0] = 336.0
            elif p[0] > 336.0:
                p[0] = 24.0


# ---------------------------------------------------------------------------
# Live2D Character Rig Renderer (Operates at work_n=252 -> ~2.5ms/frame!)
# ---------------------------------------------------------------------------
class Live2DCharacterRig:
    def __init__(self, assets_dir: str, outfit_id: str = "pink_coat"):
        self.assets_dir = assets_dir
        self.l2d_dir = os.path.join(assets_dir, "live2d")
        self.outfits_dir = os.path.join(assets_dir, "outfits")
        outfit_id = OUTFIT_LEGACY_ALIAS.get(outfit_id, outfit_id)
        self.outfit_id = outfit_id if outfit_id in OUTFIT_SKINS else "pink_coat"
        self.phys = Live2DPhysics()

        with open(os.path.join(self.l2d_dir, "rig_meta.json"), "r", encoding="utf-8") as f:
            self.meta = json.load(f)

        self.skin_col = tuple(int(c) for c in self.meta["skin_col"])
        self.eye_L = tuple(self.meta["eye_L"])
        self.eye_R = tuple(self.meta["eye_R"])
        self.neck_pivot = tuple(self.meta["neck_pivot"])

        # Load master 360x360 Live2D head parts
        def _load(fn):
            return np.array(Image.open(os.path.join(self.l2d_dir, fn)).convert("RGBA"))

        self.raw_back_hair = _load("back_hair.webp")
        self.raw_head_base = _load("head_base.webp")
        self.raw_sclera_L = _load("sclera_L.webp")[:, :, 3] > 80
        self.raw_sclera_R = _load("sclera_R.webp")[:, :, 3] > 80
        self.raw_iris_L = _load("iris_L.webp")
        self.raw_iris_R = _load("iris_R.webp")
        self._outfit_cache = {}
        self._ensure_outfit(self.outfit_id)
        self.set_work_size(252)

    def _ensure_outfit(self, oid: str):
        if oid in self._outfit_cache:
            return
        folder = os.path.join(self.outfits_dir, OUTFIT_SKINS[oid]["pack"])

        def layer(name, default=None):
            path = os.path.join(folder, name + ".webp")
            if default is not None and not os.path.isfile(path):
                return default
            with Image.open(path) as image:
                return np.array(image.convert("RGBA"))

        arms = {key: layer(key) for key in (
            f"arm_{side}_{mode}" for side in ("L", "R") for mode in ("down", "up", "slam")
        )}
        with open(os.path.join(folder, "anchors.json"), encoding="utf-8") as file:
            anchors = json.load(file)
        self._outfit_cache[oid] = (layer("torso_armless"), arms,
                                   layer("back_hair", self.raw_back_hair),
                                   layer("head_base", self.raw_head_base), anchors)

    def set_outfit(self, oid: str):
        oid = OUTFIT_LEGACY_ALIAS.get(oid, oid)
        if oid in OUTFIT_SKINS and oid != self.outfit_id:
            self.outfit_id = oid
            self._ensure_outfit(oid)
            self._rebuild_scaled()

    def set_work_size(self, n: int):
        n = max(120, int(round(n)))
        if getattr(self, "work_size", None) != n:
            self.work_size = n
            self._rebuild_scaled()

    def _scale_rgba(self, arr: np.ndarray, n: int) -> np.ndarray:
        if arr.shape[0] == n and arr.shape[1] == n:
            return arr.copy()
        f = arr.astype(np.float32)
        a = f[:, :, 3:4] / 255.0
        pm = np.concatenate([f[:, :, :3] * a, f[:, :, 3:4]], axis=-1)
        res = cv2.resize(pm, (n, n), interpolation=cv2.INTER_AREA if n < arr.shape[0] else cv2.INTER_CUBIC)
        ra = res[:, :, 3:4] / 255.0
        rgb = np.zeros_like(res[:, :, :3])
        v = ra[:, :, 0] > (2.0 / 255.0)
        rgb[v] = np.clip(res[:, :, :3][v] / ra[v], 0, 255)
        oa = res[:, :, 3]
        oa[~v] = 0.0
        return np.concatenate([np.round(rgb).astype(np.uint8), np.round(oa[:, :, None]).astype(np.uint8)], axis=-1)

    def _rebuild_scaled(self):
        n = self.work_size
        self._rest_face = None
        self.sc = n / float(RIG_N)
        torso_o, arms_o, bh, head, anchors_o = self._outfit_cache[self.outfit_id]
        self.cur_limb_anchors = anchors_o

        # Pre-allocate grid & premultiplied uint8 caches for blazing 60fps!
        yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
        # Broadcast two coordinate vectors instead of transforming two dense grids.
        self._grid_xx = xx[:1, :].copy()
        self._grid_yy = yy[:, :1].copy()
        self._glow_ramp = np.clip((np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None] - 0.32) / 0.55, 0.0, 1.0)

        self.s_back_hair_pm = to_premul_u8(self._scale_rgba(bh, n))
        self.s_head_base_pm = to_premul_u8(self._scale_rgba(head, n))
        self.s_iris_L_pm = to_premul_u8(self._scale_rgba(self.raw_iris_L, n))
        self.s_iris_R_pm = to_premul_u8(self._scale_rgba(self.raw_iris_R, n))
        self.s_sclera_L = cv2.resize(self.raw_sclera_L.astype(np.uint8) * 255, (n, n), interpolation=cv2.INTER_LINEAR) > 100
        self.s_sclera_R = cv2.resize(self.raw_sclera_R.astype(np.uint8) * 255, (n, n), interpolation=cv2.INTER_LINEAR) > 100
        # Tight face ROI bounds (covers both eyes + cheeks + mouth -> 9x faster 60fps eye/lid/mouth rendering!)
        self._fx0 = max(0, int(math.floor(110.0 * self.sc)))
        self._fy0 = max(0, int(math.floor(124.0 * self.sc)))
        self._fx1 = min(n, int(math.ceil(250.0 * self.sc)))
        self._fy1 = min(n, int(math.ceil(200.0 * self.sc)))
        self._iris_L_roi = self.s_iris_L_pm[self._fy0:self._fy1, self._fx0:self._fx1].copy()
        self._iris_R_roi = self.s_iris_R_pm[self._fy0:self._fy1, self._fx0:self._fx1].copy()
        self._sclera_L_roi = self.s_sclera_L[self._fy0:self._fy1, self._fx0:self._fx1].copy()
        self._sclera_R_roi = self.s_sclera_R[self._fy0:self._fy1, self._fx0:self._fx1].copy()
        # Modular armless torso (trimmed smoothly below desk surface) + 6 scaled premul independent real-art arms!
        rx = xx / self.sc
        ry = yy / self.sc
        desk_cut = 266.0 + (rx - 60.0) * 0.055
        sc_torso = self._scale_rgba(torso_o, n)
        self.s_full_torso_pm = to_premul_u8(sc_torso)
        sc_torso[ry > desk_cut + 22.0] = 0
        self.s_torso_armless_pm = to_premul_u8(sc_torso)
        self.s_arms_pm = {ak: to_premul_u8(self._scale_rgba(a_arr, n)) for ak, a_arr in arms_o.items()}

    def _draw_live_eyes_mouth_blush_pm(self, head_pm: np.ndarray, mood_expr: str) -> np.ndarray:
        """Ultra-fast ROI-cropped Live2D eyes, smooth 0..1 eyelids, blush & lip-sync mouth (~1.2ms!)"""
        sc = self.sc
        out = head_pm.copy()

        fx0, fy0, fx1, fy1 = self._fx0, self._fy0, self._fx1, self._fy1
        rw, rh = fx1 - fx0, fy1 - fy0
        face_sub = out[fy0:fy1, fx0:fx1]

        # 1. Float Left & Right jewel icy-blue irises inside tight face ROI (9x faster SIMD!)
        ix_shift = self.phys.eye_x * 4.4 * sc
        iy_shift = self.phys.eye_y * 2.4 * sc
        M_iris = np.float32([[1.0, 0.0, ix_shift], [0.0, 1.0, iy_shift]])

        for iris_roi, sclera_roi in ((self._iris_L_roi, self._sclera_L_roi), (self._iris_R_roi, self._sclera_R_roi)):
            moved = warp_affine_pm(iris_roi, M_iris, (rw, rh))
            moved[~sclera_roi] = 0
            premul_over_u8(face_sub, moved)

        # Cache only the neutral overlay. The irises above still follow the
        # pointer, and blinking, speech and expressions still render every frame.
        phys = self.phys
        resting = (mood_expr == "calm" and min(phys.eye_open_L, phys.eye_open_R) >= 0.98
                   and phys.mouth_open <= 0.22)
        blush = round(min(1.0, (phys.blush - 0.15) * 1.1) * 92) if phys.blush > 0.18 else 0
        if resting and self._rest_face is not None and self._rest_face[0] == blush:
            premul_over_u8(face_sub, self._rest_face[1])
            return out

        # 2. Continuous 60fps Eyelids, Blush & Dynamic Mouth strictly inside tight (rw x rh) face ROI!
        sc *= 3
        fx0 *= 3
        fy0 *= 3
        ov = Image.new("RGBA", (rw*3, rh*3), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        ink = (78, 40, 65, 255)
        skin_lid = (self.skin_col[0], self.skin_col[1], self.skin_col[2], 255)

        for (ex, ey), open_v, side_s in ((self.eye_L, self.phys.eye_open_L, -1), (self.eye_R, self.phys.eye_open_R, 1)):
            if mood_expr in ("smash", "flustered"):
                open_v = 0.0
            if open_v < 0.98:
                ecx, ecy = ex * sc - fx0, ey * sc - fy0

                close_t = 1.0 - max(0.0, min(1.0, open_v))
                lid_y = ecy + (-11.5 + close_t * 16.5) * sc
                # Trace the tapered outer lashes and avoid painting across the fringe.
                lid = [(-14,-6),(-8,-14),(5,-17),(15,-16),(25,-11),(20,0),
                       (15,8),(7,12),(-6,12),(-13,6)]
                cut = (lid_y-ecy)/sc + 10*close_t
                d.polygon([(ecx+x*side_s*sc,ecy+min(y,cut)*sc) for x,y in lid],fill=skin_lid)
                curve_dir = -1.0 if (mood_expr in ("wink", "happy") and open_v < 0.35) else 1.0
                pts = []
                for k in range(9):
                    u = (k / 8.0) * 2.0 - 1.0
                    lx = ecx + u * (14.0 * sc)
                    arch = (1.0 - u * u) * (3.6 * sc * close_t) * curve_dir
                    pts.append((lx, lid_y + arch))
                d.line(pts, fill=ink, width=max(2, int(round(3.2 * sc))), joint="curve")
                ox_end = ecx + side_s * (17.5 * sc)
                oy_end = lid_y - 1.8 * sc
                d.line([pts[0 if side_s < 0 else -1], (ox_end, oy_end)], fill=ink, width=max(2, int(round(2.4 * sc))))

        if blush:
            for bx_raw in (134.0, 226.0):
                bcx, bcy = bx_raw * sc - fx0, 169.0 * sc - fy0
                rx, ry = 13.5 * sc, 6.2 * sc
                d.ellipse([bcx - rx, bcy - ry, bcx + rx, bcy + ry], fill=(255, 134, 152, blush))

        mcx, mcy = 180.0 * sc - fx0, 181.5 * sc - fy0
        m_open = self.phys.mouth_open
        if mood_expr in ("happy", "wink", "smash") or m_open > 0.22:
            mw = (7.2 + 1.8 * m_open) * sc
            mh = (4.5 + 5.2 * max(m_open, 0.35 if mood_expr in ("happy", "wink") else 0.0)) * sc
            d.chord([mcx - mw, mcy - mh * 0.55, mcx + mw, mcy + mh * 1.05], start=0, end=180, fill=(214, 108, 120, 255))
            d.chord([mcx - mw * 0.72, mcy + mh * 0.12, mcx + mw * 0.72, mcy + mh * 0.98], start=0, end=180, fill=(248, 162, 168, 255))
            d.arc([mcx - mw, mcy - mh * 0.55, mcx + mw, mcy + mh * 1.05], start=0, end=180, fill=ink, width=max(1, int(round(1.9 * sc))))
            d.line([(mcx - mw, mcy + mh * 0.22), (mcx + mw, mcy + mh * 0.22)], fill=ink, width=max(1, int(round(1.8 * sc))))
        elif mood_expr == "focus":
            mw = 4.6 * sc
            d.line([(mcx - mw, mcy + 1.5 * sc), (mcx + mw, mcy + 1.5 * sc)], fill=ink, width=max(1, int(round(1.8 * sc))))
        else:
            mw = 5.2 * sc
            d.arc([mcx - mw, mcy - 1.5 * sc, mcx + mw, mcy + 5.5 * sc], start=20, end=160, fill=ink, width=max(1, int(round(1.8 * sc))))

        ov_pm = to_premul_u8(np.array(ov.resize((rw,rh), Image.Resampling.LANCZOS)))
        if resting:
            self._rest_face = (blush, ov_pm)
        premul_over_u8(face_sub, ov_pm)
        return out

    def render_modular_layers_pm(
        self,
        left_mode: str,
        right_mode: str,
        left_target_rig: tuple,
        right_target_rig: tuple,
        mood_expr: str,
        now: float,
        glow_rgb=(124, 218, 255),
        torso_lean_x: float = 0.0,
    ):
        """Return the back layer, arms over the keyboard, and head with waving hand."""
        n = self.work_size
        sc = self.sc
        p = self.phys

        breath = math.sin(now * 1.95)
        breath_y = -1.4 * breath * sc
        tap_y = (p.bounce_y + (p.motion.lift if p.motion else 0.0)) * sc
        lean_px = max(-9.5, min(9.5, torso_lean_x)) * sc

        # ------------------------------------------------------------------
        # LAYER 1 (BEHIND DESK): Back Hair (Wave-Mesh) + Armless Torso (Breathing + Lean)
        # ------------------------------------------------------------------
        bh_dx = (-p.head_x * 4.2) * sc + lean_px * 0.55
        bh_dy = (-p.head_y * 2.2) * sc + breath_y * 0.7 + tap_y * 0.8
        bh_rot = p.head_z * 0.42
        behind_pm = warp_hair_wave_pm(
            self.s_back_hair_pm, self._grid_xx, self._grid_yy,
            sway_px=p.hair_sway * sc, dx=bh_dx, dy=bh_dy, rot_deg=bh_rot,
            pivot_xy=(self.neck_pivot[0] * sc, self.neck_pivot[1] * sc), sc=sc,
        )

        b_sx = 1.0 + 0.007 * breath
        b_sy = 1.0 + 0.015 * breath
        tx_b = p.head_x * 1.1 * sc + lean_px
        wp_x, wp_y = 180.0 * sc, 276.0 * sc
        M_torso = np.float32([
            [b_sx, 0.0, wp_x * (1.0 - b_sx) + tx_b],
            [0.0, b_sy, wp_y * (1.0 - b_sy) + tap_y],
        ])
        premul_over_u8(behind_pm, warp_affine_pm(self.s_torso_armless_pm, M_torso, (n, n)))

        # Compute exact live deformed shoulder anchors from M_torso so sleeves stay 100% locked to active outfit!
        anc = self.cur_limb_anchors
        sL_raw = anc["shoulder_L"]
        sR_raw = anc["shoulder_R"]
        sL_src = (sL_raw[0] * sc, sL_raw[1] * sc)
        sR_src = (sR_raw[0] * sc, sR_raw[1] * sc)
        sL_dst = (M_torso[0, 0] * sL_src[0] + M_torso[0, 2], M_torso[1, 1] * sL_src[1] + M_torso[1, 2])
        sR_dst = (M_torso[0, 0] * sR_src[0] + M_torso[0, 2], M_torso[1, 1] * sR_src[1] + M_torso[1, 2])

        # ------------------------------------------------------------------
        # LAYER 2 (OVER DESK / KEYBOARD / MOUSE): Independent Real-Art Arms Aimed at Exact Targets!
        # ------------------------------------------------------------------
        arms_pm = np.zeros((n, n, 4), dtype=np.uint8)

        def _render_arm(side: str, mode: str, s_src: tuple, s_dst: tuple, tgt_rig: tuple):
            ak = f"arm_{side}_{mode}"
            arm_src_pm = self.s_arms_pm[ak]
            if mode == "up":
                w_deg = (23 if side == 'L' else -23) + math.sin(now * 2.6 + (0.0 if side == "L" else 1.4)) * 3.8
                if side == "L" and p.motion:
                    w_deg += p.motion.wave
                M_up = cv2.getRotationMatrix2D(s_src, w_deg, 1.0)
                M_up[0, 2] += (s_dst[0] - s_src[0])
                M_up[1, 2] += (s_dst[1] - s_src[1])
                return warp_affine_pm(arm_src_pm, M_up, (n, n))
            else:
                h_raw = anc[f"hand_{side}_{mode}"]
                h_src = (h_raw[0] * sc, h_raw[1] * sc)
                t_dst = (tgt_rig[0] * sc, tgt_rig[1] * sc)
                dx_reach = t_dst[0] - s_dst[0]
                sh_nudge = max(-5.5 * sc, min(5.5 * sc, dx_reach * 0.05))
                s_eff = (s_dst[0] + sh_nudge, s_dst[1] + abs(sh_nudge) * 0.16)
                return warp_limb_to_target_pm(
                    arm_src_pm, s_src, h_src, s_eff, t_dst, (n, n),
                    min_stretch=0.70, max_stretch=(1.32 if mode == "slam" else 1.48),
                )

        raised = []
        for side, mode, src, dst, target in (
            ("L", left_mode, sL_src, sL_dst, left_target_rig),
            ("R", right_mode, sR_src, sR_dst, right_target_rig),
        ):
            arm = _render_arm(side, mode, src, dst, target)
            if mode == "up":
                raised.append(arm)
            else:
                premul_over_u8(arms_pm, arm)

        # ------------------------------------------------------------------
        # LAYER 3 (OVER SHOULDERS): Head, eyes, and outfit-specific hat
        # ------------------------------------------------------------------
        head_pm = np.zeros((n, n, 4), dtype=np.uint8)
        head_live_pm = self._draw_live_eyes_mouth_blush_pm(self.s_head_base_pm, mood_expr)
        nx_p, ny_p = self.neck_pivot[0] * sc, self.neck_pivot[1] * sc
        h_dx = p.head_x * 2.4 * sc + lean_px * 0.85
        h_dy = p.head_y * 2.0 * sc + breath_y + tap_y
        M_head = cv2.getRotationMatrix2D((nx_p, ny_p), -p.head_z, 1.0)
        M_head[0, 2] += h_dx
        M_head[1, 2] += h_dy
        premul_over_u8(head_pm, warp_affine_pm(head_live_pm, M_head, (n, n)))

        # Soft reactive keyboard bounce-glow on lower chin/cheeks/bangs!
        if p.glow_energy > 0.04:
            gw = self._glow_ramp * (0.14 * p.glow_energy)
            a_f = head_pm[:, :, 3:4].astype(np.float32) * (1.0 / 255.0)
            g_add = np.array(glow_rgb, dtype=np.float32)[None, None, :] * (gw[:, :, None] * a_f)
            head_pm[:, :, :3] = np.clip(head_pm[:, :, :3].astype(np.float32) + g_add, 0, 255).astype(np.uint8)

        for arm in raised:
            premul_over_u8(head_pm, arm)
        return behind_pm, arms_pm, head_pm
