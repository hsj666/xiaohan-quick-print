"""Check confirmation controls stay inside resized client area; no real printing."""
import tkinter as tk
from concurrent.futures import Future
from types import SimpleNamespace
from unittest.mock import patch
import preflight
from ui_common import apply_theme

root = tk.Tk()
apply_theme(root)
root.geometry('820x500')
app = SimpleNamespace(root=root, default_printer='RICOH Aficio MP 7502 [002673ABDC7E]')
future = Future()
with patch.object(preflight._executor, 'submit', return_value=future):
    dialog = preflight.PreflightWindow(app, ['长文件名测试' * 10 + '.docx'],
                                     {'paper': 'A4', 'color': 'mono', 'duplex': 'simplex'}, 'mock')
root.update()
for size in ('591x475', '380x320', '680x580', '1000x700'):
    dialog.win.geometry(size)
    root.update()
    button = dialog.confirm_button
    x = button.winfo_rootx() - dialog.win.winfo_rootx()
    y = button.winfo_rooty() - dialog.win.winfo_rooty()
    assert x >= 0 and y >= 0
    assert x + button.winfo_width() <= dialog.win.winfo_width(), size
    assert y + button.winfo_height() <= dialog.win.winfo_height(), size
    assert dialog.label.winfo_width() <= dialog.win.winfo_width(), size
    print('PASS buttons and wrapping', size)
dialog.cancel()
root.destroy()
future.cancel()
