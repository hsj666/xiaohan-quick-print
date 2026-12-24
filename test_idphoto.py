"""验证证件照布局、裁切、实物尺寸和导出；测试不调用打印机。"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops

import idphoto as photo
import photo_background


class BackgroundTests(unittest.TestCase):
    def test_plain_photo_cannot_produce_blank_portrait(self):
        with self.assertRaisesRegex(ValueError, "人像"):
            photo_background.portrait_mask(Image.new("RGB", (500, 700), "white"))

    def test_edge_pixel_does_not_retain_white_background(self):
        # 黑发与白底各占一半的边缘像素，换蓝底后红绿通道应接近零。
        photo = Image.new("RGB", (1, 1), (127, 127, 127))
        mask = Image.new("L", (1, 1), 128)
        result = photo_background.replace_background(photo, mask, "#0000FF", (255, 255, 255))
        self.assertEqual(result.getpixel((0, 0)), (0, 0, 127))

    def test_cropping_rotates_and_pans_mask_with_subject(self):
        original = Image.new("RGB", (600, 800), "white")
        original.paste("black", (150, 100, 450, 650))
        mask = Image.new("L", (120, 160), 0)
        mask.paste(255, (30, 20, 90, 130))
        for angle in (0, 90, 180, 270):
            params = dict(rotation=angle, zoom=1.2, center=(.25, .72))
            plain = photo.crop_photo(original, (25, 35), **params)
            replaced = photo.crop_photo(original, (25, 35), **params, mask=mask, background="#FF0000")
            for x in range(5, plain.width, 20):
                for y in range(5, plain.height, 20):
                    expected = (255, 0, 0) if plain.getpixel((x, y))[0] > 128 else (0, 0, 0)
                    if all(plain.getpixel((x + dx, y + dy)) == plain.getpixel((x, y))
                           for dx in (-5, 5) for dy in (-5, 5)):
                        self.assertEqual(replaced.getpixel((x, y)), expected)


class LayoutTests(unittest.TestCase):
    def test_default_counts_for_common_id_photo_sizes(self):
        self.assertEqual(photo.default_count("一寸"), 9)
        self.assertEqual(photo.default_count("二寸"), 4)
        self.assertEqual(photo.default_count("身份证"), 0)

    def test_auto_rotate_only_when_more_fit(self):
        paper, size = photo.PAPER_SIZES["6寸"], photo.PHOTO_SIZES["一寸"]
        upright = photo.plan_layout(paper, size, 5, 2, auto_rotate=False)
        self.assertEqual((upright.cols, upright.rows, upright.count), (3, 3, 9))
        best = photo.plan_layout(paper, size, 5, 2)
        self.assertTrue(best.rotated)
        self.assertEqual((best.cols, best.rows, best.count), (2, 5, 10))
        self.assertEqual(best.boxes[0][2:], (35, 25))
        self.assertFalse(photo.plan_layout((50, 50), (25, 35), 0, 0).rotated)

    def test_decimal_exact_fit_and_partial_centering(self):
        layout = photo.plan_layout((101.6, 152.4), (25.4, 25.4), 0, 0, count=3)
        self.assertEqual((layout.cols, layout.rows, layout.capacity), (4, 6, 24))
        self.assertEqual(len(layout.boxes), 3)
        self.assertAlmostEqual(layout.boxes[0][0], 12.7)
        self.assertAlmostEqual(layout.boxes[0][1], 63.5)
        with self.assertRaisesRegex(ValueError, "最多可排 24 张"):
            photo.plan_layout((101.6, 152.4), (25.4, 25.4), 0, 0, count=25)

    def test_paper_and_photo_presets_respect_trim(self):
        for paper in photo.PAPER_SIZES.values():
            for size in photo.PHOTO_SIZES.values():
                with self.subTest(paper=paper, photo=size):
                    layout = photo.plan_layout(paper, size, margin=3, gap=2)
                    self.assertEqual(layout.count, layout.capacity)
                    for n, (x, y, w, h) in enumerate(layout.boxes):
                        self.assertGreaterEqual(min(x, y), 3 - 1e-8)
                        self.assertLessEqual(x + w, paper[0] - 3 + 1e-8)
                        self.assertLessEqual(y + h, paper[1] - 3 + 1e-8)
                        if n % layout.cols:
                            self.assertAlmostEqual(x - layout.boxes[n - 1][0], w + 2)
                        if n >= layout.cols:
                            self.assertAlmostEqual(y - layout.boxes[n - layout.cols][1], h + 2)

    def test_invalid_layout(self):
        for changes in (dict(paper_size=(0, 10)), dict(photo_size=(10, float("inf"))),
                        dict(margin=-1), dict(margin=40), dict(margin=50),
                        dict(gap=float("nan")), dict(count=-1), dict(count="1.2")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                photo.plan_layout(**dict(dict(paper_size=(100, 150), photo_size=(25, 35),
                                              margin=3, gap=2), **changes))


class PhotoTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_camera_orientation_and_alpha(self):
        path = self.root / "透明照片.png"
        image = Image.new("RGBA", (4, 2), (10, 30, 50, 0))
        image.putpixel((0, 0), (255, 0, 0, 255))
        exif = Image.Exif()
        exif[274] = 6
        image.save(path, exif=exif)
        source = photo.load_photo(path)
        path.unlink()
        self.assertEqual((source.mode, source.size), ("RGB", (2, 4)))
        self.assertEqual(source.getpixel((1, 0)), (255, 0, 0))
        self.assertEqual(source.getpixel((0, 0)), (255, 255, 255))
        with self.assertRaisesRegex(ValueError, "读取照片"):
            photo.load_photo(path)

    def test_crop_pan_zoom_and_rotate(self):
        image = Image.new("RGB", (300, 100), "white")
        image.paste("red", (0, 0, 100, 100))
        image.paste("blue", (200, 0, 300, 100))
        square = (25.4, 25.4)
        for x, color in ((0, (255, 0, 0)), (0.5, (255, 255, 255)), (1, (0, 0, 255))):
            tile = photo.crop_photo(image, square, center=(x, 0.5))
            self.assertEqual(tile.size, (300, 300))
            self.assertEqual(tile.getpixel((150, 150)), color)
        turned = photo.crop_photo(image, square, rotation=90, zoom=2, center=(0.5, 0))
        self.assertEqual(turned.getpixel((150, 150)), (255, 0, 0))
        for options in (dict(zoom=0), dict(rotation=45), dict(center=(0, 1.5))):
            with self.subTest(options=options), self.assertRaises(ValueError):
                photo.crop_photo(image, square, **options)

    def test_preview_and_jpeg(self):
        layout = photo.plan_layout((101.6, 152.4), (25, 35), 5, 2, count=4)
        tile = photo.crop_photo(Image.new("RGB", (250, 350), "blue"), layout.photo_size)
        preview = photo.render_sheet(tile, layout, marks=False, dpi=50)
        marked = photo.render_sheet(tile, layout, dpi=50)
        self.assertEqual(preview.size, (200, 300))
        self.assertIsNotNone(ImageChops.difference(marked, preview).getbbox())
        path = self.root / "排版.jpg"
        photo.save_jpeg(path, tile, layout)
        with Image.open(path) as saved:
            self.assertEqual(saved.size, (1200, 1800))
            self.assertEqual(saved.info["dpi"], (300, 300))
            for x, y, w, h in layout.boxes:
                for sheet, dpi in ((preview, 50), (saved, 300)):
                    center = tuple(round(v * dpi / 25.4) for v in (x + w / 2, y + h / 2))
                    self.assertGreater(sheet.getpixel(center)[2], 245)
                    self.assertLess(sheet.getpixel(center)[0], 10)
            self.assertEqual(saved.getpixel((2, 2)), (255, 255, 255))

    def test_pdf_reuses_photo_at_exact_positions(self):
        import pymupdf as fitz

        layout = photo.plan_layout((101.6, 152.4), (25, 35), 5, 2, count=6)
        tile = photo.crop_photo(Image.new("RGB", (150, 210), "orange"), layout.photo_size)
        path = self.root / "证件照.pdf"
        for marks in (True, False):
            photo.save_pdf(path, tile, layout, marks)
            with fitz.open(path) as doc:
                self.assertEqual(len(doc), 1)
                page = doc[0]
                self.assertAlmostEqual(page.rect.width, 288, places=3)
                self.assertAlmostEqual(page.rect.height, 432, places=3)
                self.assertEqual(bool(page.get_drawings()), marks)
                pics = page.get_image_info(xrefs=True)
                self.assertEqual(len(pics), 6)
                self.assertEqual(len({item["xref"] for item in pics}), 1)
                for item, (x, y, w, h) in zip(pics, layout.boxes):
                    for pt, mm in zip(item["bbox"], (x, y, x+w, y+h)):
                        self.assertAlmostEqual(pt * 25.4 / 72, mm, places=3)

    def test_failed_export_keeps_previous_file(self):
        layout = photo.plan_layout((50, 50), (25, 25), 0, 0)
        tile = Image.new("RGB", (100, 100))
        path = self.root / "原排版.jpg"
        path.write_bytes(b"existing")
        with patch("idphoto.os.replace", side_effect=PermissionError), self.assertRaises(PermissionError):
            photo.save_jpeg(path, tile, layout)
        self.assertEqual(path.read_bytes(), b"existing")
        self.assertEqual(list(self.root.iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
