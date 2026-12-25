"""Offline staging guard coverage. No network, binary, installer or Windows claims."""
import hashlib
import importlib.util
import io
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("native_fixture_build",ROOT/"packaging/native_windows/build_fixture.py")
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)

def make_zip(extra=None):
    output=io.BytesIO()
    with zipfile.ZipFile(output,"w") as z:
        for name in sorted(builder.REQUIRED):
            z.writestr(name,b"fictional test runtime member")
        if extra:
            for name,is_link in extra:
                info=zipfile.ZipInfo(name)
                info.create_system=3
                info.external_attr=(stat.S_IFLNK|0o777 if is_link else stat.S_IFREG|0o644)<<16
                z.writestr(info,b"fixture extra")
    return output.getvalue()

class NativeSetupStagingTests(unittest.TestCase):
    def test_runtime_pin_before_writes_and_valid_shape(self):
        payload=make_zip()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"runtime"
            with self.assertRaises(ValueError):builder.stage_runtime(payload,root)
            self.assertFalse(root.exists())
            with patch.object(builder,"RUNTIME_SHA",hashlib.sha256(payload).hexdigest()):
                inventory=builder.stage_runtime(payload,root)
            self.assertEqual(set(inventory),builder.REQUIRED)
            self.assertEqual(set(p.name for p in root.iterdir()),builder.REQUIRED)

    def test_reject_link_traversal_and_case_collision_even_for_pinned_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"runtime"
            for extras in ([("../bad.txt",False)],[("..\\bad.txt",False)],[("PYTHON.EXE",False)],[("link.dll",True)]):
                payload=make_zip(extras)
                with patch.object(builder,"RUNTIME_SHA",hashlib.sha256(payload).hexdigest()):
                    with self.assertRaises(ValueError):builder.stage_runtime(payload,root)
                self.assertFalse(root.exists())
            self.assertFalse((Path(tmp)/"bad.txt").exists())

    def test_three_deterministic_package_variants_no_source_writes(self):
        before=(ROOT/"packaging/viewer_entry.py").read_bytes()
        a,b,broken=(builder.build_variant(ROOT,name) for name in ("A","B","BROKEN"))
        self.assertEqual(a,builder.build_variant(ROOT,"A"))
        self.assertEqual(b,builder.build_variant(ROOT,"B"))
        self.assertEqual(len({builder.sha(x) for x in (a,b,broken)}),3)
        self.assertEqual((ROOT/"packaging/viewer_entry.py").read_bytes(),before)
        for data in (a,b,broken):
            builder.package.validate(data,builder.sha(data))
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                self.assertNotIn("monstera/cli.py",z.namelist())
                self.assertFalse(any(n.endswith((".sqlite3",".key",".env")) for n in z.namelist()))

if __name__=="__main__":unittest.main()
