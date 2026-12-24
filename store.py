# -*- coding: utf-8 -*-
"""方案 / 设置 / 打印记录的持久化。"""
import copy
import os
import time
import uuid

from winutil import data_dir, json_dump

CONFIG_PATH = os.path.join(data_dir(), "config.json")

PAPERS = [
    ("A4", "A4  210×297mm"),
    ("A3", "A3  297×420mm"),
    ("A5", "A5  148×210mm"),
    ("A6", "A6  105×148mm"),
    ("B5", "B5  176×250mm"),
    ("Letter", "Letter  8.5×11in"),
    ("Legal", "Legal  8.5×14in"),
    ("Tabloid", "Tabloid  11×17in"),
    ("custom", "自定义尺寸"),
]

DUPLEX = [
    ("simplex", "单面"),
    ("duplexlong", "双面 · 长边翻转"),
    ("duplexshort", "双面 · 短边翻转"),
]

COLORS = [("mono", "黑白"), ("color", "彩色")]

# 卡片配色（方案按钮的颜色）：深色底 + 白字，店里远远一眼认出来
TILE_COLORS = [
    ("深棕", "#4a3423"),
    ("橙", "#f0820f"),
    ("蓝", "#2563eb"),
    ("绿", "#12864f"),
    ("紫", "#6d3fc4"),
    ("红", "#c22f38"),
    ("青", "#0e7c8c"),
    ("石墨", "#3c4354"),
    ("金", "#a5751a"),
    ("玫红", "#a81f63"),
]


def tile_color(preset, index=0):
    """取方案的卡片颜色，没设过就按顺序自动给一个。"""
    c = (preset or {}).get("tile") or ""
    if c:
        return c
    return TILE_COLORS[index % len(TILE_COLORS)][1]
SCALES = [("fit", "适应页面"), ("shrink", "缩小到可打印"), ("noscale", "实际大小 / 100%")]
ORIENT = [("auto", "跟随文档"), ("portrait", "纵向"), ("landscape", "横向")]


def new_preset(name="新方案"):
    return {
        "id": uuid.uuid4().hex[:12],
        "name": name,
        "printer": "",
        "paper": "A4",
        "paper_w": 210,
        "paper_h": 297,
        "orientation": "auto",
        "color": "mono",
        "duplex": "duplexlong",
        "copies": 1,
        "scale": "fit",
        "pages": "",
        "paperbin": "",
        "custom": [],
        "note": "",
        "tile": "",
    }


DEFAULT_CONFIG = {
    "presets": [
        {
            **new_preset("店里默认 · A4 黑白双面"),
            "color": "mono",
            "duplex": "duplexlong",
            "copies": 1,
        },
        {
            **new_preset("彩色单面 · A4"),
            "color": "color",
            "duplex": "simplex",
            "copies": 1,
        },
        {
            **new_preset("A3 海报"),
            "paper": "A3",
            "color": "color",
            "duplex": "simplex",
            "scale": "fit",
        },
    ],
    "active_preset": "",
    "direct_print": True,
    "minimize_after_print": False,
    "always_on_top": True,
    "keep_history": True,
    "history": [],
    "sumatra_path": "",
    "xc_pdf_path": "",
    "last_dir": "",
    "font_size": 10,
    "tile_layout": {"columns": 0, "gap": 14, "width": 240, "height": 0},
    "pricing": {"mono": "0.20", "color": "1.00", "unit": "sheet", "speak": True, "popup": True},
}


class Config:
    def __init__(self, path=CONFIG_PATH):
        self.path = path
        self.data = copy.deepcopy(DEFAULT_CONFIG)
        self.load()
        for i, p in enumerate(self.data.get("presets", [])):
            if not p.get("tile"):
                p["tile"] = TILE_COLORS[i % len(TILE_COLORS)][1]
        if not self.data.get("active_preset") or not self.preset_by_id(
            self.data["active_preset"]
        ):
            self.data["active_preset"] = self.data["presets"][0]["id"]

    # ---------- 读写 ----------
    def load(self):
        if not os.path.exists(self.path):
            return
        try:
            import json

            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                merged = copy.deepcopy(DEFAULT_CONFIG)
                merged.update(raw)
                # 补齐缺省字段
                for p in merged.get("presets", []):
                    base = new_preset(p.get("name", "方案"))
                    base.update(p)
                    p.clear()
                    p.update(base)
                self.data = merged
        except Exception:  # noqa: BLE001
            pass

    def save(self):
        try:
            json_dump(self.data, self.path)
        except Exception:  # noqa: BLE001
            pass

    # ---------- 方案 ----------
    @property
    def presets(self):
        return self.data["presets"]

    def preset_by_id(self, pid):
        for p in self.presets:
            if p["id"] == pid:
                return p
        return None

    def active(self):
        p = self.preset_by_id(self.data.get("active_preset", ""))
        if p is None and self.presets:
            p = self.presets[0]
            self.data["active_preset"] = p["id"]
        return p or new_preset("临时方案")

    def set_active(self, pid):
        if self.preset_by_id(pid):
            self.data["active_preset"] = pid
            self.save()

    def add_preset(self, preset):
        self.presets.append(preset)
        self.save()
        return preset

    def duplicate_preset(self, pid):
        src = self.preset_by_id(pid)
        if not src:
            return None
        cp = copy.deepcopy(src)
        cp["id"] = uuid.uuid4().hex[:12]
        cp["name"] = src["name"] + " 副本"
        self.presets.append(cp)
        self.save()
        return cp

    def remove_preset(self, pid):
        if len(self.presets) <= 1:
            return False
        self.presets[:] = [p for p in self.presets if p["id"] != pid]
        if self.data.get("active_preset") == pid:
            self.data["active_preset"] = self.presets[0]["id"]
        self.save()
        return True

    # ---------- 历史 ----------
    def add_history(self, entry):
        if not self.data.get("keep_history", True):
            return
        entry = dict(entry)
        entry["ts"] = time.strftime("%m-%d %H:%M")
        self.data.setdefault("history", []).insert(0, entry)
        del self.data["history"][60:]
        self.save()

    def clear_history(self):
        self.data["history"] = []
        self.save()


def preset_summary(preset, printer_default=""):
    """一行短摘要：A4 · 黑白 · 双面(长边) · 1份 · 适应页面"""
    paper = preset.get("paper", "A4")
    if preset.get("paper_label"):
        paper = preset["paper_label"]
    elif paper == "document":
        paper = f'{preset.get("paper_w", 210)}×{preset.get("paper_h", 297)}mm'
    if paper == "custom":
        paper = f'{preset.get("paper_w", 210)}×{preset.get("paper_h", 297)}mm'
    color = dict(COLORS).get(preset.get("color", "mono"), "黑白")
    duplex_map = {
        "simplex": "单面",
        "duplexlong": "双面·长边",
        "duplexshort": "双面·短边",
    }
    duplex = duplex_map.get(preset.get("duplex", "simplex"), "单面")
    scale_map = {"fit": "适应", "shrink": "缩小", "noscale": "100%"}
    scale = scale_map.get(preset.get("scale", "fit"), "适应")
    copies = preset.get("copies", 1)
    pr = preset.get("printer") or printer_default or "系统默认打印机"
    parts = [paper, color, duplex]
    if copies and int(copies) != 1:
        parts.append(f"{copies}份")
    parts.append(scale)
    if preset.get("pages"):
        parts.append(f"页 {preset['pages']}")
    return " · ".join(parts) + f"  →  {pr}"
