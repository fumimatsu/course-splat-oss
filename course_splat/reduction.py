"""Model-bound ranking and selection."""
import json
import numpy as np

from . import ply
from .files import digest, output

SCHEMA = "course-splat/rank-v1"


def rank(cloud, views):
    if views is not None:
        from .gpu import Renderer
        scores = Renderer(views).rank(cloud)
    else:
        # Explicit CPU baseline. It never attempts to infer where the cameras are.
        scores = np.empty(len(cloud), np.float64)
        for sl, rows in cloud.chunks():
            ply.validate(rows)
            axes = np.sort(ply.columns(rows, ply.SCALE).astype(np.float64), axis=1)
            scores[sl] = axes[:, 1:].sum(axis=1) - np.logaddexp(0., -rows["opacity"].astype(np.float64))
    check_scores(scores, len(cloud))
    return scores


def check_scores(scores, count):
    if (scores.shape != (count,) or scores.dtype.kind != "f" or not np.isfinite(scores).all()):
        raise ValueError("invalid scores")


def save(path, source, scores, views):
    check_scores(scores, len(scores))
    meta = dict(schema=SCHEMA, source_sha256=digest(source), count=len(scores),
                method="visibility" if views else "area",
                views_sha256=views.sha if views else None, views=len(views.frames) if views else 0)
    with output(path) as f:
        np.savez(f, metadata=np.array(json.dumps(meta)), scores=scores)
    return meta


def load(path, source, count):
    data = np.load(path, allow_pickle=False)
    if not isinstance(data, np.lib.npyio.NpzFile):
        raise ValueError("expected an NPZ ranking")
    with data as archive:
        if sorted(archive.files) != ["metadata", "scores"]:
            raise ValueError("missing or unexpected ranking arrays")
        raw = archive["metadata"]
        if raw.shape or raw.dtype.kind != "U":
            raise ValueError("invalid rank metadata")
        meta = json.loads(raw.item())
        if (not isinstance(meta, dict) or meta.get("schema") != SCHEMA or meta.get("count") != count
                or meta.get("source_sha256") != digest(source)):
            raise ValueError("rank file does not match this source PLY")
        scores = archive["scores"]
    check_scores(scores, count)
    return scores


def select(scores, count):
    if not 0 < count <= len(scores):
        raise ValueError("budget must be between 1 and the input count")
    if count == len(scores):
        return None
    # Preserve PLY order and use source order to break ties at the boundary.
    threshold = np.partition(scores, -count)[-count]
    keep = scores > threshold
    ties = np.flatnonzero(scores == threshold)
    keep[ties[:count - int(keep.sum())]] = True
    return np.flatnonzero(keep)
