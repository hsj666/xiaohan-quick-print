"""证件照窗口端到端回归，使用临时文件与模拟打印队列。"""
import os
from pathlib import Path
import tempfile
import time
import tkinter as tk
import unittest
from concurrent.futures import Future
from unittest.mock import patch

from PIL import Image
import pymupdf

import app
import idphoto
import notifications
import printer
import store
import ui_idphoto


def wait_until(root, condition, timeout=8):
    deadline = time.monotonic() + timeout
    while not condition():
        root.update()
        if time.monotonic() > deadline:
            raise AssertionError("界面处理超时")
        time.sleep(0.01)
    root.update()


class PhotoWindowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.tmp = Path(self.temp.name)
        cfg = store.Config(str(self.tmp / "config.json"))
        cfg.data["always_on_top"] = False
        cfg.data["pricing"]["speak"] = False
        self.cfg = cfg
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.errors = []
        self.root.report_callback_exception = lambda *exc: self.errors.append(str(exc))
        self.addCleanup(patch.stopall)
        patch("ui_printers._discover", return_value=(["测试打印机 A", "测试打印机 B"], "测试打印机 A")).start()
        with patch.object(app.store, "Config", return_value=cfg), patch.object(app.App, "_probe_env"):
            self.ui = app.App(self.root)
        self.ui.sumatra = "test-engine"
        self.dialog = self.ui.open_id_photo()
        self.addCleanup(lambda: self.dialog.close() if self.dialog.win.winfo_exists() else None)
        self.source = self.tmp / "照片.jpg"
        Image.new("RGB", (1000, 1400), "#3372a4").save(self.source)
        self.root.update()
        self.assertTrue(self.dialog.load_file(str(self.source)))
        self.assertTrue(self.dialog.update_preview())

    def test_export_preview_actual_size_and_original_preservation(self):
        d = self.dialog
        self.assertEqual(d.count_var.get(), "9")
        self.assertEqual(d.layout.count, 9)
        path = self.tmp / "排版.pdf"
        with patch.object(ui_idphoto.filedialog, "asksaveasfilename", return_value=str(path)):
            self.assertTrue(d.export("pdf"))
        with pymupdf.open(path) as pdf:
            self.assertEqual(pdf.page_count, 1)
            self.assertAlmostEqual(pdf[0].rect.width * 25.4 / 72, 101.6, places=3)
            self.assertEqual(len(pdf[0].get_image_info()), 9)
        path = self.tmp / "排版.jpg"
        with patch.object(ui_idphoto.filedialog, "asksaveasfilename", return_value=str(path)):
            self.assertTrue(d.export("jpg"))
        with Image.open(path) as image:
            self.assertEqual(image.size, (1200, 1800))
            self.assertEqual(image.info["dpi"], (300, 300))
        source = self.source.read_bytes()
        with patch.object(ui_idphoto.filedialog, "asksaveasfilename", return_value=str(self.source)), \
                patch.object(ui_idphoto.messagebox, "showerror") as error:
            self.assertFalse(d.export("jpg"))
            error.assert_called_once()
        self.assertEqual(self.source.read_bytes(), source)

    def test_photo_size_selection_applies_default_counts(self):
        d = self.dialog
        d.photo_combo.set("二寸")
        d.photo_combo.event_generate("<<ComboboxSelected>>")
        wait_until(self.root, lambda: d.count_var.get() == "4" and d.layout.count == 4)
        self.assertEqual(d.count_var.get(), "4")
        self.assertEqual(d.layout.count, 4)
        d.photo_combo.set("一寸")
        d.photo_combo.event_generate("<<ComboboxSelected>>")
        wait_until(self.root, lambda: d.count_var.get() == "9" and d.layout.count == 9)
        self.assertEqual(d.count_var.get(), "9")
        self.assertEqual(d.layout.count, 9)
        self.assertFalse(self.errors, self.errors)

    def test_change_background_then_export_and_print_snapshot(self):
        d = self.dialog
        mask = Image.new("L", (100, 140), 0)
        mask.paste(255, (25, 30, 75, 140))
        source = self.source.read_bytes()
        original = d.cropped.copy()
        with patch("photo_background.portrait_mask", return_value=mask) as infer:
            d.color_buttons["红底"].invoke()
            d.color_buttons["蓝底"].invoke()
            self.assertTrue(all(b.instate(["disabled"]) for b in d.actions))
            wait_until(self.root, lambda: d._mask_future is None)
            self.assertEqual(d.cropped.getpixel((5, 5)), (67, 142, 219))
            d.color_buttons["白底"].invoke()
            self.assertEqual(d.cropped.getpixel((5, 5)), (255, 255, 255))
            self.assertEqual(d.cropped.getpixel((150, 205)), original.getpixel((150, 205)))
            d.color_buttons["红底"].invoke()
            infer.assert_called_once()
        for kind, button, dims in [("single", d.single_button, (295, 413)), ("sheet", d.jpg_button, (1200, 1800))]:
            target = self.tmp / (kind + ".jpg")
            with patch.object(ui_idphoto.filedialog, "asksaveasfilename", return_value=str(target)):
                button.invoke()
            with Image.open(target) as saved:
                self.assertEqual(saved.size, dims)
                self.assertEqual(saved.info["dpi"], (300, 300))
                x, y = d.layout.boxes[0][:2] if kind == "sheet" else (0, 0)
                pixel = saved.getpixel((round(x * 300 / 25.4) + 10, round(y * 300 / 25.4) + 10))
                self.assertLess(max(abs(v - ref) for v, ref in zip(pixel, (217, 0, 27))), 4)
        pdf = self.tmp / "红底.pdf"
        with patch.object(ui_idphoto.filedialog, "asksaveasfilename", return_value=str(pdf)):
            d.pdf_button.invoke()
        with patch.object(self.ui.queue, "add") as queue:
            dialog = d.print_photo()
            wait_until(self.root, lambda: dialog.ready)
            d.color_buttons["原底"].invoke()
            self.assertEqual(d.cropped.tobytes(), original.tobytes())
            for path in (pdf, dialog.batch.items[0][1]):
                with pymupdf.open(path) as doc:
                    self.assertEqual(len(doc[0].get_image_info()), 9)
                    picture = pymupdf.Pixmap(doc, doc[0].get_images()[0][0])
                    self.assertEqual(picture.pixel(5, 5), (217, 0, 27))
            dialog.cancel()
            queue.assert_not_called()
        self.assertEqual(self.source.read_bytes(), source)
        self.assertFalse(self.errors, self.errors)

    def test_new_transparent_photo_disregards_pending_result(self):
        d = self.dialog
        pending = Future()
        pending.set_running_or_notify_cancel()
        path = self.tmp / "透明.png"
        image = Image.new("RGBA", (250, 350), (0, 0, 0, 0))
        image.paste((20, 140, 50, 255), (60, 60, 190, 350))
        image.save(path)
        with patch.object(ui_idphoto._matting_worker, "submit", return_value=pending) as worker:
            d.color_buttons["红底"].invoke()
            d.load_file(path)
            pending.set_result(Image.new("L", (500, 700), 255))
            with patch.object(ui_idphoto.colorchooser, "askcolor", return_value=((40, 120, 160), "#2878a0")):
                d.custom_button.invoke()
            with patch.object(ui_idphoto.colorchooser, "askcolor", return_value=(None, None)):
                d.custom_button.invoke()
            self.root.update()
            worker.assert_called_once()
        self.assertEqual(d.cropped.getpixel((10, 10)), (40, 120, 160))
        self.assertEqual(d.cropped.getpixel((140, 200)), (20, 140, 50))
        d.color_buttons["原底"].invoke()
        self.assertEqual(d.cropped.getpixel((10, 10)), (255, 255, 255))
        self.assertFalse(self.errors, self.errors)

    def test_mask_error_restores_original_and_allows_retry(self):
        d = self.dialog
        original = d.cropped.tobytes()
        with patch("photo_background.portrait_mask", side_effect=ValueError("未识别人像")):
            d.color_buttons["白底"].invoke()
            wait_until(self.root, lambda: d._mask_future is None)
        self.assertEqual(d.cropped.tobytes(), original)
        self.assertIn("已恢复原底", d.message_var.get())
        self.assertFalse(d.single_button.instate(["disabled"]))
        with patch("photo_background.portrait_mask", return_value=Image.new("L", (200, 300), 0)):
            d.color_buttons["红底"].invoke()
            wait_until(self.root, lambda: d._mask_future is None)
            self.assertEqual(d.cropped.getpixel((10, 10)), (217, 0, 27))

    def test_snapshot_survives_photo_window_and_uses_selected_printer(self):
        d = self.dialog
        d.printer_picker.set("测试打印机 B")
        d.copy_var.set("2")
        original = self.cfg.active().copy()
        with patch.object(self.ui.queue, "add") as queue, patch("notifications.speak_amount") as speech:
            confirmation = d.print_photo()
            self.assertIsNotNone(confirmation)
            d.close()
            wait_until(self.root, lambda: confirmation.ready)
            batch = confirmation.batch
            self.assertEqual(batch.preset["printer"], "测试打印机 B")
            self.assertEqual(batch.preset["copies"], 2)
            self.assertEqual(batch.preset["duplex"], "simplex")
            self.assertEqual(batch.preset["color"], "color")
            self.assertEqual(batch.preset["scale"], "noscale")
            self.assertEqual(batch.preset["orientation"], "auto")
            self.assertEqual((batch.pages, batch.sheets), (2, 2))
            settings = printer.build_print_settings(batch.preset)
            self.assertNotIn("paper=", settings)
            self.assertIn("noscale", settings)
            retained = batch.items[0][1]
            self.assertTrue(os.path.isfile(retained))
            self.assertEqual(self.cfg.active(), original)
            self.assertFalse(os.path.exists(batch.items[0][0]))
            confirmation.cancel()
            self.assertFalse(os.path.exists(retained))
            queue.assert_not_called()
            speech.assert_not_called()
        self.assertFalse(self.errors, self.errors)

    def test_invalid_layout_disables_actions_and_can_recover(self):
        d = self.dialog
        d.count_var.set("9999")
        self.assertFalse(d.update_preview())
        self.assertTrue(d.print_button.instate(["disabled"]))
        d.count_var.set("0")
        d.rotate()
        d.zoom_var.set(1.4)
        d.x_var.set(0.2)
        self.assertTrue(d.update_preview())
        self.assertFalse(d.print_button.instate(["disabled"]))
        self.assertEqual(d.rotation, 90)
        for size in ("760x560", "1020x760"):
            d.win.geometry(size)
            self.root.update()
            self.assertLessEqual(d.print_button.winfo_rootx() + d.print_button.winfo_width(),
                                 d.win.winfo_rootx() + d.win.winfo_width())
            self.assertLessEqual(d.print_button.winfo_rooty() + d.print_button.winfo_height(),
                                 d.win.winfo_rooty() + d.win.winfo_height())
        self.assertFalse(self.errors, self.errors)


if __name__ == "__main__":
    unittest.main()

