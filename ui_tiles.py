# -*- coding: utf-8 -*-
"""方案卡片墙：一格里一个方案，文件拖到哪一格就按哪一格的方案打印。"""
import math
import tkinter as tk
from tkinter import ttk, font as tkfont


def layout_options(data):
    raw = data.get("tile_layout", {})
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for key, default, low, high in (("columns", 0, 0, 12), ("gap", 14, 0, 48),
                                    ("width", 240, 120, 800), ("height", 0, 0, 800)):
        try:
            out[key] = max(low, min(high, int(raw.get(key, default))))
        except (TypeError, ValueError, OverflowError):
            out[key] = default
    return out


import store
from ui_common import (
    ACCENT, BG, CARD, CARD2, MUTED, TEXT, font, parse_drop, round_rect,
)

try:
    from tkinterdnd2 import DND_FILES

    HAS_DND = True
except Exception:  # noqa: BLE001
    DND_FILES = None
    HAS_DND = False

GAP = 14
MIN_TILE_W = 210


def _rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _hex(r, g, b):
    return "#%02x%02x%02x" % (max(0, min(255, int(r))),
                              max(0, min(255, int(g))),
                              max(0, min(255, int(b))))


def lighten(color, f=0.14):
    r, g, b = _rgb(color)
    return _hex(r + (255 - r) * f, g + (255 - g) * f, b + (255 - b) * f)


def darken(color, f=0.16):
    r, g, b = _rgb(color)
    return _hex(r * (1 - f), g * (1 - f), b * (1 - f))


def tile_text_size(data):
    """Independent tile title size; tolerate malformed legacy preferences."""
    try:
        return max(8, min(48, int(data.get("tile_font_size", 24))))
    except (ValueError, TypeError, OverflowError):
        return 24


def _char_w(ch, size):
    return size if ord(ch) > 127 else size * 0.56


def _wrap(text, max_w, size):
    lines, cur, cw = [], "", 0.0
    for ch in text:
        c = _char_w(ch, size)
        if cur and cw + c > max_w:
            lines.append(cur)
            cur, cw = "", 0.0
        cur += ch
        cw += c
    if cur:
        lines.append(cur)
    return lines or [text]


def _tile_sub(p):
    paper = p.get("paper", "A4")
    if paper == "custom":
        paper = f'{p.get("paper_w", 210)}×{p.get("paper_h", 297)}mm'
    color = {"mono": "黑白", "color": "彩色"}.get(p.get("color"), "黑白")
    duplex = {"simplex": "单面", "duplexlong": "双面长边",
              "duplexshort": "双面短边"}.get(p.get("duplex"), "单面")
    s = f"{paper} · {color} · {duplex}"
    try:
        copies = int(p.get("copies", 1) or 1)
    except (TypeError, ValueError):
        copies = 1
    if copies > 1:
        s += f" · {copies}份"
    return s


class TileWall(tk.Canvas):
    """大色块方案墙（小兰打印助手那种按钮）。"""

    def __init__(self, parent, app):
        super().__init__(parent, bg=BG, highlightthickness=0, bd=0)
        self.app = app
        self.hover_id = ""
        self.drop_id = ""
        self.rects = []
        self._scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.yview)
        self.configure(yscrollcommand=self._scrollbar.set, yscrollincrement=32)
        self.bind("<MouseWheel>", self._wheel)
        self.bind("<Button-4>", lambda e: self.yview_scroll(-1, "units"))
        self.bind("<Button-5>", lambda e: self.yview_scroll(1, "units"))

        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.bind("<Double-Button-1>", self._on_double)
        self.bind("<Button-3>", self._on_right)
        self._bind_dnd()

    # ---------------------------------------------------------- 数据
    def presets(self):
        return self.app.cfg.presets

    def refresh(self):
        self.redraw()

    # ---------------------------------------------------------- 布局
    def _layout(self):
        n = len(self.presets())
        opts = layout_options(self.app.cfg.data)
        self.gap = opts["gap"]
        scale = getattr(self._root(), "_ui_scale", 1.0)
        w = max(1, self.winfo_width() - 18)
        h = max(1, self.winfo_height())
        if n <= 0:
            return 1, 1, w, h
        min_width = min(w, max(120, 120 * scale))
        fitting = max(1, int((w + self.gap) // (min_width + self.gap)))
        preferred = opts["columns"] or max(1, int((w + self.gap) / (opts["width"] + self.gap)))
        cols = min(n, preferred, fitting)
        rows = int(math.ceil(n / float(cols)))
        tw = (w - self.gap * (cols - 1)) / cols
        if opts["columns"] == 0 and opts["height"]:
            tw = min(tw, opts["width"])
        min_height = 110 * scale
        th = opts["height"] or min((h - self.gap * (rows - 1)) / rows, tw * 1.15)
        return cols, rows, tw, max(th, min_height)

    def _fit_size(self, name, tw, th):
        """按卡片大小选字号：最多两行，字尽量大。"""
        scale = getattr(self._root(), "_ui_scale", 1.0)
        avail_w, avail_h = tw * 0.80, max(20, th - 68 * scale)
        for size in range(tile_text_size(self.app.cfg.data), 7, -1):
            measured = tkfont.Font(root=self, font=font(size, "bold"))
            lines, width = 1, 0
            for ch in name:
                cw = measured.measure(ch)
                if ch == "\n" or width + cw > avail_w:
                    lines, width = lines + 1, 0
                width += cw if ch != "\n" else 0
            if lines <= 2 and lines * measured.metrics("linespace") <= avail_h:
                return size
        return 8

    # ---------------------------------------------------------- 绘制
    def redraw(self):
        self.delete("all")
        self.rects = []
        ps = self.presets()
        w = max(1, self.winfo_width() - 18)
        h = max(1, self.winfo_height())
        scale = getattr(self._root(), "_ui_scale", 1.0)

        if not ps:
            self._scrollbar.place_forget()
            self.configure(scrollregion=(0, 0, w, h))
            self.yview_moveto(0)
            self.create_text(
                w / 2, h / 2 - 12, text="还没有打印方案", fill=TEXT,
                font=font(round(14 * scale), "bold"),
            )
            self.create_text(
                w / 2, h / 2 + 20, text="在这里点右键 → 新建方案", fill=MUTED,
                font=font(round(10 * scale)),
            )
            return

        cols, rows, tw, th = self._layout()
        total_w = cols * tw + (cols - 1) * self.gap
        total_h = rows * th + (rows - 1) * self.gap
        x0 = (w - total_w) / 2.0
        y0 = max(0, (h - total_h) / 2.0)
        self.configure(scrollregion=(0, 0, w, max(h, total_h)))
        if total_h > h:
            self._scrollbar.place(relx=1, x=-16, y=0, width=16, relheight=1)
        else:
            self._scrollbar.place_forget()
            self.yview_moveto(0)
        active = self.app.cfg.data.get("active_preset", "")

        for i, p in enumerate(ps):
            col, row = i % cols, i // cols
            x1 = x0 + col * (tw + self.gap)
            y1 = y0 + row * (th + self.gap)
            x2, y2 = x1 + tw, y1 + th
            pid = p.get("id", "")
            self.rects.append((pid, x1, y1, x2, y2))

            base = store.tile_color(p, i)
            is_hover = pid == self.hover_id
            is_drop = pid == self.drop_id
            fill = lighten(base, 0.12) if (is_hover or is_drop) else base

            round_rect(self, x1, y1, x2, y2, r=16, fill=fill, outline="", width=0)
            # 底部一条更深的色带，看着像按钮有厚度
            round_rect(self, x1, y2 - 8, x2, y2, r=8,
                       fill=darken(base, 0.22), outline="", width=0)
            round_rect(self, x1, y2 - 12, x2, y2 - 7, r=0,
                       fill=darken(base, 0.22), outline="", width=0)

            if is_drop:
                round_rect(self, x1 + 2, y1 + 2, x2 - 2, y2 - 2, r=15,
                           fill="", outline="#ffffff", width=3)
            elif pid == active:
                round_rect(self, x1 + 2, y1 + 2, x2 - 2, y2 - 2, r=15,
                           fill="", outline="#ffffff", width=2)
            elif is_hover:
                round_rect(self, x1 + 2, y1 + 2, x2 - 2, y2 - 2, r=15,
                           fill="", outline=lighten(base, 0.45), width=2)

            name = p.get("name") or "方案"
            size = self._fit_size(name, tw, th)
            cy = y1 + (th - 35 * scale) / 2.0
            title = self.create_text(
                (x1 + x2) / 2.0, cy, text=name, fill="#ffffff",
                font=(font()[0], size, "bold"), width=tw * 0.84,
                justify="center",
            )

            # Tk 的真实换行可能与测量略有不同；极长名称以省略号收尾。
            shown = name
            bbox = self.bbox(title)
            while len(shown) > 1 and bbox and (bbox[3] > y2 - 52 * scale or bbox[1] < y1 + 8):
                shown = shown[:-1]
                self.itemconfigure(title, text=shown + "…")
                bbox = self.bbox(title)

            if th > 118:
                sub = _tile_sub(p)
                sub_size = max(8, min(18, round(tile_text_size(self.app.cfg.data) * 0.45)))
                subfont = tkfont.Font(root=self, font=font(sub_size))
                while len(sub) > 1 and subfont.measure(sub) > tw * 0.88:
                    sub = sub[:-2] + "…"
                self.create_text(
                    (x1 + x2) / 2.0, y2 - 26, text=sub,
                    fill=lighten(base, 0.62), font=font(sub_size),
                    width=tw * 0.88, justify="center",
                )

            if pid == active and th > 80:
                self.create_text(x2 - 15, y1 + 16, text="●", fill="#ffffff",
                                 font=(font()[0], 12, "bold"))

            if is_drop:
                self.create_text(
                    (x1 + x2) / 2.0, y2 - 46, text="松手就用这个方案打印",
                    fill="#ffffff", font=font(round(11 * scale), "bold"),
                    width=tw * 0.9, justify="center",
                )

    # ---------------------------------------------------------- 命中
    def _wheel(self, event):
        if self._scrollbar.winfo_ismapped():
            self.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"

    def hit(self, x, y):
        x, y = self.canvasx(x), self.canvasy(y)
        for pid, x1, y1, x2, y2 in self.rects:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return pid
        return ""

    def _xy(self, event):
        try:
            return (event.x_root - self.winfo_rootx(),
                    event.y_root - self.winfo_rooty())
        except Exception:  # noqa: BLE001
            return getattr(event, "x", 0), getattr(event, "y", 0)

    # ---------------------------------------------------------- 鼠标
    def _on_motion(self, event):
        pid = self.hit(*self._xy(event))
        if pid != self.hover_id:
            self.hover_id = pid
            self.configure(cursor="hand2" if pid else "arrow")
            self.redraw()

    def _on_leave(self, _e):
        if self.hover_id or self.drop_id:
            self.hover_id = ""
            self.drop_id = ""
            self.redraw()

    def _on_click(self, event):
        pid = self.hit(*self._xy(event))
        if pid:
            self.app.cfg.set_active(pid)
            self.app._refresh_preset_bar()

    def _on_double(self, event):
        pid = self.hit(*self._xy(event))
        if pid:
            self.app.cfg.set_active(pid)
            self.app._refresh_preset_bar()
            self.app.choose_files(pid)

    # ---------------------------------------------------------- 右键菜单
    def _on_right(self, event):
        pid = self.hit(*self._xy(event))
        m = tk.Menu(self, tearoff=0, bg=CARD, fg=TEXT, bd=0,
                    activebackground=ACCENT, activeforeground="#ffffff",
                    font=font(9))
        if pid:
            p = self.app.cfg.preset_by_id(pid) or {}
            m.add_command(label=f"用这格打印（{p.get('name', '方案')}）…",
                          command=lambda: self.app.choose_files(pid))
            m.add_command(label="编辑这个方案…",
                          command=lambda: self.app.open_preset_editor(pid))
            m.add_command(label="复制一份", command=lambda: self._dup(pid))
            cm = tk.Menu(m, tearoff=0, bg=CARD, fg=TEXT, bd=0, font=font(9),
                         activebackground=ACCENT, activeforeground="#ffffff")
            for label, hexv in store.TILE_COLORS:
                cm.add_command(label=f"　{label}",
                               command=lambda v=hexv, i=pid: self._set_tile(i, v))
            m.add_cascade(label="换个颜色", menu=cm)
            m.add_command(label="往前挪", command=lambda: self._move(pid, -1))
            m.add_command(label="往后挪", command=lambda: self._move(pid, 1))
            m.add_separator()
            m.add_command(label="删除这一格", command=lambda: self._del(pid))
            m.add_separator()
        m.add_command(label="新建方案", command=self.app.new_preset)
        m.add_command(label="打印记录", command=self.app.open_history)
        m.add_command(label="设置", command=self.app.open_settings)
        m.add_command(label="PDF 工具箱", command=self.app.open_pdf_tools)
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def _set_tile(self, pid, color):
        p = self.app.cfg.preset_by_id(pid)
        if not p:
            return
        p["tile"] = color
        self.app.cfg.save()
        self.redraw()

    def _dup(self, pid):
        if self.app.cfg.duplicate_preset(pid):
            self.redraw()

    def _move(self, pid, step):
        ps = self.app.cfg.presets
        idx = next((i for i, p in enumerate(ps) if p.get("id") == pid), -1)
        if idx < 0:
            return
        tgt = idx + step
        if tgt < 0 or tgt >= len(ps):
            return
        ps[idx], ps[tgt] = ps[tgt], ps[idx]
        self.app.cfg.save()
        self.redraw()

    def _del(self, pid):
        p = self.app.cfg.preset_by_id(pid) or {}
        from tkinter import messagebox

        if len(self.app.cfg.presets) <= 1:
            messagebox.showinfo("删不了", "至少要留一个方案。", parent=self.app.root)
            return
        if not messagebox.askyesno(
            "删除方案", f"确定删掉「{p.get('name', '方案')}」这一格？", parent=self.app.root
        ):
            return
        self.app.cfg.remove_preset(pid)
        self.redraw()

    # ---------------------------------------------------------- 拖放
    def _bind_dnd(self):
        if not HAS_DND:
            return
        try:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<DropEnter>>", self._on_drag_enter)
            self.dnd_bind("<<DropPosition>>", self._on_drag_pos)
            self.dnd_bind("<<DropLeave>>", self._on_drag_leave)
            self.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:  # noqa: BLE001
            pass

    def _on_drag_enter(self, event):
        pid = self.hit(*self._xy(event))
        if pid != self.drop_id:
            self.drop_id = pid
            self.redraw()

    def _on_drag_pos(self, event):
        pid = self.hit(*self._xy(event))
        if pid != self.drop_id:
            self.drop_id = pid
            self.redraw()

    def _on_drag_leave(self, _event):
        if self.drop_id:
            self.drop_id = ""
            self.redraw()

    def _on_drop(self, event):
        x, y = self._xy(event)
        pid = self.hit(x, y)
        self.drop_id = ""
        self.hover_id = ""
        self.redraw()
        files = parse_drop(getattr(event, "data", "") or "")
        if not files:
            return
        target = pid or self.app.cfg.data.get("active_preset", "")
        self.app.handle_files(files, target)
