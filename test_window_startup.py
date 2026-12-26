"""Windows UI tests. Never apply a cursor theme or launch a pet."""

import ctypes
import gc
import tempfile
import time
import unittest
from unittest.mock import patch

import app
import pet_life


class WindowStartupTest(unittest.TestCase):
    def setUp(self):
        themes = [app.ce.CursorTheme(f"theme_{i}", f"Theme {i}", "Preview", "builtin") for i in range(24)]
        themes[1].id = "builtin_02_qianxiao"
        for stub in (
            patch.object(app, "ensure_builtin_themes"),
            patch.object(app.ce, "ensure_initial_backup"),
            patch.object(app.ce, "load_themes_from_dir", return_value=themes),
            patch.object(app.ce, "get_system_themes", return_value=[]),
            patch.object(app.ce, "get_current_cursors", return_value={"cursors": {}}),
        ):
            stub.start()
            self.addCleanup(stub.stop)
        self.ui = app.CursorSwitcherApp()
        self.addCleanup(self.close)
        self.ui.geometry("1280x840+5000+5000")

    def close(self):
        for callback in self.ui.tk.call("after", "info"):
            self.ui.after_cancel(callback)
        self.ui.destroy()
        # Release Tk image/widget cycles on their owning thread before worker tests.
        del self.ui
        gc.collect()

    def settle(self):
        deadline = time.monotonic() + 8
        while True:
            self.ui.update()
            if self.ui._presented and self.ui._card_timer is None:
                return
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.025)

    def test_life_page_shares_selection_and_keeps_accounts_separate(self):
        ui = self.ui
        self.settle()
        now = [1000]
        with (tempfile.TemporaryDirectory() as directory,
              patch.object(app.pb, "life_reaction") as notify,
              patch.object(app.ce, "apply_cursor_mapping") as apply_cursor):
            store = pet_life.LifeStore(directory + "/test.db", lambda: now[0])
            ui._select_pet("qianxiao")
            with patch("life_panel.LifeStore", return_value=store):
                ui._nav_btns["life"].invoke()
            self.settle()
            panel = ui.life

            def click(*uid):
                button = panel.buttons[uid]
                x, y, r, b = panel.bounds[button]
                for event in ("<ButtonPress-1>", "<ButtonRelease-1>"):
                    panel.event_generate(event, x=int((x+r)/2), y=int((y+b)/2))
                self.settle()

            for geometry in ("1100x740", "1280x840"):
                ui.geometry(geometry + "+5000+5000")
                self.settle()
                self.assertEqual(panel.page,"growth")
                self.assertEqual(len(panel.bounds), 17)
                for x, y, r, b in panel.bounds.values():
                    self.assertTrue(0 <= x < r <= panel.winfo_width())
                    self.assertTrue(0 <= y < b <= panel.winfo_height())
            click("qianxiao","jobs","进阶")
            self.assertEqual(panel.buttons["qianxiao","start","cake"].cget("state"),"disabled")
            click("qianxiao","jobs","日常")
            click("qianxiao", "start", "bakery")
            click("qianxiao", "tab", "shop")
            self.assertEqual(len(panel.bounds),27)
            click("qianxiao", "buy", "milk")
            click("qianxiao", "use", "milk")
            notify.assert_called_with("qianxiao", "eat")
            click("select", "qingxue")
            panel.buttons["qianxiao", "buy", "milk"].invoke()
            ui._switch_view("pet")
            self.settle()
            self.assertEqual(ui.control_pet, "qingxue")
            self.assertEqual(len(ui.combo_buttons), 7)
            now[0] += 30
            ui._switch_view("life")
            self.settle()
            self.assertTrue(ui._nav_btns["life"].dot)
            click("select", "qianxiao")
            click("qianxiao", "claim", "bakery")
            self.assertFalse(ui._nav_btns["life"].dot)
            self.assertIs(ui.life, panel)
            notify.assert_called_with("qianxiao", "claim")
            p = store.read()
            self.assertEqual((p["qianxiao"].love, p["qianxiao"].coins, p["qianxiao"].energy), (5, 57, 100))
            self.assertEqual((p["qingxue"].love, p["qingxue"].coins), (0, 60))
            click("qianxiao","tab","growth")
            click("qianxiao","train","craft")
            deck = store.read()["qianxiao"].game["deck"]
            for item in pet_life.SHOP:
                for index,value in enumerate(deck):
                    if value == item:
                        click("qianxiao","flip",index)
            self.assertTrue(store.read()["qianxiao"].chest_ready)
            self.assertIn("qianxiao", panel.results)
            panel._end_review("qianxiao")
            click("qianxiao", "lobby", "")
            click("qianxiao","tab","growth")
            click("qianxiao","chest","")
            self.assertEqual(store.read()["qianxiao"].coins,102)
            self.assertTrue(store.read()["qianxiao"].collected)
            click("qianxiao", "jobs", "街区")
            click("qianxiao", "start", "story")
            click("qianxiao", "jobs", "大师")
            self.assertEqual(panel.buttons["qianxiao","start","stars"].cget("state"), "disabled")
            click("qianxiao", "tab", "shop")
            click("qianxiao", "market", "礼物与训练")
            click("qianxiao", "buy", "palette")
            click("qianxiao", "use", "palette")
            self.assertEqual(store.read()["qianxiao"].level("ideas"), 1)
            click("qianxiao", "tab", "game")
            click("qianxiao", "skill", "voice")
            for mode in ("slide","math","lights"):
                click("qianxiao", mode, "voice")
                g = store.read()["qianxiao"].game
                self.assertEqual((g["mode"], g["skill"]), (mode, "voice"))
                idx = pet_life.neighbors(g["board"].index(8))[0] if mode == "slide" else 0
                if mode == "math":
                    panel.event_generate("<KeyPress-1>")
                    self.assertIn("qianxiao", panel.reviews)
                    panel.buttons["qianxiao","flip",1].invoke()
                    self.assertEqual(store.read()["qianxiao"].game["turns"],1)
                elif mode=="slide":
                    delta=idx-g["board"].index(8)
                    key={3:"Down",-3:"Up",1:"Right",-1:"Left"}[delta]
                    panel.event_generate(f"<KeyPress-{key}>")
                else:
                    click("qianxiao", "flip", idx)
                click("select", "qingxue")
                self.assertFalse(store.read()["qingxue"].game)
                click("select", "qianxiao")
                self.assertEqual(store.read()["qianxiao"].game["turns"], 1)
                if mode != "math":
                    click("qianxiao", "undo", "")
                    self.assertEqual(store.read()["qianxiao"].game["board"],g["board"])
                    click("qianxiao", "hint", "")
                    self.assertIn("hint",store.read()["qianxiao"].game)
                click("qianxiao", "quit", "")
            click("qianxiao","train","voice")
            deck=store.read()["qianxiao"].game["deck"]
            other=next(i for i,key in enumerate(deck) if key!=deck[0])
            panel.event_generate("<KeyPress-q>")
            click("qianxiao","flip",other)
            self.assertIn("qianxiao",panel.reviews)
            panel.buttons["qianxiao","flip",3].invoke()
            self.assertEqual(store.read()["qianxiao"].game["open"], [0,other])
            panel._end_review("qianxiao")
            click("qianxiao","flip",3)
            self.assertEqual(store.read()["qianxiao"].game["open"], [3])
            apply_cursor.assert_not_called()

    def test_character_art_and_compact_controls(self):
        ui = self.ui
        self.settle()
        card = ui._card_widgets["builtin_02_qianxiao"]
        self.assertIs(card.portrait, ui._dv_art["qianxiao", 84])
        self.assertIsNotNone(ui._dv_art["header"])
        self.assertEqual(len(ui._native_icons), 2)
        user = ctypes.WinDLL("user32")
        user.GetParent.restype = user.SendMessageW.restype = ctypes.c_void_p
        hwnd = ctypes.c_void_p(user.GetParent(ctypes.c_void_p(ui.winfo_id())))
        for slot, handle in enumerate(ui._native_icons):
            self.assertEqual(user.SendMessageW(hwnd, 0x7F, slot, 0), handle)  # WM_GETICON
        ui.geometry("1100x740+5000+5000")
        self.settle()
        self.assertIsNotNone(card.narrow_previews)
        # Complete the independent shop preload before checking every Pillow open.
        deadline = time.monotonic() + 5
        while ui._life_tiles is not None:
            self.assertLess(time.monotonic(), deadline)
            ui.update()
            time.sleep(0.01)
        self.assertIn(("milk", 104), ui.life_images)
        self.assertIn(("cards", 56), ui.life_images)
        with patch("ui_style.Image.open", side_effect=AssertionError("art decoded again")):
            ui._prepare_life()
            ui._switch_view("pet")
            for key, accent in (("qingxue", app.PRIMARY), ("qianxiao", app.ROSE)):
                ui._select_pet(key)
                self.settle()
                self.assertIs(getattr(ui.panel, key), ui._dv_art[key, 112])
                self.assertEqual(ui.pet_selectors[key].fill, accent)
                for button in ui._toggle_btns.values():
                    self.assertLess(ui.panel.bounds[button][3], ui.panel.bounds[ui.folder_button][1])
            ui._switch_view("cursor")
            self.settle()

    def test_search_preview_and_shortcuts(self):
        ui = self.ui
        self.settle()
        ui._select_pet("qingxue")
        ui.query.set("builtin_02")
        ui._select_result(None)
        self.settle()
        self.assertEqual([t.id for t in ui.filtered_themes], ["builtin_02_qianxiao"])
        self.assertEqual(ui.control_pet, "qianxiao")
        self.assertEqual(ui.insp_title.cget("text"), "Theme 1")
        self.assertTrue(ui.link_buttons["full_pet"].winfo_ismapped())
        # Filtering must never apply a cursor or start a pet.
        with patch.object(app.ce, "apply_cursor_mapping") as apply_cursor:
            ui.query.set("missing")
            ui._select_result(None)
            self.settle()
            self.assertIsNone(ui.selected_theme)
            self.assertTrue(ui.insp_apply_btn.disabled)
            ui.insp_apply_btn.invoke()
            apply_cursor.assert_not_called()
        ui.clear_search.invoke()
        ui._select_result(None)
        self.settle()
        self.assertEqual(len(ui.filtered_themes), 24)
        self.assertFalse(ui.insp_apply_btn.disabled)
        ui._select_theme(next(t for t in ui.themes if t.id == "theme_0"))
        self.settle()
        self.assertFalse(ui.link_buttons["full_pet"].winfo_ismapped())
        ui._switch_view("pet")
        ui._find_theme(None)
        self.assertEqual(ui.current_view, "cursor")
        ui.geometry("1100x740+5000+5000")
        self.settle()
        cell = ui._test_cells[0]
        self.assertLessEqual(cell.winfo_y() + cell.winfo_height(), ui.insp_apply_btn.winfo_y())
        self.assertLess(ui.delete_btn.winfo_y() + ui.delete_btn.winfo_height(), ui.inspector.winfo_height())
        self.assertTrue(ui._card_widgets[ui.themes[0].id].winfo_ismapped())

    def test_card_preview_apply_and_patrol_are_distinct(self):
        ui = self.ui
        self.settle()
        ui._select_pet("qingxue")
        card = ui._card_widgets["builtin_02_qianxiao"]

        def click(x, y):
            for event in ("<ButtonPress-1>", "<ButtonRelease-1>"):
                card.event_generate(event, x=int(x), y=int(y))
            self.settle()

        def click_action(action):
            x, y, r, b, _ = next(rect for rect in card.targets if rect[-1] is action)
            click((x + r) / 2, (y + b) / 2)

        with (
            patch.object(app.ce, "apply_cursor_mapping", return_value=True) as apply_cursor,
            patch.object(app.pb, "control_qianxiao", return_value=True) as sent,
            patch.object(app.pb, "send_pet_commands") as qingxue,
        ):
            click(50, 50)
            self.assertEqual(ui.control_pet, "qianxiao")
            apply_cursor.assert_not_called()
            click_action(card.apply)
            apply_cursor.assert_called_once()
            sent.assert_not_called()
            click_action(card.patrol)
            self.assertEqual(apply_cursor.call_count, 2)
            ui._latest_pet_job.result(timeout=2)
            sent.assert_called_once_with(app.pb.IDM_VIEW_FULL_PET, app.pb.IDM_PATROL_NOW)
            qingxue.assert_not_called()

    def test_open_before_idle_preparation(self):
        ui = self.ui
        self.assertFalse(ui._pet_ready)
        ui._switch_view("pet")
        self.settle()
        self.assertIsNone(ui._pet_timer)
        self.assertTrue(ui.panel.winfo_ismapped())
        self.assertIn(ui._toggle_btns["eye_tracking"], ui.panel.bounds)

    def test_first_paint_restore_and_scroll(self):
        ui = self.ui
        self.assertFalse(ui._pet_ready)
        self.assertEqual(float(ui.attributes("-alpha")), 0)
        self.settle()
        self.assertEqual(float(ui.attributes("-alpha")), 1)
        self.assertTrue(ui.grid_stage.winfo_ismapped())
        self.assertEqual(len(ui._role_images), 15)
        self.assertLess(len(ui._card_widgets), len(ui.themes))
        deadline = time.monotonic() + 5
        while not ui._pet_ready or ui._pet_timer is not None or ui.panel._right_id is not None:
            self.assertLess(time.monotonic(), deadline)
            ui.update()
            time.sleep(0.025)
        self.assertIs(ui.page_host.winfo_children()[-1], ui.cursor_page)
        self.assertTrue(ui.panel.winfo_ismapped())
        self.assertIn(ui._skin_btns["ice"], ui.panel.bounds)
        panel = ui.panel
        ui.canvas.yview_moveto(1)
        self.settle()
        self.assertTrue(ui._card_widgets[ui.themes[-1].id].winfo_ismapped())
        ui._set_category("custom")
        self.settle()
        self.assertFalse(ui._pending_cards)
        self.assertTrue(ui._empty_card.winfo_ismapped())
        ui._set_category("all")
        ui._select_theme(ui.themes[1])
        self.settle()
        ui.canvas.yview_moveto(0.35)
        self.settle()
        saved_position = ui.canvas.yview()
        cards = dict(ui._card_widgets)
        ui._switch_view("pet")
        self.settle()

        self.assertIs(ui.panel, panel)
        remaps = []
        ui.cursor_page.bind("<Map>", lambda e: remaps.append(e.widget), add=True)
        ui.cursor_page.bind("<Unmap>", lambda e: remaps.append(e.widget), add=True)
        ui.tk_focusNext()  # Load Tk's focus traversal procedures.
        with patch.object(ui, "_reload_themes") as reload_themes, patch.object(ui, "_build_card") as build:
            for view in ("cursor", "cursor", "pet", "cursor", "pet"):
                ui._switch_view(view)
                self.settle()
                self.assertTrue(ui.cursor_page.winfo_ismapped())
                self.assertTrue(ui.pet_page.winfo_ismapped())
                expected = ui.cursor_page if view == "cursor" else ui.pet_page
                self.assertIs(ui.page_host.winfo_children()[-1], expected)
                self.assertEqual(ui.canvas.yview(), saved_position)
                self.assertEqual(ui._card_widgets, cards)
                self.assertIs(ui.selected_theme, ui.themes[1])
                for key, button in (("cursor", ui._tab_btns["all"]), ("pet", ui.pet_selectors["qianxiao"])):
                    self.assertEqual(int(ui.tk.call("tk::FocusOK", str(button))), int(view == key))
            reload_themes.assert_not_called()
            build.assert_not_called()
        self.assertEqual(remaps, [])
        ui.iconify()
        ui.update()
        self.assertEqual(float(ui.attributes("-alpha")), 0)
        ui.deiconify()
        self.settle()
        self.assertEqual(float(ui.attributes("-alpha")), 1)
        self.assertIn(ui._outfit_btns["pink_coat"], ui.panel.bounds)
        self.assertEqual(ui.control_pet, "qianxiao")


if __name__ == "__main__":
    unittest.main()
