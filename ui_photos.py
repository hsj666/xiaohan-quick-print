"""普通照片批量排版、预览和打印。"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import ImageTk

from photos import PhotoBatch, SIZES, PAPERS, PHOTO_PAPERS, SHEETS
import store
from ui_common import BG, CARD, TEXT, MUTED, ACCENT, font, center_on, inherit_topmost, apply_theme


class PhotoWindow:
    def __init__(self, app):
        self.app = app
        self.paths = []
        self.page = 0
        self.busy = False
        self.timer = None
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.win = win = tk.Toplevel(app.root)
        win.title("批量照片打印")
        win.geometry(f"{min(980, win.winfo_screenwidth()-50)}x{min(720, win.winfo_screenheight()-100)}")
        win.minsize(710, 490)
        win.transient(app.root)
        apply_theme(win)
        inherit_topmost(app.root, win)
        win.protocol("WM_DELETE_WINDOW", self.close)
        self.size = tk.StringVar(win, "6寸")
        self.paper = tk.StringVar(win, "A4 拼版")
        self.mode = tk.StringVar(win, "完整留白")
        self.orientation = tk.StringVar(win, "竖版")
        self.gap = tk.StringVar(win, "0")
        self.copies = tk.StringVar(win, "1")
        self.summary = tk.StringVar(win)
        self.counter = tk.StringVar(win)
        self.dimensions = tk.StringVar(win)

        footer = tk.Frame(win, bg=BG)
        footer.pack(side="bottom", fill="x", padx=16, pady=14)
        self.print_btn = ttk.Button(footer, text="统计并确认打印", style="Accent.TButton",
                                    command=lambda: self.prepare(True))
        self.print_btn.pack(side="right")
        self.export_btn = ttk.Button(footer, text="导出 PDF", command=lambda: self.prepare(False))
        self.export_btn.pack(side="right", padx=8)
        tk.Label(footer, textvariable=self.summary, bg=BG, fg=TEXT, anchor="w", font=font(10)).pack(
            fill="x", expand=True)
        left = tk.Frame(win, bg=BG, width=325)
        left.pack(side="left", fill="y", padx=16, pady=(14, 0))
        left.pack_propagate(False)
        actions = tk.Frame(left, bg=BG)
        actions.pack(fill="x")
        for name, callback in [("添加照片", self.choose), ("移除", self.remove), ("清空", self.clear)]:
            ttk.Button(actions, text=name, width=8, command=callback).pack(side="left", padx=(0, 5))
        settings = tk.Frame(left, bg=BG)
        settings.pack(side="bottom", fill="x")
        settings.columnconfigure(1, weight=1)
        for row, (name, var, values) in enumerate([
                ("照片尺寸", self.size, list(SIZES)), ("排版纸张", self.paper, list(PAPERS)),
                ("版式方向", self.orientation, ["竖版", "横版"]),
                ("照片间距（mm）", self.gap, None),
                ("画面处理", self.mode, ["完整留白", "居中裁满"]), ("每张份数", self.copies, None)]):
            tk.Label(settings, text=name, bg=BG, fg=TEXT, font=font(10)).grid(row=row, column=0, padx=(0, 10))
            if values:
                field = ttk.Combobox(settings, values=values, textvariable=var, state="readonly", width=13)
            elif var is self.gap:
                field = ttk.Spinbox(settings, from_=0, to=50, increment=0.5, textvariable=var, width=10)
            else:
                field = ttk.Spinbox(settings, from_=1, to=99, textvariable=var, width=10)
            field.grid(row=row, column=1, sticky="ew", pady=5)
            var.trace_add("write", self.paper_changed if var is self.paper else self.changed)
        tk.Label(settings, textvariable=self.dimensions, bg=BG, fg=MUTED, font=font(9),
                 anchor="w", justify="left", wraplength=310).grid(row=6, columnspan=2, sticky="ew", pady=6)
        files = tk.Frame(left, bg=CARD)
        files.pack(fill="both", expand=True, pady=10)
        scroll = ttk.Scrollbar(files)
        scroll.pack(side="right", fill="y")
        self.listbox = tk.Listbox(files, selectmode="extended", exportselection=False, bg=CARD,
                                  fg=TEXT, selectbackground=ACCENT, font=font(10), highlightthickness=0,
                                  relief="flat", yscrollcommand=scroll.set)
        self.listbox.pack(fill="both", expand=True)
        scroll.configure(command=self.listbox.yview)
        self.listbox.bind("<<ListboxSelect>>", self.locate)
        self.listbox.bind("<Delete>", lambda _: self.remove())
        right = tk.Frame(win, bg=BG)
        right.pack(fill="both", expand=True, padx=(0, 16), pady=(14, 0))
        nav = tk.Frame(right, bg=BG)
        nav.pack(side="bottom", pady=(8, 0))
        ttk.Button(nav, text="上一页", width=7, command=lambda: self.turn(-1)).pack(side="left")
        tk.Label(nav, textvariable=self.counter, width=14, bg=BG, fg=TEXT, font=font(10)).pack(side="left")
        ttk.Button(nav, text="下一页", width=7, command=lambda: self.turn(1)).pack(side="left")
        self.canvas = tk.Canvas(right, bg=CARD, highlightthickness=0, width=1, height=1)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.schedule())
        if hasattr(win, 'drop_target_register'):
            win.drop_target_register('DND_Files')
            win.dnd_bind('<<Drop>>', lambda e: self.add(win.tk.splitlist(e.data)))
        center_on(app.root, win)
        self.schedule()

    def choose(self):
        self.add(filedialog.askopenfilenames(parent=self.win, title="选择一张或多张照片",
                 filetypes=[("照片", "*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff *.jfif")]))

    def add(self, paths):
        if self.busy:
            return
        for path in paths:
            self.paths.append(path)
            self.listbox.insert("end", f"  {len(self.paths)}   {Path(path).name}")
        self.schedule()

    def remove(self):
        selected = set(self.listbox.curselection())
        if selected and not self.busy:
            keep = [p for i, p in enumerate(self.paths) if i not in selected]
            self.clear()
            self.add(keep)

    def clear(self):
        if not self.busy:
            self.paths.clear()
            self.listbox.delete(0, "end")
            self.changed()

    def batch(self):
        try:
            copies = int(self.copies.get())
        except ValueError:
            raise ValueError("每张份数请输入 1 到 99 的整数。") from None
        return PhotoBatch(tuple(self.paths), self.size.get(), self.paper.get(),
                          self.mode.get() == "居中裁满", copies,
                          self.orientation.get(), self.gap.get())

    def locate(self, _event):
        selected = self.listbox.curselection()
        if selected and not self.busy:
            try:
                batch = self.batch()
                self.page = selected[0] * batch.copies // batch.layout().capacity
            except ValueError:
                return
            self.schedule()

    def turn(self, step):
        if not self.busy:
            self.page += step
            self.schedule()

    def paper_changed(self, *_):
        paper = self.paper.get()
        if paper in PHOTO_PAPERS:
            photo = SIZES[self.size.get()]
            sheet = PAPERS[paper]
            fits = ((photo[0] <= sheet[0] and photo[1] <= sheet[1]) or
                    (photo[0] <= sheet[1] and photo[1] <= sheet[0]))
            if not fits:
                self.size.set(PHOTO_PAPERS[paper])
                return
        self.changed()

    def changed(self, *_):
        self.page = 0
        self.buttons(False)
        self.schedule()

    def schedule(self):
        if self.timer:
            self.win.after_cancel(self.timer)
        self.timer = self.win.after(130, self.render)

    def render(self):
        self.timer = None
        if self.busy:
            return
        w, h = SIZES[self.size.get()]
        paper = self.paper.get()
        if paper in SHEETS:
            note = f"{self.orientation.get()} {w:g} × {h:g} mm · 按裁切线裁剪，间距 {self.gap.get()} mm。"
        else:
            pw, ph = PAPERS[paper] or (w, h)
            if self.orientation.get() == "横版":
                pw, ph = ph, pw
            note = f"{self.orientation.get()}相纸 {pw:g} × {ph:g} mm · 照片间距 {self.gap.get()} mm\n自动按照片尺寸拼版，请在打印机驱动中选择对应相纸尺寸。"
        pw, ph = PAPERS[paper] or (w, h)
        if self.orientation.get() == "横版":
            pw, ph = ph, pw
        try:
            gap_text = f"{float(self.gap.get()):g}"
        except (ValueError, TypeError, OverflowError):
            gap_text = self.gap.get()
        note = (f"{self.orientation.get()}页面 {pw:g} × {ph:g} mm · "
                f"照片 {w:g} × {h:g} mm · 间距 {gap_text} mm")
        if paper not in SHEETS:
            note += chr(10) + "自动按照片尺寸拼版，请在打印机驱动中选择对应相纸尺寸。"
        self.dimensions.set(note)
        self.canvas.delete("all")
        x, y = self.canvas.winfo_width() // 2, self.canvas.winfo_height() // 2
        self.counter.set("")
        self.summary.set("")
        self.buttons(False)
        try:
            batch = self.batch()
            self.page = min(max(0, self.page), batch.pages - 1)
            self.counter.set(f"{self.page + 1} / {batch.pages} 页")
            self.summary.set(f"{len(batch.paths)} 张原图 · 共 {batch.total} 张照片 · {batch.pages} 页")
            image = batch.preview(self.page, max(10, 2*x-24), max(10, 2*y-24))
            self.image = ImageTk.PhotoImage(image, master=self.win)
            self.canvas.create_image(x, y, image=self.image)
            self.buttons(True)
        except Exception as error:
            self.canvas.create_text(x, y, text=str(error), fill=MUTED, font=font(11), width=max(80, 2*x-32))

    def buttons(self, enabled):
        for button in (self.export_btn, self.print_btn):
            button.configure(state="normal" if enabled else "disabled")

    def prepare(self, printing):
        if self.busy:
            return
        try:
            batch = self.batch()
            pages = batch.pages
            directory = None
            if printing:
                directory = TemporaryDirectory(prefix="dropprint_photos_")
                target = Path(directory.name) / f"{batch.size}照片排版-{batch.total}张.pdf"
            else:
                target = filedialog.asksaveasfilename(parent=self.win, defaultextension=".pdf",
                         initialfile=f"{batch.size}照片排版.pdf", filetypes=[("PDF", "*.pdf")])
                if not target:
                    return
            future = self.worker.submit(batch.save, target)
        except Exception as error:
            messagebox.showerror("请检查照片设置", str(error), parent=self.win)
            return
        self.busy = True
        self.win.attributes("-disabled", True)
        self.buttons(False)
        self.summary.set(f"正在生成 {pages} 页照片…")

        def finish():
            if not future.done():
                self.win.after(80, finish)
                return
            self.win.attributes("-disabled", False)
            self.busy = False
            self.schedule()
            dialog = None
            try:
                future.result()
                if printing:
                    preset = store.new_preset(f"{batch.size}照片 · {batch.total} 张")
                    w, h = batch.layout().paper_size
                    preset.update(printer=self.app.cfg.active().get("printer", ""), color="color",
                                  duplex="simplex", scale="noscale", copies=1,
                                  orientation="landscape" if batch.orientation == "横版" else "portrait",
                                  paper=batch.paper.split()[0] if batch.paper in SHEETS else "document",
                                  paper_label=f"{batch.paper} · {batch.orientation} · 间距 {batch.gap_mm:g}mm · {w:g}×{h:g}mm",
                                  paper_w=w, paper_h=h)
                    dialog = self.app._enqueue([str(target)], preset)
                    if dialog:
                        dialog.future.add_done_callback(lambda _: directory.cleanup())
                else:
                    messagebox.showinfo("导出完成", f"已保存到 {target}", parent=self.win)
            except Exception as error:
                messagebox.showerror("无法生成照片排版", str(error), parent=self.win)
            finally:
                if directory and not dialog:
                    directory.cleanup()
        self.win.after(80, finish)

    def close(self):
        if self.busy:
            return
        if self.timer:
            self.win.after_cancel(self.timer)
        self.worker.shutdown(wait=False)
        self.win.destroy()

