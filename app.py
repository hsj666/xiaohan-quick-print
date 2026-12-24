# -*- coding: utf-8 -*-
"""小韩快捷打印 —— 主程序。"""
import os
import copy
from decimal import Decimal
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import pdftools
import printer as pr
import store
import notifications
from ui_common import (
    ACCENT, BG, BORDER, CARD, CARD2, ERR, MUTED, OK, TEXT, WARN,
    HoverButton, apply_theme, font, toast, center_on, inherit_topmost,
)
from ui_tiles import TileWall

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD

    HAS_DND = True
except Exception:  # noqa: BLE001
    DND_FILES = None
    TkinterDnD = None
    HAS_DND = False


def enable_dpi_awareness():
    if os.name != "nt":
        return
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:  # noqa: BLE001
        pass


APP_NAME = "小韩快捷打印"
APP_VER = "2.8.0"


# ================================================================== 主窗口
class App:
    def __init__(self, root):
        self.root = root
        self.cfg = store.Config()
        self.queue = pr.PrintQueue()
        self.sumatra = pr.find_sumatra(self.cfg)
        self.default_printer = ""
        self.printer_names = []
        notifications.set_enabled(notifications.is_enabled(self.cfg.data))
        self.sound_var = tk.BooleanVar(value=notifications.is_enabled(self.cfg.data))
        self.last_files = []
        self.direct_var = tk.BooleanVar(value=self.cfg.data.get("direct_print", True))
        self._drag_highlight = False

        root.title(f"{APP_NAME}  v{APP_VER}")
        saved_size = self.cfg.data.get("window_size", "1000x620")
        import re
        if not re.fullmatch(r"\d{3,4}x\d{3,4}", str(saved_size)):
            saved_size = "1000x620"
        root.geometry(saved_size)
        root.minsize(420, 360)
        root.resizable(True, True)
        root.configure(bg=BG)
        apply_theme(root)
        self._set_icon()

        self.pending_jobs = 0
        self._build()
        from ui_common import apply_ui_preferences
        apply_ui_preferences(root, self.cfg)
        self._refresh_preset_bar()

        root.after(120, self._probe_env)
        root.bind("<Control-o>", lambda _e: self.choose_files())
        root.bind("<Control-O>", lambda _e: self.choose_files())
        root.bind("<F5>", lambda _e: self._refresh_preset_bar())

    # ------------------------------------------------------------ 图标
    def _set_icon(self):
        ico = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.ico")
        try:
            if os.path.isfile(ico):
                self.root.iconbitmap(ico)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ 环境探测
    def _probe_env(self):
        def work():
            self.sumatra = pr.find_sumatra(self.cfg)
            def apply():
                if not self.sumatra:
                    self._set_status(
                        "⚠ 没有找到打印引擎（SumatraPDF.exe），请到「设置」里指定", WARN
                    )
                else:
                    self._set_status("就绪 · 拖入文件，核对金额和张数后打印", OK)
                self._refresh_preset_bar()
            try:
                self.root.after(0, apply)
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ 布局
    def _build(self):
        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill="both", expand=True, padx=16, pady=(12, 10))

        fold_row = tk.Frame(outer, bg=BG)
        fold_row.pack(fill="x")
        self.fold_button = HoverButton(fold_row, "收起操作区 ▴", self._toggle_controls,
                                       pad=(8, 2), f=font(9))
        self.fold_button.pack(side="right")
        self.controls = tk.Frame(outer, bg=BG)
        self.controls.pack(fill="x")

        # ---- 顶栏
        bar = tk.Frame(self.controls, bg=BG)
        bar.pack(fill="x")

        tk.Label(bar, text="\U0001F4C4", bg=BG, fg=ACCENT,
                 font=(font()[0], 18)).pack(side="left")
        t1 = tk.Frame(bar, bg=BG)
        t1.pack(side="left", padx=(8, 0))
        tk.Checkbutton(
            bar, text="声音播放", variable=self.sound_var,
            command=lambda: self.set_sound_enabled(self.sound_var.get()),
            bg=BG, fg=MUTED, selectcolor=CARD2, activebackground=BG,
            activeforeground=TEXT, font=font(9), bd=0, highlightthickness=0,
            cursor="hand2",
        ).pack(side="right")
        tk.Label(t1, text=APP_NAME, bg=BG, fg=TEXT,
                 font=(font()[0], 14, "bold")).pack(anchor="w")
        tk.Label(t1, text="拖入文件，核对张数和金额后打印",
                 bg=BG, fg=MUTED, font=(font()[0], 9)).pack(anchor="w")

        right = tk.Frame(self.controls, bg=BG)
        right.pack(fill="x", pady=(10, 0))
        HoverButton(right, "批量打印", self.open_batch, bg=ACCENT, fg="white").pack(side="left", padx=(0, 6))
        HoverButton(right, "批量照片打印", self.open_photos, bg=CARD).pack(side="left", padx=4)
        HoverButton(right, "证件照排版", self.open_id_photo, bg=CARD).pack(side="left", padx=4)
        self.topmost_var = tk.BooleanVar(value=self.cfg.data.get("always_on_top", True))
        tk.Checkbutton(
            fold_row, text="总在最前", variable=self.topmost_var, command=self._toggle_topmost,
            bg=BG, fg=MUTED, selectcolor=CARD2, activebackground=BG,
            activeforeground=TEXT, font=(font()[0], 9), bd=0, highlightthickness=0,
            cursor="hand2",
        ).pack(side="left", padx=(0, 10))
        HoverButton(right, "+ 新建方案", self.new_preset, bg=CARD).pack(
            side="left", padx=4
        )
        HoverButton(right, "打印记录", self.open_history, bg=CARD).pack(
            side="left", padx=4
        )
        HoverButton(right, "设置", self.open_settings, bg=CARD,
                    pad=("10", "7")).pack(side="left", padx=4)
        HoverButton(right, "PDF 工具箱", self.open_pdf_tools, bg=CARD).pack(
            side="left", padx=4
        )
        self._toggle_topmost()
        toolbar_items = right.winfo_children()
        for child in toolbar_items:
            child.pack_forget()
        def arrange_toolbar(_event=None):
            available = max(right.winfo_width(), 1)
            x = y = row_height = 0
            for child in toolbar_items:
                width = child.winfo_reqwidth()
                if x and x + width > available:
                    y += row_height + 5
                    x = row_height = 0
                child.place(x=x, y=y)
                row_height = max(row_height, child.winfo_reqheight())
                x += width + 8
            right.configure(height=y + row_height)
        right.bind("<Configure>", arrange_toolbar)
        self.root.after_idle(arrange_toolbar)

        # 尺寸入口始终可见；修改宽度时自动排列列数。
        from ui_tiles import layout_options
        sizing = tk.Frame(self.controls, bg=BG)
        sizing.pack(fill="x", pady=(8, 0))
        tk.Label(sizing, text="方格大小", bg=BG, fg=MUTED, font=font(9)).pack(side="left")
        HoverButton(sizing, "−", lambda: self._resize_tiles(-30), pad=(10, 3)).pack(side="left", padx=4)
        self.tile_size_var = tk.DoubleVar(value=layout_options(self.cfg.data)["width"])
        self.tile_scale = ttk.Scale(sizing, from_=120, to=800, variable=self.tile_size_var,
                                   command=self._tile_scale_changed)
        self.tile_scale.pack(side="left", fill="x", expand=True, padx=4)
        HoverButton(sizing, "+", lambda: self._resize_tiles(30), pad=(10, 3)).pack(side="left", padx=4)
        HoverButton(sizing, "自适应", self._reset_tiles, pad=(8, 3), f=font(9)).pack(side="left")
        self._tile_save_timer = None
        from ui_tiles import tile_text_size
        text_row = tk.Frame(self.controls, bg=BG)
        text_row.pack(fill="x", pady=(4, 0))
        tk.Label(text_row, text="方格字号", bg=BG, fg=MUTED, font=font(9)).pack(side="left")
        self.tile_font_var = tk.DoubleVar(value=tile_text_size(self.cfg.data))
        self.tile_font_label = tk.Label(text_row, text="", bg=BG, fg=TEXT, width=4, font=font(9))
        self.tile_font_label.pack(side="right")
        ttk.Scale(text_row, from_=8, to=48, variable=self.tile_font_var,
                  command=self._tile_font_changed).pack(side="left", fill="x", expand=True, padx=8)
        self.tile_font_label.configure(text=str(tile_text_size(self.cfg.data)))

        # 底栏先保留空间，窗口缩小时仍可见。
        foot = tk.Frame(outer, bg=BG)
        foot.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Sizegrip(foot).pack(side="right", anchor="se")
        self.status = tk.Label(foot, text="启动中…", bg=BG, fg=MUTED,
                               font=font(9), anchor="w", justify="left")
        self.status.pack(fill="x")
        foot.bind("<Configure>", lambda e: self.status.configure(wraplength=max(100, e.width - 30)))

        self.wall = TileWall(outer, self)
        self.wall.pack(fill="both", expand=True, pady=(8, 0))
        if self.cfg.data.get("controls_hidden", False):
            self.controls.pack_forget()
            self.fold_button.configure(text="展开操作区 ▾")

    def _toggle_controls(self):
        hidden = not bool(self.cfg.data.get("controls_hidden", False))
        self.cfg.data["controls_hidden"] = hidden
        if hidden:
            self.controls.pack_forget()
        else:
            self.controls.pack(fill="x", after=self.fold_button.master)
        self.fold_button.configure(text="展开操作区 ▾" if hidden else "收起操作区 ▴")
        self.cfg.save()

    def _tile_font_changed(self, value):
        size = max(8, min(48, round(float(value))))
        self.cfg.data["tile_font_size"] = size
        self.tile_font_label.configure(text=str(size))
        if hasattr(self, "wall"):
            self.wall.redraw()
        if getattr(self, "_tile_save_timer", None):
            self.root.after_cancel(self._tile_save_timer)
        self._tile_save_timer = self.root.after(250, self._save_tile_size)

    def _tile_scale_changed(self, value):
        from ui_tiles import layout_options
        size = max(120, min(800, round(float(value))))
        options = layout_options(self.cfg.data)
        options.update(columns=0, width=size, height=round(size * 0.65))
        self.cfg.data["tile_layout"] = options
        if hasattr(self, "wall"):
            self.wall.redraw()
        if getattr(self, "_tile_save_timer", None):
            self.root.after_cancel(self._tile_save_timer)
        self._tile_save_timer = self.root.after(250, self._save_tile_size)

    def _save_tile_size(self):
        self._tile_save_timer = None
        self.cfg.save()

    def _resize_tiles(self, delta):
        from ui_tiles import layout_options
        size = max(120, min(800, layout_options(self.cfg.data)["width"] + delta))
        self.tile_size_var.set(size)
        self._tile_scale_changed(size)

    def _reset_tiles(self):
        from ui_tiles import layout_options
        options = layout_options(self.cfg.data)
        options.update(columns=0, width=240, height=0)
        self.cfg.data["tile_layout"] = options
        self.tile_size_var.set(240)
        self.cfg.save()
        self.wall.redraw()

    # ------------------------------------------------------------ 方案
    def _refresh_preset_bar(self):
        """刷新卡片墙（老接口名保留）。"""
        try:
            self.wall.refresh()
        except Exception:  # noqa: BLE001
            pass

    def set_sound_enabled(self, enabled):
        enabled = bool(enabled)
        changed = notifications.is_enabled(self.cfg.data) != enabled
        pricing = self.cfg.data.get("pricing")
        if not isinstance(pricing, dict):
            pricing = copy.deepcopy(store.DEFAULT_CONFIG["pricing"])
            self.cfg.data["pricing"] = pricing
        pricing["speak"] = enabled
        self.sound_var.set(enabled)
        notifications.set_enabled(enabled)
        if changed:
            self.cfg.save()

    def _draw_drop(self):
        """设置保存后同步尺寸控件及卡片墙。"""
        from ui_tiles import layout_options
        self.tile_size_var.set(layout_options(self.cfg.data)["width"])
        self._refresh_preset_bar()

    def new_preset(self):
        n = len(self.cfg.presets) + 1
        p = store.new_preset(f"新方案 {n}")
        p["tile"] = store.TILE_COLORS[(n - 1) % len(store.TILE_COLORS)][1]
        self.cfg.add_preset(p)
        self.cfg.set_active(p["id"])
        self._refresh_preset_bar()
        self.open_preset_editor(p["id"])

    def _on_direct_toggle(self):
        self.cfg.data["direct_print"] = bool(self.direct_var.get())
        self.cfg.save()

    def open_preset_editor(self, pid=None):
        from ui_preset import PresetEditor

        preset = self.cfg.preset_by_id(pid) if pid else None
        PresetEditor(self, preset or self.cfg.active())

    # ------------------------------------------------------------ 打印
    def choose_files(self, pid=None):
        start = self.cfg.data.get("last_dir") or os.path.expanduser("~")
        files = filedialog.askopenfilenames(
            title="选择要打印的文件",
            initialdir=start,
            filetypes=[
                ("支持的文件", "*.pdf *.doc *.docx *.xls *.xlsx *.ppt *.pptx *.rtf "
                            "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp *.txt"),
                ("PDF", "*.pdf"),
                ("Word", "*.doc *.docx"),
                ("Excel", "*.xls *.xlsx"),
                ("PPT", "*.ppt *.pptx"),
                ("图片", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp"),
                ("全部文件", "*.*"),
            ],
        )
        if files:
            self.cfg.data["last_dir"] = os.path.dirname(files[0])
            self.cfg.save()
            self.handle_files(list(files), pid)

    def handle_files(self, files, preset_id=None):
        files = list(files)
        if not files:
            return
        # Missing/unsupported files must block the entire selection in preflight.
        ok_files = files
        self.last_files = ok_files

        preset = self.cfg.preset_by_id(preset_id) if preset_id else None
        if preset and self.cfg.data.get("active_preset") != preset.get("id"):
            self.cfg.set_active(preset["id"])
            self._refresh_preset_bar()
        preset = preset or self.cfg.active()

        self._enqueue(ok_files, preset)

    def _confirm_then_print(self, files, preset=None):
        """Compatibility entry: all callers use the same mandatory preflight."""
        return self._enqueue(files, preset)

    def _enqueue(self, files, preset=None):
        """Prepare in background; only explicit confirmation may submit jobs."""
        from preflight import PreflightWindow
        files = list(files)
        if not files:
            return None
        sumatra = self.sumatra or pr.find_sumatra(self.cfg)
        if not sumatra:
            messagebox.showwarning(
                "缺少打印引擎",
                "没有找到 SumatraPDF.exe。\n\n请点右上角「设置」，指定打印引擎的位置。",
                parent=self.root,
            )
            return None
        preset = copy.deepcopy(preset or self.cfg.active())
        preset["_pricing"] = copy.deepcopy(self.cfg.data.get("pricing", {
            "mono": "0.20", "color": "1.00", "unit": "sheet"}))
        if not preset.get("printer") and self.default_printer:
            preset["printer"] = self.default_printer
        return PreflightWindow(self, files, preset, sumatra)

    def _submit_confirmed(self, prepared, sumatra):
        """Submit retained PDFs, never reconvert original documents."""
        preset = prepared.preset
        batch = {"total": len(prepared.items), "done": 0, "ok": 0, "pages": 0, "sheets": 0,
                 "amount": Decimal("0.00"), "unknown": 0, "failed": [],
                 "pricing": preset["_pricing"]}
        prepared.begin_printing()
        self.pending_jobs += len(prepared.items)
        self._set_status(f"正在处理 {len(prepared.items)} 个文件…", ACCENT)
        pname = preset.get("name", "方案")
        for original, pdf, estimate in prepared.items:
            def finished(path, result, source=original):
                try:
                    self._on_print_done(source, result, pname, batch)
                finally:
                    prepared.job_done()
            try:
                self.queue.add(pdf, preset, sumatra, finished)
            except Exception as error:
                finished(pdf, pr.PrintResult(False, f"提交队列失败：{error}"))

    def _on_print_done(self, path, res, preset_name="", batch=None):
        def apply():
            self.pending_jobs = max(0, self.pending_jobs - 1)
            name = os.path.basename(path)
            state = "已发送" if res.ok else "失败/未确认"
            amount = getattr(res, "amount", None)
            self.cfg.add_history({
                "file": name, "preset": preset_name or "-",
                "pages": res.pages, "sheets": res.sheets, "amount": amount,
                "state": state, "detail": res.msg,
            })
            if batch is None:
                return
            batch["done"] += 1
            if res.ok:
                batch["ok"] += 1
                if getattr(res, "count_known", True):
                    batch["pages"] += res.pages
                    batch["sheets"] += res.sheets
                if amount is not None:
                    batch["amount"] += Decimal(str(amount))
                else:
                    batch["unknown"] += 1
            else:
                batch["failed"].append(name + "：" + res.msg)
            self._set_status(f"本批进度 {batch['done']}/{batch['total']} · 已发送 {batch['ok']} 个 · 待处理 {self.pending_jobs} 个", ACCENT)
            if batch["done"] == batch["total"]:
                self._finish_batch(batch)
        try:
            self.root.after(0, apply)
        except (RuntimeError, tk.TclError):
            pass

    def _finish_batch(self, batch):
        amount = f"{batch['amount']:.2f}"
        summary = (f"共 {batch['total']} 个文件，已发送 {batch['ok']} 个，失败或未确认 {len(batch['failed'])} 个。\n"
                   f"已识别：{batch['pages']} 个打印面，共 {batch['sheets']} 张纸（含份数）。\n"
                   f"{'已确认部分金额' if batch['unknown'] else '本批打印金额'}：¥ {amount}")
        if batch['unknown']:
            summary += f"\n另有 {batch['unknown']} 个文件无法可靠计价，请人工核对。"
        summary += "\n张数按文档和打印设置计算；已发送不代表打印机实际出纸完成。"
        if batch['failed']:
            summary += "\n\n失败或未确认（未计费，请检查队列后再重试）：\n" + "\n".join(batch['failed'][:8])
        self._set_status(f"本批已发送 {batch['ok']} 个 · {batch['sheets']} 张纸 · ¥{amount}" + ("（部分金额）" if batch['unknown'] else ""), WARN if batch['failed'] or batch['unknown'] else OK)
        # Amount and paper were announced before confirmation. Only failures alert again.
        if batch['failed'] or batch['unknown']:
            if notifications.is_enabled(self.cfg.data):
                try:
                    notifications.speak_amount("部分打印任务失败或结果未确认，请查看提醒并核查打印队列。")
                except Exception:
                    pass
            messagebox.showwarning("打印异常提醒", summary, parent=self.root)

    def open_batch(self):
        from ui_batch import BatchWindow
        BatchWindow(self)

    # ------------------------------------------------------------ 记录窗口
    def open_history(self):
        win = tk.Toplevel(self.root)
        win.title("打印记录")
        win.configure(bg=BG)
        win.transient(self.root)
        win.geometry("760x460")
        apply_theme(win)
        inherit_topmost(self.root, win)
        center_on(self.root, win)

        head = tk.Frame(win, bg=BG)
        head.pack(fill="x", padx=14, pady=(12, 6))
        tk.Label(head, text="最近打印记录", bg=BG, fg=TEXT,
                 font=(font()[0], 12, "bold")).pack(side="left")

        wrap = tk.Frame(win, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        wrap.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        tree = ttk.Treeview(
            wrap, columns=("time", "file", "preset", "pages", "amount", "state"),
            show="headings", height=14,
        )
        for c, t, w, a in (
            ("time", "时间", 108, "w"),
            ("file", "文件", 280, "w"),
            ("preset", "方案", 200, "w"),
            ("pages", "面 / 张", 100, "center"),
            ("amount", "金额（元）", 90, "center"),
            ("state", "状态", 100, "w"),
        ):
            tree.heading(c, text=t)
            tree.column(c, width=w, anchor=a)
        tree.tag_configure("err", foreground=ERR)
        tree.pack(fill="both", expand=True, padx=1, pady=1)

        def clear():
            self.cfg.clear_history()
            self._fill_history(tree)
            self._set_status("记录已清空", MUTED)

        foot = tk.Frame(win, bg=BG)
        foot.pack(fill="x", padx=14, pady=(0, 12))
        HoverButton(foot, "清空记录", clear, bg=CARD2, f=font(9)).pack(side="left")
        HoverButton(foot, "关闭", win.destroy, bg=CARD2, f=font(9)).pack(side="right")

        self._fill_history(tree)

    def _fill_history(self, tree):
        for i in tree.get_children():
            tree.delete(i)
        for h in self.cfg.data.get("history", [])[:60]:
            pages = h.get("pages") or 0
            state = h.get("state", "")
            item = tree.insert(
                "", "end",
                values=(h.get("ts", ""), h.get("file", ""), h.get("preset", ""),
                        f"{pages}面 / {h.get('sheets', '-')}张" if pages else "-",
                        h.get("amount") if h.get("amount") is not None else "未计价", state),
            )
            if "失败" in state:
                tree.item(item, tags=("err",))

    # ------------------------------------------------------------ 其他窗口
    def open_settings(self):
        from ui_settings import SettingsWindow

        SettingsWindow(self)

    def open_pdf_tools(self):
        from ui_pdftools import PdfToolsWindow

        PdfToolsWindow(self)

    def open_photos(self):
        from ui_photos import PhotoWindow
        return PhotoWindow(self)

    def open_id_photo(self):
        from ui_idphoto import IdPhotoWindow

        return IdPhotoWindow(self)

    def _toggle_topmost(self):
        v = bool(self.topmost_var.get())
        self.cfg.data["always_on_top"] = v
        try:
            self.root.attributes("-topmost", v)
        except tk.TclError:
            pass
        self.cfg.save()

    def _set_status(self, text, color=MUTED):
        try:
            self.status.configure(text=text, fg=color)
        except Exception:  # noqa: BLE001
            pass


# ================================================================== 入口
def main():
    enable_dpi_awareness()
    if HAS_DND:
        root = TkinterDnD.Tk()
    else:
        root = tk.Tk()
    app = App(root)

    from desktop_lifecycle import DesktopLifecycle
    app.desktop = DesktopLifecycle(app)
    root.mainloop()


if __name__ == "__main__":
    main()
