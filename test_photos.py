from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image
import pymupdf
from photos import PhotoBatch, SIZES


class PhotoTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name) / '排版.pdf'
        self.paths = []
        for color, size in [('red', (300, 200)), ('blue', (150, 300)), ('green', (110, 110))]:
            path = self.out.with_name(color + '.png')
            Image.new('RGB', size, color).save(path)
            self.paths.append(path)

    def test_dimensions_and_pagination(self):
        for size, mm in SIZES.items():
            for paper in ('A4 拼版', 'A3 拼版', '同尺寸相纸'):
                batch = PhotoBatch(tuple(self.paths), size, paper, True, 2)
                batch.save(self.out)
                with pymupdf.open(self.out) as pdf:
                    self.assertEqual(len(pdf), batch.pages)
                    images = []
                    for page in pdf:
                        for info in page.get_image_info(hashes=True):
                            rect = pymupdf.Rect(info['bbox'])
                            self.assertTrue((page.rect + (-.01, -.01, .01, .01)).contains(rect))
                            for v, expected in zip(sorted([rect.width, rect.height]), mm):
                                self.assertAlmostEqual(v * 25.4 / 72, expected, places=3)
                            images.append(info['digest'])
                    self.assertEqual(len(images), 6)
                    self.assertEqual(images[::2], images[1::2])
                    self.assertEqual(len(set(images)), 3)
                    if paper == '同尺寸相纸':
                        self.assertEqual(len(pdf), 6)

    def test_three_inch_photo_size_and_paper_collation(self):
        self.assertEqual(SIZES['3寸'], (50.8, 76.2))
        layouts = [
            ('5寸相纸拼版', (88.9, 127), '3寸', 2),
            ('6寸相纸拼版', (101.6, 152.4), '3寸', 4),
            ('7寸相纸拼版', (127, 177.8), '3寸', 4),
            ('7寸相纸拼版', (127, 177.8), '4寸', 2),
            ('7寸相纸拼版', (127, 177.8), '5寸', 2),
            ('7寸相纸拼版', (127, 177.8), '6寸', 1),
            ('7寸相纸拼版', (127, 177.8), '7寸', 1),
        ]
        for paper, paper_mm, size, capacity in layouts:
            with self.subTest(paper=paper, size=size):
                batch = PhotoBatch(tuple(self.paths), size, paper, False, 2)
                self.assertEqual(batch.layout().capacity, capacity)
                self.assertEqual(batch.pages, (batch.total + capacity - 1) // capacity)
                batch.save(self.out)
                with pymupdf.open(self.out) as pdf:
                    self.assertEqual(len(pdf), batch.pages)
                    self.assertEqual(sum(len(page.get_image_info()) for page in pdf), batch.total)
                    for page in pdf:
                        self.assertAlmostEqual(page.rect.width * 25.4 / 72, paper_mm[0], places=3)
                        self.assertAlmostEqual(page.rect.height * 25.4 / 72, paper_mm[1], places=3)
                        self.assertLessEqual(len(page.get_image_info()), capacity)
                        self.assertFalse(page.get_drawings())
                        for info in page.get_image_info():
                            box = pymupdf.Rect(info['bbox'])
                            self.assertTrue((page.rect + (-.01, -.01, .01, .01)).contains(box))

    def test_partial_failure(self):
        self.out.write_bytes(b'original')
        batch = PhotoBatch((*self.paths, 'missing.png'), '6寸', 'A4 拼版', False, 1)
        with self.assertRaisesRegex(ValueError, 'missing.png'):
            batch.save(self.out)
        self.assertEqual(self.out.read_bytes(), b'original')

    def test_orientation_spacing_and_pagination(self):
        portrait = PhotoBatch((self.paths[0],), '3寸', 'A4 拼版', False, 18)
        landscape = PhotoBatch((self.paths[0],), '3寸', 'A4 拼版', False, 18, '横版', '8.5')
        self.assertEqual(portrait.layout().paper_size, (210, 297))
        layout = landscape.layout()
        self.assertEqual(layout.paper_size, (297, 210))
        self.assertEqual(landscape.gap_mm, 8.5)
        self.assertLess(layout.capacity, portrait.layout().capacity)
        self.assertEqual(landscape.pages, (landscape.total + layout.capacity - 1) // layout.capacity)

        # 相邻照片之间至少保留用户设定的间距，页面上、下、左、右均不越界。
        boxes = layout.boxes
        adjacent = [(a, b) for a in boxes for b in boxes
                    if abs(a[1] - b[1]) < 1e-7 and b[0] > a[0]]
        self.assertTrue(adjacent)
        a, b = min(adjacent, key=lambda pair: pair[1][0] - pair[0][0])
        self.assertAlmostEqual(b[0] - (a[0] + a[2]), 8.5, places=7)
        for x, y, w, h in boxes:
            self.assertGreaterEqual(x, 0)
            self.assertGreaterEqual(y, 0)
            self.assertLessEqual(x + w, 297)
            self.assertLessEqual(y + h, 210)

        landscape.save(self.out)
        with pymupdf.open(self.out) as pdf:
            self.assertEqual(len(pdf), landscape.pages)
            for page in pdf:
                self.assertAlmostEqual(page.rect.width * 25.4 / 72, 297, places=3)
                self.assertAlmostEqual(page.rect.height * 25.4 / 72, 210, places=3)

    def test_orientation_and_gap_validation(self):
        for orientation in ('斜版', ''):
            with self.subTest(orientation=orientation), self.assertRaisesRegex(ValueError, '版式'):
                PhotoBatch(tuple(self.paths), '6寸', 'A4 拼版', False, 1, orientation)
        for gap in ('abc', '-0.1', '50.1', 'nan', 'inf', None):
            with self.subTest(gap=gap), self.assertRaisesRegex(ValueError, '照片间距'):
                PhotoBatch(tuple(self.paths), '6寸', 'A4 拼版', False, 1, gap_mm=gap)
        batch = PhotoBatch(tuple(self.paths), '6寸', 'A4 拼版', False, 1, gap_mm='2.5')
        self.assertEqual(batch.gap_mm, 2.5)

