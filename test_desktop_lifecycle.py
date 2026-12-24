"""Exercise real Tk and Windows tray without sending print jobs."""
import os
import tempfile
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import Mock, patch
from desktop_lifecycle import DesktopLifecycle
from PIL import ImageGrab


def main():
    from app import enable_dpi_awareness
    enable_dpi_awareness()
    root = tk.Tk()
    root.geometry('700x400')
    app = SimpleNamespace(root=root, pending_jobs=0, cfg=SimpleNamespace(data={}, save=Mock()))
    desktop = DesktopLifecycle(app)
    try:
        root.update()
        desktop.request_close()
        root.update()
        dialog = desktop.dialog
        desktop.request_close()
        assert desktop.dialog is dialog
        screenshot = os.path.join(tempfile.gettempdir(), '小韩快捷打印-关闭选择.png')
        ImageGrab.grab(bbox=(dialog.winfo_rootx(), dialog.winfo_rooty(),
                            dialog.winfo_rootx()+dialog.winfo_width(),
                            dialog.winfo_rooty()+dialog.winfo_height())).save(screenshot)
        dialog.destroy()
        child = tk.Toplevel(root)
        child.title('保留的窗口')
        root.update()
        with patch.object(desktop, '_ensure_tray', side_effect=RuntimeError('test')), patch('desktop_lifecycle.messagebox.showerror') as error:
            desktop.hide()
            error.assert_called_once()
            assert root.state() == 'normal'
        desktop.hide()  # Real tray icon creation.
        root.update()
        assert desktop.icon.visible
        assert root.state() == 'withdrawn' and child.state() == 'withdrawn'
        desktop.restore()
        root.update()
        assert root.state() == 'normal' and child.state() == 'normal'
        app.pending_jobs = 1
        with patch('desktop_lifecycle.messagebox.showinfo') as info:
            desktop.exit_app()
            info.assert_called_once()
        assert not desktop.closed
        app.pending_jobs = 0
        desktop.exit_app()
        assert desktop.closed and desktop.icon is None
        app.cfg.save.assert_called_once()
    finally:
        if not desktop.closed:
            app.pending_jobs = 0
            desktop.exit_app()
    print('PASS close choices / real Windows tray / hide and restore / pending jobs / exit cleanup')


if __name__ == '__main__':
    main()
