"""Close choices and tray lifecycle; Tk operations stay on the Tk thread."""
import os
import queue
import tkinter as tk
from tkinter import messagebox
from ui_common import BG, TEXT, MUTED, CARD2, ACCENT, HoverButton, font, apply_theme, center_on, inherit_topmost


class DesktopLifecycle:
    def __init__(self, app):
        self.app, self.root = app, app.root
        self.icon = None
        self.dialog = None
        self.hidden_windows = []
        self.events = queue.Queue()
        self.closed = False
        self.root.protocol('WM_DELETE_WINDOW', self.request_close)
        self.timer = self.root.after(100, self._poll)

    def _poll(self):
        if self.closed:
            return
        try:
            while True:
                action = self.events.get_nowait()
                if action == 'show':
                    self.restore()
                elif action == 'exit':
                    self.restore()
                    self.exit_app()
                    if self.closed:
                        return
        except queue.Empty:
            pass
        self.timer = self.root.after(100, self._poll)

    def request_close(self):
        if self.dialog is not None and self.dialog.winfo_exists():
            self.dialog.lift()
            return
        win = self.dialog = tk.Toplevel(self.root)
        win.title('关闭小韩快捷打印')
        win.configure(bg=BG)
        win.transient(self.root)
        apply_theme(win)
        inherit_topmost(self.root, win)
        tk.Label(win, text='请选择关闭方式', bg=BG, fg=TEXT, font=font(13, 'bold')).pack(anchor='w', padx=20, pady=(18, 8))
        tk.Label(win, text='后台运行：隐藏窗口，打印任务继续处理。\n双击托盘图标，或右键选择“打开主窗口”即可恢复。\n退出程序：结束运行。', bg=BG, fg=MUTED,
                 font=font(10), justify='left', wraplength=420).pack(anchor='w', padx=20)
        row = tk.Frame(win, bg=BG)
        row.pack(fill='x', padx=20, pady=20)
        def choose(action):
            win.destroy()
            self.dialog = None
            action()
        HoverButton(row, '后台运行', lambda: choose(self.hide), bg=ACCENT, fg='white').pack(side='left', padx=(0, 10))
        HoverButton(row, '退出程序', lambda: choose(self.exit_app), bg=CARD2).pack(side='left', padx=(0, 10))
        HoverButton(row, '取消', win.destroy, bg=CARD2).pack(side='left')
        win.bind('<Escape>', lambda e: win.destroy())
        win.grab_set()
        win.update_idletasks()
        center_on(self.root, win)

    def _ensure_tray(self):
        if self.icon is not None:
            return
        import pystray
        from PIL import Image
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'icon.png')
        with Image.open(path) as source:
            image = source.copy()
        from windows_tray import WindowsTray
        icon = WindowsTray('XiaohanQuickPrint', image, '小韩快捷打印 · 后台运行', menu=pystray.Menu(
            pystray.MenuItem('打开主窗口', lambda icon, item: self.events.put('show'), default=True),
            pystray.MenuItem('退出程序', lambda icon, item: self.events.put('exit'))))
        try:
            icon.start_checked()
        except Exception:
            icon.stop()
            raise
        self.icon = icon

    def hide(self):
        try:
            self._ensure_tray()
        except Exception as error:
            messagebox.showerror('无法后台运行', f'无法创建托盘图标，窗口将保持打开。\n{error}', parent=self.root)
            return
        self.hidden_windows = []
        for child in self.root.winfo_children():
            if isinstance(child, tk.Toplevel) and child.state() != 'withdrawn':
                self.hidden_windows.append(child)
                child.withdraw()
        self.root.withdraw()

    def restore(self):
        self.root.deiconify()
        for child in self.hidden_windows:
            if child.winfo_exists():
                child.deiconify()
        self.hidden_windows = []
        self.root.lift()
        self.root.focus_force()

    def exit_app(self):
        if self.app.pending_jobs:
            messagebox.showinfo('仍有打印任务', '打印任务尚未处理完，请选择后台运行。\n任务处理完成后可以退出程序。', parent=self.root)
            return
        try:
            self.app.cfg.data['window_size'] = f'{self.root.winfo_width()}x{self.root.winfo_height()}'
            self.app.cfg.save()
        except Exception:
            pass
        self.closed = True
        self.root.after_cancel(self.timer)
        if self.icon is not None:
            self.icon.stop()
            self.icon = None
        self.root.destroy()
