# -*- coding: utf-8 -*-
"""界面公共层：配色、字体、控件工厂、拖放解析。"""
import os
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont


def ui_font_size(data):
    """读取可兼容旧配置的基准字号（10 为原始大小）。"""
    try:
        return max(8, min(20, int(data.get("font_size", 10))))
    except (ValueError, TypeError, OverflowError):
        return 10


def apply_ui_preferences(root, cfg):
    """在构建主界面后调用；缩放现有及后续映射控件，兼容固定 font 元组。

    可重复调用，不累积缩放。Canvas 自绘文字由控件按 root._ui_scale 绘制。
    cfg 可以是 Config，也可以是配置字典。
    """
    root = root._root()
    data = getattr(cfg, "data", cfg)
    root._ui_scale = ui_font_size(data) / 10.0
    if not hasattr(root, "_ui_fonts"):
        root._ui_fonts = {}

        def mapped(event):
            _scale_widget_fonts(root, event.widget)
        root.bind_all("<Map>", mapped, add="+")
    for base, managed in root._ui_fonts.items():
        managed.configure(size=_scaled_size(base[1], root._ui_scale))
    _scale_widget_fonts(root, root)
    style = ttk.Style(root)
    for name, size, weight in (
        (".", 10, "normal"), ("TLabel", 10, "normal"),
        ("Card.TLabel", 10, "normal"), ("Muted.TLabel", 9, "normal"),
        ("CardMuted.TLabel", 9, "normal"), ("H1.TLabel", 15, "bold"),
        ("H2.TLabel", 11, "bold"), ("TButton", 10, "normal"),
        ("Accent.TButton", 10, "bold"), ("Ghost.TButton", 9, "normal"),
        ("TCheckbutton", 10, "normal"), ("Card.TCheckbutton", 10, "normal"),
        ("TRadiobutton", 10, "normal"), ("Treeview", 9, "normal"),
        ("Treeview.Heading", 9, "bold"), ("TNotebook.Tab", 9, "normal"),
    ):
        style.configure(name, font=font(_scaled_size(size, root._ui_scale), weight))
    style.configure("Treeview", rowheight=round(28 * root._ui_scale))
    root.option_add("*TCombobox*Listbox.font", font(round(10 * root._ui_scale)))


def _scaled_size(size, scale):
    return (1 if size >= 0 else -1) * max(1, round(abs(size) * scale))


def _scale_widget_fonts(root, widget):
    try:
        if "font" in widget.keys():
            current = str(widget.cget("font"))
            if current and current not in {str(f) for f in root._ui_fonts.values()}:
                info = tkfont.Font(root=root, font=current).actual()
                base = (info["family"], info["size"], info["weight"],
                        info["slant"], info["underline"], info["overstrike"])
                if base not in root._ui_fonts:
                    info["size"] = _scaled_size(base[1], root._ui_scale)
                    root._ui_fonts[base] = tkfont.Font(root=root, **info)
                widget.configure(font=root._ui_fonts[base])
        for child in widget.winfo_children():
            _scale_widget_fonts(root, child)
    except (tk.TclError, AttributeError):
        pass

# ------------------------------------------------------------------ 配色
BG = "#171920"
CARD = "#22252e"
CARD2 = "#2a2e39"
BORDER = "#343945"
TEXT = "#e9ecf3"
MUTED = "#939aad"
ACCENT = "#4f8cff"
ACCENT_D = "#3a6fd8"
OK = "#2fbf71"
WARN = "#ffa23a"
ERR = "#ff5f5f"

FONT = "Microsoft YaHei UI"
FONT_FALLBACK = "Microsoft YaHei"
# Windows 之外的兜底(仅用于本机渲染预览,不影响 Windows 上的 YaHei 首选)
FONT_OTHERS = ("Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Zen Hei",
               "PingFang SC", "Heiti SC", "SimHei")


def font(size=10, weight="normal"):
    return (FONT, size, weight)


def pick_font(root):
    global FONT
    try:
        fams = set(root.tk.call("font", "families"))
        if FONT in fams:
            pass
        elif FONT_FALLBACK in fams:
            FONT = FONT_FALLBACK
        else:
            FONT = next((f for f in FONT_OTHERS if f in fams), "TkDefaultFont")
    except Exception:  # noqa: BLE001
        FONT = "TkDefaultFont"
    return FONT


# ------------------------------------------------------------------ 样式
def apply_theme(root):
    pick_font(root)
    root.configure(bg=BG)
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass

    st.configure(".", background=BG, foreground=TEXT, font=font(10))
    st.configure("TFrame", background=BG)
    st.configure("Card.TFrame", background=CARD)
    st.configure("Card2.TFrame", background=CARD2)

    st.configure("TLabel", background=BG, foreground=TEXT, font=font(10))
    st.configure("Card.TLabel", background=CARD, foreground=TEXT, font=font(10))
    st.configure("Muted.TLabel", background=BG, foreground=MUTED, font=font(9))
    st.configure("CardMuted.TLabel", background=CARD, foreground=MUTED, font=font(9))
    st.configure("H1.TLabel", background=BG, foreground=TEXT, font=font(15, "bold"))
    st.configure("H2.TLabel", background=CARD, foreground=TEXT, font=font(11, "bold"))

    st.configure(
        "TButton",
        background=CARD2,
        foreground=TEXT,
        borderwidth=0,
        focusthickness=0,
        padding=(14, 8),
        font=font(10),
    )
    st.map(
        "TButton",
        background=[("active", BORDER), ("pressed", "#3d4350")],
        foreground=[("disabled", "#5b6274")],
    )
    st.configure(
        "Accent.TButton",
        background=ACCENT,
        foreground="#ffffff",
        borderwidth=0,
        padding=(16, 9),
        font=font(10, "bold"),
    )
    st.map("Accent.TButton", background=[("active", ACCENT_D), ("pressed", "#2f5fbe")])

    st.configure(
        "Ghost.TButton",
        background=CARD,
        foreground=MUTED,
        borderwidth=0,
        padding=(10, 6),
        font=font(9),
    )
    st.map("Ghost.TButton", background=[("active", CARD2)], foreground=[("active", TEXT)])

    st.configure(
        "TCombobox",
        fieldbackground=CARD2,
        background=CARD2,
        foreground=TEXT,
        arrowcolor=MUTED,
        borderwidth=0,
        padding=6,
    )
    st.map(
        "TCombobox",
        fieldbackground=[("readonly", CARD2)],
        foreground=[("readonly", TEXT)],
        selectbackground=[("readonly", CARD2)],
        selectforeground=[("readonly", TEXT)],
    )

    st.configure("TEntry", fieldbackground=CARD2, foreground=TEXT, borderwidth=0,
                 insertcolor=TEXT, padding=6)
    st.configure("TSpinbox", fieldbackground=CARD2, foreground=TEXT, borderwidth=0,
                 arrowcolor=MUTED, padding=5)

    st.configure(
        "TCheckbutton",
        background=BG,
        foreground=TEXT,
        font=font(10),
        focuscolor=BG,
    )
    st.map("TCheckbutton", background=[("active", BG)], foreground=[("active", TEXT)])
    st.configure(
        "Card.TCheckbutton",
        background=CARD,
        foreground=TEXT,
        font=font(10),
        focuscolor=CARD,
    )
    st.map("Card.TCheckbutton", background=[("active", CARD)])

    st.configure("TRadiobutton", background=CARD, foreground=TEXT, font=font(10),
                 focuscolor=CARD)
    st.map("TRadiobutton", background=[("active", CARD)])

    st.configure(
        "Treeview",
        background=CARD,
        fieldbackground=CARD,
        foreground=TEXT,
        borderwidth=0,
        rowheight=28,
        font=font(9),
    )
    st.configure(
        "Treeview.Heading",
        background=CARD2,
        foreground=MUTED,
        borderwidth=0,
        font=font(9, "bold"),
    )
    st.map("Treeview", background=[("selected", CARD2)], foreground=[("selected", TEXT)])
    st.map("Treeview.Heading", background=[("active", CARD2)])

    st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 0))
    st.configure(
        "TNotebook.Tab",
        background=BG,
        foreground=MUTED,
        padding=(14, 8),
        font=font(9),
        borderwidth=0,
    )
    st.map(
        "TNotebook.Tab",
        background=[("selected", CARD)],
        foreground=[("selected", ACCENT)],
        expand=[("selected", (0, 0, 0, 0))],
    )
    st.configure("TSeparator", background=BORDER)
    st.configure("Vertical.TScrollbar", background=CARD2, troughcolor=BG,
                 borderwidth=0, arrowcolor=MUTED)
    st.configure("TProgressbar", background=ACCENT, troughcolor=CARD2, borderwidth=0)
    main = root._root()
    if hasattr(main, "_ui_scale"):
        apply_ui_preferences(main, {"font_size": round(main._ui_scale * 10)})
    return st


# ------------------------------------------------------------------ 拖放解析
def parse_drop(data: str):
    """解析 tkdnd 的 event.data，返回文件路径列表。"""
    if not data:
        return []
    paths = []
    buf = ""
    in_brace = False
    for ch in data:
        if ch == "{":
            in_brace = True
            buf = ""
        elif ch == "}":
            in_brace = False
            if buf:
                paths.append(buf)
            buf = ""
        elif ch == " " and not in_brace:
            if buf:
                paths.append(buf)
            buf = ""
        else:
            buf += ch
    if buf:
        paths.append(buf)
    out = []
    for p in paths:
        p = p.strip().strip('"')
        if p and os.path.exists(p):
            out.append(os.path.normpath(p))
    return out


# ------------------------------------------------------------------ 控件工厂
class HoverButton(tk.Label):
    """扁平按钮，带 hover 效果（tk 原生更可控）。"""

    def __init__(self, master, text, command=None, bg=CARD2, fg=TEXT,
                 hover=BORDER, pad=(14, 8), f=None, **kw):
        super().__init__(
            master,
            text=text,
            bg=bg,
            fg=fg,
            padx=pad[0],
            pady=pad[1],
            font=f or font(10),
            cursor="hand2",
            **kw,
        )
        self._bg = bg
        self._hover = hover
        self._cmd = command
        self.bind("<Enter>", lambda _e: self.configure(bg=self._hover))
        self.bind("<Leave>", lambda _e: self.configure(bg=self._bg))
        self.bind("<Button-1>", self._click)

    def _click(self, _e):
        if self._cmd:
            self._cmd()


def round_rect(canvas, x1, y1, x2, y2, r=12, **kw):
    """圆角矩形（Canvas 用）。"""
    pts = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, **kw)


def center_on(root, win):
    """弹窗摆在主窗中间；主窗不在就用屏幕居中。"""
    try:
        win.update_idletasks()
        g = win.geometry()
        size = g.split("+")[0]
        try:
            w, h = [int(v) for v in size.split("x")]
        except (TypeError, ValueError):
            w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        w = max(w, win.winfo_reqwidth())
        h = max(h, win.winfo_reqheight())
        if root is not None and root.winfo_ismapped():
            x = root.winfo_rootx() + (root.winfo_width() - w) // 2
            y = root.winfo_rooty() + max(0, (root.winfo_height() - h) // 3)
        else:
            x = (win.winfo_screenwidth() - w) // 2
            y = (win.winfo_screenheight() - h) // 3
        x = max(10, min(x, win.winfo_screenwidth() - w - 10))
        y = max(10, min(y, win.winfo_screenheight() - h - 40))
        win.geometry(f"{w}x{h}+{x}+{y}")
    except Exception:  # noqa: BLE001
        pass


def inherit_topmost(root, win):
    """主窗勾了「总在最前」时，弹窗也跟着置顶，别被主窗压住看不见。"""
    try:
        if root is not None and bool(int(root.attributes("-topmost"))):
            win.attributes("-topmost", True)
    except Exception:  # noqa: BLE001
        try:
            if root is not None and root.attributes("-topmost"):
                win.attributes("-topmost", True)
        except Exception:  # noqa: BLE001
            pass


def toast(root, text, kind="info", ms=2600):
    """右下角轻提示。"""
    color = {"info": ACCENT, "ok": OK, "warn": WARN, "err": ERR}.get(kind, ACCENT)
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    try:
        win.attributes("-topmost", True)
    except tk.TclError:
        pass
    frame = tk.Frame(win, bg=CARD, highlightbackground=color,
                     highlightthickness=1)
    frame.pack(fill="both", expand=True)
    tk.Label(frame, text=text, bg=CARD, fg=TEXT, font=font(10),
             padx=18, pady=12, justify="left", wraplength=420).pack()
    win.update_idletasks()
    sw = win.winfo_screenwidth()
    sh = win.winfo_screenheight()
    w = win.winfo_width()
    h = win.winfo_height()
    win.geometry(f"+{sw - w - 40}+{sh - h - 90}")
    win.after(ms, lambda: _safe_destroy(win))


def _safe_destroy(w):
    try:
        w.destroy()
    except Exception:  # noqa: BLE001
        pass
