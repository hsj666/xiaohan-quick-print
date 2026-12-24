import tkinter as tk
from tkinter import ttk
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image
import pymupdf
import app
import printer
import store
from test_ui_smoke import wait_until


class BatchPrintTests(TestCase):
    def test_orientation_and_spacing_controls(self):
        with TemporaryDirectory() as tmp, patch('ui_printers._discover', return_value=(['mock'], 'mock')):
            cfg = store.Config(str(Path(tmp) / 'cfg.json'))
            cfg.data['pricing']['speak'] = False
            cfg.data['always_on_top'] = False
            root = app.TkinterDnD.Tk() if app.HAS_DND else tk.Tk()
            try:
                with patch.object(app.store, 'Config', return_value=cfg), patch.object(app.App, '_probe_env'):
                    ui = app.App(root)
                ui.sumatra = 'mock-engine'
                root.update()
                d = ui.open_photos()
                path = Path(tmp) / '方向和间距.jpg'
                Image.new('RGB', (300, 200), 'orange').save(path)
                d.add([str(path)])
                d.size.set('3寸')
                wait_until(root, lambda: d.timer is None)
                portrait_capacity = d.batch().layout().capacity
                self.assertIn('竖版页面 210 × 297 mm', d.dimensions.get())

                d.orientation.set('横版')
                d.gap.set('8.5')
                wait_until(root, lambda: d.timer is None)
                batch = d.batch()
                self.assertEqual(batch.layout().paper_size, (297, 210))
                self.assertLess(batch.layout().capacity, portrait_capacity)
                self.assertIn('横版页面 297 × 210 mm', d.dimensions.get())
                self.assertIn('间距 8.5 mm', d.dimensions.get())
                with patch.object(ui.queue, 'add') as queue:
                    dialogs = []
                    enqueue = ui._enqueue

                    def capture(*args):
                        dialog = enqueue(*args)
                        dialogs.append(dialog)
                        return dialog

                    with patch.object(ui, '_enqueue', side_effect=capture):
                        d.print_btn.invoke()
                        wait_until(root, lambda: not d.busy)
                    self.assertEqual(len(dialogs), 1)
                    dialog = dialogs[0]
                    wait_until(root, lambda: dialog.ready)
                    self.assertEqual((dialog.batch.preset['paper_w'], dialog.batch.preset['paper_h']),
                                     (297, 210))
                    self.assertEqual(dialog.batch.preset['orientation'], 'landscape')
                    self.assertIn('横版', dialog.batch.preset['paper_label'])
                    self.assertIn('8.5mm', dialog.summary.cget('text'))
                    self.assertIn('横版', dialog.summary.cget('text'))
                    self.assertIn('landscape', printer.build_print_settings(dialog.batch.preset))
                    with pymupdf.open(dialog.batch.items[0][1]) as pdf:
                        self.assertAlmostEqual(pdf[0].rect.width * 25.4 / 72, 297, places=3)
                        self.assertAlmostEqual(pdf[0].rect.height * 25.4 / 72, 210, places=3)
                    queue.assert_not_called()
                    dialog.cancel()
                d.close()
            finally:
                root.destroy()

    def test_fixed_paper_dropdown_and_preflight(self):
        with TemporaryDirectory() as tmp, patch('ui_printers._discover', return_value=(['mock'], 'mock')), \
                patch('tkinter.messagebox.showerror') as error:
            cfg = store.Config(str(Path(tmp) / 'cfg.json'))
            cfg.data['pricing']['speak'] = False
            cfg.data['always_on_top'] = False
            root = app.TkinterDnD.Tk() if app.HAS_DND else tk.Tk()
            self.addCleanup(root.destroy)
            with patch.object(app.store, 'Config', return_value=cfg), patch.object(app.App, '_probe_env'):
                ui = app.App(root)
            ui.sumatra = 'mock-engine'
            root.update()
            d = ui.open_photos()
            path = Path(tmp) / '照片.jpg'
            Image.new('RGB', (200, 300), 'blue').save(path)
            d.add([str(path)])
            d.copies.set('2')
            fields = d.listbox.master.master.winfo_children()
            paper = next(child for row in fields for child in row.winfo_children()
                         if isinstance(child, ttk.Combobox) and str(child['textvariable']) == str(d.paper))
            for label, size, width, height in [
                    ('5寸相纸拼版', '5寸', 88.9, 127),
                    ('6寸相纸拼版', '6寸', 101.6, 152.4),
                    ('7寸相纸拼版', '7寸', 127, 177.8)]:
                with self.subTest(label=label), patch.object(ui.queue, 'add') as queue:
                    d.paper.set('同尺寸相纸')
                    d.size.set('7寸')
                    paper.current(paper['values'].index(label))
                    wait_until(root, lambda: d.timer is None)
                    self.assertEqual(d.size.get(), size)
                    self.assertIn(f'{width:g} × {height:g} mm', d.dimensions.get())
                    self.assertAlmostEqual(d.image.width() / d.image.height(), width / height, delta=0.01)
                    self.assertEqual(d.counter.get(), '1 / 2 页')
                    self.assertFalse(d.print_btn.instate(['disabled']))
                    dialogs = []
                    enqueue = ui._enqueue

                    def capture(*args):
                        dialog = enqueue(*args)
                        dialogs.append(dialog)
                        return dialog

                    with patch.object(ui, '_enqueue', side_effect=capture):
                        d.print_btn.invoke()
                        wait_until(root, lambda: not d.busy)
                    error.assert_not_called()
                    self.assertEqual(len(dialogs), 1)
                    dialog = dialogs[0]
                    wait_until(root, lambda: dialog.ready)
                    preset = dialog.batch.preset
                    self.assertEqual(dialog.batch.sheets, 2)
                    self.assertEqual((preset['paper_w'], preset['paper_h']), (width, height))
                    self.assertIn(label, dialog.summary.cget('text'))
                    settings = printer.build_print_settings(preset)
                    self.assertIn('noscale', settings)
                    self.assertNotIn('paper=', settings)
                    queue.assert_not_called()
                    dialog.cancel()
                    d.paper.set('6寸相纸拼版')
                    wait_until(root, lambda: d.timer is None)
                    d.size.set('7寸')
                    wait_until(root, lambda: d.timer is None)
                    self.assertTrue(d.print_btn.instate(['disabled']))
                    self.assertTrue(d.export_btn.instate(['disabled']))

            d.paper.set('7寸相纸拼版')
            d.size.set('3寸')
            d.copies.set('5')
            wait_until(root, lambda: d.timer is None)
            self.assertEqual(d.size.get(), '3寸')
            self.assertIn('127 × 177.8 mm', d.dimensions.get())
            self.assertEqual(d.counter.get(), '1 / 2 页')
            with patch.object(ui.queue, 'add') as queue:
                dialogs = []
                enqueue = ui._enqueue

                def capture(*args):
                    dialog = enqueue(*args)
                    dialogs.append(dialog)
                    return dialog

                with patch.object(ui, '_enqueue', side_effect=capture):
                    d.print_btn.invoke()
                    wait_until(root, lambda: not d.busy)
                self.assertEqual(len(dialogs), 1)
                dialog = dialogs[0]
                wait_until(root, lambda: dialog.ready)
                self.assertEqual(dialog.batch.pages, 2)
                self.assertEqual(dialog.batch.sheets, 2)
                self.assertEqual((dialog.batch.preset['paper_w'], dialog.batch.preset['paper_h']), (127, 177.8))
                self.assertIn('7寸相纸拼版', dialog.summary.cget('text'))
                with pymupdf.open(dialog.batch.items[0][1]) as pdf:
                    self.assertEqual(len(pdf), 2)
                    self.assertEqual([len(page.get_image_info()) for page in pdf], [4, 1])
                queue.assert_not_called()
                dialog.cancel()
            d.close()

    def test_batch_preflight(self):
        with TemporaryDirectory() as tmp, patch('ui_printers._discover', return_value=(['mock'], 'mock')), \
                patch('tkinter.messagebox.showerror') as error:
            cfg = store.Config(str(Path(tmp) / 'cfg.json'))
            cfg.data['pricing']['speak'] = False
            cfg.data['always_on_top'] = False
            root = app.TkinterDnD.Tk() if app.HAS_DND else tk.Tk()
            try:
                with patch.object(app.store, 'Config', return_value=cfg), patch.object(app.App, '_probe_env'):
                    ui = app.App(root)
                ui.sumatra = 'mock-engine'
                root.update()
                d = ui.open_photos()
                paths = []
                for index in range(3):
                    path = Path(tmp) / f'{index}.jpg'
                    Image.new('RGB', (230, 180), (index*90, 30, 130)).save(path)
                    paths.append(str(path))
                d.add(paths)
                d.copies.set('2')
                wait_until(root, lambda: d.timer is None)
                self.assertFalse(d.print_btn.instate(['disabled']))
                d.turn(1)
                wait_until(root, lambda: d.timer is None)
                self.assertEqual(d.counter.get(), '2 / 3 页')
                with patch.object(ui.queue, 'add') as queue:
                    dialogs = []
                    enqueue = ui._enqueue
                    def capture(*args):
                        dialog = enqueue(*args)
                        dialogs.append(dialog)
                        return dialog
                    with patch.object(ui, '_enqueue', side_effect=capture):
                        d.print_btn.invoke()
                        wait_until(root, lambda: not d.busy)
                    error.assert_not_called()
                    self.assertEqual(len(dialogs), 1)
                    dialog = dialogs[0]
                    wait_until(root, lambda: dialog.ready)
                    self.assertEqual(dialog.batch.sheets, 3)
                    self.assertEqual(dialog.batch.preset['scale'], 'noscale')
                    self.assertEqual(dialog.batch.preset['copies'], 1)
                    queue.assert_not_called()
                    dialog.cancel()
                    d.close()
            finally:
                root.destroy()

