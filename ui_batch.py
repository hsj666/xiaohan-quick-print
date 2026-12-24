"""可编辑的批量打印清单。"""
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import printer as pr
from ui_common import BG, TEXT, MUTED, CARD, ACCENT, HoverButton, font, apply_theme, inherit_topmost


class BatchWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.files = []
        self.title('批量打印清单')
        self.geometry('850x560')
        self.minsize(620, 420)
        self.configure(bg=BG)
        self.transient(app.root)
        inherit_topmost(app.root, self)
        apply_theme(self)
        tk.Label(self, text='批量打印 · 添加文件后统一提交', bg=BG, fg=TEXT, font=font(14, 'bold')).pack(anchor='w', padx=16, pady=12)
        bar = tk.Frame(self, bg=BG)
        bar.pack(fill='x', padx=16)
        for text, cmd in [('添加文件', self.add_files), ('添加文件夹', self.add_folder), ('移除选中', self.remove), ('清空', self.clear)]:
            HoverButton(bar, text, cmd, bg=CARD).pack(side='left', padx=(0, 6))
        wrap = tk.Frame(self, bg=BG)
        wrap.pack(fill='both', expand=True, padx=16, pady=12)
        self.tree = ttk.Treeview(wrap, columns=('name', 'path'), show='headings', selectmode='extended')
        self.tree.heading('name', text='文件名'); self.tree.heading('path', text='所在路径')
        self.tree.column('name', width=240); self.tree.column('path', width=440)
        scroll = ttk.Scrollbar(wrap, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y'); self.tree.pack(fill='both', expand=True)
        self.info = tk.Label(self, text='可多次添加文件，重复路径自动去重。文件夹包含所有子文件夹。', bg=BG, fg=MUTED, font=font(9), wraplength=700)
        self.info.pack(anchor='w', padx=16)
        foot = tk.Frame(self, bg=BG); foot.pack(fill='x', padx=16, pady=16)
        tk.Label(foot, text='打印方案：', bg=BG, fg=TEXT, font=font()).pack(side='left')
        self.presets = list(app.cfg.presets)
        self.choice = ttk.Combobox(foot, state='readonly', values=[p['name'] for p in self.presets], width=28)
        self.choice.pack(side='left', fill='x', expand=True, padx=8)
        self.choice.current(next((i for i,p in enumerate(self.presets) if p['id']==app.cfg.active()['id']),0))
        HoverButton(foot, '统计并确认打印', self.submit, bg=ACCENT, fg='white').pack(side='right')
        if app.last_files:
            self.add(app.last_files)
        try:
            from tkinterdnd2 import DND_FILES
            self.tree.drop_target_register(DND_FILES)
            self.tree.dnd_bind('<<Drop>>', lambda e: self.add(self.tk.splitlist(e.data)))
        except (ImportError, tk.TclError):
            pass

    def add(self, paths):
        known = {os.path.normcase(os.path.abspath(p)) for p in self.files}
        skipped = 0
        for path in paths:
            if not os.path.isfile(path) or os.path.splitext(path)[1].lower() not in pr.SUMATRA_EXT:
                skipped += 1; continue
            key = os.path.normcase(os.path.abspath(path))
            if key not in known:
                known.add(key); self.files.append(os.path.abspath(path))
        self.refresh()
        if skipped:
            self.info.configure(text=f'共 {len(self.files)} 个文件；跳过 {skipped} 个不支持的项目。')

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i,path in enumerate(self.files):
            self.tree.insert('', 'end', iid=str(i), values=(os.path.basename(path), path))
        self.info.configure(text=f'共 {len(self.files)} 个文件 · 先统计纸张和金额，确认后按清单顺序打印。')

    def add_files(self):
        self.add(filedialog.askopenfilenames(parent=self, title='添加批量打印文件'))

    def add_folder(self):
        folder = filedialog.askdirectory(parent=self, title='添加文件夹（包括子文件夹）')
        if folder:
            paths = []
            for root, dirs, files in os.walk(folder):
                dirs.sort()
                paths.extend(os.path.join(root, n) for n in sorted(files) if os.path.splitext(n)[1].lower() in pr.SUMATRA_EXT)
            self.add(paths)

    def remove(self):
        selected = {int(i) for i in self.tree.selection()}
        self.files = [p for i,p in enumerate(self.files) if i not in selected]
        self.refresh()

    def clear(self):
        self.files.clear(); self.refresh()

    def submit(self):
        if not self.files:
            messagebox.showinfo('批量打印', '请先添加文件。', parent=self); return
        preset = self.presets[self.choice.current()]
        files = list(self.files)
        self.app.last_files = files
        self.app._enqueue(files, preset)
        self.destroy()
