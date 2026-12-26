# -*- coding: utf-8 -*-
"""
千筱 (Qianxiao) · Windows 独立 Live2D 桌面宠物 (BongoCat 65% 客制化键盘 + 实时五指追踪)
- 独立窗口类与单实例锁（可与顾晴雪桌宠同时放在桌面上并排一起敲键盘！）
- 原生 Win32 WS_EX_LAYERED + UpdateLayeredWindow 32-bit 预乘 Alpha 逐像素透明渲染
- Per-Monitor DPI Aware V2 高分屏锐利显示 + 原生系统托盘千筱头像图标
- 60 FPS Live2D 2.5D 转头、双麻花辫物理摇摆、紫红宝石瞳独立追踪、贝雷帽/圣诞蝴蝶结/蕾丝发箍 2.5D 随动
- 65% 67 键精细机械键盘 + 滑动无线鼠标 + 真实手绘五指肩轴一对一精准追踪
"""

import ctypes
from ctypes import wintypes
import json
import math
import os
import random
import sys
import time

import numpy as np
from PIL import Image, ImageFont

# ---------------------------------------------------------------------------
# Win32 Constants & 64-bit Safe Declarations
# ---------------------------------------------------------------------------
LRESULT = ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t
HCURSOR = ctypes.c_void_p
HICON = ctypes.c_void_p
HBRUSH = ctypes.c_void_p
HMENU = ctypes.c_void_p
HBITMAP = ctypes.c_void_p
HDC = ctypes.c_void_p
HWND = ctypes.c_void_p
HINSTANCE = ctypes.c_void_p

WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080

CS_HREDRAW = 0x0002
CS_VREDRAW = 0x0001
CS_DBLCLKS = 0x0008

WM_DESTROY = 0x0002
WM_TIMER = 0x0113
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_CAPTURECHANGED = 0x0215
WM_USER = 0x0400
WM_TRAYICON = WM_USER + 20
WM_WAKEUP = WM_USER + 21
WM_COMMAND = 0x0111
WM_PING_BUNDLED = WM_USER + 22

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
HWND_TOPMOST = ctypes.c_void_p(-1)
HWND_NOTOPMOST = ctypes.c_void_p(-2)

AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
ULW_ALPHA = 0x00000002
DIB_RGB_COLORS = 0
BI_RGB = 0

IDC_ARROW = 32512
SPI_GETWORKAREA = 0x0030
MONITOR_DEFAULTTONEAREST = 2

MF_STRING = 0x0000
MF_SEPARATOR = 0x0800
MF_CHECKED = 0x0008
MF_UNCHECKED = 0x0000
MF_POPUP = 0x0010
TPM_LEFTALIGN = 0x0000
TPM_BOTTOMALIGN = 0x0020
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004

WNDPROC = ctypes.WINFUNCTYPE(LRESULT, HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", HINSTANCE),
        ("hIcon", HICON),
        ("hCursor", HCURSOR),
        ("hbrBackground", HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", HICON),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", HBITMAP),
        ("hbmColor", HBITMAP),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
    ]


user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32
shell32 = ctypes.windll.shell32

kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = HINSTANCE
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = ctypes.c_void_p
kernel32.GetLastError.argtypes = []
kernel32.GetLastError.restype = wintypes.DWORD

user32.DefWindowProcW.argtypes = [HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    HWND, HMENU, HINSTANCE, ctypes.c_void_p,
]
user32.CreateWindowExW.restype = HWND
user32.DestroyWindow.argtypes = [HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = HWND
user32.PostMessageW.argtypes = [HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.PostQuitMessage.restype = None
user32.LoadCursorW.argtypes = [HINSTANCE, ctypes.c_void_p]
user32.LoadCursorW.restype = HCURSOR
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.SetTimer.argtypes = [HWND, ULONG_PTR, wintypes.UINT, ctypes.c_void_p]
user32.SetTimer.restype = ULONG_PTR
user32.KillTimer.argtypes = [HWND, ULONG_PTR]
user32.KillTimer.restype = wintypes.BOOL
user32.GetDC.argtypes = [HWND]
user32.GetDC.restype = HDC
user32.ReleaseDC.argtypes = [HWND, HDC]
user32.ReleaseDC.restype = ctypes.c_int
user32.UpdateLayeredWindow.argtypes = [
    HWND, HDC, ctypes.POINTER(POINT), ctypes.POINTER(SIZE),
    HDC, ctypes.POINTER(POINT), wintypes.COLORREF,
    ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
]
user32.UpdateLayeredWindow.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [HWND, HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SetWindowPos.restype = wintypes.BOOL
user32.SetCapture.argtypes = [HWND]
user32.SetCapture.restype = HWND
user32.ReleaseCapture.argtypes = []
user32.ReleaseCapture.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
user32.SystemParametersInfoW.restype = wintypes.BOOL
user32.MonitorFromPoint.argtypes = [POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = ctypes.c_void_p
user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]
user32.GetMonitorInfoW.restype = wintypes.BOOL
user32.CreatePopupMenu.argtypes = []
user32.CreatePopupMenu.restype = HMENU
user32.AppendMenuW.argtypes = [HMENU, wintypes.UINT, ULONG_PTR, wintypes.LPCWSTR]
user32.AppendMenuW.restype = wintypes.BOOL
user32.TrackPopupMenu.argtypes = [HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, HWND, ctypes.c_void_p]
user32.TrackPopupMenu.restype = wintypes.BOOL
user32.DestroyMenu.argtypes = [HMENU]
user32.DestroyMenu.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.CreateIconIndirect.argtypes = [ctypes.POINTER(ICONINFO)]
user32.CreateIconIndirect.restype = HICON
user32.DestroyIcon.argtypes = [HICON]
user32.DestroyIcon.restype = wintypes.BOOL
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short

gdi32.CreateCompatibleDC.argtypes = [HDC]
gdi32.CreateCompatibleDC.restype = HDC
gdi32.DeleteDC.argtypes = [HDC]
gdi32.DeleteDC.restype = wintypes.BOOL
gdi32.CreateDIBSection.argtypes = [
    HDC, ctypes.POINTER(BITMAPINFO), wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, wintypes.DWORD,
]
gdi32.CreateDIBSection.restype = HBITMAP
gdi32.CreateBitmap.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
gdi32.CreateBitmap.restype = HBITMAP
gdi32.SelectObject.argtypes = [HDC, ctypes.c_void_p]
gdi32.SelectObject.restype = ctypes.c_void_p
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
gdi32.DeleteObject.restype = wintypes.BOOL

shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
shell32.Shell_NotifyIconW.restype = wintypes.BOOL

# Menu IDs
IDM_OUTFIT_PINK_COAT = 2041
IDM_OUTFIT_XMAS_SNOW = 2042
IDM_OUTFIT_BERRY_MAID = 2043
IDM_OUTFIT_NEXT = 2049

IDM_SKIN_SAKURA = 2031
IDM_SKIN_ICE = 2032
IDM_SKIN_MIDNIGHT = 2033
IDM_SKIN_MATCHA = 2034
IDM_SKIN_CAFE = 2035
IDM_SKIN_NEXT = 2039

IDM_TOGGLE_KEYMAP = 2006
IDM_TOGGLE_BUBBLE = 2004
IDM_TOGGLE_TOPMOST = 2003
IDM_RESET_HITS = 2009

IDM_SCALE_075 = 3001
IDM_SCALE_100 = 3002
IDM_SCALE_125 = 3003
IDM_SCALE_150 = 3004

IDM_VIEW_BONGO_DESK = 2021
IDM_VIEW_FULL_PET = 2022
IDM_PATROL_NOW = 1008
PATROL_MODES = {2011: ("free","自由漫游"), 2012: ("window","沿窗口巡逻"), 2013: ("taskbar","沿任务栏巡逻")}
PATROL_OPTIONS = {2001: ("auto_patrol","自动巡逻"), 2002: ("eye_tracking","眼神追踪"),
                  2007: ("bongo_lock","锁定打字陪伴"), 2008: ("show_keydeck","显示迷你键盘")}
PATROL_ACTIONS = {1001: ("idle",12), 1002: ("waving",1.5), 1003: ("jumping",.65),
                  1004: ("failed",1.5), 1005: ("working",8), 1006: ("review",6), 1007: ("waiting",6)}
IDM_HOME = 4001
IDM_EXIT = 4099

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02

# Full 67-Key 1:1 Global Polling Map (zero logging — transient visual sync only)
POLL_VKS = {
    0x1B: ("ESC", "L"), 0xC0: ("~", "L"),
    0x31: ("1", "L"), 0x32: ("2", "L"), 0x33: ("3", "L"), 0x34: ("4", "L"), 0x35: ("5", "L"), 0x36: ("6", "L"),
    0x37: ("7", "R"), 0x38: ("8", "R"), 0x39: ("9", "R"), 0x30: ("0", "R"), 0xBD: ("-", "R"), 0xBB: ("=", "R"),
    0x08: ("BS", "R"), 0x2E: ("DEL", "R"), 0x24: ("HOM", "R"),
    0x09: ("TAB", "L"),
    0x51: ("Q", "L"), 0x57: ("W", "L"), 0x45: ("E", "L"), 0x52: ("R", "L"), 0x54: ("T", "L"),
    0x59: ("Y", "R"), 0x55: ("U", "R"), 0x49: ("I", "R"), 0x4F: ("O", "R"), 0x50: ("P", "R"),
    0xDB: ("[", "R"), 0xDD: ("]", "R"), 0xDC: ("\\", "R"), 0x21: ("PGU", "R"),
    0x14: ("CAP", "L"),
    0x41: ("A", "L"), 0x53: ("S", "L"), 0x44: ("D", "L"), 0x46: ("F", "L"), 0x47: ("G", "L"),
    0x48: ("H", "R"), 0x4A: ("J", "R"), 0x4B: ("K", "R"), 0x4C: ("L", "R"),
    0xBA: (";", "R"), 0xDE: ("'", "R"), 0x0D: ("ENT", "S"), 0x22: ("PGD", "R"), 0x23: ("END", "R"),
    0x10: ("SHF", "L"), 0xA0: ("SHF", "L"), 0xA1: ("RSH", "R"),
    0x5A: ("Z", "L"), 0x58: ("X", "L"), 0x43: ("C", "L"), 0x56: ("V", "L"), 0x42: ("B", "L"),
    0x4E: ("N", "R"), 0x4D: ("M", "R"), 0xBC: (",", "R"), 0xBE: (".", "R"), 0xBF: ("/", "R"),
    0x26: ("↑", "R"), 0x2D: ("INS", "R"),
    0x11: ("CTL", "L"), 0xA2: ("CTL", "L"), 0xA3: ("FN", "R"),
    0x5B: ("WIN", "L"), 0x5C: ("WIN", "R"),
    0x12: ("ALT", "L"), 0xA4: ("ALT", "L"), 0xA5: ("ALT", "R"),
    0x20: ("SPC", "S"),
    0x25: ("←", "R"), 0x28: ("↓", "R"), 0x27: ("→", "R"),
    0x70: ("F1", "L"), 0x71: ("F2", "L"), 0x72: ("F3", "L"), 0x73: ("F4", "L"), 0x74: ("F5", "L"), 0x75: ("F6", "L"),
    0x76: ("F7", "R"), 0x77: ("F8", "R"), 0x78: ("F9", "R"), 0x79: ("F10", "R"), 0x7A: ("F11", "R"), 0x7B: ("F12", "R"),
}

# In-character Qianxiao (千筱) lines — sweet, dreamy, snowy & berry warmth
LINES_WELCOME = ["千筱报到啦～今天也陪你一起敲键盘哦！"]
LINES_CLICK = [
    "诶……叫千筱吗？我在听哦。",
    "草莓奶昔冰冰的，分你一口好不好？",
    "唔、别突然戳脸呀，会红的……",
    "今天也要一起慢慢加油哦～",
    "麻花辫没有压到键盘吧？",
    "需要千筱帮你加油打气吗？",
]
LINES_DOUBLE_CLICK = [
    "呜哇——别连点啦，贝雷帽要掉下来了！",
    "好痒好痒！再戳千筱就要害羞躲起来啦～",
    "唔嗯……千筱的蝴蝶结都被戳歪了！",
]
LINES_DROP = [
    "哇、飞起来啦——这里风景不错呢。",
    "软着陆成功！千筱就在这里陪你～",
    "换到这边继续一起工作吧。",
]
LINES_COMBO = [
    "好厉害！键盘敲得像下雪一样快～",
    "千筱也跟上你的手速啦！",
    "噼里啪啦的节奏好棒，继续加油哦！",
]


def get_work_area_for_point(px: int, py: int):
    pt = POINT(int(px), int(py))
    hmon = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
    if hmon:
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            rc = mi.rcWork
            return rc.left, rc.top, rc.right, rc.bottom
    rc = wintypes.RECT()
    user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rc), 0)
    return rc.left, rc.top, rc.right, rc.bottom


def create_hicon_from_pil(rgba_img: Image.Image, size: int = 32) -> HICON:
    icon_img = rgba_img.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
    arr = np.asarray(icon_img, dtype=np.uint8)
    bgra = np.empty_like(arr)
    bgra[:, :, 0] = arr[:, :, 2]
    bgra[:, :, 1] = arr[:, :, 1]
    bgra[:, :, 2] = arr[:, :, 0]
    bgra[:, :, 3] = arr[:, :, 3]

    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = size
    bmi.bmiHeader.biHeight = -size
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = BI_RGB

    hdc = user32.GetDC(None)
    bits = ctypes.c_void_p()
    hbm_color = gdi32.CreateDIBSection(hdc, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits), None, 0)
    user32.ReleaseDC(None, hdc)
    if not hbm_color:
        return None
    raw = bgra.tobytes()
    ctypes.memmove(bits.value, raw, len(raw))

    hbm_mask = gdi32.CreateBitmap(size, size, 1, 1, None)
    ii = ICONINFO()
    ii.fIcon = True
    ii.xHotspot = 0
    ii.yHotspot = 0
    ii.hbmMask = hbm_mask
    ii.hbmColor = hbm_color
    hicon = user32.CreateIconIndirect(ctypes.byref(ii))
    gdi32.DeleteObject(hbm_color)
    gdi32.DeleteObject(hbm_mask)
    return hicon


from patrol import PatrolMixin


class QianxiaoPetApp(PatrolMixin):
    _work_area = staticmethod(get_work_area_for_point)

    def __init__(self):
        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        root = os.path.dirname(self.base_dir)
        if root not in sys.path:
            sys.path.append(root)
        from pet_motion import PetMotion
        self.motion = PetMotion("qianxiao", time.perf_counter())
        if self.base_dir not in sys.path:
            sys.path.insert(0, self.base_dir)
        from bongo_desk_mode import BongoDeskRenderer

        self.config_path = os.path.join(self.base_dir, "config.json")
        self.cfg = {
            "scale": 1.0,
            "desk_skin": "sakura",
            "pet_view": "bongo_desk",
            "auto_patrol": True,
            "eye_tracking": True,
            "bongo_lock": False,
            "show_keydeck": True,
            "move_mode": "free",
            "outfit_id": "pink_coat",
            "always_on_top": True,
            "show_bubbles": True,
            "keymap_enabled": True,
        }
        self._load_config()

        self.hwnd = None
        self.mem_dc = None
        self.hbitmap = None
        self.dib_bits = None
        self.old_bmp = None
        self.hicon = None
        self.tray_added = False

        self.font = self._load_font(13)
        self.font_small = self._load_font(10)
        self.font_tiny = self._load_font(9)

        assets_dir = os.path.join(self.base_dir, "bongo_assets")
        self.bongo_desk = BongoDeskRenderer(
            assets_dir, None, self.font, self.font_small, self.font_tiny,
            skin_id=self.cfg.get("desk_skin", "sakura"),
            outfit_id=self.cfg.get("outfit_id", "pink_coat"),
        )
        self.bongo_desk.set_scale(float(self.cfg["scale"]))
        self.canvas_w = self.bongo_desk.canvas_w
        self.canvas_h = self.bongo_desk.canvas_h

        # Tray icon from Qianxiao's own face crop
        icon_p = os.path.join(assets_dir, "tray_icon.png")
        if os.path.exists(icon_p):
            self.hicon = create_hicon_from_pil(Image.open(icon_p).convert("RGBA"), 32)

        # Position cleanly on primary monitor right-bottom (offset left of Gu Qingxue if she is running!)
        wa_l, wa_t, wa_r, wa_b = get_work_area_for_point(100, 100)
        qx_running = any(user32.FindWindowW(c, None) for c in ("GuQingxueStandalonePetWndClass", "CursorSwitcherDesktopPetWndClass"))
        right_margin = 660 if qx_running else 90
        self.pos_x = float(max(wa_l + 24, wa_r - self.canvas_w - right_margin))
        self.pos_y = float(wa_b - self.canvas_h + int(round(6 * self.cfg["scale"])))

        # Input & speech state
        self.prev_vks_down = set()
        self.prev_lmb = False
        self.prev_rmb = False
        self.desk_key_glow = {}
        self.lmb_glow_until = 0.0
        self.rmb_glow_until = 0.0
        self.last_key_label = ""
        self.last_key_until = 0.0
        self.total_hits = 0
        self.recent_hits = []
        self.last_combo_bubble_t = 0.0
        self.desk_expr_override = None
        self.desk_expr_until = 0.0
        self._prev_cursor_xy = (0, 0)

        self.dragging = False
        self.mouse_down = False
        self.down_screen = (0, 0)
        self.drag_offset = (0, 0)
        self.click_count = 0
        self.last_tick = time.perf_counter()

        self.bubble_text = ""
        self.bubble_start = 0.0
        self.bubble_until = 0.0

        self._init_patrol()
        self._wndproc_ref = WNDPROC(self._wndproc)

    def _load_font(self, size: int):
        for name in ("msyhbd.ttc", "msyh.ttc", "simhei.ttf"):
            p = os.path.join(r"C:\Windows\Fonts", name)
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except Exception:
                    pass
        return ImageFont.load_default()

    def _load_config(self):
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    self.cfg.update(json.load(f))
            except Exception:
                pass

    def _save_config(self):
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _recreate_dib_buffer(self):
        if self.mem_dc and self.old_bmp:
            gdi32.SelectObject(self.mem_dc, self.old_bmp)
            self.old_bmp = None
        if self.hbitmap:
            gdi32.DeleteObject(self.hbitmap)
            self.hbitmap = None
        if not self.mem_dc:
            screen_dc = user32.GetDC(None)
            self.mem_dc = gdi32.CreateCompatibleDC(screen_dc)
            user32.ReleaseDC(None, screen_dc)

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = self.canvas_w
        bmi.bmiHeader.biHeight = -self.canvas_h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB

        bits = ctypes.c_void_p()
        self.hbitmap = gdi32.CreateDIBSection(
            self.mem_dc, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits), None, 0
        )
        self.dib_bits = bits.value
        self.old_bmp = gdi32.SelectObject(self.mem_dc, self.hbitmap)

    def _cleanup_gdi(self):
        if self.mem_dc and self.old_bmp:
            gdi32.SelectObject(self.mem_dc, self.old_bmp)
            self.old_bmp = None
        if self.hbitmap:
            gdi32.DeleteObject(self.hbitmap)
            self.hbitmap = None
        if self.mem_dc:
            gdi32.DeleteDC(self.mem_dc)
            self.mem_dc = None
        if self.tray_added:
            self._update_tray_icon(NIM_DELETE)
            self.tray_added = False
        if self.hicon:
            user32.DestroyIcon(self.hicon)
            self.hicon = None

    def _update_tray_icon(self, action: int):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 102
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = self.hicon or 0
        nid.szTip = "千筱 · Live2D 独立桌宠（左键互动 / 右键换装）"[:127]
        shell32.Shell_NotifyIconW(action, ctypes.byref(nid))

    def show_bubble(self, text: str, duration: float = 3.2):
        if not self.cfg.get("show_bubbles", True):
            return
        now = time.perf_counter()
        self.bubble_text = text
        self.bubble_start = now
        self.bubble_until = now + duration

    def _apply_topmost(self):
        z = HWND_TOPMOST if self.cfg.get("always_on_top", True) else HWND_NOTOPMOST
        user32.SetWindowPos(self.hwnd, z, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def _poll_global_input(self, now: float):
        if not self.cfg.get("keymap_enabled", True):
            self.prev_vks_down.clear()
            self.prev_lmb = self.prev_rmb = False
            self.recent_hits.clear()
            self.desk_key_glow.clear()
            return

        curr_down = set()
        triggered = 0
        triggered_label = None
        curr_kps = len(self.recent_hits) / 1.5

        for vk, (lbl, side) in POLL_VKS.items():
            if user32.GetAsyncKeyState(vk) & 0x8000:
                curr_down.add(vk)
                self.desk_key_glow[vk] = now + 0.16
                if vk not in self.prev_vks_down:
                    triggered += 1
                    self.last_side = side
                    triggered_label = lbl
                    self.bongo_desk.notify_key_hit(vk, side, now, curr_kps)
                else:
                    self.bongo_desk.notify_key_hold(vk, side, now)

        lmb_now = bool(user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
        rmb_now = bool(user32.GetAsyncKeyState(VK_RBUTTON) & 0x8000)
        if lmb_now:
            self.lmb_glow_until = now + 0.16
            if not self.prev_lmb and not self.mouse_down:
                triggered += 1
                if triggered_label is None:
                    triggered_label = "LMB"
                self.last_side = "R"
                self.bongo_desk.notify_mouse_click()
        if rmb_now:
            self.rmb_glow_until = now + 0.16
            if not self.prev_rmb and not self.mouse_down:
                triggered += 1
                if triggered_label is None:
                    triggered_label = "RMB"
                self.last_side = "R"
                self.bongo_desk.notify_mouse_click()

        self.prev_vks_down = curr_down
        self.prev_lmb = lmb_now
        self.prev_rmb = rmb_now

        if self.desk_key_glow:
            for k in [k for k, t in self.desk_key_glow.items() if t < now]:
                del self.desk_key_glow[k]

        if triggered > 0:
            self.last_input_t = now
            self.total_hits += triggered
            self.recent_hits.extend([now] * triggered)
            if triggered_label:
                self.last_key_label = triggered_label
                self.last_key_until = now + 0.75
            self.recent_hits = [t for t in self.recent_hits if now - t <= 1.5]
            kps = len(self.recent_hits) / 1.5
            if kps >= 6.5 and (now - self.last_combo_bubble_t) > 25.0 and not self.bubble_text:
                self.last_combo_bubble_t = now
                self.show_bubble(random.choice(LINES_COMBO), 2.8)
        elif self.recent_hits:
            self.recent_hits = [t for t in self.recent_hits if now - t <= 1.5]

    def _upload_layered(self, bgra_bytes: bytes):
        ctypes.memmove(self.dib_bits, bgra_bytes, len(bgra_bytes))
        screen_dc = user32.GetDC(None)
        pt_dst = POINT(int(round(self.pos_x)), int(round(self.pos_y)))
        sz = SIZE(self.canvas_w, self.canvas_h)
        pt_src = POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(
            self.hwnd, screen_dc, ctypes.byref(pt_dst), ctypes.byref(sz),
            self.mem_dc, ctypes.byref(pt_src), 0, ctypes.byref(blend), ULW_ALPHA,
        )
        user32.ReleaseDC(None, screen_dc)

    def _tick(self):
        now = time.perf_counter()
        dt = min(0.05, max(0.001, now - self.last_tick))
        self.last_tick = now

        self._poll_global_input(now)

        bubble_alpha = 0.0
        if self.bubble_text and now < self.bubble_until:
            fade_in = min(1.0, (now - self.bubble_start) / 0.18)
            fade_out = min(1.0, (self.bubble_until - now) / 0.35)
            bubble_alpha = max(0.0, min(fade_in, fade_out))
        elif self.bubble_text:
            self.bubble_text = ""

        desk = not self.roaming
        pt = POINT()
        point = (pt.x, pt.y) if user32.GetCursorPos(ctypes.byref(pt)) else None
        moved = bool(point and math.dist(point, self._prev_cursor_xy) > 3)
        if moved:
            self._prev_cursor_xy = point
        self.motion.update(self, now, dt, point, moved, desk)
        look_tx, look_ty = 0.0, 0.0
        if point:
            wa_l, wa_t, wa_r, wa_b = get_work_area_for_point(pt.x, pt.y)
            nx = (pt.x - wa_l) / max(1.0, float(wa_r - wa_l))
            ny = (pt.y - wa_t) / max(1.0, float(wa_b - wa_t))
            self.bongo_desk.update_cursor_norm(nx, ny, moved, dt)
            head_x = self.pos_x + self.canvas_w * 0.51
            head_y = self.pos_y + 150.0 * self.cfg["scale"]
            look_tx = max(-1.0, min(1.0, (pt.x - head_x) / 480.0))
            look_ty = max(-1.0, min(1.0, (pt.y - head_y) / 360.0))

        if self.roaming:
            self._render_roaming(now, dt, bubble_alpha, look_tx, look_ty)
            return
        kps = len(self.recent_hits) / 1.5
        forced_expr = self.desk_expr_override if (self.desk_expr_override and now < self.desk_expr_until) else None
        look_tx, look_ty = self.motion.gaze(look_tx, look_ty, self.cfg.get("eye_tracking", True))
        forced_expr = self.motion.expression or forced_expr
        talking = bool(self.bubble_text and bubble_alpha > 0.35)
        clicking_now = self.prev_lmb or self.prev_rmb or (now < self.lmb_glow_until) or (now < self.rmb_glow_until)

        self.bongo_desk.step_physics(dt, now, look_tx, look_ty, kps, talking, forced_expr, clicking=clicking_now)
        active = moved or self.dragging or clicking_now or kps > 0 or bool(self.bubble_text or forced_expr)
        if not self.bongo_desk.should_draw(now, active):
            return
        bgra_bytes = self.bongo_desk.render_bgra_bytes(
            now=now,
            key_glow=self.desk_key_glow,
            lmb_down=self.prev_lmb,
            rmb_down=self.prev_rmb,
            lmb_glow_until=self.lmb_glow_until,
            rmb_glow_until=self.rmb_glow_until,
            last_key_label=self.last_key_label,
            last_key_until=self.last_key_until,
            total_hits=self.total_hits,
            kps=kps,
            bubble_text=self.bubble_text,
            bubble_alpha=bubble_alpha,
            forced_expr=forced_expr,
        )
        self._upload_layered(bgra_bytes)

    def _show_context_menu(self):
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))

        menu = user32.CreatePopupMenu()

        for mid, active, label in ((IDM_VIEW_BONGO_DESK, not self.roaming, "敲键盘桌台模式"),
                                   (IDM_VIEW_FULL_PET, self.roaming, "全身自由巡逻模式")):
            user32.AppendMenuW(menu, MF_STRING | (MF_CHECKED if active else 0), mid, label)
        user32.AppendMenuW(menu, MF_STRING, IDM_PATROL_NOW, "立刻巡逻")
        motion_menu = user32.CreatePopupMenu()
        for mid, (mode, label) in PATROL_MODES.items():
            flag = MF_CHECKED if self.cfg["move_mode"] == mode else 0
            user32.AppendMenuW(motion_menu, MF_STRING | flag, mid, label)
        user32.AppendMenuW(motion_menu, MF_SEPARATOR, 0, None)
        for mid, (key, label) in PATROL_OPTIONS.items():
            flag = MF_CHECKED if self.cfg[key] else 0
            user32.AppendMenuW(motion_menu, MF_STRING | flag, mid, label)
        user32.AppendMenuW(menu, MF_POPUP, motion_menu, "巡逻设置")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        outfit_menu = user32.CreatePopupMenu()
        cur_o = self.cfg.get("outfit_id", "pink_coat")
        outfits_avail = []
        outfits_dir = os.path.join(self.base_dir, "bongo_assets", "outfits")
        for mid, oid, label in (
            (IDM_OUTFIT_PINK_COAT,  "pink_coat",  "🎀 粉绒蝴蝶结大衣 & 贝雷帽（经典）"),
            (IDM_OUTFIT_XMAS_SNOW,  "xmas_snow",  "🎄 圣诞雪晶礼裙 & 蝴蝶结铃铛"),
            (IDM_OUTFIT_BERRY_MAID, "berry_maid", "🍓 莓果蕾丝女仆装 & 蕾丝发箍"),
        ):
            if os.path.isdir(os.path.join(outfits_dir, oid)):
                outfits_avail.append(oid)
                flag = MF_STRING | (MF_CHECKED if cur_o == oid else MF_UNCHECKED)
                user32.AppendMenuW(outfit_menu, flag, mid, label)
        if len(outfits_avail) > 1:
            user32.AppendMenuW(outfit_menu, MF_SEPARATOR, 0, None)
            user32.AppendMenuW(outfit_menu, MF_STRING, IDM_OUTFIT_NEXT, "✨ 一键换下一套穿搭（衣服 + 桌台联动）")

        skin_menu = user32.CreatePopupMenu()
        cur_skin = self.cfg.get("desk_skin", "sakura")
        for mid, sid, label in (
            (IDM_SKIN_SAKURA,   "sakura",   "🌸 樱雪初晴 · 柔粉奶油（草莓奶昔）"),
            (IDM_SKIN_ICE,      "ice",      "❄ 雪中客 · 冰晶蓝（冰美式）"),
            (IDM_SKIN_MIDNIGHT, "midnight", "🌙 极夜霓虹 · 暗黑电竞（冷萃黑咖）"),
            (IDM_SKIN_MATCHA,   "matcha",   "🍵 抹茶拿铁 · 奶油绿（冰抹茶）"),
            (IDM_SKIN_CAFE,     "cafe",     "☕ 冬日暖咖 · 焦糖原木（焦糖拿铁）"),
        ):
            flag = MF_STRING | (MF_CHECKED if cur_skin == sid else MF_UNCHECKED)
            user32.AppendMenuW(skin_menu, flag, mid, label)
        user32.AppendMenuW(skin_menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(skin_menu, MF_STRING, IDM_SKIN_NEXT, "一键换下一套桌台皮肤")

        scale_menu = user32.CreatePopupMenu()
        cur_s = round(float(self.cfg["scale"]), 2)
        for mid, val, label in (
            (IDM_SCALE_075, 0.75, "小巧 (75%)"),
            (IDM_SCALE_100, 1.00, "标准 (100%)"),
            (IDM_SCALE_125, 1.25, "偏大 (125%)"),
            (IDM_SCALE_150, 1.50, "超大 (150%)"),
        ):
            flag = MF_STRING | (MF_CHECKED if abs(cur_s - val) < 0.05 else MF_UNCHECKED)
            user32.AppendMenuW(scale_menu, flag, mid, label)

        user32.AppendMenuW(menu, MF_POPUP, ctypes.cast(outfit_menu, ctypes.c_void_p).value, f"👗 千筱换装衣橱（{len(outfits_avail)} 套实装）")
        user32.AppendMenuW(menu, MF_POPUP, ctypes.cast(skin_menu, ctypes.c_void_p).value, "🎨 桌台 / 键盘 / 鼠标换肤")
        user32.AppendMenuW(menu, MF_POPUP, ctypes.cast(scale_menu, ctypes.c_void_p).value, "显示大小")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)

        for mid, key, label in (
            (IDM_TOGGLE_KEYMAP, "keymap_enabled", "开启全局键鼠实时映射（67 键追踪）"),
            (IDM_TOGGLE_BUBBLE, "show_bubbles", "千筱气泡台词"),
            (IDM_TOGGLE_TOPMOST, "always_on_top", "窗口始终置顶"),
        ):
            flag = MF_STRING | (MF_CHECKED if self.cfg.get(key, True) else MF_UNCHECKED)
            user32.AppendMenuW(menu, flag, mid, label)

        user32.AppendMenuW(menu, MF_STRING, IDM_RESET_HITS, f"清零本次敲击计数（当前 {self.total_hits}）")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, IDM_HOME, "回到桌面右下角")
        user32.AppendMenuW(menu, MF_STRING, IDM_EXIT, "退出千筱桌宠")

        user32.SetForegroundWindow(self.hwnd)
        cmd = user32.TrackPopupMenu(
            menu, TPM_LEFTALIGN | TPM_BOTTOMALIGN | TPM_RIGHTBUTTON | TPM_RETURNCMD,
            pt.x, pt.y, 0, self.hwnd, None,
        )
        user32.DestroyMenu(menu)
        if cmd:
            self._handle_command(cmd)

    def _set_view(self, full):
        if self.roaming == full:
            return
        self.cfg["pet_view"] = "full_pet" if full else "bongo_desk"
        self._resize_view()
        if full:
            self.set_state("waving", 1.2)
        self.show_bubble("千筱要去散步啦～" if full else "回来陪你敲键盘啦～", 2.2)

    def _handle_command(self, cmd: int):
        # DeskVibe life events are transient in both desk and patrol views.
        if 5001 <= cmd <= 5005:
            self.motion.play({5001: "pat", 5003: "hello", 5005: "hello"}.get(cmd, "notice"), time.perf_counter())
            state, expression, line = {
                5001: ("waving", "wink", "嘿嘿，最喜欢摸头啦～"),
                5002: ("working", "focus", "千筱去打工啦！"),
                5003: ("jumping", "happy", "发工资啦，辛苦没有白费！"),
                5004: ("waving", "happy", "啊呜～还想再来一口！"),
                5005: ("jumping", "wink", "送给千筱的吗？好开心！"),
            }[cmd]
            if self.roaming:
                self.set_state(state, 3.0)
            else:
                self.desk_expr_override = expression
                self.desk_expr_until = time.perf_counter() + 2.5
            self.show_bubble(line, 2.8)
            return
        if cmd in (IDM_VIEW_FULL_PET, IDM_VIEW_BONGO_DESK):
            self._set_view(cmd == IDM_VIEW_FULL_PET)
            self._save_config()
            return
        if cmd in PATROL_OPTIONS:
            key, _ = PATROL_OPTIONS[cmd]
            self.cfg[key] = not self.cfg[key]
            if key == "auto_patrol" and not self.cfg[key]:
                self.set_state("idle", 6)
            if key == "bongo_lock" and self.cfg[key]:
                self.cfg["keymap_enabled"] = True
                self.set_state("idle", 6)
            self._save_config()
            return
        if cmd in PATROL_MODES or cmd == IDM_PATROL_NOW or cmd in PATROL_ACTIONS:
            self._set_view(True)
            self.last_input_t = 0
            if cmd in PATROL_MODES:
                self.cfg["move_mode"], label = PATROL_MODES[cmd]
                self._drop()
                self.show_bubble(label, 2)
            elif cmd == IDM_PATROL_NOW:
                self.cfg["bongo_lock"] = False
                self._start_patrol()
            else:
                self.set_state(*PATROL_ACTIONS[cmd])
            self._save_config()
            return
        if cmd in (IDM_OUTFIT_PINK_COAT, IDM_OUTFIT_XMAS_SNOW, IDM_OUTFIT_BERRY_MAID, IDM_OUTFIT_NEXT):
            outfits_dir = os.path.join(self.base_dir, "bongo_assets", "outfits")
            o_order = [o for o in ("pink_coat", "xmas_snow", "berry_maid") if os.path.isdir(os.path.join(outfits_dir, o))]
            omap = {
                IDM_OUTFIT_PINK_COAT: "pink_coat",
                IDM_OUTFIT_XMAS_SNOW: "xmas_snow",
                IDM_OUTFIT_BERRY_MAID: "berry_maid",
            }
            if cmd == IDM_OUTFIT_NEXT and o_order:
                cur = self.cfg.get("outfit_id", "pink_coat")
                new_o = o_order[(o_order.index(cur) + 1) % len(o_order)] if cur in o_order else o_order[0]
                pair_skin = {"pink_coat": "sakura", "xmas_snow": "cafe", "berry_maid": "sakura"}[new_o]
                self.cfg["desk_skin"] = pair_skin
                self.bongo_desk.set_skin(pair_skin)
            else:
                new_o = omap.get(cmd, "pink_coat")
            self.cfg["outfit_id"] = new_o
            self.bongo_desk.set_outfit(new_o)
            self._save_config()
            olines = {
                "pink_coat":  "粉绒大衣配贝雷帽，软乎乎的最舒服啦～",
                "xmas_snow":  "叮当～换上圣诞雪晶裙啦，今天也是节日心情！",
                "berry_maid": "莓果女仆装……穿起来转一圈给你看哦～",
            }
            self.desk_expr_override = "wink"
            self.desk_expr_until = time.perf_counter() + 1.8
            self.show_bubble(olines.get(new_o, "换好新衣服啦！"), 2.8)
        elif cmd in (IDM_SKIN_SAKURA, IDM_SKIN_ICE, IDM_SKIN_MIDNIGHT, IDM_SKIN_MATCHA, IDM_SKIN_CAFE, IDM_SKIN_NEXT):
            order = ["sakura", "ice", "midnight", "matcha", "cafe"]
            smap = {
                IDM_SKIN_SAKURA: "sakura", IDM_SKIN_ICE: "ice",
                IDM_SKIN_MIDNIGHT: "midnight", IDM_SKIN_MATCHA: "matcha", IDM_SKIN_CAFE: "cafe",
            }
            if cmd == IDM_SKIN_NEXT:
                cur = self.cfg.get("desk_skin", "sakura")
                new_s = order[(order.index(cur) + 1) % len(order)] if cur in order else "sakura"
            else:
                new_s = smap[cmd]
            self.cfg["desk_skin"] = new_s
            self.bongo_desk.set_skin(new_s)
            self._save_config()
            self.desk_expr_override = "wink"
            self.desk_expr_until = time.perf_counter() + 1.5
            self.show_bubble("新桌台换好啦，超可爱对吧～", 2.4)
        elif cmd in (IDM_SCALE_075, IDM_SCALE_100, IDM_SCALE_125, IDM_SCALE_150):
            smap = {IDM_SCALE_075: 0.75, IDM_SCALE_100: 1.00, IDM_SCALE_125: 1.25, IDM_SCALE_150: 1.50}
            self.cfg["scale"] = smap[cmd]
            self.bongo_desk.set_scale(self.cfg["scale"])
            self._resize_view()
            self._save_config()
        elif cmd == IDM_TOGGLE_KEYMAP:
            self.cfg["keymap_enabled"] = not self.cfg.get("keymap_enabled", True)
            if not self.cfg["keymap_enabled"]:
                self.cfg["bongo_lock"] = False
                self.deck_alpha = self.last_input_t = 0
            self._save_config()
            self.show_bubble("键鼠映射已开启！" if self.cfg["keymap_enabled"] else "键鼠映射已暂停。", 2.2)
        elif cmd == IDM_TOGGLE_BUBBLE:
            self.cfg["show_bubbles"] = not self.cfg.get("show_bubbles", True)
            if not self.cfg["show_bubbles"]:
                self.bubble_text = ""
            self._save_config()
        elif cmd == IDM_TOGGLE_TOPMOST:
            self.cfg["always_on_top"] = not self.cfg.get("always_on_top", True)
            self._apply_topmost()
            self._save_config()
        elif cmd == IDM_RESET_HITS:
            self.total_hits = 0
            self.show_bubble("敲击计数已经清零啦～", 2.0)
        elif cmd == IDM_HOME:
            wa_l, wa_t, wa_r, wa_b = get_work_area_for_point(100, 100)
            qx_running = any(user32.FindWindowW(c, None) for c in ("GuQingxueStandalonePetWndClass", "CursorSwitcherDesktopPetWndClass"))
            right_margin = 660 if qx_running else 90
            self.pos_x = float(max(wa_l + 24, wa_r - self.canvas_w - right_margin))
            self._reset_motion()
            self.pos_y = float(wa_b-self.foot_y_canvas)
            self.show_bubble("千筱回来啦！", 2.2)
        elif cmd == IDM_EXIT:
            user32.DestroyWindow(self.hwnd)

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == WM_PING_BUNDLED:
            return 0x5151
        if msg == WM_COMMAND:
            self._handle_command(wparam & 0xffff)
            return 0
        if msg == WM_TIMER:
            self._tick()
            return 0
        elif msg == WM_LBUTTONDOWN:
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            self.mouse_down = True
            self.dragging = False
            self.down_screen = (pt.x, pt.y)
            self.drag_offset = (pt.x - self.pos_x, pt.y - self.pos_y)
            user32.SetCapture(hwnd)
            return 0
        elif msg == WM_MOUSEMOVE:
            if self.mouse_down:
                pt = POINT()
                user32.GetCursorPos(ctypes.byref(pt))
                if not self.dragging and math.hypot(pt.x - self.down_screen[0], pt.y - self.down_screen[1]) > 6:
                    self.dragging = True
                    self._reset_motion()
                if self.dragging:
                    self.pos_x = pt.x - self.drag_offset[0]
                    self.pos_y = pt.y - self.drag_offset[1]
            return 0
        elif msg == WM_LBUTTONUP:
            if not self.mouse_down:
                return 0
            was_dragging = self.dragging
            self.mouse_down = False
            self.dragging = False
            user32.ReleaseCapture()
            if was_dragging:
                if self.roaming:
                    self._drop()
                self.desk_expr_override = "wink"
                self.desk_expr_until = time.perf_counter() + 1.4
                self.show_bubble(random.choice(LINES_DROP), 2.4)
            elif self.motion.click(self, time.perf_counter(), not self.roaming):
                return 0
            else:
                self.desk_expr_override = "wink" if (self.click_count % 2 == 0) else "happy"
                self.desk_expr_until = time.perf_counter() + 1.8
                self.click_count += 1
                if self.roaming:
                    self.set_state("jumping" if self.click_count % 3 == 0 else "waving", 1.4)
                self.show_bubble(random.choice(LINES_CLICK), 2.8)
            return 0
        elif msg == WM_LBUTTONDBLCLK:
            self.motion.play("surprise", time.perf_counter())
            self.mouse_down = False
            self.dragging = False
            user32.ReleaseCapture()
            if self.roaming:
                self.set_state("failed", 1.5)
            self.desk_expr_override = "flustered"
            self.desk_expr_until = time.perf_counter() + 2.2
            self.show_bubble(random.choice(LINES_DOUBLE_CLICK), 3.0)
            return 0
        elif msg == WM_CAPTURECHANGED:
            self.mouse_down = False
            self.dragging = False
            return 0
        elif msg == WM_RBUTTONUP:
            self._show_context_menu()
            return 0
        elif msg == WM_TRAYICON:
            ev = lparam & 0xFFFF
            if ev == WM_RBUTTONUP:
                self._show_context_menu()
            elif ev in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                self._apply_topmost()
                if self.roaming:
                    self.set_state("waving", 1.4)
                self.desk_expr_override = "wink"
                self.desk_expr_until = time.perf_counter() + 1.6
                self.show_bubble("千筱在这里哦～", 2.2)
            return 0
        elif msg == WM_WAKEUP:
            self._apply_topmost()
            if self.roaming:
                self.set_state("waving", 1.4)
            self.desk_expr_override = "wink"
            self.desk_expr_until = time.perf_counter() + 1.6
            self.show_bubble("千筱已经在桌面上啦！", 2.4)
            return 0
        elif msg == WM_DESTROY:
            user32.KillTimer(hwnd, 1)
            self._cleanup_gdi()
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def run(self):
        hinst = kernel32.GetModuleHandleW(None)
        cls_name = "QianxiaoStandalonePetWndClass"

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = CS_HREDRAW | CS_VREDRAW | CS_DBLCLKS
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.hIcon = self.hicon or 0
        wc.hIconSm = self.hicon or 0
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(IDC_ARROW))
        wc.lpszClassName = cls_name

        if not user32.RegisterClassExW(ctypes.byref(wc)):
            raise OSError("RegisterClassExW failed")

        ex_style = WS_EX_LAYERED | WS_EX_TOOLWINDOW
        if self.cfg.get("always_on_top", True):
            ex_style |= WS_EX_TOPMOST

        self.hwnd = user32.CreateWindowExW(
            ex_style, cls_name, "千筱 · 独立桌宠",
            WS_POPUP | WS_VISIBLE,
            int(round(self.pos_x)), int(round(self.pos_y)),
            self.canvas_w, self.canvas_h,
            None, None, hinst, None,
        )
        if not self.hwnd:
            raise OSError("CreateWindowExW failed")

        self._recreate_dib_buffer()
        self._update_tray_icon(NIM_ADD)
        self.tray_added = True

        self.desk_expr_override = "wink"
        self.desk_expr_until = time.perf_counter() + 2.2
        self.show_bubble("千筱来陪你散步啦～" if self.roaming else LINES_WELCOME[0], 3.8)
        self._tick()

        user32.SetTimer(self.hwnd, 1, 16, None)

        msg = MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))


def main():
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass

    mutex = kernel32.CreateMutexW(None, False, "Global\\QianxiaoStandaloneDesktopPetMutex")
    if kernel32.GetLastError() == 183:
        existing = user32.FindWindowW("QianxiaoStandalonePetWndClass", None)
        if existing:
            user32.PostMessageW(existing, WM_WAKEUP, 0, 0)
        return

    app = QianxiaoPetApp()
    app.run()
    _ = mutex


if __name__ == "__main__":
    main()
