"""选机和预检回归。打印队列、语音与系统设备查询均使用替身。"""
from concurrent.futures import Future
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import preflight
import printer as pr
import ui_printers
from ui_printers import PrinterPicker


class PrinterPickerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as error:
            raise unittest.SkipTest(f"当前环境无法启动 Tk：{error}") from error
        cls.root.withdraw()
        cls.addClassCleanup(cls.root.destroy)

    def setUp(self):
        self.app = SimpleNamespace(
            root=self.root, printer_names=["一号机", "二号机"], default_printer="一号机",
            cfg=SimpleNamespace(data={"pricing": {"speak": False}}), _submit_confirmed=Mock())

    def picker(self, **kwargs):
        picker = PrinterPicker(self.root, self.app, **kwargs)
        self.addCleanup(picker.destroy)
        return picker

    def select(self, picker, name):
        picker.var.set(name)
        picker.combo.event_generate("<<ComboboxSelected>>")

    def test_default_and_unavailable_printer(self):
        changed = Mock()
        picker = self.picker(on_change=changed, compact=True)
        self.assertEqual(picker.get(), "")
        self.assertTrue(picker.validate())
        self.assertIn("一号机", picker.var.get())
        picker.set("旧打印机")
        changed.assert_not_called()
        self.assertIn("旧打印机", picker.combo.cget("values"))
        with self.assertRaisesRegex(ValueError, "重新选择"):
            picker.validate()
        self.select(picker, "二号机")
        changed.assert_called_once_with("二号机")
        self.assertTrue(picker.validate())
        self.assertEqual(self.app.default_printer, "一号机")

    def test_pending_empty_error_and_recovery(self):
        self.app.printer_names = []
        self.app.default_printer = ""
        future = Future()
        with patch.object(ui_printers._executor, "submit", return_value=future):
            picker = self.picker()
            self.assertTrue(picker.validate())
            future.set_result(([], ""))
            self.flush_query(picker)
            with self.assertRaisesRegex(ValueError, "未找到打印机"):
                picker.validate()

            future = Future()
            future.set_exception(RuntimeError("failed"))
            with patch.object(ui_printers._executor, "submit", return_value=future):
                picker.refresh()
            self.flush_query(picker)
            self.assertIn("稍后刷新", picker.status.cget("text"))
            self.assertTrue(picker.validate())

        with patch.object(ui_printers.winutil, "list_printers", return_value=["新打印机"]), \
                patch.object(ui_printers.winutil, "default_printer", return_value=""):
            picker.refresh()
            self.app._printer_query.result(timeout=3)
            self.flush_query(picker)
        with self.assertRaisesRegex(ValueError, "未设置默认"):
            picker.validate()
        picker.set("新打印机")
        self.assertTrue(picker.validate())
        self.assertEqual(self.app.printer_names, ["新打印机"])

    def flush_query(self, picker):
        picker.after_cancel(picker._timer)
        picker._poll()

    def test_refresh_across_windows_preserves_each_selection(self):
        changed = Mock()
        first = self.picker(compact=True)
        second = self.picker(value="二号机", on_change=changed)
        future = Future()
        with patch.object(ui_printers._executor, "submit", return_value=future) as submit:
            first.refresh()
            second.refresh()
            submit.assert_called_once()
        future.set_result((["三号机"], "三号机"))
        self.flush_query(first)
        self.flush_query(second)
        self.assertEqual(first.get(), "")
        self.assertIn("三号机", first.var.get())
        self.assertEqual(second.get(), "二号机")
        self.assertIn("三号机", second.combo.cget("values"))
        with self.assertRaises(ValueError):
            second.validate()
        changed.assert_not_called()

    def test_destroy_during_query_drops_late_results(self):
        future = Future()
        picker = self.picker()
        with patch.object(ui_printers._executor, "submit", return_value=future):
            picker.refresh()
        timer = picker._timer
        picker.destroy()
        future.set_result((["三号机"], "三号机"))
        self.assertNotIn(timer, self.root.tk.call("after", "info"))
        self.assertEqual(self.app.default_printer, "一号机")

    def preflight(self):
        preset = {"printer": "一号机", "copies": 1, "_pricing": {"mono": "0.20"}}
        future = Future()
        with patch.object(preflight._executor, "submit", return_value=future):
            dialog = preflight.PreflightWindow(self.app, ["相片.pdf"], preset, "mock.exe")
        self.addCleanup(dialog.win.destroy)
        batch = preflight.PreparedBatch(preset)
        self.addCleanup(batch.close)
        batch.items.append(("相片.pdf", "快照.pdf", pr.PrintResult(True, source_pages=1)))
        return preset, dialog, future, batch

    @patch("notifications.speak_amount")
    def test_change_during_preparation_and_confirm_once_muted(self, speak):
        preset, dialog, future, batch = self.preflight()
        self.select(dialog.printer_picker, "二号机")
        future.set_result(batch)
        dialog._poll()
        dialog.copies_var.set("3")
        dialog._apply_copies()
        self.assertTrue(dialog.ready)
        self.assertIn("二号机", dialog.summary.cget("text"))
        speak.assert_not_called()
        dialog.confirm()
        dialog.confirm()
        self.app._submit_confirmed.assert_called_once_with(batch, "mock.exe")
        self.assertEqual(batch.preset["printer"], "二号机")
        self.assertEqual(batch.preset["copies"], 3)
        self.assertEqual(preset["printer"], "一号机")

    @patch("preflight.messagebox.showwarning")
    def test_failed_validation_and_cancel_never_submit(self, warning):
        _, dialog, future, batch = self.preflight()
        future.set_result(batch)
        dialog._poll()
        dialog.printer_picker.set("已移除的设备")
        dialog.confirm()
        warning.assert_called_once()
        self.assertFalse(dialog.session.submitted)
        self.select(dialog.printer_picker, "二号机")
        dialog.cancel()
        dialog.confirm()
        self.app._submit_confirmed.assert_not_called()
        self.assertIsNone(batch.directory)

    @patch("notifications.speak_amount")
    def test_switch_to_default_during_speech(self, speak):
        self.app.cfg.data["pricing"]["speak"] = True
        _, dialog, future, batch = self.preflight()
        voice = speak.return_value = Future()
        future.set_result(batch)
        dialog._poll()
        speak.assert_called_once()
        self.assertTrue(dialog.ready)
        self.app.cfg.data["pricing"]["speak"] = False
        voice.set_exception(RuntimeError("late failure"))
        dialog._poll_voice()
        self.assertNotIn("播报失败", dialog.copies_hint.cget("text"))
        dialog.printer_picker.set("")
        dialog.confirm()
        self.assertEqual(batch.preset["printer"], "")
        self.app._submit_confirmed.assert_called_once()


if __name__ == "__main__":
    unittest.main()
