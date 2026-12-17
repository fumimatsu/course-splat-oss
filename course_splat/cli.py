"""Command line interface. Print one JSON result per successful command."""
import argparse
import csv
import json
from pathlib import Path
import sys
import zipfile

import numpy as np

from . import __version__, cameras, ply, reduction
from .files import save_json


def parser():
    root = argparse.ArgumentParser(prog="course-splat", description="Reduce 3D Gaussian splat PLY files.")
    root.add_argument("--version", action="version", version=__version__)
    sub = root.add_subparsers(dest="command", required=True)

    def command(name, help_text, *args):
        p = sub.add_parser(name, help=help_text)
        for arg in args:
            p.add_argument(arg, type=Path)
        return p

    p = command("gui", "launch the local comparison and export workspace")
    model = p.add_mutually_exclusive_group()
    model.add_argument("--source", type=Path, help="open this PLY in place")
    model.add_argument("--demo", action="store_true", help="start with the synthetic circuit")
    p.add_argument("--views", type=Path, help="camera JSON for --source")
    p.add_argument("--validation", type=Path, help="evaluation camera JSON for --source")
    p.add_argument("--no-browser", action="store_true", help="print the private URL only")
    command("inspect", "check all vertices and show bounds", "source")
    for mode in ("orbit", "path"):
        if mode == "orbit":
            p = command(mode, "generate a Z-up circular camera path", "dest")
            p.add_argument("--center", nargs=3, type=float, required=True, metavar=("X", "Y", "Z"))
            p.add_argument("--radius", type=float, required=True, help="distance in PLY units")
            p.add_argument("--frames", type=int, default=32)
            p.add_argument("--elevation", type=float, default=35.)
            p.add_argument("--offset", type=float, default=0., help="initial azimuth in degrees")
        else:
            p = command(mode, "convert eye, target, up CSV to views", "csv", "dest")
            p.add_argument("--hz", type=float, required=True, help="sample rate of CSV rows")
            p.add_argument("--near-m", type=float, default=.05)
            p.add_argument("--far-m", type=float, default=1000.)
        p.add_argument("--width", type=int, default=800)
        p.add_argument("--height", type=int, default=600)
        p.add_argument("--fov", type=float, default=55., help="vertical degrees")
        p.add_argument("--meters-per-unit", type=float, default=1.)
    for name, help_text in (("reduce", "select and export in one pass"),
                            ("rank", "save scores tied to this exact input PLY"),
                            ("export", "reuse scores or convert PLY layout")):
        p = command(name, help_text, "source", "dest")
        if name != "export":
            mode = p.add_mutually_exclusive_group(required=True)
            mode.add_argument("--views", type=Path, help="visibility scoring (CUDA)")
            mode.add_argument("--area", action="store_true", help="opacity times area proxy (CPU)")
        else:
            p.add_argument("--scores", type=Path, help="saved ranking, requires --count")
        if name != "rank":
            p.add_argument("--count", type=int, required=name == "reduce")
            layout = p.add_mutually_exclusive_group()
            layout.add_argument("--unity", action="store_true", help="export SH3 with normals")
            layout.add_argument("--sh-degree", type=int, choices=range(4))
    p = command("compare", "mean PSNR against original renders (CUDA)", "source", "candidate")
    p.add_argument("--views", type=Path, required=True)
    p = command("refine", "fit a reduced PLY to reference renders (CUDA)", "source", "candidate", "dest")
    p.add_argument("--views", type=Path, required=True)
    p.add_argument("--validation", type=Path, help="disjoint evaluation cameras")
    p.add_argument("--steps", type=int, default=1000)
    return root


def run(a):
    if hasattr(a, "dest") and a.dest.exists():
        raise FileExistsError(f"output exists: {a.dest}")
    if a.command in ("path", "orbit"):
        common = (a.fov, a.width, a.height, a.meters_per_unit)
        if a.command == "orbit":
            data = cameras.orbit(a.center, a.radius, a.frames, a.elevation, *common, a.offset)
        else:
            data = cameras.path_views(a.csv, *common, a.hz, a.near_m, a.far_m)
        save_json(a.dest, data)
        return {"frames": len(data["frames"]), "meters_per_unit": a.meters_per_unit}
    source = ply.read(a.source)
    if a.command == "inspect":
        low, high = np.full(3, np.inf), np.full(3, -np.inf)
        for _, rows in source.chunks():
            ply.validate(rows)
            xyz = ply.columns(rows, ply.XYZ)
            low, high = np.minimum(low, xyz.min(0)), np.maximum(high, xyz.max(0))
        return dict(count=len(source), sh_degree=source.degree, min_xyz=low.tolist(), max_xyz=high.tolist())
    if a.command in ("refine", "compare"):
        from . import refine
        candidate = ply.read(a.candidate)
        views = cameras.load(a.views)
        if a.command == "compare":
            return refine.compare(source, candidate, views)
        test = cameras.load(a.validation) if a.validation else None
        return refine.fit(source, candidate, a.dest, views, a.steps, test)
    if getattr(a, "count", None) is not None and not 0 < a.count <= len(source):
        raise ValueError(f"expected --count between 1 and {len(source)}")
    if a.command == "export":
        if (a.scores is None) != (a.count is None):
            raise ValueError("use --scores and --count together")
        scores = reduction.load(a.scores, a.source, len(source)) if a.scores else None
    else:
        views = cameras.load(a.views) if a.views else None
        scores = reduction.rank(source, views)
        if a.command == "rank":
            return reduction.save(a.dest, a.source, scores, views)
    indices = reduction.select(scores, a.count) if scores is not None else None
    ply.write(a.dest, source, indices, unity=a.unity, degree=a.sh_degree)
    result = ply.read(a.dest)
    return dict(input_count=len(source), count=len(result), sh_degree=result.degree, bytes=a.dest.stat().st_size)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "gui":
            from .gui import launch
            launch(args)
            return 0
        print(json.dumps(run(args), allow_nan=False))
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, zipfile.BadZipFile, csv.Error, EOFError) as error:
        print(f"course-splat: {error}", file=sys.stderr)
        return 1
