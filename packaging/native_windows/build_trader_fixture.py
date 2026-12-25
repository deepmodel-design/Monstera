"""Stage private Trader native fixture installer from exact public source."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import sys

from build_fixture import ROOT, VERSION, RUNTIME_SHA, RUNTIME_URL, stage_runtime
sys.path.insert(0,str(ROOT/"packaging"))
import trader_package as package

def sha(data):return hashlib.sha256(data).hexdigest()

def build_variant(source,variant):
    if variant=="A":return package.build(source)
    if variant not in ("B","BROKEN"):raise ValueError("unknown fixture variant")
    with tempfile.TemporaryDirectory(prefix="monstera-trader-native-") as d:
        temp=Path(d);(temp/"monstera").mkdir();(temp/"packaging").mkdir()
        for name in package.MODULES:
            (temp/"monstera"/(name+".py")).write_bytes((source/"monstera"/(name+".py")).read_bytes())
        entry=(source/"packaging/trader_entry.py").read_bytes()
        if variant=="B":entry+=b"\n# distinct reviewed fictional Trader revision B\n"
        else:entry=b"raise RuntimeError('intentionally broken fictional Trader fixture candidate')\n"
        (temp/"packaging/trader_entry.py").write_bytes(entry)
        return package.build(temp)

def stage(runtime_zip,output,variant):
    output=Path(output).absolute()
    if output.exists():raise ValueError("output stage must be new")
    data=Path(runtime_zip).read_bytes()
    if sha(data)!=RUNTIME_SHA:raise ValueError("official runtime hash mismatch")
    output.mkdir(parents=True)
    inventory=stage_runtime(data,output/"runtime")
    (output/"runtime.zip").write_bytes(data)
    viewer=build_variant(ROOT,variant);approved=package.sha(viewer)
    (output/"candidate.pyz").write_bytes(viewer)
    for name in ("viewer_package.py","trader_package.py"):
        (output/name).write_bytes((ROOT/"packaging"/name).read_bytes())
    for name in ("trader_launch.py","trader_tool.py"):
        (output/name).write_bytes((ROOT/"packaging/native_windows"/name).read_bytes())
    (output/"native-install.marker").write_text("MONSTERA_FICTIONAL_NATIVE_TRADER_SETUP_V1",encoding="ascii")
    manifest={"fixture_only":True,"product":"Trader","variant":variant,
              "official_runtime_version":VERSION,"official_runtime_url":RUNTIME_URL,
              "official_runtime_sha256":RUNTIME_SHA,"approved_fixture_package_sha256":approved,
              "runtime_members":inventory,"installer_source_sha256":sha((output/"trader_package.py").read_bytes()),
              "launcher_source_sha256":sha((output/"trader_launch.py").read_bytes()),
              "native_tool_sha256":sha((output/"trader_tool.py").read_bytes())}
    (output/"native-build-manifest.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
    return manifest

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runtime-zip",required=True,type=Path)
    p.add_argument("--stage",required=True,type=Path)
    p.add_argument("--variant",choices=("A","B","BROKEN"),default="A")
    a=p.parse_args();print(json.dumps(stage(a.runtime_zip,a.stage,a.variant),sort_keys=True))

if __name__=="__main__":main()
