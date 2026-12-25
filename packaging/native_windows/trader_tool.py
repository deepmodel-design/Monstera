"""Explicit sibling installer imports for the isolated embedded Python runtime."""
import importlib.util
from pathlib import Path
import os
import runpy
import sys

root=Path(__file__).absolute().parent
for p in (root,*root.parents):
    if p.is_symlink() or getattr(os,"isjunction",lambda _:False)(p):
        raise RuntimeError("linked native installer source refused")
files={name:root/(name+".py") for name in ("viewer_package","trader_package")}
for p in files.values():
    if not p.is_file() or p.is_symlink() or getattr(os,"isjunction",lambda _:False)(p):
        raise RuntimeError("native installer source unavailable")
spec=importlib.util.spec_from_file_location("viewer_package",files["viewer_package"])
if spec is None or spec.loader is None:raise RuntimeError("could not load trusted sibling installer")
module=importlib.util.module_from_spec(spec)
sys.modules["viewer_package"]=module
spec.loader.exec_module(module)
runpy.run_path(str(files["trader_package"]),run_name="__main__")
