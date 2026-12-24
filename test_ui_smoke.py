"""UI / batch integration smoke test; never submits actual printer jobs."""
import os
import tempfile
import time
import tkinter as tk
from concurrent.futures import Future
from unittest.mock import patch
import app
import store
import printer
from ui_common import apply_ui_preferences
from ui_batch import BatchWindow
from ui_settings import SettingsWindow


def wait_until(root, condition, timeout=10):
    deadline = time.monotonic() + timeout
    while not condition():
        root.update()
        if time.monotonic() >= deadline:
            raise AssertionError('Timed out waiting for Tk preflight callback')
        time.sleep(0.01)
    root.update()


def main():
    app.enable_dpi_awareness()
    with tempfile.TemporaryDirectory() as tmp:
        cfg = store.Config(os.path.join(tmp, 'config.json'))
        cfg.data['always_on_top'] = False
        cfg.data['pricing']['speak'] = False
        root = app.TkinterDnD.Tk() if app.HAS_DND else tk.Tk()
        errors = []
        root.report_callback_exception = lambda *exc: errors.append(str(exc))
        with patch.object(app.store, 'Config', return_value=cfg), patch.object(app.App, '_probe_env'), \
                patch('ui_printers._discover', return_value=(['mock-printer'], 'mock-printer')), \
                patch('ui_settings.startup.is_enabled', return_value=False):
            ui = app.App(root)
            assert not hasattr(ui, 'printer_picker')
            assert not ui.sound_var.get()
            for size in (8, 10, 16, 20):
                cfg.data['font_size'] = size
                apply_ui_preferences(root, cfg)
                for geometry in ('820x500', '1200x800'):
                    root.geometry(geometry); root.update()
                    ui.wall.refresh(); root.update()
            cfg.data['font_size'] = 10
            apply_ui_preferences(root,cfg)
            root.geometry('1100x740'); root.update()
            batch = BatchWindow(ui); root.update()
            batch.destroy()
            settings = SettingsWindow(ui); root.update()
            assert not settings.speak_var.get()
            # SettingsWindow is a wrapper in original project.
            for child in root.winfo_children():
                if isinstance(child, tk.Toplevel): child.destroy()
            fixture = os.path.join(tmp, 'file.pdf')
            import pymupdf
            doc = pymupdf.open(); doc.new_page(); doc.save(fixture); doc.close()
            ui.sumatra = 'fake.exe'
            jobs = []
            voice_done = Future()
            # Keep speech unfinished throughout: confirmation must never wait for it.
            with patch.object(ui.queue, 'add', side_effect=lambda *args: jobs.append(args)), \
                    patch('notifications.speak_amount', return_value=voice_done) as speak, \
                    patch.object(app.messagebox, 'showinfo') as popup, \
                    patch.object(app.messagebox, 'showwarning') as warning, \
                    patch.object(app.messagebox, 'showerror') as error:
                cancelled = ui._enqueue([fixture, fixture], cfg.active())
                cancelled.confirm()  # 预检完成前不能提交。
                cancelled.copies_var.set('4')  # Selection during conversion must be retained.
                assert not jobs
                wait_until(root, lambda: cancelled.ready)
                wait_until(root, lambda: ui.default_printer == 'mock-printer')
                assert cancelled.future.result().preset['copies'] == 4
                speak.assert_not_called()
                assert not jobs
                cancelled_pdf = cancelled.future.result().items[0][1]
                cancelled.cancel()
                cancelled.confirm()
                root.update()
                assert not jobs
                assert not os.path.exists(cancelled_pdf)
                assert not cfg.data['history']
                speak.assert_not_called()

                ui.set_sound_enabled(True)
                assert ui.sound_var.get() and cfg.data['pricing']['speak']
                confirmation = ui._enqueue([fixture, fixture], cfg.active())
                assert not jobs
                wait_until(root, lambda: confirmation.ready)
                prepared = confirmation.future.result()
                assert not jobs
                speak.assert_called_once()
                assert f'计划用纸{prepared.sheets}张' in speak.call_args.args[0]
                assert f'打印金额{prepared.amount:.2f}元' in speak.call_args.args[0]
                assert f'计划用纸 {prepared.sheets} 张' in confirmation.label.cget('text')
                assert f'¥{prepared.amount:.2f}' in confirmation.label.cget('text')
                original_sheets, original_amount = prepared.sheets, prepared.amount
                original_copies = prepared.preset.get('copies', 1)
                for invalid in ('', '0', '-1', '1.5', '1000', 'abc'):
                    confirmation.copies_var.set(invalid)
                    confirmation._apply_copies()
                    confirmation.confirm()
                    assert not confirmation.ready and not jobs
                pending_voice = Future()
                with patch('notifications.speak_amount', return_value=pending_voice):
                    confirmation.copies_var.set('2')
                    confirmation._apply_copies()
                old_generation = confirmation._voice_generation
                confirmation.copies_var.set('3')
                pending_voice.set_result(None)
                confirmation._poll_voice(old_generation)
                assert not confirmation.ready
                wait_until(root, lambda: confirmation.ready)
                assert prepared.preset['copies'] == 3
                assert cfg.active().get('copies', 1) == original_copies
                assert prepared.sheets == original_sheets // original_copies * 3
                assert prepared.amount == original_amount / original_copies * 3
                assert f'¥{prepared.amount:.2f}' in confirmation.label.cget('text')
                assert speak.call_count == 2
                assert f'打印金额{prepared.amount:.2f}元' in speak.call_args.args[0]
                from PIL import ImageGrab
                window = confirmation.win
                ImageGrab.grab(bbox=(window.winfo_rootx(), window.winfo_rooty(),
                                    window.winfo_rootx() + window.winfo_width(),
                                    window.winfo_rooty() + window.winfo_height())).save(
                                        os.path.join(tmp, '小韩快捷打印-确认预览.png'))
                assert not voice_done.done()
                assert str(confirmation.confirm_button.cget('state')) == 'normal'
                confirmation.confirm()
                assert len(jobs) == 2
                confirmation.confirm()
                assert len(jobs) == 2
                assert ui.pending_jobs == 2
                retained = [job[0] for job in jobs]
                assert all(path != fixture and os.path.exists(path) for path in retained)
                result = printer.PrintResult(True, pages=3, sheets=2, amount='0.40', count_known=True)
                for path, preset, engine, callback in jobs:
                    assert preset['copies'] == 3
                    assert '3x' in printer.build_print_settings(preset)
                    callback(path, result)
                    root.update()
                assert ui.pending_jobs == 0
                assert all(not os.path.exists(path) for path in retained)
                popup.assert_not_called()
                warning.assert_not_called()
                error.assert_not_called()
                assert speak.call_count == 2  # 已播报最新份数，成功提交后不重复播报。
            assert len(cfg.data['history']) == 2
            for record in cfg.data['history']:
                assert record['file'] == 'file.pdf'
                assert record['pages'] == 3 and record['sheets'] == 2
                assert record['amount'] == '0.40'
                assert record['state'] == '已发送'
            assert not errors, errors
            root.update()
            ImageGrab.grab(bbox=(root.winfo_rootx(), root.winfo_rooty(),
                                root.winfo_rootx() + root.winfo_width(),
                                root.winfo_rooty() + root.winfo_height())).save(
                                    os.path.join(tmp, 'DropPrint-preview.png'))
            root.destroy()
    print('PASS UI resizing / settings / mandatory preflight / cancellation / single submission / history')

if __name__ == '__main__':
    main()
