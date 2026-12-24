# -*- coding: utf-8 -*-
"""设置窗口：打印引擎、外部 PDF 工具、行为开关。"""
import os
from decimal import Decimal, InvalidOperation
from ui_tiles import layout_options
import tkinter as tk
from tkinter import filedialog, messagebox
from tkinter import ttk

import notifications
import printer as pr
import winutil
import startup
from ui_common import (
    ACCENT, BG, BORDER, CARD, CARD2, MUTED, OK, TEXT, WARN, HoverButton,
    apply_theme, apply_ui_preferences, ui_font_size, font, toast, center_on, inherit_topmost,
)


class SettingsWindow:
    def __init__(self, app):
        self.app = app
        self.cfg = app.cfg
        self.win = tk.Toplevel(app.root)
        self.win.title("设置")
        self.win.configure(bg=BG)
        self.win.geometry("640x560")
        self.win.transient(app.root)
        inherit_topmost(app.root, self.win)
        center_on(app.root, self.win)
        self.win.grab_set()
        apply_theme(self.win)
        self._build()
        self.win.minsize(360, 300)
        self.win.geometry(f"{min(680, self.win.winfo_screenwidth()-40)}x{min(720, self.win.winfo_screenheight()-80)}")
        apply_ui_preferences(app.root, self.cfg)
        self.win.bind("<MouseWheel>", self._wheel, add="+")
        self.win.bind("<Escape>", lambda e: self.win.destroy())

    def _wheel(self, event):
        if event.widget.winfo_class() not in ("TCombobox", "TSpinbox"):
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def _resize_body(self, event):
        self.canvas.itemconfigure(self.body_id, width=max(1, event.width))
        for widget in self._wrapping:
            widget.configure(wraplength=max(100, event.width - 62))

    def _section(self, parent, title, desc=""):
        card = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x", pady=(0, 12))
        heading = tk.Label(card, text=title, bg=CARD, fg=TEXT,
                           font=font(10, "bold"), justify="left", wraplength=480)
        heading.pack(anchor="w", padx=14, pady=(12, 0))
        self._wrapping.append(heading)
        if desc:
            label = tk.Label(card, text=desc, bg=CARD, fg=MUTED, font=font(9),
                             justify="left", wraplength=480)
            label.pack(anchor="w", padx=14, pady=(2, 0))
            self._wrapping.append(label)
        body = tk.Frame(card, bg=CARD)
        body.pack(fill="x", padx=14, pady=(8, 14))
        return body

    def _build(self):
        head = tk.Frame(self.win, bg=BG)
        head.pack(fill="x", padx=18, pady=(16, 12))
        tk.Label(head, text="设置", bg=BG, fg=TEXT,
                 font=(font()[0], 14, "bold")).pack(anchor="w")

        foot = tk.Frame(self.win, bg=BG)
        foot.pack(side="bottom", fill="x", padx=18, pady=(8, 12))
        HoverButton(foot, "保存", self._save, bg=ACCENT, fg="#ffffff").pack(side="right")
        HoverButton(foot, "关闭", self.win.destroy).pack(side="right", padx=10)
        scroll = tk.Frame(self.win, bg=BG)
        scroll.pack(fill="both", expand=True, padx=12)
        self.canvas = tk.Canvas(scroll, bg=BG, highlightthickness=0, width=1)
        sb = ttk.Scrollbar(scroll, orient="vertical", command=self.canvas.yview)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.configure(yscrollcommand=sb.set, yscrollincrement=32)
        self.body = tk.Frame(self.canvas, bg=BG)
        self.body_id = self.canvas.create_window(0, 0, anchor="nw", window=self.body)
        self._wrapping = []
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._resize_body)
        self._appearance()
        self._pricing()

        # ---- 打印引擎
        b1 = self._section(
            self.body, "打印引擎 (SumatraPDF)",
            "负责静默打印，支持指定纸张 / 彩色 / 双面 / 份数 / 纸盒。\n"
            "程序会在自身目录下找 engine\\SumatraPDF.exe，找不到就手动指定。",
        )
        row = tk.Frame(b1, bg=CARD)
        row.pack(fill="x")
        self.sumatra_var = tk.StringVar(
            value=self.cfg.data.get("sumatra_path") or pr.find_sumatra(self.cfg)
        )
        ttk.Entry(row, textvariable=self.sumatra_var, font=font(9)).pack(
            side="top", fill="x", expand=True, pady=(0, 6))
        HoverButton(row, "浏览", self._pick_sumatra, bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(side="left", padx=6)
        HoverButton(row, "检测", self._detect_sumatra, bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(side="left")

        self.engine_state = tk.Label(
            b1, text="", bg=CARD, fg=MUTED, font=(font()[0], 8), justify="left"
        )
        self.engine_state.pack(anchor="w", pady=(8, 0))
        self._check_engine()

        # ---- 信创 PDF 工具箱
        b2 = self._section(
            self.body, "信创 PDF 工具箱（外部程序）",
            "填上本机那个程序的位置，PDF 工具箱里就能一键用它打开文件。\n"
            "留空的话程序会自动在 Program Files 里找带 PDF 字样的程序。",
        )
        row2 = tk.Frame(b2, bg=CARD)
        row2.pack(fill="x")
        self.xc_var = tk.StringVar(value=self.cfg.data.get("xc_pdf_path") or "")
        ttk.Entry(row2, textvariable=self.xc_var, font=font(9)).pack(
            side="top", fill="x", expand=True, pady=(0, 6))
        HoverButton(row2, "浏览", self._pick_xc, bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(side="left", padx=6)
        HoverButton(row2, "自动查找", self._auto_xc, bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(side="left")

        # ---- 行为
        b3 = self._section(self.body, "行为", "打印前会显示纸张数量和金额，确认后才打印。")
        self.direct_var = tk.BooleanVar(value=False)
        self.speak_var = tk.BooleanVar(value=notifications.is_enabled(self.cfg.data))
        tk.Checkbutton(
            b3, text="声音播放（播报用纸张数、金额和打印异常）", variable=self.speak_var,
            bg=CARD, fg=TEXT, selectcolor=CARD2, activebackground=CARD,
            activeforeground=TEXT, font=font(9), bd=0, highlightthickness=0,
            cursor="hand2",
        ).pack(anchor="w")

        self.top_var = tk.BooleanVar(value=self.cfg.data.get("always_on_top", True))
        tk.Checkbutton(
            b3, text="窗口总在最前（店里方便）", variable=self.top_var,
            bg=CARD, fg=TEXT, selectcolor=CARD2, activebackground=CARD,
            activeforeground=TEXT, font=(font()[0], 9), bd=0, highlightthickness=0,
            cursor="hand2",
        ).pack(anchor="w", pady=(6, 0))

        self._startup_initial = None
        self._startup_error = None
        try:
            self._startup_initial = startup.is_enabled()
        except OSError as exc:
            self._startup_error = exc
            messagebox.showerror("无法读取开机自启动", str(exc), parent=self.win)
        self.startup_var = tk.IntVar(value=(int(self._startup_initial)
                                          if self._startup_initial is not None else -1))
        tk.Checkbutton(
            b3, text="开机自启动（登录 Windows 后打开）", variable=self.startup_var,
            tristatevalue=-1, state="disabled" if self._startup_error else "normal",
            bg=CARD, fg=TEXT, selectcolor=CARD2, activebackground=CARD,
            activeforeground=TEXT, font=(font()[0], 9), bd=0, highlightthickness=0,
            cursor="hand2",
        ).pack(anchor="w", pady=(6, 0))

        self.hist_var = tk.BooleanVar(value=self.cfg.data.get("keep_history", True))
        tk.Checkbutton(
            b3, text="保留打印记录（只存文件名，不存文件内容）", variable=self.hist_var,
            bg=CARD, fg=TEXT, selectcolor=CARD2, activebackground=CARD,
            activeforeground=TEXT, font=(font()[0], 9), bd=0, highlightthickness=0,
            cursor="hand2",
        ).pack(anchor="w", pady=(6, 0))

        b4 = self._section(self.body, "数据")
        HoverButton(b4, "打开配置与记录文件夹", self._open_cfg_dir, bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(anchor="w")
        path_label = tk.Label(b4, text=winutil.data_dir(), bg=CARD, fg=MUTED,
                              font=font(8), wraplength=300, justify="left")
        path_label.pack(anchor="w", pady=(8, 0))
        self._wrapping.extend([path_label, self.engine_state])
        for section in (b3,):
            for child in section.winfo_children():
                if isinstance(child, tk.Checkbutton):
                    child.configure(justify="left", anchor="w", wraplength=300)
                    self._wrapping.append(child)


    def _number(self, parent, label, value, low, high):
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", pady=4)
        tk.Label(row, text=label, bg=CARD, fg=TEXT, font=font(10),
                 wraplength=155, justify="left").pack(side="left")
        var = tk.StringVar(value=str(value))
        ttk.Spinbox(row, from_=low, to=high, textvariable=var, width=7,
                    font=font(10)).pack(side="right")
        return var

    def _appearance(self):
        body = self._section(self.body, "字号与卡片布局",
            "列数 0 = 自动；宽度为自动布局的目标宽度。高度 0 = 随窗口适应。"
            "小窗会减少列数，卡片较多时可滚动。尺寸和间距单位为像素。")
        opts = layout_options(self.cfg.data)
        self.font_var = self._number(body, "全局字号", ui_font_size(self.cfg.data), 8, 20)
        self.cols_var = self._number(body, "列数（0 = 自动）", opts["columns"], 0, 12)
        self.gap_var = self._number(body, "卡片间距", opts["gap"], 0, 48)
        self.width_var = self._number(body, "目标卡片宽度", opts["width"], 120, 800)
        self.height_var = self._number(body, "卡片高度（0 = 自动）", opts["height"], 0, 800)

    def _pricing(self):
        body = self._section(self.body, "价格设置",
            "按张：以实际用纸张数计费；按页：以打印面数计费（含份数）。金额单位：元。")
        data = self.cfg.data.get("pricing", {})
        data = data if isinstance(data, dict) else {}
        from pricing import RATE_OPTIONS, initial_rates
        rates = initial_rates(data)
        self.rate_vars = {key: self._number(body, label, rates[key], 0, 10000)
                          for key, label in RATE_OPTIONS}
        note = tk.Label(body, text="按张：双面单价是整张纸的价格，奇数末页也按双面方案价格收费。\n按页：单价乘实际打印面数。旧版升级时沿用原黑白/彩色价格，请按店内价目修改。\n其他纸型使用下方通用单价。", bg=CARD, fg=MUTED,
                        font=font(9), justify="left", wraplength=480)
        note.pack(fill="x", pady=8)
        self._wrapping.append(note)
        self.mono_var = self._number(body, "其他纸型黑白", data.get("mono", "0.20"), 0, 10000)
        self.color_var = self._number(body, "其他纸型彩印", data.get("color", "1.00"), 0, 10000)
        self.unit_var = tk.StringVar(value="按页" if data.get("unit") == "page" else "按张")
        ttk.Combobox(body, textvariable=self.unit_var, values=("按张", "按页"),
                     state="readonly", width=12, font=font(10)).pack(anchor="w", pady=6)

    def _validated_preferences(self):
        result = {}
        for key, label, var, low, high in (
            ("font_size", "字号", self.font_var, 8, 20),
            ("columns", "列数", self.cols_var, 0, 12),
            ("gap", "间距", self.gap_var, 0, 48),
            ("width", "宽度", self.width_var, 120, 800),
            ("height", "高度", self.height_var, 0, 800),
        ):
            try:
                value = int(var.get())
                if not low <= value <= high:
                    raise ValueError
            except ValueError:
                raise ValueError(f"{label}请输入 {low}–{high} 的整数。") from None
            result[key] = value
        pricing = {}
        for key, var in [("mono", self.mono_var), ("color", self.color_var), *self.rate_vars.items()]:
            try:
                amount = Decimal(var.get().strip())
                if not amount.is_finite() or not 0 <= amount <= 10000:
                    raise InvalidOperation
                if amount != amount.quantize(Decimal("0.01")):
                    raise InvalidOperation
                pricing[key] = format(amount.quantize(Decimal("0.01")), ".2f")
            except (InvalidOperation, ValueError):
                raise ValueError("单价请输入 0–10000 的金额，最多两位小数。") from None
        pricing['rates'] = {key: pricing.pop(key) for key in self.rate_vars}
        pricing.update(unit="page" if self.unit_var.get() == "按页" else "sheet",
                       speak=bool(self.speak_var.get()), popup=True)
        size = result.pop("font_size")
        return {"font_size": size, "tile_layout": result, "pricing": pricing}

    # ---------------------------------------------------------
    def _check_engine(self):
        p = self.sumatra_var.get()
        if p and os.path.isfile(p):
            self.engine_state.configure(
                text=f"✅ 已找到：{p}", fg=OK)
        else:
            self.engine_state.configure(
                text="⚠ 还没找到打印引擎，拖放打印会失败", fg=WARN)

    def _pick_sumatra(self):
        p = filedialog.askopenfilename(
            title="选择 SumatraPDF.exe",
            filetypes=[("可执行文件", "*.exe"), ("全部", "*.*")],
        )
        if p:
            self.sumatra_var.set(p)
            self._check_engine()

    def _detect_sumatra(self):
        old = self.cfg.data.get("sumatra_path", "")
        self.cfg.data["sumatra_path"] = ""
        found = pr.find_sumatra(self.cfg)
        self.cfg.data["sumatra_path"] = old
        if found:
            self.sumatra_var.set(found)
            toast(self.app.root, "找到打印引擎了", "ok")
        else:
            toast(self.app.root, "没找到，请手动指定 SumatraPDF.exe", "warn")
        self._check_engine()

    def _pick_xc(self):
        p = filedialog.askopenfilename(
            title="选择 PDF 工具箱程序",
            filetypes=[("可执行文件", "*.exe"), ("全部", "*.*")],
        )
        if p:
            self.xc_var.set(p)

    def _auto_xc(self):
        found = winutil.find_xc_pdfbox()
        if found:
            self.xc_var.set(found)
            toast(self.app.root, "找到 PDF 工具箱程序了", "ok")
        else:
            toast(self.app.root, "没自动找到，请手动指定", "warn")

    def _open_cfg_dir(self):
        winutil.open_with_default(winutil.data_dir())

    def _save(self):
        try:
            preferences = self._validated_preferences()
        except ValueError as exc:
            messagebox.showerror("请检查设置", str(exc), parent=self.win)
            return
        if self._startup_error is not None:
            messagebox.showerror("无法保存设置", f"无法读取开机自启动状态，请重新打开设置后重试。\n{self._startup_error}",
                                 parent=self.win)
            return
        enabled = bool(self.startup_var.get())
        if enabled != self._startup_initial:
            try:
                startup.set_enabled(enabled)
            except OSError as exc:
                messagebox.showerror("无法保存开机自启动", str(exc), parent=self.win)
                return
            self._startup_initial = enabled
        self.cfg.data.update(preferences)
        self.cfg.data["sumatra_path"] = self.sumatra_var.get().strip()
        self.cfg.data["xc_pdf_path"] = self.xc_var.get().strip()
        self.cfg.data["direct_print"] = bool(self.direct_var.get())
        self.cfg.data["always_on_top"] = bool(self.top_var.get())
        self.cfg.data["keep_history"] = bool(self.hist_var.get())
        self.cfg.save()

        self.app.set_sound_enabled(notifications.is_enabled(self.cfg.data))
        self.app.sumatra = pr.find_sumatra(self.cfg)
        self.app.direct_var.set(self.cfg.data["direct_print"])
        self.app.topmost_var.set(self.cfg.data["always_on_top"])
        self.app._toggle_topmost()
        apply_ui_preferences(self.app.root, self.cfg)
        self.app._draw_drop()
        toast(self.app.root, "设置已保存", "ok")
        self.win.destroy()
