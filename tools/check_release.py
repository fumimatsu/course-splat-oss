"""Check wheel contents and dependency declarations against this source tree."""
import argparse
import ast
from email.parser import BytesParser
from pathlib import Path
import re
import sys
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MODULES = "__init__ __main__ cameras cli files gpu ply reduction refine circuit gui workspace".split()
UI = {"course_splat/studio." + ext for ext in ("html", "css", "js")}
ALLOWED = set(sys.stdlib_module_names) | {"numpy", "torch", "gsplat"}


def check_imports(source):
    for node in ast.walk(ast.parse(source)):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        if isinstance(node, ast.ImportFrom) and not node.level:
            names = [node.module]
        for name in names:
            if name.split(".")[0] not in ALLOWED:
                raise ValueError(f"unexpected external import: {name}")


def check_text(path, data):
    """Flag common accidental disclosures without printing their contents."""
    text = data.decode("utf-8")
    if "\x00" in text or re.search(
        r"(?i)(?:\b[a-z]:[\\/](?:users|src|projects|3dgs)[\\/]|/(?:Users|home)/[^/ ]+/|"
        r"[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|(?:gh[pousr]_|github_pat_)[a-z0-9_]{20,}|"
        r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----)", text
    ):
        raise ValueError(f"review possible private material: {path}")


def check(wheel):
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))["project"]["version"]
    info = f"course_splat-{version}.dist-info/"
    expected = UI | {f"course_splat/{name}.py" for name in MODULES}
    expected.update(info + part for part in [
        "METADATA", "RECORD", "WHEEL", "entry_points.txt", "top_level.txt",
        "licenses/LICENSE", "licenses/THIRD_PARTY.md",
    ])
    with zipfile.ZipFile(wheel) as z:
        if sorted(expected) != sorted(z.namelist()):
            raise ValueError(f"duplicate or unexpected wheel entries: {expected ^ set(z.namelist())}")
        for path in expected:
            data = z.read(path)
            check_text(path, data)
            if path.endswith(".py"):
                check_imports(data)
            if path.endswith(".py") or path in UI:
                if data != (ROOT / path).read_bytes():
                    raise ValueError(f"package file differs from source: {path}")
        for name in ("LICENSE", "THIRD_PARTY.md"):
            if z.read(info + "licenses/" + name) != (ROOT / name).read_bytes():
                raise ValueError(f"license differs from source: {name}")
        meta = BytesParser().parsebytes(z.read(info + "METADATA"))
        if meta["License-Expression"] != "MIT" or meta["Version"] != version:
            raise ValueError("check license and version")
        required = sorted(meta.get_all("Requires-Dist", []))
        if required != ['gsplat==1.5.3; extra == "gpu"', 'numpy>=1.24', 'torch<3,>=2.4; extra == "gpu"']:
            raise ValueError(f"review dependencies before release: {required}")
        print(f"OK: {len(MODULES)} Python modules, MIT and third-party notices, {required}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("wheel", type=Path)
    check(p.parse_args().wheel)
