"""Small, strict reader for the binary float32 3DGS PLY profile.

Only a vertex element is accepted. Field names, not column offsets, identify
the representation. Vertex data stays memory mapped until processed in batches.
"""
from dataclasses import dataclass
from pathlib import Path
import re

import numpy as np

from .files import output

BATCH = 250_000
XYZ = ("x", "y", "z")
NORMALS = ("nx", "ny", "nz")
DC = tuple(f"f_dc_{i}" for i in range(3))
SCALE = tuple(f"scale_{i}" for i in range(3))
ROT = tuple(f"rot_{i}" for i in range(4))
BASE = XYZ + DC + ("opacity",) + SCALE + ROT


def rest(degree):
    if degree not in range(4):
        raise ValueError("SH degree must be 0 to 3")
    return tuple(f"f_rest_{i}" for i in range(3 * ((degree + 1) ** 2 - 1)))


def layout(names):
    keys = set(names)
    if len(keys) != len(names) or not set(BASE) <= keys:
        raise ValueError("duplicate or missing 3DGS fields")
    for degree in range(4):
        expected = set(BASE + rest(degree))
        if keys == expected or keys == expected.union(NORMALS):
            return degree
    raise ValueError("unsupported columns, partial normals or invalid SH channels")


def dtype(names):
    return np.dtype([(name, "<f4") for name in names])


@dataclass(frozen=True)
class Cloud:
    rows: np.ndarray
    degree: int

    def __len__(self):
        return len(self.rows)

    def chunks(self, indices=None):
        n = len(self) if indices is None else len(indices)
        for start in range(0, n, BATCH):
            sl = slice(start, min(start + BATCH, n))
            yield sl, self.rows[sl if indices is None else indices[sl]]


def read(path):
    path = Path(path)
    names = []
    count = None
    with path.open("rb") as f:
        def line():
            raw = f.readline(4097)
            if not raw.endswith(b"\n") or len(raw) > 4096 or f.tell() > 65536:
                raise ValueError("invalid or oversized PLY header")
            return raw.decode("ascii").split()

        if line() != ["ply"] or line() != ["format", "binary_little_endian", "1.0"]:
            raise ValueError("expected binary_little_endian PLY 1.0")
        while True:
            words = line()
            if words == ["end_header"]:
                break
            if words[:1] in (["comment"], ["obj_info"]):
                continue
            if len(words) == 3 and words[:2] == ["element", "vertex"] and count is None:
                if not re.fullmatch(r"[1-9][0-9]{0,17}", words[2]):
                    raise ValueError("invalid vertex count")
                count = int(words[2])
            elif (len(words) == 3 and words[0] == "property"
                  and words[1] in ("float", "float32") and count is not None):
                names.append(words[2])
            else:
                raise ValueError("only a single float32 vertex element is supported")
        offset = f.tell()
    degree = layout(names)
    fmt = dtype(names)
    if count is None or path.stat().st_size != offset + count * fmt.itemsize:
        raise ValueError("file length does not match vertex count")
    return Cloud(np.memmap(path, dtype=fmt, mode="r", offset=offset, shape=(count,)), degree)


def columns(rows, keys):
    return np.stack([rows[k] for k in keys], axis=-1)


def validate(rows):
    if not np.isfinite(rows.view("<f4")).all():
        raise ValueError("non-finite PLY value")
    if np.any(np.linalg.norm(columns(rows, ROT).astype(np.float64), axis=1) < 1e-8):
        raise ValueError("invalid splat quaternion")
    with np.errstate(over="ignore", under="ignore"):
        sizes = np.exp(columns(rows, SCALE))
    if not np.isfinite(sizes).all() or (sizes <= 0).any():
        raise ValueError("invalid log scale")


def convert(rows, old, new, names):
    if rows.dtype.names == names:
        return rows
    result = np.zeros(len(rows), dtype=dtype(names))
    for field in BASE + NORMALS:
        if field in names and field in rows.dtype.names:
            result[field] = rows[field]
    # PLY stores the non-DC coefficients channel-major. Pad each channel separately.
    src_stride, dst_stride = (old + 1)**2 - 1, (new + 1)**2 - 1
    for c in range(3):
        for i in range(min(src_stride, dst_stride)):
            result[f"f_rest_{c * dst_stride + i}"] = rows[f"f_rest_{c * src_stride + i}"]
    return result


def write(path, cloud, indices=None, *, unity=False, degree=None):
    if indices is not None:
        if (indices.ndim != 1 or indices.dtype.kind not in "iu" or len(indices) == 0
                or indices[0] < 0 or indices[-1] >= len(cloud)
                or np.any(indices[1:] <= indices[:-1])):
            raise ValueError("indices must be unique, increasing and in range")
    n = len(indices) if indices is not None else len(cloud)
    if not n or layout(cloud.rows.dtype.names) != cloud.degree:
        raise ValueError("invalid cloud")
    if unity and degree is not None:
        raise ValueError("choose either Unity layout or a custom SH degree")
    if unity:
        degree = 3
        names = XYZ + NORMALS + BASE[3:] + rest(3)
    elif degree is None:
        degree, names = cloud.degree, cloud.rows.dtype.names
    else:
        names = tuple(k for k in cloud.rows.dtype.names if not k.startswith("f_rest_")) + rest(degree)
    header = ["ply", "format binary_little_endian 1.0", f"element vertex {n}"]
    header.extend(f"property float {k}" for k in names)
    header.append("end_header")
    with output(path) as f:
        f.write(("\n".join(header) + "\n").encode("ascii"))
        for _, rows in cloud.chunks(indices):
            validate(rows)
            convert(rows, cloud.degree, degree, names).tofile(f)
