"""Build local distributions from a reviewed, history-free file selection."""
import argparse
import base64
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile

from check_release import MODULES, ROOT, UI, check, check_text


SOURCE = {
    ".gitattributes", ".gitignore", ".github/workflows/tests.yml",
    "pyproject.toml", "MANIFEST.in", "LICENSE", "THIRD_PARTY.md",
    "README.md", "README.en.md", "CONTRIBUTING.md", "SECURITY.md", "CHANGELOG.md",
    "docs/format.md", "docs/releasing.md", "examples/demo.py", "examples/path.csv",
    "examples/circuit.py", "docs/studio.md", "docs/studio.en.md", "tests/test_studio.py",
    "tests/test_core.py", "tests/test_gpu.py", "tests/test_release.py",
    "tools/check_release.py", "tools/dependencies.py", "tools/prepare_release.py",
} | UI | {f"course_splat/{mod}.py" for mod in MODULES}
GENERATED = {"PKG-INFO", "setup.cfg"} | {
    f"course_splat.egg-info/{name}" for name in
    ("PKG-INFO", "SOURCES.txt", "entry_points.txt", "requires.txt",
     "dependency_links.txt", "top_level.txt")
}


# Only the reviewed, lossless comparison plates belong in the gallery.
# These files never enter the Python source distribution or wheel.
PAGE = "docs/demo/index.html"
PLATES = {
    "aso.webp": "fcad6d729ce50f95e143039a3a4d3efd3eb5c7048e917dd94884c4c4e49e8325",
    "tokyo.webp": "6c56569dcd6b88da9350cda5cdec579dea888c088e1addd669db4c6b0333253c",
    "circuit.webp": "2f452e85a229d9ae4ac5e330cf17305bcdb2c6bce995ce8a8d29093f37fc4bd0",
    "circuit-120k.webp": "d647d28621d0fcf7e479f902e8064fa2009c6c7431be82b009c0220ccc72af44",
}


def checked_file(root, name):
    path = root / name
    if path.resolve() != path.absolute() or not path.is_file():
        raise ValueError(f"missing or redirected file: {name}")
    return path.read_bytes()


def gallery(root=ROOT):
    root = root.resolve(strict=True)
    page = checked_file(root, PAGE)
    check_text(PAGE, page)
    files = {PAGE: page}
    for filename, digest in PLATES.items():
        name = "docs/demo/" + filename
        data = checked_file(root, name)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"unreviewed comparison image: {name}")
        reference = f"'{filename}'".encode("ascii")
        if page.count(reference) != 1:
            raise ValueError(f"expected one demo reference to {filename}")
        files[name] = data
        page = page.replace(reference, b"'data:image/webp;base64," + base64.b64encode(data) + b"'")
    return files, page


def snapshot(root=ROOT):
    # Windows CI may supply a short alias or junction for the temp root.
    # Compare every member against one canonical base, keeping member checks strict.
    root = root.resolve(strict=True)
    files = {}
    for name in sorted(SOURCE):
        data = checked_file(root, name)
        check_text(name, data)
        files[name] = data
    return files


def source_zip(path, files):
    with zipfile.ZipFile(path, "x") as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo("course-splat/" + name)
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)


def check_sdist(path, files):
    prefix = path.name.removesuffix(".tar.gz") + "/"
    seen = set()
    with tarfile.open(path, "r:gz") as archive:
        for item in archive:
            if item.isdir() and item.name in {prefix.rstrip("/"), prefix+"docs", prefix+"tests",
                                               prefix+"tools", prefix+"examples", prefix+".github",
                                               prefix+".github/workflows", prefix+"course_splat",
                                               prefix+"course_splat.egg-info"}:
                continue
            name = item.name.removeprefix(prefix)
            if (not item.isfile() or name == item.name or name in seen or
                    (name not in files and name not in GENERATED)):
                raise ValueError(f"unexpected sdist entry: {item.name}")
            data = archive.extractfile(item).read()
            check_text(name, data)
            if name in files and data != files[name]:
                raise ValueError(f"sdist differs from source: {name}")
            seen.add(name)
    if missing := (set(files) | {"PKG-INFO"}) - seen:
        raise ValueError(f"missing sdist entries: {sorted(missing)}")


def prepare(dest):
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise ValueError("choose an empty output directory")
    files = snapshot()
    media, standalone = gallery()
    # Only the source ZIP carries the synthetic Studio screenshot.
    shot = checked_file(ROOT.resolve(strict=True), "docs/studio.webp")
    if hashlib.sha256(shot).hexdigest() != "0edb26bbeebdd0dbf2d7ac854b5794c40ecab2bf5f1b12d8396afa99f86df348":
        raise ValueError("unreviewed Studio illustration")
    media["docs/studio.webp"] = shot
    version = tomllib.loads(files["pyproject.toml"].decode())["project"]["version"]
    with tempfile.TemporaryDirectory() as tmp:
        src, dist = Path(tmp)/"src", Path(tmp)/"dist"
        dist.mkdir()
        for name, data in files.items():
            target = src / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        subprocess.run([sys.executable, "-c", "from setuptools.build_meta import build_sdist; "
                        "build_sdist('../dist')"], cwd=src, check=True)
        sdist = dist / f"course_splat-{version}.tar.gz"
        check_sdist(sdist, files)
        subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-index", "--no-deps",
                        "--no-build-isolation", "--no-cache-dir", "-w", str(dist), str(sdist)],
                       cwd=src, check=True)
        wheel = dist / f"course_splat-{version}-py3-none-any.whl"
        check(wheel)
        source = dist / f"course-splat-{version}-source.zip"
        source_zip(source, {**files, **media})
        demo = dist / "Course-Splat-Demo.html"
        demo.write_bytes(standalone)
        artifacts = [source, sdist, wheel, demo]
        sums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in artifacts)
        checksums = dist / "SHA256SUMS.txt"
        checksums.write_bytes(sums.encode("ascii"))
        dest.mkdir(parents=True, exist_ok=True)
        for p in [*artifacts, checksums]:
            with p.open("rb") as src_file, (dest/p.name).open("xb") as output:
                shutil.copyfileobj(src_file, output)
        print(f"Verified {len(files)} source files and {len(media)} gallery files. Local outputs in {dest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    prepare(parser.parse_args().dest)
