# -*- coding: utf-8 -*-
"""在 wine 下运行 PyInstaller：把 isolated 子进程机制降级为同进程执行。

wine 下 PyInstaller 的 isolated 子进程会因句柄问题直接死掉，
这里把 decorate / call 换成直通，逻辑不变，只是不再开子进程。
"""
import functools
import sys

import PyInstaller.isolated as iso


def _passthrough_decorate(func=None, **_kwargs):
    if func is None:
        return _passthrough_decorate

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)

    return wrapper


def _passthrough_call(function, *args, **kwargs):
    return function(*args, **kwargs)


iso.decorate = _passthrough_decorate
iso.call = _passthrough_call

from PyInstaller.__main__ import run  # noqa: E402

if __name__ == "__main__":
    run(sys.argv[1:])
