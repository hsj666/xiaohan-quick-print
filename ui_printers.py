"""照片排版和打印预检共用的 Windows 打印机选择器。"""
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import ttk
from weakref import WeakSet

import winutil
from ui_common import BG, MUTED, WARN, font

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="printer-list")


def _discover():
    names = winutil.list_printers()
    default = winutil.default_printer()
    return sorted(set(names), key=str.casefold), default


class PrinterPicker(tk.Frame):
    """空字符串表示使用系统默认打印机，仅用户选择会调用 on_change(name)。"""

    def __init__(self, parent, app, value="", on_change=None, compact=False):
        bg = parent.cget("background") if "background" in parent.keys() else BG
        super().__init__(parent, bg=bg)
        self.app = app
        self.on_change = on_change
        self.compact = compact
        self._names = list(getattr(app, "printer_names", None) or [])
        self._default = getattr(app, "default_printer", "") or ""
        self._loading = self._failed = False
        self._timer = None
        if not hasattr(app, "_printer_pickers"):
            app._printer_pickers = WeakSet()
        app._printer_pickers.add(self)
        self.columnconfigure(0, weight=1)
        self.var = tk.StringVar(self)
        self.combo = ttk.Combobox(self, state="readonly", width=12, font=font(10),
                                  textvariable=self.var)
        self.combo.grid(row=0, column=0, sticky="ew")
        self.combo.bind("<<ComboboxSelected>>", self._selected)
        self.refresh_button = ttk.Button(self, text="刷新", command=self.refresh,
                                         width=5, style="Ghost.TButton")
        self.refresh_button.grid(row=0, column=1, padx=(6, 0))
        self.status = tk.Label(self, bg=bg, anchor="w", justify="left", font=font(9), width=1)
        self.status.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 0))
        self.status.bind("<Configure>", lambda e: self.status.configure(wraplength=max(80, e.width - 4)))
        self.bind("<Destroy>", self._destroyed)
        self.set(value)
        if not self._names:
            self.refresh()

    def get(self):
        name = self.var.get()
        return "" if name == self._default_label else name

    def set(self, name):
        self._default_label = "（系统默认打印机）"
        if self.compact and self._default:
            self._default_label = f"系统默认 · {self._default}"
        # 缺失的旧方案设备也保留在列表中，不能自动改投另一台打印机。
        values = [self._default_label, *self._names]
        if name and name not in values:
            values.append(name)
        self.combo.configure(values=values)
        self.var.set(name or self._default_label)
        self._show_status()

    def _selected(self, _event):
        self._show_status()
        if self.on_change:
            self.on_change(self.get())

    def refresh(self):
        if self._loading:
            return
        self._loading = True
        self.refresh_button.configure(state="disabled", text="刷新中")
        self._show_status()
        # 预检和照片窗口可能同时开启，一次查询足够。
        future = getattr(self.app, "_printer_query", None)
        if future is None or future.done():
            self.app._printer_query = _executor.submit(_discover)
        self._timer = self.after(80, self._poll)

    def _poll(self):
        future = self.app._printer_query
        if not future.done():
            self._timer = self.after(80, self._poll)
            return
        self._timer = None
        self._loading = False
        self.refresh_button.configure(state="normal", text="刷新")
        try:
            names, default = future.result()
        except Exception:
            self._failed = True
            self._show_status()
        else:
            self.app.printer_names = names
            self.app.default_printer = default
            # 同步设备清单，各窗口仍保留自己的选择。
            for picker in self.app._printer_pickers:
                picker._failed = False
                picker._names = names
                picker._default = default
                picker.set(picker.get())

    def _destroyed(self, event):
        if event.widget is not self:
            return
        self.app._printer_pickers.discard(self)
        if self._timer is not None:
            self.after_cancel(self._timer)
            self._timer = None

    def _problem(self):
        if self._loading or self._failed:
            return ""
        name = self.get()
        if not self._names and not self._default:
            return "未找到打印机，请检查设备连接后刷新。"
        if name and name not in self._names and name != self._default:
            return "所选打印机不在当前列表中，请刷新或重新选择。"
        if not name and not self._default:
            return "系统未设置默认打印机，请从列表中选择。"
        return ""

    def _show_status(self):
        problem = self._problem()
        if self._loading:
            text = "正在查找打印机…"
        elif self._failed:
            text = "无法读取打印机列表，请稍后刷新。"
        elif problem:
            text = problem
        elif not self.get():
            text = f"系统默认 · {self._default}"
        else:
            text = f"已找到 {len(self._names)} 台打印机"
        warning = problem or (self._failed and not self._loading)
        if self.compact and not warning:
            self.status.grid_remove()
        else:
            self.status.configure(text=text, fg=WARN if warning else MUTED)
            self.status.grid()

    def validate(self):
        problem = self._problem()
        if problem:
            raise ValueError(problem)
        return True
