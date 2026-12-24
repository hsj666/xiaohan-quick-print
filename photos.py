"""普通照片按毫米拼版。每页独立读取原图，预览和打印使用相同的 PDF 坐标。"""
from dataclasses import dataclass
from io import BytesIO
import math
from pathlib import Path

from PIL import Image, ImageOps
import pymupdf as fitz

from idphoto import PT_PER_MM, MARK_WIDTH, _cut_marks, _output, plan_layout, load_photo

SIZES = {"3寸": (50.8, 76.2), "4寸": (76.2, 101.6), "5寸": (88.9, 127), "6寸": (101.6, 152.4), "7寸": (127, 177.8)}
SHEETS = {"A4 拼版": (210, 297), "A3 拼版": (297, 420)}
PHOTO_PAPERS = {"5寸相纸拼版": "5寸", "6寸相纸拼版": "6寸", "7寸相纸拼版": "7寸"}
PAPERS = {**SHEETS, **{name: SIZES[size] for name, size in PHOTO_PAPERS.items()}, "同尺寸相纸": None}


@dataclass(frozen=True)
class PhotoBatch:
    paths: tuple
    size: str
    paper: str
    fill: bool
    copies: int
    orientation: str = "竖版"
    gap_mm: float = 0

    def __post_init__(self):
        if not self.paths:
            raise ValueError("请添加照片。")
        if not 1 <= self.copies <= 99:
            raise ValueError("每张照片请输入 1 到 99 份。")
        if self.orientation not in ("竖版", "横版"):
            raise ValueError("版式请选择竖版或横版。")
        try:
            gap = float(self.gap_mm)
        except (ValueError, TypeError, OverflowError):
            raise ValueError("照片间距请输入 0 到 50 毫米之间的数字。") from None
        if not math.isfinite(gap) or not 0 <= gap <= 50:
            raise ValueError("照片间距请输入 0 到 50 毫米之间的数字。")
        object.__setattr__(self, "gap_mm", gap)

    def layout(self, count=0):
        photo = SIZES[self.size]
        paper = PAPERS[self.paper]
        if self.orientation == "横版":
            paper = (paper[1], paper[0]) if paper else (photo[1], photo[0])
        gap = self.gap_mm
        if self.paper in SHEETS:
            return plan_layout(paper, photo, 5, gap, count)
        if paper and not (
            (photo[0] <= paper[0] and photo[1] <= paper[1]) or
            (photo[0] <= paper[1] and photo[1] <= paper[0])
        ):
            raise ValueError(f"{self.size}照片超出{self.paper}，请减小照片尺寸或更换纸张。")
        # 相纸上自动选择张数更多的方向，小照片可以在单张相纸上拼版。
        return plan_layout(paper or photo, photo, 0, gap, count)

    @property
    def total(self):
        return len(self.paths) * self.copies

    @property
    def pages(self):
        capacity = self.layout().capacity
        return (self.total + capacity - 1) // capacity

    def add_page(self, doc, index, dpi=300, cache=None):
        capacity = self.layout().capacity
        start = index * capacity
        layout = self.layout(min(capacity, self.total - start))
        page = doc.new_page(width=layout.paper_size[0] * PT_PER_MM,
                            height=layout.paper_size[1] * PT_PER_MM)
        if cache is None:
            cache = {}
        for i, (x, y, w, h) in enumerate(layout.boxes):
            path = self.paths[(start + i) // self.copies]
            rect = fitz.Rect(x, y, x + w, y + h) * fitz.Matrix(PT_PER_MM, PT_PER_MM)
            if path in cache:
                page.insert_image(rect, xref=cache[path], keep_proportion=False)
                continue
            try:
                with load_photo(path) as image:
                    if (image.width > image.height) != (w > h):
                        image = image.transpose(Image.Transpose.ROTATE_270)
                    pixels = (round(w * dpi / 25.4), round(h * dpi / 25.4))
                    resize = ImageOps.fit if self.fill else ImageOps.pad
                    tile = resize(image, pixels, method=Image.Resampling.LANCZOS,
                                  **({} if self.fill else {"color": "white"}))
                    buf = BytesIO()
                    tile.save(buf, "JPEG", quality=96, subsampling=0)
            except Exception as error:
                raise ValueError(f"{Path(path).name}：{error}") from error
            cache[path] = page.insert_image(rect, stream=buf.getvalue(), keep_proportion=False)
        if self.paper in SHEETS:
            shape = page.new_shape()
            for line in _cut_marks(layout):
                a, b, c, d = (v * PT_PER_MM for v in line)
                shape.draw_line((a, b), (c, d))
            shape.finish(color=(0.4, 0.4, 0.4), width=MARK_WIDTH * PT_PER_MM)
            shape.commit()
        return page

    def preview(self, index, width, height):
        with fitz.open() as doc:
            page = self.add_page(doc, index, 96)
            scale = min(width / page.rect.width, height / page.rect.height)
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale))
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    def save(self, target):
        if Path(target).resolve() in {Path(p).resolve() for p in self.paths}:
            raise ValueError("请选择其他文件名，避免覆盖原图。")
        with _output(target) as dest, fitz.open() as doc:
            cache = {}
            for index in range(self.pages):
                self.add_page(doc, index, cache=cache)
            doc.save(dest, deflate=True)

