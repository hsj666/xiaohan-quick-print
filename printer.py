# -*- coding: utf-8 -*-
"""打印引擎：SumatraPDF 静默打印 + Office/WPS 转 PDF + 页数统计。"""
import copy
import io
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unicodedata
from decimal import Decimal, InvalidOperation, localcontext

from winutil import (
    CREATE_NO_WINDOW,
    app_dir,
    default_printer,
    is_windows,
    powershell_error_text,
    resource_path,
    run_ps,
)

OFFICE_EXT = {
    ".doc", ".docx", ".docm", ".rtf",
    ".xls", ".xlsx", ".xlsm", ".csv",
    ".ppt", ".pptx", ".pps", ".ppsx",
}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff", ".webp"}
PDF_EXT = {".pdf"}
TEXT_EXT = {".txt", ".md", ".log"}
SUMATRA_EXT = OFFICE_EXT | IMAGE_EXT | PDF_EXT | TEXT_EXT | {".epub", ".cbz", ".djvu", ".xps"}

CANDIDATE_SUMATRA = [
    r"C:\Program Files\SumatraPDF\SumatraPDF.exe",
    r"C:\Program Files (x86)\SumatraPDF\SumatraPDF.exe",
    r"C:\Program Files\DropPrint\SumatraPDF.exe",
]


# ---------------------------------------------------------------- 引擎定位
def find_sumatra(config=None) -> str:
    if config:
        p = config.data.get("sumatra_path") or ""
        if p and os.path.isfile(p):
            return p
    for rel in ("engine/SumatraPDF.exe", "SumatraPDF.exe", "engine/sumatrapdf.exe"):
        p = resource_path(rel)
        if os.path.isfile(p):
            return p
    p = os.path.join(app_dir(), "engine", "SumatraPDF.exe")
    if os.path.isfile(p):
        return p
    for p in CANDIDATE_SUMATRA:
        if os.path.isfile(p):
            return p
    return ""


# ---------------------------------------------------------------- 设置串
def build_print_settings(preset: dict) -> str:
    """把方案翻译成 SumatraPDF 的 -print-settings 串。"""
    parts = []

    # 纸张
    paper = preset.get("paper", "A4")
    if paper == "custom":
        w = preset.get("paper_w") or 210
        h = preset.get("paper_h") or 297
        parts.append(f"paper={w}x{h}mm")
    elif paper != "document":
        parts.append(f"paper={paper}")

    # 方向
    orient = preset.get("orientation", "auto")
    if orient == "landscape":
        parts.append("landscape")
    elif orient == "portrait":
        parts.append("portrait")

    # 彩色 / 黑白
    parts.append("color" if preset.get("color") == "color" else "monochrome")

    # 单双面
    duplex = preset.get("duplex", "simplex")
    if duplex in ("duplex", "duplexlong"):
        parts.append("duplexlong")
    elif duplex == "duplexshort":
        parts.append("duplexshort")
    else:
        parts.append("simplex")

    # 缩放
    scale = preset.get("scale", "fit")
    if scale == "noscale":
        parts.append("noscale")
    elif scale == "shrink":
        parts.append("shrink")
    else:
        parts.append("fit")

    # 份数
    copies = _copies(preset)
    # Official syntax is nx, including explicit 1x to override PDF defaults.
    # https://www.sumatrapdfreader.org/docs/Command-line-arguments
    parts.extend([f"{copies}x", "collate"])

    # 页码范围
    pages = (preset.get("pages") or "").strip()
    if pages and pages.lower() not in ("all", "全部"):
        parts.append(pages)

    # 纸盒
    binv = (preset.get("paperbin") or "").strip()
    if binv:
        parts.append(f"bin={binv}")

    # 自定义参数（用户自己加的，原样透传）
    for item in preset.get("custom", []):
        if not item.get("enabled", True):
            continue
        key = (item.get("key") or "").strip()
        val = str(item.get("value") or "").strip()
        if not key:
            continue
        parts.append(f"{key}={val}" if val else key)

    return ",".join(parts)


def paper_sheets(pages: int, preset: dict) -> int:
    """需要多少张纸（双面折半）。"""
    if pages <= 0:
        return 0
    if preset.get("duplex", "simplex") in ("duplex", "duplexlong", "duplexshort"):
        return (pages + 1) // 2
    return pages


# ---------------------------------------------------------------- 页数
def _copies(preset):
    value = str(preset.get("copies", 1)).strip()
    if not re.fullmatch(r"[1-9][0-9]*", value):
        raise ValueError("份数必须是正整数")
    return int(value)


def count_pages(path: str) -> int:
    """Count the same normalized PDF that printing uses; 0 means unknown.

    Text is laid out on A4, images use one page per frame. Office is exported
    by the installed Office application. No estimate is substituted on failure.
    """
    prepared = None
    try:
        prepared = prepare_document(path)
        return prepared.source_pages
    except Exception:
        return 0
    finally:
        if prepared:
            prepared.close()


def count_pdf_pages(path: str) -> int:
    try:
        from pypdf import PdfReader

        r = PdfReader(path)
        if r.is_encrypted:
            try:
                r.decrypt("")
            except Exception:  # noqa: BLE001
                pass
        return len(r.pages)
    except Exception:  # noqa: BLE001
        pass
    try:
        import fitz  # PyMuPDF

        with fitz.open(path) as d:
            return d.page_count
    except Exception:  # noqa: BLE001
        return 0


# ---------------------------------------------------------------- Office 转 PDF
OFFICE_PS = r"""
$ErrorActionPreference = 'Stop'
$src = '{SRC}'
$out = '{OUT}'
$ext = [System.IO.Path]::GetExtension($src).ToLowerInvariant()
if ($ext -match '^\.(docx?|docm|rtf)$') {{
    $kind = 'word'
    $candidates = @('Word.Application', 'KWPS.Application', 'WPS.Application')
}} elseif ($ext -match '^\.(xlsx?|xlsm|csv)$') {{
    $kind = 'excel'
    $candidates = @('Excel.Application', 'KET.Application', 'ET.Application')
}} elseif ($ext -match '^\.(pptx?|ppsx?)$') {{
    $kind = 'powerpoint'
    $candidates = @('PowerPoint.Application', 'KWPP.Application', 'WPP.Application')
}} else {{
    [Console]::Error.WriteLine('XH_OFFICE_UNSUPPORTED')
    exit 2
}}
$created = $false
$success = $false
foreach ($progId in $candidates) {{
    $app = $null
    $document = $null
    $collection = $null
    try {{
        # An earlier provider may have left an incomplete export.
        if (Test-Path -LiteralPath $out) {{ Remove-Item -LiteralPath $out -Force }}
        $app = New-Object -ComObject $progId -ErrorAction Stop
        $created = $true
        # Some WPS versions do not implement these optional properties.
        try {{ $app.AutomationSecurity = 3 }} catch {{}}
        if ($kind -ne 'powerpoint') {{ try {{ $app.Visible = $false }} catch {{}} }}
        try {{ $app.DisplayAlerts = 0 }} catch {{}}
        if ($kind -eq 'word') {{
            $collection = $app.Documents
            $document = $collection.Open($src, $false, $true)
            try {{ $document.ExportAsFixedFormat($out, 17) }} catch {{
                $document.SaveAs([ref]$out, [ref]17)
            }}
        }} elseif ($kind -eq 'excel') {{
            $collection = $app.Workbooks
            $document = $collection.Open($src, 0, $true)
            $document.ExportAsFixedFormat(0, $out)
        }} else {{
            $collection = $app.Presentations
            $document = $collection.Open($src, -1, 0, 0)
            $document.SaveAs($out, 32)
        }}
        $success = (Test-Path -LiteralPath $out) -and ((Get-Item -LiteralPath $out).Length -gt 0)
    }} catch {{
        # Emit a stable error category below, never a script/COM error record.
    }} finally {{
        if ($null -ne $document) {{
            try {{
                if ($kind -eq 'powerpoint') {{ $document.Close() }}
                else {{ $document.Close($false) }}
            }} catch {{}}
            try {{ [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($document) }} catch {{}}
        }}
        if ($null -ne $collection) {{
            try {{ [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($collection) }} catch {{}}
        }}
        if ($null -ne $app) {{
            try {{ $app.Quit() }} catch {{}}
            try {{ [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($app) }} catch {{}}
        }}
    }}
    if ($success) {{ break }}
}}
if ($success) {{ exit 0 }}
if ($created) {{ [Console]::Error.WriteLine('XH_OFFICE_EXPORT_FAILED') }}
else {{ [Console]::Error.WriteLine('XH_OFFICE_COM_UNAVAILABLE') }}
exit 1
"""


def convert_office_to_pdf(path: str, timeout: int = 180):
    """用本机 WPS / Office 把文档转成 PDF，返回 (ok, pdf_path, err)。"""
    if not is_windows():
        return False, "", "非 Windows 环境"
    path = os.path.abspath(os.fspath(path))
    if os.path.splitext(path)[1].lower() not in OFFICE_EXT:
        return False, "", "不支持的 Office 文档格式"
    if not os.path.isfile(path):
        return False, "", "待转换的文档不存在"
    out_dir = None
    success = False
    try:
        out_dir = tempfile.mkdtemp(prefix="dropprint_")
        out = os.path.join(out_dir, "converted.pdf")
        script = OFFICE_PS.format(
            SRC=path.replace("'", "''"), OUT=out.replace("'", "''")
        )
        code, _o, err = run_ps(script, timeout=timeout)
        if code == 0 and os.path.isfile(out) and os.path.getsize(out) > 0:
            success = True
            return True, out, ""
        error = powershell_error_text(err)
        if "超时" in error or "timeout" in error.lower():
            return False, "", (f"文档转换超时（{timeout} 秒）；请检查 Office/WPS 是否有弹窗，"
                               "关闭本次转换打开的文档后重试")
        if any(token in error.lower() for token in
               ("xh_office_com_unavailable", "80040154", "class not registered", "没有注册类")):
            return False, "", ("无法启动 Office/WPS 文档转换组件（COM 未注册或不可用）。"
                               "请安装或修复支持 COM 自动化的桌面版 Office/WPS；"
                               "也可先手动另存为 PDF 后再打印")
        if "PowerShell" in error and any(token in error for token in ("找不到", "无法启动")):
            return False, "", error
        return False, "", ("Office/WPS 未能导出 PDF。请确认文档可正常打开、未加密，"
                           "关闭软件弹窗后重试；也可手动另存为 PDF 后再打印")
    except subprocess.TimeoutExpired:
        return False, "", f"文档转换超时（{timeout} 秒）；请检查 Office/WPS 弹窗后重试"
    except Exception:
        return False, "", "文档转换失败，请检查文档及临时目录的访问权限"
    finally:
        if out_dir and not success:
            shutil.rmtree(out_dir, ignore_errors=True)


# ---------------------------------------------------------------- 规范化、计数及计费
class PreparedDocument:
    """Owned normalized document. close() releases conversion files only."""

    def __init__(self, path, source_pages, temp_dir=None):
        self.path = path
        self.source_pages = source_pages
        self.temp_dir = temp_dir

    def close(self):
        if self.temp_dir:
            shutil.rmtree(self.temp_dir, ignore_errors=True)
            self.temp_dir = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def _text_to_pdf(path, output):
    import fitz

    with open(path, "rb") as source:
        raw = source.read()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("gb18030")
    # Fixed, reproducible layout. Wrap by glyph width and paginate actual lines,
    # including blank lines; CJK font is embedded by MuPDF.
    font = fitz.Font("china-s")
    fontsize, line_height, margin = 10, 15, 36
    width, height = 595, 842
    lines = []
    for original in text.expandtabs(4).splitlines() or [""]:
        current, used = "", 0.0
        for char in original:
            if unicodedata.category(char) == "Cc":
                char = " "
            advance = font.text_length(char, fontsize=fontsize)
            if current and used + advance > width - 2 * margin:
                lines.append(current)
                current, used = "", 0.0
            current += char
            used += advance
        lines.append(current)
    per_page = int((height - 2 * margin) // line_height)
    with fitz.open() as doc:
        for start in range(0, len(lines), per_page):
            page = doc.new_page(width=width, height=height)
            for row, line in enumerate(lines[start:start + per_page]):
                page.insert_text((margin, margin + fontsize + row * line_height),
                                 line, fontname="china-s", fontsize=fontsize)
        doc.save(output)


def _images_to_pdf(path, output):
    import fitz
    from PIL import Image, ImageOps, ImageSequence

    with Image.open(path) as image, fitz.open() as doc:
        for frame in ImageSequence.Iterator(image):
            frame = ImageOps.exif_transpose(frame.copy()).convert("RGBA")
            # Composite transparency onto white, preserving every GIF/TIFF frame.
            canvas = Image.new("RGB", frame.size, "white")
            canvas.paste(frame, mask=frame.getchannel("A"))
            stream = io.BytesIO()
            canvas.save(stream, format="PNG")
            page = doc.new_page(width=595, height=842)
            page.insert_image(page.rect, stream=stream.getvalue(), keep_proportion=True)
        doc.save(output)


def prepare_document(file_path):
    """Normalize supported inputs to PDF; callers own and close the result."""
    file_path = os.path.abspath(file_path)
    if not os.path.isfile(file_path):
        raise ValueError("文件不存在")
    ext = os.path.splitext(file_path)[1].lower()
    temp_dir = None
    work_file = file_path
    try:
        if ext in OFFICE_EXT:
            ok, work_file, error = convert_office_to_pdf(file_path)
            if not ok:
                raise ValueError("文档转换失败：" + error)
            temp_dir = os.path.dirname(work_file)
        elif ext in TEXT_EXT or ext in IMAGE_EXT:
            temp_dir = tempfile.mkdtemp(prefix="dropprint_")
            work_file = os.path.join(temp_dir, "normalized.pdf")
            (_text_to_pdf if ext in TEXT_EXT else _images_to_pdf)(file_path, work_file)
        elif ext not in PDF_EXT:
            # Engine-supported formats may print, but have no reliable count.
            return PreparedDocument(work_file, 0)
        count = count_pdf_pages(work_file)
        if count <= 0:
            raise ValueError("无法准确读取 PDF 页数（文件损坏、加密或为空）")
        return PreparedDocument(work_file, count, temp_dir)
    except Exception:
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)
        raise


def _selected_count(total, preset):
    """Validate supported ranges strictly; preserve explicit repeated pages."""
    filters = []
    ranges = []
    raw = str(preset.get("pages") or "").strip()
    if raw.lower() not in ("", "all", "全部"):
        for token in raw.split(","):
            token = token.strip().lower()
            if token in ("odd", "even"):
                filters.append(token)
            else:
                ranges.append(token)
    unknown = []
    for field in ("paper", "paper_w", "paper_h", "paperbin"):
        if "," in str(preset.get(field, "")):
            unknown.append(field)
    for item in preset.get("custom", []):
        if not item.get("enabled", True):
            continue
        key = str(item.get("key") or "").strip().lower()
        value = str(item.get("value") or "").strip()
        if not key:
            continue
        if key in ("odd", "even") and not value:
            filters.append(key)
        else:
            unknown.append(key)
    if unknown:
        return None, "自定义参数无法可靠计数/计价：" + ", ".join(unknown)
    if len(set(filters)) > 1:
        raise ValueError("不能同时选择 odd 和 even")
    parity = filters[-1] if filters else None
    count = 0
    for token in ranges or [f"1-{total}"]:
        match = re.fullmatch(r"([1-9][0-9]*)(?:\s*-\s*([1-9][0-9]*))?", token)
        if not match:
            raise ValueError("不支持或无效的页范围：" + token)
        first = int(match.group(1))
        last = int(match.group(2) or first)
        if first > total or last > total:
            raise ValueError(f"页范围超出文档的 {total} 页")
        lo, hi = sorted((first, last))
        if parity == "odd":
            count += (hi + 1) // 2 - lo // 2
        elif parity == "even":
            count += hi // 2 - (lo - 1) // 2
        else:
            count += hi - lo + 1
    if count == 0:
        raise ValueError("页范围筛选后没有可打印页面")
    return count, ""


def _price(pages, sheets, preset):
    pricing = preset.get("_pricing")
    if not pricing:
        return None, "未配置价格"
    unit = pricing.get("unit", "sheet")
    if unit not in ("page", "sheet"):
        return None, "计价单位必须是 page 或 sheet"
    try:
        from pricing import rate_value
        price = Decimal(str(rate_value(pricing, preset)))
        if not price.is_finite() or price < 0:
            raise ValueError("invalid price")
        quantity = pages if unit == "page" else sheets
        # Preserve configured decimal precision instead of introducing floats.
        with localcontext() as ctx:
            ctx.prec = max(28, len(price.as_tuple().digits) + len(str(quantity)) + 2)
            return format(price * quantity, "f"), ""
    except (InvalidOperation, ValueError, TypeError):
        return None, "单价必须是有限的非负十进制数"


def _estimate_prepared(prepared, preset):
    copies = _copies(preset)
    if prepared.source_pages <= 0:
        return PrintResult(True, "格式无法准确计数", count_reason="格式无法准确计数")
    selected, reason = _selected_count(prepared.source_pages, preset)
    if selected is None:
        return PrintResult(True, reason, count_reason=reason)
    pages = selected * copies
    sheets = paper_sheets(selected, preset) * copies
    amount, reason = _price(pages, sheets, preset)
    return PrintResult(True, "已计算计划用纸", pages, sheets,
                       amount=amount, count_known=True, billing_reason=reason,
                       source_pages=prepared.source_pages, selected_pages=selected)


def estimate(file_path, preset):
    """No printing. Returns PrintResult with planned counts/amount, or error."""
    try:
        with prepare_document(file_path) as prepared:
            return _estimate_prepared(prepared, preset)
    except Exception as error:
        return PrintResult(False, str(error), count_reason=str(error))


# ---------------------------------------------------------------- 打印执行
class PrintResult:
    def __init__(self, ok, msg="", pages=0, sheets=0, target="", *,
                 amount=None, count_known=False, count_reason="",
                 billing_reason="", source_pages=0, selected_pages=0):
        self.ok = ok
        self.msg = msg
        self.pages = pages
        self.sheets = sheets
        self.target = target
        self.amount = amount
        self.count_known = count_known
        self.billing_known = amount is not None
        self.count_reason = count_reason
        self.billing_reason = billing_reason or (count_reason if amount is None else "")
        self.source_pages = source_pages
        self.selected_pages = selected_pages

    def __repr__(self):
        return f"<PrintResult ok={self.ok} pages={self.pages} {self.msg}>"


def send_to_printer(
    file_path: str,
    preset: dict,
    sumatra: str,
    wait: bool = True,
    timeout: int = 300,
) -> PrintResult:
    """Submit a job and verify the engine exit code (not physical completion).

    wait=False is retained for compatibility, but returns an unconfirmed result
    without a bill. The queue always waits. Counts are planned paper usage.
    """
    prepared = None
    result = PrintResult(False)
    try:
        if not sumatra:
            return PrintResult(False, "没有找到打印引擎 SumatraPDF.exe")
        preset = copy.deepcopy(preset)
        prepared = prepare_document(file_path)
        result = _estimate_prepared(prepared, preset)
        settings = build_print_settings(preset)
        result.target = (preset.get("printer") or "").strip()
        cmd = [sumatra]
        cmd += ["-print-to", result.target] if result.target else ["-print-to-default"]
        cmd += ["-print-settings", settings, "-silent", prepared.path]
        if not wait:
            process = subprocess.Popen(
                cmd, creationflags=CREATE_NO_WINDOW if is_windows() else 0)
            # Keep the normalized input alive until the actual consumer exits.
            owned = prepared
            def reap():
                try:
                    process.wait()
                finally:
                    owned.close()
            threading.Thread(target=reap, daemon=True).start()
            prepared = None
            result.ok = False
            result.msg = "打印进程已启动，尚未确认结果；不计费"
        else:
            process = subprocess.run(
                cmd, capture_output=True, timeout=timeout,
                creationflags=CREATE_NO_WINDOW if is_windows() else 0)
            if process.returncode != 0:
                err = process.stderr or b""
                if isinstance(err, bytes):
                    err = err.decode("utf-8", "replace")
                result.ok = False
                result.msg = f"打印引擎失败（退出码 {process.returncode}）：{err.strip()[:160]}"
            else:
                result.msg = "已发送到打印机"
                if not result.count_known:
                    result.msg += "；" + result.count_reason + "，未计费"
        return result
    except subprocess.TimeoutExpired:
        result.ok = False
        result.msg = "打印引擎等待超时，结果未确认；未计费，请核查队列后再重试"
        return result
    except Exception as error:
        result.ok = False
        result.msg = f"打印失败：{error}"
        return result
    finally:
        if not result.ok:
            result.amount = None
            result.billing_known = False
            result.billing_reason = result.msg
        if prepared:
            prepared.close()


def fallback_shell_print(file_path: str) -> PrintResult:
    """没有 SumatraPDF 时的兜底：交给系统默认「打印」动作。"""
    if not is_windows():
        return PrintResult(False, "非 Windows 环境")
    safe = file_path.replace("'", "''")
    ps = f"Start-Process -FilePath '{safe}' -Verb Print"
    code, _o, err = run_ps(ps, timeout=60)
    if code == 0:
        return PrintResult(True, "已交给系统打印")
    return PrintResult(False, "系统打印失败：" + (err or "")[:120])


class PrintQueue:
    """后台串行打印队列，界面不卡。"""

    def __init__(self):
        self._jobs = []
        self._lock = threading.Lock()
        self._worker = None

    def add(self, file_path, preset, sumatra, on_done):
        with self._lock:
            self._jobs.append((file_path, copy.deepcopy(preset), sumatra, on_done))
            if self._worker is None:
                self._worker = threading.Thread(target=self._run, daemon=True)
                self._worker.start()

    def _run(self):
        while True:
            with self._lock:
                if not self._jobs:
                    # Publish idle under the same lock as add(): a producer can
                    # never leave a job behind a worker that is about to exit.
                    self._worker = None
                    return
                path, preset, sumatra, on_done = self._jobs.pop(0)
            try:
                res = send_to_printer(path, preset, sumatra)
            except Exception as error:
                res = PrintResult(False, f"打印任务异常：{error}")
            try:
                on_done(path, res)
            except Exception:  # noqa: BLE001
                pass
