# -*- coding: utf-8 -*-
"""打印方案编辑窗口。"""
import tkinter as tk
from tkinter import messagebox, ttk

import printer as pr
import store
from winutil import list_printers
from ui_common import (
    ACCENT, BG, BORDER, CARD, CARD2, MUTED, TEXT, HoverButton, apply_theme, font, toast,
    center_on, inherit_topmost,
)


class ScrollFrame(tk.Frame):
    def __init__(self, master, bg=CARD, **kw):
        super().__init__(master, bg=bg, **kw)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_conf)
        self.canvas.bind("<Configure>", self._on_canvas)
        self.canvas.bind_all("<MouseWheel>", self._on_wheel, add="+")

    def _on_conf(self, _e):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas(self, e):
        self.canvas.itemconfigure(self._win, width=e.width)

    def _on_wheel(self, e):
        try:
            if self.winfo_ismapped():
                self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
        except Exception:  # noqa: BLE001
            pass


class PresetEditor:
    def __init__(self, app, preset):
        self.app = app
        self.cfg = app.cfg
        self.preset = preset
        self.custom_rows = []

        self.win = tk.Toplevel(app.root)
        self.win.title("编辑打印方案")
        self.win.configure(bg=BG)
        self.win.geometry("620x760")
        self.win.transient(app.root)
        inherit_topmost(app.root, self.win)
        center_on(app.root, self.win)
        self.win.grab_set()
        apply_theme(self.win)

        self._build()

    # ---------------------------------------------------------
    def _row(self, parent, label, widget_fn, hint=""):
        f = tk.Frame(parent, bg=CARD)
        f.pack(fill="x", pady=6)
        tk.Label(f, text=label, bg=CARD, fg=TEXT, font=(font()[0], 9),
                 width=10, anchor="w").pack(side="left")
        w = widget_fn(f)
        w.pack(side="left", fill="x", expand=True)
        if hint:
            tk.Label(f, text=hint, bg=CARD, fg=MUTED, font=(font()[0], 8)).pack(
                side="left", padx=(8, 0)
            )
        return w

    def _build(self):
        head = tk.Frame(self.win, bg=BG)
        head.pack(fill="x", padx=18, pady=(16, 8))
        tk.Label(head, text="编辑打印方案", bg=BG, fg=TEXT,
                 font=(font()[0], 13, "bold")).pack(anchor="w")
        tk.Label(head, text="改完点保存，拖文件进来就按这套设置打",
                 bg=BG, fg=MUTED, font=(font()[0], 9)).pack(anchor="w")

        sf = ScrollFrame(self.win, bg=CARD)
        sf.pack(fill="both", expand=True, padx=18)
        c = sf.inner

        # 方案名
        self.name_var = tk.StringVar(value=self.preset["name"])
        self._row(c, "方案名称", lambda p: ttk.Entry(p, textvariable=self.name_var,
                                                     font=font(10)))

        # 打印机
        printers = ["（系统默认打印机）"] + list_printers()
        cur_printer = self.preset.get("printer") or ""
        if cur_printer and cur_printer not in printers:
            printers.append(cur_printer)
        self.printer_var = tk.StringVar(value=cur_printer or printers[0])
        self._row(c, "打印机", lambda p: ttk.Combobox(
            p, textvariable=self.printer_var, state="readonly",
            values=printers, font=font(9)))

        # 纸张
        paper_names = [p[0] for p in store.PAPERS]
        self.paper_var = tk.StringVar(
            value=self.preset.get("paper", "A4")
        )
        combo = self._row(c, "纸张大小", lambda p: ttk.Combobox(
            p, textvariable=self.paper_var, state="readonly",
            values=paper_names, font=font(9)))
        combo.bind("<<ComboboxSelected>>", lambda _e: self._sync_paper())

        # 自定义尺寸
        cf = tk.Frame(c, bg=CARD)
        cf.pack(fill="x", pady=(0, 6))
        tk.Label(cf, text="", bg=CARD, width=10).pack(side="left")
        tk.Label(cf, text="宽", bg=CARD, fg=MUTED, font=(font()[0], 9)).pack(side="left")
        self.pw_var = tk.StringVar(value=str(self.preset.get("paper_w", 210)))
        ttk.Entry(cf, textvariable=self.pw_var, width=7, font=font(9)).pack(
            side="left", padx=4)
        tk.Label(cf, text="× 高", bg=CARD, fg=MUTED, font=(font()[0], 9)).pack(side="left")
        self.ph_var = tk.StringVar(value=str(self.preset.get("paper_h", 297)))
        ttk.Entry(cf, textvariable=self.ph_var, width=7, font=font(9)).pack(
            side="left", padx=4)
        tk.Label(cf, text="毫米（选「自定义尺寸」时生效）", bg=CARD, fg=MUTED,
                 font=(font()[0], 8)).pack(side="left", padx=6)
        self.custom_size_frame = cf
        self._sync_paper()

        # 方向
        omap = {"auto": "跟随文档", "portrait": "纵向", "landscape": "横向"}
        self.orient_var = tk.StringVar(value=omap.get(self.preset.get("orientation", "auto"),
                                                      "跟随文档"))
        self._row(c, "方向", lambda p: ttk.Combobox(
            p, textvariable=self.orient_var, state="readonly",
            values=list(omap.values()), font=font(9)))

        # 彩色
        self.color_var = tk.StringVar(
            value="彩色" if self.preset.get("color") == "color" else "黑白")
        self._row(c, "色彩", lambda p: ttk.Combobox(
            p, textvariable=self.color_var, state="readonly",
            values=["黑白", "彩色"], font=font(9)))

        # 单双面
        dmap = {"simplex": "单面", "duplexlong": "双面 · 长边翻转",
                "duplexshort": "双面 · 短边翻转"}
        self.duplex_var = tk.StringVar(
            value=dmap.get(self.preset.get("duplex", "simplex"), "单面"))
        self._row(c, "单/双面", lambda p: ttk.Combobox(
            p, textvariable=self.duplex_var, state="readonly",
            values=list(dmap.values()), font=font(9)))

        # 份数
        self.copies_var = tk.StringVar(value=str(self.preset.get("copies", 1)))
        self._row(c, "份数", lambda p: ttk.Spinbox(
            p, from_=1, to=999, textvariable=self.copies_var, width=8, font=font(9)))

        # 缩放
        smap = {"fit": "适应页面", "shrink": "缩小到可打印区域", "noscale": "实际大小（100%）"}
        self.scale_var = tk.StringVar(
            value=smap.get(self.preset.get("scale", "fit"), "适应页面"))
        self._row(c, "缩放", lambda p: ttk.Combobox(
            p, textvariable=self.scale_var, state="readonly",
            values=list(smap.values()), font=font(9)))

        # 页码
        self.pages_var = tk.StringVar(value=self.preset.get("pages", ""))
        self._row(c, "页码范围", lambda p: ttk.Entry(p, textvariable=self.pages_var,
                                                    font=font(9)),
                  "留空=全部，例：1-3,5")

        # 纸盒
        self.bin_var = tk.StringVar(value=self.preset.get("paperbin", ""))
        self._row(c, "纸盒/进纸", lambda p: ttk.Entry(p, textvariable=self.bin_var,
                                                   font=font(9)),
                  "留空=自动，例：2 / 手动进纸")

        # ---------------- 自定义参数
        sep = tk.Frame(c, bg=BORDER, height=1)
        sep.pack(fill="x", pady=(12, 8))
        tk.Label(c, text="自定义打印参数（高级）", bg=CARD, fg=TEXT,
                 font=(font()[0], 10, "bold")).pack(anchor="w")
        tk.Label(
            c,
            text="可以自己加参数直接传给打印引擎，例：\n"
                 "  key 填 fit、value 留空  →  强制适应页面\n"
                 "  key 填 odd / even        →  只打奇数页 / 偶数页\n"
                 "  key 填 copies, value 填 3 →  打 3 份\n"
                 "  key 填 paper, value 填 A5 →  指定 A5",
            bg=CARD, fg=MUTED, font=(font()[0], 8), justify="left",
        ).pack(anchor="w", pady=(2, 8))

        self.custom_box = tk.Frame(c, bg=CARD)
        self.custom_box.pack(fill="x")
        for item in self.preset.get("custom", []):
            self._add_custom_row(item.get("key", ""), item.get("value", ""),
                                 item.get("enabled", True))

        HoverButton(c, "+ 添加一条自定义参数", self._add_custom_row, bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(anchor="w", pady=(6, 14))

        # ---------------- 底部按钮
        foot = tk.Frame(self.win, bg=BG)
        foot.pack(fill="x", padx=18, pady=(10, 16))

        HoverButton(foot, "删除此方案", self._delete, bg=BG, fg="#ff5f5f",
                    hover=CARD2, f=font(9)).pack(side="left")
        HoverButton(foot, "复制一份", self._duplicate, bg=CARD2).pack(
            side="left", padx=(10, 0))

        HoverButton(foot, "保存", self._save, bg=ACCENT, fg="#ffffff",
                    hover="#3a6fd8", pad=("22", "9"),
                    f=(font()[0], 10, "bold")).pack(side="right")
        HoverButton(foot, "取消", self.win.destroy, bg=CARD2).pack(
            side="right", padx=(0, 10))

    # ---------------------------------------------------------
    def _sync_paper(self):
        is_custom = self.paper_var.get() == "custom"
        for child in self.custom_size_frame.winfo_children()[1:]:
            try:
                child.configure(state="normal" if is_custom else "disabled")
            except tk.TclError:
                pass

    def _add_custom_row(self, key="", value="", enabled=True):
        row = tk.Frame(self.custom_box, bg=CARD)
        row.pack(fill="x", pady=2)

        var_on = tk.BooleanVar(value=bool(enabled))
        tk.Checkbutton(row, variable=var_on, bg=CARD, selectcolor=CARD2,
                       activebackground=CARD, bd=0, highlightthickness=0,
                       cursor="hand2").pack(side="left")

        var_key = tk.StringVar(value=key)
        ttk.Entry(row, textvariable=var_key, width=16, font=font(9)).pack(
            side="left", padx=4)
        tk.Label(row, text="=", bg=CARD, fg=MUTED, font=(font()[0], 9)).pack(side="left")
        var_val = tk.StringVar(value=value)
        ttk.Entry(row, textvariable=var_val, width=18, font=font(9)).pack(
            side="left", padx=4)

        entry = {"on": var_on, "key": var_key, "value": var_val, "frame": row}
        self.custom_rows.append(entry)

        def rm():
            try:
                row.destroy()
            except Exception:  # noqa: BLE001
                pass
            if entry in self.custom_rows:
                self.custom_rows.remove(entry)

        HoverButton(row, "✕", rm, bg=CARD, fg=MUTED, hover=CARD2,
                    pad=("8", "2"), f=font(9)).pack(side="left", padx=4)
        return row

    # ---------------------------------------------------------
    def _collect(self):
        p = self.preset
        p["name"] = self.name_var.get().strip() or p["name"]
        pr_val = self.printer_var.get()
        p["printer"] = "" if pr_val.startswith("（系统默认") else pr_val
        p["paper"] = self.paper_var.get()
        try:
            p["paper_w"] = float(self.pw_var.get())
        except ValueError:
            p["paper_w"] = 210
        try:
            p["paper_h"] = float(self.ph_var.get())
        except ValueError:
            p["paper_h"] = 297
        p["orientation"] = {"跟随文档": "auto", "纵向": "portrait",
                            "横向": "landscape"}.get(self.orient_var.get(), "auto")
        p["color"] = "color" if self.color_var.get() == "彩色" else "mono"
        p["duplex"] = {"单面": "simplex", "双面 · 长边翻转": "duplexlong",
                       "双面 · 短边翻转": "duplexshort"}.get(
            self.duplex_var.get(), "simplex")
        try:
            p["copies"] = max(1, int(self.copies_var.get()))
        except ValueError:
            p["copies"] = 1
        p["scale"] = {"适应页面": "fit", "缩小到可打印区域": "shrink",
                      "实际大小（100%）": "noscale"}.get(self.scale_var.get(), "fit")
        p["pages"] = self.pages_var.get().strip()
        p["paperbin"] = self.bin_var.get().strip()
        p["custom"] = [
            {"enabled": r["on"].get(), "key": r["key"].get().strip(),
             "value": r["value"].get().strip()}
            for r in self.custom_rows
            if r["key"].get().strip()
        ]
        return p

    def _save(self):
        self._collect()
        self.cfg.save()
        self.app._refresh_preset_bar()
        toast(self.app.root, f"方案「{self.preset['name']}」已保存", "ok")
        self.win.destroy()

    def _duplicate(self):
        self._collect()
        cp = self.cfg.duplicate_preset(self.preset["id"])
        if cp:
            self.cfg.set_active(cp["id"])
            self.app._refresh_preset_bar()
            toast(self.app.root, "已复制一份，改完记得保存", "info")
            self.win.destroy()
            PresetEditor(self.app, cp)

    def _delete(self):
        if len(self.cfg.presets) <= 1:
            messagebox.showinfo("提示", "至少要留一个方案", parent=self.win)
            return
        if not messagebox.askyesno(
            "删除方案", f"确定删掉「{self.preset['name']}」？", parent=self.win
        ):
            return
        self.cfg.remove_preset(self.preset["id"])
        self.app._refresh_preset_bar()
        self.win.destroy()
