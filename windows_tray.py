"""Windows tray with optional elevated-message filter and readiness checking."""
import threading
from pystray._win32 import Icon
from pystray._util import win32


class WindowsTray(Icon):
    def _create_window(self, atom):
        hwnd = win32.CreateWindowEx(0, atom, None, win32.WS_POPUP,
                                    0, 0, 0, 0, 0, None,
                                    win32.GetModuleHandle(None), None)
        try:
            # Optional: permits Explorer restart broadcasts across integrity levels.
            win32.ChangeWindowMessageFilterEx(hwnd, win32.WM_TASKBARCREATED,
                                               win32.MSGFLT_ALLOW, None)
        except OSError as error:
            if error.winerror != 5:
                win32.DestroyWindow(hwnd)
                raise
        return hwnd

    def stop(self):
        if self._running:
            self._stop()
            if self._thread is not threading.current_thread():
                self._thread.join(timeout=3)
            self._running = False

    def start_checked(self):
        ready = threading.Event()
        errors = []
        def run():
            try:
                self._run()
            except Exception as error:
                errors.append(error)
                ready.set()
        # _mark_ready normally signals pystray's setup queue. We manage readiness
        # directly, so no setup thread can remain blocked after startup failure.
        def mark_ready():
            try:
                self._running = True
                self.update_menu()
                self.visible = True
            except Exception as error:
                errors.append(error)
            finally:
                ready.set()
        self._mark_ready = mark_ready
        self._thread = threading.Thread(target=run, daemon=True, name='windows-tray')
        self._thread.start()
        if not ready.wait(5):
            raise RuntimeError('托盘初始化超时')
        if errors:
            self.stop()
            raise errors[0]
