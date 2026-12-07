"""Windows 离线语音播报，串行执行避免多笔金额同时朗读。"""
from concurrent.futures import ThreadPoolExecutor
from winutil import run_ps

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='amount-voice')


def speak_amount(text, on_error=None):
    def work():
        safe = text.replace("'", "''")
        code, _, err = run_ps("$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Speech; "
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; try { "
            "$v=$s.GetInstalledVoices() | Where-Object {$_.Enabled -and $_.VoiceInfo.Culture.Name -like 'zh-*'} | Select-Object -First 1; "
            "if ($v) {$s.SelectVoice($v.VoiceInfo.Name)}; "
            f"$s.Speak('{safe}')" + " } finally {$s.Dispose()}", timeout=60)
        if code:
            message = '语音播报不可用，请检查 Windows 语音设置。'
            if on_error:
                on_error(message)
            raise RuntimeError(message)
    return _executor.submit(work)
