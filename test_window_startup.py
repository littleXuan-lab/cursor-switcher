"""Windows UI tests. Never apply a cursor theme or launch a pet."""
import gc
import time
import unittest
from unittest.mock import patch

import app


class WindowStartupTest(unittest.TestCase):
    def setUp(self):
        themes = [
            app.ce.CursorTheme(f"theme_{i}", f"Theme {i}", "Preview", "builtin")
            for i in range(24)
        ]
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

    def test_first_paint_restore_and_scroll(self):
        ui = self.ui
        self.assertEqual(float(ui.attributes("-alpha")), 0)
        self.settle()
        self.assertEqual(float(ui.attributes("-alpha")), 1)
        self.assertTrue(ui.grid_stage.winfo_ismapped())
        self.assertEqual(len(ui._role_images), 15)
        self.assertLess(len(ui._card_widgets), len(ui.themes))
        self.assertFalse(ui._pet_ready)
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
        self.assertTrue(ui._outfit_btns["pink_coat"].winfo_ismapped())
        self.assertEqual(ui.control_pet, "qianxiao")


if __name__ == "__main__":
    unittest.main()
