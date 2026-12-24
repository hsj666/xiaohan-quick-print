"""证件照裁切和拼版。布局坐标均以毫米表示，预览与输出共用同一份布局。"""
import io
import math
import os
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps


PHOTO_SIZES = {
    "一寸": (25, 35),
    "二寸": (35, 49),
    "小一寸": (22, 32),
    "小二寸": (33, 48),
    "大一寸": (33, 48),
    "大二寸": (35, 53),
    "身份证": (26, 32),
    "中国护照": (33, 48),
    "美国签证": (51, 51),
}
PAPER_SIZES = {
    "6寸": (101.6, 152.4),
    "5寸": (88.9, 127),
    "A4": (210, 297),
    "A5": (148, 210),
}
DEFAULT_COUNTS = {"一寸": 9, "二寸": 4}

DPI = 300
MM_PER_INCH = 25.4
PT_PER_MM = 72 / MM_PER_INCH
MARK_WIDTH = 0.12


def default_count(photo_name):
    """返回常用证件照规格的默认张数，其他规格使用自动铺满。"""
    return DEFAULT_COUNTS.get(photo_name, 0)


@dataclass(frozen=True)
class Layout:
    paper_size: tuple[float, float]
    photo_size: tuple[float, float]
    rows: int
    cols: int
    rotated: bool
    boxes: tuple[tuple[float, float, float, float], ...]

    @property
    def count(self):
        return len(self.boxes)

    @property
    def capacity(self):
        return self.rows * self.cols


def _number(value, label, low, high):
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        raise ValueError(f"{label}请输入数字。") from None
    if not low <= number <= high:
        raise ValueError(f"{label}应在 {low} 到 {high} 之间。")
    return number


def _pair(value, label, low, high):
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ValueError(f"请填写完整的{label}。")
    return tuple(_number(v, label, low, high) for v in value)


def plan_layout(paper_size, photo_size, margin, gap, count=0, auto_rotate=True):
    """选择容量较大的整版方向，容量相同保留原方向。0 张表示铺满。"""
    paper = _pair(paper_size, "纸张宽高（毫米）", 10, 500)
    photo = _pair(photo_size, "照片宽高（毫米）", 5, 500)
    margin = _number(margin, "页边距（毫米）", 0, 250)
    gap = _number(gap, "照片间距（毫米）", 0, 500)
    count = _number(count, "照片张数", 0, 10000)
    if not count.is_integer():
        raise ValueError("照片张数应为整数，填 0 可铺满整张纸。")
    if 2 * margin >= min(paper):
        raise ValueError("页边距过大，请减小页边距或更换纸张。")

    def grid(w, h):
        # 加入微小容差，以免浮点误差丢掉刚好容纳的最后一行或列。
        rows = math.floor((paper[1] - 2 * margin + gap + 1e-9) / (h + gap))
        cols = math.floor((paper[0] - 2 * margin + gap + 1e-9) / (w + gap))
        return rows, cols

    w, h = photo
    rows, cols = grid(w, h)
    rotated = False
    if auto_rotate:
        new_rows, new_cols = grid(h, w)
        if new_rows * new_cols > rows * cols:
            rows, cols = new_rows, new_cols
            w, h = h, w
            rotated = True
    capacity = rows * cols
    if not capacity:
        raise ValueError("纸张可用区域放不下照片，请调整尺寸或页边距。")
    if count > capacity:
        raise ValueError(f"当前纸张最多可排 {capacity} 张，请减少张数或调整布局。")
    count = int(count) or capacity

    # 未铺满时将实际区域居中，末行与上方各列对齐，方便整版裁切。
    used_cols, used_rows = min(cols, count), math.ceil(count / cols)
    left = (paper[0] - used_cols * w - (used_cols - 1) * gap) / 2
    top = (paper[1] - used_rows * h - (used_rows - 1) * gap) / 2
    boxes = tuple((left + (i % cols) * (w + gap), top + (i // cols) * (h + gap), w, h)
                  for i in range(count))
    return Layout(paper, photo, rows, cols, rotated, boxes)


def load_photo(path, *, keep_alpha=False):
    """按相机方向还原首帧。证件照换底可保留原始透明通道。"""
    try:
        with Image.open(path) as source:
            if source.width * source.height > 60_000_000:
                raise ValueError("照片超过 6000 万像素，请先缩小原图。")
            image = ImageOps.exif_transpose(source)
    except (Image.DecompressionBombError, MemoryError):
        raise ValueError("照片过大，请先缩小原图再导入。") from None
    except (OSError, SyntaxError) as exc:
        raise ValueError("无法读取照片，请检查文件是否存在、图片是否完整。") from exc
    if "A" in image.getbands() or "transparency" in image.info:
        rgba = image.convert("RGBA")
        if keep_alpha and rgba.getextrema()[3][0] < 255:
            return rgba
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    elif image.mode != "RGB":
        image = image.convert("RGB")
    return image


def _pixels(size, dpi):
    return tuple(max(1, round(mm * dpi / MM_PER_INCH)) for mm in size)


def crop_photo(image, photo_size, rotation=0, zoom=1.0, center=(0.5, 0.5), *, mask=None, background=None):
    """先顺时针旋转，再等比裁切。center 在可平移范围内取 0–1，0.5 居中。"""
    if not isinstance(image, Image.Image) or min(image.size) <= 0:
        raise ValueError("请先导入照片。")
    size = _pair(photo_size, "照片宽高（毫米）", 5, 500)
    zoom = _number(zoom, "放大倍数", 1, 20)
    x, y = _pair(center, "裁切位置", 0, 1)
    if not isinstance(rotation, (int, float)) or rotation % 90:
        raise ValueError("旋转角度必须是 90 度的整数倍。")
    rotation %= 360
    if rotation:
        transpose = {90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180,
                     270: Image.Transpose.ROTATE_90}
        image = image.transpose(transpose[rotation])
        if mask is not None:
            mask = mask.transpose(transpose[rotation])

    # 在原始像素坐标中只裁一次，保留小数边界，避免缩放或拖动时失真。
    scale = min(image.width / size[0], image.height / size[1]) / zoom
    w, h = min(image.width, size[0] * scale), min(image.height, size[1] * scale)
    left, top = (image.width - w) * x, (image.height - h) * y
    box = left, top, min(left + w, image.width), min(top + h, image.height)
    cropped = image.resize(_pixels(size, DPI), Image.Resampling.LANCZOS, box=box,
                           reducing_gap=3.0)
    if cropped.mode == "RGBA":
        # 透明原图直接使用已有的透明度，保留半透明发丝。
        canvas = Image.new("RGB", cropped.size, background or "white")
        canvas.paste(cropped, mask=cropped.getchannel("A"))
        cropped = canvas
    elif background is not None:
        if mask is None:
            raise ValueError("请等待人像识别完成。")
        # 按相同的原图比例裁切模型蒙版，避免为大图分配整张等大的蒙版。
        mask_box = tuple(min(dim, coord / src * dim)
                         for coord, src, dim in zip(box, image.size * 2, mask.size * 2))
        alpha = mask.resize(cropped.size, Image.Resampling.BICUBIC, box=mask_box)
        from photo_background import replace_background
        cropped = replace_background(cropped, alpha, background, mask.info.get("old_background"))
    cropped.info.clear()
    return cropped


def _cut_marks(layout):
    """只在拼版外侧画裁切线，间距为零也不会压到照片上。"""
    xs = {round(v, 8) for x, _, w, _ in layout.boxes for v in (x, x + w)}
    ys = {round(v, 8) for _, y, _, h in layout.boxes for v in (y, y + h)}
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    if top > 0.5:
        length = min(2.5, top)
        for x in sorted(xs):
            yield x, top - length, x, top - 0.25
            yield x, bottom + 0.25, x, bottom + length
    if left > 0.5:
        length = min(2.5, left)
        for y in sorted(ys):
            yield left - length, y, left - 0.25, y
            yield right + 0.25, y, right + length, y


def _tile(cropped, layout):
    return cropped.transpose(Image.Transpose.ROTATE_270) if layout.rotated else cropped


def render_sheet(cropped, layout, marks=True, dpi=DPI):
    """按目标分辨率渲染整页，取整每个边界，避免间距误差随行列累积。"""
    dpi = _number(dpi, "分辨率（DPI）", 1, 1200)
    size = _pixels(layout.paper_size, dpi)
    if size[0] * size[1] > 40_000_000:
        raise ValueError("输出图像过大，请降低分辨率或更换纸张。")
    sheet = Image.new("RGB", size, "white")
    sheet.info["dpi"] = (dpi, dpi)
    tile = _tile(cropped, layout)
    cache = {}
    px = dpi / MM_PER_INCH
    for x, y, w, h in layout.boxes:
        left, top = round(x * px), round(y * px)
        target = max(1, round((x + w) * px) - left), max(1, round((y + h) * px) - top)
        if target not in cache:
            cache[target] = tile if tile.size == target else tile.resize(target, Image.Resampling.LANCZOS)
        sheet.paste(cache[target], (left, top))
    if marks:
        draw = ImageDraw.Draw(sheet)
        for line in _cut_marks(layout):
            draw.line(tuple(round(v * px) for v in line), fill="#666666",
                      width=max(1, round(MARK_WIDTH * px)))
    return sheet


@contextmanager
def _output(path):
    """在同一目录写完再替换，导出失败时保留原文件。"""
    with tempfile.NamedTemporaryFile(dir=Path(path).parent, delete=False) as tmp:
        name = tmp.name
    try:
        yield name
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def save_jpeg(path, cropped, layout, marks=True):
    sheet = render_sheet(cropped, layout, marks)
    return save_photo(path, sheet)


def save_photo(path, photo):
    with _output(path) as dest:
        photo.save(dest, "JPEG", dpi=(DPI, DPI), quality=96, subsampling=0)
    return path


def save_pdf(path, cropped, layout, marks=True):
    """按毫米生成 PDF，整页复用同一份无损照片，裁切标记保留为矢量。"""
    import pymupdf as fitz

    tile = _tile(cropped, layout)
    buf = io.BytesIO()
    tile.save(buf, "PNG")
    with _output(path) as dest, fitz.open() as doc:
        page = doc.new_page(width=layout.paper_size[0] * PT_PER_MM,
                            height=layout.paper_size[1] * PT_PER_MM)
        xref = 0
        for x, y, w, h in layout.boxes:
            rect = fitz.Rect(x * PT_PER_MM, y * PT_PER_MM,
                             (x + w) * PT_PER_MM, (y + h) * PT_PER_MM)
            if xref:
                page.insert_image(rect, xref=xref, keep_proportion=False)
            else:
                xref = page.insert_image(rect, stream=buf.getvalue(), keep_proportion=False)
        if marks:
            shape = page.new_shape()
            for line in _cut_marks(layout):
                x0, y0, x1, y1 = (v * PT_PER_MM for v in line)
                shape.draw_line((x0, y0), (x1, y1))
            shape.finish(color=(0.4, 0.4, 0.4), width=MARK_WIDTH * PT_PER_MM)
            shape.commit()
        doc.save(dest, deflate=True)
    return path
