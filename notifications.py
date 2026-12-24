"""Windows 离线语音播报。关闭声音会中止本程序正在播放和排队的提示。"""
import os
import subprocess
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor

from winutil import CREATE_NO_WINDOW

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='amount-voice')
_lock = threading.Lock()
_muted = threading.Event()

# 由子进程环境传入中文，避免把播报内容拼接进命令或依赖系统代码页。
_SPEECH_SCRIPT = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $v = $s.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'zh-*'
    } | Select-Object -First 1
    if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }
    $s.Speak($env:DROPPRINT_SPEECH)
} finally { $s.Dispose() }
"""


def is_enabled(config_data):
    """沿用旧版 pricing.speak。未设置时默认开启。"""
    pricing = config_data.get('pricing')
    return bool(pricing.get('speak', True)) if isinstance(pricing, dict) else True


def set_enabled(enabled):
    global _muted
    with _lock:
        if not enabled:
            _muted.set()
        elif _muted.is_set():
            # 每批任务保留原来的事件，重新开声后也不会补读已作废的金额。
            _muted = threading.Event()


def _play(text, muted):
    with subprocess.Popen(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-STA', '-Command', _SPEECH_SCRIPT],
        env={**os.environ, 'DROPPRINT_SPEECH': text}, creationflags=CREATE_NO_WINDOW,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ) as voice:
        deadline = time.monotonic() + 60
        while voice.poll() is None:
            if muted.wait(0.05) or time.monotonic() >= deadline:
                voice.terminate()
                return False
        return voice.returncode == 0


def speak_amount(text, on_error=None):
    with _lock:
        muted = _muted
    if muted.is_set():
        done = Future()
        done.set_result(None)
        return done

    def work():
        if muted.is_set():
            return
        try:
            ok = _play(text, muted)
        except (OSError, ValueError):
            ok = False
        if not ok and not muted.is_set():
            message = '语音播报不可用，请检查 Windows 语音设置。'
            if on_error:
                on_error(message)
            raise RuntimeError(message)

    return _executor.submit(work)
