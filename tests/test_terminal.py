"""Cross-platform no-echo prompt precondition and actual redirected CLI checks."""
import os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import Mock, patch
from monstera import terminal

ROOT=Path(__file__).resolve().parents[1]

class PrivateConsoleTests(unittest.TestCase):
    def test_nonconsole_and_closed_stream(self):
        self.assertFalse(terminal.private_console(Mock(isatty=lambda:False)))
        broken=Mock()
        broken.isatty.side_effect=OSError("closed")
        self.assertFalse(terminal.private_console(broken))

    def test_windows_character_device_needs_console_mode(self):
        apparent_tty=Mock(isatty=lambda:True)
        with patch.object(terminal.sys,"platform","win32"), patch.object(
            terminal,"_windows_console",return_value=False) as probe:
            self.assertFalse(terminal.private_console(apparent_tty))
            probe.assert_called_once_with(apparent_tty)
        with patch.object(terminal.sys,"platform","win32"), patch.object(
            terminal,"_windows_console",return_value=True):
            self.assertTrue(terminal.private_console(apparent_tty))
        with patch.object(terminal.sys,"platform","win32"), patch.object(
            terminal,"_windows_console",side_effect=OSError("bad handle")):
            self.assertFalse(terminal.private_console(apparent_tty))

    def test_actual_devnull_and_pipe_probe(self):
        argv=[sys.executable,"-c","from monstera.terminal import private_console; print(private_console())"]
        for stdin in (subprocess.DEVNULL,subprocess.PIPE):
            result=subprocess.run(argv,cwd=ROOT,stdin=stdin,capture_output=True,text=True,timeout=8)
            self.assertEqual(result.returncode,0)
            self.assertEqual(result.stdout.strip(),"False")

    def test_actual_redirected_backup_commands_reject_before_prompt(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            commands=[
                ["-m","monstera.cli","fixture-backup-preview","--backup",str(root/"missing.mfb"),"--fixture-id","FIXTURE_TEST"],
                ["-m","monstera.governed_backup","preview","--backup",str(root/"missing.mgb"),"--fixture-id","FIXTURE_TEST"],
                ["-m","monstera.cli","trader-viewer","--state-dir",str(root/"state"),"--backup",str(root/"missing.mfb"),"--fixture-id","FIXTURE_TEST"],
            ]
            for command in commands:
                for stdin in (subprocess.DEVNULL,subprocess.PIPE):
                    result=subprocess.run([sys.executable,*command],cwd=ROOT,stdin=stdin,capture_output=True,text=True,timeout=8)
                    self.assertNotEqual(result.returncode,0)
                    self.assertIn("interactive",result.stderr.lower())
                    self.assertNotIn("Fixture recovery secret:",result.stderr)
            self.assertFalse(any(root.iterdir()))

if __name__=="__main__":unittest.main()
