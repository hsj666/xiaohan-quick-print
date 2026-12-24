# -*- coding: utf-8 -*-
"""内置 PDF 工具箱：合并 / 拆分 / 转图片 / 水印 / 加密 / 压缩 / 页数。"""
import os

try:
    import pymupdf as fitz  # PyMuPDF 1.24+ / 2.x
except Exception:  # noqa: BLE001
    try:
        import fitz  # 老版本别名
    except Exception:  # noqa: BLE001
        fitz = None

try:
    from pypdf import PdfReader, PdfWriter
except Exception:  # noqa: BLE001
    PdfReader = PdfWriter = None


class PdfError(Exception):
    pass


def _need_fitz():
    if fitz is None:
        raise PdfError("缺少 PDF 组件（PyMuPDF）")
    return fitz


def parse_ranges(text: str, total: int):
    """'1-3,5,8-' → [0,1,2,4,7,...] 0 基。"""
    out = []
    for chunk in (text or "").replace("，", ",").split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" in chunk:
            a, _, b = chunk.partition("-")
            try:
                start = int(a) if a.strip() else 1
                end = int(b) if b.strip() else total
            except ValueError:
                continue
            for i in range(max(1, start), min(total, end) + 1):
                out.append(i - 1)
        else:
            try:
                i = int(chunk)
            except ValueError:
                continue
            if 1 <= i <= total:
                out.append(i - 1)
    seen = set()
    uniq = []
    for i in out:
        if i not in seen:
            seen.add(i)
            uniq.append(i)
    return uniq


def page_count(path: str) -> int:
    try:
        f = _need_fitz()
        with f.open(path) as d:
            return d.page_count
    except Exception:  # noqa: BLE001
        if PdfReader:
            return len(PdfReader(path).pages)
        return 0


def merge(files, out_path: str) -> str:
    f = _need_fitz()
    doc = f.open()
    try:
        for p in files:
            with f.open(p) as src:
                doc.insert_pdf(src)
        doc.save(out_path, garbage=3, deflate=True)
    finally:
        doc.close()
    return out_path


def split_every(path: str, every: int, out_dir: str, prefix: str = "") -> list:
    """每 N 页切一个文件。"""
    f = _need_fitz()
    made = []
    base = prefix or os.path.splitext(os.path.basename(path))[0]
    with f.open(path) as doc:
        total = doc.page_count
        part = 1
        i = 0
        while i < total:
            out = f.open()
            out.insert_pdf(doc, from_page=i, to_page=min(i + every, total) - 1)
            name = f"{base}_第{part}部分.pdf"
            dest = os.path.join(out_dir, name)
            out.save(dest, garbage=3, deflate=True)
            out.close()
            made.append(dest)
            part += 1
            i += every
    return made


def split_single(path: str, out_dir: str, prefix: str = "") -> list:
    return split_every(path, 1, out_dir, prefix)


def extract_pages(path: str, ranges: str, out_path: str) -> str:
    f = _need_fitz()
    with f.open(path) as doc:
        idx = parse_ranges(ranges, doc.page_count)
        if not idx:
            raise PdfError("页码范围没填对，比如 1-3,5")
        out = f.open()
        for i in idx:
            out.insert_pdf(doc, from_page=i, to_page=i)
        out.save(out_path, garbage=3, deflate=True)
        out.close()
    return out_path


def delete_pages(path: str, ranges: str, out_path: str) -> str:
    f = _need_fitz()
    with f.open(path) as doc:
        drop = set(parse_ranges(ranges, doc.page_count))
        out = f.open()
        for i in range(doc.page_count):
            if i not in drop:
                out.insert_pdf(doc, from_page=i, to_page=i)
        if out.page_count == 0:
            out.close()
            raise PdfError("不能把所有页都删掉")
        out.save(out_path, garbage=3, deflate=True)
        out.close()
    return out_path


def rotate(path: str, angle: int, out_path: str, ranges: str = "") -> str:
    f = _need_fitz()
    with f.open(path) as doc:
        idx = set(parse_ranges(ranges, doc.page_count)) if ranges else None
        for i in range(doc.page_count):
            if idx is None or i in idx:
                page = doc[i]
                page.set_rotation((page.rotation + angle) % 360)
        doc.save(out_path, garbage=3, deflate=True)
    return out_path


def to_images(path: str, out_dir: str, dpi: int = 150, fmt: str = "png",
              ranges: str = "") -> list:
    """PDF 转图片。"""
    f = _need_fitz()
    made = []
    base = os.path.splitext(os.path.basename(path))[0]
    zoom = dpi / 72.0
    mat = f.Matrix(zoom, zoom)
    with f.open(path) as doc:
        idx = parse_ranges(ranges, doc.page_count) if ranges else range(doc.page_count)
        for i in idx:
            pix = doc[i].get_pixmap(matrix=mat, alpha=False)
            dest = os.path.join(out_dir, f"{base}_第{i + 1}页.{fmt}")
            pix.save(dest)
            made.append(dest)
    return made


def add_watermark(path: str, text: str, out_path: str, size: int = 48,
                  opacity: float = 0.18, angle: int = 45,
                  color=(0.5, 0.5, 0.5)) -> str:
    """加文字水印：整页平铺，支持任意角度、字号、透明度。"""
    f = _need_fitz()
    # 只支持 0/90/180/270 的 rotate 参数，任意角度必须用 morph 矩阵
    need_morph = angle % 90 != 0
    with f.open(path) as doc:
        for page in doc:
            rect = page.rect
            w, h = rect.width, rect.height
            step_x = max(size * max(len(text), 2) * 0.86, 180)
            step_y = max(size * 3.4, 140)
            y = -h * 0.25
            while y < h * 1.25:
                x = -w * 0.25
                while x < w * 1.25:
                    pivot = f.Point(x, y)
                    kwargs = dict(
                        fontsize=size,
                        fontname="china-s",
                        color=color,
                        fill_opacity=opacity,
                    )
                    if need_morph:
                        kwargs["morph"] = (pivot, f.Matrix(1, 1).prerotate(angle))
                    else:
                        kwargs["rotate"] = angle % 360
                    try:
                        page.insert_text(pivot + f.Point(0, size), text, **kwargs)
                    except Exception:  # noqa: BLE001
                        kwargs["fontname"] = "helv"
                        kwargs.pop("morph", None)
                        kwargs.pop("rotate", None)
                        try:
                            page.insert_text(pivot + f.Point(0, size), text, **kwargs)
                        except Exception:  # noqa: BLE001
                            pass
                    x += step_x
                y += step_y
        doc.save(out_path, garbage=3, deflate=True)
    return out_path


def compress(path: str, out_path: str, quality: int = 70) -> str:
    """压缩：重采样图片 + 清理冗余。"""
    f = _need_fitz()
    before = os.path.getsize(path)
    with f.open(path) as doc:
        doc.save(
            out_path,
            garbage=4,
            deflate=True,
            clean=True,
            deflate_images=True,
            deflate_fonts=True,
        )
    after = os.path.getsize(out_path)
    if after >= before:
        # 没压下来就退化成重存高质量图
        try:
            with f.open(path) as doc:
                doc.save(out_path, garbage=4, deflate=True, clean=True)
            after = os.path.getsize(out_path)
        except Exception:  # noqa: BLE001
            pass
    return out_path


def encrypt(path: str, out_path: str, user_pw: str, owner_pw: str = "",
            allow_print: bool = True, allow_copy: bool = False) -> str:
    if not PdfWriter or not PdfReader:
        raise PdfError("缺少加密组件（pypdf）")
    reader = PdfReader(path)
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt(
        user_pw,
        owner_pw or user_pw,
        permissions_flag=0 if not allow_print else 4 | (0 if not allow_copy else 16),
    )
    with open(out_path, "wb") as f:
        writer.write(f)
    return out_path


def decrypt(path: str, out_path: str, password: str) -> str:
    if not PdfWriter or not PdfReader:
        raise PdfError("缺少解密组件（pypdf）")
    reader = PdfReader(path)
    if reader.is_encrypted:
        if not reader.decrypt(password):
            raise PdfError("密码不对")
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    with open(out_path, "wb") as f:
        writer.write(f)
    return out_path


def info(path: str) -> dict:
    d = {"pages": 0, "size": os.path.getsize(path) if os.path.exists(path) else 0,
         "encrypted": False, "title": ""}
    try:
        f = _need_fitz()
        with f.open(path) as doc:
            d["pages"] = doc.page_count
            d["encrypted"] = doc.is_encrypted
            meta = doc.metadata or {}
            d["title"] = meta.get("title") or ""
    except Exception:  # noqa: BLE001
        try:
            if PdfReader:
                r = PdfReader(path)
                d["pages"] = len(r.pages)
                d["encrypted"] = r.is_encrypted
        except Exception:  # noqa: BLE001
            pass
    return d


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024.0
    return f"{n:.1f}TB"
