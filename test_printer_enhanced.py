"""Printing/billing regression tests. All engine and Office calls are mocked.

Run: python -m unittest test_printer_enhanced -v
"""
import os
import tempfile
import threading
import unittest
from decimal import Decimal
from unittest.mock import Mock, patch

import printer


class PrinterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.preset = {"copies": 1, "duplex": "simplex", "color": "mono",
                       "_pricing": {"mono": "0.20", "color": "1.00", "unit": "sheet"}}

    def file(self, name, data=b"test"):
        path = os.path.join(self.tmp.name, name)
        with open(path, "wb") as stream:
            stream.write(data)
        return path

    def pdf(self, pages, name="sample.pdf"):
        import fitz
        path = os.path.join(self.tmp.name, name)
        with fitz.open() as doc:
            for _ in range(pages):
                doc.new_page()
            doc.save(path)
        return path

    def plan(self, source_pages, **changes):
        preset = dict(self.preset, **changes)
        return printer._estimate_prepared(printer.PreparedDocument("unused", source_pages), preset)

    def test_official_copies_syntax(self):
        settings = printer.build_print_settings(dict(self.preset, copies=3))
        self.assertIn("3x", settings.split(","))
        self.assertNotIn("copies=", settings)
        self.assertIn("1x", printer.build_print_settings(self.preset).split(","))

    def test_each_copy_and_file_rounds_independently(self):
        results = [self.plan(n, copies=3, duplex="duplexlong") for n in (3, 5)]
        self.assertEqual(sum(r.pages for r in results), 24)
        self.assertEqual(sum(r.sheets for r in results), 15)
        self.assertEqual(sum(Decimal(r.amount) for r in results), Decimal("3.00"))

    def test_ranges_parity_and_reverse(self):
        result = self.plan(10, pages="1-3,5,10-8,odd", copies=2, duplex="duplexshort")
        self.assertEqual((result.selected_pages, result.pages, result.sheets), (4, 8, 4))
        self.assertEqual(result.amount, "0.80")
        result = self.plan(10, pages="2-8", custom=[{"key": "even"}])
        self.assertEqual(result.pages, 4)

    def test_decimal_color_page_price(self):
        preset = dict(self.preset, color="color", copies=3, duplex="duplexlong",
                      _pricing={"mono": "0.20", "color": "0.123", "unit": "page"})
        result = printer._estimate_prepared(printer.PreparedDocument("unused", 5), preset)
        self.assertEqual(result.amount, "1.845")
        self.assertEqual(result.sheets, 9)

    def test_invalid_ranges_and_copies_rejected(self):
        for pages in ("0", "1-20", "last", "1-", "odd,even", "2,odd", "1,3x"):
            with self.subTest(pages=pages), self.assertRaises(ValueError):
                self.plan(5, pages=pages)
        for copies in (0, -1, "2.5", "bad"):
            with self.subTest(copies=copies), self.assertRaises(ValueError):
                self.plan(5, copies=copies)

    def test_unknown_custom_parameters_never_billed(self):
        for custom in ([{"key": "2x"}], [{"key": "copies", "value": "3"}],
                       [{"key": "duplex"}], [{"key": "nup", "value": 2}]):
            result = self.plan(5, custom=custom)
            self.assertFalse(result.count_known)
            self.assertIsNone(result.amount)
        self.assertTrue(self.plan(5, custom=[{"key": "2x", "enabled": False}]).count_known)
        self.assertFalse(self.plan(5, paperbin="1,3x").count_known)

    def test_invalid_prices_do_not_create_amount(self):
        for price in ("NaN", "Infinity", "-0.1", "bad", None):
            result = self.plan(3, _pricing={"mono": price, "unit": "sheet"})
            self.assertTrue(result.count_known)
            self.assertFalse(result.billing_known)
            self.assertIsNone(result.amount)

    def test_unknown_format_not_one_page(self):
        path = self.file("unknown.xyz")
        self.assertEqual(printer.count_pages(path), 0)
        result = printer.estimate(path, self.preset)
        self.assertFalse(result.count_known)
        self.assertIsNone(result.amount)

    def test_pdf_success_and_selected_counts(self):
        path = self.pdf(7)
        with patch.object(printer.subprocess, "run", return_value=Mock(returncode=0, stderr=b"")) as run:
            result = printer.send_to_printer(path, dict(self.preset, copies=2, pages="2-4"), "mock.exe")
        self.assertTrue(result.ok)
        self.assertEqual((result.pages, result.sheets, result.amount), (6, 6, "1.20"))
        self.assertIn("2x", run.call_args.args[0][run.call_args.args[0].index("-print-settings") + 1])

    def test_nonzero_and_timeout_never_succeed_or_bill(self):
        path = self.pdf(2)
        for code in (1, 2, 5):
            with patch.object(printer.subprocess, "run", return_value=Mock(returncode=code, stderr=b"")):
                result = printer.send_to_printer(path, self.preset, "mock.exe")
            self.assertFalse(result.ok)
            self.assertIsNone(result.amount)
        with patch.object(printer.subprocess, "run", side_effect=printer.subprocess.TimeoutExpired("mock", 1)):
            result = printer.send_to_printer(path, self.preset, "mock.exe")
        self.assertFalse(result.ok)
        self.assertFalse(result.billing_known)

    def test_async_is_unconfirmed_and_keeps_input_until_exit(self):
        path = self.file("async.txt", b"text")
        entered, release, reaped = threading.Event(), threading.Event(), threading.Event()
        paths = []
        def launch(cmd, **kwargs):
            paths.append(cmd[-1])
            def wait():
                entered.set()
                release.wait(3)
            return Mock(wait=wait)
        original_close = printer.PreparedDocument.close
        def close(prepared):
            original_close(prepared)
            reaped.set()
        with patch.object(printer.subprocess, "Popen", side_effect=launch), \
             patch.object(printer.PreparedDocument, "close", close):
            result = printer.send_to_printer(path, self.preset, "mock.exe", wait=False)
            try:
                self.assertTrue(entered.wait(3))
                self.assertFalse(result.ok)
                self.assertIsNone(result.amount)
                self.assertTrue(os.path.exists(paths[0]))
            finally:
                release.set()
                self.assertTrue(reaped.wait(3))
        self.assertFalse(os.path.exists(paths[0]))

    def test_text_actual_normalized_pages_and_cleanup(self):
        path = self.file("long.txt", (("长行文字" * 80 + "\n") * 120).encode("utf-8"))
        with printer.prepare_document(path) as prepared:
            self.assertGreater(prepared.source_pages, 2)
            self.assertEqual(prepared.source_pages, printer.count_pdf_pages(prepared.path))
            normalized = prepared.path
        self.assertFalse(os.path.exists(normalized))
        observed = []
        def engine(cmd, **kwargs):
            observed.append(printer.count_pdf_pages(cmd[-1]))
            return Mock(returncode=0, stderr=b"")
        with patch.object(printer.subprocess, "run", side_effect=engine):
            result = printer.send_to_printer(path, self.preset, "mock.exe")
        self.assertEqual(result.pages, observed[0])

    def test_multiframe_tiff_and_gif(self):
        from PIL import Image
        for ext in ("tiff", "gif"):
            path = os.path.join(self.tmp.name, "multi." + ext)
            frames = [Image.new("RGB", (20, 30), color) for color in ("red", "green", "blue")]
            frames[0].save(path, save_all=True, append_images=frames[1:])
            result = printer.estimate(path, dict(self.preset, copies=2, duplex="duplex"))
            self.assertTrue(result.ok, result.msg)
            self.assertEqual((result.pages, result.sheets), (6, 4))

    def test_office_counts_exported_pdf(self):
        path = self.file("document.docx")
        # A private conversion directory matches convert_office_to_pdf ownership.
        exported_dir = tempfile.mkdtemp(dir=self.tmp.name)
        exported = self.pdf(7, os.path.join(exported_dir, "converted.pdf"))
        with patch.object(printer, "convert_office_to_pdf", return_value=(True, exported, "")), \
             patch.object(printer.subprocess, "run", return_value=Mock(returncode=0, stderr=b"")):
            result = printer.send_to_printer(path, dict(self.preset, copies=2, duplex="duplex"), "mock.exe")
        self.assertEqual((result.pages, result.sheets), (14, 8))
        self.assertFalse(os.path.exists(exported))
        self.assertTrue(os.path.isfile(path))

    def test_bad_pdf_and_conversion_failures_do_not_launch(self):
        for path in (self.file("broken.pdf"), self.file("missing.docx")):
            with patch.object(printer, "convert_office_to_pdf", return_value=(False, "", "failed")), \
                 patch.object(printer.subprocess, "run") as run:
                result = printer.send_to_printer(path, self.preset, "mock.exe")
            self.assertFalse(result.ok)
            self.assertIsNone(result.amount)
            run.assert_not_called()

    def test_queue_survives_job_and_callback_errors_and_snapshots(self):
        queue = printer.PrintQueue()
        entered, release, done = threading.Event(), threading.Event(), threading.Event()
        observed = []
        def send(path, preset, engine):
            if path == "first":
                entered.set()
                self.assertTrue(release.wait(3))
                raise RuntimeError("failed")
            observed.append(preset["_pricing"]["mono"])
            return printer.PrintResult(True)
        def callback(path, result):
            if path == "first":
                raise RuntimeError("callback failed")
            done.set()
        with patch.object(printer, "send_to_printer", side_effect=send):
            queue.add("first", self.preset, "mock", callback)
            self.assertTrue(entered.wait(3))
            queue.add("second", self.preset, "mock", callback)
            self.preset["_pricing"]["mono"] = "99"
            release.set()
            self.assertTrue(done.wait(3))
        self.assertEqual(observed, ["0.20"])

    def test_queue_enqueue_during_worker_exit(self):
        # Delay the old worker after _run marks idle but before Thread exits.
        # An is_alive()-based producer loses the second job in this exact window.
        exited, release, second = threading.Event(), threading.Event(), threading.Event()
        queue = printer.PrintQueue()
        original_run = queue._run
        def held_run():
            original_run()
            exited.set()
            release.wait(3)
        queue._run = held_run
        with patch.object(printer, "send_to_printer", return_value=printer.PrintResult(True)):
            queue.add("first", self.preset, "mock", lambda *_: None)
            self.assertTrue(exited.wait(3))
            queue.add("second", self.preset, "mock", lambda *_: second.set())
            try:
                self.assertTrue(second.wait(3), "job stranded behind exiting worker")
            finally:
                release.set()


if __name__ == "__main__":
    unittest.main()
