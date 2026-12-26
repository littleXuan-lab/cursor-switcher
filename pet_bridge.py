"""
桌面宠物 · Win32 控制桥接模块
- 启动 / 唤起 / 关闭内置 desktop_pet/desktop_pet.pyw
- 通过 WM_COMMAND / WM_WAKEUP 实时切换服装、桌台皮肤、形态、缩放与互动动作
- 提供「鼠标样式 + 桌宠服装 + 桌台皮肤」一键套装联动配置
"""

from __future__ import annotations

import ctypes
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

PET_DIR = Path(__file__).resolve().parent / "desktop_pet"
PET_SCRIPT = PET_DIR / "desktop_pet.pyw"
PET_CONFIG = PET_DIR / "config.json"
QIANXIAO_DIR = PET_DIR.parent / "qianxiao_pet"
QIANXIAO_SCRIPT = QIANXIAO_DIR / "qianxiao_desktop_pet.pyw"
QIANXIAO_OUTFITS = [
    ("pink_coat", "粉绒大衣", 2041, "#be185d"),
    ("xmas_snow", "圣诞雪晶", 2042, "#be123c"),
    ("berry_maid", "莓果女仆", 2043, "#9333ea"),
]
QIANXIAO_SAKURA = 2031

WND_CLASS = "CursorSwitcherDesktopPetWndClass"
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
WM_USER = 0x0400
WM_WAKEUP = WM_USER + 21
WM_PING_BUNDLED = WM_USER + 22
BUNDLED_PING_MAGIC = 0x5158

# 与 desktop_pet/desktop_pet.pyw 保持一致的命令 ID
IDM_STATE_IDLE = 1001
IDM_STATE_WAVE = 1002
IDM_STATE_JUMP = 1003
IDM_STATE_FAILED = 1004
IDM_STATE_WORK = 1005
IDM_STATE_REVIEW = 1006
IDM_STATE_WAIT = 1007
IDM_PATROL_NOW = 1008

IDM_TOGGLE_PATROL = 2001
IDM_TOGGLE_EYE = 2002
IDM_TOGGLE_TOPMOST = 2003
IDM_TOGGLE_BUBBLE = 2004
IDM_TOGGLE_KEYMAP = 2006
IDM_TOGGLE_BONGO_LOCK = 2007
IDM_TOGGLE_KEYDECK = 2008
IDM_RESET_HITS = 2009

IDM_MODE_FREE = 2011
IDM_MODE_WINDOW = 2012
IDM_MODE_TASKBAR = 2013
IDM_VIEW_BONGO_DESK = 2021
IDM_VIEW_FULL_PET = 2022

IDM_SKIN_ICE = 2031
IDM_SKIN_MIDNIGHT = 2032
IDM_SKIN_SAKURA = 2033
IDM_SKIN_MATCHA = 2034
IDM_SKIN_CAFE = 2035

IDM_OUTFIT_CHUXUE = 2041
IDM_OUTFIT_QINGWAN = 2042
IDM_OUTFIT_MAID = 2043
IDM_OUTFIT_SAKURA_MAID = 2044
IDM_OUTFIT_ZHUDENG = 2045
IDM_OUTFIT_URBAN = 2046
IDM_OUTFIT_CYBER = 2047

IDM_SCALE_075 = 3001
IDM_SCALE_100 = 3002
IDM_SCALE_125 = 3003
IDM_SCALE_150 = 3004

IDM_HOME = 4001
IDM_EXIT = 4099

# (id, 中文名, 命令ID, 主题色)
OUTFITS: List[Tuple[str, str, int, str]] = [
    ("chuxue", "🧶 初雪毛衣", IDM_OUTFIT_CHUXUE, "#38bdf8"),
    ("qingwan", "🎀 晴湾水手", IDM_OUTFIT_QINGWAN, "#0ea5e9"),
    ("maid", "🖤 经典女仆", IDM_OUTFIT_MAID, "#334155"),
    ("sakura_maid", "🌸 樱粉女仆", IDM_OUTFIT_SAKURA_MAID, "#ec4899"),
    ("zhudeng", "🏮 朱灯冬袄", IDM_OUTFIT_ZHUDENG, "#dc2626"),
    ("urban", "🧊 冰咖夹克", IDM_OUTFIT_URBAN, "#2563eb"),
    ("cyber", "⚡ 极夜赛博", IDM_OUTFIT_CYBER, "#06b6d4"),
]

DESK_SKINS: List[Tuple[str, str, int, str]] = [
    ("ice", "❄ 冰晶蓝", IDM_SKIN_ICE, "#0284c7"),
    ("midnight", "🌌 极夜霓虹", IDM_SKIN_MIDNIGHT, "#4f46e5"),
    ("sakura", "🌸 樱雪初晴", IDM_SKIN_SAKURA, "#ec4899"),
    ("matcha", "🍵 抹茶拿铁", IDM_SKIN_MATCHA, "#10b981"),
    ("cafe", "☕ 冬日暖咖", IDM_SKIN_CAFE, "#b45309"),
]

# The same skin has different Win32 command IDs in the two pets.
QIANXIAO_SKIN_IDS = {"ice": 2032, "midnight": 2033, "sakura": QIANXIAO_SAKURA, "matcha": 2034, "cafe": 2035}
QIANXIAO_SKINS = [(key, label, QIANXIAO_SKIN_IDS[key], color) for key, label, _, color in DESK_SKINS]

SCALES: List[Tuple[float, str, int]] = [
    (0.75, "75%", IDM_SCALE_075),
    (1.00, "100%", IDM_SCALE_100),
    (1.25, "125%", IDM_SCALE_125),
    (1.50, "150%", IDM_SCALE_150),
]

ACTIONS: List[Tuple[str, int]] = [
    ("👋 招手打招呼", IDM_STATE_WAVE),
    ("✨ 开心蹦跳", IDM_STATE_JUMP),
    ("💻 盯写代码", IDM_STATE_WORK),
    ("🚶 立刻巡逻", IDM_PATROL_NOW),
    ("🏠 回到角落", IDM_HOME),
]

TOGGLES: List[Tuple[str, str, int]] = [
    ("eye_tracking", "眼神追踪", IDM_TOGGLE_EYE),
    ("always_on_top", "置顶显示", IDM_TOGGLE_TOPMOST),
    ("show_bubbles", "台词气泡", IDM_TOGGLE_BUBBLE),
    ("keymap_enabled", "键鼠同步", IDM_TOGGLE_KEYMAP),
    ("show_keydeck", "显示键位板", IDM_TOGGLE_KEYDECK),
    ("bongo_lock", "锁定桌台", IDM_TOGGLE_BONGO_LOCK),
]

# Resolve each preset against its owner's command tables. Identical numeric
# command IDs can mean different outfits and skins in the two processes.
def _combo(pet, outfit_id, skin_id, cursor_id):
    outfits, skins = {
        "qingxue": (OUTFITS, DESK_SKINS),
        "qianxiao": (QIANXIAO_OUTFITS, QIANXIAO_SKINS),
    }[pet]
    _, outfit, outfit_cmd, accent = next(row for row in outfits if row[0] == outfit_id)
    _, skin, skin_cmd, _ = next(row for row in skins if row[0] == skin_id)
    return {
        "pet": pet,
        "name": outfit.split(" ")[-1],
        "skin": skin.split(" ")[-1],
        "accent": accent,
        "cursor_id": cursor_id,
        "outfit_cmd": outfit_cmd,
        "skin_cmd": skin_cmd,
    }


THEME_COMBOS = [
    _combo("qingxue", "chuxue", "ice", "builtin_01_qingxue"),
    _combo("qingxue", "qingwan", "matcha", "builtin_matcha_mint"),
    _combo("qingxue", "maid", "midnight", "builtin_obsidian_gold"),
    _combo("qingxue", "sakura_maid", "sakura", "builtin_sakura_cream"),
    _combo("qingxue", "zhudeng", "cafe", "oss_bibata_amber"),
    _combo("qingxue", "urban", "ice", "builtin_frost_crystal"),
    _combo("qingxue", "cyber", "midnight", "builtin_cyber_neon"),
    _combo("qianxiao", "pink_coat", "sakura", "builtin_02_qianxiao"),
    _combo("qianxiao", "xmas_snow", "cafe", "builtin_frost_crystal"),
    _combo("qianxiao", "berry_maid", "sakura", "builtin_sakura_cream"),
]


user32 = ctypes.windll.user32
user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
user32.FindWindowW.restype = ctypes.c_void_p
user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
user32.PostMessageW.restype = ctypes.c_int
user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
user32.GetWindowThreadProcessId.restype = ctypes.c_uint32
user32.SendMessageTimeoutW.argtypes = [
    ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t,
    ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_size_t),
]
user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t


def qianxiao_view() -> str:
    try:
        cfg = json.loads((QIANXIAO_DIR / "config.json").read_text(encoding="utf-8-sig"))
        if isinstance(cfg, dict) and cfg.get("pet_view") == "full_pet":
            return "full_pet"
    except (OSError, ValueError):
        pass
    return "bongo_desk"


def qianxiao_hwnd() -> Optional[int]:
    return user32.FindWindowW("QianxiaoStandalonePetWndClass", None)


def life_reaction(pet: str, action: str) -> bool:
    """Notify an existing companion without launching it or changing its view."""
    hwnd = {"qingxue": get_pet_hwnd, "qianxiao": qianxiao_hwnd}[pet]()
    command = {"touch": 5001, "start": 5002, "claim": 5003, "eat": 5004, "gift": 5005}[action]
    return bool(hwnd and user32.PostMessageW(hwnd, WM_COMMAND, command, 0))


def control_qianxiao(*commands: int) -> bool:
    """Only address Qianxiao. Her skin command IDs differ from Qingxue's."""
    hwnd = qianxiao_hwnd()
    if not hwnd:
        if commands == (IDM_EXIT,):
            return True
        if not QIANXIAO_SCRIPT.is_file():
            return False
        try:
            proc = subprocess.Popen(
                [_resolve_pythonw(), str(QIANXIAO_SCRIPT)], cwd=QIANXIAO_DIR,
                creationflags=subprocess.CREATE_NO_WINDOW, close_fds=True,
            )
        except OSError:
            return False
        deadline = time.monotonic() + 6
        while not hwnd and time.monotonic() < deadline:
            time.sleep(0.08)
            hwnd = qianxiao_hwnd()
            if proc.poll() is not None and not hwnd:
                return False
        if not hwnd:
            return False
    if not commands:
        return bool(user32.PostMessageW(hwnd, WM_WAKEUP, 0, 0))
    result = ctypes.c_size_t()
    ok = user32.SendMessageTimeoutW(hwnd, WM_PING_BUNDLED, 0, 0, 2, 1500, ctypes.byref(result))
    if not ok or result.value != 0x5151:
        return False
    return all(user32.PostMessageW(hwnd, WM_COMMAND, cmd, 0) for cmd in commands)


def is_bundled_pet_responsive(hwnd: Optional[int] = None) -> bool:
    h = hwnd or get_pet_hwnd()
    if not h:
        return False
    res = ctypes.c_size_t(0)
    ok = user32.SendMessageTimeoutW(h, WM_PING_BUNDLED, 0, 0, 0x0002, 500, ctypes.byref(res))
    return bool(ok) and int(res.value) == BUNDLED_PING_MAGIC


def is_pet_available() -> bool:
    return PET_SCRIPT.is_file() and (PET_DIR / "default.codex-pet").is_file()


def get_pet_hwnd() -> Optional[int]:
    hwnd = user32.FindWindowW(WND_CLASS, None)
    return int(hwnd) if hwnd else None


def is_pet_running() -> bool:
    return get_pet_hwnd() is not None


def _get_pet_pid() -> Optional[int]:
    hwnd = get_pet_hwnd()
    if not hwnd:
        return None
    pid = ctypes.c_uint32(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value) if pid.value else None


def _resolve_pythonw() -> str:
    py_exe = Path(sys.executable)
    if py_exe.name.lower() == "pythonw.exe":
        return str(py_exe)
    cand = py_exe.with_name("pythonw.exe")
    if cand.exists():
        return str(cand)
    found = shutil.which("pythonw")
    return found or sys.executable


def read_pet_config(pet: str = "qingxue") -> Dict[str, object]:
    qianxiao = pet == "qianxiao"
    path = QIANXIAO_DIR / "config.json" if qianxiao else PET_CONFIG
    defaults: Dict[str, object] = {
        "scale": 1.0,
        "pet_view": "bongo_desk",
        "desk_skin": "sakura" if qianxiao else "ice",
        "outfit_id": "pink_coat" if qianxiao else "chuxue",
        "auto_patrol": True,
        "eye_tracking": True,
        "always_on_top": True,
        "show_bubbles": True,
        "keymap_enabled": True,
        "bongo_lock": False,
        "show_keydeck": True,
        "move_mode": "free",
    }
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                defaults.update(data)
        except Exception:
            pass
    return defaults


def start_pet(wait_ready: bool = True, timeout: float = 4.0) -> bool:
    """启动内置桌面宠物；若已在运行则直接唤醒招手。"""
    hwnd = get_pet_hwnd()
    if hwnd:
        user32.PostMessageW(hwnd, WM_WAKEUP, 0, 0)
        return True
    if not is_pet_available():
        return False

    pyw = _resolve_pythonw()
    creationflags = 0x00000008 | 0x08000000  # DETACHED_PROCESS | CREATE_NO_WINDOW
    subprocess.Popen(
        [pyw, str(PET_SCRIPT)],
        cwd=str(PET_DIR),
        creationflags=creationflags,
        close_fds=True,
    )
    if not wait_ready:
        return True

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if get_pet_hwnd():
            return True
        time.sleep(0.1)
    return get_pet_hwnd() is not None


def stop_pet(timeout: float = 2.0) -> bool:
    """优雅关闭当前运行中的桌面宠物。"""
    hwnd = get_pet_hwnd()
    if not hwnd:
        return True
    pid = _get_pet_pid()
    user32.PostMessageW(hwnd, WM_COMMAND, IDM_EXIT, 0)
    user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not get_pet_hwnd():
            return True
        time.sleep(0.08)
    # 若为外部旧版桌宠未响应 WM_COMMAND，则安全结束该进程
    if pid and get_pet_hwnd():
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/F"],
                capture_output=True,
                creationflags=0x08000000,
                timeout=3,
            )
            time.sleep(0.2)
        except Exception:
            pass
    return not is_pet_running()


def wake_pet() -> bool:
    hwnd = get_pet_hwnd()
    if not hwnd:
        return start_pet()
    user32.PostMessageW(hwnd, WM_WAKEUP, 0, 0)
    return True


def send_pet_commands(cmd_ids: List[int], auto_start: bool = True) -> bool:
    """向运行中的桌面宠物发送一个或多个控制命令（若检测到旧版外部进程会自动无缝切换为内置版）。"""
    hwnd = get_pet_hwnd()
    if hwnd and not is_bundled_pet_responsive(hwnd):
        # 外部旧版进程未支持 WM_COMMAND 遥控，平滑切换为内置桌宠实例
        if not restart_with_bundled_pet():
            return False
        hwnd = get_pet_hwnd()
        time.sleep(0.25)
    elif not hwnd:
        if not auto_start:
            return False
        if not start_pet(wait_ready=True, timeout=5.0):
            return False
        hwnd = get_pet_hwnd()
        if not hwnd:
            return False
        time.sleep(0.25)

    for cmd in cmd_ids:
        user32.PostMessageW(hwnd, WM_COMMAND, int(cmd), 0)
    return True


def restart_with_bundled_pet() -> bool:
    """关闭外部旧实例并启动当前内置版桌宠，确保全部联动指令可用。"""
    stop_pet()
    time.sleep(0.15)
    return start_pet(wait_ready=True, timeout=5.0)
