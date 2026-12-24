"""Real Tk layout and drop-target regression; no printer jobs are submitted."""
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import tkinter as tk
import app
import store
from ui_common import apply_ui_preferences


class ResizeTests(unittest.TestCase):
    def test_sizes_scroll_drop_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = store.Config(os.path.join(tmp, 'config.json'))
            cfg.data['always_on_top'] = False
            cfg.data['presets'] = [store.new_preset('测试方案 ' + str(i)) for i in range(12)]
            root = app.TkinterDnD.Tk() if app.HAS_DND else tk.Tk()
            errors = []
            root.report_callback_exception = lambda *exc: errors.append(str(exc))
            try:
                with patch.object(app.store, 'Config', return_value=cfg), patch.object(app.App, '_probe_env'):
                    ui = app.App(root)
                root.update()
                self.assertEqual(tuple(map(int, root.resizable())), (1, 1))
                for geometry in ('420x360', '600x500', '1100x760'):
                    root.geometry(geometry)
                    root.update()
                    for size in (150, 300, 600):
                        ui.tile_size_var.set(size)
                        ui._tile_scale_changed(size)
                        root.update()
                        self.assertGreater(ui.wall.winfo_height(), 20)
                        self.assertTrue(ui.tile_scale.winfo_ismapped())
                        self.assertTrue(ui.status.winfo_ismapped())
                        self.assertEqual(len(ui.wall.rects), 12)
                        for _, x1, y1, x2, y2 in ui.wall.rects:
                            self.assertGreaterEqual(x1, -1)
                            self.assertLessEqual(x2, ui.wall.winfo_width())
                            self.assertGreater(y2, y1)
                root.geometry('600x500'); root.update()
                ui._tile_scale_changed(300); root.update()
                before = ui.wall.winfo_height()
                ui._tile_font_changed(12)
                small = ui.wall._fit_size('测试', 400, 300)
                ui._tile_font_changed(36)
                large = ui.wall._fit_size('测试', 400, 300)
                self.assertGreater(large, small)
                ui._toggle_controls(); root.update()
                self.assertFalse(ui.controls.winfo_ismapped())
                self.assertTrue(ui.fold_button.winfo_ismapped())
                self.assertGreater(ui.wall.winfo_height(), before)
                saved = store.Config(os.path.join(tmp, 'config.json'))
                self.assertTrue(saved.data['controls_hidden'])
                self.assertEqual(saved.data['tile_font_size'], 36)
                ui._toggle_controls(); root.update()
                self.assertTrue(ui.controls.winfo_ismapped())
                ui._toggle_controls(); root.update()
                ui.wall.yview_moveto(1); root.update()
                last = ui.wall.rects[-1]
                pid, x1, y1, x2, y2 = last
                x = (x1 + x2) / 2 - ui.wall.canvasx(0)
                y = (y1 + y2) / 2 - ui.wall.canvasy(0)
                self.assertEqual(ui.wall.hit(x, y), pid)
                fixture = os.path.join(tmp, '测试 文档.pdf')
                with open(fixture, 'wb') as stream:
                    stream.write(b'fixture')
                with patch.object(ui, 'handle_files') as handle:
                    ui.wall._on_drop(SimpleNamespace(x=x, y=y, data='{' + fixture + '}'))
                    handle.assert_called_once_with([fixture], pid)
                ui._save_tile_size()
                loaded = store.Config(cfg.path) if hasattr(cfg, 'path') else store.Config(os.path.join(tmp, 'config.json'))
                self.assertEqual(loaded.data['tile_layout']['width'], 300)
                ui._reset_tiles(); root.update()
                self.assertEqual(cfg.data['tile_layout']['height'], 0)
                self.assertFalse(errors, errors)
            finally:
                root.destroy()


if __name__ == '__main__':
    unittest.main()
