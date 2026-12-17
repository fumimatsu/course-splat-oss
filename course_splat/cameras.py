"""OpenCV-style pinhole cameras. Translations in PLY units on disk, metres in GPU calls."""
import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .files import digest

SCHEMA = "course-splat/views-v1"


@dataclass(frozen=True)
class Views:
    frames: list
    unit: float
    hz: float
    near: float
    far: float
    sha: str


def load(path):
    d = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return parse(d, digest(path))


def parse(d, sha=""):
    if not isinstance(d, dict) or d.get("schema") != SCHEMA:
        raise ValueError("unsupported camera schema")
    try:
        unit = float(d["meters_per_unit"])
        hz = float(d["sample_hz"])
        near, far = float(d["near_m"]), float(d["far_m"])
        if not np.isfinite([unit, hz, near, far]).all() or min(unit, hz, near) <= 0 or far <= near:
            raise ValueError("invalid camera units, frequency or clipping planes")
        raw = d["frames"]
        if not isinstance(raw, list) or not raw:
            raise ValueError("empty camera list")
        frames = []
        for i, item in enumerate(raw):
            width, height = item["width"], item["height"]
            if not all(type(x) is int and 1 <= x <= 16384 for x in (width, height)):
                raise ValueError(f"invalid image size at view {i}")
            v = np.array(item["w2c"], dtype=float)
            if v.shape != (4, 4) or not np.isfinite(v).all() or not np.allclose(v[3], [0, 0, 0, 1]):
                raise ValueError(f"expected 4x4 world-to-camera at view {i}")
            r = v[:3, :3]
            if not np.allclose(r @ r.T, np.eye(3), atol=2e-5) or np.linalg.det(r) <= 0:
                raise ValueError(f"invalid rotation at view {i}")
            v[:3, 3] *= unit
            fx, fy, cx, cy = map(float, item["intrinsics"])
            if not np.isfinite([fx, fy, cx, cy]).all() or min(fx, fy) <= 0:
                raise ValueError(f"invalid intrinsics at view {i}")
            k = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1]])
            frames.append((v, k, width, height))
    except (TypeError, KeyError, OverflowError) as e:
        raise ValueError(f"malformed camera data: {e}") from e
    return Views(frames, unit, hz, near, far, sha)


def make_views(records, fov, width, height, unit, hz, near, far):
    if (not np.isfinite([fov, unit, hz, near, far]).all()
            or not 0 < fov < 179 or min(unit, hz, near) <= 0 or far <= near
            or not 1 <= min(width, height) <= max(width, height) <= 16384):
        raise ValueError("invalid projection or scale")
    f = height / (2 * math.tan(math.radians(fov / 2)))
    frames = []
    for i, (eye, target, up) in enumerate(records):
        forward = np.subtract(target, eye)
        right = np.cross(forward, up)
        if (not np.isfinite([eye, target, up, forward, right]).all()
                or min(np.linalg.norm(forward), np.linalg.norm(right)) < 1e-10):
            raise ValueError(f"invalid eye, target or up in frame {i}")
        x = right / np.linalg.norm(right)
        z = forward / np.linalg.norm(forward)
        v = np.eye(4)
        v[:3, :3] = np.stack([x, np.cross(z, x), z])
        v[:3, 3] = -v[:3, :3] @ eye
        frames.append(dict(w2c=v.tolist(), width=width, height=height,
                           intrinsics=[f, f, width / 2, height / 2]))
    if not frames:
        raise ValueError("no frames")
    return dict(schema=SCHEMA, meters_per_unit=unit, sample_hz=hz,
                near_m=near, far_m=far, frames=frames)


def orbit(center, radius, count, elevation, fov, width, height, unit, offset):
    if (not np.isfinite([*center, radius, elevation, offset]).all()
            or not -90 < elevation < 90 or radius <= 0 or count < 1):
        raise ValueError("invalid orbit")
    el = math.radians(elevation)

    def orbit_frames():
        for i in range(count):
            az = math.radians(offset + 360 * i / count)
            ray = [math.cos(az)*math.cos(el), math.sin(az)*math.cos(el), math.sin(el)]
            yield np.array(center) + radius * np.array(ray), center, [0, 0, 1]

    return make_views(orbit_frames(), fov, width, height, unit, 1., radius*unit*.001, radius*unit*10)


def path_views(path, fov, width, height, unit, hz, near, far):
    def records():
        with Path(path).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream)
            if next(reader, None) != "x,y,z,tx,ty,tz,ux,uy,uz".split(","):
                raise ValueError("expected CSV header x,y,z,tx,ty,tz,ux,uy,uz")
            for i, row in enumerate(reader, 2):
                if len(row) != 9:
                    raise ValueError(f"expected 9 CSV fields at line {i}")
                values = list(map(float, row))
                yield values[:3], values[3:6], values[6:]
    return make_views(records(), fov, width, height, unit, hz, near, far)
