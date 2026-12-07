# -*- coding: utf-8 -*-
"""Windows 底层通道：PowerShell 调用、打印机枚举、系统路径。"""
import base64
import json
import os
import subprocess
import sys

CREATE_NO_WINDOW = 0x08000000


def is_windows() -> bool:
    return os.name == "nt"


def app_dir() -> str:
    """程序所在目录（打包成 exe 后是 exe 所在目录）。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def data_dir() -> str:
    """配置与历史存放目录。"""
    if is_windows():
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.path.expanduser("~/.config")
    d = os.path.join(base, "DropPrint")
    os.makedirs(d, exist_ok=True)
    return d


def resource_path(rel: str) -> str:
    """打包后资源路径（--add-data 释放到 _MEIPASS）。"""
    base = getattr(sys, "_MEIPASS", app_dir())
    p = os.path.join(base, rel)
    if os.path.exists(p):
        return p
    return os.path.join(app_dir(), rel)


def run_ps(script: str, timeout: int = 180):
    """执行 PowerShell 脚本，返回 (returncode, stdout, stderr)。中文安全。"""
    if not is_windows():
        return 1, "", "not windows"
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        p = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy", "Bypass",
                "-EncodedCommand", encoded,
            ],
            capture_output=True,
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
        )
        out = p.stdout.decode("utf-8", "replace")
        err = p.stderr.decode("utf-8", "replace")
        return p.returncode, out, err
    except subprocess.TimeoutExpired:
        return 1, "", "timeout"
    except Exception as e:  # noqa: BLE001
        return 1, "", str(e)


def list_printers():
    """枚举本机打印机名列表。"""
    ps = (
        "$ErrorActionPreference='SilentlyContinue';"
        "Get-Printer | Select-Object -ExpandProperty Name"
    )
    code, out, _err = run_ps(ps, timeout=25)
    names = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if not names:
        code, out, _err = run_ps(
            "Get-CimInstance Win32_Printer | Select-Object -ExpandProperty Name",
            timeout=25,
        )
        names = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return names


def default_printer() -> str:
    ps = (
        "$p=Get-CimInstance Win32_Printer -Filter \"Default=TRUE\" "
        "| Select-Object -First 1 -ExpandProperty Name; $p"
    )
    _c, out, _e = run_ps(ps, timeout=25)
    for ln in out.splitlines():
        if ln.strip():
            return ln.strip()
    return ""


def list_paper_bins(printer: str = ""):
    """枚举纸盒（进纸箱）名称。"""
    safe = (printer or "").replace("'", "''")
    if safe:
        ps = (
            f"$p = Get-Printer -Name '{safe}' -ErrorAction SilentlyContinue;"
            "$p | Select-Object -ExpandProperty Name"
        )
    else:
        ps = "Get-Printer | Select-Object -First 1 -ExpandProperty Name"
    _c, _o, _e = run_ps(ps, timeout=20)
    return []


def open_with_default(path: str):
    """用系统默认程序打开文件。"""
    try:
        if is_windows():
            os.startfile(path)  # noqa: S606
        else:
            subprocess.Popen(["xdg-open", path])
        return True
    except Exception:  # noqa: BLE001
        return False


def find_xc_pdfbox():
    """查找本机「信创PDF工具箱」类程序的 exe 路径。"""
    if not is_windows():
        return ""
    roots = [
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        os.environ.get("LOCALAPPDATA", ""),
        os.environ.get("APPDATA", ""),
        "C:\\",
        "D:\\",
    ]
    candidates = []
    keys = ["信创", "PDF", "pdf"]
    for r in roots:
        if not r or not os.path.isdir(r):
            continue
        try:
            for name in os.listdir(r):
                if any(k.lower() in name.lower() for k in keys):
                    candidates.append(os.path.join(r, name))
        except Exception:  # noqa: BLE001
            continue
    found = []
    for c in candidates:
        if os.path.isfile(c) and c.lower().endswith(".exe"):
            found.append(c)
            continue
        if os.path.isdir(c):
            for dirpath, _dirnames, filenames in os.walk(c):
                if dirpath.count(os.sep) - c.count(os.sep) > 3:
                    continue
                for f in filenames:
                    if f.lower().endswith(".exe") and (
                        "pdf" in f.lower() or "信创" in f
                    ):
                        found.append(os.path.join(dirpath, f))
    return found[0] if found else ""


def bundled_xcpdf():
    """程序内置的信创 PDF 工具箱网页版路径。"""
    for rel in ("web/xcpdf.html", "xcpdf.html"):
        p = resource_path(rel)
        if os.path.isfile(p):
            return p
    p = os.path.join(app_dir(), "web", "xcpdf.html")
    return p if os.path.isfile(p) else ""


def json_dump(obj, path):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
