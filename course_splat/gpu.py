"""Optional gsplat backend. No CUDA imports in the CPU-only commands."""
import importlib.machinery
import importlib.util
import math
import os
from pathlib import Path

import numpy as np

from . import ply
from .files import digest


def backend():
    try:
        import torch
        import gsplat
    except ImportError as exc:
        raise RuntimeError("install the gpu extra and a compatible CUDA build of torch") from exc
    if not torch.cuda.is_available():
        raise RuntimeError("a CUDA device is required for view-based scoring or refinement")
    # Optional local binding for users with an existing, trusted gsplat CUDA build.
    # Never accept native code paths from a model or a camera file.
    path, sha = os.getenv("COURSE_SPLAT_CUDA_PATH"), os.getenv("COURSE_SPLAT_CUDA_SHA256")
    if path or sha:
        if not path or not sha or not Path(path).is_absolute() or digest(path) != sha.lower():
            raise ValueError("expected absolute CUDA extension path and matching SHA-256")
        spec = importlib.util.spec_from_file_location("gsplat_cuda", path)
        if spec is None or spec.loader is None:
            raise ValueError("unrecognized CUDA extension")
        if not isinstance(spec.loader, importlib.machinery.ExtensionFileLoader):
            raise ValueError("expected a compiled CUDA module")
        if hasattr(gsplat, "csrc"):
            current = getattr(gsplat.csrc, "__file__", None)
            if current and Path(current).samefile(path):
                return torch, gsplat.rasterization
            raise RuntimeError("gsplat CUDA backend already initialized")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        gsplat.csrc = module
    return torch, gsplat.rasterization


class Renderer:
    def __init__(self, views):
        self.torch, self.draw = backend()
        self.views = views

    def tensor(self, a):
        return self.torch.as_tensor(a, device="cuda", dtype=self.torch.float32)

    def read(self, cloud, colors=False):
        t = self.torch
        n = len(cloud)
        pos, q, logs, alpha = [t.empty((n, *dims), device="cuda", dtype=t.float32)
                               for dims in ((3,), (4,), (3,), ())]
        band = (cloud.degree + 1)**2
        sh = t.empty((n, band, 3), device="cuda", dtype=t.float32) if colors else None
        for sl, rows in cloud.chunks():
            ply.validate(rows)
            pos[sl] = self.tensor(ply.columns(rows, ply.XYZ)) * self.views.unit
            q[sl] = self.tensor(ply.columns(rows, ply.ROT))
            logs[sl] = self.tensor(ply.columns(rows, ply.SCALE))
            alpha[sl] = self.tensor(rows["opacity"].copy())
            if colors:
                sh[sl, 0] = self.tensor(ply.columns(rows, ply.DC))
                if band > 1:
                    coefficients = ply.columns(rows, ply.rest(cloud.degree))
                    sh[sl, 1:] = self.tensor(coefficients.reshape(-1, 3, band-1)).transpose(1, 2)
        return pos, q, logs, alpha, sh

    def render(self, model, frame, views, degree):
        v, k, w, h = frame
        pixels, alpha, _ = self.draw(*model, self.tensor(v[None]), self.tensor(k[None]),
                                     w, h, near_plane=views.near, far_plane=views.far,
                                     sh_degree=degree, packed=True)
        return pixels, alpha

    def rank(self, cloud):
        t = self.torch
        p, q, scales, alpha, _ = self.read(cloud)
        q = t.nn.functional.normalize(q, dim=-1)
        scales.exp_().mul_(self.views.unit)
        alpha.sigmoid_()
        peak, total = t.zeros_like(alpha), t.zeros_like(alpha)
        for frame in self.views.frames:
            # The colour derivative is the accumulated, visibility-weighted
            # contribution of one splat over all pixels, including occlusion.
            value = t.ones((len(cloud), 1), device="cuda", requires_grad=True)
            image, _ = self.render((p, q, scales, alpha, value), frame, self.views, None)
            image.sum().backward()
            weight = value.grad[:, 0]
            t.maximum(peak, weight, out=peak)
            total.add_(weight)
            del value, image, weight, _
        if not (peak > 0).any().item():
            raise ValueError("no visible splats: check coordinate system and clipping planes")
        sizes = t.sort(scales, dim=1).values
        extent = alpha * (sizes[:, 1] * sizes[:, 2]).clamp(min=1e-10).sqrt()
        return (peak + total * (.09 / self.views.hz) + .03 * extent.clamp(max=2)).cpu().numpy()
