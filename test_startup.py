# -*- coding: utf-8 -*-
"""Startup tests: every registry operation is mocked; never enable real startup."""
import unittest
from unittest.mock import MagicMock, patch

import startup


class StartupTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(startup, "winreg")
        self.registry = patcher.start()
        self.addCleanup(patcher.stop)
        self.registry.REG_SZ = 1
        self.registry.REG_EXPAND_SZ = 2
        self.key = self.registry.OpenKey.return_value.__enter__.return_value

    def test_frozen_command_quotes_spaces_and_unicode(self):
        with patch.object(startup.sys, "frozen", True, create=True), patch.object(
                startup.sys, "executable", r"C:\打印 软件\小韩快捷打印.exe"):
            startup.set_enabled(True)
        key = self.registry.CreateKeyEx.return_value.__enter__.return_value
        self.registry.CreateKeyEx.assert_called_once_with(
            self.registry.HKEY_CURRENT_USER, startup.RUN_KEY, 0, self.registry.KEY_SET_VALUE)
        self.registry.SetValueEx.assert_called_once_with(
            key, "XiaohanQuickPrint", 0, 1, '"C:\\打印 软件\\小韩快捷打印.exe"')

    def test_source_command_uses_pythonw_and_absolute_app(self):
        with patch.object(startup.sys, "frozen", False, create=True), patch.object(
                startup.sys, "executable", r"C:\Python 安装\python.exe"), patch.object(
                startup, "__file__", r"D:\项目 文件\小韩\startup.py"):
            self.assertEqual(startup._command(),
                             '"C:\\Python 安装\\pythonw.exe" "D:\\项目 文件\\小韩\\app.py"')

    def test_frozen_command_quotes_even_without_spaces(self):
        with patch.object(startup.sys, "frozen", True, create=True), patch.object(
                startup.sys, "executable", r"C:\app\print.exe"):
            self.assertEqual(startup._command(), '"C:\\app\\print.exe"')

    def test_enabled_reads_actual_current_user_value(self):
        self.registry.QueryValueEx.return_value = ('"C:\\old app.exe"', 1)
        self.assertTrue(startup.is_enabled())
        self.registry.OpenKey.assert_called_once_with(
            self.registry.HKEY_CURRENT_USER, startup.RUN_KEY, 0, self.registry.KEY_QUERY_VALUE)
        self.registry.QueryValueEx.assert_called_once_with(self.key, "XiaohanQuickPrint")

    def test_missing_key_or_value_is_disabled(self):
        self.registry.OpenKey.side_effect = FileNotFoundError
        self.assertFalse(startup.is_enabled())
        self.registry.OpenKey.side_effect = None
        self.registry.QueryValueEx.side_effect = FileNotFoundError
        self.assertFalse(startup.is_enabled())

    def test_empty_or_non_string_value_is_disabled(self):
        for result in (("", 1), (123, 4)):
            self.registry.QueryValueEx.return_value = result
            self.assertFalse(startup.is_enabled())

    def test_disable_deletes_only_our_value(self):
        startup.set_enabled(False)
        self.registry.DeleteValue.assert_called_once_with(self.key, "XiaohanQuickPrint")
        self.registry.CreateKeyEx.assert_not_called()
        self.registry.SetValueEx.assert_not_called()

    def test_disable_missing_key_or_value_is_harmless(self):
        self.registry.OpenKey.side_effect = FileNotFoundError
        startup.set_enabled(False)
        self.registry.OpenKey.side_effect = None
        self.registry.DeleteValue.side_effect = FileNotFoundError
        startup.set_enabled(False)
        self.registry.CreateKeyEx.assert_not_called()

    def test_permission_errors_propagate(self):
        self.registry.OpenKey.side_effect = PermissionError("denied")
        with self.assertRaises(PermissionError):
            startup.is_enabled()
        with self.assertRaises(PermissionError):
            startup.set_enabled(False)
        self.registry.CreateKeyEx.side_effect = PermissionError("denied")
        with self.assertRaises(PermissionError):
            startup.set_enabled(True)


class SettingsStartupTests(unittest.TestCase):
    def setUp(self):
        import ui_settings
        self.ui = ui_settings
        self.window = ui_settings.SettingsWindow.__new__(ui_settings.SettingsWindow)
        self.window._validated_preferences = MagicMock(return_value={})
        self.window._startup_error = None
        self.window._startup_initial = False
        self.window.startup_var = MagicMock()
        self.window.startup_var.get.return_value = True
        self.window.cfg = MagicMock()
        self.window.cfg.data = {}
        self.window.win = MagicMock()
        self.window.app = MagicMock()
        for name in ("sumatra_var", "xc_var", "direct_var", "top_var", "hist_var"):
            setattr(self.window, name, MagicMock())
        for target in ("startup.set_enabled", "messagebox.showerror", "pr.find_sumatra",
                       "apply_ui_preferences", "toast"):
            patcher = patch("ui_settings." + target)
            setattr(self, target.split(".")[-1], patcher.start())
            self.addCleanup(patcher.stop)

    def test_changed_toggle_is_saved(self):
        self.window._save()
        self.set_enabled.assert_called_once_with(True)
        self.window.cfg.save.assert_called_once()
        self.assertTrue(self.window._startup_initial)

    def test_unchanged_toggle_does_not_write_registry(self):
        self.window.startup_var.get.return_value = False
        self.window._save()
        self.set_enabled.assert_not_called()
        self.window.cfg.save.assert_called_once()

    def test_write_error_blocks_save_and_close(self):
        self.set_enabled.side_effect = PermissionError("denied")
        self.window._save()
        self.showerror.assert_called_once()
        self.window.cfg.save.assert_not_called()
        self.window.win.destroy.assert_not_called()
        self.assertEqual(self.window.cfg.data, {})
        self.assertFalse(self.window._startup_initial)

    def test_read_error_blocks_save(self):
        self.window._startup_error = PermissionError("denied")
        self.window._save()
        self.showerror.assert_called_once()
        self.set_enabled.assert_not_called()
        self.window.cfg.save.assert_not_called()
        self.window.win.destroy.assert_not_called()


if __name__ == "__main__":
    unittest.main()
