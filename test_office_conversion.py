"""Office conversion regressions: no real COM activation or printing."""
import base64
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import printer
import winutil


class PowerShellTests(unittest.TestCase):
    def test_unicode_transport_and_clean_error(self):
        xml = '#< CLIXML\n<Objs xmlns="http://schemas.microsoft.com/powershell/2004/04"><S S="Error">没有注册类 80040154_x000D__x000A_+ secret script_x000D__x000A_+ CategoryInfo : error</S><S S="Information">ignore me</S></Objs>'
        with patch.object(winutil, 'is_windows', return_value=True), patch.object(
                winutil.subprocess, 'run', return_value=Mock(returncode=1,
                stdout='打印机中文😀'.encode(), stderr=xml.encode())) as run:
            code, out, error = winutil.run_ps("Write-Output '中文😀'", timeout=7)
        self.assertEqual((code, out, error), (1, '打印机中文😀', '没有注册类 80040154'))
        command = run.call_args.args[0]
        script = base64.b64decode(command[-1]).decode('utf-16-le')
        self.assertIn('UTF8Encoding', script)
        self.assertIn("Write-Output '中文😀'", script)
        self.assertIn('-STA', command)
        self.assertEqual(run.call_args.kwargs['timeout'], 7)

    def test_clixml_escapes_and_malformed(self):
        xml = '<Objs><S S="Error">_xD83D__xDE00_ _x005F_x0041_ &amp; 中文</S></Objs>'
        self.assertEqual(winutil.powershell_error_text(xml), '😀 _x0041_ & 中文')
        error = winutil.powershell_error_text('#< CLIXML\n<Objs broken')
        self.assertNotIn('<', error)
        self.assertIn('无法读取', error)

    def test_timeout_and_launch_errors_do_not_expose_command(self):
        for exc, expected in ((subprocess.TimeoutExpired('SECRET_SCRIPT', 3), '超时'),
                              (FileNotFoundError('SECRET_SCRIPT'), '找不到'),
                              (PermissionError('SECRET_SCRIPT'), '权限')):
            with self.subTest(exc=exc), patch.object(winutil, 'is_windows', return_value=True), patch.object(winutil.subprocess, 'run', side_effect=exc):
                code, _, error = winutil.run_ps('SECRET_SCRIPT', timeout=3)
            self.assertNotEqual(code, 0)
            self.assertIn(expected, error)
            self.assertNotIn('SECRET', error)


class ConversionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = os.path.join(self.temp.name, "中文 O'Brien 😀.docx")
        with open(self.source, 'wb') as stream:
            stream.write(b'mocked document')
        self.outdir = os.path.join(self.temp.name, 'export')
        os.mkdir(self.outdir)
        self.addCleanup(patch.stopall)
        patch.object(printer, 'is_windows', return_value=True).start()
        patch.object(printer.tempfile, 'mkdtemp', return_value=self.outdir).start()

    def test_success_unicode_quoting_and_output_ownership(self):
        def run(script, timeout):
            self.assertIn(self.source.replace("'", "''"), script)
            self.assertEqual(timeout, 9)
            with open(os.path.join(self.outdir, 'converted.pdf'), 'wb') as stream:
                stream.write(b'%PDF-mock')
            return 0, '', ''
        with patch.object(printer, 'run_ps', side_effect=run):
            ok, output, error = printer.convert_office_to_pdf(self.source, timeout=9)
        self.assertTrue(ok, error)
        self.assertTrue(os.path.isfile(output))
        printer.PreparedDocument(output, 1, self.outdir).close()
        self.assertFalse(os.path.exists(self.outdir))
        self.assertTrue(os.path.exists(self.source))

    def test_missing_com_and_xml_never_leak_script(self):
        xml = '#< CLIXML\n<Objs><S S="Error">80040154 class not registered_x000A_+ SECRET_SCRIPT</S></Objs>'
        with patch.object(printer, 'run_ps', return_value=(1, '', xml)):
            ok, output, error = printer.convert_office_to_pdf(self.source)
        self.assertFalse(ok)
        self.assertEqual(output, '')
        self.assertIn('COM 未注册', error)
        self.assertIn('Office/WPS', error)
        self.assertNotIn('SECRET', error)
        self.assertNotIn('<', error)
        self.assertFalse(os.path.exists(self.outdir))

    def test_timeout_partial_and_unexpected_failure_cleanup(self):
        for failure in ('timeout', 'partial', 'empty', 'missing', 'exception'):
            with self.subTest(failure=failure):
                os.makedirs(self.outdir, exist_ok=True)
                def run(*args, **kwargs):
                    if failure != 'missing':
                        with open(os.path.join(self.outdir, 'converted.pdf'), 'wb') as stream:
                            stream.write(b'' if failure == 'empty' else b'partial')
                    if failure == 'exception':
                        raise RuntimeError('SECRET_SCRIPT')
                    return (0 if failure in ('empty', 'missing') else 1), '', ('timeout' if failure == 'timeout' else 'SECRET_SCRIPT')
                with patch.object(printer, 'run_ps', side_effect=run):
                    ok, output, error = printer.convert_office_to_pdf(self.source, timeout=4)
                self.assertFalse(ok)
                self.assertEqual(output, '')
                self.assertNotIn('SECRET', error)
                self.assertFalse(os.path.exists(self.outdir))
                if failure == 'timeout':
                    self.assertIn('4 秒', error)

    def test_invalid_input_never_starts_powershell(self):
        with patch.object(printer, 'run_ps') as run:
            self.assertFalse(printer.convert_office_to_pdf(self.source + '.docx')[0])
            self.assertFalse(printer.convert_office_to_pdf(self.source + '.exe')[0])
        run.assert_not_called()


@unittest.skipUnless(os.name == 'nt' and shutil.which('powershell.exe'), 'Windows PowerShell required')
class MockComScriptTests(unittest.TestCase):
    def test_real_powershell_with_fake_com_fallback_and_cleanup(self):
        # Execute the production script with fake COM objects. New-Object is
        # shadowed, so no installed Office application can be started.
        fake = r"""
function New-Object {
 param($ComObject)
 Add-Content -LiteralPath $trace -Value "create:$ComObject" -Encoding UTF8
 if ($ComObject -match '^(Word|Excel|PowerPoint)\.') { throw '80040154' }
 $document = [pscustomobject]@{}
 $document | Add-Member ScriptMethod ExportAsFixedFormat { param($a,$b)
   if ($a -is [string]) { $target = $a } else { $target = $b }
   [IO.File]::WriteAllText($target, '%PDF-mock')
 }
 $document | Add-Member ScriptMethod SaveAs { param($target,$format)
   [IO.File]::WriteAllText($target, '%PDF-mock')
 }
 $document | Add-Member ScriptMethod Close { Add-Content -LiteralPath $trace -Value 'close' }
 $collection = [pscustomobject]@{ Document = $document }
 $collection | Add-Member ScriptMethod Open { return $this.Document }
 $app = [pscustomobject]@{ Documents=$collection; Workbooks=$collection; Presentations=$collection }
 $app | Add-Member ScriptMethod Quit { Add-Content -LiteralPath $trace -Value 'quit' }
 return $app
}
"""
        for ext, office, wps in (('docx', 'Word', 'KWPS'), ('xlsx', 'Excel', 'KET'), ('pptx', 'PowerPoint', 'KWPP')):
            with self.subTest(ext=ext), tempfile.TemporaryDirectory() as temp:
                trace = os.path.join(temp, 'trace.txt')
                output = os.path.join(temp, '中文.pdf')
                script = "$trace = '" + trace.replace("'", "''") + "'\n" + fake
                script += printer.OFFICE_PS.format(SRC=('中文.' + ext), OUT=output.replace("'", "''"))
                code, _, error = winutil.run_ps(script, timeout=20)
                self.assertEqual(code, 0, error)
                self.assertTrue(os.path.isfile(output))
                with open(trace, encoding='utf-8-sig') as stream:
                    calls = stream.read().splitlines()
                self.assertEqual(calls, ['create:' + office + '.Application', 'create:' + wps + '.Application', 'close', 'quit'])


if __name__ == '__main__':
    unittest.main()
