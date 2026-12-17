"""Generate a small synthetic race circuit, with no source scans or textures."""
import argparse
from pathlib import Path

from course_splat.circuit import build, views
from course_splat import ply
from course_splat.files import save_json


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    folder = parser.parse_args().output
    folder.mkdir(parents=True, exist_ok=False)
    cloud = build()
    ply.write(folder/"source.ply", cloud)
    save_json(folder/"train.json", views(False))
    save_json(folder/"test.json", views(True))
    print(f"{len(cloud):,} splats in {folder}")
