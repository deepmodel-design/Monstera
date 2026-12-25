"""Local native shortcut entry: choose a private fictional Trader folder.

No downloads, broker credentials, personal data export, saved selection or
auto-activation. The installed read-only Trader package enforces the actual
fictional state contract. The chooser merely selects a directory.
"""
import argparse
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import sys


def checked_directory(path):
    p=Path(path).absolute()
    if ".." in p.parts or not p.is_dir():
        raise ValueError("select an existing fictional directory")
    for item in (p,*p.parents):
        if item.is_symlink() or getattr(os,"isjunction",lambda _:False)(item):
            raise ValueError("linked directory refused")
    return p


def disjoint(a,b):
    if a==b or a in b.parents or b in a.parents:
        raise ValueError("fixture state must be outside the installed program")


def choose_folder():
    if sys.platform!="win32":
        raise RuntimeError("Windows folder selector required")
    class BrowseInfo(ctypes.Structure):
        _fields_=[("hwndOwner",wintypes.HWND),("pidlRoot",ctypes.c_void_p),
                  ("pszDisplayName",wintypes.LPWSTR),("lpszTitle",wintypes.LPCWSTR),
                  ("ulFlags",wintypes.UINT),("lpfn",ctypes.c_void_p),
                  ("lParam",ctypes.c_ssize_t),("iImage",ctypes.c_int)]
    shell=ctypes.WinDLL("shell32",use_last_error=True)
    ole=ctypes.WinDLL("ole32",use_last_error=True)
    ole.CoInitializeEx.argtypes=(ctypes.c_void_p,wintypes.DWORD)
    ole.CoInitializeEx.restype=ctypes.c_long
    result=ole.CoInitializeEx(None,2) # single-threaded apartment, only in chooser process
    if result<0:
        raise RuntimeError("Native folder dialog initialization failed")
    try:
        browse=shell.SHBrowseForFolderW
        browse.argtypes=(ctypes.POINTER(BrowseInfo),);browse.restype=ctypes.c_void_p
        get_path=shell.SHGetPathFromIDListW
        get_path.argtypes=(ctypes.c_void_p,wintypes.LPWSTR);get_path.restype=wintypes.BOOL
        ole.CoTaskMemFree.argtypes=(ctypes.c_void_p,);ole.CoTaskMemFree.restype=None
        name=ctypes.create_unicode_buffer(260);path=ctypes.create_unicode_buffer(260)
        info=BrowseInfo(None,None,ctypes.cast(name,wintypes.LPWSTR),
                        "Select an existing private FICTIONAL Trader state folder",0x0001|0x0040,
                        None,0,0)
        pidl=browse(ctypes.byref(info))
        if not pidl:return None
        try:
            if not get_path(pidl,path) or not path.value:
                raise ValueError("The selected folder does not have a local filesystem path")
            return Path(path.value)
        finally:ole.CoTaskMemFree(pidl)
    finally:ole.CoUninitialize()


def command(app,state,*,self_test=False):
    app=checked_directory(app)
    state=checked_directory(state) if state is not None else None
    if state is not None:disjoint(app,state)
    exe=app/"runtime"/"python.exe";installer=app/"tools"/"trader_tool.py"
    for p in (exe,installer):
        if not p.is_file() or p.is_symlink() or getattr(os,"isjunction",lambda _:False)(p):
            raise ValueError("installed runtime or tool unavailable")
    base=[str(exe),str(installer),"launch","--root",str(app/"program"),"--"]
    if self_test:
        if state is not None:raise ValueError("self-test must not read state")
        return base+["--self-test"]
    if state is None:raise ValueError("select a fictional directory")
    return base+["--state-dir",str(state),"--open"]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    args=p.parse_args()
    if sys.platform!="win32":p.error("Windows launcher required")
    app=Path(__file__).absolute().parent.parent
    if args.self_test:
        return subprocess.call(command(app,None,self_test=True),cwd=app)
    try:
        chosen=choose_folder()
        if chosen is None:return 0
        subprocess.Popen(command(app,chosen),cwd=app,creationflags=subprocess.CREATE_NEW_CONSOLE)
        return 0
    except (OSError,ValueError,RuntimeError):
        ctypes.windll.user32.MessageBoxW(None,"The private fictional folder or installed viewer could not be opened. No real data was accessed.",
                                         "Monstera Trader fixture",0x10)
        return 1


if __name__=="__main__":raise SystemExit(main())
