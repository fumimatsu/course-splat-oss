"""Shared PLY selection and CUDA preview logic for the local workspace."""
import base64
import math
from pathlib import Path
import secrets
import struct
import zlib

import numpy as np

from . import cameras, ply, reduction, refine
from .gpu import Renderer


def png(rgb):
    """Encode RGB8 losslessly with no filesystem metadata."""
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    h, w, _ = rgb.shape
    raw = b"".join(b"\0" + row.tobytes() for row in rgb)
    data = (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 2)) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def integer(value, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f"Expected an integer in [{lo}, {hi}]")
    return value


def orbit(options, n, offset=0):
    center = options["center"]
    if len(center) != 3 or not np.isfinite(np.array(center, float)).all():
        raise ValueError("Invalid target")
    return cameras.parse(cameras.orbit(
        list(map(float, center)), float(options["radius"]), n, float(options["elevation"]),
        float(options["fov"]), 864, 576, float(options["unit"]), float(options["yaw"]) + offset))


def camera_pair(mode, options, train, test):
    if mode == "area":
        return None, None
    if mode == "path":
        if train is None:
            raise ValueError("Load a camera path first")
        return train, test or train
    if mode == "orbit":
        return orbit(options, 12), orbit(options, 12, 15)
    if mode == "top":
        fixed = orbit({**options, "elevation": 89.99}, 1)
        return fixed, fixed
    raise ValueError("Unknown view mode")


def separate(train, test):
    if train.unit != test.unit:
        raise ValueError("Camera units differ")
    poses = {tuple(f[0].round(6).flat) for f in train.frames}
    return all(tuple(f[0].round(6).flat) not in poses for f in test.frames)


def measure(ref, reduced):
    """Match compare's full-frame score. Count strong opacity loss separately."""
    rgb, a = ref
    out, b = reduced
    if not (a.max().item() > 0):
        raise ValueError("No reference splats in this view. Check the camera.")
    error = (rgb - out).square().mean().item()
    if not math.isfinite(error) or not a.isfinite().all().item() or not b.isfinite().all().item():
        raise ValueError("Non-finite render")
    mask = (a > .95) & (b < .5)
    return -10 * math.log10(max(error, 1e-12)), mask


class Workspace:
    """One model per process. All methods run under the server's session lock."""

    def __init__(self, root):
        self.root = Path(root)
        self.version = 0
        self.path = self.cloud = self.meta = None
        self.train = self.test = None
        self.owned = False
        self.clear_rank()

    def clear_rank(self):
        self.scores = self.views = self.renderer = self.params = None
        self.ranking = None
        self.version += 1

    def status(self):
        return dict(version=self.version, model=self.meta, ranking=self.ranking,
                    train=len(self.train.frames) if self.train else 0,
                    test=len(self.test.frames) if self.test else 0)

    def open(self, path, name, owned=False, train=None, test=None):
        path = Path(path)
        before = path.stat()
        cloud = ply.read(path)
        low, high = np.full(3, np.inf), np.full(3, -np.inf)
        for _, rows in cloud.chunks():
            ply.validate(rows)
            xyz = ply.columns(rows, ply.XYZ)
            low, high = np.minimum(low, xyz.min(0)), np.maximum(high, xyz.max(0))
        # Use robust bounds for the initial camera. Outlying splats often represent sky.
        subset = ply.columns(cloud.rows[::max(1, len(cloud)//50000)], ply.XYZ)
        lo, hi = np.percentile(subset, [1, 99], axis=0)
        if np.linalg.norm(hi-lo) == 0:
            lo, hi = low, high
        radius = float(np.linalg.norm(hi-lo)) * 1.1 or 1.
        if test is not None and (train is None or not separate(train, test)):
            raise ValueError("Validation poses must be separate from scoring poses")
        self.check_file(path, before)
        old = self.path if self.owned else None
        self.clear_rank()
        self.path, self.cloud, self.owned, self.stamp = path, cloud, owned, before
        self.train, self.test = train, test
        self.meta = dict(name=name, n=len(cloud), sh=cloud.degree, bytes=before.st_size,
                         center=((lo+hi)/2).tolist(), radius=radius, stride=cloud.rows.itemsize)
        if old and old != path:
            old.unlink(missing_ok=True)
        return self.status()

    @staticmethod
    def check_file(path, stamp):
        now = path.stat()
        if (now.st_size, now.st_mtime_ns, now.st_ino) != (stamp.st_size, stamp.st_mtime_ns, stamp.st_ino):
            raise ValueError("Source changed. Reopen the PLY.")

    def sample(self):
        from . import circuit
        path = self.root / (secrets.token_hex(12) + ".ply")
        ply.write(path, circuit.build())
        self.open(path, "Circuit.ply", True, cameras.parse(circuit.views(False)),
                  cameras.parse(circuit.views(True)))
        self.meta["sample"] = True
        return self.status()

    def set_camera(self, validation, views):
        if validation:
            if self.train is None or (views and not separate(self.train, views)):
                raise ValueError("Load a path first and use separate validation poses")
            self.test = views
        else:
            self.train, self.test = views, None
        self.clear_rank()
        return self.status()

    def score(self, args):
        train, test = camera_pair(args["mode"], args, self.train, self.test)
        if train and any(w*h > 4096*2160 for _, _, w, h in train.frames + test.frames):
            raise ValueError("GUI cameras must be at most 8.85 megapixels each")
        self.clear_rank()
        scores = reduction.rank(self.cloud, train)
        self.check_file(self.path, self.stamp)
        self.views = test
        self.scores = scores
        self.ranking = dict(mode=args["mode"], frames=len(test.frames) if test else 0,
                            separate=bool(test and test is not train),
                            scored=len(train.frames) if train else 0)
        return self.status()

    def indices(self, count):
        if self.scores is None:
            raise ValueError("Compute the ranking first")
        return reduction.select(self.scores, integer(count, 1, len(self.cloud)))

    def render(self, args, scan=False):
        if self.views is None:
            raise ValueError("CUDA camera ranking required")
        views = self.views
        if "custom" in args:
            if self.ranking["mode"] != "orbit" or scan:
                raise ValueError("Custom angle is for inspecting an orbit")
            views = orbit(args["custom"], 1)
            if views.unit != self.views.unit:
                raise ValueError("Camera scale changed. Recompute the ranking.")
        if scan:
            indices = np.linspace(0, len(views.frames)-1, min(12, len(views.frames)), dtype=int)
        else:
            indices = [integer(args["frame"], 0, len(views.frames)-1)]
        keep = self.indices(args["count"])
        if self.renderer is None:
            self.renderer = Renderer(self.views)
        r = self.renderer
        t = r.torch
        with t.inference_mode():
            if self.params is None:
                self.params = r.read(self.cloud, True)
            small = self.params
            if keep is not None:
                ids = t.as_tensor(keep, device="cuda")
                small = tuple(v.index_select(0, ids) for v in self.params)
            rows = []
            for i in indices:
                frame = views.frames[i]
                ref = refine.image(r, self.params, frame, views, self.cloud.degree)
                reduced = refine.image(r, small, frame, views, self.cloud.degree)
                psnr, mask = measure(ref, reduced)
                rows.append(dict(frame=int(i), db=psnr, gaps=int(mask.sum().item())))
                if not scan:
                    def rgb(pic):
                        return (pic[0]*255+.5).byte().cpu().numpy()
                    after = rgb(reduced[0])
                    marked = after.copy()
                    marked[mask[0,:,:,0].cpu().numpy()] = (255, 36, 99)
                    return dict(**rows[0], before=png(rgb(ref[0])), after=png(after),
                                marked=png(marked), width=frame[2], height=frame[3])
        return dict(count=args["count"], frames=len(rows), gaps=sum(x["gaps"] for x in rows),
                    worst=min(rows, key=lambda row: row["db"]), mean=sum(x["db"] for x in rows)/len(rows),
                    most=max(rows, key=lambda row: row["gaps"]))

    def export(self, count, dest):
        ply.write(dest, self.cloud, self.indices(count))
        self.check_file(self.path, self.stamp)
        return dest.stat().st_size
