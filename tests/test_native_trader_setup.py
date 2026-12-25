"""Offline hosted-setup stage and safe folder-command checks."""
import importlib.util,sys,tempfile,unittest,zipfile,io
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"packaging/native_windows"))
import build_trader_fixture as build
import trader_launch as launcher

class NativeTraderSetupTests(unittest.TestCase):
    def test_distinct_trader_fixture_variants_are_allowlisted(self):
        old=(ROOT/"packaging/trader_entry.py").read_bytes()
        a,b,bad=(build.build_variant(ROOT,n) for n in ("A","B","BROKEN"))
        self.assertEqual(a,build.build_variant(ROOT,"A"))
        self.assertEqual(len({build.sha(d) for d in (a,b,bad)}),3)
        self.assertEqual(old,(ROOT/"packaging/trader_entry.py").read_bytes())
        for d in (a,b,bad):
            build.package.validate(d,build.sha(d))
            with zipfile.ZipFile(io.BytesIO(d)) as z:
                self.assertNotIn("monstera/cli.py",z.namelist())
                self.assertFalse(any(n.endswith((".key",".sqlite3",".env")) for n in z.namelist()))
    def test_explicit_selected_folder_command_has_no_shell_and_no_secret(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);app=root/"Trader program";(app/"runtime").mkdir(parents=True);(app/"tools").mkdir()
            (app/"runtime/python.exe").write_bytes(b"fixture")
            (app/"tools/trader_tool.py").write_bytes(b"fixture")
            state=root/"Private fictional state";state.mkdir()
            args=launcher.command(app,state)
            self.assertEqual(args[-3:],["--state-dir",str(state),"--open"])
            self.assertEqual(args[0],str(app/"runtime/python.exe"))
            self.assertEqual(launcher.command(app,None,self_test=True)[-1],"--self-test")
            with self.assertRaises(ValueError):launcher.command(app,app)
            with self.assertRaises(ValueError):launcher.command(app,root)
            with self.assertRaises(ValueError):launcher.command(app,None)
    def test_native_products_have_separate_root_appid_and_shortcuts(self):
        lab=(ROOT/"packaging/native_windows/fixture_setup.iss").read_text()
        trader=(ROOT/"packaging/native_windows/trader_fixture_setup.iss").read_text()
        self.assertIn("MonsteraLabNativeFixture",lab);self.assertNotIn("MonsteraLabNativeFixture",trader)
        self.assertIn("MonsteraTraderNativeFixture",trader)
        self.assertNotEqual(next(x for x in lab.splitlines() if x.startswith("AppId=")),
                            next(x for x in trader.splitlines() if x.startswith("AppId=")))
        self.assertIn("program\\trader-activation.lock",trader)
        self.assertIn("Monstera-Trader-Setup",trader)

if __name__=="__main__":unittest.main()
