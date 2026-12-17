"""Immutable inputs and no-clobber publication of local artifacts."""
import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@contextmanager
def output(path):
    """Write beside the destination. Publish only a complete, new file."""
    dest = Path(path)
    if dest.exists():
        raise FileExistsError(f"output exists: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(dir=dest.parent, suffix=".part", delete=False)
    tmp = Path(stream.name)
    try:
        with stream:
            yield stream
        # Both operations fail if another writer created the destination.
        if os.name == "nt":
            os.rename(tmp, dest)
        else:
            os.link(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


def save_json(path, data):
    with output(path) as stream:
        stream.write((json.dumps(data, indent=2, allow_nan=False) + "\n").encode())
