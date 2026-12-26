# -*- coding: utf-8 -*-
"""
桌面宠物 · Windows 独立透明桌面宠物 (Standalone .codex-pet Runner)
- 原生 Win32 WS_EX_LAYERED + UpdateLayeredWindow 32-bit 预乘 Alpha 逐像素透明渲染（无锯齿、零绿边、透明区域原生鼠标穿透）
- 高 DPI 感知 (Per-Monitor V2) + 多屏任务栏自动贴合 (MonitorFromPoint)
- 完整支持 .codex-pet (V2 1536x2288 11行 73帧含16向眼神追踪 / V1 1536x1872 9行)
- 原生系统托盘图标 + 右键菜单 + 单击/双击/拖拽重力落地 + 傲娇冰霜气泡台词
"""

import ctypes
from ctypes import wintypes
import json
import math
import os
import random
import sys
import time
import zipfile
from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# Win32 Constants & 64-bit Safe Type Declarations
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
WS_EX_TOOLWINDOW = 0x00000080  # hides from Alt-Tab & taskbar button (lives cleanly in tray)

CS_HREDRAW = 0x0002
CS_VREDRAW = 0x0001
CS_DBLCLKS = 0x0008

WM_DESTROY = 0x0002
WM_COMMAND = 0x0111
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

OFN_FILEMUSTEXIST = 0x00001000
OFN_PATHMUSTEXIST = 0x00000800
OFN_NOCHANGEDIR = 0x00000008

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


class OPENFILENAMEW(ctypes.Structure):
    _fields_ = [
        ("lStructSize", wintypes.DWORD),
        ("hwndOwner", HWND),
        ("hInstance", HINSTANCE),
        ("lpstrFilter", wintypes.LPCWSTR),
        ("lpstrCustomFilter", wintypes.LPWSTR),
        ("nMaxCustFilter", wintypes.DWORD),
        ("nFilterIndex", wintypes.DWORD),
        ("lpstrFile", wintypes.LPWSTR),
        ("nMaxFile", wintypes.DWORD),
        ("lpstrFileTitle", wintypes.LPWSTR),
        ("nMaxFileTitle", wintypes.DWORD),
        ("lpstrInitialDir", wintypes.LPCWSTR),
        ("lpstrTitle", wintypes.LPCWSTR),
        ("Flags", wintypes.DWORD),
        ("nFileOffset", wintypes.WORD),
        ("nFileExtension", wintypes.WORD),
        ("lpstrDefExt", wintypes.LPCWSTR),
        ("lCustData", wintypes.LPARAM),
        ("lpfnHook", ctypes.c_void_p),
        ("lpTemplateName", wintypes.LPCWSTR),
        ("pvReserved", ctypes.c_void_p),
        ("dwReserved", wintypes.DWORD),
        ("FlagsEx", wintypes.DWORD),
    ]


user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32
shell32 = ctypes.windll.shell32
comdlg32 = ctypes.windll.comdlg32

# Explicit 64-bit safe function signatures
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
comdlg32.GetOpenFileNameW.argtypes = [ctypes.POINTER(OPENFILENAMEW)]
comdlg32.GetOpenFileNameW.restype = wintypes.BOOL


# ---------------------------------------------------------------------------
# Pet Atlas & Animation Definitions (Codex Pet V1/V2 Standard)
# ---------------------------------------------------------------------------
CELL_W = 192
CELL_H = 208
FOOT_Y_LOCAL = 198  # exact sneaker sole baseline inside 192x208 cell

# Menu Command IDs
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
IDM_VIEW_BONGO_DESK = 2021
IDM_VIEW_FULL_PET = 2022
IDM_SKIN_ICE = 2031
IDM_SKIN_MIDNIGHT = 2032
IDM_SKIN_SAKURA = 2033
IDM_SKIN_MATCHA = 2034
IDM_SKIN_CAFE = 2035
IDM_SKIN_NEXT = 2039
IDM_OUTFIT_CHUXUE = 2041
IDM_OUTFIT_QINGWAN = 2042
IDM_OUTFIT_MAID = 2043
IDM_OUTFIT_SAKURA_MAID = 2044
IDM_OUTFIT_ZHUDENG = 2045
IDM_OUTFIT_URBAN = 2046
IDM_OUTFIT_CYBER = 2047
IDM_OUTFIT_NEXT = 2049
IDM_MODE_FREE = 2011
IDM_MODE_WINDOW = 2012
IDM_MODE_TASKBAR = 2013

IDM_SCALE_075 = 3001
IDM_SCALE_100 = 3002
IDM_SCALE_125 = 3003
IDM_SCALE_150 = 3004

IDM_HOME = 4001
IDM_LOAD_PET = 4002
IDM_EXIT = 4099

# In-character desktop pet lines
LINES_CLICK = [
    "……找我有事？",
    "冰美式没加糖，才不是专门给你留的。",
    "手别乱戳，当心冻伤。",
    "哼，看在你这么认真的份上，陪你待会儿。",
    "今天进度怎么样？别偷懒。",
    "要喝冰咖啡吗？我手里这杯不行。",
]
LINES_DOUBLE_CLICK = [
    "再戳就把你的键盘冻住！",
    "喂——！谁准你连点我的！",
    "冷、冷静……才没有炸毛！",
    "地上结霜了可别怪我。",
]
LINES_DROP = [
    "别随便拎我起来啊！",
    "放我下来——我自己会走。",
    "这里视野倒还不错。",
    "哼，换个地方待着也行。",
]
LINES_WORK = [
    "别吵，我在帮你盯进度。",
    "让我看看这行逻辑有没有问题……",
]
LINES_COMBO = [
    "手速挺快嘛，键盘都要冒火星了。",
    "节奏不错，继续保持！",
    "哼，打字这么认真，勉强夸你一句。",
    "再敲这么快我电脑都要结霜了！",
]
LINES_WELCOME = [
    "桌面宠物报到！打字或点鼠标我会同步跟着敲哦。",
]

# ---------------------------------------------------------------------------
# Bongo-Cat Global Key & Mouse Mapping Table (Zero logging — transient visual sync only)
# Each entry: vk -> (label, hand_side ['L'|'R'|'S'], grid_row [0..3], grid_col_norm [0.0..1.0], width_units)
# ---------------------------------------------------------------------------
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02

# 4-row sleek 60% mechanical keyboard layout for the mini Bongo-Cat deck
KEY_ROWS_LAYOUT = [
    # Row 0: Esc, 1..0, Backspace (12 keys)
    [
        (0x1B, "ESC", "L", 1.0),
        (0x31, "1", "L", 1.0), (0x32, "2", "L", 1.0), (0x33, "3", "L", 1.0),
        (0x34, "4", "L", 1.0), (0x35, "5", "L", 1.0), (0x36, "6", "R", 1.0),
        (0x37, "7", "R", 1.0), (0x38, "8", "R", 1.0), (0x39, "9", "R", 1.0),
        (0x30, "0", "R", 1.0), (0x08, "BS", "R", 1.5),
    ],
    # Row 1: Tab, Q..P, [ (12 keys)
    [
        (0x09, "TAB", "L", 1.3),
        (0x51, "Q", "L", 1.0), (0x57, "W", "L", 1.0), (0x45, "E", "L", 1.0),
        (0x52, "R", "L", 1.0), (0x54, "T", "L", 1.0), (0x59, "Y", "R", 1.0),
        (0x55, "U", "R", 1.0), (0x49, "I", "R", 1.0), (0x4F, "O", "R", 1.0),
        (0x50, "P", "R", 1.0), (0xDB, "[", "R", 1.2),
    ],
    # Row 2: Caps, A..L, ;, Enter (12 keys)
    [
        (0x14, "CAP", "L", 1.5),
        (0x41, "A", "L", 1.0), (0x53, "S", "L", 1.0), (0x44, "D", "L", 1.0),
        (0x46, "F", "L", 1.0), (0x47, "G", "L", 1.0), (0x48, "H", "R", 1.0),
        (0x4A, "J", "R", 1.0), (0x4B, "K", "R", 1.0), (0x4C, "L", "R", 1.0),
        (0xBA, ";", "R", 1.0), (0x0D, "ENT", "S", 1.6),
    ],
    # Row 3: Shift, Z..M, Space, Arrows (10 keys)
    [
        (0x10, "SHF", "L", 1.6),
        (0x5A, "Z", "L", 1.0), (0x58, "X", "L", 1.0), (0x43, "C", "L", 1.0),
        (0x56, "V", "L", 1.0), (0x42, "B", "L", 1.0),
        (0x20, "SPACE", "S", 2.9),
        (0x4E, "N", "R", 1.0), (0x4D, "M", "R", 1.0),
        (0x27, "→", "R", 1.0),
    ],
]

# Extra keys mapped onto nearest visual keycap so EVERY key on the keyboard lights up the deck!
EXTRA_VK_ALIAS = {
    0x11: (0x10, "CTRL", "L"),   # Ctrl -> Shift cap
    0xA2: (0x10, "CTRL", "L"),
    0xA3: (0x10, "CTRL", "R"),
    0x12: (0x10, "ALT", "L"),    # Alt
    0xA4: (0x10, "ALT", "L"),
    0xA5: (0x10, "ALT", "R"),
    0xA0: (0x10, "SHF", "L"),
    0xA1: (0x10, "SHF", "R"),
    0xC0: (0x1B, "~", "L"),
    0xBD: (0x30, "-", "R"),
    0xBB: (0x08, "=", "R"),
    0xDD: (0xDB, "]", "R"),
    0xDC: (0xDB, "\\", "R"),
    0xDE: (0xBA, "'", "R"),
    0xBC: (0x4D, ",", "R"),
    0xBE: (0x4D, ".", "R"),
    0xBF: (0x27, "/", "R"),
    0x25: (0x27, "←", "R"),
    0x26: (0x27, "↑", "R"),
    0x28: (0x27, "↓", "R"),
    0x2E: (0x08, "DEL", "R"),
    0x70: (0x31, "F1", "L"), 0x71: (0x32, "F2", "L"), 0x72: (0x33, "F3", "L"),
    0x73: (0x34, "F4", "L"), 0x74: (0x35, "F5", "L"), 0x75: (0x36, "F6", "R"),
    0x76: (0x37, "F7", "R"), 0x77: (0x38, "F8", "R"), 0x78: (0x39, "F9", "R"),
    0x79: (0x30, "F10", "R"), 0x7A: (0x30, "F11", "R"), 0x7B: (0x08, "F12", "R"),
    0x5B: (0x10, "WIN", "L"), 0x5C: (0x10, "WIN", "R"),
    0x21: (0x08, "PGU", "R"), 0x22: (0x08, "PGD", "R"),
    0x23: (0x08, "END", "R"), 0x24: (0x08, "HOM", "R"), 0x2D: (0x08, "INS", "R"),
}

ALL_POLL_VKS = {}
for _r in KEY_ROWS_LAYOUT:
    for _vk, _lbl, _side, _w in _r:
        ALL_POLL_VKS[_vk] = (_vk, _lbl, _side)
for _vk, _info in EXTRA_VK_ALIAS.items():
    if _vk not in ALL_POLL_VKS:
        ALL_POLL_VKS[_vk] = _info

ANIM_META = {
    "idle":      (0, 6, 4.0,  True),
    "run_right": (1, 8, 10.5, True),
    "run_left":  (2, 8, 10.5, True),
    "waving":    (3, 4, 5.5,  False),
    "jumping":   (4, 5, 7.5,  False),
    "failed":    (5, 8, 7.5,  False),
    "waiting":   (6, 6, 3.2,  True),
    "working":   (7, 6, 6.0,  True),
    "review":    (8, 6, 4.0,  True),
}


def rgba_to_premul_bgra_bytes(img: Image.Image) -> bytes:
    """Convert PIL RGBA image into Win32 UpdateLayeredWindow premultiplied BGRA bytes."""
    arr = np.asarray(img.convert("RGBA"), dtype=np.uint16)
    a = arr[:, :, 3:4]
    rgb_premul = (arr[:, :, :3] * a + 127) // 255
    bgra = np.empty_like(arr, dtype=np.uint8)
    bgra[:, :, 0] = rgb_premul[:, :, 2]
    bgra[:, :, 1] = rgb_premul[:, :, 1]
    bgra[:, :, 2] = rgb_premul[:, :, 0]
    bgra[:, :, 3] = arr[:, :, 3]
    return bgra.tobytes()


def premul_resize_pil(img: Image.Image, new_w: int, new_h: int) -> Image.Image:
    if img.size == (new_w, new_h):
        return img.convert("RGBA")
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    a = arr[:, :, 3:4] / 255.0
    pm = np.concatenate([arr[:, :, :3] * a, arr[:, :, 3:4]], axis=-1)
    pm_u8 = np.clip(np.round(pm), 0, 255).astype(np.uint8)
    res = np.asarray(
        Image.fromarray(pm_u8, "RGBA").resize((new_w, new_h), Image.Resampling.LANCZOS),
        dtype=np.float32,
    )
    ra = res[:, :, 3:4] / 255.0
    rgb = np.zeros_like(res[:, :, :3])
    valid = ra[:, :, 0] > (2.0 / 255.0)
    rgb[valid] = np.clip(res[:, :, :3][valid] / ra[valid], 0, 255)
    out_a = res[:, :, 3]
    out_a[~valid] = 0.0
    out = np.concatenate([np.round(rgb).astype(np.uint8), np.round(out_a[:, :, None]).astype(np.uint8)], axis=-1)
    return Image.fromarray(out, "RGBA")


def create_hicon_from_pil(rgba_img: Image.Image, size: int = 32) -> HICON:
    """Create a real 32-bit transparent Win32 HICON from a PIL RGBA image."""
    icon_img = premul_resize_pil(rgba_img, size, size)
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


def load_pet_package(path: str):
    """Load manifest + RGBA spritesheet from a .codex-pet ZIP file or unpacked directory."""
    if os.path.isdir(path):
        jpath = os.path.join(path, "pet.json")
        with open(jpath, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        spath = os.path.join(path, manifest.get("spritesheetPath", "spritesheet.webp"))
        sheet = Image.open(spath).convert("RGBA")
    else:
        with zipfile.ZipFile(path, "r") as zf:
            manifest = json.loads(zf.read("pet.json").decode("utf-8"))
            sname = manifest.get("spritesheetPath", "spritesheet.webp")
            sheet = Image.open(BytesIO(zf.read(sname))).convert("RGBA")
    return manifest, sheet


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
            if dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0:
                if cloaked.value != 0:
                    return True
        rc = wintypes.RECT()
        got = False
        if dwmapi is not None:
            if dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rc), ctypes.sizeof(rc)) == 0:
                got = True
        if not got:
            if not user32.GetWindowRect(hwnd, ctypes.byref(rc)):
                return True
        w = rc.right - rc.left
        h = rc.bottom - rc.top
        if w >= min_width and h >= 80 and rc.top >= 10:
            rects.append((rc.left, rc.top, rc.right, rc.bottom))
        return True

    cb = WNDENUMPROC(_cb)
    user32.EnumWindows(cb, 0)
    return rects


def find_landing_surface_y(exclude_hwnd, foot_x: float, foot_y: float, wa_bottom: int, snap_only: bool = False):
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


class DesktopPetApp:
    def __init__(self, pet_path: str):
        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        root = os.path.dirname(self.base_dir)
        if root not in sys.path:
            sys.path.append(root)
        from pet_motion import PetMotion
        self.motion = PetMotion("qingxue", time.perf_counter())
        self.config_path = os.path.join(self.base_dir, "config.json")
        self.cfg = {
            "scale": 1.0,
            "pet_view": "bongo_desk",  # "bongo_desk" (Live2D + hand-drawn desk + big KB/mouse!) or "full_pet" (roaming chibi)
            "desk_skin": "ice",        # "ice", "midnight", "sakura", "matcha", "cafe"
            "outfit_id": "chuxue",     # "chuxue", "qingwan", "maid", "sakura_maid", "zhudeng", "urban", "cyber"
            "auto_patrol": True,
            "eye_tracking": True,
            "always_on_top": True,
            "show_bubbles": True,
            "keymap_enabled": True,   # Bongo-Cat global keyboard & mouse sync
            "bongo_lock": False,      # In full_pet view: lock in typing pose
            "show_keydeck": True,     # In full_pet view: show mini deck
            "move_mode": "free",      # "free" (anywhere + 2D roam), "window" (land on windows/taskbar), "taskbar" (bottom only)
            "pet_path": pet_path,
        }
        self._load_config(pet_path)

        # GDI double-buffer handles (reused cleanly across frames -> zero GDI leaks)
        self.hwnd = None
        self.mem_dc = None
        self.hbitmap = None
        self.dib_bits = None
        self.old_bmp = None
        self.hicon = None
        self.tray_added = False

        # Pet sprite state
        self.manifest = {}
        self.raw_sheet = None
        self.has_look_v2 = True
        self.frames_pil = {}       # (row, col) -> scaled PIL RGBA (CELL_W*s, CELL_H*s)
        self.frames_bgra = {}      # (row, col) -> cached full-canvas premul BGRA bytes (no bubble)
        self.canvas_w = 276
        self.canvas_h = 324
        self.bubble_pad = 64
        self.deck_pad = 52
        self.pet_x_off = 42
        self.scaled_w = CELL_W
        self.scaled_h = CELL_H
        self.foot_y_canvas = self.bubble_pad + FOOT_Y_LOCAL

        # Load fonts for speech bubble & mini Bongo-Cat HUD
        self.font = self._load_font(13)
        self.font_small = self._load_font(10)
        self.font_tiny = self._load_font(9)

        # Bongo-Cat Real-Time Keyboard & Mouse Mapping State
        self.prev_vks_down = set()
        self.prev_lmb = False
        self.prev_rmb = False
        self.key_glow = {}         # visual_vk -> expire_perf_time (legacy 60% mini deck)
        self.desk_key_glow = {}    # exact physical vk -> expire_perf_time (67-key 1:1 custom mechanical keyboard!)
        self.lmb_glow_until = 0.0
        self.rmb_glow_until = 0.0
        self.last_input_t = 0.0    # last keyboard/mouse trigger timestamp
        self.last_key_label = ""
        self.last_key_until = 0.0
        self.bongo_frame = 0       # active Row 7 frame (0..5) driven directly by keystrokes
        self.bongo_alt = 0         # alternates left/right tap frames
        self.tap_bob = 0.0         # snappy vertical spring bounce (0..3.5px) on each hit
        self.total_hits = 0        # session key+click counter
        self.recent_hits = []      # timestamps in last 1.5s for KPS combo meter
        self.last_combo_bubble_t = 0.0
        self.deck_alpha = 0.0      # smooth fade 0..1 for mini keyboard deck

        # Hand-drawn Bongo-Cat Cute Desk Renderer (4x SSAA desk + big KB + gliding wireless mouse!)
        self.bongo_desk = None
        self.desk_expr_override = None
        self.desk_expr_until = 0.0
        self._prev_cursor_xy = (0, 0)
        self._init_bongo_desk()

        # Behavior / Physics state
        self.state = "idle"
        self.state_t = 0.0
        self.next_decision_t = time.perf_counter() + 4.5
        self.patrol_target_x = None
        self.patrol_target_y = None
        self.fall_target_y = None
        self.pos_x = 0.0
        self.pos_y = 0.0
        self.vy = 0.0
        self.falling = False
        self.landing_hold = 0.0

        # Pointer interaction
        self.dragging = False
        self.mouse_down = False
        self.down_screen = (0, 0)
        self.drag_offset = (0, 0)
        self.click_count = 0
        self.last_tick = time.perf_counter()
        self.looking_active = False
        self.look_idx = 0

        # Speech bubble
        self.bubble_text = ""
        self.bubble_until = 0.0
        self.bubble_start = 0.0

        # Cached draw key so static frames don't re-upload unnecessarily
        self._last_render_sig = None

        # Load pet asset & prepare scaled buffers
        self._apply_pet_package(self.cfg["pet_path"])

        # Position cleanly on primary monitor's taskbar right-bottom area
        wa_l, wa_t, wa_r, wa_b = get_work_area_for_point(100, 100)
        self.pos_x = float(wa_r - self.canvas_w - 90)
        self.pos_y = float(wa_b - self.foot_y_canvas)

        # Must hold strong reference to WNDPROC callback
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

    def _load_config(self, cli_pet_path: str):
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                self.cfg.update(saved)
            except Exception:
                pass
        if cli_pet_path and os.path.exists(cli_pet_path):
            self.cfg["pet_path"] = cli_pet_path
        elif not os.path.exists(self.cfg.get("pet_path", "")):
            self.cfg["pet_path"] = cli_pet_path

    def _save_config(self):
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _apply_pet_package(self, path: str):
        self.manifest, self.raw_sheet = load_pet_package(path)
        self.cfg["pet_path"] = path
        self.has_look_v2 = (
            self.manifest.get("spriteVersionNumber", 1) >= 2
            and self.raw_sheet.size[1] >= CELL_H * 11
        )
        self._rebuild_scaled_cache()

        # Build native tray icon from idle Frame 0 face crop
        idle0 = self.raw_sheet.crop((0, 0, CELL_W, CELL_H))
        face_crop = idle0.crop((24, 14, 168, 158))
        new_icon = create_hicon_from_pil(face_crop, 32)
        if new_icon:
            if self.hicon:
                user32.DestroyIcon(self.hicon)
            self.hicon = new_icon
            if self.tray_added:
                self._update_tray_icon(NIM_MODIFY)

    def _init_bongo_desk(self):
        assets_dir = os.path.join(self.base_dir, "bongo_assets")
        if os.path.isdir(assets_dir):
            try:
                if self.base_dir not in sys.path:
                    sys.path.insert(0, self.base_dir)
                from bongo_desk_mode import BongoDeskRenderer
                self.bongo_desk = BongoDeskRenderer(
                    assets_dir, KEY_ROWS_LAYOUT, self.font, self.font_small, self.font_tiny,
                    skin_id=self.cfg.get("desk_skin", "ice"),
                    outfit_id=self.cfg.get("outfit_id", "urban"),
                )
            except Exception:
                self.bongo_desk = None
        if self.bongo_desk is None and self.cfg.get("pet_view") == "bongo_desk":
            self.cfg["pet_view"] = "full_pet"

    def _is_desk_view(self) -> bool:
        return self.cfg.get("pet_view", "bongo_desk") == "bongo_desk" and self.bongo_desk is not None

    def _rebuild_scaled_cache(self):
        old_foot_y = self.foot_y_canvas
        old_cx = self.canvas_w / 2.0

        s = float(self.cfg["scale"])
        if self._is_desk_view():
            self.bongo_desk.set_scale(s)
            self.canvas_w = self.bongo_desk.canvas_w
            self.canvas_h = self.bongo_desk.canvas_h
            self.foot_y_canvas = self.canvas_h - int(round(6 * s))
        else:
            self.scaled_w = max(48, int(round(CELL_W * s)))
            self.scaled_h = max(52, int(round(CELL_H * s)))
            self.bubble_pad = 64
            self.deck_pad = 54
            self.canvas_w = max(self.scaled_w + 24, 276)
            self.canvas_h = self.scaled_h + self.bubble_pad + self.deck_pad
            self.pet_x_off = (self.canvas_w - self.scaled_w) // 2
            self.foot_y_canvas = self.bubble_pad + int(round(FOOT_Y_LOCAL * s))

        # Preserve pet's bottom-center anchor on screen when changing scale or view!
        if self.hwnd is not None:
            self.pos_x += old_cx - (self.canvas_w / 2.0)
            self.pos_y += old_foot_y - self.foot_y_canvas

        if not self._is_desk_view():
            self.frames_pil.clear()
            self.frames_bgra.clear()
            total_rows = 11 if self.has_look_v2 else 9
            row_counts = [6, 8, 8, 4, 5, 8, 6, 6, 6, 8, 8]
            for r in range(total_rows):
                for c in range(row_counts[r]):
                    cell = self.raw_sheet.crop((c * CELL_W, r * CELL_H, (c + 1) * CELL_W, (r + 1) * CELL_H))
                    sc = premul_resize_pil(cell, self.scaled_w, self.scaled_h)
                    self.frames_pil[(r, c)] = sc
                    full = Image.new("RGBA", (self.canvas_w, self.canvas_h), (0, 0, 0, 0))
                    full.paste(sc, (self.pet_x_off, self.bubble_pad))
                    self.frames_bgra[(r, c)] = rgba_to_premul_bgra_bytes(full)

        if self.hwnd is not None:
            self._recreate_dib_buffer()
        self._last_render_sig = None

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
        bmi.bmiHeader.biHeight = -self.canvas_h  # top-down DIB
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
        nid.uID = 101
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = self.hicon or 0
        nid.szTip = "桌面宠物（左键互动 / 右键菜单）"[:127]
        shell32.Shell_NotifyIconW(action, ctypes.byref(nid))

    def show_bubble(self, text: str, duration: float = 3.2):
        if not self.cfg.get("show_bubbles", True):
            return
        now = time.perf_counter()
        self.bubble_text = text
        self.bubble_start = now
        self.bubble_until = now + duration
        self._last_render_sig = None

    def set_state(self, new_state: str, duration_hint: float = None):
        self.state = new_state
        self.state_t = 0.0
        self.looking_active = False
        if duration_hint is not None:
            self.next_decision_t = time.perf_counter() + duration_hint
        self._last_render_sig = None

    def _start_patrol(self, direction: str = None):
        cx = self.pos_x + self.canvas_w / 2.0
        cy = self.pos_y + self.foot_y_canvas - 20
        wa_l, wa_t, wa_r, wa_b = get_work_area_for_point(int(cx), int(cy))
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

    def _poll_global_input(self, now: float):
        """Non-intrusive 60fps global keyboard & mouse state sampler for Bongo-Cat sync."""
        if not self.cfg.get("keymap_enabled", True):
            self.prev_vks_down.clear()
            self.prev_lmb = self.prev_rmb = False
            self.recent_hits.clear()
            self.desk_key_glow.clear()
            return False

        curr_down = set()
        triggered_sides = []
        triggered_label = None

        curr_kps = len(self.recent_hits) / 1.5
        for vk, (vis_vk, lbl, side) in ALL_POLL_VKS.items():
            if user32.GetAsyncKeyState(vk) & 0x8000:
                curr_down.add(vk)
                self.key_glow[vis_vk] = now + 0.16
                self.desk_key_glow[vk] = now + 0.16
                if vk not in self.prev_vks_down:
                    triggered_sides.append(side)
                    triggered_label = lbl
                    if self.bongo_desk is not None:
                        self.bongo_desk.notify_key_hit(vk, side, now, curr_kps)
                elif self.bongo_desk is not None:
                    self.bongo_desk.notify_key_hold(vk, side, now)

        lmb_now = bool(user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
        rmb_now = bool(user32.GetAsyncKeyState(VK_RBUTTON) & 0x8000)
        mouse_triggered = False

        # Only trigger Bongo mouse feedback when clicking outside our own drag interaction
        if lmb_now:
            self.lmb_glow_until = now + 0.16
            if not self.prev_lmb and not self.mouse_down:
                mouse_triggered = True
                if triggered_label is None:
                    triggered_label = "LMB"
                if self.bongo_desk is not None:
                    self.bongo_desk.notify_mouse_click()
        if rmb_now:
            self.rmb_glow_until = now + 0.16
            if not self.prev_rmb and not self.mouse_down:
                mouse_triggered = True
                if triggered_label is None:
                    triggered_label = "RMB"
                if self.bongo_desk is not None:
                    self.bongo_desk.notify_mouse_click()

        self.prev_vks_down = curr_down
        self.prev_lmb = lmb_now
        self.prev_rmb = rmb_now

        # Clean expired key glows
        if self.key_glow:
            expired = [k for k, t in self.key_glow.items() if t < now]
            for k in expired:
                del self.key_glow[k]
        if self.desk_key_glow:
            expired_d = [k for k, t in self.desk_key_glow.items() if t < now]
            for k in expired_d:
                del self.desk_key_glow[k]

        # Count hits & drive crisp Bongo-Cat frame response!
        hit_count = len(triggered_sides) + (1 if mouse_triggered else 0)
        if hit_count > 0:
            self.total_hits += hit_count
            self.last_input_t = now
            self.recent_hits.extend([now] * hit_count)
            if triggered_label:
                self.last_key_label = triggered_label
                self.last_key_until = now + 0.75

            # Map key zone directly to laptop typing poses (Row 7: f0..f5)!
            # - Enter / Space ('S'): decisive index-finger smash (f3) + punchier bounce!
            # - Left-hand keys ('L'): alternating left-side tap (f1 / f4)
            # - Right-hand keys ('R') or Mouse: brisk right-side / sparkle tap (f2 / f4)
            self.bongo_alt = (self.bongo_alt + 1) % 2
            if "S" in triggered_sides:
                self.bongo_frame = 3
                self.tap_bob = 3.5
            elif "L" in triggered_sides and "R" not in triggered_sides:
                self.bongo_frame = 1 if self.bongo_alt == 0 else 4
                self.tap_bob = 2.4
            elif "R" in triggered_sides:
                self.bongo_frame = 2 if self.bongo_alt == 0 else 4
                self.tap_bob = 2.4
            else:
                # Mouse click feedback
                self.bongo_frame = 2 if self.bongo_alt == 0 else 1
                self.tap_bob = 1.8

            # If user starts typing while she's patrolling or resting, smoothly bring her into typing sync!
            if not self.dragging and not self.falling and (len(triggered_sides) > 0 or self.cfg.get("bongo_lock", False)):
                if self.state in ("run_left", "run_right"):
                    self.patrol_target_x = None
                    self.patrol_target_y = None
                    self.state = "idle"

            # High-speed typing combo cheer (rate-limited to once per 25s)
            self.recent_hits = [t for t in self.recent_hits if now - t <= 1.5]
            kps = len(self.recent_hits) / 1.5
            if kps >= 6.5 and (now - self.last_combo_bubble_t) > 25.0 and not self.bubble_text:
                self.last_combo_bubble_t = now
                self.show_bubble(random.choice(LINES_COMBO), 2.8)
            return True

        # Decay recent_hits window
        if self.recent_hits:
            self.recent_hits = [t for t in self.recent_hits if now - t <= 1.5]
        return False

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

                glow_exp = self.key_glow.get(vk, 0.0)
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
        d.line([(div_x, y0 + 6), (div_x, y1 - 6)], fill=(125, 206, 248, int(round(80 * deck_alpha))), width=1)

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
        l_glow = max(0.0, min(1.0, (self.lmb_glow_until - now) / 0.16)) if self.lmb_glow_until > now else 0.0
        if l_glow > 0.05:
            d.rounded_rectangle(
                [mx0 + 1, my0 + 1, mid_x - 1, split_y],
                radius=4,
                fill=(120, 222, 255, int(round(240 * l_glow * deck_alpha))),
            )
        # Right button glow
        r_glow = max(0.0, min(1.0, (self.rmb_glow_until - now) / 0.16)) if self.rmb_glow_until > now else 0.0
        if r_glow > 0.05:
            d.rounded_rectangle(
                [mid_x + 1, my0 + 1, mx1 - 1, split_y],
                radius=4,
                fill=(155, 232, 255, int(round(240 * r_glow * deck_alpha))),
            )
        # Mouse button divider & tiny scroll wheel
        d.line([(mx0 + 2, split_y), (mx1 - 2, split_y)], fill=(125, 206, 248, int(round(130 * deck_alpha))), width=1)
        d.line([(mid_x, my0 + 2), (mid_x, split_y)], fill=(125, 206, 248, int(round(130 * deck_alpha))), width=1)
        d.rounded_rectangle([mid_x - 1, my0 + 4, mid_x + 1, my0 + 9], radius=1, fill=(220, 245, 255, int(round(210 * deck_alpha))))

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
        d.rounded_rectangle([bar_x0, bar_y0, bar_x0 + bar_w, bar_y0 + 3], radius=1, fill=(32, 48, 72, int(round(200 * deck_alpha))))
        fill_ratio = min(1.0, kps / 8.0)
        if fill_ratio > 0.02:
            fw = max(3, int(round(bar_w * fill_ratio)))
            bar_col = (180, 242, 255, int(round(245 * deck_alpha))) if fill_ratio > 0.7 else (96, 205, 255, int(round(235 * deck_alpha)))
            d.rounded_rectangle([bar_x0, bar_y0, bar_x0 + fw, bar_y0 + 3], radius=1, fill=bar_col)

    def _compose_dynamic_frame(self, row: int, col: int, bubble_alpha: float, deck_alpha: float, now: float, dy_bob: int = 0) -> bytes:
        full = Image.new("RGBA", (self.canvas_w, self.canvas_h), (0, 0, 0, 0))
        sprite = self.frames_pil[(row, col)]
        full.paste(sprite, (self.pet_x_off, self.bubble_pad + dy_bob))

        overlay = Image.new("RGBA", (self.canvas_w, self.canvas_h), (0, 0, 0, 0))
        if deck_alpha > 0.02:
            self._draw_bongo_deck(overlay, now, deck_alpha)

        if self.bubble_text and bubble_alpha > 0.02:
            d = ImageDraw.Draw(overlay)
            text = self.bubble_text
            bbox = d.textbbox((0, 0), text, font=self.font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            pad_x, pad_y = 12, 7
            bw = min(self.canvas_w - 8, tw + pad_x * 2)
            bh = th + pad_y * 2
            bx0 = (self.canvas_w - bw) // 2
            by1 = self.bubble_pad - 6 + dy_bob
            by0 = max(2, by1 - bh)

            a_bg = int(round(226 * bubble_alpha))
            a_border = int(round(190 * bubble_alpha))
            a_txt = int(round(252 * bubble_alpha))

            d.rounded_rectangle(
                [bx0, by0, bx0 + bw, by1],
                radius=11,
                fill=(19, 30, 48, a_bg),
                outline=(135, 208, 245, a_border),
                width=1,
            )
            cx = self.canvas_w // 2
            d.polygon(
                [(cx - 5, by1 - 1), (cx + 5, by1 - 1), (cx, by1 + 5)],
                fill=(19, 30, 48, a_bg),
            )
            d.line([(cx - 5, by1), (cx, by1 + 5), (cx + 5, by1)], fill=(135, 208, 245, a_border), width=1)
            tx = bx0 + (bw - tw) // 2 - bbox[0]
            ty = by0 + (bh - th) // 2 - bbox[1]
            d.text((tx, ty), text, font=self.font, fill=(238, 247, 255, a_txt))

        full = Image.alpha_composite(full, overlay)
        return rgba_to_premul_bgra_bytes(full)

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
        self.state_t += dt

        # 0. Poll global keyboard & mouse input for instant Bongo-Cat response
        self._poll_global_input(now)
        if self.tap_bob > 0.01:
            self.tap_bob = max(0.0, self.tap_bob - dt * 34.0)
        else:
            self.tap_bob = 0.0

        # Speech bubble alpha calculation (shared across both views)
        bubble_alpha = 0.0
        if self.bubble_text and now < self.bubble_until:
            fade_in = min(1.0, (now - self.bubble_start) / 0.18)
            fade_out = min(1.0, (self.bubble_until - now) / 0.35)
            bubble_alpha = max(0.0, min(fade_in, fade_out))
        elif self.bubble_text:
            self.bubble_text = ""

        desk = self._is_desk_view()
        pt = POINT()
        point = (pt.x, pt.y) if user32.GetCursorPos(ctypes.byref(pt)) else None
        moved = bool(point and math.dist(point, self._prev_cursor_xy) > 3)
        if moved:
            self._prev_cursor_xy = point
        self.motion.update(self, now, dt, point, moved, desk)
        look_tx, look_ty = 0.0, 0.0
        if desk:
            if point:
                wa_l, wa_t, wa_r, wa_b = get_work_area_for_point(pt.x, pt.y)
                nx = (pt.x - wa_l) / max(1.0, float(wa_r - wa_l))
                ny = (pt.y - wa_t) / max(1.0, float(wa_b - wa_t))
                self.bongo_desk.update_cursor_norm(nx, ny, moved, dt)
                # Compute smooth relative cursor vector from head for 2.5D Live2D eye/head tracking!
                head_x = self.pos_x + self.canvas_w * 0.51
                head_y = self.pos_y + 150.0 * self.cfg["scale"]
                look_tx = max(-1.0, min(1.0, (pt.x - head_x) / 480.0))
                look_ty = max(-1.0, min(1.0, (pt.y - head_y) / 360.0))

            kps = len(self.recent_hits) / 1.5
            forced_expr = self.desk_expr_override if (self.desk_expr_override and now < self.desk_expr_until) else None
            look_tx, look_ty = self.motion.gaze(look_tx, look_ty, self.cfg.get("eye_tracking", True))
            forced_expr = self.motion.expression or forced_expr
            talking = bool(self.bubble_text and bubble_alpha > 0.35)

            # Advance continuous 60fps Live2D breathing, 2.5D parallax, floating irises, eyelids, crystal & real-hand tracking!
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
            return

        # === VIEW 2: Full-Body Roaming Chibi Desktop Pet ===

        bongo_lock = bool(self.cfg.get("bongo_lock", False))
        keymap_on = bool(self.cfg.get("keymap_enabled", True))
        since_input = now - self.last_input_t if self.last_input_t > 0 else 999.0
        typing_recent = keymap_on and (since_input < 2.8)
        bongo_active = (bongo_lock and keymap_on) or (
            typing_recent and self.state not in ("waving", "jumping", "failed")
        )

        # Smooth fade for the frosted mini mechanical keyboard & mouse deck
        want_deck = bool(self.cfg.get("show_keydeck", True)) and keymap_on and (
            bongo_lock or (since_input < 3.4)
        )
        if want_deck:
            self.deck_alpha = min(1.0, self.deck_alpha + dt * 7.5)
        else:
            self.deck_alpha = max(0.0, self.deck_alpha - dt * 4.0)

        dy_bob = 0

        # 1. Handle Dragging / Gravity Physics
        if self.dragging:
            # Show cute lifted dangling frame (jumping f1 / f3 gentle oscillation)
            row, col = 4, (1 if int(now * 4) % 2 == 0 else 3)
        elif self.falling:
            self.vy += 2200.0 * dt
            self.pos_y += self.vy * dt
            cx = self.pos_x + self.canvas_w / 2.0
            cy = self.pos_y + self.foot_y_canvas
            _, _, _, wa_b = get_work_area_for_point(int(cx), int(cy))
            target_y = self.fall_target_y if self.fall_target_y is not None else float(wa_b - self.foot_y_canvas)
            if self.pos_y >= target_y:
                self.pos_y = target_y
                self.vy = 0.0
                self.falling = False
                self.fall_target_y = None
                self.landing_hold = 0.22
                row, col = 4, 4  # cushioned landing squash!
            else:
                row, col = 4, 3  # mid-air descent
        elif self.landing_hold > 0.0:
            self.landing_hold = max(0.0, self.landing_hold - dt)
            row, col = 4, 4
            if self.landing_hold == 0.0:
                self.set_state("idle", random.uniform(4.5, 8.0))
        elif bongo_active:
            # Bongo-Cat Real-Time Sync: hands rest cleanly on f0/f5 when paused, snap instantly to tap pose on keystroke!
            row = 7
            if since_input < 0.22:
                col = self.bongo_frame
                dy_bob = int(round(self.tap_bob))
            else:
                # Subtle composed rest poised over laptop (alternates gently f0 <-> f5 every ~1.2s)
                col = 0 if (int(now * 0.85) % 2 == 0) else 5
            # Reset autonomous patrol timer so she doesn't immediately run away mid-typing
            self.next_decision_t = max(self.next_decision_t, now + 4.0)
        else:
            # 2. Check live 16-dir global cursor eye-tracking (when resting & V2 atlas)
            use_look = False
            if (self.has_look_v2 and self.cfg.get("eye_tracking", True)
                    and self.state in ("idle", "waiting") and now - self.motion.last_activity < 3.5):
                if point:
                    head_x = self.pos_x + self.canvas_w / 2.0
                    head_y = self.pos_y + self.bubble_pad + self.scaled_h * 0.36
                    dx = pt.x - head_x
                    dy = pt.y - head_y
                    dist = math.hypot(dx, dy)
                    enter_r = 420.0 * self.cfg["scale"]
                    exit_r = 480.0 * self.cfg["scale"]
                    if (not self.looking_active and 26.0 < dist < enter_r) or (self.looking_active and 18.0 < dist < exit_r):
                        self.looking_active = True
                        deg = math.degrees(math.atan2(dx, -dy))
                        if deg < 0:
                            deg += 360.0
                        self.look_idx = int(round(deg / 22.5)) % 16
                        use_look = True
                    else:
                        self.looking_active = False

            if use_look:
                row = 9 if self.look_idx < 8 else 10
                col = self.look_idx % 8
            else:
                # 3. Standard Animation & Patrol Step
                row, count, fps, loops = ANIM_META.get(self.state, (0, 6, 4.0, True))
                raw_frame = int(self.state_t * fps)

                if self.state in ("run_right", "run_left"):
                    speed = 148.0 * self.cfg["scale"]
                    step = speed * dt
                    mode = self.cfg.get("move_mode", "free")

                    if self.patrol_target_x is not None:
                        tx = self.patrol_target_x
                        ty = self.patrol_target_y if self.patrol_target_y is not None else self.pos_y
                        vx = tx - self.pos_x
                        vy = (ty - self.pos_y) if mode == "free" else 0.0
                        dist = math.hypot(vx, vy)
                        if dist <= step + 1.0:
                            self.pos_x = tx
                            if mode == "free":
                                self.pos_y = ty
                            self.patrol_target_x = None
                            self.patrol_target_y = None
                            self._choose_next_autonomous_state()
                        else:
                            self.pos_x += (vx / dist) * step
                            if mode == "free":
                                self.pos_y += (vy / dist) * step
                    else:
                        self.pos_x += step if self.state == "run_right" else -step

                    # Keep within active monitor work area
                    cx = self.pos_x + self.canvas_w / 2.0
                    cy = self.pos_y + self.foot_y_canvas - 20
                    wa_l, wa_t, wa_r, wa_b = get_work_area_for_point(int(cx), int(cy))
                    if self.pos_x < wa_l + 8:
                        self.pos_x = float(wa_l + 8)
                        self._start_patrol("right")
                    elif self.pos_x > wa_r - self.canvas_w - 8:
                        self.pos_x = float(wa_r - self.canvas_w - 8)
                        self._start_patrol("left")
                    if mode == "taskbar":
                        self.pos_y = float(wa_b - self.foot_y_canvas)
                    else:
                        self.pos_y = min(float(wa_b - self.foot_y_canvas), max(float(wa_t + 8), self.pos_y))
                    row, count, fps, loops = ANIM_META.get(self.state, (0, 6, 4.0, True))
                    col = int(self.state_t * fps) % count
                elif not loops:
                    if raw_frame >= count:
                        self.set_state("idle", random.uniform(4.5, 8.5))
                        row, col = 0, 0
                    else:
                        col = raw_frame
                else:
                    col = raw_frame % count
                    if now >= self.next_decision_t:
                        self._choose_next_autonomous_state()
                        row, count, fps, _ = ANIM_META.get(self.state, (0, 6, 4.0, True))
                        col = 0

        # 4. (bubble_alpha already computed above)

        # 5. Render only if position, frame, bubble, or active key glow changed
        glow_sig = None
        if self.deck_alpha > 0.02:
            glow_sig = (
                int(round(self.deck_alpha * 20)),
                tuple(sorted((k, int((t - now) * 18)) for k, t in self.key_glow.items() if t > now)),
                int((self.lmb_glow_until - now) * 18) if self.lmb_glow_until > now else 0,
                int((self.rmb_glow_until - now) * 18) if self.rmb_glow_until > now else 0,
                self.last_key_label if now < self.last_key_until else "",
                self.total_hits,
                len(self.recent_hits),
            )
        sig = (
            row, col, dy_bob,
            int(round(self.pos_x)), int(round(self.pos_y)),
            self.bubble_text, int(round(bubble_alpha * 30)),
            glow_sig,
        )
        if sig != self._last_render_sig:
            self._last_render_sig = sig
            if bubble_alpha > 0.02 or self.deck_alpha > 0.02 or dy_bob != 0:
                bgra = self._compose_dynamic_frame(row, col, bubble_alpha, self.deck_alpha, now, dy_bob)
            else:
                bgra = self.frames_bgra[(row, col)]
            self._upload_layered(bgra)

    def _show_context_menu(self):
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))

        menu = user32.CreatePopupMenu()
        act_menu = user32.CreatePopupMenu()
        user32.AppendMenuW(act_menu, MF_STRING, IDM_STATE_IDLE, "待机 · 喝冰美式")
        user32.AppendMenuW(act_menu, MF_STRING, IDM_STATE_WAVE, "招手眨眼")
        user32.AppendMenuW(act_menu, MF_STRING, IDM_STATE_JUMP, "开心起跳")
        user32.AppendMenuW(act_menu, MF_STRING, IDM_STATE_FAILED, "结霜跺脚炸毛")
        user32.AppendMenuW(act_menu, MF_STRING, IDM_STATE_WAIT, "插兜叹气等待")
        user32.AppendMenuW(act_menu, MF_STRING, IDM_STATE_WORK, "敲电脑干活")
        user32.AppendMenuW(act_menu, MF_STRING, IDM_STATE_REVIEW, "放大镜核对")
        user32.AppendMenuW(act_menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(act_menu, MF_STRING, IDM_PATROL_NOW, "立刻巡逻走一圈")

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

        mode_menu = user32.CreatePopupMenu()
        cur_mode = self.cfg.get("move_mode", "free")
        for mid, mval, label in (
            (IDM_MODE_FREE,    "free",    "自由桌面（放哪停哪 · 全屏 2D 漫游）"),
            (IDM_MODE_WINDOW,  "window",  "重力停靠（可落到任意窗口顶边 / 任务栏）"),
            (IDM_MODE_TASKBAR, "taskbar", "仅在任务栏底部巡逻"),
        ):
            flag = MF_STRING | (MF_CHECKED if cur_mode == mval else MF_UNCHECKED)
            user32.AppendMenuW(mode_menu, flag, mid, label)

        bongo_menu = user32.CreatePopupMenu()
        for mid, key, label in (
            (IDM_TOGGLE_KEYMAP, "keymap_enabled", "开启全局键鼠实时映射（BongoCat）"),
            (IDM_TOGGLE_BONGO_LOCK, "bongo_lock", "锁定常驻打字陪伴（不乱跑 + 常亮键鼠盘）"),
            (IDM_TOGGLE_KEYDECK, "show_keydeck", "显示脚下迷你发光键盘/鼠标盘"),
        ):
            flag = MF_STRING | (MF_CHECKED if self.cfg.get(key, False) else MF_UNCHECKED)
            user32.AppendMenuW(bongo_menu, flag, mid, label)
        user32.AppendMenuW(bongo_menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(bongo_menu, MF_STRING, IDM_RESET_HITS, f"清零本次敲击计数（当前 ❄{self.total_hits}）")

        view_menu = user32.CreatePopupMenu()
        is_desk = self._is_desk_view()
        user32.AppendMenuW(
            view_menu, MF_STRING | (MF_CHECKED if is_desk else MF_UNCHECKED),
            IDM_VIEW_BONGO_DESK, "⌨ BongoCat 手绘桌台（大键盘 + 独立大鼠标）",
        )
        user32.AppendMenuW(
            view_menu, MF_STRING | (MF_CHECKED if not is_desk else MF_UNCHECKED),
            IDM_VIEW_FULL_PET, "❄ 自由全身桌宠（漫游 / 跳跃 / 16 向眼神追踪）",
        )

        outfit_menu = user32.CreatePopupMenu()
        cur_outfit = self.cfg.get("outfit_id", "chuxue")
        for mid, oid, label in (
            (IDM_OUTFIT_CHUXUE,      "chuxue",      "🧶 初雪 · 露肩麻花针织毛衣（官方初雪）"),
            (IDM_OUTFIT_QINGWAN,     "qingwan",     "⛵ 晴湾 · 冰蓝水手服 JK（海军领 + 蝴蝶结）"),
            (IDM_OUTFIT_MAID,        "maid",        "🖤 雪域女仆装（蕾丝女仆发箍 + 荷叶围裙）"),
            (IDM_OUTFIT_SAKURA_MAID, "sakura_maid", "🌸 樱雪草莓女仆装（莓果裙 + 樱粉发箍）"),
            (IDM_OUTFIT_ZHUDENG,     "zhudeng",     "🏮 朱灯 · 国风红金冬袄（盘扣 + 白毛领）"),
            (IDM_OUTFIT_URBAN,       "urban",       "❄ 冰咖啡 · 都市白蓝飞行夹克（经典原装）"),
            (IDM_OUTFIT_CYBER,       "cyber",       "🌙 极夜黑青机能夹克（黑 × 霓虹青）"),
        ):
            flag = MF_STRING | (MF_CHECKED if cur_outfit == oid else MF_UNCHECKED)
            user32.AppendMenuW(outfit_menu, flag, mid, label)
        user32.AppendMenuW(outfit_menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(outfit_menu, MF_STRING, IDM_OUTFIT_NEXT, "✨ 一键换下一套穿搭（衣服 + 桌台联动）")

        skin_menu = user32.CreatePopupMenu()
        cur_skin = self.cfg.get("desk_skin", "ice")
        for mid, sid, label in (
            (IDM_SKIN_ICE,      "ice",      "❄ 雪中客 · 冰晶蓝（冰美式）"),
            (IDM_SKIN_MIDNIGHT, "midnight", "🌙 极夜霓虹 · 暗黑电竞（冷萃黑咖）"),
            (IDM_SKIN_SAKURA,   "sakura",   "🌸 樱雪初晴 · 柔粉奶油（草莓奶昔）"),
            (IDM_SKIN_MATCHA,   "matcha",   "🍵 抹茶拿铁 · 奶油绿（冰抹茶）"),
            (IDM_SKIN_CAFE,     "cafe",     "☕ 冬日暖咖 · 焦糖原木（焦糖拿铁）"),
        ):
            flag = MF_STRING | (MF_CHECKED if cur_skin == sid else MF_UNCHECKED)
            user32.AppendMenuW(skin_menu, flag, mid, label)
        user32.AppendMenuW(skin_menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(skin_menu, MF_STRING, IDM_SKIN_NEXT, "一键换下一套桌台皮肤")

        user32.AppendMenuW(menu, MF_POPUP, ctypes.cast(view_menu, ctypes.c_void_p).value, "✨ 桌宠形态切换")
        if is_desk:
            user32.AppendMenuW(menu, MF_POPUP, ctypes.cast(outfit_menu, ctypes.c_void_p).value, "👗 角色换装衣橱（7 套实装）")
            user32.AppendMenuW(menu, MF_POPUP, ctypes.cast(skin_menu, ctypes.c_void_p).value, "🎨 桌台 / 键盘 / 鼠标换肤")
        user32.AppendMenuW(menu, MF_POPUP, ctypes.cast(bongo_menu, ctypes.c_void_p).value, "⌨ BongoCat 键鼠映射")
        if not is_desk:
            user32.AppendMenuW(menu, MF_POPUP, ctypes.cast(act_menu, ctypes.c_void_p).value, "❄ 桌宠动作")
            user32.AppendMenuW(menu, MF_POPUP, ctypes.cast(mode_menu, ctypes.c_void_p).value, "活动范围 / 停放模式")
        user32.AppendMenuW(menu, MF_POPUP, ctypes.cast(scale_menu, ctypes.c_void_p).value, "显示大小")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)

        for mid, key, label in (
            (IDM_TOGGLE_PATROL, "auto_patrol", "自动巡逻漫游"),
            (IDM_TOGGLE_EYE, "eye_tracking", "16 向眼神追踪鼠标"),
            (IDM_TOGGLE_BUBBLE, "show_bubbles", "傲娇气泡台词"),
            (IDM_TOGGLE_TOPMOST, "always_on_top", "窗口始终置顶"),
        ):
            flag = MF_STRING | (MF_CHECKED if self.cfg.get(key, True) else MF_UNCHECKED)
            user32.AppendMenuW(menu, flag, mid, label)

        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, IDM_HOME, "回到任务栏右下角")
        user32.AppendMenuW(menu, MF_STRING, IDM_LOAD_PET, "导入其他 .codex-pet...")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, IDM_EXIT, "退出桌宠")

        user32.SetForegroundWindow(self.hwnd)
        cmd = user32.TrackPopupMenu(
            menu, TPM_LEFTALIGN | TPM_BOTTOMALIGN | TPM_RIGHTBUTTON | TPM_RETURNCMD,
            pt.x, pt.y, 0, self.hwnd, None,
        )
        user32.DestroyMenu(menu)
        if cmd:
            self._handle_command(cmd)

    def _pick_codex_pet_file(self):
        buf = ctypes.create_unicode_buffer(1024)
        ofn = OPENFILENAMEW()
        ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
        ofn.hwndOwner = self.hwnd
        ofn.lpstrFilter = "Codex Pet (*.codex-pet)\0*.codex-pet\0All Files (*.*)\0*.*\0\0"
        ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
        ofn.nMaxFile = 1024
        ofn.lpstrInitialDir = self.base_dir
        ofn.lpstrTitle = "选择 .codex-pet 桌宠包"
        ofn.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR
        if comdlg32.GetOpenFileNameW(ctypes.byref(ofn)):
            chosen = buf.value
            if chosen and os.path.exists(chosen):
                try:
                    self._apply_pet_package(chosen)
                    self._save_config()
                    self.set_state("waving", 2.0)
                    self.show_bubble(f"已切换桌宠：{self.manifest.get('displayName', 'Pet')}", 2.8)
                except Exception as e:
                    self.show_bubble(f"加载失败：{e}", 3.5)

    def _apply_topmost(self):
        z = HWND_TOPMOST if self.cfg.get("always_on_top", True) else HWND_NOTOPMOST
        user32.SetWindowPos(self.hwnd, z, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def _handle_command(self, cmd: int):
        # DeskVibe life events are transient in both desk and patrol views.
        if 5001 <= cmd <= 5005:
            self.motion.play({5001: "pat", 5003: "hello", 5005: "hello"}.get(cmd, "notice"), time.perf_counter())
            state, expression, line = {
                5001: ("waving", "wink", "再摸一下就好啦。"),
                5002: ("working", "focus", "开工！一会儿见。"),
                5003: ("jumping", "happy", "领到工资啦！"),
                5004: ("waving", "happy", "好吃！元气恢复～"),
                5005: ("jumping", "wink", "这份礼物我会珍藏的！"),
            }[cmd]
            if not self._is_desk_view():
                self.set_state(state, 3.0)
            else:
                self.desk_expr_override = expression
                self.desk_expr_until = time.perf_counter() + 2.5
            self.show_bubble(line, 2.8)
            return
        if cmd == IDM_STATE_IDLE:
            self.set_state("idle", 12.0)
        elif cmd == IDM_STATE_WAVE:
            self.set_state("waving", 2.0)
            self.show_bubble(random.choice(LINES_CLICK), 2.8)
        elif cmd == IDM_STATE_JUMP:
            self.set_state("jumping", 2.0)
        elif cmd == IDM_STATE_FAILED:
            self.set_state("failed", 2.5)
            self.show_bubble(random.choice(LINES_DOUBLE_CLICK), 3.0)
        elif cmd == IDM_STATE_WAIT:
            self.set_state("waiting", 8.0)
        elif cmd == IDM_STATE_WORK:
            self.set_state("working", 10.0)
            self.show_bubble(random.choice(LINES_WORK), 2.8)
        elif cmd == IDM_STATE_REVIEW:
            self.set_state("review", 8.0)
        elif cmd == IDM_PATROL_NOW:
            self._start_patrol()
        elif cmd == IDM_TOGGLE_PATROL:
            self.cfg["auto_patrol"] = not self.cfg.get("auto_patrol", True)
            if not self.cfg["auto_patrol"] and self.state in ("run_left", "run_right"):
                self.set_state("idle", 8.0)
            self._save_config()
        elif cmd == IDM_TOGGLE_EYE:
            self.cfg["eye_tracking"] = not self.cfg.get("eye_tracking", True)
            self.looking_active = False
            self._save_config()
        elif cmd == IDM_TOGGLE_BUBBLE:
            self.cfg["show_bubbles"] = not self.cfg.get("show_bubbles", True)
            if not self.cfg["show_bubbles"]:
                self.bubble_text = ""
            self._save_config()
        elif cmd == IDM_TOGGLE_KEYMAP:
            self.cfg["keymap_enabled"] = not self.cfg.get("keymap_enabled", True)
            if self.cfg["keymap_enabled"]:
                self.show_bubble("键鼠映射已开启，快敲键盘试试！", 2.4)
            else:
                self.deck_alpha = 0.0
                self.show_bubble("键鼠映射已关闭。", 2.0)
            self._save_config()
        elif cmd == IDM_TOGGLE_BONGO_LOCK:
            self.cfg["bongo_lock"] = not self.cfg.get("bongo_lock", False)
            if self.cfg["bongo_lock"]:
                self.cfg["keymap_enabled"] = True
                self.patrol_target_x = None
                self.patrol_target_y = None
                self.show_bubble("已锁定 BongoCat 打字陪伴模式！", 2.5)
            else:
                self.show_bubble("已解除锁定，恢复自由漫游。", 2.2)
            self._save_config()
        elif cmd == IDM_TOGGLE_KEYDECK:
            self.cfg["show_keydeck"] = not self.cfg.get("show_keydeck", True)
            if not self.cfg["show_keydeck"]:
                self.deck_alpha = 0.0
            self._save_config()
        elif cmd in (IDM_VIEW_BONGO_DESK, IDM_VIEW_FULL_PET):
            target_view = "bongo_desk" if cmd == IDM_VIEW_BONGO_DESK else "full_pet"
            if target_view == "bongo_desk" and self.bongo_desk is None:
                self.show_bubble("未找到手绘桌台素材目录。", 2.5)
                return
            self.cfg["pet_view"] = target_view
            self.falling = False
            self.patrol_target_x = None
            self.patrol_target_y = None
            self._rebuild_scaled_cache()
            # Keep safely inside current screen bounds
            cx = self.pos_x + self.canvas_w / 2.0
            cy = self.pos_y + self.canvas_h / 2.0
            wa_l, wa_t, wa_r, wa_b = get_work_area_for_point(int(cx), int(cy))
            self.pos_x = min(float(wa_r - self.canvas_w - 12), max(float(wa_l + 12), self.pos_x))
            self.pos_y = min(float(wa_b - self.foot_y_canvas), max(float(wa_t + 8), self.pos_y))
            self._save_config()
            if target_view == "bongo_desk":
                self.show_bubble("手绘桌台就位！打字或晃鼠标试试看。", 2.8)
            else:
                self.set_state("waving", 2.0)
                self.show_bubble("切回自由全身桌宠模式！", 2.4)
        elif cmd in (IDM_SKIN_ICE, IDM_SKIN_MIDNIGHT, IDM_SKIN_SAKURA, IDM_SKIN_MATCHA, IDM_SKIN_CAFE, IDM_SKIN_NEXT):
            order = ["ice", "midnight", "sakura", "matcha", "cafe"]
            smap = {
                IDM_SKIN_ICE: "ice",
                IDM_SKIN_MIDNIGHT: "midnight",
                IDM_SKIN_SAKURA: "sakura",
                IDM_SKIN_MATCHA: "matcha",
                IDM_SKIN_CAFE: "cafe",
            }
            if cmd == IDM_SKIN_NEXT:
                cur = self.cfg.get("desk_skin", "ice")
                new_skin = order[(order.index(cur) + 1) % len(order)] if cur in order else "ice"
            else:
                new_skin = smap[cmd]
            self.cfg["desk_skin"] = new_skin
            if self.bongo_desk is not None:
                self.bongo_desk.set_skin(new_skin)
            self._save_config()
            skin_names = {
                "ice": "雪中客 · 冰晶蓝", "midnight": "极夜霓虹 · 暗黑电竞",
                "sakura": "樱雪初晴 · 柔粉奶油", "matcha": "抹茶拿铁 · 奶油绿", "cafe": "冬日暖咖 · 焦糖原木",
            }
            self.desk_expr_override = "wink"
            self.desk_expr_until = time.perf_counter() + 1.5
            self.show_bubble(f"已换桌台：{skin_names[new_skin]}！", 2.4)
        elif cmd in (
            IDM_OUTFIT_CHUXUE, IDM_OUTFIT_QINGWAN, IDM_OUTFIT_MAID,
            IDM_OUTFIT_SAKURA_MAID, IDM_OUTFIT_ZHUDENG, IDM_OUTFIT_URBAN,
            IDM_OUTFIT_CYBER, IDM_OUTFIT_NEXT,
        ):
            o_order = ["chuxue", "qingwan", "maid", "sakura_maid", "zhudeng", "urban", "cyber"]
            omap = {
                IDM_OUTFIT_CHUXUE:      "chuxue",
                IDM_OUTFIT_QINGWAN:     "qingwan",
                IDM_OUTFIT_MAID:        "maid",
                IDM_OUTFIT_SAKURA_MAID: "sakura_maid",
                IDM_OUTFIT_ZHUDENG:     "zhudeng",
                IDM_OUTFIT_URBAN:       "urban",
                IDM_OUTFIT_CYBER:       "cyber",
            }
            if cmd == IDM_OUTFIT_NEXT:
                cur = self.cfg.get("outfit_id", "chuxue")
                new_o = o_order[(o_order.index(cur) + 1) % len(o_order)] if cur in o_order else "chuxue"
                pair_skin = {
                    "chuxue": "ice", "qingwan": "ice", "maid": "midnight",
                    "sakura_maid": "sakura", "zhudeng": "cafe", "urban": "ice", "cyber": "midnight",
                }[new_o]
                self.cfg["desk_skin"] = pair_skin
                if self.bongo_desk is not None:
                    self.bongo_desk.set_skin(pair_skin)
            else:
                new_o = omap[cmd]
            self.cfg["outfit_id"] = new_o
            if self.bongo_desk is not None:
                self.bongo_desk.set_outfit(new_o)
            self._save_config()
            olines = {
                "chuxue":      "初雪这套露肩毛衣挺暖和的，你写代码别着凉。",
                "qingwan":     "晴湾水手服换好啦，马尾蝴蝶结没歪吧？",
                "maid":        "……才不是为了伺候你才穿女仆装的，别盯着看！",
                "sakura_maid": "樱粉女仆装……哼，偶尔甜一点也不坏。",
                "zhudeng":     "朱灯冬袄的毛领很软吧？难得穿给你看的。",
                "urban":       "还是这件冰咖啡夹克最顺手。",
                "cyber":       "极夜机能装就位，今晚继续通宵？",
            }
            self.desk_expr_override = "wink"
            self.desk_expr_until = time.perf_counter() + 1.8
            self.show_bubble(olines[new_o], 2.8)
        elif cmd == IDM_RESET_HITS:
            self.total_hits = 0
            self.show_bubble("敲击计数已归零。", 2.0)
        elif cmd in (IDM_MODE_FREE, IDM_MODE_WINDOW, IDM_MODE_TASKBAR):
            mode_map = {
                IDM_MODE_FREE: "free",
                IDM_MODE_WINDOW: "window",
                IDM_MODE_TASKBAR: "taskbar",
            }
            new_mode = mode_map[cmd]
            self.cfg["move_mode"] = new_mode
            self.patrol_target_x = None
            self.patrol_target_y = None
            if new_mode == "taskbar":
                cx = self.pos_x + self.canvas_w / 2.0
                cy = self.pos_y + self.foot_y_canvas
                _, _, _, wa_b = get_work_area_for_point(int(cx), int(cy))
                self.fall_target_y = float(wa_b - self.foot_y_canvas)
                if self.pos_y < self.fall_target_y - 4:
                    self.falling = True
                    self.vy = 0.0
                self.show_bubble("已切换：任务栏底部巡逻。", 2.2)
            elif new_mode == "window":
                cx = self.pos_x + self.canvas_w / 2.0
                cy = self.pos_y + self.foot_y_canvas
                _, _, _, wa_b = get_work_area_for_point(int(cx), int(cy))
                surf_y = find_landing_surface_y(self.hwnd, cx, cy, wa_b, snap_only=False)
                self.fall_target_y = float(surf_y - self.foot_y_canvas)
                if self.pos_y < self.fall_target_y - 4:
                    self.falling = True
                    self.vy = 0.0
                self.show_bubble("已切换：可落到窗口顶边。", 2.2)
            else:
                self.falling = False
                self.fall_target_y = None
                self.show_bubble("已切换：自由桌面，放哪停哪！", 2.2)
            self._save_config()
        elif cmd == IDM_TOGGLE_TOPMOST:
            self.cfg["always_on_top"] = not self.cfg.get("always_on_top", True)
            self._apply_topmost()
            self._save_config()
        elif cmd in (IDM_SCALE_075, IDM_SCALE_100, IDM_SCALE_125, IDM_SCALE_150):
            scale_map = {
                IDM_SCALE_075: 0.75,
                IDM_SCALE_100: 1.00,
                IDM_SCALE_125: 1.25,
                IDM_SCALE_150: 1.50,
            }
            self.cfg["scale"] = scale_map[cmd]
            self._rebuild_scaled_cache()
            if self.cfg.get("move_mode", "free") == "taskbar":
                cx = self.pos_x + self.canvas_w / 2.0
                cy = self.pos_y + self.foot_y_canvas
                _, _, _, wa_b = get_work_area_for_point(int(cx), int(cy))
                self.pos_y = float(wa_b - self.foot_y_canvas)
            self._save_config()
        elif cmd == IDM_HOME:
            wa_l, wa_t, wa_r, wa_b = get_work_area_for_point(100, 100)
            self.pos_x = float(wa_r - self.canvas_w - 90)
            self.pos_y = float(wa_b - self.foot_y_canvas)
            self.falling = False
            self.set_state("waving", 2.0)
            self.show_bubble("我回来啦。", 2.2)
        elif cmd == IDM_LOAD_PET:
            self._pick_codex_pet_file()
        elif cmd == IDM_EXIT:
            user32.DestroyWindow(self.hwnd)

    def _wndproc(self, hwnd, msg, wparam, lparam):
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
                if not self.dragging:
                    if math.hypot(pt.x - self.down_screen[0], pt.y - self.down_screen[1]) > 6:
                        self.dragging = True
                        self.falling = False
                        self.landing_hold = 0.0
                        self.patrol_target_x = None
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
                if self._is_desk_view():
                    # Cute desk stays cleanly wherever you place it on the desktop!
                    self.desk_expr_override = "wink"
                    self.desk_expr_until = time.perf_counter() + 1.4
                    self.show_bubble(random.choice(LINES_DROP), 2.4)
                    return 0
                cx = self.pos_x + self.canvas_w / 2.0
                cy = self.pos_y + self.foot_y_canvas
                _, _, _, wa_b = get_work_area_for_point(int(cx), int(cy))
                mode = self.cfg.get("move_mode", "free")
                if mode == "free":
                    # Stay right where you dropped her! Gently snap only if within +-22px of a window top / taskbar
                    snap_y = find_landing_surface_y(self.hwnd, cx, cy, wa_b, snap_only=True)
                    if snap_y is not None:
                        self.pos_y = float(snap_y - self.foot_y_canvas)
                    self.falling = False
                    self.fall_target_y = None
                    self.landing_hold = 0.16
                    self.show_bubble(random.choice(LINES_DROP), 2.5)
                elif mode == "window":
                    surf_y = find_landing_surface_y(self.hwnd, cx, cy, wa_b, snap_only=False)
                    target_y = float(surf_y - self.foot_y_canvas)
                    if self.pos_y < target_y - 6:
                        self.fall_target_y = target_y
                        self.falling = True
                        self.vy = 0.0
                        self.show_bubble(random.choice(LINES_DROP), 2.5)
                    else:
                        self.pos_y = target_y
                        self.set_state("idle", random.uniform(4.0, 8.0))
                else:
                    target_y = float(wa_b - self.foot_y_canvas)
                    if self.pos_y < target_y - 6:
                        self.fall_target_y = target_y
                        self.falling = True
                        self.vy = 0.0
                        self.show_bubble(random.choice(LINES_DROP), 2.5)
                    else:
                        self.pos_y = target_y
                        self.set_state("idle", random.uniform(4.0, 8.0))
            elif self.motion.click(self, time.perf_counter(), self._is_desk_view()):
                return 0
            else:
                if self._is_desk_view():
                    self.desk_expr_override = "wink" if (self.click_count % 2 == 0) else "happy"
                    self.desk_expr_until = time.perf_counter() + 1.8
                    self.click_count += 1
                    self.show_bubble(random.choice(LINES_CLICK), 2.8)
                    return 0
                self.click_count += 1
                if self.click_count % 3 == 0:
                    self.set_state("jumping", 2.0)
                else:
                    self.set_state("waving", 2.0)
                self.show_bubble(random.choice(LINES_CLICK), 2.8)
            return 0
        elif msg == WM_LBUTTONDBLCLK:
            self.motion.play("surprise", time.perf_counter())
            self.mouse_down = False
            self.dragging = False
            user32.ReleaseCapture()
            if self._is_desk_view():
                self.desk_expr_override = "flustered"
                self.desk_expr_until = time.perf_counter() + 2.2
                self.show_bubble(random.choice(LINES_DOUBLE_CLICK), 3.0)
                return 0
            self.set_state("failed", 2.5)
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
            elif ev == WM_LBUTTONUP or ev == WM_LBUTTONDBLCLK:
                self._apply_topmost()
                self.set_state("waving", 2.0)
                self.show_bubble("我在这儿呢。", 2.2)
            return 0
        elif msg == WM_COMMAND:
            self._handle_command(int(wparam) & 0xFFFF)
            return 0
        elif msg == WM_USER + 22:
            return 0x5158
        elif msg == WM_WAKEUP:
            self._apply_topmost()
            self.set_state("waving", 2.0)
            self.show_bubble("我已经在桌面上啦。", 2.4)
            return 0
        elif msg == WM_DESTROY:
            user32.KillTimer(hwnd, 1)
            self._cleanup_gdi()
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def run(self):
        hinst = kernel32.GetModuleHandleW(None)
        cls_name = "CursorSwitcherDesktopPetWndClass"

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
            ex_style, cls_name, "桌面宠物",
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

        # Initial greeting wave on arrival!
        self.set_state("waving", 2.2)
        self.show_bubble(LINES_WELCOME[0], 3.8)
        self._tick()

        user32.SetTimer(self.hwnd, 1, 16, None)  # ~60fps smooth timer

        msg = MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))


def resolve_default_pet_path() -> str:
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        return os.path.abspath(sys.argv[1])
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(here, "default.codex-pet"),
    ]
    for fn in sorted(os.listdir(here)):
        if fn.lower().endswith(".codex-pet"):
            candidates.append(os.path.join(here, fn))
    for c in candidates:
        if os.path.exists(c):
            return c
    raise FileNotFoundError("未找到 default.codex-pet 桌宠资源包")


def main():
    # Per-Monitor DPI Aware V2 -> crisp rendering on 1080p/2K/4K displays
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass

    # Single-instance guard: wake up existing pet instead of duplicating
    mutex = kernel32.CreateMutexW(None, False, "Global\\CursorSwitcherDesktopPetMutex")
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        existing = user32.FindWindowW("CursorSwitcherDesktopPetWndClass", None)
        if existing:
            user32.PostMessageW(existing, WM_WAKEUP, 0, 0)
        return

    pet_path = resolve_default_pet_path()
    app = DesktopPetApp(pet_path)
    app.run()
    # keep mutex handle alive for lifetime of process
    _ = mutex


if __name__ == "__main__":
    main()
