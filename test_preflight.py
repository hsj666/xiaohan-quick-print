"""Mandatory preflight tests; queue and document converter are mocked."""
import os
import tempfile
import unittest
from concurrent.futures import Future
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app
import preflight
import printer as pr


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pdf = os.path.join(self.tmp.name, 'original.pdf')
        with open(self.pdf, 'wb') as stream:
            stream.write(b'fixed PDF snapshot')
        self.preset = {'copies': 2, 'duplex': 'duplexlong', '_pricing': {'mono': '0.20', 'unit': 'sheet'}}

    def prepare(self, files=None):
        with patch.object(pr, 'prepare_document', side_effect=lambda p: pr.PreparedDocument(self.pdf, 3)), \
                patch.object(pr, 'count_pdf_pages', return_value=3):
            return preflight.prepare_batch(files or [self.pdf], self.preset)

    def test_counts_retained_snapshot_and_cleanup(self):
        batch = self.prepare()
        self.assertEqual((batch.pages, batch.sheets, batch.amount), (6, 4, Decimal('0.80')))
        retained = batch.items[0][1]
        self.assertNotEqual(retained, self.pdf)
        self.assertTrue(os.path.exists(retained))
        batch.close()
        self.assertFalse(os.path.exists(retained))
        self.assertTrue(os.path.exists(self.pdf))

    def test_change_copies_reuses_snapshot_and_keeps_preset(self):
        batch = self.prepare([self.pdf, self.pdf])
        self.addCleanup(batch.close)
        retained = [item[1] for item in batch.items]
        with patch.object(pr, 'prepare_document', side_effect=AssertionError('must not reconvert')):
            batch.set_copies(3)
            self.assertEqual((batch.pages, batch.sheets, batch.amount), (18, 12, Decimal('2.40')))
            batch.set_copies(1)
            self.assertEqual((batch.pages, batch.sheets, batch.amount), (6, 4, Decimal('0.80')))
        self.assertEqual(batch.preset['copies'], 1)
        self.assertEqual(self.preset['copies'], 2)
        self.assertEqual([item[1] for item in batch.items], retained)
        with self.assertRaises(ValueError):
            batch.set_copies(0)
        self.assertEqual(batch.preset['copies'], 1)

    def test_unknown_price_or_count_blocks_entire_batch(self):
        for result in (pr.PrintResult(True), pr.PrintResult(True, pages=3, sheets=2, count_known=True)):
            with self.subTest(result=result), patch.object(preflight.PreparedBatch, 'close', autospec=True) as close, \
                    patch.object(pr, 'prepare_document', side_effect=lambda p: pr.PreparedDocument(self.pdf, 3)), \
                    patch.object(pr, 'count_pdf_pages', return_value=3), \
                    patch.object(pr, '_estimate_prepared', return_value=result):
                with self.assertRaises(ValueError):
                    preflight.prepare_batch([self.pdf, self.pdf], self.preset)
                batch = close.call_args.args[0]
                directory = batch.directory
                self.assertEqual(close.call_count, 1)
                import shutil
                shutil.rmtree(directory)

    def test_cancel_while_running_cleans_late_result(self):
        future = Future()
        with patch.object(preflight._executor, 'submit', return_value=future):
            session = preflight.PreflightSession([self.pdf], self.preset)
        session.cancel()
        batch = self.prepare()
        retained = batch.items[0][1]
        future.set_result(batch)
        self.assertFalse(os.path.exists(retained))
        self.assertIsNone(session.claim())

    def test_cancel_ready_and_confirm_only_once(self):
        for cancelled in (False, True):
            future = Future()
            with patch.object(preflight._executor, 'submit', return_value=future):
                session = preflight.PreflightSession([self.pdf], self.preset)
            batch = self.prepare()
            future.set_result(batch)
            window = object.__new__(preflight.PreflightWindow)
            window.session, window.ready = session, False
            window.win, window.app, window.sumatra = Mock(), Mock(), 'mock-engine'
            window.printer_picker = Mock(get=lambda: 'mock-printer', validate=lambda: True)
            window.confirm()
            window.app._submit_confirmed.assert_not_called()
            window.ready = True
            if cancelled:
                window.cancel()
            window.confirm()
            window.confirm()
            if cancelled:
                window.app._submit_confirmed.assert_not_called()
            else:
                window.app._submit_confirmed.assert_called_once_with(batch, 'mock-engine')
            batch.close()

    def test_submit_pdf_preserves_history_path_and_lifetime(self):
        batch = self.prepare([self.pdf, self.pdf])
        retained = batch.items[0][1]
        ui = object.__new__(app.App)
        ui.queue, ui._set_status, ui._on_print_done = Mock(), Mock(), Mock()
        ui.pending_jobs = 0
        ui._submit_confirmed(batch, 'mock-engine')
        self.assertEqual(ui.queue.add.call_count, 2)
        for index, call in enumerate(ui.queue.add.call_args_list):
            pdf, preset, engine, callback = call.args
            self.assertTrue(os.path.exists(pdf))
            callback(pdf, pr.PrintResult(True))
            if index == 0:
                self.assertTrue(os.path.exists(retained))
        self.assertFalse(os.path.exists(retained))
        self.assertEqual(ui._on_print_done.call_args.args[0], self.pdf)

    def test_enqueue_only_opens_preflight_without_queue_submission(self):
        ui = object.__new__(app.App)
        ui.queue = Mock()
        ui.sumatra, ui.default_printer = 'mock-engine', 'mock-printer'
        ui.cfg = SimpleNamespace(data={'pricing': {'mono': '0.20'}}, active=lambda: self.preset)
        with patch.object(preflight, 'PreflightWindow') as dialog:
            result = ui._enqueue([self.pdf])
            self.assertIs(result, dialog.return_value)
            ui.queue.add.assert_not_called()
            self.assertEqual(dialog.call_args.args[2]['printer'], 'mock-printer')

    def test_conversion_failure_closes_batch_and_blocks_submission(self):
        with patch.object(preflight.PreparedBatch, 'close', autospec=True) as close, \
                patch.object(pr, 'prepare_document', side_effect=ValueError('Office unavailable')):
            with self.assertRaisesRegex(ValueError, 'Office unavailable'):
                preflight.prepare_batch([self.pdf], self.preset)
            directory = close.call_args.args[0].directory
            import shutil
            shutil.rmtree(directory)

    def test_pending_voice_does_not_block_confirmation(self):
        batch = self.prepare()
        self.addCleanup(batch.close)
        future = Future()
        future.set_result(batch)
        window = object.__new__(preflight.PreflightWindow)
        window.session = SimpleNamespace(cancelled=False)
        window.future, window.label = future, Mock()
        window.confirm_button, window.ready = Mock(), False
        window.win = Mock()
        window._copies_after = None
        window._voice_generation = 0
        window.copies_var = Mock(get=lambda: '2')
        window.copies_hint, window.summary = Mock(), Mock()
        window.app = SimpleNamespace(default_printer='mock',
                                     cfg=SimpleNamespace(data={'pricing': {'speak': True}}))
        window.printer_picker = Mock(get=lambda: 'mock', validate=lambda: True)
        voice = Future()
        with patch('notifications.speak_amount', return_value=voice) as speak:
            window._poll()
        speak.assert_called_once()
        self.assertFalse(voice.done())
        self.assertTrue(window.ready)
        window.confirm_button.configure.assert_called_with(state='normal', text='确认并打印')
        window._poll_voice()
        self.assertTrue(window.ready)
        voice.set_result(None)
        window._poll_voice()
        self.assertTrue(window.ready)

    def test_voice_failure_shows_inline_hint_and_keeps_confirmation_available(self):
        window = object.__new__(preflight.PreflightWindow)
        window.session = SimpleNamespace(cancelled=False)
        window.win, window.confirm_button = Mock(), Mock()
        window.app = SimpleNamespace(cfg=SimpleNamespace(data={'pricing': {'speak': True}}))
        window.copies_hint = Mock()
        window.ready = True
        window.voice_future = Future()
        window.voice_future.set_exception(RuntimeError('no voice'))
        with patch.object(preflight.messagebox, 'showwarning') as warning:
            window._poll_voice()
        warning.assert_not_called()
        self.assertIn('语音播报失败', window.copies_hint.configure.call_args.kwargs['text'])
        self.assertTrue(window.ready)

    def test_voice_result_after_cancel_does_not_enable_confirmation(self):
        window = object.__new__(preflight.PreflightWindow)
        window.session = SimpleNamespace(cancelled=True)
        window.ready = False
        window._poll_voice()
        self.assertFalse(window.ready)


if __name__ == '__main__':
    unittest.main()
