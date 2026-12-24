"""后台整批预检、保留打印快照和确认窗口；预检阶段绝不提交打印。"""
import copy
import os
import shutil
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import tkinter as tk
from tkinter import messagebox

import notifications
import printer as pr
import store
from ui_common import (BG, TEXT, MUTED, ACCENT, CARD2, HoverButton, font,
                       apply_theme, inherit_topmost)
from ui_printers import PrinterPicker

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="print-preflight")


class PreparedBatch:
    def __init__(self, preset):
        self.preset = copy.deepcopy(preset)
        self.directory = tempfile.mkdtemp(prefix="dropprint_preflight_")
        self.items = []  # (original path, retained PDF path, estimate)
        self.pages = self.sheets = 0
        self.amount = Decimal("0")
        self._lock = threading.Lock()
        self._remaining = 0

    def close(self):
        with self._lock:
            directory, self.directory = self.directory, None
        if directory:
            shutil.rmtree(directory, ignore_errors=True)

    def set_copies(self, copies):
        """Recalculate retained snapshots atomically, without converting again."""
        preset = dict(self.preset, copies=copies)
        pr._copies(preset)
        items = []
        pages = sheets = 0
        amount = Decimal("0")
        for original, target, previous in self.items:
            result = pr._estimate_prepared(pr.PreparedDocument(target, previous.source_pages), preset)
            if not result.ok or not result.count_known or result.amount is None:
                raise ValueError(result.count_reason or result.billing_reason or result.msg)
            items.append((original, target, result))
            pages += result.pages
            sheets += result.sheets
            amount += Decimal(str(result.amount))
        self.preset = preset
        self.items, self.pages, self.sheets, self.amount = items, pages, sheets, amount

    def begin_printing(self):
        self._remaining = len(self.items)

    def job_done(self):
        # Called by queue workers, even if the Tk window has already closed.
        with self._lock:
            self._remaining -= 1
            finished = self._remaining == 0
        if finished:
            self.close()


def prepare_batch(files, preset):
    batch = PreparedBatch(preset)
    try:
        if not files:
            raise ValueError("没有待打印文件")
        for index, original in enumerate(files):
            try:
                # Snapshot PDF inputs too: edits after confirmation cannot change counts.
                with pr.prepare_document(original) as document:
                    target = os.path.join(batch.directory, f"{index:04d}.pdf")
                    if os.path.splitext(document.path)[1].lower() != ".pdf":
                        raise ValueError("该格式无法可靠计数，请先转为 PDF")
                    shutil.copyfile(document.path, target)
                snapshot = pr.PreparedDocument(target, pr.count_pdf_pages(target))
                result = pr._estimate_prepared(snapshot, batch.preset)
                if not result.ok or not result.count_known or result.amount is None:
                    raise ValueError(result.count_reason or result.billing_reason or result.msg)
                amount = Decimal(str(result.amount))
                if not amount.is_finite() or amount < 0 or result.pages <= 0 or result.sheets <= 0:
                    raise ValueError("无法确定有效的纸张数量或金额")
                batch.items.append((original, target, result))
                batch.pages += result.pages
                batch.sheets += result.sheets
                batch.amount += amount
            except Exception as error:
                raise ValueError(f"{os.path.basename(original)}：{error}") from error
        return batch
    except Exception:
        batch.close()
        raise


class PreflightSession:
    """Owns results across cancellation races without calling Tk from a worker."""
    def __init__(self, files, preset):
        self._lock = threading.Lock()
        self.cancelled = False
        self.submitted = False
        self.future = _executor.submit(prepare_batch, tuple(files), copy.deepcopy(preset))
        self.future.add_done_callback(self._finished)

    def _finished(self, future):
        with self._lock:
            if self.cancelled and not future.cancelled() and future.exception() is None:
                future.result().close()

    def cancel(self):
        with self._lock:
            if self.submitted:
                return
            self.cancelled = True
            if self.future.done() and not self.future.cancelled() and self.future.exception() is None:
                self.future.result().close()

    def claim(self):
        with self._lock:
            if self.cancelled or self.submitted or not self.future.done():
                return None
            batch = self.future.result()
            self.submitted = True
            return batch


class PreflightWindow:
    def __init__(self, app, files, preset, sumatra):
        self.app, self.sumatra = app, sumatra
        self.session = PreflightSession(files, preset)
        self.future = self.session.future
        self.ready = False
        self.batch = None
        self._copies_after = None
        self._voice_generation = 0
        self.win = win = tk.Toplevel(app.root)
        win.title("打印预检 · 确认后打印")
        win.configure(bg=BG)
        win.transient(app.root)
        screen_w, screen_h = win.winfo_screenwidth(), win.winfo_screenheight()
        width, height = min(680, screen_w - 40), min(580, screen_h - 100)
        win.geometry(f"{width}x{height}")
        win.minsize(min(380, width), min(320, height))
        apply_theme(win)
        inherit_topmost(app.root, win)
        win.grab_set()

        # Reserve actions first; the scrollable content yields space on small screens.
        buttons = tk.Frame(win, bg=BG)
        buttons.pack(side="bottom", fill="x", padx=16, pady=12)
        self.confirm_button = HoverButton(buttons, "确认并打印", self.confirm, bg=ACCENT, fg="white")
        self.confirm_button.pack(side="right")
        self.confirm_button.configure(state="disabled")
        HoverButton(buttons, "取消", self.cancel, bg=CARD2).pack(side="right", padx=10)

        viewport = tk.Frame(win, bg=BG)
        viewport.pack(fill="both", expand=True, padx=16, pady=(12, 0))
        scroll = tk.Scrollbar(viewport, orient="vertical")
        scroll.pack(side="right", fill="y")
        self.canvas = tk.Canvas(viewport, bg=BG, highlightthickness=0,
                                yscrollcommand=scroll.set, width=1, height=1)
        self.canvas.pack(side="left", fill="both", expand=True)
        scroll.configure(command=self.canvas.yview)
        body = tk.Frame(self.canvas, bg=BG)
        body_id = self.canvas.create_window(0, 0, anchor="nw", window=body)
        self.label = tk.Label(body, text="正在后台转换文件并统计纸张、金额…\n完成前不会提交打印。",
                             bg=BG, fg=TEXT, font=font(12), justify="left", anchor="w")
        self.label.pack(fill="x", pady=(4, 12))
        summary = tk.Label(body, text=store.preset_summary(preset),
                           bg=BG, fg=ACCENT, font=font(10), justify="left", anchor="w")
        summary.pack(fill="x")
        self.summary = summary
        printer_row = tk.Frame(body, bg=BG)
        printer_row.pack(fill="x", pady=(12, 0))
        tk.Label(printer_row, text="本次打印机", bg=BG, fg=TEXT, font=font(10)).pack(
            side="left", anchor="n", pady=4, padx=(0, 10))
        self.printer_picker = PrinterPicker(printer_row, app, preset.get("printer"),
            on_change=lambda name: self._printer_changed(name, preset))
        self.printer_picker.pack(side="left", fill="x", expand=True)
        copies_row = tk.Frame(body, bg=BG)
        copies_row.pack(fill="x", pady=(12, 0))
        tk.Label(copies_row, text="打印份数", bg=BG, fg=TEXT, font=font(10)).pack(side="left")
        self.copies_var = tk.StringVar(value=str(preset.get("copies", 1)))
        self.copies_spin = tk.Spinbox(copies_row, from_=1, to=999, width=6,
                                     textvariable=self.copies_var, font=font(11),
                                     bg=CARD2, fg=TEXT, insertbackground=TEXT,
                                     buttonbackground=CARD2)
        self.copies_spin.pack(side="left", padx=10)
        tk.Label(copies_row, text="份（每个文件）", bg=BG, fg=MUTED, font=font(9)).pack(side="left")
        self.copies_hint = tk.Label(body, text="可输入 1–999 份，仅对本次打印生效。",
                                   bg=BG, fg=MUTED, font=font(9), anchor="w")
        self.copies_hint.pack(fill="x", pady=(4, 0))
        self.copies_var.trace_add("write", self._copies_changed)
        file_frame = tk.Frame(body, bg=BG)
        file_frame.pack(fill="x", pady=12)
        listing = tk.Listbox(file_frame, bg=BG, fg=TEXT, font=font(10), height=5, width=1)
        file_scroll = tk.Scrollbar(file_frame, orient="vertical", command=listing.yview)
        file_scroll.pack(side="right", fill="y")
        listing.configure(yscrollcommand=file_scroll.set)
        listing.pack(fill="both", expand=True)
        horizontal = tk.Scrollbar(body, orient="horizontal", command=listing.xview)
        horizontal.pack(fill="x")
        listing.configure(xscrollcommand=horizontal.set)
        for path in files:
            listing.insert("end", os.path.basename(path))
        note = tk.Label(body, text="张数是按当前设置计算的计划用纸（含份数）。\n实际出纸取决于打印机及驱动；取消不会提交任何文件。",
                        bg=BG, fg=MUTED, font=font(9), justify="left", anchor="w")
        note.pack(fill="x", pady=(12, 4))

        def resize(event):
            self.canvas.itemconfigure(body_id, width=event.width)
            for label in (self.label, summary, note):
                label.configure(wraplength=max(80, event.width - 8))
        self.canvas.bind("<Configure>", resize)
        body.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        win.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        win.update_idletasks()
        x = max(0, min(app.root.winfo_rootx() + (app.root.winfo_width() - width) // 2, screen_w - width - 20))
        y = max(0, min(app.root.winfo_rooty(), screen_h - height - 80))
        win.geometry(f"{width}x{height}+{x}+{y}")
        win.protocol("WM_DELETE_WINDOW", self.cancel)
        win.bind("<Destroy>", self._destroyed, add="+")
        win.after(80, self._poll)

    def _destroyed(self, event):
        if event.widget is self.win:
            self.session.cancel()

    def cancel(self):
        self.ready = False
        self.session.cancel()
        self.win.destroy()

    def _poll(self):
        if self.session.cancelled:
            return
        if not self.future.done():
            self.win.after(80, self._poll)
            return
        try:
            batch = self.future.result()
        except Exception as error:
            messagebox.showerror("整批预检未通过", f"本批未提交任何打印任务。\n\n{error}\n\n请检查文件能否打开，安装 Office/WPS 或先转为 PDF；核对页范围、自定义参数及价格设置后重试。", parent=self.win)
            self.cancel()
            return
        self.batch = batch
        self._apply_copies()

    def _printer_changed(self, name, initial):
        preset = self.batch.preset if self.batch is not None else initial
        self.summary.configure(text=store.preset_summary(dict(preset, printer=name)))

    def _sound_enabled(self):
        return notifications.is_enabled(getattr(getattr(self.app, "cfg", None), "data", {}))

    def _copies_changed(self, *_):
        self.ready = False
        self._voice_generation += 1
        self.confirm_button.configure(state="disabled", text="确认并打印")
        if self._copies_after is not None:
            self.win.after_cancel(self._copies_after)
        self._copies_after = self.win.after(350, self._apply_copies)

    def _apply_copies(self):
        if self._copies_after is not None:
            self.win.after_cancel(self._copies_after)
            self._copies_after = None
        if self.session.cancelled:
            return
        value = self.copies_var.get().strip()
        if not value.isascii() or not value.isdecimal() or not 1 <= int(value) <= 999:
            self.copies_hint.configure(text="请输入 1–999 之间的整数份数。")
            return
        self.copies_hint.configure(text="可输入 1–999 份，仅对本次打印生效。")
        if self.batch is None:
            return
        batch = self.batch
        try:
            batch.set_copies(int(value))
        except Exception as error:
            self.copies_hint.configure(text=f"无法计算：{error}")
            return
        self._printer_changed(self.printer_picker.get(), batch.preset)
        self.label.configure(text=f"共 {len(batch.items)} 个文件 · {batch.pages} 个打印面\n计划用纸 {batch.sheets} 张 · 总金额 ¥{batch.amount:.2f}")
        self.ready = True
        self._voice_generation += 1
        generation = self._voice_generation
        self.confirm_button.configure(state="normal", text="确认并打印")
        if not self._sound_enabled():
            return
        try:
            self.voice_future = notifications.speak_amount(f"共{len(batch.items)}个文件，计划用纸{batch.sheets}张，打印金额{batch.amount:.2f}元。请确认后打印。")
        except Exception:
            self._voice_finished(failed=True)
            return
        self.win.after(80, lambda: self._poll_voice(generation))

    def _poll_voice(self, generation=None):
        if generation is not None and generation != self._voice_generation:
            return
        if self.session.cancelled or not self._sound_enabled():
            return
        if not self.voice_future.done():
            self.win.after(80, lambda: self._poll_voice(generation))
            return
        try:
            self.voice_future.result()
        except Exception:
            self._voice_finished(failed=True)
            return
        self._voice_finished()

    def _voice_finished(self, failed=False):
        if self.session.cancelled:
            return
        if failed:
            self.copies_hint.configure(text="语音播报失败，请核对纸张和金额；仍可确认打印。")

    def confirm(self):
        if not self.ready:
            return
        try:
            self.printer_picker.validate()
        except ValueError as error:
            messagebox.showwarning("请选择打印机", str(error), parent=self.win)
            return
        batch = self.session.claim()
        if batch is None:
            return
        self.ready = False
        batch.preset["printer"] = self.printer_picker.get()
        self.win.destroy()
        self.app._submit_confirmed(batch, self.sumatra)
