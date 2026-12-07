# -*- coding: utf-8 -*-
"""PDF 工具箱窗口。"""
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import pdftools as pt
import winutil
from ui_common import (
    ACCENT, BG, BORDER, CARD, CARD2, ERR, MUTED, OK, TEXT, WARN,
    HoverButton, apply_theme, font, toast, center_on, inherit_topmost,
)


class PdfToolsWindow:
    def __init__(self, app):
        self.app = app
        self.cfg = app.cfg
        self.last_output = ""
        self.last_input = ""

        self.win = tk.Toplevel(app.root)
        self.win.title("PDF 工具箱")
        self.win.configure(bg=BG)
        self.win.geometry("760x620")
        self.win.transient(app.root)
        inherit_topmost(app.root, self.win)
        center_on(app.root, self.win)
        apply_theme(self.win)

        self._build()

    # ------------------------------------------------------------ 公共
    def _file_row(self, parent, var, multi=False):
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", pady=(0, 10))
        tk.Label(row, text="文件", bg=CARD, fg=MUTED, width=6, anchor="w",
                 font=(font()[0], 9)).pack(side="left")
        ttk.Entry(row, textvariable=var, font=font(9)).pack(
            side="left", fill="x", expand=True, padx=(0, 6))
        HoverButton(row, "选择", lambda: self._pick(var, multi), bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(side="left")
        return row

    def _out_row(self, parent, var, is_dir=False):
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", pady=(0, 10))
        tk.Label(row, text="输出到", bg=CARD, fg=MUTED, width=6, anchor="w",
                 font=(font()[0], 9)).pack(side="left")
        ttk.Entry(row, textvariable=var, font=font(9)).pack(
            side="left", fill="x", expand=True, padx=(0, 6))
        HoverButton(row, "选择", lambda: self._pick_out(var, is_dir), bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(side="left")
        return row

    def _pick(self, var, multi=False):
        if multi:
            files = filedialog.askopenfilenames(
                title="选择 PDF", filetypes=[("PDF", "*.pdf"), ("全部", "*.*")])
            if files:
                var.set(";".join(files))
        else:
            f = filedialog.askopenfilename(
                title="选择 PDF", filetypes=[("PDF", "*.pdf"), ("全部", "*.*")])
            if f:
                var.set(f)
                self.last_input = f

    def _pick_out(self, var, is_dir=False):
        if is_dir:
            d = filedialog.askdirectory(title="选择输出文件夹")
            if d:
                var.set(d)
        else:
            f = filedialog.asksaveasfilename(
                title="另存为", defaultextension=".pdf",
                filetypes=[("PDF", "*.pdf"), ("全部", "*.*")])
            if f:
                var.set(f)

    def _suggest(self, src, suffix, ext=".pdf", as_dir=False):
        if not src:
            return ""
        d = os.path.dirname(src)
        base = os.path.splitext(os.path.basename(src))[0]
        if as_dir:
            return d
        return os.path.join(d, f"{base}{suffix}{ext}")

    def _run_bg(self, fn, ok_msg="完成"):
        def wrap():
            try:
                self._status(f"处理中…", ACCENT)
                res = fn()
                msg = ok_msg
                if isinstance(res, str):
                    msg = f"{ok_msg}：{os.path.basename(res)}"
                    self.last_output = res
                elif isinstance(res, list) and res:
                    msg = f"{ok_msg}：生成 {len(res)} 个文件"
                    self.last_output = res[0]
                self.win.after(0, lambda: self._status(msg, OK))
                self.win.after(0, lambda: toast(self.app.root, msg, "ok", 3000))
            except Exception as e:  # noqa: BLE001
                err = str(e)
                self.win.after(0, lambda: self._status("失败：" + err, ERR))
                self.win.after(0, lambda: toast(self.app.root, err[:200], "err", 4200))

        threading.Thread(target=wrap, daemon=True).start()

    def _status(self, text, color=MUTED):
        try:
            self.lbl_status.configure(text=text, fg=color)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ 布局
    def _build(self):
        head = tk.Frame(self.win, bg=BG)
        head.pack(fill="x", padx=18, pady=(14, 6))
        tk.Label(head, text="PDF 工具箱", bg=BG, fg=TEXT,
                 font=(font()[0], 14, "bold")).pack(side="left")
        HoverButton(head, "信创工具箱（内置）", self._open_builtin_xc, bg=ACCENT,
                    fg="#ffffff", hover="#3a6fd8", pad=("14", "7"),
                    f=font(9, "bold")).pack(side="right")
        HoverButton(head, "用外部程序打开", self._open_xc, bg=CARD2,
                    pad=("12", "7"), f=font(9)).pack(side="right", padx=(0, 8))

        nb = ttk.Notebook(self.win)
        nb.pack(fill="both", expand=True, padx=18, pady=(6, 0))

        self._tab_merge(nb)
        self._tab_split(nb)
        self._tab_image(nb)
        self._tab_watermark(nb)
        self._tab_security(nb)
        self._tab_misc(nb)

        foot = tk.Frame(self.win, bg=BG)
        foot.pack(fill="x", padx=18, pady=(10, 14))
        self.lbl_status = tk.Label(foot, text="就绪", bg=BG, fg=MUTED,
                                   font=(font()[0], 9), anchor="w")
        self.lbl_status.pack(side="left", fill="x", expand=True)
        HoverButton(foot, "打开输出所在文件夹", self._open_out_dir, bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(side="right")
        HoverButton(foot, "打开上次结果", self._open_last, bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(side="right", padx=(0, 8))

    def _page(self, nb, title):
        f = tk.Frame(nb, bg=CARD)
        nb.add(f, text=title)
        inner = tk.Frame(f, bg=CARD)
        inner.pack(fill="both", expand=True, padx=16, pady=16)
        return inner

    def _hint(self, parent, text):
        tk.Label(parent, text=text, bg=CARD, fg=MUTED, font=(font()[0], 8),
                 justify="left", wraplength=660).pack(anchor="w", pady=(6, 0))

    # ------------------------------------------------------------ 合并
    def _tab_merge(self, nb):
        p = self._page(nb, "合并")
        tk.Label(p, text="按顺序合并多个 PDF 成一个", bg=CARD, fg=TEXT,
                 font=(font()[0], 10, "bold")).pack(anchor="w", pady=(0, 8))

        box = tk.Frame(p, bg=CARD2)
        box.pack(fill="both", expand=True)
        self.mlist = tk.Listbox(box, bg=CARD2, fg=TEXT, bd=0, highlightthickness=0,
                                font=(font()[0], 9), selectbackground=BORDER)
        self.mlist.pack(side="left", fill="both", expand=True, padx=2, pady=2)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.mlist.yview)
        sb.pack(side="left", fill="y")
        self.mlist.configure(yscrollcommand=sb.set)

        btns = tk.Frame(p, bg=CARD)
        btns.pack(fill="x", pady=8)
        HoverButton(btns, "添加文件", self._merge_add, bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(side="left")
        HoverButton(btns, "移除", lambda: [self.mlist.delete(i) for i in
                                        reversed(self.mlist.curselection())],
                    bg=CARD2, pad=("12", "6"), f=font(9)).pack(side="left", padx=6)
        HoverButton(btns, "上移", lambda: self._merge_move(-1), bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(side="left")
        HoverButton(btns, "下移", lambda: self._merge_move(1), bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(side="left", padx=6)
        HoverButton(btns, "清空", lambda: self.mlist.delete(0, "end"), bg=CARD2,
                    pad=("12", "6"), f=font(9)).pack(side="left")

        self.merge_out = tk.StringVar()
        self._out_row(p, self.merge_out)

        HoverButton(p, "开始合并", self._do_merge, bg=ACCENT, fg="#ffffff",
                    hover="#3a6fd8", pad=("20", "9"),
                    f=(font()[0], 10, "bold")).pack(anchor="w", pady=(4, 0))

    def _merge_add(self):
        files = filedialog.askopenfilenames(
            title="选择要合并的 PDF",
            filetypes=[("PDF", "*.pdf"), ("全部", "*.*")])
        for f in files:
            self.mlist.insert("end", f)
        if files and not self.merge_out.get():
            self.merge_out.set(self._suggest(files[0], "_合并"))

    def _merge_move(self, delta):
        sel = self.mlist.curselection()
        if not sel:
            return
        i = sel[0]
        j = i + delta
        if 0 <= j < self.mlist.size():
            txt = self.mlist.get(i)
            self.mlist.delete(i)
            self.mlist.insert(j, txt)
            self.mlist.selection_set(j)

    def _do_merge(self):
        files = list(self.mlist.get(0, "end"))
        if len(files) < 2:
            toast(self.app.root, "至少加两个 PDF 才能合并", "warn")
            return
        out = self.merge_out.get() or self._suggest(files[0], "_合并")
        self.merge_out.set(out)
        self._run_bg(lambda: pt.merge(files, out), "合并完成")

    # ------------------------------------------------------------ 拆分
    def _tab_split(self, nb):
        p = self._page(nb, "拆分 / 提取")
        self.split_in = tk.StringVar()
        self._file_row(p, self.split_in)

        tk.Label(p, text="拆分方式", bg=CARD, fg=TEXT,
                 font=(font()[0], 10, "bold")).pack(anchor="w", pady=(4, 6))
        self.split_mode = tk.StringVar(value="every")
        for val, txt in (
            ("every", "每 N 页拆一个文件"),
            ("single", "每页拆成一个文件"),
            ("extract", "提取指定页，合成一个文件"),
            ("delete", "删掉指定页，剩下的存新文件"),
        ):
            tk.Radiobutton(p, text=txt, variable=self.split_mode, value=val,
                           bg=CARD, fg=TEXT, selectcolor=CARD2, activebackground=CARD,
                           font=(font()[0], 9), bd=0, highlightthickness=0,
                           cursor="hand2").pack(anchor="w")

        row = tk.Frame(p, bg=CARD)
        row.pack(fill="x", pady=(8, 6))
        tk.Label(row, text="N 或页码", bg=CARD, fg=MUTED, width=10, anchor="w",
                 font=(font()[0], 9)).pack(side="left")
        self.split_n = tk.StringVar(value="1")
        ttk.Entry(row, textvariable=self.split_n, width=24, font=font(9)).pack(side="left")
        self._hint(p, "每 N 页：填 1 就行；提取/删除：填 1-3,5,8-10")

        self.split_out = tk.StringVar()
        self._out_row(p, self.split_out, is_dir=True)

        HoverButton(p, "开始处理", self._do_split, bg=ACCENT, fg="#ffffff",
                    hover="#3a6fd8", pad=("20", "9"),
                    f=(font()[0], 10, "bold")).pack(anchor="w", pady=(4, 0))

    def _do_split(self):
        src = self.split_in.get()
        if not src or not os.path.isfile(src):
            toast(self.app.root, "先选一个 PDF", "warn")
            return
        mode = self.split_mode.get()
        out_dir = self.split_out.get() or os.path.dirname(src)
        self.split_out.set(out_dir)
        n_txt = self.split_n.get().strip()

        def job():
            base = os.path.splitext(os.path.basename(src))[0]
            if mode == "every":
                try:
                    n = max(1, int(n_txt))
                except ValueError:
                    n = 1
                return pt.split_every(src, n, out_dir)
            if mode == "single":
                return pt.split_single(src, out_dir)
            if mode == "extract":
                out = os.path.join(out_dir, f"{base}_提取.pdf")
                return pt.extract_pages(src, n_txt, out)
            out = os.path.join(out_dir, f"{base}_删页后.pdf")
            return pt.delete_pages(src, n_txt, out)

        self._run_bg(job, "拆分完成")

    # ------------------------------------------------------------ 转图片
    def _tab_image(self, nb):
        p = self._page(nb, "转图片")
        self.img_in = tk.StringVar()
        self._file_row(p, self.img_in)

        row = tk.Frame(p, bg=CARD)
        row.pack(fill="x", pady=(4, 8))
        tk.Label(row, text="清晰度", bg=CARD, fg=MUTED, width=6, anchor="w",
                 font=(font()[0], 9)).pack(side="left")
        self.img_dpi = ttk.Combobox(row, values=["72", "96", "150", "200", "300", "600"],
                                    width=8, font=font(9))
        self.img_dpi.set("150")
        self.img_dpi.pack(side="left")
        tk.Label(row, text="DPI", bg=CARD, fg=MUTED, font=(font()[0], 9)).pack(
            side="left", padx=(4, 16))

        tk.Label(row, text="格式", bg=CARD, fg=MUTED, font=(font()[0], 9)).pack(side="left")
        self.img_fmt = ttk.Combobox(row, values=["png", "jpg"], width=6, font=font(9))
        self.img_fmt.set("png")
        self.img_fmt.pack(side="left", padx=6)

        row2 = tk.Frame(p, bg=CARD)
        row2.pack(fill="x", pady=(0, 6))
        tk.Label(row2, text="页码", bg=CARD, fg=MUTED, width=6, anchor="w",
                 font=(font()[0], 9)).pack(side="left")
        self.img_pages = tk.StringVar()
        ttk.Entry(row2, textvariable=self.img_pages, font=font(9)).pack(
            side="left", fill="x", expand=True)
        self._hint(p, "留空=全部页；也可填 1-3,5")

        self.img_out = tk.StringVar()
        self._out_row(p, self.img_out, is_dir=True)

        HoverButton(p, "开始转换", self._do_images, bg=ACCENT, fg="#ffffff",
                    hover="#3a6fd8", pad=("20", "9"),
                    f=(font()[0], 10, "bold")).pack(anchor="w", pady=(4, 0))

    def _do_images(self):
        src = self.img_in.get()
        if not src or not os.path.isfile(src):
            toast(self.app.root, "先选一个 PDF", "warn")
            return
        out_dir = self.img_out.get() or os.path.dirname(src)
        self.img_out.set(out_dir)
        try:
            dpi = int(self.img_dpi.get())
        except ValueError:
            dpi = 150
        fmt = self.img_fmt.get() or "png"
        pages = self.img_pages.get().strip()
        self._run_bg(lambda: pt.to_images(src, out_dir, dpi, fmt, pages), "转换完成")

    # ------------------------------------------------------------ 水印
    def _tab_watermark(self, nb):
        p = self._page(nb, "水印")
        self.wm_in = tk.StringVar()
        self._file_row(p, self.wm_in)

        row = tk.Frame(p, bg=CARD)
        row.pack(fill="x", pady=(4, 8))
        tk.Label(row, text="水印文字", bg=CARD, fg=MUTED, width=6, anchor="w",
                 font=(font()[0], 9)).pack(side="left")
        self.wm_text = tk.StringVar(value="仅供 XX 使用")
        ttk.Entry(row, textvariable=self.wm_text, font=font(9)).pack(
            side="left", fill="x", expand=True)

        row2 = tk.Frame(p, bg=CARD)
        row2.pack(fill="x", pady=(0, 8))
        tk.Label(row2, text="字号", bg=CARD, fg=MUTED, width=6, anchor="w",
                 font=(font()[0], 9)).pack(side="left")
        self.wm_size = tk.StringVar(value="48")
        ttk.Spinbox(row2, from_=8, to=200, textvariable=self.wm_size, width=6,
                    font=font(9)).pack(side="left")
        tk.Label(row2, text="透明度", bg=CARD, fg=MUTED, font=(font()[0], 9)).pack(
            side="left", padx=(16, 4))
        self.wm_op = tk.StringVar(value="0.18")
        ttk.Spinbox(row2, from_=0.05, to=1.0, increment=0.05,
                    textvariable=self.wm_op, width=6, font=font(9)).pack(side="left")
        tk.Label(row2, text="角度", bg=CARD, fg=MUTED, font=(font()[0], 9)).pack(
            side="left", padx=(16, 4))
        self.wm_angle = tk.StringVar(value="45")
        ttk.Spinbox(row2, from_=-90, to=90, increment=15,
                    textvariable=self.wm_angle, width=6, font=font(9)).pack(side="left")

        self.wm_out = tk.StringVar()
        self._out_row(p, self.wm_out)

        HoverButton(p, "加水印", self._do_wm, bg=ACCENT, fg="#ffffff",
                    hover="#3a6fd8", pad=("20", "9"),
                    f=(font()[0], 10, "bold")).pack(anchor="w", pady=(4, 0))

    def _do_wm(self):
        src = self.wm_in.get()
        if not src or not os.path.isfile(src):
            toast(self.app.root, "先选一个 PDF", "warn")
            return
        text = self.wm_text.get().strip()
        if not text:
            toast(self.app.root, "水印文字不能空", "warn")
            return
        out = self.wm_out.get() or self._suggest(src, "_水印")
        self.wm_out.set(out)
        try:
            size = int(self.wm_size.get())
        except ValueError:
            size = 48
        try:
            op = float(self.wm_op.get())
        except ValueError:
            op = 0.18
        try:
            ang = int(self.wm_angle.get())
        except ValueError:
            ang = 45
        self._run_bg(
            lambda: pt.add_watermark(src, text, out, size, op, ang), "水印加好了"
        )

    # ------------------------------------------------------------ 加密
    def _tab_security(self, nb):
        p = self._page(nb, "加密 / 解密")
        self.sec_in = tk.StringVar()
        self._file_row(p, self.sec_in)

        row = tk.Frame(p, bg=CARD)
        row.pack(fill="x", pady=(4, 8))
        tk.Label(row, text="打开密码", bg=CARD, fg=MUTED, width=7, anchor="w",
                 font=(font()[0], 9)).pack(side="left")
        self.sec_pw = tk.StringVar()
        ttk.Entry(row, textvariable=self.sec_pw, show="●", font=font(9)).pack(
            side="left", fill="x", expand=True)

        row2 = tk.Frame(p, bg=CARD)
        row2.pack(fill="x", pady=(0, 8))
        tk.Label(row2, text="权限密码", bg=CARD, fg=MUTED, width=7, anchor="w",
                 font=(font()[0], 9)).pack(side="left")
        self.sec_owner = tk.StringVar()
        ttk.Entry(row2, textvariable=self.sec_owner, show="●", font=font(9)).pack(
            side="left", fill="x", expand=True)

        self.sec_print = tk.BooleanVar(value=True)
        self.sec_copy = tk.BooleanVar(value=False)
        tk.Checkbutton(p, text="允许打印", variable=self.sec_print, bg=CARD, fg=TEXT,
                       selectcolor=CARD2, activebackground=CARD, font=(font()[0], 9),
                       bd=0, highlightthickness=0, cursor="hand2").pack(anchor="w")
        tk.Checkbutton(p, text="允许复制文字", variable=self.sec_copy, bg=CARD, fg=TEXT,
                       selectcolor=CARD2, activebackground=CARD, font=(font()[0], 9),
                       bd=0, highlightthickness=0, cursor="hand2").pack(anchor="w")

        self.sec_out = tk.StringVar()
        self._out_row(p, self.sec_out)
        self._hint(p, "权限密码可以不填，等于和打开密码一样。解密时用「打开密码」那栏填原密码。")

        btns = tk.Frame(p, bg=CARD)
        btns.pack(fill="x", pady=(8, 0))
        HoverButton(btns, "加密", self._do_encrypt, bg=ACCENT, fg="#ffffff",
                    hover="#3a6fd8", pad=("20", "9"),
                    f=(font()[0], 10, "bold")).pack(side="left")
        HoverButton(btns, "解密", self._do_decrypt, bg=CARD2,
                    pad=("20", "9"), f=font(10)).pack(side="left", padx=10)

    def _do_encrypt(self):
        src = self.sec_in.get()
        if not src or not os.path.isfile(src):
            toast(self.app.root, "先选一个 PDF", "warn")
            return
        pw = self.sec_pw.get()
        if not pw:
            toast(self.app.root, "打开密码不能空", "warn")
            return
        out = self.sec_out.get() or self._suggest(src, "_加密")
        self.sec_out.set(out)
        self._run_bg(
            lambda: pt.encrypt(src, out, pw, self.sec_owner.get(),
                               self.sec_print.get(), self.sec_copy.get()),
            "加密完成",
        )

    def _do_decrypt(self):
        src = self.sec_in.get()
        if not src or not os.path.isfile(src):
            toast(self.app.root, "先选一个 PDF", "warn")
            return
        out = self.sec_out.get() or self._suggest(src, "_解密")
        self.sec_out.set(out)
        self._run_bg(lambda: pt.decrypt(src, out, self.sec_pw.get()), "解密完成")

    # ------------------------------------------------------------ 压缩 / 信息
    def _tab_misc(self, nb):
        p = self._page(nb, "压缩 / 信息")
        self.misc_in = tk.StringVar()
        self._file_row(p, self.misc_in)

        self.misc_out = tk.StringVar()
        self._out_row(p, self.misc_out)

        btns = tk.Frame(p, bg=CARD)
        btns.pack(fill="x", pady=(4, 10))
        HoverButton(btns, "压缩瘦身", self._do_compress, bg=ACCENT, fg="#ffffff",
                    hover="#3a6fd8", pad=("18", "9"),
                    f=(font()[0], 10, "bold")).pack(side="left")
        HoverButton(btns, "查看信息", self._do_info, bg=CARD2,
                    pad=("18", "9"), f=font(10)).pack(side="left", padx=10)
        HoverButton(btns, "旋转 90°", lambda: self._do_rotate(90), bg=CARD2,
                    pad=("18", "9"), f=font(10)).pack(side="left")

        self.info_box = tk.Text(p, height=10, bg=CARD2, fg=TEXT, bd=0,
                                highlightthickness=0, font=(font()[0], 9),
                                insertbackground=TEXT, wrap="word")
        self.info_box.pack(fill="both", expand=True, pady=(6, 0))
        self.info_box.insert("1.0", "选一个 PDF，点「查看信息」看页数和大小。")
        self.info_box.configure(state="disabled")

    def _misc_src(self):
        src = self.misc_in.get()
        if not src or not os.path.isfile(src):
            toast(self.app.root, "先选一个 PDF", "warn")
            return ""
        return src

    def _do_compress(self):
        src = self._misc_src()
        if not src:
            return
        out = self.misc_out.get() or self._suggest(src, "_压缩")
        self.misc_out.set(out)
        before = os.path.getsize(src)

        def job():
            pt.compress(src, out)
            after = os.path.getsize(out)
            save = max(0, before - after)
            pct = (save / before * 100) if before else 0
            return out, before, after, pct

        def wrapped():
            out2, b, a, pct = job()
            msg = (f"压缩完成：{pt.human_size(b)} → {pt.human_size(a)}"
                   f"（省 {pct:.0f}%）")
            self.last_output = out2
            self.win.after(0, lambda: self._status(msg, OK))
            self.win.after(0, lambda: toast(self.app.root, msg, "ok", 3600))
            return out2

        self._run_bg(wrapped, "压缩完成")

    def _do_info(self):
        src = self._misc_src()
        if not src:
            return
        d = pt.info(src)
        txt = (
            f"文件：{os.path.basename(src)}\n"
            f"页数：{d['pages']} 页\n"
            f"大小：{pt.human_size(d['size'])}\n"
            f"加密：{'是' if d['encrypted'] else '否'}\n"
            f"标题：{d['title'] or '（无）'}\n"
            f"路径：{src}\n"
        )
        self.info_box.configure(state="normal")
        self.info_box.delete("1.0", "end")
        self.info_box.insert("1.0", txt)
        self.info_box.configure(state="disabled")
        self._status("已读取信息", OK)

    def _do_rotate(self, angle):
        src = self._misc_src()
        if not src:
            return
        out = self._suggest(src, f"_旋转{angle}")
        self._run_bg(lambda: pt.rotate(src, angle, out), f"已旋转 {angle}°")

    # ------------------------------------------------------------ 外部工具
    def _open_builtin_xc(self):
        """打开内置的信创 PDF 工具箱（单文件网页版，43 项功能）。"""
        p = winutil.bundled_xcpdf()
        if not p:
            messagebox.showinfo(
                "内置工具箱缺失",
                "程序目录里没找到内置的信创工具箱页面（web\\xcpdf.html）。\n"
                "可以点旁边的「用外部程序打开」，或在设置里指定你装的 exe。",
                parent=self.win,
            )
            return
        ok = winutil.open_with_default(p)
        if ok:
            toast(self.app.root, "已用默认浏览器打开信创工具箱", "ok")
            self._status("信创工具箱已在内置页面打开", OK)
        else:
            messagebox.showinfo(
                "打不开",
                f"没能用浏览器打开：\n{p}\n\n可以手动双击这个文件打开。",
                parent=self.win,
            )

    def _open_xc(self):
        path = (self.cfg.data.get("xc_pdf_path") or "").strip()
        if not path or not os.path.isfile(path):
            path = winutil.find_xc_pdfbox()
            if path:
                self.cfg.data["xc_pdf_path"] = path
                self.cfg.save()
        if not path or not os.path.isfile(path):
            messagebox.showinfo(
                "没找到信创 PDF 工具箱",
                "没自动找到那个程序。\n\n请到「设置」→「信创 PDF 工具箱」里手动指定它的 exe 位置，\n"
                "之后这个按钮就能一键调它打开文件。",
                parent=self.win,
            )
            return
        target = self.last_input or self.misc_in.get() or self.img_in.get()
        ok = False
        try:
            import subprocess

            if target and os.path.isfile(target):
                subprocess.Popen([path, target], creationflags=0x08000000)
            else:
                subprocess.Popen([path], creationflags=0x08000000)
            ok = True
        except Exception:  # noqa: BLE001
            ok = winutil.open_with_default(target) if target else False
        toast(self.app.root, "已调起 PDF 工具箱" if ok else "调起失败，检查程序路径", 
              "ok" if ok else "err")

    def _open_last(self):
        if self.last_output and os.path.exists(self.last_output):
            winutil.open_with_default(self.last_output)
        else:
            toast(self.app.root, "还没有生成过文件", "warn")

    def _open_out_dir(self):
        target = ""
        if self.last_output and os.path.exists(self.last_output):
            target = (self.last_output if os.path.isdir(self.last_output)
                      else os.path.dirname(self.last_output))
        if target:
            winutil.open_with_default(target)
        else:
            toast(self.app.root, "还没有输出目录", "warn")
