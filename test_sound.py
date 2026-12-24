"""用模拟语音进程验证声音开关，测试期间不播放真实语音。"""
import threading
import unittest
from unittest.mock import MagicMock, Mock, patch

import notifications


class SoundTests(unittest.TestCase):
    def setUp(self):
        notifications.set_enabled(True)
        self.addCleanup(notifications.set_enabled, True)

    def test_legacy_switch_and_default(self):
        self.assertTrue(notifications.is_enabled({}))
        self.assertTrue(notifications.is_enabled({'pricing': {'mono': '0.20'}}))
        self.assertFalse(notifications.is_enabled({'pricing': {'speak': False}}))

    @patch('notifications.subprocess.Popen')
    def test_mute_stops_current_and_skips_queued_speech_after_unmute(self, popen):
        started = threading.Event()
        current, next_voice = MagicMock(), MagicMock()
        current.__enter__.return_value = current
        current.poll.side_effect = started.set
        next_voice.__enter__.return_value = next_voice
        next_voice.poll.return_value = next_voice.returncode = 0
        popen.side_effect = [current, next_voice]
        error = Mock()

        playing = notifications.speak_amount('正在播放', error)
        try:
            self.assertTrue(started.wait(3))
            queued = notifications.speak_amount('已排队', error)
        finally:
            notifications.set_enabled(False)
        muted = notifications.speak_amount('已静音', error)
        notifications.set_enabled(True)
        latest = notifications.speak_amount('重新打开后的金额', error)
        for future in (playing, queued, muted, latest):
            self.assertIsNone(future.result(timeout=3))
        current.terminate.assert_called_once_with()
        next_voice.terminate.assert_not_called()
        error.assert_not_called()
        self.assertEqual(popen.call_count, 2)
        self.assertEqual(popen.call_args.kwargs['env']['DROPPRINT_SPEECH'], '重新打开后的金额')

    @patch('notifications.subprocess.Popen', side_effect=OSError('unavailable'))
    def test_playback_failure_reports_but_muting_does_not(self, popen):
        error = Mock()
        with self.assertRaisesRegex(RuntimeError, '语音播报不可用'):
            notifications.speak_amount('测试', error).result(timeout=3)
        notifications.set_enabled(False)
        notifications.speak_amount('测试', error).result(timeout=3)
        popen.assert_called_once()
        error.assert_called_once()


if __name__ == '__main__':
    unittest.main()
