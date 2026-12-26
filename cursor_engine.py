r"""
Windows 鼠标光标管理引擎
- 读写 HKCU\Control Panel\Cursors 注册表并调用 Win32 API 立即生效
- 自动备份原始光标设置并支持一键还原
- 解析 .cur / .ani 文件渲染预览图
- 智能导入本地光标文件夹或 .inf 光标安装包
"""

from __future__ import annotations

import configparser
import ctypes
import io
import json
import os
import re
import shutil
import struct
import winreg
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image

# Windows 15 个标准光标角色（按系统设置面板顺序）
CURSOR_ROLES: List[Tuple[str, str]] = [
    ("Arrow", "正常选择"),
    ("Help", "帮助选择"),
    ("AppStarting", "后台运行"),
    ("Wait", "忙"),
    ("Crosshair", "精确选择"),
    ("IBeam", "文本选择"),
    ("NWPen", "手写"),
    ("No", "不可用"),
    ("SizeNS", "垂直调整"),
    ("SizeWE", "水平调整"),
    ("SizeNWSE", "对角线 1"),
    ("SizeNESW", "对角线 2"),
    ("SizeAll", "移动"),
    ("UpArrow", "候选"),
    ("Hand", "链接选择"),
]

ROLE_KEYS: List[str] = [r[0] for r in CURSOR_ROLES]
ROLE_LABELS: Dict[str, str] = dict(CURSOR_ROLES)

# 卡片上展示的 5 个代表性光标
PREVIEW_ROLES: List[str] = ["Arrow", "Hand", "Wait", "IBeam", "No"]

REG_CURSORS_PATH = r"Control Panel\Cursors"
SPI_SETCURSORS = 0x0057
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02

# 常见文件名到光标角色的智能匹配规则（支持中英文常见光标包命名）
ROLE_PATTERNS: Dict[str, List[str]] = {
    "Arrow": [
        "arrow", "normal", "pointer", "default", "select", "norm",
        "正常", "默认", "指针", "箭头", "常规", "普通",
    ],
    "Help": [
        "help", "helpsel", "question", "帮助", "问号",
    ],
    "AppStarting": [
        "appstarting", "working", "work", "bg", "background", "start",
        "后台", "运行", "加载中", "等待",
    ],
    "Wait": [
        "wait", "busy", "loading", "load", "hourglass", "忙", "繁忙", "沙漏",
    ],
    "Crosshair": [
        "crosshair", "cross", "precision", "prec", "target", "精确", "十字", "准星",
    ],
    "IBeam": [
        "ibeam", "beam", "text", "txt", "caret", "文本", "输入", "文字",
    ],
    "NWPen": [
        "nwpen", "pen", "handwriting", "write", "pencil", "手写", "画笔", "笔",
    ],
    "No": [
        "unavail", "unavailable", "no", "forbidden", "ban", "stop", "deny",
        "不可用", "禁止", "禁用",
    ],
    "SizeNS": [
        "sizens", "ns", "vert", "vertical", "updown", "resize_v", "垂直", "上下",
    ],
    "SizeWE": [
        "sizewe", "sizeew", "we", "ew", "horz", "horizontal", "leftright",
        "resize_h", "水平", "左右",
    ],
    "SizeNWSE": [
        "sizenwse", "nwse", "dgn1", "diag1", "diagonal1", "对角线1", "斜向1", "左上右下",
    ],
    "SizeNESW": [
        "sizenesw", "nesw", "dgn2", "diag2", "diagonal2", "对角线2", "斜向2", "右上左下",
    ],
    "SizeAll": [
        "sizeall", "move", "all", "drag", "移动", "拖拽",
    ],
    "UpArrow": [
        "uparrow", "up", "alternate", "alt", "候选", "向上", "备用",
    ],
    "Hand": [
        "hand", "link", "linksel", "finger", "click", "pointer_hand", "链接", "手型", "点击",
    ],
}


@dataclass
class CursorTheme:
    id: str
    name: str
    description: str
    category: str  # "opensource" | "builtin" | "system" | "custom"
    accent: str = "#6366f1"
    preview_bg: str = "#f1f5f9"
    cursors: Dict[str, str] = field(default_factory=dict)
    folder: Optional[str] = None
    source_repo: str = ""
    license_name: str = ""


def expand_win_path(path: str) -> str:
    if not path:
        return ""
    return os.path.expandvars(path.strip().strip('"'))


def get_current_cursors() -> Dict[str, object]:
    """读取当前 Windows 注册表中的鼠标样式配置。"""
    result: Dict[str, object] = {
        "scheme_name": "",
        "scheme_source": 0,
        "cursor_base_size": 32,
        "cursors": {role: "" for role in ROLE_KEYS},
    }
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_CURSORS_PATH, 0, winreg.KEY_READ) as key:
            try:
                val, _ = winreg.QueryValueEx(key, "")
                result["scheme_name"] = str(val)
            except OSError:
                pass
            try:
                val, _ = winreg.QueryValueEx(key, "Scheme Source")
                result["scheme_source"] = int(val)
            except OSError:
                pass
            try:
                val, _ = winreg.QueryValueEx(key, "CursorBaseSize")
                result["cursor_base_size"] = int(val)
            except OSError:
                pass
            cursors = result["cursors"]
            assert isinstance(cursors, dict)
            for role in ROLE_KEYS:
                try:
                    val, _ = winreg.QueryValueEx(key, role)
                    cursors[role] = str(val)
                except OSError:
                    cursors[role] = ""
    except OSError:
        pass
    return result


def broadcast_cursor_reload() -> bool:
    """通知 Windows 立即重新加载系统鼠标样式，无需重启或注销。"""
    # 注意：Windows 10/11 上 SPI_SETCURSORS 不能传 SPIF_UPDATEINIFILE(0x01)，
    # 必须传 SPIF_SENDCHANGE(0x02) 才会立即重新加载注册表光标并通知所有窗口。
    ok = ctypes.windll.user32.SystemParametersInfoW(
        SPI_SETCURSORS,
        0,
        None,
        SPIF_SENDCHANGE,
    )
    return bool(ok)


def apply_cursor_mapping(
    cursors: Dict[str, str],
    scheme_name: str = "自定义主题",
    scheme_source: int = 1,
    cursor_base_size: Optional[int] = None,
) -> bool:
    """将光标映射写入注册表并立即应用到系统。"""
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, REG_CURSORS_PATH, 0, winreg.KEY_SET_VALUE
    ) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, scheme_name)
        winreg.SetValueEx(key, "Scheme Source", 0, winreg.REG_DWORD, int(scheme_source))
        if cursor_base_size is not None:
            winreg.SetValueEx(
                key, "CursorBaseSize", 0, winreg.REG_DWORD, int(cursor_base_size)
            )
        for role in ROLE_KEYS:
            path = cursors.get(role, "") or ""
            reg_type = winreg.REG_EXPAND_SZ if "%" in path else winreg.REG_SZ
            winreg.SetValueEx(key, role, 0, reg_type, path)

    if cursor_base_size is not None:
        # 同步辅助功能中的指针大小索引（32->1, 48->2, 64->3）
        size_level = max(1, min(15, int(round((cursor_base_size - 16) / 16))))
        try:
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Accessibility",
                0,
                winreg.KEY_SET_VALUE,
            ) as acc_key:
                winreg.SetValueEx(acc_key, "CursorSize", 0, winreg.REG_DWORD, size_level)
        except OSError:
            pass

    return broadcast_cursor_reload()


def set_cursor_size(size_px: int) -> bool:
    """单独修改鼠标指针尺寸（如 32 / 48 / 64）并立即生效。"""
    size_px = max(32, min(128, int(size_px)))
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, REG_CURSORS_PATH, 0, winreg.KEY_SET_VALUE
    ) as key:
        winreg.SetValueEx(key, "CursorBaseSize", 0, winreg.REG_DWORD, size_px)
    size_level = max(1, min(15, int(round((size_px - 16) / 16))))
    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Accessibility",
            0,
            winreg.KEY_SET_VALUE,
        ) as acc_key:
            winreg.SetValueEx(acc_key, "CursorSize", 0, winreg.REG_DWORD, size_level)
    except OSError:
        pass
    return broadcast_cursor_reload()


def ensure_initial_backup(backup_path: Path) -> Path:
    """首次运行时自动备份用户原始鼠标配置（若备份已存在则不覆盖）。"""
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    if not backup_path.exists():
        data = get_current_cursors()
        backup_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return backup_path


def restore_backup(backup_path: Path) -> bool:
    """从备份文件还原用户最初的鼠标配置。"""
    if not backup_path.exists():
        return restore_windows_default()
    data = json.loads(backup_path.read_text(encoding="utf-8"))
    return apply_cursor_mapping(
        cursors=data.get("cursors", {}),
        scheme_name=data.get("scheme_name", "Windows 默认"),
        scheme_source=int(data.get("scheme_source", 2)),
        cursor_base_size=int(data.get("cursor_base_size", 32)),
    )


def get_windows_default_cursors() -> Dict[str, str]:
    """返回标准的 Windows 默认（Aero 白色）光标路径映射。"""
    sys_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Cursors"
    candidates = {
        "Arrow": "aero_arrow.cur",
        "Help": "aero_helpsel.cur",
        "AppStarting": "aero_working.ani",
        "Wait": "aero_busy.ani",
        "Crosshair": "",
        "IBeam": "",
        "NWPen": "aero_pen.cur",
        "No": "aero_unavail.cur",
        "SizeNS": "aero_ns.cur",
        "SizeWE": "aero_ew.cur",
        "SizeNWSE": "aero_nwse.cur",
        "SizeNESW": "aero_nesw.cur",
        "SizeAll": "aero_move.cur",
        "UpArrow": "aero_up.cur",
        "Hand": "aero_link.cur",
    }
    mapping: Dict[str, str] = {}
    for role, fname in candidates.items():
        if fname and (sys_dir / fname).exists():
            mapping[role] = str(sys_dir / fname)
        else:
            mapping[role] = ""
    return mapping


def restore_windows_default(reset_size: bool = True) -> bool:
    """一键恢复 Windows 系统默认白色光标。"""
    return apply_cursor_mapping(
        cursors=get_windows_default_cursors(),
        scheme_name="Windows 默认",
        scheme_source=2,
        cursor_base_size=32 if reset_size else None,
    )


def get_system_themes() -> List[CursorTheme]:
    """收集实用的 Windows 系统内置光标方案。"""
    sys_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Cursors"
    themes: List[CursorTheme] = [
        CursorTheme(
            id="sys_windows_default",
            name="Windows 默认",
            description="系统原版 Aero 纯白经典光标",
            category="system",
            accent="#3b82f6",
            preview_bg="#e2e8f0",
            cursors=get_windows_default_cursors(),
        )
    ]

    # 系统黑色方案（arrow_r.cur 等）
    if (sys_dir / "arrow_r.cur").exists():
        black_map = {
            "Arrow": str(sys_dir / "arrow_r.cur"),
            "Help": str(sys_dir / "help_r.cur") if (sys_dir / "help_r.cur").exists() else "",
            "AppStarting": str(sys_dir / "wait_r.cur") if (sys_dir / "wait_r.cur").exists() else "",
            "Wait": str(sys_dir / "busy_r.cur") if (sys_dir / "busy_r.cur").exists() else "",
            "Crosshair": str(sys_dir / "cross_r.cur") if (sys_dir / "cross_r.cur").exists() else "",
            "IBeam": str(sys_dir / "beam_r.cur") if (sys_dir / "beam_r.cur").exists() else "",
            "NWPen": str(sys_dir / "pen_r.cur") if (sys_dir / "pen_r.cur").exists() else "",
            "No": str(sys_dir / "no_r.cur") if (sys_dir / "no_r.cur").exists() else "",
            "SizeNS": str(sys_dir / "size4_r.cur") if (sys_dir / "size4_r.cur").exists() else "",
            "SizeWE": str(sys_dir / "size3_r.cur") if (sys_dir / "size3_r.cur").exists() else "",
            "SizeNWSE": str(sys_dir / "size2_r.cur") if (sys_dir / "size2_r.cur").exists() else "",
            "SizeNESW": str(sys_dir / "size1_r.cur") if (sys_dir / "size1_r.cur").exists() else "",
            "SizeAll": str(sys_dir / "move_r.cur") if (sys_dir / "move_r.cur").exists() else "",
            "UpArrow": str(sys_dir / "up_r.cur") if (sys_dir / "up_r.cur").exists() else "",
            "Hand": str(sys_dir / "aero_link.cur") if (sys_dir / "aero_link.cur").exists() else "",
        }
        themes.append(
            CursorTheme(
                id="sys_windows_black",
                name="Windows 经典黑",
                description="系统自带高对比度纯黑光标",
                category="system",
                accent="#334155",
                preview_bg="#f1f5f9",
                cursors=black_map,
            )
        )

    # 系统反转色方案（arrow_i.cur 等）
    if (sys_dir / "arrow_i.cur").exists():
        inv_map = {
            "Arrow": str(sys_dir / "arrow_i.cur"),
            "Help": str(sys_dir / "help_i.cur") if (sys_dir / "help_i.cur").exists() else "",
            "AppStarting": str(sys_dir / "wait_i.cur") if (sys_dir / "wait_i.cur").exists() else "",
            "Wait": str(sys_dir / "busy_i.cur") if (sys_dir / "busy_i.cur").exists() else "",
            "Crosshair": str(sys_dir / "cross_i.cur") if (sys_dir / "cross_i.cur").exists() else "",
            "IBeam": str(sys_dir / "beam_i.cur") if (sys_dir / "beam_i.cur").exists() else "",
            "NWPen": str(sys_dir / "pen_i.cur") if (sys_dir / "pen_i.cur").exists() else "",
            "No": str(sys_dir / "no_i.cur") if (sys_dir / "no_i.cur").exists() else "",
            "SizeNS": str(sys_dir / "size4_i.cur") if (sys_dir / "size4_i.cur").exists() else "",
            "SizeWE": str(sys_dir / "size3_i.cur") if (sys_dir / "size3_i.cur").exists() else "",
            "SizeNWSE": str(sys_dir / "size2_i.cur") if (sys_dir / "size2_i.cur").exists() else "",
            "SizeNESW": str(sys_dir / "size1_i.cur") if (sys_dir / "size1_i.cur").exists() else "",
            "SizeAll": str(sys_dir / "move_i.cur") if (sys_dir / "move_i.cur").exists() else "",
            "UpArrow": str(sys_dir / "up_i.cur") if (sys_dir / "up_i.cur").exists() else "",
            "Hand": str(sys_dir / "aero_link.cur") if (sys_dir / "aero_link.cur").exists() else "",
        }
        themes.append(
            CursorTheme(
                id="sys_windows_inverted",
                name="Windows 反转色",
                description="随背景自动反色，浅色深色背景都清晰",
                category="system",
                accent="#64748b",
                preview_bg="#cbd5e1",
                cursors=inv_map,
            )
        )

    return themes


# ==============================================================================
# .CUR / .ANI 图像读取与预览解析器
# ==============================================================================

def _extract_all_curs_from_ani(data: bytes, max_frames: int = 16) -> List[bytes]:
    """从 RIFF ACON (.ani) 文件中提取全部 .cur/.ico 帧字节（用于动态预览）。"""
    frames: List[bytes] = []
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"ACON":
        return frames
    pos = 12
    end = len(data)
    while pos + 8 <= end:
        chunk_id = data[pos : pos + 4]
        chunk_size = struct.unpack_from("<I", data, pos + 4)[0]
        chunk_start = pos + 8
        chunk_end = min(end, chunk_start + chunk_size)
        if chunk_id == b"LIST" and chunk_start + 4 <= chunk_end:
            list_type = data[chunk_start : chunk_start + 4]
            if list_type == b"fram":
                sub = chunk_start + 4
                while sub + 8 <= chunk_end and len(frames) < max_frames:
                    sub_id = data[sub : sub + 4]
                    sub_size = struct.unpack_from("<I", data, sub + 4)[0]
                    sub_start = sub + 8
                    sub_end = min(chunk_end, sub_start + sub_size)
                    if sub_id == b"icon":
                        frames.append(data[sub_start:sub_end])
                    sub = sub_end + (sub_size & 1)
        pos = chunk_end + (chunk_size & 1)
    return frames


def _extract_first_cur_from_ani(data: bytes) -> Optional[bytes]:
    """从 RIFF ACON (.ani) 文件中提取第一帧 .cur/.ico 字节。"""
    frames = _extract_all_curs_from_ani(data, max_frames=1)
    return frames[0] if frames else None


def _decode_cur_bytes_to_image(cur_bytes: bytes) -> Optional[Image.Image]:
    """将 .cur / .ico 字节解码为 RGBA Image（兼容 DIB 32位/1位/4位/8位及 PNG 帧）。"""
    if len(cur_bytes) < 6:
        return None
    # 先尝试把 .cur 头（type=2）改成 .ico 头（type=1）直接交给 Pillow 解码
    try:
        reserved, img_type, count = struct.unpack_from("<HHH", cur_bytes, 0)
        if reserved == 0 and img_type in (1, 2) and count >= 1:
            ico_bytes = bytearray(cur_bytes)
            ico_bytes[2:4] = struct.pack("<H", 1)
            with Image.open(io.BytesIO(ico_bytes)) as im:
                im.load()
                return im.convert("RGBA")
    except Exception:
        pass

    # 兜底：手写解析第一张 32-bit BGRA DIB 帧
    try:
        reserved, img_type, count = struct.unpack_from("<HHH", cur_bytes, 0)
        if reserved != 0 or count < 1 or len(cur_bytes) < 22:
            return None
        w = cur_bytes[6] or 256
        h = cur_bytes[7] or 256
        size_in_bytes, offset = struct.unpack_from("<II", cur_bytes, 14)
        frame = cur_bytes[offset : offset + size_in_bytes]
        if frame.startswith(b"\x89PNG"):
            with Image.open(io.BytesIO(frame)) as im:
                return im.convert("RGBA")
        hdr_size, bw, bh, planes, bpp = struct.unpack_from("<IiiHH", frame, 0)
        if bpp == 32:
            real_h = abs(bh) // 2
            pixel_data = frame[hdr_size : hdr_size + bw * real_h * 4]
            im = Image.frombytes("RGBA", (bw, real_h), pixel_data, "raw", "BGRA")
            if bh > 0:
                im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            return im
    except Exception:
        pass
    return None


def load_cursor_frames(path: str, size: int = 32, max_frames: int = 12) -> List[Image.Image]:
    """加载 .cur（单帧）或 .ani（多帧）预览 RGBA 图像列表，供界面实时播放动态效果。"""
    resolved = expand_win_path(path)
    if not resolved or not os.path.isfile(resolved):
        return []
    try:
        raw = Path(resolved).read_bytes()
        ext = os.path.splitext(resolved)[1].lower()
        raw_frames = (
            _extract_all_curs_from_ani(raw, max_frames=max_frames)
            if (ext == ".ani" or raw[:4] == b"RIFF")
            else [raw]
        )
        out: List[Image.Image] = []
        for fb in raw_frames:
            im = _decode_cur_bytes_to_image(fb)
            if im is None:
                continue
            im.thumbnail((size, size), Image.Resampling.LANCZOS)
            canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            canvas.paste(im, ((size - im.width) // 2, (size - im.height) // 2), im)
            out.append(canvas)
        return out
    except Exception:
        return []


def load_cursor_preview(path: str, size: int = 36) -> Optional[Image.Image]:
    """加载 .cur 或 .ani 文件的预览 RGBA 图像并等比缩放到指定尺寸。"""
    resolved = expand_win_path(path)
    if not resolved or not os.path.isfile(resolved):
        return None
    try:
        raw = Path(resolved).read_bytes()
        ext = os.path.splitext(resolved)[1].lower()
        if ext == ".ani" or raw[:4] == b"RIFF":
            frame = _extract_first_cur_from_ani(raw)
            if not frame:
                return None
            im = _decode_cur_bytes_to_image(frame)
        else:
            im = _decode_cur_bytes_to_image(raw)
        if im is None:
            return None
        # 居中缩放至 size x size
        im.thumbnail((size, size), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        ox = (size - im.width) // 2
        oy = (size - im.height) // 2
        canvas.paste(im, (ox, oy), im)
        return canvas
    except Exception:
        return None


# ==============================================================================
# 主题扫描、.inf 解析与自定义光标包导入
# ==============================================================================

def load_themes_from_dir(themes_dir: Path) -> List[CursorTheme]:
    """加载 themes/ 目录下的所有原创与导入主题。"""
    themes: List[CursorTheme] = []
    if not themes_dir.exists():
        return themes
    for item in sorted(themes_dir.iterdir()):
        if not item.is_dir():
            continue
        manifest = item / "theme.json"
        if not manifest.exists():
            continue
        try:
            meta = json.loads(manifest.read_text(encoding="utf-8"))
            cursors: Dict[str, str] = {}
            for role, rel in meta.get("cursors", {}).items():
                if not rel:
                    cursors[role] = ""
                else:
                    p = Path(rel)
                    if not p.is_absolute():
                        p = (item / rel).resolve()
                    cursors[role] = str(p) if p.exists() else ""
            themes.append(
                CursorTheme(
                    id=meta.get("id", item.name),
                    name=meta.get("name", item.name),
                    description=meta.get("description", ""),
                    category=meta.get("category", "custom"),
                    accent=meta.get("accent", "#6366f1"),
                    preview_bg=meta.get("preview_bg", "#f1f5f9"),
                    cursors=cursors,
                    folder=str(item.resolve()),
                    source_repo=meta.get("source_repo", ""),
                    license_name=meta.get("license", ""),
                )
            )
        except Exception:
            continue
    return themes


def _guess_role_from_filename(stem: str) -> Optional[str]:
    """根据文件名智能推断对应的 Windows 光标角色。"""
    clean = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "_", stem.lower()).strip("_")
    tokens = [t for t in clean.split("_") if t]

    # 先精确匹配完整角色名或关键词（按长词优先防止 "no" 误匹配 "normal"）
    best_role: Optional[str] = None
    best_score = 0
    for role, kws in ROLE_PATTERNS.items():
        for kw in kws:
            if clean == kw:
                return role
            if kw in tokens:
                score = 100 + len(kw)
                if score > best_score:
                    best_score = score
                    best_role = role
            elif len(kw) >= 3 and kw in clean:
                score = 50 + len(kw)
                if score > best_score:
                    best_score = score
                    best_role = role
            elif any("\u4e00" <= ch <= "\u9fff" for ch in kw) and kw in clean:
                score = 80 + len(kw)
                if score > best_score:
                    best_score = score
                    best_role = role
    return best_role


def _parse_inf_cursor_mapping(inf_path: Path) -> Tuple[str, Dict[str, Path]]:
    """解析常见 Windows 光标包 .inf 文件，返回 (主题名, {role: 文件路径})。"""
    raw = None
    for enc in ("utf-8-sig", "gbk", "utf-16", "latin-1"):
        try:
            raw = inf_path.read_text(encoding=enc)
            break
        except Exception:
            continue
    if raw is None:
        return inf_path.stem, {}

    strings: Dict[str, str] = {}
    in_strings = False
    scheme_reg_line = ""
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith(";"):
            continue
        if s.startswith("[") and s.endswith("]"):
            in_strings = s[1:-1].strip().lower() == "strings"
            continue
        if in_strings and "=" in s:
            k, v = s.split("=", 1)
            strings[k.strip().lower()] = v.strip().strip('"')
        if "schemes" in s.lower() and "%10%" in s:
            scheme_reg_line = s

    theme_name = strings.get("scheme_name", strings.get("schemename", inf_path.parent.name))

    def resolve_var(token: str) -> str:
        def repl(m: re.Match[str]) -> str:
            return strings.get(m.group(1).lower(), m.group(0))
        return re.sub(r"%([^%]+)%", repl, token).strip().strip('"')

    mapping: Dict[str, Path] = {}
    base_dir = inf_path.parent

    # 方式 1：从 Schemes 注册表那一行按顺序解析 15 个光标文件
    # 标准顺序: Arrow, Help, AppStarting, Wait, Crosshair, IBeam, NWPen, No, SizeNS, SizeWE, SizeNWSE, SizeNESW, SizeAll, UpArrow, Hand
    if scheme_reg_line:
        parts = scheme_reg_line.split(",", 4)
        if len(parts) >= 5:
            val_str = parts[4].strip().strip('"')
            entries = [e.strip() for e in val_str.split(",")]
            for idx, role in enumerate(ROLE_KEYS):
                if idx < len(entries):
                    resolved = resolve_var(entries[idx])
                    fname = os.path.basename(resolved.replace("\\", "/"))
                    cand = base_dir / fname
                    if fname and cand.is_file():
                        mapping[role] = cand

    # 方式 2：直接从 [Strings] 中的常见键名匹配（pointer, help, work, busy, cross, text, hand, unavail, vert, horz, dgn1, dgn2, move, alternate, link）
    inf_key_to_role = {
        "pointer": "Arrow",
        "arrow": "Arrow",
        "normal": "Arrow",
        "help": "Help",
        "work": "AppStarting",
        "working": "AppStarting",
        "busy": "Wait",
        "wait": "Wait",
        "cross": "Crosshair",
        "precision": "Crosshair",
        "text": "IBeam",
        "beam": "IBeam",
        "hand": "NWPen",
        "pen": "NWPen",
        "handwriting": "NWPen",
        "unavail": "No",
        "unavailable": "No",
        "no": "No",
        "vert": "SizeNS",
        "ns": "SizeNS",
        "horz": "SizeWE",
        "ew": "SizeWE",
        "we": "SizeWE",
        "dgn1": "SizeNWSE",
        "nwse": "SizeNWSE",
        "dgn2": "SizeNESW",
        "nesw": "SizeNESW",
        "move": "SizeAll",
        "all": "SizeAll",
        "alternate": "UpArrow",
        "alt": "UpArrow",
        "up": "UpArrow",
        "link": "Hand",
    }
    for k, v in strings.items():
        role = inf_key_to_role.get(k)
        if role and role not in mapping:
            cand = base_dir / os.path.basename(v.replace("\\", "/"))
            if cand.is_file() and cand.suffix.lower() in (".cur", ".ani"):
                mapping[role] = cand

    return theme_name, mapping


def import_cursor_pack(source_path: Path, themes_dir: Path, custom_name: Optional[str] = None) -> CursorTheme:
    """
    导入外部光标包（支持选择文件夹或 .inf 文件）。
    会自动复制到 themes/<slug>/ 下保存，不依赖原下载目录。
    """
    source_path = Path(source_path)
    if source_path.is_file() and source_path.suffix.lower() == ".inf":
        inf_name, mapping = _parse_inf_cursor_mapping(source_path)
        src_dir = source_path.parent
        theme_name = custom_name or inf_name or src_dir.name
    elif source_path.is_dir():
        src_dir = source_path
        infs = list(src_dir.glob("*.inf"))
        mapping = {}
        inf_name = ""
        if infs:
            inf_name, mapping = _parse_inf_cursor_mapping(infs[0])
        theme_name = custom_name or inf_name or src_dir.name
    else:
        raise ValueError("请选择包含 .cur / .ani 光标文件的文件夹，或选择 .inf 光标安装文件。")

    # 对尚未匹配的角色，扫描目录下所有 .cur / .ani 文件进行文件名智能匹配
    cursor_files = sorted(
        [p for p in src_dir.iterdir() if p.is_file() and p.suffix.lower() in (".cur", ".ani")]
    )
    if not cursor_files and not mapping:
        raise ValueError("该文件夹中未找到任何 .cur 或 .ani 光标文件。")

    for f in cursor_files:
        role = _guess_role_from_filename(f.stem)
        if role and role not in mapping:
            mapping[role] = f

    # 如果仍然完全没有识别出 Arrow，但有光标文件，取第一个作为 Arrow 防止空主题
    if not mapping and cursor_files:
        mapping["Arrow"] = cursor_files[0]

    slug = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff_-]+", "_", theme_name).strip("_") or "imported_theme"
    target_dir = themes_dir / f"custom_{slug}"
    idx = 2
    while target_dir.exists():
        target_dir = themes_dir / f"custom_{slug}_{idx}"
        idx += 1
    target_dir.mkdir(parents=True, exist_ok=True)

    saved_rel: Dict[str, str] = {}
    saved_abs: Dict[str, str] = {}
    for role in ROLE_KEYS:
        src_file = mapping.get(role)
        if src_file and src_file.is_file():
            dst_name = f"{role}{src_file.suffix.lower()}"
            dst_file = target_dir / dst_name
            shutil.copy2(src_file, dst_file)
            saved_rel[role] = dst_name
            saved_abs[role] = str(dst_file.resolve())
        else:
            saved_rel[role] = ""
            saved_abs[role] = ""

    matched_count = sum(1 for v in saved_rel.values() if v)
    manifest = {
        "id": target_dir.name,
        "name": theme_name,
        "description": f"本地导入光标包（已匹配 {matched_count}/15 个样式）",
        "category": "custom",
        "accent": "#0ea5e9",
        "preview_bg": "#f1f5f9",
        "cursors": saved_rel,
    }
    (target_dir / "theme.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return CursorTheme(
        id=manifest["id"],
        name=theme_name,
        description=manifest["description"],
        category="custom",
        accent=manifest["accent"],
        preview_bg=manifest["preview_bg"],
        cursors=saved_abs,
        folder=str(target_dir.resolve()),
    )


def delete_custom_theme(theme: CursorTheme) -> bool:
    """删除用户导入的自定义主题（仅允许删除 category == 'custom'）。"""
    if theme.category != "custom" or not theme.folder:
        return False
    folder = Path(theme.folder)
    if folder.exists() and folder.is_dir():
        shutil.rmtree(folder)
        return True
    return False
