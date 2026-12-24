# -*- coding: utf-8 -*-
"""核心逻辑自检：打印参数生成、页数统计、PDF 工具箱各功能。"""
import os
import shutil
import sys
import traceback

OUT = []


def check(name, fn):
    try:
        fn()
        OUT.append(f"PASS  {name}")
        return True
    except Exception as e:  # noqa: BLE001
        OUT.append(f"FAIL  {name}  -> {type(e).__name__}: {e}")
        OUT.append("      " + traceback.format_exc().splitlines()[-2].strip())
        return False


WORK = os.path.join(os.getcwd(), "_test")
shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK, exist_ok=True)


def make_pdf(path, pages, text="测试"):
    import pymupdf

    d = pymupdf.open()
    for i in range(pages):
        pg = d.new_page(width=595, height=842)
        pg.insert_text((72, 100), f"{text} page {i + 1}", fontsize=20)
    d.save(path)
    d.close()


# ---------------------------------------------------------------- 打印参数
def t_settings_basic():
    import printer
    import store

    p = store.new_preset("t")
    p.update({"paper": "A4", "color": "mono", "duplex": "duplexlong",
              "copies": 2, "scale": "fit", "paperbin": "", "pages": ""})
    s = printer.build_print_settings(p)
    for token in ("paper=A4", "monochrome", "duplexlong", "2x", "fit"):
        assert token in s, f"缺 {token}：{s}"


def t_settings_color_simplex():
    import printer
    import store

    p = store.new_preset("t")
    p.update({"paper": "A3", "color": "color", "duplex": "simplex",
              "copies": 1, "scale": "noscale"})
    s = printer.build_print_settings(p)
    for token in ("paper=A3", "color", "simplex", "noscale"):
        assert token in s, f"缺 {token}：{s}"


def t_settings_custom_size():
    import printer
    import store

    p = store.new_preset("t")
    p.update({"paper": "custom", "paper_w": 100, "paper_h": 150})
    s = printer.build_print_settings(p)
    assert "paper=100" in s and "150mm" in s, s


def t_settings_custom_params():
    import printer
    import store

    p = store.new_preset("t")
    p["custom"] = [
        {"key": "odd", "value": "", "enabled": True},
        {"key": "copies", "value": "3", "enabled": True},
        {"key": "even", "value": "", "enabled": False},
    ]
    s = printer.build_print_settings(p)
    assert "odd" in s and "copies=3" in s
    assert "even" not in s, "禁用项不应生效"


def t_page_range():
    import printer
    import store

    p = store.new_preset("t")
    p["pages"] = "1-3,5"
    s = printer.build_print_settings(p)
    assert "1-3,5" in s, s


def t_sheets():
    import printer

    assert printer.paper_sheets(5, {"duplex": "simplex"}) == 5
    assert printer.paper_sheets(5, {"duplex": "duplexlong"}) == 3
    assert printer.paper_sheets(4, {"duplex": "duplexshort"}) == 2
    assert printer.paper_sheets(0, {"duplex": "simplex"}) == 0


# ---------------------------------------------------------------- 页数
def t_count_pdf():
    import printer

    p = os.path.join(WORK, "a7.pdf")
    make_pdf(p, 7)
    assert printer.count_pages(p) == 7, printer.count_pages(p)


def t_count_image():
    import printer
    import pymupdf

    p = os.path.join(WORK, "img.png")
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=400)
    page.insert_text((40, 80), "image", fontsize=24)
    pix = page.get_pixmap(dpi=72)
    pix.save(p)
    doc.close()
    assert os.path.getsize(p) > 500
    assert printer.count_pages(p) == 1


def t_count_text():
    import printer

    p = os.path.join(WORK, "long.txt")
    with open(p, "w", encoding="utf-8") as f:
        for i in range(120):
            f.write(f"第 {i} 行\n")
    n = printer.count_pages(p)
    assert n >= 2, n


# ---------------------------------------------------------------- PDF 工具
def t_merge():
    import pdftools

    a = os.path.join(WORK, "m1.pdf")
    b = os.path.join(WORK, "m2.pdf")
    out = os.path.join(WORK, "merged.pdf")
    make_pdf(a, 2, "A")
    make_pdf(b, 3, "B")
    pdftools.merge([a, b], out)
    assert pdftools.page_count(out) == 5, pdftools.page_count(out)


def t_split():
    import pdftools

    src = os.path.join(WORK, "m1.pdf")
    made = pdftools.split_single(src, WORK)
    assert len(made) == 2, made
    made2 = pdftools.split_every(os.path.join(WORK, "merged.pdf"), 2, WORK)
    assert len(made2) == 3, made2


def t_extract():
    import pdftools

    src = os.path.join(WORK, "merged.pdf")
    out = os.path.join(WORK, "extract.pdf")
    pdftools.extract_pages(src, "1-2,5", out)
    assert pdftools.page_count(out) == 3, pdftools.page_count(out)


def t_delete_pages():
    import pdftools

    src = os.path.join(WORK, "merged.pdf")
    out = os.path.join(WORK, "deleted.pdf")
    pdftools.delete_pages(src, "1", out)
    assert pdftools.page_count(out) == 4


def t_to_images():
    import pdftools

    src = os.path.join(WORK, "m1.pdf")
    made = pdftools.to_images(src, WORK, dpi=100, fmt="png")
    assert len(made) == 2 and all(os.path.getsize(f) > 500 for f in made), made


def t_watermark():
    import pdftools

    src = os.path.join(WORK, "m2.pdf")
    out = os.path.join(WORK, "wm.pdf")
    pdftools.add_watermark(src, "仅供测试使用", out, 40, 0.2, 45)
    assert os.path.getsize(out) > 1000
    assert pdftools.page_count(out) == 3


def t_encrypt_decrypt():
    import pdftools
    from pypdf import PdfReader

    src = os.path.join(WORK, "m1.pdf")
    enc = os.path.join(WORK, "enc.pdf")
    dec = os.path.join(WORK, "dec.pdf")
    pdftools.encrypt(src, enc, "123456")
    r = PdfReader(enc)
    assert r.is_encrypted, "没加密上"
    assert r.decrypt("123456"), "密码打不开"
    pdftools.decrypt(enc, dec, "123456")
    assert not PdfReader(dec).is_encrypted


def t_compress():
    import pdftools

    src = os.path.join(WORK, "merged.pdf")
    out = os.path.join(WORK, "small.pdf")
    pdftools.compress(src, out)
    assert os.path.getsize(out) > 0
    assert pdftools.page_count(out) == 5


def t_rotate():
    import pdftools

    src = os.path.join(WORK, "m1.pdf")
    out = os.path.join(WORK, "rot.pdf")
    pdftools.rotate(src, 90, out)
    assert pdftools.page_count(out) == 2


# ---------------------------------------------------------------- 配置
def t_config_roundtrip():
    import store

    cfg = store.Config(os.path.join(WORK, "cfg.json"))
    cfg.data["presets"][0]["copies"] = 7
    cfg.save()
    cfg2 = store.Config(os.path.join(WORK, "cfg.json"))
    assert cfg2.presets[0]["copies"] == 7, cfg2.presets[0]["copies"]


def t_preset_summary():
    import store

    p = store.new_preset("X")
    p.update({"paper": "A4", "color": "mono", "duplex": "duplexlong", "copies": 2})
    s = store.preset_summary(p, "HP-1020")
    assert "A4" in s and "黑白" in s and "2份" in s and "HP-1020" in s, s


# ---------------------------------------------------------------- 跑
TESTS = [
    ("打印参数 · A4黑白双面2份", t_settings_basic),
    ("打印参数 · A3彩色单面", t_settings_color_simplex),
    ("打印参数 · 自定义纸张", t_settings_custom_size),
    ("打印参数 · 自定义参数透传", t_settings_custom_params),
    ("打印参数 · 页码范围", t_page_range),
    ("纸张张数 · 双面折半", t_sheets),
    ("页数 · PDF 真实页数", t_count_pdf),
    ("页数 · 图片算1页", t_count_image),
    ("页数 · 文本文档", t_count_text),
    ("PDF · 合并", t_merge),
    ("PDF · 拆分", t_split),
    ("PDF · 提取页面", t_extract),
    ("PDF · 删除页面", t_delete_pages),
    ("PDF · 转图片", t_to_images),
    ("PDF · 加水印", t_watermark),
    ("PDF · 加密解密", t_encrypt_decrypt),
    ("PDF · 压缩", t_compress),
    ("PDF · 旋转", t_rotate),
    ("配置 · 保存读取", t_config_roundtrip),
    ("配置 · 摘要文案", t_preset_summary),
]

ok = 0
for name, fn in TESTS:
    if check(name, fn):
        ok += 1

print("\n".join(OUT))
print(f"\n===== {ok}/{len(TESTS)} 通过 =====")
shutil.rmtree(WORK, ignore_errors=True)
sys.exit(0 if ok == len(TESTS) else 1)
