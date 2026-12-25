"""Build source-only staging for an unsigned, offline Lab fixture Setup.exe.

Only the pinned public CPython embeddable ZIP and exact allowlisted
viewer source are used. No real state, secrets, keys, or external installer
downloads. B and broken are isolated fixture acceptance variants only.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import stat
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"packaging"))
import viewer_package as package

VERSION="3.14.11"
RUNTIME_SHA="52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
RUNTIME_URL=f"https://www.python.org/ftp/python/{VERSION}/python-{VERSION}-embed-amd64.zip"
MAX_ARCHIVE=25*1024*1024
MAX_EXPANDED=100*1024*1024
MEMBER=re.compile(r"[A-Za-z0-9_.-]{1,100}")
REQUIRED={"python.exe","pythonw.exe","python314.dll","python3.dll","python314.zip","python314._pth","license.txt"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stage_runtime(data, destination):
    if type(data) is not bytes or len(data)>MAX_ARCHIVE or sha(data)!=RUNTIME_SHA:
        raise ValueError("CPython embed distribution SHA-256 mismatch")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos=z.infolist()
        names=[n.filename.casefold() for n in infos]
        if len(infos)>200 or len(set(names))!=len(names) or not REQUIRED<=set(names):
            raise ValueError("unexpected runtime member inventory")
        size=0
        for info in infos:
            # This reviewed embed ZIP is flat, regular, and does not need
            # extraction of paths or permission-bearing/symlink members.
            if (not MEMBER.fullmatch(info.filename) or info.filename in (".","..")
                or info.is_dir() or info.flag_bits&1
                or stat.S_IFMT(info.external_attr>>16) not in (0,stat.S_IFREG)):
                raise ValueError("unexpected runtime archive member")
            size+=info.file_size
            if size>MAX_EXPANDED:raise ValueError("oversized runtime archive")
        destination.mkdir()
        result={}
        for info in infos:
            blob=z.read(info)
            if len(blob)!=info.file_size:raise ValueError("runtime member size mismatch")
            (destination/info.filename).write_bytes(blob)
            result[info.filename]=sha(blob)
    return result


def build_variant(source, variant):
    if variant=="A":
        return package.build(source)
    # A separate bounded source copy keeps the production checkout pristine.
    import tempfile
    with tempfile.TemporaryDirectory(prefix="monstera-native-source-") as tmp:
        temp=Path(tmp);(temp/"packaging").mkdir();(temp/"monstera").mkdir()
        for name in package.MODULES:
            (temp/"monstera"/(name+".py")).write_bytes((source/"monstera"/(name+".py")).read_bytes())
        entry=(source/"packaging/viewer_entry.py").read_bytes()
        if variant=="B":entry+=b"\n# distinct reviewed fictional install revision B\n"
        elif variant=="BROKEN":entry=b"raise RuntimeError('intentionally broken fictional installer acceptance candidate')\n"
        else:raise ValueError("unknown fixture revision")
        (temp/"packaging/viewer_entry.py").write_bytes(entry)
        return package.build(temp)


def stage(runtime_zip, output, variant):
    output=Path(output).absolute()
    if output.exists():raise ValueError("output stage must be new")
    runtime_zip=Path(runtime_zip);data=runtime_zip.read_bytes()
    if sha(data)!=RUNTIME_SHA:raise ValueError("official runtime hash mismatch")
    output.mkdir(parents=True)
    inventory=stage_runtime(data,output/"runtime")
    (output/"runtime.zip").write_bytes(data)
    viewer=build_variant(ROOT,variant);approved=package.sha(viewer)
    (output/"candidate.pyz").write_bytes(viewer)
    (output/"viewer_package.py").write_bytes((ROOT/"packaging/viewer_package.py").read_bytes())
    (output/"native-install.marker").write_text("MONSTERA_FICTIONAL_NATIVE_SETUP_V1",encoding="ascii")
    # A separately stored revision/hash, generated from exact reviewed
    # source and compiled into Setup. Not a publisher signature.
    manifest={"fixture_only":True,"variant":variant,"official_runtime_version":VERSION,
              "official_runtime_url":RUNTIME_URL,"official_runtime_sha256":RUNTIME_SHA,
              "approved_fixture_package_sha256":approved,"runtime_members":inventory,
              "installer_source_sha256":sha((output/"viewer_package.py").read_bytes())}
    (output/"native-build-manifest.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
    return manifest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runtime-zip",required=True,type=Path)
    p.add_argument("--stage",required=True,type=Path)
    p.add_argument("--variant",choices=("A","B","BROKEN"),default="A")
    args=p.parse_args()
    print(json.dumps(stage(args.runtime_zip,args.stage,args.variant),sort_keys=True))


if __name__=="__main__":main()
