"""
灵动桌面 · DeskVibe
Windows 桌面美化二合一工具：25 套鼠标主题一键秒换 + 内置 60FPS 桌面宠物与套装联动。
"""

from __future__ import annotations

import ctypes
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import os
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Dict, List, Optional

from PIL import Image, ImageTk

import cursor_engine as ce
import pet_bridge as pb
from theme_generator import ensure_builtin_themes

APP_DIR = Path(__file__).resolve().parent
THEMES_DIR = APP_DIR / "themes"
BACKUP_FILE = APP_DIR / "backup" / "original_cursors.json"

# 现代浅色配色体系（Slate + Indigo）
BG_APP = "#f4f6fb"
BG_SURFACE = "#ffffff"
BG_SUBTLE = "#eef2f8"
BORDER_COLOR = "#dde3ee"
BORDER_ACTIVE = "#4f46e5"
TEXT_PRIMARY = "#0f172a"
TEXT_SECONDARY = "#475569"
TEXT_MUTED = "#64748b"
PRIMARY = "#4f46e5"
PRIMARY_HOVER = "#4338ca"
SUCCESS = "#10b981"
SUCCESS_BG = "#ecfdf5"
DANGER = "#ef4444"

FONT_FAMILY = "Microsoft YaHei UI"

# Only the two built-in character themes have a matching desktop pet.
PET_THEMES = {"builtin_01_qingxue": "qingxue", "builtin_02_qianxiao": "qianxiao"}
PET_NAMES = {"qingxue": "顾晴雪", "qianxiao": "千筱"}


def enable_hidpi() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class CursorSwitcherApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        # Win32 may expose a black client area between mapping a Tk window
        # and painting its children. Present only after the first paint.
        self.withdraw()
        self.attributes("-alpha", 0.0)
        self.title("灵动桌面 · DeskVibe")
        self.geometry("1280x840")
        self.minsize(1100, 740)
        self.configure(bg=BG_APP)

        # 首次启动自动生成内置 6 套原创主题 + 备份用户原始鼠标配置
        ensure_builtin_themes(THEMES_DIR)
        ensure_backup_ok = ce.ensure_initial_backup(BACKUP_FILE)
        _ = ensure_backup_ok

        self.themes: List[ce.CursorTheme] = []
        self.filtered_themes: List[ce.CursorTheme] = []
        self.selected_theme: Optional[ce.CursorTheme] = None
        self.active_theme_id: Optional[str] = None
        self.current_category: str = "all"
        self.current_size_px: int = 32
        self.current_view: str = "cursor"  # "cursor" | "pet"

        # 缓存 PhotoImage 避免被 GC 回收
        self._photo_cache: Dict[str, ImageTk.PhotoImage] = {}
        self._ani_frames_cache: Dict[str, List[ImageTk.PhotoImage]] = {}
        self._insp_ani_roles: Dict[str, List[ImageTk.PhotoImage]] = {}
        self._insp_ani_tick: int = 0
        self._card_widgets: Dict[str, tk.Frame] = {}
        self._card_timer = None
        self._presented = False
        self._pending_cards = []
        self._grid_rows = 0
        self._card_height = 166 + round(self.winfo_fpixels("1i") * 0.70)

        self._setup_window_icon()
        self._setup_styles()
        self._build_ui()
        self._reload_themes(select_first=True)
        self._poll_pet_status()
        self._tick_inspector_animation()
        self._painting = False
        self.bind("<Unmap>", self._on_unmap, add=True)
        self.bind("<Map>", self._on_map, add=True)
        self.update_idletasks()
        self.deiconify()

    def _on_unmap(self, event):
        if event.widget is self:
            self._presented = False
            self.attributes("-alpha", 0.0)

    def _on_map(self, event):
        if event.widget is self and not self._presented and not self._painting:
            self.after_idle(self._present_window)

    def _present_window(self):
        if self._painting or self._presented or not self.winfo_ismapped():
            return
        self._painting = True
        try:
            # Tk idle layout alone doesn't dispatch native WM_PAINT messages.
            # Drain those once while invisible, including on taskbar restore.
            self.update()
            if not self.winfo_ismapped():
                return
            self.attributes("-alpha", 1.0)
            self._presented = True
            self._schedule_cards()
        finally:
            self._painting = False

    def _setup_window_icon(self) -> None:
        try:
            # 使用内置赛博霓虹箭头作为窗口图标
            arrow_cur = THEMES_DIR / "builtin_cyber_neon" / "Arrow.cur"
            if arrow_cur.exists():
                im = ce.load_cursor_preview(str(arrow_cur), size=32)
                if im:
                    self._icon_photo = ImageTk.PhotoImage(im)
                    self.iconphoto(True, self._icon_photo)
        except Exception:
            pass

    def _setup_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "Vertical.TScrollbar",
            background="#cbd5e1",
            troughcolor=BG_APP,
            borderwidth=0,
            arrowsize=12,
        )

    def _get_cursor_photo(self, path: str, size: int = 34) -> Optional[ImageTk.PhotoImage]:
        if not path:
            return None
        key = f"{path}|{size}"
        if key in self._photo_cache:
            return self._photo_cache[key]
        im = ce.load_cursor_preview(path, size=size)
        if im is None:
            return None
        photo = ImageTk.PhotoImage(im)
        self._photo_cache[key] = photo
        return photo

    def _get_cursor_ani_photos(self, path: str, size: int = 28) -> List[ImageTk.PhotoImage]:
        if not path:
            return []
        key = f"{path}|{size}"
        if key in self._ani_frames_cache:
            return self._ani_frames_cache[key]
        frames = ce.load_cursor_frames(path, size=size, max_frames=12)
        photos = [ImageTk.PhotoImage(im) for im in frames]
        self._ani_frames_cache[key] = photos
        return photos

    def _tick_inspector_animation(self) -> None:
        if self._presented and self.current_view == "cursor" and self._insp_ani_roles:
            self._insp_ani_tick += 1
            for role, frames in self._insp_ani_roles.items():
                if len(frames) > 1:
                    self.grid_stage.itemconfigure(
                        self._role_images[role], image=frames[self._insp_ani_tick % len(frames)]
                    )
        self.after(115, self._tick_inspector_animation)

    # ==========================================================================
    # UI 布局构建
    # ==========================================================================

    def _build_ui(self) -> None:
        # 1. 顶部栏（自适应高度，兼容 125% / 150% HiDPI 缩放）
        header = tk.Frame(self, bg=BG_SURFACE)
        header.pack(fill="x", side="top")

        tk.Frame(self, bg=BORDER_COLOR, height=1).pack(fill="x", side="top")

        left_box = tk.Frame(header, bg=BG_SURFACE)
        left_box.pack(side="left", padx=(20, 10), pady=12)

        title_row = tk.Frame(left_box, bg=BG_SURFACE)
        title_row.pack(anchor="w")
        tk.Label(
            title_row,
            text="灵动桌面",
            font=(FONT_FAMILY, 13, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_SURFACE,
        ).pack(side="left")

        # 顶层视图切换：鼠标样式 / 桌面宠物
        nav_wrap = tk.Frame(title_row, bg=BG_SUBTLE, padx=3, pady=3)
        nav_wrap.pack(side="left", padx=(12, 8))
        self._nav_btns: Dict[str, tk.Button] = {}
        for vkey, vlabel in (("cursor", "🖱 鼠标样式"), ("pet", "🐾 桌面宠物")):
            nb = tk.Button(
                nav_wrap,
                text=vlabel,
                font=(FONT_FAMILY, 9, "bold"),
                relief="flat",
                bd=0,
                padx=10,
                pady=3,
                cursor="hand2",
                command=lambda v=vkey: self._switch_view(v),
            )
            nb.pack(side="left", padx=2)
            self._nav_btns[vkey] = nb

        self.active_badge = tk.Label(
            title_row,
            text="当前：读取中...",
            font=(FONT_FAMILY, 8),
            fg=PRIMARY,
            bg="#eef2ff",
            padx=8,
            pady=2,
        )
        self.active_badge.pack(side="left")

        tk.Label(
            left_box,
            text="25 套鼠标主题 · 晴雪与千筱支持一键联动",
            font=(FONT_FAMILY, 8),
            fg=TEXT_MUTED,
            bg=BG_SURFACE,
        ).pack(anchor="w", pady=(4, 0))

        # 右侧操作按钮组
        right_box = tk.Frame(header, bg=BG_SURFACE)
        right_box.pack(side="right", padx=(8, 20), pady=12)

        # 指针尺寸快速切换
        size_wrap = tk.Frame(right_box, bg=BG_SUBTLE, padx=4, pady=3)
        size_wrap.pack(side="left", padx=(0, 8))
        tk.Label(
            size_wrap,
            text="尺寸",
            font=(FONT_FAMILY, 8),
            fg=TEXT_SECONDARY,
            bg=BG_SUBTLE,
            padx=5,
        ).pack(side="left")

        self._size_btns: Dict[int, tk.Button] = {}
        for px, lbl in ((32, "标准"), (48, "中号"), (64, "大号")):
            btn = tk.Button(
                size_wrap,
                text=lbl,
                font=(FONT_FAMILY, 8),
                relief="flat",
                bd=0,
                padx=8,
                pady=3,
                cursor="hand2",
                command=lambda s=px: self._on_change_size(s),
            )
            btn.pack(side="left", padx=2)
            self._size_btns[px] = btn

        # 导入按钮（支持文件夹 / .inf）
        self.import_btn = tk.Button(
            right_box,
            text="+ 导入光标包",
            font=(FONT_FAMILY, 9, "bold"),
            bg=PRIMARY,
            fg="#ffffff",
            activebackground=PRIMARY_HOVER,
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=12,
            pady=6,
            cursor="hand2",
            command=self._show_import_menu,
        )
        self.import_btn.pack(side="left", padx=(0, 8))

        # 恢复按钮（Windows 默认 / 原始备份）
        self.restore_btn = tk.Button(
            right_box,
            text="↩ 恢复默认",
            font=(FONT_FAMILY, 9),
            bg=BG_SUBTLE,
            fg=TEXT_PRIMARY,
            activebackground="#e2e8f0",
            relief="flat",
            bd=0,
            padx=11,
            pady=6,
            cursor="hand2",
            command=self._show_restore_menu,
        )
        self.restore_btn.pack(side="left")
        # At narrow widths, keep primary actions reachable before showing the theme badge.
        def fit_badge(event):
            if event.width < 1220:
                self.active_badge.pack_forget()
            elif not self.active_badge.winfo_manager():
                self.active_badge.pack(side="left")
        header.bind("<Configure>", fit_badge)

        # 2. 主内容容器（在「鼠标样式」与「桌面宠物」两页之间切换）
        self.page_host = tk.Frame(self, bg=BG_APP)
        self.page_host.pack(fill="both", expand=True)

        # 页面 A：鼠标样式切换器
        self.cursor_page = self._make_page("cursor")
        self.cursor_page.place(x=0, y=0, relwidth=1, relheight=1)
        body = self.cursor_page

        # 左侧区域
        left_pane = tk.Frame(body, bg=BG_APP)
        left_pane.pack(side="left", fill="both", expand=True, padx=(20, 10), pady=16)

        # 分类筛选栏
        filter_bar = tk.Frame(left_pane, bg=BG_APP)
        filter_bar.pack(fill="x", pady=(0, 12))

        self._tab_btns: Dict[str, tk.Button] = {}
        for cat_key, cat_label in (
            ("all", "全部"),
            ("opensource", "开源精选"),
            ("builtin", "内置原创"),
            ("system", "系统自带"),
            ("custom", "本地导入"),
        ):
            b = tk.Button(
                filter_bar,
                text=cat_label,
                font=(FONT_FAMILY, 9),
                relief="flat",
                bd=0,
                padx=11,
                pady=5,
                cursor="hand2",
                command=lambda k=cat_key: self._set_category(k),
            )
            b.pack(side="left", padx=(0, 6))
            self._tab_btns[cat_key] = b

        # 可滚动卡片容器
        scroll_host = tk.Frame(left_pane, bg=BG_APP)
        scroll_host.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(scroll_host, bg=BG_APP, highlightthickness=0, bd=0)
        self.vscroll = ttk.Scrollbar(
            scroll_host, orient="vertical", command=self.canvas.yview
        )
        self.cards_frame = tk.Frame(self.canvas, bg=BG_APP)
        self._canvas_window = self.canvas.create_window(
            (0, 0), window=self.cards_frame, anchor="nw"
        )
        self.canvas.configure(yscrollcommand=self._on_scroll)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.vscroll.pack(side="right", fill="y")

        self.cards_frame.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.bind_all("<MouseWheel>", self._on_mousewheel)

        # 右侧详情面板
        self.inspector = tk.Frame(
            body,
            bg=BG_SURFACE,
            width=410,
            highlightbackground=BORDER_COLOR,
            highlightthickness=1,
        )
        self.inspector.pack(side="right", fill="y", padx=(8, 20), pady=16)
        self.inspector.pack_propagate(False)

        self._build_inspector()

        # 页面 B：桌面宠物控制台
        self.pet_page = self._make_page("pet")
        self._init_pet_state()
        self._update_nav_styles()

        # 3. 底部状态栏
        status_bar = tk.Frame(self, bg=BG_SURFACE, height=34)
        status_bar.pack(fill="x", side="bottom", before=self.page_host)
        status_bar.pack_propagate(False)
        tk.Frame(self, bg=BORDER_COLOR, height=1).pack(fill="x", side="bottom", before=self.page_host)

        self.status_label = tk.Label(
            status_bar,
            text="就绪 · 已自动备份你原本的鼠标样式，可随时点击右上角「恢复默认」还原。",
            font=(FONT_FAMILY, 9),
            fg=TEXT_SECONDARY,
            bg=BG_SURFACE,
            anchor="w",
        )
        self.status_label.pack(side="left", padx=20, fill="x", expand=True)

        tk.Label(
            status_bar,
            text="支持 .cur / .ani / .inf 光标包",
            font=(FONT_FAMILY, 8),
            fg=TEXT_MUTED,
            bg=BG_SURFACE,
        ).pack(side="right", padx=20)

    def _build_inspector(self) -> None:
        pad = tk.Frame(self.inspector, bg=BG_SURFACE)
        pad.pack(fill="both", expand=True, padx=18, pady=16)

        # 标题与简介
        head_row = tk.Frame(pad, bg=BG_SURFACE)
        head_row.pack(fill="x")
        self.insp_title = tk.Label(
            head_row,
            text="请选择一个主题",
            font=(FONT_FAMILY, 13, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_SURFACE,
        )
        self.insp_title.pack(side="left")

        self.insp_tag = tk.Label(
            head_row,
            text="",
            font=(FONT_FAMILY, 8),
            fg=TEXT_SECONDARY,
            bg=BG_SUBTLE,
            padx=8,
            pady=2,
        )
        self.insp_tag.pack(side="right")

        self.insp_desc = tk.Label(
            pad,
            text="",
            font=(FONT_FAMILY, 8),
            fg=TEXT_MUTED,
            bg=BG_SURFACE,
            wraplength=360,
            justify="left",
            anchor="w",
        )
        self.insp_desc.pack(fill="x", pady=(4, 10))

        # 主 CTA：一键应用
        actions = tk.Frame(pad, bg=BG_SURFACE)
        actions.pack(fill="x", pady=(0, 10))
        self.insp_apply_btn = tk.Button(
            actions,
            text="⚡ 一键应用此主题",
            font=(FONT_FAMILY, 10, "bold"),
            bg=PRIMARY,
            fg="#ffffff",
            activebackground=PRIMARY_HOVER,
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            pady=8,
            cursor="hand2",
            command=self._apply_selected_theme,
        )
        self.insp_apply_btn.pack(side="left", fill="x", expand=True)
        self.link_buttons = {}
        for mode, label in (("bongo_desk", "光标 + 桌台"), ("full_pet", "光标 + 巡逻")):
            self.link_buttons[mode] = tk.Button(
                actions, text=label, font=(FONT_FAMILY, 9, "bold"), cursor="hand2",
                relief="flat", bd=0, padx=4, pady=8,
                command=lambda m=mode: self._apply_pet_theme(self.selected_theme, m),
            )

        # 15 种光标完整预览网格（5列 x 3行，高DPI下完整呈现无遮挡）
        tk.Label(
            pad,
            text="全套 15 种光标预览",
            font=(FONT_FAMILY, 9, "bold"),
            fg=TEXT_SECONDARY,
            bg=BG_SURFACE,
        ).pack(anchor="w", pady=(0, 6))

        # A single double-buffered preview avoids 45 child windows repainting
        # separately at startup and on restoration from the taskbar.
        self._role_height = 46 + round(self.winfo_fpixels("1i") / 5)
        self.grid_stage = tk.Canvas(
            pad, height=3 * self._role_height + 12, bg=BG_SUBTLE,
            bd=0, highlightbackground=BORDER_COLOR, highlightthickness=1,
        )
        self.grid_stage.pack(fill="x")

        short_labels = {
            "Arrow": "正常",
            "Help": "帮助",
            "AppStarting": "后台",
            "Wait": "忙",
            "Crosshair": "精确",
            "IBeam": "文本",
            "NWPen": "手写",
            "No": "禁止",
            "SizeNS": "垂直",
            "SizeWE": "水平",
            "SizeNWSE": "斜向1",
            "SizeNESW": "斜向2",
            "SizeAll": "移动",
            "UpArrow": "候选",
            "Hand": "链接",
        }
        self._role_images = {}
        for role, zh_name in ce.CURSOR_ROLES:
            self._role_images[role] = self.grid_stage.create_image(0, 0)
            self.grid_stage.create_text(0, 0, text=short_labels.get(role, zh_name),
                                        font=(FONT_FAMILY, 8), tags=("label", role))
            self.grid_stage.create_text(0, 0, text="", font=(FONT_FAMILY, 8),
                                        tags=("label", f"default_{role}"))
        self.grid_stage.bind("<Configure>", self._position_roles)

        # 实时悬停体验区
        tk.Label(
            pad,
            text="实时手感测试区（悬停体验当前生效样式）",
            font=(FONT_FAMILY, 9, "bold"),
            fg=TEXT_SECONDARY,
            bg=BG_SURFACE,
        ).pack(anchor="w", pady=(10, 5))

        test_row = tk.Frame(pad, bg=BG_SURFACE)
        test_row.pack(fill="x")
        for idx, (lbl, cur_name) in enumerate(
            [
                ("普通", "arrow"),
                ("手型", "hand2"),
                ("文本", "xterm"),
                ("十字", "crosshair"),
            ]
        ):
            box = tk.Label(
                test_row,
                text=lbl,
                font=(FONT_FAMILY, 9),
                fg=TEXT_PRIMARY,
                bg=BG_SUBTLE,
                highlightbackground=BORDER_COLOR,
                highlightthickness=1,
                pady=7,
                cursor=cur_name,
            )
            box.grid(row=0, column=idx, sticky="ew", padx=3)
            test_row.grid_columnconfigure(idx, weight=1)

        # 底部辅助操作
        util_row = tk.Frame(pad, bg=BG_SURFACE)
        util_row.pack(fill="x", side="bottom", pady=(14, 0))

        self.open_folder_btn = tk.Button(
            util_row,
            text="📂 打开主题目录",
            font=(FONT_FAMILY, 8),
            bg=BG_SUBTLE,
            fg=TEXT_SECONDARY,
            relief="flat",
            bd=0,
            padx=10,
            pady=5,
            cursor="hand2",
            command=self._open_selected_folder,
        )
        self.open_folder_btn.pack(side="left")

        self.delete_btn = tk.Button(
            util_row,
            text="🗑 删除导入主题",
            font=(FONT_FAMILY, 8),
            bg="#fef2f2",
            fg=DANGER,
            relief="flat",
            bd=0,
            padx=10,
            pady=5,
            cursor="hand2",
            command=self._delete_selected_theme,
        )
        self.delete_btn.pack(side="right")

    # ==========================================================================
    # 数据加载与卡片渲染
    # ==========================================================================

    def _position_roles(self, event):
        for idx, (role, item) in enumerate(self._role_images.items()):
            row, col = divmod(idx, 5)
            x = 7 + (col + 0.5) * (event.width - 14) / 5
            y = 30 + row * self._role_height
            self.grid_stage.coords(item, x, y)
            self.grid_stage.coords(f"default_{role}", x, y)
            self.grid_stage.coords(role, x, y + 31)

    def _reload_themes(self, select_first: bool = False, select_id: Optional[str] = None) -> None:
        disk_themes = ce.load_themes_from_dir(THEMES_DIR)
        featured_oc = [t for t in disk_themes if t.id in PET_THEMES]
        other_builtin = [t for t in disk_themes if t.category == "builtin" and t.id not in PET_THEMES]
        opensource = [t for t in disk_themes if t.category == "opensource"]
        custom = [t for t in disk_themes if t.category == "custom"]
        system = ce.get_system_themes()
        # Rebuild bindings only after the actual theme list changes.
        for child in self.cards_frame.winfo_children():
            child.destroy()
        self._card_widgets.clear()
        self._card_status = {}
        self._empty_card = None
        self.themes = featured_oc + opensource + other_builtin + custom + system
        self._detect_active_theme()
        self._update_tab_counts()
        self._render_cards()

        if select_id:
            for t in self.themes:
                if t.id == select_id:
                    self._select_theme(t)
                    return
        if select_first and self.filtered_themes:
            active = next((t for t in self.filtered_themes if t.id == self.active_theme_id), None)
            self._select_theme(active or self.filtered_themes[0])
        elif self.selected_theme:
            still = next((t for t in self.themes if t.id == self.selected_theme.id), None)
            if still:
                self._select_theme(still)
            elif self.filtered_themes:
                self._select_theme(self.filtered_themes[0])

    def _detect_active_theme(self) -> None:
        cur_state = ce.get_current_cursors()
        self.current_size_px = int(cur_state.get("cursor_base_size", 32) or 32)
        cur_arrow = ce.expand_win_path(str(cur_state["cursors"].get("Arrow", ""))).lower()
        cur_name = str(cur_state.get("scheme_name", "") or "")

        matched: Optional[ce.CursorTheme] = None
        for t in self.themes:
            t_arrow = ce.expand_win_path(t.cursors.get("Arrow", "")).lower()
            if t_arrow and cur_arrow and os.path.normpath(t_arrow) == os.path.normpath(cur_arrow):
                matched = t
                break
        if matched:
            self.active_theme_id = matched.id
            self.active_badge.configure(text=f"当前：{matched.name}", fg="#047857", bg=SUCCESS_BG)
        else:
            self.active_theme_id = None
            label = cur_name or "自定义 / 系统样式"
            self.active_badge.configure(text=f"当前：{label}", fg=PRIMARY, bg="#eef2ff")

        self._refresh_size_buttons()

    def _refresh_size_buttons(self) -> None:
        nearest = min((32, 48, 64), key=lambda s: abs(s - self.current_size_px))
        for px, btn in self._size_btns.items():
            if px == nearest:
                btn.configure(bg=PRIMARY, fg="#ffffff")
            else:
                btn.configure(bg=BG_SUBTLE, fg=TEXT_SECONDARY)

    def _update_tab_counts(self) -> None:
        counts = {
            "all": len(self.themes),
            "opensource": sum(1 for t in self.themes if t.category == "opensource"),
            "builtin": sum(1 for t in self.themes if t.category == "builtin"),
            "system": sum(1 for t in self.themes if t.category == "system"),
            "custom": sum(1 for t in self.themes if t.category == "custom"),
        }
        labels = {
            "all": "全部",
            "opensource": "开源精选",
            "builtin": "内置原创",
            "system": "系统自带",
            "custom": "本地导入",
        }
        for key, btn in self._tab_btns.items():
            btn.configure(text=f"{labels[key]} ({counts[key]})")
            if key == self.current_category:
                btn.configure(bg=PRIMARY, fg="#ffffff", font=(FONT_FAMILY, 9, "bold"))
            else:
                btn.configure(bg=BG_SURFACE, fg=TEXT_SECONDARY, font=(FONT_FAMILY, 9))

    def _set_category(self, category: str) -> None:
        self.current_category = category
        self.canvas.yview_moveto(0)
        self._update_tab_counts()
        self._render_cards()

    def _on_canvas_resize(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self._canvas_window, width=event.width)
        # 根据宽度动态调整列数（空间充裕时 3 列，默认 2 列避免卡片拥挤）
        cols = 3 if event.width >= 960 else 2
        if getattr(self, "_grid_cols", 2) != cols:
            self._grid_cols = cols
            self._render_cards()

    def _on_mousewheel(self, event: tk.Event) -> None:
        # 仅在鼠标位于左侧列表区上方时滚动
        x, y = self.winfo_pointerxy()
        widget = self.winfo_containing(x, y)
        if self.current_view == "cursor" and widget and str(widget).startswith(str(self.canvas)):
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _render_cards(self) -> None:
        self._pending_cards.clear()
        for row in range(self._grid_rows):
            self.cards_frame.grid_rowconfigure(row, minsize=0)
        self._grid_rows = 0
        if self._empty_card is not None:
            self._empty_card.destroy()
            self._empty_card = None
        for card in self._card_widgets.values():
            card.grid_remove()

        if self.current_category == "all":
            self.filtered_themes = list(self.themes)
        else:
            self.filtered_themes = [
                t for t in self.themes if t.category == self.current_category
            ]

        cols = getattr(self, "_grid_cols", 2)
        for c in range(3):
            self.cards_frame.grid_columnconfigure(c, weight=int(c < cols), uniform="card" if c < cols else "")

        if not self.filtered_themes:
            empty = tk.Label(
                self.cards_frame,
                text="暂无此分类主题，可点击右上角「+ 导入光标包」添加你的 .cur / .ani / .inf 光标包。",
                font=(FONT_FAMILY, 10),
                fg=TEXT_MUTED,
                bg=BG_APP,
                pady=60,
            )
            self._empty_card = empty
            empty.grid(row=0, column=0, columnspan=cols, sticky="ew")
            return

        # Reserve scroll space up front. Only instantiate cards near the viewport.
        self._grid_rows = (len(self.filtered_themes) + cols - 1) // cols
        for row in range(self._grid_rows):
            self.cards_frame.grid_rowconfigure(row, minsize=self._card_height)
        for idx, theme in enumerate(self.filtered_themes):
            r, c = divmod(idx, cols)
            if theme.id in self._card_widgets:
                self._card_widgets[theme.id].grid(row=r, column=c)
            elif r < 2:
                self._build_card(theme, r, c)
            else:
                self._pending_cards.append((theme, r, c))
        self._schedule_cards()

    def _on_scroll(self, first, last):
        self.vscroll.set(first, last)
        self._schedule_cards()

    def _schedule_cards(self):
        if self._presented and self._pending_cards and self._card_timer is None and self.current_view == "cursor":
            self._card_timer = self.after(20, self._fill_viewport)

    def _fill_viewport(self):
        self._card_timer = None
        if not self._presented or self.current_view != "cursor":
            return
        top = self.canvas.canvasy(0)
        bottom = top + self.canvas.winfo_height()
        # One extra row allows for scrolling. Yield between cards so clicks,
        # resizing and scrolling can preempt offscreen preview generation.
        for idx, (theme, row, col) in enumerate(self._pending_cards):
            _, y, _, height = self.cards_frame.grid_bbox(0, row)
            if y + height >= top - height and y < bottom + height:
                self._pending_cards.pop(idx)
                self._build_card(theme, row, col)
                self._schedule_cards()
                return

    def _build_card(self, theme, r, c):
        cat_zh = {
            "opensource": "开源精选",
            "builtin": "内置原创",
            "system": "系统自带",
            "custom": "本地导入",
        }
        is_selected = self.selected_theme is not None and self.selected_theme.id == theme.id

        card = tk.Frame(
            self.cards_frame,
            bg=BG_SURFACE,
            highlightbackground=BORDER_ACTIVE if is_selected else BORDER_COLOR,
            highlightthickness=2 if is_selected else 1,
            cursor="hand2",
        )
        card.grid(row=r, column=c, sticky="nsew", padx=7, pady=7)
        self._card_widgets[theme.id] = card

        # 预览舞台（显示 5 个核心光标）
        stage = tk.Canvas(card, bg=theme.preview_bg, height=74, width=1, bd=0, highlightthickness=0)
        stage.pack(fill="x", padx=10, pady=(10, 8))
        for idx, role in enumerate(ce.PREVIEW_ROLES):
            photo = self._get_cursor_photo(theme.cursors.get(role, ""), size=32)
            x = (idx - (len(ce.PREVIEW_ROLES) - 1) / 2) * 52
            if photo:
                stage.create_image(x, 37, image=photo)
            else:
                stage.create_text(x, 37, text="·", fill=TEXT_MUTED, font=(FONT_FAMILY, 11))

        def center_icons(event):
            bounds = stage.bbox("all")
            if bounds:
                stage.move("all", (event.width - bounds[0] - bounds[2]) // 2, 0)

        stage.bind("<Configure>", center_icons)

        # 标题行
        meta_row = tk.Frame(card, bg=BG_SURFACE)
        meta_row.pack(fill="x", padx=12)

        name_lbl = tk.Label(
            meta_row,
            text=theme.name,
            font=(FONT_FAMILY, 11, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_SURFACE,
        )
        name_lbl.pack(side="left")

        badge = tk.Label(meta_row, padx=7, pady=1)
        badge.pack(side="right")

        desc_lbl = tk.Label(
            card,
            text=theme.description or "点击预览完整 15 种光标",
            font=(FONT_FAMILY, 8),
            fg=TEXT_MUTED,
            bg=BG_SURFACE,
            anchor="w",
            justify="left",
            wraplength=300,
        )
        desc_lbl.pack(fill="x", padx=12, pady=(4, 10))

        # 底部一键应用按钮
        btn_row = tk.Frame(card, bg=BG_SURFACE)
        btn_row.pack(fill="x", padx=12, pady=(0, 12))

        apply_btn = tk.Button(
            btn_row,
            activebackground=PRIMARY_HOVER,
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            pady=5,
            cursor="hand2",
            command=lambda t=theme: self._apply_theme(t),
        )
        if theme.id in PET_THEMES:
            apply_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
            tk.Button(
                btn_row, text="光标 + 巡逻", font=(FONT_FAMILY, 9, "bold"),
                bg=theme.accent, fg="white", activebackground=PRIMARY_HOVER,
                activeforeground="white", relief="flat", bd=0, pady=5, cursor="hand2",
                command=lambda t=theme: self._apply_pet_theme(t, "full_pet"),
            ).pack(side="left", fill="x", expand=True)
        else:
            apply_btn.pack(fill="x")

        self._card_status[theme.id] = (badge, apply_btn, cat_zh.get(theme.category, "主题"), theme.accent)
        self._update_card_status(theme.id)
        for w in (card, stage, meta_row, name_lbl, badge, desc_lbl):
            self._bind_card_events(w, theme)

    def _update_card_status(self, theme_id):
        if theme_id not in self._card_status:
            return
        badge, button, category, accent = self._card_status[theme_id]
        active = self.active_theme_id == theme_id
        badge.configure(text="✓ 使用中" if active else category,
                        font=(FONT_FAMILY, 8, "bold" if active else "normal"),
                        fg="#047857" if active else TEXT_MUTED, bg=SUCCESS_BG if active else BG_SUBTLE)
        button.configure(font=(FONT_FAMILY, 9, "normal" if active else "bold"))
        if theme_id in PET_THEMES:
            button.configure(text="仅换光标", bg=BG_SUBTLE, fg=TEXT_SECONDARY)
        else:
            button.configure(text="✓ 当前已应用（再次应用）" if active else "一键应用",
                             bg=SUCCESS_BG if active else accent, fg="#047857" if active else "#ffffff")

    def _refresh_active_theme(self):
        previous = self.active_theme_id
        self._detect_active_theme()
        if previous != self.active_theme_id:
            self._update_card_status(previous)
            self._update_card_status(self.active_theme_id)

    def _bind_card_events(self, widget: tk.Widget, theme: ce.CursorTheme) -> None:
        widget.bind("<Button-1>", lambda _e, t=theme: self._select_theme(t))
        widget.bind("<Double-Button-1>", lambda _e, t=theme: self._apply_theme(t))

    def _refresh_card_highlights(self) -> None:
        for tid, card in self._card_widgets.items():
            is_sel = self.selected_theme is not None and self.selected_theme.id == tid
            card.configure(
                highlightbackground=BORDER_ACTIVE if is_sel else BORDER_COLOR,
                highlightthickness=2 if is_sel else 1,
            )

    def _select_theme(self, theme: ce.CursorTheme) -> None:
        self.selected_theme = theme
        if theme.id in PET_THEMES:
            self._select_pet(PET_THEMES[theme.id])
        self._refresh_card_highlights()

        cat_zh = {
            "opensource": "开源精选",
            "builtin": "内置原创",
            "system": "系统自带",
            "custom": "本地导入",
        }
        self.insp_title.configure(text=theme.name)
        self.insp_tag.configure(text=cat_zh.get(theme.category, "主题"))
        desc_text = theme.description or ""
        if theme.source_repo:
            repo_short = theme.source_repo.replace("https://github.com/", "")
            desc_text = f"{desc_text}\n来源：{repo_short}"
        self.insp_desc.configure(text=desc_text)
        linked = theme.id in PET_THEMES
        self.insp_apply_btn.configure(
            text="仅换光标" if linked else "⚡ 一键应用此主题",
            font=(FONT_FAMILY, 9 if linked else 10, "bold"),
            bg=BG_SUBTLE if linked else theme.accent, fg=TEXT_SECONDARY if linked else "white",
        )
        for mode, button in self.link_buttons.items():
            if linked:
                primary = mode == "full_pet"
                button.configure(bg=theme.accent if primary else theme.preview_bg,
                                 fg="white" if primary else TEXT_PRIMARY)
                button.pack(side="left", fill="x", expand=True, padx=(5, 0))
            else:
                button.pack_forget()

        # 用主题自己的预览底色呈现 15 种光标（深色主题如黑金/赛博霓虹更清晰）
        stage_bg = theme.preview_bg
        is_dark_stage = stage_bg.lower() in ("#0f172a", "#1e293b", "#18181b")
        lbl_fg = "#cbd5e1" if is_dark_stage else TEXT_SECONDARY

        self.grid_stage.configure(bg=stage_bg)
        self.grid_stage.itemconfigure("label", fill=lbl_fg)
        self._insp_ani_roles.clear()
        self._insp_ani_tick = 0
        for role, item in self._role_images.items():
            path = theme.cursors.get(role, "")
            frames = self._get_cursor_ani_photos(path, size=28) if path.lower().endswith(".ani") else []
            if len(frames) > 1:
                self._insp_ani_roles[role] = frames
            photo = frames[0] if frames else self._get_cursor_photo(path, size=28)
            self.grid_stage.itemconfigure(item, image=photo or "")
            self.grid_stage.itemconfigure(f"default_{role}", text="" if photo else "默认")

        # 文件夹与删除按钮状态
        if theme.folder and os.path.isdir(theme.folder):
            self.open_folder_btn.configure(state="normal")
        else:
            self.open_folder_btn.configure(state="disabled")

        if theme.category == "custom":
            self.delete_btn.configure(state="normal")
        else:
            self.delete_btn.configure(state="disabled")

    # ==========================================================================
    # 核心操作：应用主题 / 改尺寸 / 导入 / 恢复 / 删除
    # ==========================================================================

    def _apply_pet_theme(self, theme: Optional[ce.CursorTheme], mode: str) -> None:
        if not theme or theme.id not in PET_THEMES or mode not in ("full_pet", "bongo_desk"):
            return
        if not self._apply_theme(theme):
            return
        # Avoid applying a preset outfit or desk skin when only changing view.
        patrol = mode == "full_pet"
        commands = [pb.IDM_VIEW_FULL_PET, pb.IDM_PATROL_NOW] if patrol else [pb.IDM_VIEW_BONGO_DESK]
        target = PET_THEMES[theme.id]
        name = PET_NAMES[target]
        label = "全身巡逻" if patrol else "敲键盘桌台"
        self._queue_pet_job(
            target, self._pet_operation(target, commands),
            f"已应用「{theme.name}」并为{name}开启{label}。在「桌面宠物」里可以换装或关闭。",
            f"已应用「{theme.name}」，但{name}未响应。请在「桌面宠物」里检查运行状态。",
        )

    def _apply_theme(self, theme: ce.CursorTheme) -> bool:
        self._select_theme(theme)
        try:
            scheme_source = 2 if theme.category == "system" else 1
            ok = ce.apply_cursor_mapping(
                cursors=theme.cursors,
                scheme_name=theme.name,
                scheme_source=scheme_source,
            )
            if ok:
                self._set_status(f"✅ 已立即应用「{theme.name}」鼠标样式！移动鼠标即可体验。")
            else:
                self._set_status(f"⚠️ 已写入「{theme.name}」，但系统广播返回异常，请检查权限。")
            self._refresh_active_theme()
            return bool(ok)
        except Exception as exc:
            messagebox.showerror("应用失败", f"切换鼠标样式时出错：\n{exc}")
            return False

    def _apply_selected_theme(self) -> None:
        if self.selected_theme:
            self._apply_theme(self.selected_theme)

    def _on_change_size(self, size_px: int) -> None:
        try:
            ce.set_cursor_size(size_px)
            self.current_size_px = size_px
            self._refresh_size_buttons()
            label = {32: "标准 (32px)", 48: "中号 (48px)", 64: "大号 (64px)"}.get(
                size_px, f"{size_px}px"
            )
            self._set_status(f"✅ 鼠标指针尺寸已切换为 {label}。")
        except Exception as exc:
            messagebox.showerror("设置尺寸失败", str(exc))

    def _show_import_menu(self) -> None:
        menu = tk.Menu(self, tearoff=0, font=(FONT_FAMILY, 9))
        menu.add_command(
            label="📁 从光标文件夹导入（含 .cur / .ani）",
            command=self._import_from_folder,
        )
        menu.add_command(
            label="📄 从 .inf 安装文件导入（自动识别全套映射）",
            command=self._import_from_inf,
        )
        x = self.import_btn.winfo_rootx()
        y = self.import_btn.winfo_rooty() + self.import_btn.winfo_height() + 4
        menu.tk_popup(x, y)

    def _import_from_folder(self) -> None:
        folder = filedialog.askdirectory(title="选择包含 .cur / .ani 光标文件的文件夹")
        if not folder:
            return
        self._do_import(Path(folder))

    def _import_from_inf(self) -> None:
        inf = filedialog.askopenfilename(
            title="选择光标包的 .inf 安装文件",
            filetypes=[("光标安装信息文件", "*.inf"), ("所有文件", "*.*")],
        )
        if not inf:
            return
        self._do_import(Path(inf))

    def _do_import(self, path: Path) -> None:
        default_name = path.parent.name if path.is_file() else path.name
        name = simpledialog.askstring(
            "命名新光标主题",
            "请为导入的鼠标主题取一个名字：",
            initialvalue=default_name,
            parent=self,
        )
        if name is None:
            return
        name = name.strip() or default_name
        try:
            new_theme = ce.import_cursor_pack(path, THEMES_DIR, custom_name=name)
            self.current_category = "all"
            self._reload_themes(select_id=new_theme.id)
            self._set_status(f"🎉 已成功导入主题「{new_theme.name}」({new_theme.description})")
            if messagebox.askyesno(
                "导入成功",
                f"已成功导入主题「{new_theme.name}」！\n{new_theme.description}\n\n是否立即一键应用？",
            ):
                self._apply_theme(new_theme)
        except Exception as exc:
            messagebox.showerror("导入失败", str(exc))

    def _show_restore_menu(self) -> None:
        menu = tk.Menu(self, tearoff=0, font=(FONT_FAMILY, 9))
        menu.add_command(
            label="🔄 恢复为 Windows 默认白色光标（含标准尺寸）",
            command=self._restore_win_default,
        )
        menu.add_command(
            label="⏪ 恢复首次打开本软件前的原始备份",
            command=self._restore_initial_backup,
        )
        x = self.restore_btn.winfo_rootx()
        y = self.restore_btn.winfo_rooty() + self.restore_btn.winfo_height() + 4
        menu.tk_popup(x, y)

    def _restore_win_default(self) -> None:
        try:
            ce.restore_windows_default(reset_size=True)
            self._refresh_active_theme()
            self._set_status("↩️ 已恢复 Windows 默认白色光标与标准尺寸。")
        except Exception as exc:
            messagebox.showerror("恢复失败", str(exc))

    def _restore_initial_backup(self) -> None:
        try:
            ce.restore_backup(BACKUP_FILE)
            self._refresh_active_theme()
            self._set_status("⏪ 已恢复为你首次启动本软件之前的原始鼠标样式。")
        except Exception as exc:
            messagebox.showerror("恢复备份失败", str(exc))

    def _open_selected_folder(self) -> None:
        if self.selected_theme and self.selected_theme.folder:
            folder = self.selected_theme.folder
            if os.path.isdir(folder):
                subprocess.Popen(["explorer", folder])

    def _delete_selected_theme(self) -> None:
        t = self.selected_theme
        if not t or t.category != "custom":
            return
        if not messagebox.askyesno(
            "确认删除", f"确定删除本地导入的主题「{t.name}」吗？\n（仅删除本软件内的副本，不影响你原下载文件夹）"
        ):
            return
        was_active = self.active_theme_id == t.id
        if ce.delete_custom_theme(t):
            if was_active:
                ce.restore_windows_default(reset_size=False)
            self._reload_themes(select_first=True)
            self._set_status(f"🗑 已删除导入主题「{t.name}」。")

    def _set_status(self, msg: str) -> None:
        self._latest_pet_job = None
        self.status_label.configure(text=msg)

    # ==========================================================================
    # 桌面宠物控制台页面 & 一键套装联动
    # ==========================================================================

    def _make_page(self, view: str) -> tk.Frame:
        # Stacked pages stay mapped. Skip covered controls during Tab traversal,
        # leaving Tk's normal focus policy in effect for the visible page.
        name = f"{view}Page"
        focus = self.register(lambda _widget: "" if self.current_view == view else "0")
        self.option_add(f"*{name}*takeFocus", focus)
        return tk.Frame(self.page_host, name=name, bg=BG_APP)

    def _switch_view(self, view: str) -> None:
        if view == self.current_view:
            return
        if view == "pet" and not self._pet_ready:
            self._build_pet_page()
            self.pet_page.place(x=0, y=0, relwidth=1, relheight=1)

        # Mapping hundreds of native child windows on every visit is expensive.
        # Keep both pages in place, including the existing scroll position.
        self.current_view = view
        self._update_nav_styles()
        self._nav_btns[view].focus_set()
        if view == "cursor":
            self.cursor_page.tkraise()
            self._schedule_cards()
        else:
            self.pet_page.tkraise()
            self._refresh_pet_ui()

    def _update_nav_styles(self) -> None:
        for vkey, btn in self._nav_btns.items():
            if vkey == self.current_view:
                btn.configure(bg=PRIMARY, fg="#ffffff")
            else:
                btn.configure(bg=BG_SUBTLE, fg=TEXT_SECONDARY)

    def _on_header_pet_click(self) -> None:
        self._switch_view("pet")
        if self.control_pet == "qianxiao":
            self._qianxiao_cmd()
        elif pb.is_pet_running():
            self._pet_wake()
        else:
            self._pet_start()

    def _init_pet_state(self) -> None:
        self.control_pet = "qianxiao" if pb.qianxiao_hwnd() and not pb.is_pet_running() else "qingxue"
        # Serialize commands per window. A cold launch must never block Tk or
        # allow a later command to start a second copy of the same pet.
        self._pet_workers = {key: ThreadPoolExecutor(max_workers=1) for key in PET_NAMES}
        self._latest_pet_job = None
        self._pet_ready = False

    def _build_pet_page(self) -> None:
        self.pet_cards = {}
        wrap = tk.Frame(self.pet_page, bg=BG_APP)
        wrap.pack(fill="both", expand=True, padx=20, pady=16)

        # 左栏：立绘 + 启停控制 + 一键套装联动
        left_col = tk.Frame(wrap, bg=BG_APP, width=500)
        left_col.pack(side="left", fill="y", padx=(0, 14))
        left_col.pack_propagate(False)

        # 1) 桌宠状态卡片
        hero = tk.Frame(
            left_col,
            bg=BG_SURFACE,
            highlightbackground=BORDER_COLOR,
            highlightthickness=1,
            padx=14,
            pady=6,
        )
        hero.pack(fill="x", pady=(0, 8))

        hero_top = tk.Frame(hero, bg=BG_SURFACE)
        hero_top.pack(fill="x")

        # 桌面宠物立绘缩略图
        portrait_lbl = tk.Label(
            hero_top, bg="#eff6ff", width=102, height=102,
            highlightbackground="#bfdbfe", highlightthickness=1,
        )
        portrait_lbl.pack(side="left", padx=(0, 12))
        bust_path = pb.PET_DIR / "bongo_assets" / "bust_wink.webp"
        if bust_path.is_file():
            try:
                im = Image.open(bust_path).convert("RGBA")
                im.thumbnail((98, 98), Image.Resampling.LANCZOS)
                canvas = Image.new("RGBA", (102, 102), (239, 246, 255, 255))
                canvas.paste(im, ((102 - im.width) // 2, (102 - im.height) // 2), im)
                self._pet_portrait = ImageTk.PhotoImage(canvas)
                portrait_lbl.configure(image=self._pet_portrait)
            except Exception:
                portrait_lbl.configure(text="桌面宠物", font=(FONT_FAMILY, 11, "bold"), fg=PRIMARY)
        else:
            portrait_lbl.configure(text="桌面宠物", font=(FONT_FAMILY, 11, "bold"), fg=PRIMARY)

        hero_info = tk.Frame(hero_top, bg=BG_SURFACE)
        hero_info.pack(side="left", fill="both", expand=True)

        name_line = tk.Frame(hero_info, bg=BG_SURFACE)
        name_line.pack(fill="x")
        tk.Label(
            name_line,
            text="顾晴雪",
            font=(FONT_FAMILY, 12, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_SURFACE,
        ).pack(side="left")

        self.pet_status_pill = tk.Label(
            name_line,
            text="检测中...",
            font=(FONT_FAMILY, 8, "bold"),
            fg=TEXT_SECONDARY,
            bg=BG_SUBTLE,
            padx=8,
            pady=2,
        )
        self.pet_status_pill.pack(side="right")

        tk.Label(
            hero_info,
            text="60FPS Live2D 桌宠 · 键鼠敲击同步\n7 套服装 × 5 套手绘桌台 · 全身巡逻双形态",
            font=(FONT_FAMILY, 8),
            fg=TEXT_MUTED,
            bg=BG_SURFACE,
            wraplength=330,
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(4, 8))

        # 启停按钮组（简洁 2 键：启动/唤起 + 关闭）
        ctrl_row = tk.Frame(hero_info, bg=BG_SURFACE)
        ctrl_row.pack(fill="x")

        self.pet_start_btn = tk.Button(
            ctrl_row,
            text="▶ 启动桌宠",
            font=(FONT_FAMILY, 9, "bold"),
            bg=PRIMARY,
            fg="#ffffff",
            activebackground=PRIMARY_HOVER,
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=14,
            pady=5,
            cursor="hand2",
            command=self._pet_start,
        )
        self.pet_start_btn.pack(side="left", padx=(0, 8))

        self.pet_stop_btn = tk.Button(
            ctrl_row,
            text="⏹ 关闭桌宠",
            font=(FONT_FAMILY, 9),
            bg="#fef2f2",
            fg=DANGER,
            relief="flat",
            bd=0,
            padx=12,
            pady=5,
            cursor="hand2",
            command=self._pet_stop,
        )
        self.pet_stop_btn.pack(side="left")

        # 形态切换行
        mode_row = tk.Frame(hero, bg=BG_SURFACE)
        mode_row.pack(fill="x", pady=(6, 0))
        self._pet_view_btns: Dict[str, tk.Button] = {}
        for vkey, vtext, vcmd in (
            ("bongo_desk", "🎹 敲键盘桌台模式", pb.IDM_VIEW_BONGO_DESK),
            ("full_pet", "🏃 全身自由巡逻模式", pb.IDM_VIEW_FULL_PET),
        ):
            mb = tk.Button(
                mode_row,
                text=vtext,
                font=(FONT_FAMILY, 9, "bold"),
                relief="flat",
                bd=0,
                pady=6,
                cursor="hand2",
                command=lambda c=vcmd, label=vtext: self._pet_cmd(
                    [c], f"已切换为 {label}", pet="qingxue"
                ),
            )
            mb.pack(side="left", fill="x", expand=True, padx=3)
            self._pet_view_btns[vkey] = mb

        self._bind_pet_card(hero, "qingxue")
        self._build_qianxiao_card(left_col)

        # 2) 一键套装联动卡片（鼠标样式 + 服装 + 桌台同步换！）
        combo_box = tk.Frame(
            left_col,
            bg=BG_SURFACE,
            highlightbackground=BORDER_COLOR,
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        combo_box.pack(fill="both", expand=True)

        tk.Label(
            combo_box,
            text="✨ 一键套装联动（点击同步换光标 + 服装 + 桌台）",
            font=(FONT_FAMILY, 9, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_SURFACE,
        ).pack(anchor="w", pady=(0, 8))

        combo_grid = tk.Frame(combo_box, bg=BG_SURFACE)
        combo_grid.pack(fill="both", expand=True)
        for idx, combo in enumerate(pb.THEME_COMBOS):
            r, c = divmod(idx, 2)
            accent = str(combo["accent"])
            card = tk.Frame(
                combo_grid,
                bg=BG_SUBTLE,
                highlightbackground=BORDER_COLOR,
                highlightthickness=1,
                cursor="hand2",
            )
            card.grid(row=r, column=c, sticky="nsew", padx=4, pady=2)
            combo_grid.grid_columnconfigure(c, weight=1, uniform="combo_c")
            combo_grid.grid_rowconfigure(r, weight=1, uniform='combo_rows')

            # 顶部色条
            bar = tk.Frame(card, bg=accent, height=4)
            bar.pack(fill="x")

            inner = tk.Frame(card, bg=BG_SUBTLE, padx=6, pady=1)
            inner.pack(fill="both", expand=True)

            top_l = tk.Frame(inner, bg=BG_SUBTLE)
            top_l.pack(fill="x")
            t_lbl = tk.Label(
                top_l,
                text=str(combo["name"]),
                font=(FONT_FAMILY, 9, "bold"),
                fg=accent,
                bg=BG_SUBTLE,
                anchor="w",
            )
            t_lbl.pack(side="left")

            go_lbl = tk.Label(
                top_l,
                text="套用 ›",
                font=(FONT_FAMILY, 8, "bold"),
                fg="#ffffff",
                bg=accent,
                padx=6,
                pady=1,
            )
            go_lbl.pack(side="right")

            d_lbl = tk.Label(
                inner,
                text=str(combo["desc"]),
                font=(FONT_FAMILY, 8),
                fg=TEXT_SECONDARY,
                bg=BG_SUBTLE,
                wraplength=200,
                justify="left",
                anchor="w",
            )
            # Preserve the action at compact window heights.
            def fit_description(event, desc=d_lbl, title=top_l):
                if event.height >= title.winfo_reqheight() + desc.winfo_reqheight() + 2:
                    if not desc.winfo_manager():
                        desc.pack(fill="x")
                else:
                    desc.pack_forget()
            inner.bind("<Configure>", fit_description)

            for w in (card, bar, inner, top_l, t_lbl, go_lbl, d_lbl):
                w.bind("<Button-1>", lambda _e, cb=combo: self._apply_theme_combo(cb))

        # 右栏：服装 / 桌台皮肤 / 缩放 / 互动 / 开关控制台
        right_col = tk.Frame(
            wrap,
            bg=BG_SURFACE,
            highlightbackground=BORDER_COLOR,
            highlightthickness=1,
            padx=18,
            pady=14,
        )
        right_col.pack(side="right", fill="both", expand=True)

        title = tk.Frame(right_col, bg=BG_SURFACE)
        title.pack(fill="x", pady=(0, 6))
        tk.Label(title, text="当前控制", font=(FONT_FAMILY, 9, "bold"),
                 bg=BG_SURFACE, fg=TEXT_PRIMARY).pack(side="left", padx=(0, 10))
        self.pet_selectors = {}
        for key, name in PET_NAMES.items():
            btn = tk.Button(title, text=name, font=(FONT_FAMILY, 9, "bold"), cursor="hand2",
                            pady=3, padx=12, bd=0, relief="flat",
                            command=lambda target=key: self._select_pet(target))
            btn.pack(side="left", padx=2)
            self.pet_selectors[key] = btn
        self.control_body = tk.Frame(right_col, bg=BG_SURFACE)
        self.control_body.pack(fill="both", expand=True)
        self.control_body.pack_propagate(False)
        self.control_body.bind("<Configure>", self._fit_pet_controls)
        self._build_pet_controls()
        self._pet_ready = True

    def _bind_pet_card(self, card: tk.Frame, pet: str) -> None:
        self.pet_cards[pet] = card

        def bind(widget):
            if isinstance(widget, (tk.Button, tk.Menubutton)):
                return
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", lambda _event: self._select_pet(pet))
            for child in widget.winfo_children():
                bind(child)

        bind(card)

    def _select_pet(self, pet: str) -> None:
        # Selection must never start a pet or apply a cursor theme.
        if self.control_pet != pet:
            self.control_pet = pet
            if self._pet_ready:
                self._show_pet_controls()
            if self.current_view == "pet":
                self._set_status(f"当前控制{PET_NAMES[pet]}，右侧设置只对她生效。")
        self._refresh_pet_ui()

    def _fit_pet_controls(self, event=None) -> None:
        small = self.control_body.winfo_height() < 560
        narrow = self.control_body.winfo_width() < 625
        if getattr(self, "_control_size", None) == (small, narrow):
            return
        self._control_size = (small, narrow)
        for group in (self._all_outfit_btns, self._skin_btns, self._pet_scale_btns,
                      self._action_btns, self._toggle_btns):
            for button in group.values():
                button.configure(pady=0 if small else 4)
        for button, label in self._long_labels.items():
            button.configure(text=label.split(" ", 1)[-1] if narrow else label)

    def _show_pet_controls(self) -> None:
        # Only the outfits and legacy launcher change layout between pets.
        is_qianxiao = self.control_pet == "qianxiao"
        self.control_outfits = pb.QIANXIAO_OUTFITS if is_qianxiao else pb.OUTFITS
        skins = pb.QIANXIAO_SKINS if is_qianxiao else pb.DESK_SKINS
        self._skin_commands = {key: cmd for key, _, cmd, _ in skins}
        for button in self._outfit_btns.values():
            button.grid_remove()
        self._outfit_btns = {}
        for idx, (oid, _, _, _) in enumerate(self.control_outfits):
            button = self._all_outfit_btns[oid]
            button.grid(row=idx // 4, column=idx % 4, sticky="ew", padx=3, pady=3)
            self._outfit_btns[oid] = button
        if is_qianxiao:
            self._legacy_button.pack_forget()
        else:
            self._legacy_button.pack(side="right")

    def _build_pet_controls(self) -> None:
        right_col = self.control_body
        self._long_labels = {}

        outfit_grid = tk.Frame(right_col, bg=BG_SURFACE)
        outfit_grid.pack(fill="x", pady=(0, 6))
        self._outfit_btns: Dict[str, tk.Button] = {}
        self._all_outfit_btns = {}
        for oid, olabel, ocmd, _ in pb.OUTFITS + pb.QIANXIAO_OUTFITS:
            ob = tk.Button(
                outfit_grid,
                text=olabel,
                font=(FONT_FAMILY, 9),
                relief="flat",
                bd=0,
                pady=5,
                cursor="hand2",
                command=lambda cmd=ocmd, name=olabel: self._pet_cmd([cmd], f"换装 · {name}"),
            )
            self._all_outfit_btns[oid] = ob
        for col in range(4):
            outfit_grid.grid_columnconfigure(col, weight=1, uniform="o_col")

        # 手绘桌台皮肤
        tk.Label(
            right_col,
            text="🖥 手绘桌台皮肤（5 套）",
            font=(FONT_FAMILY, 9, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_SURFACE,
        ).pack(anchor="w", pady=(0, 4))

        skin_row = tk.Frame(right_col, bg=BG_SURFACE)
        skin_row.pack(fill="x", pady=(0, 6))
        self._skin_btns: Dict[str, tk.Button] = {}
        for idx, (sid, slabel, _, _) in enumerate(pb.DESK_SKINS):
            sb = tk.Button(
                skin_row,
                text=slabel,
                font=(FONT_FAMILY, 9),
                relief="flat",
                bd=0,
                pady=5,
                cursor="hand2",
                command=lambda key=sid, name=slabel: self._pet_cmd([self._skin_commands[key]], f"🖥 桌台皮肤已切换：{name}"),
            )
            sb.grid(row=0, column=idx, sticky="ew", padx=3)
            skin_row.grid_columnconfigure(idx, weight=1, uniform="s_col")
            self._skin_btns[sid] = sb
            self._long_labels[sb] = slabel

        # 桌宠缩放比例
        tk.Label(
            right_col,
            text="🔍 桌宠显示大小",
            font=(FONT_FAMILY, 9, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_SURFACE,
        ).pack(anchor="w", pady=(0, 4))

        scale_row = tk.Frame(right_col, bg=BG_SURFACE)
        scale_row.pack(fill="x", pady=(0, 6))
        self._pet_scale_btns: Dict[float, tk.Button] = {}
        for idx, (sval, slbl, scmd) in enumerate(pb.SCALES):
            b = tk.Button(
                scale_row,
                text=slbl,
                font=(FONT_FAMILY, 9),
                relief="flat",
                bd=0,
                pady=4,
                cursor="hand2",
                command=lambda cmd=scmd, lbl=slbl: self._pet_cmd([cmd], f"缩放 · {lbl}"),
            )
            b.grid(row=0, column=idx, sticky="ew", padx=3)
            scale_row.grid_columnconfigure(idx, weight=1, uniform="sc_col")
            self._pet_scale_btns[sval] = b

        # 互动动作
        tk.Label(
            right_col,
            text="🎭 快捷互动动作",
            font=(FONT_FAMILY, 9, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_SURFACE,
        ).pack(anchor="w", pady=(0, 4))

        act_row = tk.Frame(right_col, bg=BG_SURFACE)
        act_row.pack(fill="x", pady=(0, 6))
        self._action_btns = {}
        for idx, (albl, acmd) in enumerate(pb.ACTIONS):
            b = tk.Button(
                act_row,
                text=albl,
                font=(FONT_FAMILY, 9),
                bg=BG_SUBTLE,
                fg=TEXT_PRIMARY,
                activebackground="#e2e8f0",
                relief="flat",
                bd=0,
                pady=4,
                cursor="hand2",
                command=lambda cmd=acmd, lbl=albl: self._pet_cmd([cmd], f"已触发动作：{lbl}"),
            )
            b.grid(row=0, column=idx, sticky="ew", padx=3)
            act_row.grid_columnconfigure(idx, weight=1, uniform="act_col")
            self._action_btns[acmd] = b
            self._long_labels[b] = albl

        # 行为开关
        tk.Label(
            right_col,
            text="⚙ 行为与显示开关",
            font=(FONT_FAMILY, 9, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_SURFACE,
        ).pack(anchor="w", pady=(0, 4))

        tog_grid = tk.Frame(right_col, bg=BG_SURFACE)
        tog_grid.pack(fill="x", pady=(0, 2))
        self._toggle_btns: Dict[str, tk.Button] = {}
        for idx, (tkey, tlbl, tcmd) in enumerate(pb.TOGGLES):
            r, c = divmod(idx, 3)
            tb = tk.Button(
                tog_grid,
                text=tlbl,
                font=(FONT_FAMILY, 9),
                relief="flat",
                bd=0,
                pady=4,
                cursor="hand2",
                command=lambda cmd=tcmd, lbl=tlbl: self._pet_cmd([cmd], f"已切换开关：{lbl}"),
            )
            tb.grid(row=r, column=c, sticky="ew", padx=3, pady=2)
            tog_grid.grid_columnconfigure(c, weight=1, uniform="tog_col")
            self._toggle_btns[tkey] = tb

        # 底部实用工具行
        foot_row = tk.Frame(right_col, bg=BG_SURFACE)
        foot_row.pack(fill="x", side="bottom", pady=(6, 0))

        tk.Button(
            foot_row,
            text="📂 打开桌宠素材目录",
            font=(FONT_FAMILY, 8),
            bg=BG_SUBTLE,
            fg=TEXT_SECONDARY,
            relief="flat",
            bd=0,
            padx=10,
            pady=4,
            cursor="hand2",
            command=lambda: subprocess.Popen(["explorer", str(pb.QIANXIAO_DIR if self.control_pet == "qianxiao" else pb.PET_DIR)]),
        ).pack(side="left")

        self._fit_pet_controls()
        self._legacy_button = tk.Button(
            foot_row,
            text="🔄 切换为内置版晴雪",
            font=(FONT_FAMILY, 8),
            bg=BG_SUBTLE,
            fg=TEXT_SECONDARY,
            relief="flat",
            bd=0,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self._pet_restart_bundled,
        )
        self._show_pet_controls()

    def _build_qianxiao_card(self, parent: tk.Frame) -> None:
        card = tk.Frame(parent, bg=BG_SURFACE, highlightbackground=BORDER_COLOR,
                        highlightthickness=1, padx=12, pady=8)
        card.pack(fill="x", pady=(0, 8))
        icon = pb.QIANXIAO_DIR / "bongo_assets" / "tray_icon.png"
        if icon.is_file():
            with Image.open(icon) as im:
                self._qianxiao_icon = ImageTk.PhotoImage(im.resize((68, 68), Image.Resampling.LANCZOS))
            tk.Label(card, image=self._qianxiao_icon, bg="#fff1f5").pack(side="left", padx=(0, 10))
        controls = tk.Frame(card, bg=BG_SURFACE)
        controls.pack(side="left", fill="x", expand=True)
        top = tk.Frame(controls, bg=BG_SURFACE)
        top.pack(fill="x")
        tk.Label(top, text="千筱", font=(FONT_FAMILY, 12, "bold"), bg=BG_SURFACE,
                 fg=TEXT_PRIMARY).pack(side="left")
        self.qianxiao_status = tk.Label(top, font=(FONT_FAMILY, 8), padx=5)
        self.qianxiao_status.pack(side="left", padx=6)
        style = dict(font=(FONT_FAMILY, 9), relief="flat", bd=0, padx=9, pady=3, cursor="hand2")
        self.qianxiao_stop = tk.Button(top, text="关闭", bg="#fef2f2", fg=DANGER,
                                       command=lambda: self._qianxiao_cmd(pb.IDM_EXIT), **style)
        self.qianxiao_stop.pack(side="right")
        self.qianxiao_start = tk.Button(top, bg=PRIMARY, fg="white", command=self._qianxiao_cmd, **style)
        self.qianxiao_start.pack(side="right", padx=6)
        row = tk.Frame(controls, bg=BG_SURFACE)
        row.pack(fill="x", pady=(6, 0))
        for _, name, cmd, _ in pb.QIANXIAO_OUTFITS:
            tk.Button(row, text=name, bg="#fff1f5", fg="#9d174d", **style,
                      command=lambda c=cmd: self._qianxiao_cmd(c)).pack(side="left", fill="x", expand=True, padx=2)
        # Keep both mode buttons accessible beside the avatar.
        view_row = tk.Frame(controls, bg=BG_SURFACE)
        view_row.pack(fill="x", pady=(5, 0))
        self.qianxiao_modes = {}
        for key, name, cmd in (("bongo_desk", "敲键盘桌台", pb.IDM_VIEW_BONGO_DESK),
                               ("full_pet", "全身巡逻", pb.IDM_VIEW_FULL_PET)):
            button = tk.Button(view_row, text=name, **style, command=lambda c=cmd: self._qianxiao_cmd(c))
            button.pack(side="left", fill="x", expand=True, padx=2)
            self.qianxiao_modes[key] = button
        tk.Button(view_row, text="立刻巡逻", bg=BG_SUBTLE, fg=TEXT_PRIMARY, **style,
                  command=lambda: self._qianxiao_cmd(pb.IDM_PATROL_NOW)).pack(side="left", padx=(4, 0))
        more = tk.Menubutton(row, text="更多 ▾", bg=BG_SUBTLE, fg=TEXT_PRIMARY, **style)
        more.bind("<Button-1>", lambda _event: self._select_pet("qianxiao"))
        menu = tk.Menu(more, tearoff=False)
        more.configure(menu=menu)
        more.pack(side="left", padx=(4, 0))
        patrol = tk.Menu(menu, tearoff=False)
        for name, cmd in (("自由漫游", pb.IDM_MODE_FREE), ("沿窗口巡逻", pb.IDM_MODE_WINDOW),
                          ("沿任务栏巡逻", pb.IDM_MODE_TASKBAR)):
            patrol.add_command(label=name, command=lambda c=cmd: self._qianxiao_cmd(c))
        patrol.add_separator()
        for name, cmd in (("切换自动巡逻", pb.IDM_TOGGLE_PATROL), ("切换眼神追踪", pb.IDM_TOGGLE_EYE),
                          ("切换打字锁定", pb.IDM_TOGGLE_BONGO_LOCK), ("切换迷你键盘", pb.IDM_TOGGLE_KEYDECK)):
            patrol.add_command(label=name, command=lambda c=cmd: self._qianxiao_cmd(c))
        menu.add_cascade(label="巡逻设置", menu=patrol)
        menu.add_command(label="挥手", command=lambda: self._qianxiao_cmd(pb.IDM_STATE_WAVE))
        menu.add_command(label="跳跃", command=lambda: self._qianxiao_cmd(pb.IDM_STATE_JUMP))
        menu.add_separator()
        for _, name, cmd, _ in pb.QIANXIAO_SKINS:
            menu.add_command(label=name, command=lambda c=cmd: self._qianxiao_cmd(c))
        menu.add_separator()
        for _, name, cmd in pb.SCALES:
            menu.add_command(label=name, command=lambda c=cmd: self._qianxiao_cmd(c))
        menu.add_separator()
        menu.add_command(label="回到角落", command=lambda: self._qianxiao_cmd(pb.IDM_HOME))

        self._bind_pet_card(card, "qianxiao")

    def _qianxiao_cmd(self, *commands: int) -> None:
        self._pet_cmd(list(commands), "已发送桌宠指令。", pet="qianxiao")

    def _poll_pet_status(self) -> None:
        self._refresh_pet_ui()
        self.after(2000, self._poll_pet_status)

    def _refresh_pet_ui(self) -> None:
        q_running = bool(pb.qianxiao_hwnd())
        running = pb.is_pet_running()
        if not self._pet_ready:
            self._nav_btns["pet"].configure(text="🐾 桌面宠物 ●" if running or q_running else "🐾 桌面宠物")
            return
        configs = {key: pb.read_pet_config(key) for key in PET_NAMES}
        state = (self.control_pet, running, q_running, configs)
        if state == getattr(self, "_last_pet_state", None):
            return
        self._last_pet_state = state
        for key, selector in self.pet_selectors.items():
            active = key == self.control_pet
            accent = "#be185d" if key == "qianxiao" else PRIMARY
            selector.configure(bg=accent if active else BG_SUBTLE, fg="white" if active else TEXT_SECONDARY)
            self.pet_cards[key].configure(highlightbackground=accent if active else BORDER_COLOR,
                                          highlightthickness=2 if active else 1)
        view = configs["qianxiao"]["pet_view"]
        for key, button in self.qianxiao_modes.items():
            button.configure(bg=PRIMARY if key == view else BG_SUBTLE,
                             fg="white" if key == view else TEXT_PRIMARY)
        self.qianxiao_status.configure(text="运行中" if q_running else "未启动",
                                      bg=SUCCESS_BG if q_running else BG_SUBTLE,
                                      fg="#047857" if q_running else TEXT_MUTED)
        self.qianxiao_start.configure(text="唤起千筱" if q_running else "启动千筱")
        self.qianxiao_stop.configure(state="normal" if q_running else "disabled")
        cfg = configs[self.control_pet]

        if running:
            self._nav_btns["pet"].configure(text="🐾 桌面宠物 ●")
            self.pet_status_pill.configure(text="🟢 运行中", bg=SUCCESS_BG, fg="#047857")
            self.pet_start_btn.configure(text="👋 唤起招手")
            self.pet_stop_btn.configure(state="normal")
        else:
            self._nav_btns["pet"].configure(text="🐾 桌面宠物 ●" if q_running else "🐾 桌面宠物")
            self.pet_status_pill.configure(text="⚪ 未启动", bg=BG_SUBTLE, fg=TEXT_MUTED)
            self.pet_start_btn.configure(text="▶ 启动桌宠")
            self.pet_stop_btn.configure(state="disabled")

        # 同步高亮当前形态 / 服装 / 皮肤 / 缩放 / 开关
        cur_view = configs["qingxue"]["pet_view"]
        for vk, btn in self._pet_view_btns.items():
            if vk == cur_view:
                btn.configure(bg=PRIMARY, fg="#ffffff")
            else:
                btn.configure(bg=BG_SUBTLE, fg=TEXT_SECONDARY)

        cur_outfit = str(cfg.get("outfit_id", "cyber"))
        color_map = {oid: ocol for oid, _, _, ocol in self.control_outfits}
        for oid, btn in self._outfit_btns.items():
            if oid == cur_outfit:
                btn.configure(bg=color_map.get(oid, PRIMARY), fg="#ffffff", font=(FONT_FAMILY, 9, "bold"))
            else:
                btn.configure(bg=BG_SUBTLE, fg=TEXT_PRIMARY, font=(FONT_FAMILY, 9))

        cur_skin = str(cfg.get("desk_skin", "sakura"))
        skin_colors = {sid: scol for sid, _, _, scol in pb.DESK_SKINS}
        for sid, btn in self._skin_btns.items():
            if sid == cur_skin:
                btn.configure(bg=skin_colors.get(sid, PRIMARY), fg="#ffffff", font=(FONT_FAMILY, 9, "bold"))
            else:
                btn.configure(bg=BG_SUBTLE, fg=TEXT_PRIMARY, font=(FONT_FAMILY, 9))

        cur_scale = float(cfg.get("scale", 1.0))
        for sv, btn in self._pet_scale_btns.items():
            if abs(sv - cur_scale) < 0.05:
                btn.configure(bg=PRIMARY, fg="#ffffff", font=(FONT_FAMILY, 9, "bold"))
            else:
                btn.configure(bg=BG_SUBTLE, fg=TEXT_PRIMARY, font=(FONT_FAMILY, 9))

        for tkey, tlbl, _ in pb.TOGGLES:
            on = bool(cfg.get(tkey, False))
            btn = self._toggle_btns[tkey]
            if on:
                btn.configure(text=f"✓ {tlbl}", bg=SUCCESS_BG, fg="#047857", font=(FONT_FAMILY, 9, "bold"))
            else:
                btn.configure(text=f"○ {tlbl}", bg=BG_SUBTLE, fg=TEXT_MUTED, font=(FONT_FAMILY, 9))

    @staticmethod
    def _pet_operation(target, commands):
        # Capture the target and command IDs at click time, before selection changes.
        if target == "qianxiao":
            return partial(pb.control_qianxiao, *commands)
        return partial(pb.send_pet_commands, list(commands), auto_start=True)

    def _queue_pet_job(self, target, operation, success, failure):
        self._set_status(f"正在连接{PET_NAMES[target]}…")
        job = self._pet_workers[target].submit(operation)
        self._latest_pet_job = job

        def finish():
            if not job.done():
                self.after(35, finish)
                return
            # An old response must not overwrite a newer action or selection.
            if self._latest_pet_job is job:
                ok = job.exception() is None and job.result()
                self._set_status(success if ok else failure)
            self.after(320, self._refresh_pet_ui)

        self.after(15, finish)

    def _pet_start(self) -> None:
        self._select_pet("qingxue")
        if not pb.is_pet_available():
            messagebox.showerror("缺少桌宠文件", f"未在 {pb.PET_DIR} 找到内置桌宠文件。")
            return

        def start():
            if pb.is_pet_running() and not pb.is_bundled_pet_responsive():
                return pb.restart_with_bundled_pet()
            return pb.start_pet(wait_ready=True)

        self._queue_pet_job("qingxue", start, "🐾 晴雪已启动！拖动可自由摆放，右键也有快捷菜单。",
                            "⚠️ 晴雪启动超时，请检查是否已安装 numpy 与 opencv-python。")

    def _pet_stop(self) -> None:
        self._select_pet("qingxue")
        self._queue_pet_job("qingxue", pb.stop_pet, "⏹ 已关闭晴雪。", "晴雪未能关闭。")

    def _pet_wake(self) -> None:
        self._select_pet("qingxue")
        self._queue_pet_job("qingxue", pb.wake_pet, "👋 已唤起晴雪！", "晴雪未响应。")

    def _pet_restart_bundled(self) -> None:
        self._select_pet("qingxue")
        self._queue_pet_job("qingxue", pb.restart_with_bundled_pet,
                            "🔄 已切换运行内置版晴雪。", "⚠️ 重启内置桌宠失败。")

    def _pet_cmd(self, cmds: List[int], toast: str, pet: Optional[str] = None) -> None:
        target = pet or self.control_pet
        if target != self.control_pet:
            self._select_pet(target)
        name = PET_NAMES[target]
        self._queue_pet_job(target, self._pet_operation(target, cmds),
                            f"{name} · {toast}", f"{name}未响应，请检查运行状态。")

    def _apply_theme_combo(self, combo: Dict[str, object]) -> None:
        # 1. 切换对应的鼠标样式
        cid = str(combo["cursor_id"])
        target_theme = next((t for t in self.themes if t.id == cid), None)
        if not target_theme:
            self._set_status("缺少套装对应的光标主题，已取消联动。")
            return
        if not self._apply_theme(target_theme):
            return
        # 2. 同步切换桌面宠物为 Bongo 桌台 + 对应服装 + 对应桌台皮肤
        self._select_pet(str(combo.get("pet", "qingxue")))
        target = self.control_pet
        cmds = [pb.IDM_VIEW_BONGO_DESK, int(combo["outfit_cmd"]), int(combo["skin_cmd"])]
        self._queue_pet_job(
            target, self._pet_operation(target, cmds),
            f"✨ 已同步应用「{combo['name']}」：鼠标样式 + 桌宠服装 + 桌台皮肤全部就位！",
            "✅ 已切换鼠标样式，但桌宠未能响应，请先点击「启动桌宠」。",
        )


def main() -> None:
    enable_hidpi()
    app = CursorSwitcherApp()
    app.mainloop()


if __name__ == "__main__":
    main()
