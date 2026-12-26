"""
灵动桌面 · DeskVibe
Windows 桌面美化二合一工具：25 套鼠标主题一键秒换 + 内置 60FPS 桌面宠物与套装联动。
"""

from __future__ import annotations

import ctypes
import os
import sqlite3
import subprocess
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Dict, List, Optional

from PIL import ImageTk

import cursor_engine as ce
import pet_bridge as pb
from pet_life import NAMES as PET_NAMES
from pet_panel import PanelButton, PetPanel
from theme_generator import ensure_builtin_themes
from ui_style import (
    APP_ICON,
    BG,
    BLUSH,
    FONT,
    GREEN,
    INK,
    LINE,
    MINT,
    MUTED,
    ROSE,
    SAKURA,
    SKY,
    SOFT,
    SUB,
    TINT,
    VIOLET,
    Action,
    SkyHeader,
    ThemeCard,
    box,
    character_art,
    font,
    heading,
    icon,
    label,
)

APP_DIR = Path(__file__).resolve().parent
THEMES_DIR = APP_DIR / "themes"
BACKUP_FILE = APP_DIR / "backup" / "original_cursors.json"

BG_APP = BG
BG_SUBTLE = SOFT
TEXT_PRIMARY = INK
TEXT_SECONDARY = SUB
TEXT_MUTED = MUTED
PRIMARY = VIOLET
SUCCESS_BG = MINT
DANGER = "#c93d54"
FONT_FAMILY = FONT
CATEGORIES = {
    "all": "全部",
    "opensource": "开源精选",
    "builtin": "内置原创",
    "system": "系统自带",
    "custom": "本地导入",
}

# Only the two built-in character themes have a matching desktop pet.
PET_THEMES = {"builtin_01_qingxue": "qingxue", "builtin_02_qianxiao": "qianxiao"}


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
        # Give DeskVibe its own taskbar group instead of pythonw's default icon.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LittleXuan.DeskVibe")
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
        self.current_view: str = "cursor"  # "cursor" | "pet" | "life"

        # 缓存 PhotoImage 避免被 GC 回收
        self._photo_cache: Dict[str, ImageTk.PhotoImage] = {}
        self._ani_frames_cache: Dict[str, List[ImageTk.PhotoImage]] = {}
        self._insp_ani_roles: Dict[str, List[ImageTk.PhotoImage]] = {}
        self._insp_ani_tick: int = 0
        self._card_widgets: Dict[str, ThemeCard] = {}
        self._card_timer = None
        self._presented = False
        self._pending_cards = []
        self._grid_rows = 0
        self._card_height = 186

        self._native_icons = []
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
            if not self._native_icons:
                self._set_native_icons()
            self.attributes("-alpha", 1.0)
            self._presented = True
            self._schedule_cards()
            self._schedule_pet_preparation()
        finally:
            self._painting = False

    def _setup_window_icon(self):
        try:
            self.iconbitmap(default=str(APP_ICON))
        except tk.TclError:
            self.iconphoto(True, *(icon(self, "logo", size=size) for size in (16, 32, 48, 64)))

    def _set_native_icons(self):
        # Tk can stretch the first ICO frame to both sizes on scaled Windows desktops.
        # Override that class default on the mapped top-level window only.
        user = ctypes.WinDLL("user32")
        user.GetParent.restype = user.LoadImageW.restype = ctypes.c_void_p
        hwnd = user.GetParent(ctypes.c_void_p(self.winfo_id()))
        if not hwnd:
            return
        for slot, metric in ((0, 49), (1, 11)):  # ICON_SMALL / LARGE, SM_CXSMICON / CXICON
            size = user.GetSystemMetrics(metric)
            handle = user.LoadImageW(None, str(APP_ICON), 1, size, size, 0x10)  # LR_LOADFROMFILE
            if handle:
                self._native_icons.append(handle)
                user.SendMessageW(ctypes.c_void_p(hwnd), 0x80, slot, ctypes.c_void_p(handle))  # WM_SETICON

    def destroy(self):
        super().destroy()
        for handle in getattr(self, "_native_icons", ()):
            ctypes.windll.user32.DestroyIcon(ctypes.c_void_p(handle))

    def _setup_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.layout(
            "Vertical.TScrollbar",
            [
                (
                    "Vertical.Scrollbar.trough",
                    {
                        "sticky": "ns",
                        "children": [("Vertical.Scrollbar.thumb", {"sticky": "nswe", "expand": True})],
                    },
                )
            ],
        )
        style.configure(
            "Vertical.TScrollbar",
            background="#cbd4e4",
            bordercolor=BG,
            gripcount=0,
            troughcolor=BG_APP,
            borderwidth=0,
            arrowsize=9,
            arrowcolor=BG,
            lightcolor=BG,
            darkcolor=BG,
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

    def _build_ui(self):
        header = SkyHeader(self)
        header.pack(fill="x")
        self._nav_btns = {}
        x = 15
        for key, name, width in (("cursor", "鼠标样式", 96), ("pet", "桌面宠物", 96), ("life", "养成", 82)):
            nav = Action(
                header,
                name,
                partial(self._switch_view, key),
                width,
                42,
                base=SKY,
                glyph="heart" if key == "life" else None,
                fill="white",
                weight=True,
                size=15,
                nav=True,
            )
            nav.place(x=x, y=70)
            x += width + 5
            self._nav_btns[key] = nav

        self.import_btn = Action(
            header,
            "导入光标包",
            self._show_import_menu,
            141,
            40,
            glyph="plus",
            ink="white",
            fill=ROSE,
            base=SAKURA,
            weight=True,
        )
        self.import_btn.place(relx=1, x=-24, y=70, anchor="ne")
        self.restore_btn = Action(
            header, "恢复默认", self._show_restore_menu, 115, 40, glyph="restore", fill="white", base=SAKURA
        )
        self.restore_btn.place(relx=1, x=-174, y=70, anchor="ne")
        self.active_badge = tk.Label(
            header,
            font=font(14, True),
            bg=SAKURA,
            fg=INK,
            image=icon(self, "dot", GREEN, 17),
            compound="left",
        )
        self.active_badge.place(relx=1, x=-25, y=36, anchor="e")

        status = tk.Frame(self, bg="white", height=32)
        status.pack(side="bottom", fill="x")
        status.pack_propagate(False)
        tk.Frame(self, bg=LINE, height=1).pack(side="bottom", fill="x")
        self.status_label = tk.Label(
            status,
            text="  就绪",
            image=icon(self, "check", GREEN, 16),
            compound="left",
            font=font(13),
            fg=SUB,
            bg="white",
            anchor="w",
        )
        self.status_label.pack(side="left", padx=24, fill="x", expand=True)
        self.footer_hint = tk.Label(status, font=font(13), fg=MUTED, bg="white")
        self.footer_hint.pack(side="right", padx=24)
        self.page_host = tk.Frame(self, bg=BG)
        self.page_host.pack(fill="both", expand=True)
        self.life_page = self._make_page("life")
        self.cursor_page = self._make_page("cursor")
        self.cursor_page.place(x=0, y=0, relwidth=1, relheight=1)
        self.inspector = tk.Canvas(self.cursor_page, bg=BG, width=396, bd=0, highlightthickness=0)
        self.inspector.pack(side="right", fill="y", padx=(12, 24), pady=14)
        self._build_inspector()
        left = tk.Frame(self.cursor_page, bg=BG)
        left.pack(side="left", fill="both", expand=True, padx=(18, 0), pady=(12, 8))
        tools = tk.Frame(left, bg=BG, height=46)
        tools.pack(fill="x", padx=(7, 15))
        tools.pack_propagate(False)
        title = tk.Canvas(tools, width=114, height=40, bg=BG, bd=0, highlightthickness=0)
        heading(title, 1, 20, "主题图鉴", 22)
        title.pack(side="left")
        self.result_count = tk.Label(tools, bg=BG, fg=MUTED, font=font(14))
        self.result_count.pack(side="left", padx=10)
        search = tk.Canvas(tools, width=262, height=40, bg=BG, bd=0, highlightthickness=0)
        search.pack(side="right")
        border = box(search, 1, 1, 261, 39, "white", 10, LINE)
        search.create_image(21, 20, image=icon(self, "search", MUTED))
        self.query = tk.StringVar(self)
        self.search = tk.Entry(
            search,
            relief="flat",
            bd=0,
            font=font(14),
            fg=INK,
            bg="white",
            insertbackground=PRIMARY,
            textvariable=self.query,
        )
        self.search.place(x=40, y=5, width=181, height=30)
        self.hint = tk.Label(search, text="搜索主题", fg=MUTED, bg="white", font=font(14), cursor="xterm")
        self.hint.place(x=38, y=5, height=30)
        self.hint.bind("<Button-1>", lambda e: self.search.focus_set())
        self.clear_search = Action(
            search, "", lambda: self.query.set(""), 32, 32, glyph="close", fill="white"
        )
        self.search.bind(
            "<FocusIn>", lambda e: (self.hint.place_forget(), search.itemconfigure(border, outline=PRIMARY))
        )
        self.search.bind(
            "<FocusOut>", lambda e: (self._search_hint(), search.itemconfigure(border, outline=LINE))
        )
        self.search.bind("<Escape>", lambda e: (self.query.set(""), self.focus_set()))
        self.search.bind("<Return>", self._select_result)
        self.bind("<Control-f>", self._find_theme)
        self._search_timer = None
        self.query.trace_add("write", self._on_search)

        filters = tk.Frame(left, bg=BG)
        filters.pack(fill="x", padx=6, pady=(6, 6))
        self._tab_btns = {}
        for key, title in CATEGORIES.items():
            button = Action(
                filters,
                title,
                partial(self._set_category, key),
                85 if key == "all" else 116,
                35,
                base=BG,
                fill=BG,
            )
            button.pack(side="left", padx=(0, 3))
            self._tab_btns[key] = button
        scroll_host = tk.Frame(left, bg=BG)
        scroll_host.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(scroll_host, bg=BG, highlightthickness=0, bd=0, yscrollincrement=28)
        self.vscroll = ttk.Scrollbar(scroll_host, orient="vertical", command=self.canvas.yview)
        self.cards_frame = tk.Frame(self.canvas, bg=BG)
        self._canvas_window = self.canvas.create_window((0, 0), window=self.cards_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.vscroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.cards_frame.bind(
            "<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.bind_all("<MouseWheel>", self._on_mousewheel)
        self.life = None
        from life_panel import illustrations

        art = character_art(self)
        self.life_images = {(pet, 56): art.get((pet, 56)) for pet in PET_NAMES}
        loader = ThreadPoolExecutor(max_workers=1)
        self._life_tiles = loader.submit(illustrations)
        loader.shutdown(wait=False)
        self.after(250, self._prepare_life)
        self.pet_page = self._make_page("pet")
        self._init_pet_state()
        self._update_nav_styles()

    def _find_theme(self, event):
        self._switch_view("cursor")
        self.search.focus_set()
        self.search.selection_range(0, "end")
        return "break"

    def _search_hint(self):
        if not self.query.get() and self.focus_get() is not self.search:
            self.hint.place(x=38, y=5, height=30)
        else:
            self.hint.place_forget()

    def _on_search(self, *_):
        self._search_hint()
        if self.query.get():
            self.clear_search.place(x=225, y=4)
        else:
            self.clear_search.place_forget()
        if self._search_timer is not None:
            self.after_cancel(self._search_timer)
        self._search_timer = self.after(110, self._apply_search)

    def _select_result(self, event):
        if self._search_timer is not None:
            self.after_cancel(self._search_timer)
            self._apply_search()
        if self.filtered_themes:
            self._select_theme(self.filtered_themes[0])

    def _apply_search(self):
        self._search_timer = None
        self._set_category(self.current_category)

    def _build_inspector(self):
        pad = self.inspector
        self.insp_title = tk.Label(pad, font=font(21, True), anchor="w", bg="white", fg=INK)
        self.insp_title.place(x=23, y=19, width=255, height=34)
        self.insp_tag = tk.Label(pad, font=font(13, True), bg=TINT, fg=PRIMARY)
        self.insp_tag.place(x=288, y=23, width=84, height=26)
        self.insp_desc = tk.Label(
            pad, font=font(13), fg=SUB, bg="white", anchor="nw", justify="left", wraplength=350
        )
        self.insp_desc.place(x=23, y=60, width=350, height=61)
        self.grid_stage = tk.Canvas(pad, bg=SOFT, bd=0, highlightthickness=0)
        self.grid_stage.place(x=23, y=153, width=350, height=190)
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
            self.grid_stage.create_text(
                0, 0, text=short_labels.get(role, zh_name), font=font(13), tags=("label", role)
            )
            self.grid_stage.create_text(0, 0, text="", font=font(12), tags=("label", f"default_{role}"))
        self.grid_stage.bind("<Configure>", self._position_roles)

        self._size_btns = {}
        for px, name in ((32, "标准"), (48, "中号"), (64, "大号")):
            self._size_btns[px] = Action(pad, name, partial(self._on_change_size, px), 76, 34)
        self._test_cells = []
        for name, cursor in (("普通", "arrow"), ("手型", "hand2"), ("文本", "xterm"), ("十字", "crosshair")):
            cell = tk.Label(pad, text=name, cursor=cursor, bg=BG, fg=SUB, font=font(14))
            cell.bind("<Enter>", lambda e: e.widget.configure(bg=TINT, fg=PRIMARY))
            cell.bind("<Leave>", lambda e: e.widget.configure(bg=BG, fg=SUB))
            self._test_cells.append(cell)
        self.insp_apply_btn = Action(
            pad, "应用主题", self._apply_selected_theme, fill=PRIMARY, ink="white", weight=True
        )
        self.link_buttons = {}
        for mode, text in (("bongo_desk", "光标 + 桌台"), ("full_pet", "光标 + 巡逻")):
            self.link_buttons[mode] = Action(
                pad,
                text,
                lambda m=mode: self._apply_pet_theme(self.selected_theme, m),
                fill=BLUSH if mode == "full_pet" else TINT,
                ink=ROSE if mode == "full_pet" else PRIMARY,
                weight=True,
            )
        self.open_folder_btn = Action(
            pad, "打开主题目录", self._open_selected_folder, 150, 36, glyph="folder", fill="white"
        )
        self.delete_btn = Action(
            pad, "删除主题", self._delete_selected_theme, 112, 36, glyph="trash", fill="white", ink=DANGER
        )
        pad.bind("<Configure>", self._layout_inspector)

    def _layout_inspector(self, event=None):
        c = self.inspector
        w, h = c.winfo_width(), c.winfo_height()
        if h < 100:
            return
        c.delete("all")
        box(c, 1, 3, w - 2, h, "#d6dff9", 21)
        box(c, 1, 1, w - 2, h - 4, "white", 21, LINE)
        compact = h < 594
        start = 124 if compact else 148
        self.insp_title.place_configure(y=10 if compact else 18)
        self.insp_tag.place_configure(y=15 if compact else 22)
        self.insp_desc.place_configure(y=46 if compact else 58, height=49 if compact else 61)
        heading(c, 24, start - 20, "光标预览", 15, glyph="desk")
        label(c, w - 24, start - 20, "15 种状态", 13, MUTED, anchor="e")
        grid_h = min(334, h - start - (247 if compact else 269))
        self.grid_stage.place_configure(y=start, height=grid_h)
        y = start + grid_h - (9 if compact else 0)
        heading(c, 24, y + 36, "指针大小", 15, glyph="scale")
        for idx, b in enumerate(self._size_btns.values()):
            b.place(x=133 + 81 * idx, y=y + 18, width=78, height=36)
        heading(c, 24, y + 81, "悬停测试", 15, glyph="cursor")
        label(c, w - 24, y + 81, "当前系统光标", 13, MUTED, anchor="e")
        for idx, b in enumerate(self._test_cells):
            b.place(x=24 + 89 * idx, y=y + 101, width=82, height=35)
        c.create_line(24, h - 63, w - 24, h - 63, fill=LINE)
        linked = self.selected_theme and self.selected_theme.id in PET_THEMES
        self.insp_apply_btn.place(x=23, y=h - 115, width=108 if linked else 350, height=43)
        for idx, b in enumerate(self.link_buttons.values()):
            if linked:
                b.place(x=137 + 121 * idx, y=h - 115, width=115, height=43)
            else:
                b.place_forget()
        self.open_folder_btn.place(x=13, y=h - 52)
        self.delete_btn.place(x=w - 137, y=h - 52)

    def _position_roles(self, event):
        for idx, (role, item) in enumerate(self._role_images.items()):
            row, col = divmod(idx, 5)
            x = (col + 0.5) * event.width / 5
            y = (row + 0.5) * event.height / 3
            self.grid_stage.coords(item, x, y - 10)
            self.grid_stage.coords(f"default_{role}", x, y - 10)
            self.grid_stage.coords(role, x, y + 16)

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
        self._empty_card = None
        self.themes = featured_oc + opensource + other_builtin + custom + system
        self._detect_active_theme()
        self._update_tab_counts()
        self._render_cards()
        if not self.filtered_themes:
            self._clear_preview()
            return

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
            self.active_badge.configure(text=f"  使用中  {matched.name[:13]}")
        else:
            self.active_theme_id = None
            label = cur_name or "自定义 / 系统样式"
            self.active_badge.configure(text=f"  使用中  {label[:13]}")

        self._refresh_size_buttons()

    def _refresh_size_buttons(self) -> None:
        nearest = min((32, 48, 64), key=lambda s: abs(s - self.current_size_px))
        for px, btn in self._size_btns.items():
            btn.set(
                fill=TINT if px == nearest else BG,
                ink=PRIMARY if px == nearest else SUB,
                weight=px == nearest,
            )

    def _update_tab_counts(self):
        for key, btn in self._tab_btns.items():
            n = sum(key == "all" or t.category == key for t in self.themes)
            on = key == self.current_category
            btn.set(
                text=f"{CATEGORIES[key]}  {n}",
                fill=PRIMARY if on else "white",
                ink="white" if on else SUB,
                weight=on,
            )

    def _set_category(self, category: str) -> None:
        self.current_category = category
        self.canvas.yview_moveto(0)
        self._update_tab_counts()
        self._render_cards()
        if not self.filtered_themes:
            self._clear_preview()
        elif self.selected_theme not in self.filtered_themes:
            self._select_theme(self.filtered_themes[0], follow_pet=False)

    def _clear_preview(self):
        self.selected_theme = None
        self._insp_ani_roles.clear()
        self._refresh_card_highlights()
        self.insp_title.configure(text="暂无主题")
        self.insp_tag.configure(text="预览")
        self.insp_desc.configure(text="更换分类或关键词，或导入自己的光标包。")
        self.grid_stage.configure(bg=SOFT)
        self.grid_stage.itemconfigure("label", fill=MUTED)
        for item in self._role_images.values():
            self.grid_stage.itemconfigure(item, image="")
        for role in self._role_images:
            self.grid_stage.itemconfigure(f"default_{role}", text="–")
        self.insp_apply_btn.set(text="应用主题", disabled=True, fill=SOFT)
        self.open_folder_btn.set(disabled=True)
        self.delete_btn.set(disabled=True)
        self._layout_inspector()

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
            self.canvas.yview_scroll(int(-3 * (event.delta / 120)), "units")

    def _render_cards(self) -> None:
        self._pending_cards.clear()
        for row in range(self._grid_rows):
            self.cards_frame.grid_rowconfigure(row, minsize=0)
        self._grid_rows = 0
        if self._empty_card is not None:
            self._empty_card.destroy()
            self._empty_card = None
        if self.current_category == "all":
            self.filtered_themes = list(self.themes)
        else:
            self.filtered_themes = [t for t in self.themes if t.category == self.current_category]

        query = self.query.get().strip().casefold()
        if query:
            self.filtered_themes = [
                t for t in self.filtered_themes if query in f"{t.name} {t.description} {t.id}".casefold()
            ]
        matches = {t.id for t in self.filtered_themes}
        for tid, card in self._card_widgets.items():
            if tid not in matches and card.winfo_manager():
                card.grid_remove()
        self.result_count.configure(text=f"{len(self.filtered_themes)} 套主题")

        cols = getattr(self, "_grid_cols", 2)
        for c in range(3):
            self.cards_frame.grid_columnconfigure(c, weight=int(c < cols), uniform="card" if c < cols else "")

        if not self.filtered_themes:
            empty = tk.Label(
                self.cards_frame,
                text="没有匹配的主题，试试其他关键词或分类"
                if query
                else "暂无主题，点击右上角「导入光标包」添加",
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
                card = self._card_widgets[theme.id]
                info = card.grid_info()
                if not info or (int(info["row"]), int(info["column"])) != (r, c):
                    card.grid(row=r, column=c)
            elif r < 3:
                self._build_card(theme, r, c)
            else:
                self._pending_cards.append((theme, r, c))
        self._schedule_cards()

    def _on_scroll(self, first, last):
        self.vscroll.set(first, last)
        self._schedule_cards()

    def _schedule_cards(self):
        if (
            self._presented
            and self._pending_cards
            and self._card_timer is None
            and self.current_view == "cursor"
        ):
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
        def photos(size):
            return [
                self._get_cursor_photo(theme.cursors.get(role, ""), size=size) for role in ce.PREVIEW_ROLES
            ]

        patrol = partial(self._apply_pet_theme, theme, "full_pet") if theme.id in PET_THEMES else None
        card = ThemeCard(
            self.cards_frame,
            theme,
            photos(42),
            partial(self._select_theme, theme),
            partial(self._apply_theme, theme),
            patrol,
            character=PET_THEMES.get(theme.id),
            compact_previews=partial(photos, 32) if patrol else None,
        )
        card.grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
        self._card_widgets[theme.id] = card
        card.set(active=theme.id == self.active_theme_id, selected=theme == self.selected_theme)

    def _update_card_status(self, theme_id):
        if theme_id in self._card_widgets:
            self._card_widgets[theme_id].set(active=self.active_theme_id == theme_id)

    def _refresh_active_theme(self):
        previous = self.active_theme_id
        self._detect_active_theme()
        if previous != self.active_theme_id:
            self._update_card_status(previous)
            self._update_card_status(self.active_theme_id)

    def _refresh_card_highlights(self):
        for tid, card in self._card_widgets.items():
            card.set(selected=self.selected_theme is not None and self.selected_theme.id == tid)

    def _select_theme(self, theme: ce.CursorTheme, *, follow_pet=True) -> None:
        self.selected_theme = theme
        if follow_pet and theme.id in PET_THEMES:
            self._select_pet(PET_THEMES[theme.id])
        self._refresh_card_highlights()

        self.insp_title.configure(text=theme.name, font=font(21, True))
        if self.insp_title.winfo_reqwidth() > 255:
            self.insp_title.configure(font=font(17, True))
            if self.insp_title.winfo_reqwidth() > 255:
                self.insp_title.configure(text=theme.name[:13] + "…")
        self.insp_tag.configure(text=CATEGORIES.get(theme.category, "主题"))
        desc = theme.description or "可预览全部光标状态"
        if theme.source_repo:
            desc += "\n" + theme.source_repo.replace("https://github.com/", "")
        self.insp_desc.configure(text=desc)
        linked = theme.id in PET_THEMES
        self.insp_apply_btn.set(text="仅换光标" if linked else "应用此主题", disabled=False, fill=PRIMARY)
        self._layout_inspector()

        # 用主题自己的预览底色呈现 15 种光标（深色主题如黑金/赛博霓虹更清晰）
        stage_bg = {"builtin_01_qingxue": "#e5f5ff", "builtin_02_qianxiao": "#ffeff7"}.get(
            theme.id, theme.preview_bg
        )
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

        self.open_folder_btn.set(disabled=not (theme.folder and os.path.isdir(theme.folder)))
        self.delete_btn.set(disabled=theme.category != "custom")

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
            target,
            self._pet_operation(target, commands),
            f"已应用「{theme.name}」并为{name}开启{label}。在「桌面宠物」里可以换装或关闭。",
            f"已应用「{theme.name}」，但{name}未响应。请在「桌面宠物」里检查运行状态。",
        )

    def _apply_theme(self, theme: ce.CursorTheme) -> bool:
        self._select_theme(theme)
        try:
            scheme_source = 2 if theme.category == "system" else 1
            ok = ce.apply_cursor_mapping(
                cursors=theme.cursors, scheme_name=theme.name, scheme_source=scheme_source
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
            label = {32: "标准 (32px)", 48: "中号 (48px)", 64: "大号 (64px)"}.get(size_px, f"{size_px}px")
            self._set_status(f"✅ 鼠标指针尺寸已切换为 {label}。")
        except Exception as exc:
            messagebox.showerror("设置尺寸失败", str(exc))

    def _show_import_menu(self) -> None:
        menu = tk.Menu(self, tearoff=0, font=(FONT_FAMILY, 9))
        menu.add_command(label="📁 从光标文件夹导入（含 .cur / .ani）", command=self._import_from_folder)
        menu.add_command(label="📄 从 .inf 安装文件导入（自动识别全套映射）", command=self._import_from_inf)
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
            title="选择光标包的 .inf 安装文件", filetypes=[("光标安装信息文件", "*.inf"), ("所有文件", "*.*")]
        )
        if not inf:
            return
        self._do_import(Path(inf))

    def _do_import(self, path: Path) -> None:
        default_name = path.parent.name if path.is_file() else path.name
        name = simpledialog.askstring(
            "命名新光标主题", "请为导入的鼠标主题取一个名字：", initialvalue=default_name, parent=self
        )
        if name is None:
            return
        name = name.strip() or default_name
        try:
            new_theme = ce.import_cursor_pack(path, THEMES_DIR, custom_name=name)
            self.current_category = "all"
            self.query.set("")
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
            label="🔄 恢复为 Windows 默认白色光标（含标准尺寸）", command=self._restore_win_default
        )
        menu.add_command(label="⏪ 恢复首次打开本软件前的原始备份", command=self._restore_initial_backup)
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
            "确认删除",
            f"确定删除本地导入的主题「{t.name}」吗？\n（仅删除本软件内的副本，不影响你原下载文件夹）",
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
        caution = any(word in msg for word in ("未响应", "失败", "超时", "⚠", "缺少", "未能"))
        self.status_label.configure(
            image=icon(self, "dot" if caution else "check", DANGER if caution else GREEN, 16)
        )
        if len(msg) > 1 and msg[0] in "✅🎉👋✨🗑🔄🐾↩⏪⏹":
            msg = msg[1:].lstrip("️ ")
        self.status_label.configure(text="  " + msg)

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

    def _schedule_pet_preparation(self):
        if not self._pet_ready and self._pet_timer is None:
            self._pet_timer = self.after(650, self._prepare_pet_page)

    def _prepare_pet_page(self):
        self._pet_timer = None
        if self._pet_ready or not self._presented:
            return
        if self._card_timer is not None:
            self._schedule_pet_preparation()
            return
        # Keep the visible cursor page on top. Yield between creating the
        # controls, mapping their windows and laying out the two columns.
        self._build_pet_page()
        self._pet_timer = self.after(40, self._mount_pet_page)

    def _mount_pet_page(self):
        self._pet_timer = None
        if not self._presented or self.current_view != "cursor":
            return
        self.pet_page.lower(self.cursor_page)
        self.pet_page.place(x=0, y=0, relwidth=1, relheight=1)

    def _prepare_life(self):
        if self._life_tiles is None:
            return
        if not self._life_tiles.done():
            self.after(30, self._prepare_life)
            return
        tiles = self._life_tiles.result()
        # Batch the native image uploads to keep the event loop responsive.
        for _ in range(min(6, len(tiles))):
            key, tile = tiles.popitem()
            self.life_images[key] = ImageTk.PhotoImage(tile, master=self)
        if tiles:
            self.after(10, self._prepare_life)
            return
        self._life_tiles = None
        if self.life is not None:
            self.life.invalidate()
            return
        from pet_life import SAVE, LifeStore

        if SAVE.exists():
            try:
                store = LifeStore()
                due = [p.due for p in store.read().values() if p.job]
            except (sqlite3.Error, OSError, ValueError, TypeError):
                return  # Opening the tab reports the error and permits a retry.
            if due:
                delay = max(0, min(due) - store.clock())
                self.after(min(2_147_483_647, int(delay * 1000) + 1), self._mark_payday)

    def _mark_payday(self):
        if self.life is None:
            self._nav_btns["life"].set(dot=True)

    def _switch_view(self, view: str) -> None:
        if view == self.current_view:
            return
        if view == "life" and self.life is None:
            from life_panel import LifePanel

            try:
                self.life = LifePanel(self.life_page, self)
            except (sqlite3.Error, OSError, ValueError, TypeError):
                self._set_status("⚠ 养成存档无法打开，请检查本地存储权限或稍后重试。")
                return
            self.life.pack(fill="both", expand=True)
            self.life_page.place(x=0, y=0, relwidth=1, relheight=1)
        if view == "pet":
            if self._pet_timer is not None:
                self.after_cancel(self._pet_timer)
                self._pet_timer = None
            if not self._pet_ready:
                self._build_pet_page()
            if not self.pet_page.winfo_manager():
                self.pet_page.place(x=0, y=0, relwidth=1, relheight=1)
            self.panel.finish_layout()

        # Mapping hundreds of native child windows on every visit is expensive.
        # Keep both pages in place, including the existing scroll position.
        self.current_view = view
        self._update_nav_styles()
        self._nav_btns[view].focus_set()
        if view == "cursor":
            self.cursor_page.tkraise()
            self._schedule_cards()
        elif view == "life":
            self.life_page.tkraise()
            self.life.refresh()
        else:
            self.pet_page.tkraise()
            self._refresh_pet_ui()

    def _update_nav_styles(self) -> None:
        for key, btn in self._nav_btns.items():
            on = key == self.current_view
            btn.set(selected=on, ink=PRIMARY if on else SUB)
        hints = {
            "cursor": "双击卡片应用光标     ·     Ctrl + F 搜索主题",
            "pet": "点击角色卡片切换控制对象",
            "life": "离线也计时     ·     完工后点击领取薪酬",
        }
        self.footer_hint.configure(text=hints[self.current_view])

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
        self._pet_timer = None

    def _build_pet_page(self) -> None:
        self.pet_assets = {
            "qingxue": pb.PET_DIR / "bongo_assets" / "bust_wink.webp",
            "qianxiao": pb.QIANXIAO_DIR / "bongo_assets" / "tray_icon.png",
        }
        self.panel = PetPanel(self.pet_page, self)
        self.panel.pack(fill="both", expand=True)
        self.pet_cards = {}
        self.pet_selectors = {}
        for key, name in PET_NAMES.items():
            select = partial(self._select_pet, key)
            self.pet_cards[key] = PanelButton(name, select)
            self.pet_selectors[key] = Action(self.panel, name, select, weight=True, size=15)

        self.pet_status_pill = PanelButton("检测中")
        self.pet_start_btn = PanelButton("启动晴雪", self._pet_start, PRIMARY, "white", True)
        self.pet_stop_btn = PanelButton("关闭", self._pet_stop, "#fef2f2", DANGER)
        self._pet_view_btns = {
            key: PanelButton(
                label, partial(self._pet_cmd, [cmd], f"已切换为 {label}", pet="qingxue"), bold=True
            )
            for key, label, cmd in (
                ("bongo_desk", "敲键盘桌台", pb.IDM_VIEW_BONGO_DESK),
                ("full_pet", "全身巡逻", pb.IDM_VIEW_FULL_PET),
            )
        }
        self.qianxiao_status = PanelButton("检测中")
        self.qianxiao_start = PanelButton("启动千筱", self._qianxiao_cmd, PRIMARY, "white")
        self.qianxiao_stop = PanelButton("关闭", partial(self._qianxiao_cmd, pb.IDM_EXIT), "#fef2f2", DANGER)
        self.qianxiao_outfits = [
            PanelButton(name, partial(self._qianxiao_cmd, cmd), "#fff1f5", "#9d174d")
            for _, name, cmd, _ in pb.QIANXIAO_OUTFITS
        ]
        self.qianxiao_modes = {
            "bongo_desk": PanelButton("敲键盘桌台", partial(self._qianxiao_cmd, pb.IDM_VIEW_BONGO_DESK)),
            "full_pet": PanelButton("全身巡逻", partial(self._qianxiao_cmd, pb.IDM_VIEW_FULL_PET)),
        }
        self.patrol_now = PanelButton("立刻巡逻", partial(self._qianxiao_cmd, pb.IDM_PATROL_NOW))
        self.more = PanelButton("更多 ▾", self._show_qianxiao_menu)
        self._all_combo_buttons = [
            (PanelButton(combo["name"], partial(self._apply_theme_combo, combo)), combo)
            for combo in pb.THEME_COMBOS
        ]
        self._all_outfit_btns = {
            oid: PanelButton(label, partial(self._pet_cmd, [cmd], f"换装 · {label}"))
            for oid, label, cmd, _ in pb.OUTFITS + pb.QIANXIAO_OUTFITS
        }
        self._skin_btns = {
            key: PanelButton(
                label,
                lambda k=key, name=label: self._pet_cmd(
                    [self._skin_commands[k]], f"🖥 桌台皮肤已切换：{name}"
                ),
            )
            for key, label, _, _ in pb.DESK_SKINS
        }
        self._pet_scale_btns = {
            value: PanelButton(label, partial(self._pet_cmd, [cmd], f"缩放 · {label}"))
            for value, label, cmd in pb.SCALES
        }
        self._action_btns = {
            cmd: PanelButton(label, partial(self._pet_cmd, [cmd], f"已触发动作：{label}"))
            for label, cmd in pb.ACTIONS
        }
        self._toggle_btns = {
            key: PanelButton(label, partial(self._pet_cmd, [cmd], f"已切换开关：{label}"))
            for key, label, cmd in pb.TOGGLES
        }
        self.folder_button = PanelButton(
            "📂 打开桌宠素材目录",
            lambda: subprocess.Popen(
                ["explorer", str(pb.QIANXIAO_DIR if self.control_pet == "qianxiao" else pb.PET_DIR)]
            ),
        )
        self._legacy_button = PanelButton("🔄 切换为内置版晴雪", self._pet_restart_bundled)
        self._show_pet_controls()
        self._pet_ready = True
        self._refresh_pet_ui()

    def _select_pet(self, pet: str) -> None:
        # Selection must never start a pet or apply a cursor theme.
        if self.control_pet != pet:
            self.control_pet = pet
            if self._pet_ready:
                self._show_pet_controls()
            if self.current_view == "life":
                self.life.refresh()
                self._set_status(f"正在陪伴{PET_NAMES[pet]}，金币和背包由她单独保管。")
            if self.current_view == "pet":
                self._set_status(f"当前控制{PET_NAMES[pet]}，联动套装和右侧设置已同步切换。")
        self._refresh_pet_ui()

    def _show_pet_controls(self) -> None:
        is_qianxiao = self.control_pet == "qianxiao"
        self.combo_buttons = [pair for pair in self._all_combo_buttons if pair[1]["pet"] == self.control_pet]
        self.control_outfits = pb.QIANXIAO_OUTFITS if is_qianxiao else pb.OUTFITS
        skins = pb.QIANXIAO_SKINS if is_qianxiao else pb.DESK_SKINS
        self._skin_commands = {key: cmd for key, _, cmd, _ in skins}
        self._outfit_btns = {oid: self._all_outfit_btns[oid] for oid, *_ in self.control_outfits}

    def _show_qianxiao_menu(self):
        self._select_pet("qianxiao")
        if not hasattr(self, "_qianxiao_menu"):
            self._qianxiao_menu = self._make_qianxiao_menu()
        x, _, _, bottom = self.panel.bounds[self.more]
        self._qianxiao_menu.tk_popup(
            int(self.panel.winfo_rootx() + x), int(self.panel.winfo_rooty() + bottom)
        )

    def _make_qianxiao_menu(self):
        menu = tk.Menu(self.panel, tearoff=False)
        patrol = tk.Menu(menu, tearoff=False)
        for name, cmd in (
            ("自由漫游", pb.IDM_MODE_FREE),
            ("沿窗口巡逻", pb.IDM_MODE_WINDOW),
            ("沿任务栏巡逻", pb.IDM_MODE_TASKBAR),
        ):
            patrol.add_command(label=name, command=lambda c=cmd: self._qianxiao_cmd(c))
        patrol.add_separator()
        for name, cmd in (
            ("切换自动巡逻", pb.IDM_TOGGLE_PATROL),
            ("切换眼神追踪", pb.IDM_TOGGLE_EYE),
            ("切换打字锁定", pb.IDM_TOGGLE_BONGO_LOCK),
            ("切换迷你键盘", pb.IDM_TOGGLE_KEYDECK),
        ):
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

        return menu

    def _qianxiao_cmd(self, *commands: int) -> None:
        self._pet_cmd(list(commands), "已发送桌宠指令。", pet="qianxiao")

    def _poll_pet_status(self) -> None:
        self._refresh_pet_ui()
        self.after(2000, self._poll_pet_status)

    def _refresh_pet_ui(self) -> None:
        q_running = bool(pb.qianxiao_hwnd())
        running = pb.is_pet_running()
        if not self._pet_ready:
            self._nav_btns["pet"].set(dot=running or q_running)
            return
        configs = {key: pb.read_pet_config(key) for key in PET_NAMES}
        state = (self.control_pet, running, q_running, configs)
        if state == getattr(self, "_last_pet_state", None):
            return
        self._last_pet_state = state
        for key, selector in self.pet_selectors.items():
            active = key == self.control_pet
            selector.set(
                fill=(ROSE if key == "qianxiao" else PRIMARY) if active else SOFT,
                ink="white" if active else SUB,
            )
        self.panel.invalidate()
        view = configs["qianxiao"]["pet_view"]
        for key, button in self.qianxiao_modes.items():
            button.configure(
                bg=PRIMARY if key == view else BG_SUBTLE, fg="white" if key == view else TEXT_PRIMARY
            )
        self.qianxiao_status.configure(
            text="运行中" if q_running else "未启动",
            bg=SUCCESS_BG if q_running else BG_SUBTLE,
            fg="#047857" if q_running else TEXT_MUTED,
        )
        self.qianxiao_start.configure(text="唤起千筱" if q_running else "启动千筱")
        self.qianxiao_stop.configure(state="normal" if q_running else "disabled")
        cfg = configs[self.control_pet]

        if running:
            self._nav_btns["pet"].set(dot=True)
            self.pet_status_pill.configure(text="运行中", bg=SUCCESS_BG, fg="#047857")
            self.pet_start_btn.configure(text="唤起晴雪")
            self.pet_stop_btn.configure(state="normal")
        else:
            self._nav_btns["pet"].set(dot=q_running)
            self.pet_status_pill.configure(text="未启动", bg=BG_SUBTLE, fg=TEXT_MUTED)
            self.pet_start_btn.configure(text="启动晴雪")
            self.pet_stop_btn.configure(state="disabled")

        # 同步高亮当前形态 / 服装 / 皮肤 / 缩放 / 开关
        cur_view = configs["qingxue"]["pet_view"]
        for vk, btn in self._pet_view_btns.items():
            if vk == cur_view:
                btn.configure(bg=PRIMARY, fg="#ffffff")
            else:
                btn.configure(bg=BG_SUBTLE, fg=TEXT_SECONDARY)

        cur_outfit = str(cfg.get("outfit_id", "cyber"))
        for oid, btn in self._outfit_btns.items():
            if oid == cur_outfit:
                btn.configure(bg=PRIMARY, fg="#ffffff", font=(FONT_FAMILY, 9, "bold"))
            else:
                btn.configure(bg=BG_SUBTLE, fg=TEXT_PRIMARY, font=(FONT_FAMILY, 9))

        cur_skin = str(cfg.get("desk_skin", "sakura"))
        for sid, btn in self._skin_btns.items():
            if sid == cur_skin:
                btn.configure(bg=PRIMARY, fg="#ffffff", font=(FONT_FAMILY, 9, "bold"))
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
            btn.configure(text=tlbl, checked=on)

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
            if self._latest_pet_job is job and self.control_pet == target:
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

        self._queue_pet_job(
            "qingxue",
            start,
            "🐾 晴雪已启动！拖动可自由摆放，右键也有快捷菜单。",
            "⚠️ 晴雪启动超时，请检查是否已安装 numpy 与 opencv-python。",
        )

    def _pet_stop(self) -> None:
        self._select_pet("qingxue")
        self._queue_pet_job("qingxue", pb.stop_pet, "⏹ 已关闭晴雪。", "晴雪未能关闭。")

    def _pet_wake(self) -> None:
        self._select_pet("qingxue")
        self._queue_pet_job("qingxue", pb.wake_pet, "👋 已唤起晴雪！", "晴雪未响应。")

    def _pet_restart_bundled(self) -> None:
        self._select_pet("qingxue")
        self._queue_pet_job(
            "qingxue", pb.restart_with_bundled_pet, "🔄 已切换运行内置版晴雪。", "⚠️ 重启内置桌宠失败。"
        )

    def _pet_cmd(self, cmds: List[int], toast: str, pet: Optional[str] = None) -> None:
        target = pet or self.control_pet
        if target != self.control_pet:
            self._select_pet(target)
        name = PET_NAMES[target]
        self._queue_pet_job(
            target, self._pet_operation(target, cmds), f"{name} · {toast}", f"{name}未响应，请检查运行状态。"
        )

    def _apply_theme_combo(self, combo: Dict[str, object]) -> None:
        # A queued activation can arrive before the old canvas has repainted.
        target = self.control_pet
        if combo["pet"] != target:
            return
        cid = str(combo["cursor_id"])
        if PET_THEMES.get(cid, target) != target:
            return
        target_theme = next((t for t in self.themes if t.id == cid), None)
        if not target_theme:
            self._set_status("缺少套装对应的光标主题，已取消联动。")
            return
        if not self._apply_theme(target_theme):
            return
        # 2. 同步切换桌面宠物为 Bongo 桌台 + 对应服装 + 对应桌台皮肤
        cmds = [pb.IDM_VIEW_BONGO_DESK, int(combo["outfit_cmd"]), int(combo["skin_cmd"])]
        self._queue_pet_job(
            target,
            self._pet_operation(target, cmds),
            f"已为{PET_NAMES[target]}应用{combo['name']}和{combo['skin']}桌台，系统光标已切换为{target_theme.name}。",
            "✅ 已切换鼠标样式，但桌宠未能响应，请先点击「启动桌宠」。",
        )


def main() -> None:
    enable_hidpi()
    app = CursorSwitcherApp()
    app.mainloop()


if __name__ == "__main__":
    main()
