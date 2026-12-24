"""证件照裁切、整版预览、导出及打印入口。"""
import os
import tempfile
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from tkinter import colorchooser, filedialog, messagebox, ttk

from PIL import Image, ImageTk

import idphoto
import photo_background
import store
from ui_common import (BG, CARD, CARD2, TEXT, MUTED, ACCENT, OK, WARN,
                       HoverButton, apply_theme, center_on, font, inherit_topmost)
from ui_printers import PrinterPicker


_matting_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="portrait")


class IdPhotoWindow:
    def __init__(self, app):
        self.app = app
        self.image = None
        self.source_path = ""
        self.rotation = 0
        self.layout = self.cropped = None
        self._render_after = None
        self._mask_after = self._mask_future = None
        self._mask = None
        self.background = None
        self.background_name = "原底"
        self.custom_color = "#64A7E2"
        self._sheet_tk = self._crop_tk = None
        self.win = win = tk.Toplevel(app.root)
        win.title("证件照排版")
        win.geometry(f"{min(1050, win.winfo_screenwidth() - 60)}x{min(780, win.winfo_screenheight() - 100)}")
        win.minsize(730, 530)
        win.transient(app.root)
        apply_theme(win)
        inherit_topmost(app.root, win)
        win.protocol("WM_DELETE_WINDOW", self.close)

        header = tk.Frame(win, bg=BG)
        header.pack(fill="x", padx=16, pady=(12, 8))
        tk.Label(header, text="证件照排版", bg=BG, fg=TEXT, font=font(15, "bold")).pack(side="left")
        self.file_label = tk.Label(header, text="导入照片后，可在裁切预览中调整人像位置。",
                                   bg=BG, fg=MUTED, font=font(9), anchor="w")
        self.file_label.pack(side="left", padx=16, fill="x", expand=True)
        HoverButton(header, "导入照片", self.choose_photo, bg=ACCENT, fg="white").pack(side="right")

        actions = tk.Frame(win, bg=BG)
        actions.pack(side="bottom", fill="x", padx=16, pady=(8, 14))
        self.pdf_button = ttk.Button(actions, text="整版 PDF", command=lambda: self.export("pdf"), width=0, state="disabled")
        self.jpg_button = ttk.Button(actions, text="整版 JPG", command=lambda: self.export("jpg"), width=0, state="disabled")
        self.single_button = ttk.Button(actions, text="保存单张 JPG", command=lambda: self.export("single"), width=0, state="disabled")
        self.print_button = ttk.Button(actions, text="统计并确认打印", command=self.print_photo,
                                       style="Accent.TButton", width=0, state="disabled")
        self.actions = (self.pdf_button, self.jpg_button, self.single_button, self.print_button)
        actions.bind("<Configure>", self._arrange_actions)
        self.message_var = tk.StringVar(value="支持 JPG、PNG、BMP、TIFF 和 WebP。")
        self.message = tk.Label(win, textvariable=self.message_var, bg=BG, fg=MUTED,
                                anchor="w", justify="left", font=font(9), wraplength=950)
        self.message.pack(side="bottom", fill="x", padx=16)

        content = tk.Frame(win, bg=BG)
        content.pack(fill="both", expand=True, padx=16)
        sidebar = tk.Frame(content, bg=BG, width=315)
        sidebar.pack(side="left", fill="y", padx=(0, 14))
        sidebar.pack_propagate(False)
        scroll = ttk.Scrollbar(sidebar, orient="vertical")
        scroll.pack(side="right", fill="y")
        self.controls_canvas = tk.Canvas(sidebar, bg=BG, width=1, highlightthickness=0,
                                          yscrollcommand=scroll.set)
        self.controls_canvas.pack(side="left", fill="both", expand=True)
        scroll.configure(command=self.controls_canvas.yview)
        controls = tk.Frame(self.controls_canvas, bg=BG)
        controls_id = self.controls_canvas.create_window(0, 0, window=controls, anchor="nw")
        controls.bind("<Configure>", lambda _e: self.controls_canvas.configure(
            scrollregion=self.controls_canvas.bbox("all")))
        self.controls_canvas.bind("<Configure>", lambda e: self.controls_canvas.itemconfigure(controls_id, width=e.width))
        # 只处理本窗口侧栏的滚轮，不覆盖其他窗口的全局绑定。
        def wheel(event):
            current = event.widget
            while current is not None:
                if current is sidebar:
                    self.controls_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
                    return "break"
                current = getattr(current, "master", None)
        win.bind("<MouseWheel>", wheel)

        self._background_controls(controls)
        self.photo_var = tk.StringVar(value=next(iter(idphoto.PHOTO_SIZES)))
        self.paper_var = tk.StringVar(value=next(iter(idphoto.PAPER_SIZES)))
        self.photo_w, self.photo_h = tk.StringVar(value="25"), tk.StringVar(value="35")
        self.paper_w, self.paper_h = tk.StringVar(value="101.6"), tk.StringVar(value="152.4")
        self.margin_var, self.gap_var = tk.StringVar(value="3"), tk.StringVar(value="2")
        self.count_var = tk.StringVar(value=str(idphoto.default_count(self.photo_var.get())))
        self.zoom_var = tk.DoubleVar(value=1)
        self.x_var, self.y_var = tk.DoubleVar(value=0.5), tk.DoubleVar(value=0.5)
        self.auto_var, self.marks_var = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        self.photo_combo = self._size_controls(
            controls, "照片尺寸", self.photo_var, idphoto.PHOTO_SIZES, self.photo_w, self.photo_h,
            on_change=self._photo_size_changed)
        self._size_controls(controls, "排版纸张", self.paper_var, idphoto.PAPER_SIZES, self.paper_w, self.paper_h)
        measurements = tk.Frame(controls, bg=BG)
        measurements.pack(fill="x", pady=(4, 0))
        self._spin(measurements, "页边距（mm）", self.margin_var, 0, 100)
        self._spin(measurements, "照片间距（mm）", self.gap_var, 0, 100)
        self._spin(measurements, "照片张数", self.count_var, 0, 10000)
        tk.Label(controls, text="一寸默认 9 张，二寸默认 4 张。其他规格填 0 铺满整张纸。",
                 bg=BG, fg=MUTED, font=font(9), wraplength=290, justify="left").pack(
                     anchor="w", pady=(2, 6))
        for label, var in (("自动旋转排版以增加张数", self.auto_var), ("显示裁切标记", self.marks_var)):
            ttk.Checkbutton(controls, text=label, variable=var, command=self.schedule_preview).pack(anchor="w", pady=2)
        tk.Label(controls, text="裁切调整", bg=BG, fg=TEXT, font=font(11, "bold")).pack(anchor="w", pady=(14, 6))
        for label, var, first, last in (("放大", self.zoom_var, 1, 4), ("水平位置", self.x_var, 0, 1),
                                        ("垂直位置", self.y_var, 0, 1)):
            row = tk.Frame(controls, bg=BG)
            row.pack(fill="x", pady=3)
            tk.Label(row, text=label, width=8, anchor="w", bg=BG, fg=MUTED, font=font(9)).pack(side="left")
            ttk.Scale(row, from_=first, to=last, variable=var, command=self.schedule_preview).pack(side="left", fill="x", expand=True)
        rotate = tk.Frame(controls, bg=BG)
        rotate.pack(fill="x", pady=6)
        HoverButton(rotate, "顺时针 90°", self.rotate, f=font(9), pad=(10, 6)).pack(side="left")
        HoverButton(rotate, "重置裁切", self.reset_crop, f=font(9), pad=(10, 6)).pack(side="left", padx=8)

        tk.Label(controls, text="打印机", bg=BG, fg=TEXT, font=font(11, "bold")).pack(anchor="w", pady=(14, 6))
        self.printer_picker = PrinterPicker(controls, app, value=app.cfg.active().get("printer", ""))
        self.printer_picker.pack(fill="x")
        self.copy_var = tk.StringVar(value="1")
        self._spin(controls, "整版打印份数", self.copy_var, 1, 999)
        tk.Label(controls, text="按整张纸计费。打印前可核对份数和金额。\n相纸需由所选打印机及纸盒支持。",
                 bg=BG, fg=MUTED, justify="left", wraplength=280, font=font(9)).pack(anchor="w", pady=8)
        self.notebook = ttk.Notebook(content)
        self.notebook.pack(side="left", fill="both", expand=True)
        self.sheet_canvas = tk.Canvas(self.notebook, bg=CARD2, highlightthickness=0)
        self.crop_canvas = tk.Canvas(self.notebook, bg=CARD2, highlightthickness=0)
        self.notebook.add(self.sheet_canvas, text="整版预览")
        self.notebook.add(self.crop_canvas, text="裁切预览")
        for canvas in (self.sheet_canvas, self.crop_canvas):
            canvas.bind("<Configure>", self.schedule_preview)
        for variable in (self.photo_w, self.photo_h, self.paper_w, self.paper_h, self.margin_var,
                          self.gap_var, self.count_var):
            variable.trace_add("write", self.schedule_preview)
        try:
            from tkinterdnd2 import DND_FILES
            for canvas in (self.sheet_canvas, self.crop_canvas):
                canvas.drop_target_register(DND_FILES)
                canvas.dnd_bind("<<Drop>>", self._drop)
        except (ImportError, tk.TclError, AttributeError):
            pass
        center_on(app.root, win)
        self.schedule_preview()

    def _arrange_actions(self, event):
        # 窄窗口或大字号时将输出操作分成两行，保证打印入口始终可见。
        columns = 4 if sum(b.winfo_reqwidth() for b in self.actions) + 24 <= event.width else 2
        for i, button in enumerate(self.actions):
            row, col = divmod(i, columns)
            event.widget.columnconfigure(i, weight=int(i == columns - 1))
            button.grid(row=row, column=col, padx=(8 if col else 0, 0), pady=(6 if row else 0, 0),
                        sticky="ew" if columns == 2 else ("e" if i == 3 else "w"))

    def _background_controls(self, parent):
        heading = tk.Frame(parent, bg=BG)
        heading.pack(fill="x", pady=(6, 6))
        tk.Label(heading, text="证件照换底", bg=BG, fg=TEXT, font=font(11, "bold")).pack(side="left")
        self.color_status = tk.Label(heading, text="原底", bg=BG, fg=MUTED, font=font(9))
        self.color_status.pack(side="right")
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x")
        self.color_buttons = {}
        for col, (label, color) in enumerate(photo_background.COLORS.items()):
            fg = "#111827" if label in ("白底", "蓝底") else "white"
            button = tk.Button(row, text=label, font=font(9), fg=fg, bg=color or CARD2,
                               activeforeground=fg, activebackground=color or CARD2,
                               cursor="hand2", relief="flat", bd=0, padx=0, pady=6,
                               command=lambda name=label: self.set_background(name))
            self.color_buttons[label] = button
        def arrange_colors(event):
            columns = 4 if sum(b.winfo_reqwidth() for b in self.color_buttons.values()) + 12 <= event.width else 2
            for i, button in enumerate(self.color_buttons.values()):
                line, col = divmod(i, columns)
                row.columnconfigure(i, weight=int(i < columns), uniform="background" if i < columns else "")
                button.grid(row=line, column=col, sticky="ew", padx=(4 if col else 0, 0), pady=(4 if line else 0, 0))
        row.bind("<Configure>", arrange_colors)
        custom = tk.Frame(parent, bg=CARD2)
        custom.pack(fill="x", pady=(6, 4))
        self.swatch = tk.Frame(custom, width=18, height=18, bg=self.custom_color)
        self.swatch.pack(side="left", padx=(10, 0))
        self.custom_button = tk.Button(custom, text="自定义颜色…", font=font(9), bg=CARD2, fg=TEXT,
                                       activeforeground=TEXT, activebackground=CARD, bd=0, pady=5,
                                       cursor="hand2", command=self.choose_background)
        self.custom_button.pack(side="left", fill="x", expand=True)
        self.swatch.bind("<Button-1>", lambda _e: self.choose_background())

    def choose_background(self):
        _, color = colorchooser.askcolor(self.custom_color, title="选择证件照底色", parent=self.win)
        if color:
            self.custom_color = color.upper()
            self.swatch.configure(bg=self.custom_color)
            self.set_background("自定义")

    def _size_controls(self, parent, label, variable, choices, w_var, h_var, on_change=None):
        tk.Label(parent, text=label, bg=BG, fg=TEXT, font=font(11, "bold")).pack(anchor="w", pady=(8, 5))
        combo = ttk.Combobox(parent, textvariable=variable, values=[*choices, "自定义"], state="readonly")
        combo.pack(fill="x")
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=5)
        entries = []
        for var in (w_var, h_var):
            entry = ttk.Entry(row, textvariable=var, width=7)
            entry.pack(side="left")
            entries.append(entry)
            tk.Label(row, text=" × " if len(entries) == 1 else " mm", bg=BG, fg=MUTED, font=font(9)).pack(side="left")
        def choose(_event=None):
            size = choices.get(variable.get())
            if size:
                w_var.set(f"{size[0]:g}")
                h_var.set(f"{size[1]:g}")
            for entry in entries:
                entry.configure(state="readonly" if size else "normal")
            if on_change is not None:
                on_change(variable.get())
            else:
                self.schedule_preview()
        combo.bind("<<ComboboxSelected>>", choose)
        for entry in entries:
            entry.configure(state="readonly")
        return combo

    def _photo_size_changed(self, photo_name):
        self.count_var.set(str(idphoto.default_count(photo_name)))
        self.schedule_preview()

    def _spin(self, parent, label, variable, first, last):
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=4)
        tk.Label(row, text=label, bg=BG, fg=MUTED, font=font(9), anchor="w").pack(side="left")
        ttk.Spinbox(row, from_=first, to=last, textvariable=variable, width=7).pack(side="right")

    def choose_photo(self):
        path = filedialog.askopenfilename(parent=self.win, title="选择证件照原图", filetypes=[
            ("照片", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp"), ("全部文件", "*.*")])
        if path:
            self.load_file(path)

    def _drop(self, event):
        paths = self.win.tk.splitlist(event.data)
        if paths:
            self.load_file(paths[0])

    def load_file(self, path):
        try:
            image = idphoto.load_photo(path, keep_alpha=True)
        except (ValueError, OSError) as error:
            messagebox.showerror("无法导入照片", str(error), parent=self.win)
            return False
        self._release_photo()
        self.image, self.source_path = image, os.path.abspath(path)
        self.file_label.configure(text=os.path.basename(path))
        self.reset_crop()
        self.set_background(self.background_name)
        return True

    def _release_photo(self):
        if self._mask_after is not None:
            self.win.after_cancel(self._mask_after)
            self._mask_after = None
        if self._mask_future is not None:
            self._mask_future.cancel()
            self._mask_future = None
        for image in (self.image, self.cropped, self._mask):
            if image is not None:
                image.close()
        self._mask = self.cropped = self.image = self.layout = None

    def set_background(self, name):
        self.background_name = name
        self.background = self.custom_color if name == "自定义" else photo_background.COLORS[name]
        self.color_status.configure(text=self.custom_color if name == "自定义" else name, fg=TEXT)
        self._buttons(False)
        if self.background and self.image is not None and self.image.mode != "RGBA" and self._mask is None:
            if self._mask_future is None:
                # 线程持有独立的缩略图；重新导入或关闭窗口可以立即释放原图。
                factor = max(self.image.size) // 1000
                sample = self.image.reduce(factor) if factor > 1 else self.image.copy()
                self._mask_future = _matting_worker.submit(photo_background.portrait_mask, sample, self.rotation)
                self._mask_after = self.win.after(50, self._poll_mask)
        self.update_preview()

    def _poll_mask(self):
        future = self._mask_future
        if not future.done():
            self._mask_after = self.win.after(50, self._poll_mask)
            return
        self._mask_after = self._mask_future = None
        try:
            self._mask = future.result()
        except Exception as error:
            if self.background:
                self.set_background("原底")
                reason = str(error) if isinstance(error, ValueError) else "请检查换底模型和运行组件是否完整。"
                self.message.configure(fg=WARN)
                self.message_var.set(f"换底失败，已恢复原底。{reason}")
            return
        if self.background:
            self.update_preview()

    def rotate(self):
        self.rotation = (self.rotation + 90) % 360
        self.x_var.set(0.5)
        self.y_var.set(0.5)
        self.schedule_preview()

    def reset_crop(self):
        self.rotation = 0
        self.zoom_var.set(1)
        self.x_var.set(0.5)
        self.y_var.set(0.5)
        self.schedule_preview()

    def schedule_preview(self, *_args):
        if self._render_after is not None:
            self.win.after_cancel(self._render_after)
        self._render_after = self.win.after(120, self.update_preview)

    def _make_layout(self):
        layout = idphoto.plan_layout(
            (self.paper_w.get(), self.paper_h.get()), (self.photo_w.get(), self.photo_h.get()),
            self.margin_var.get(), self.gap_var.get(), self.count_var.get(), self.auto_var.get())
        cropped = idphoto.crop_photo(self.image, layout.photo_size, self.rotation, self.zoom_var.get(),
                                     (self.x_var.get(), self.y_var.get()), mask=self._mask if self.background else None,
                                     background=self.background)
        return layout, cropped

    def _buttons(self, enabled):
        for button in self.actions:
            button.configure(state="normal" if enabled else "disabled")

    def update_preview(self):
        if self._render_after is not None:
            self.win.after_cancel(self._render_after)
        self._render_after = None
        if self.image is None or (self.background and self._mask_future is not None):
            self._buttons(False)
            text = "导入照片或将照片拖到这里" if self.image is None else "正在本机识别人像…"
            if self.image is not None:
                self.message_var.set(text)
                self.message.configure(fg=MUTED)
            for canvas in (self.sheet_canvas, self.crop_canvas):
                canvas.delete("all")
                canvas.create_text(max(100, canvas.winfo_width() / 2), max(80, canvas.winfo_height() / 2),
                                   text=text, fill=MUTED, font=font(12))
            return False
        try:
            layout, cropped = self._make_layout()
            cw, ch = max(140, self.sheet_canvas.winfo_width() - 40), max(140, self.sheet_canvas.winfo_height() - 40)
            dpi = min(100, 25.4 * min(cw / layout.paper_size[0], ch / layout.paper_size[1]))
            sheet = idphoto.render_sheet(cropped, layout, self.marks_var.get(), dpi=dpi)
            self._sheet_tk = ImageTk.PhotoImage(sheet, master=self.win)
            self.sheet_canvas.delete("all")
            self.sheet_canvas.create_image(self.sheet_canvas.winfo_width() / 2, self.sheet_canvas.winfo_height() / 2,
                                            image=self._sheet_tk, anchor="center")
            crop = cropped.copy()
            crop.thumbnail((max(140, self.crop_canvas.winfo_width() - 80), max(140, self.crop_canvas.winfo_height() - 70)),
                           Image.Resampling.LANCZOS)
            self._crop_tk = ImageTk.PhotoImage(crop, master=self.win)
            self.crop_canvas.delete("all")
            self.crop_canvas.create_image(self.crop_canvas.winfo_width() / 2, self.crop_canvas.winfo_height() / 2,
                                           image=self._crop_tk, anchor="center")
            if self.cropped is not None:
                self.cropped.close()
            self.layout, self.cropped = layout, cropped
            width, height = self.image.size
            if self.rotation % 180:
                width, height = height, width
            actual_dpi = 25.4 * min(width / layout.photo_size[0], height / layout.photo_size[1]) / self.zoom_var.get()
            hint = (f"每版 {layout.count} 张 / 最多 {layout.capacity} 张 · 照片 {layout.photo_size[0]:g} × {layout.photo_size[1]:g} mm"
                    f" · 纸张 {layout.paper_size[0]:g} × {layout.paper_size[1]:g} mm")
            if actual_dpi < 200:
                hint += f" · 原图裁切后约 {actual_dpi:.0f} DPI，放大打印可能不清晰"
            self.message_var.set(hint)
            self.message.configure(fg=WARN if actual_dpi < 200 else OK)
            self._buttons(True)
            return True
        except (ValueError, OSError, tk.TclError, MemoryError) as error:
            self.layout = None
            self._buttons(False)
            self.message.configure(fg=WARN)
            self.message_var.set(str(error))
            return False

    def export(self, kind):
        if not self.update_preview():
            return False
        suffix = ".pdf" if kind == "pdf" else ".jpg"
        name = f"证件照-{self.photo_var.get()}-{self.background_name}"
        if kind != "single":
            name += f"-{self.paper_var.get()}-{self.layout.count}张"
        path = filedialog.asksaveasfilename(parent=self.win, title="保存单张证件照" if kind == "single" else "导出证件照排版", initialfile=name + suffix,
                                           defaultextension=suffix, filetypes=[("PDF", "*.pdf")] if kind == "pdf" else [("JPEG", "*.jpg")])
        if not path:
            return False
        if os.path.normcase(os.path.realpath(path)) == os.path.normcase(os.path.realpath(self.source_path)):
            messagebox.showerror("请选择其他文件名", "请另存为排版文件，以保留导入的原始照片。", parent=self.win)
            return False
        try:
            if kind == "single":
                idphoto.save_photo(path, self.cropped)
            else:
                save = idphoto.save_pdf if kind == "pdf" else idphoto.save_jpeg
                save(path, self.cropped, self.layout, self.marks_var.get())
        except (OSError, ValueError, MemoryError) as error:
            messagebox.showerror("导出失败", str(error), parent=self.win)
            return False
        self.message_var.set(f"已导出 {path}")
        return True

    def print_photo(self):
        if not self.update_preview():
            return None
        try:
            self.printer_picker.validate()
            copies = int(self.copy_var.get())
            if not 1 <= copies <= 999 or str(copies) != self.copy_var.get().strip():
                raise ValueError("整版打印份数请输入 1–999 的整数。")
        except ValueError as error:
            messagebox.showerror("请检查打印设置", str(error), parent=self.win)
            return None
        preset = store.new_preset(f"证件照 · {self.photo_var.get()}")
        paper = self.paper_var.get()
        width, height = self.layout.paper_size
        preset.update(printer=self.printer_picker.get(), color="color", duplex="simplex", scale="noscale",
                      copies=copies, paper=paper if paper in ("A4", "A5") else "document",
                      paper_label=f"{paper} · {width:g}×{height:g}mm", paper_w=width, paper_h=height)
        # 预检会异步读取输入。临时目录保留到预检成功或取消，再由回调释放。
        directory = tempfile.TemporaryDirectory(prefix="dropprint_photo_")
        target = os.path.join(directory.name, "证件照排版.pdf")
        try:
            idphoto.save_pdf(target, self.cropped, self.layout, self.marks_var.get())
            dialog = self.app._enqueue([target], preset)
        except Exception as error:
            directory.cleanup()
            messagebox.showerror("无法准备打印", str(error), parent=self.win)
            return None
        if dialog is None:
            directory.cleanup()
            return None
        dialog.future.add_done_callback(lambda _future: directory.cleanup())
        return dialog

    def close(self):
        if self._render_after is not None:
            self.win.after_cancel(self._render_after)
        self._release_photo()
        self.win.destroy()

