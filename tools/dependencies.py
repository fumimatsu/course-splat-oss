"""Inventory declared runtime dependencies installed for this interpreter.

For maintainers. Requires packaging. Run separately in base and GPU environments.
"""
import argparse
from importlib.metadata import distribution

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


def inventory(gpu):
    pending = [Requirement("course-splat[gpu]" if gpu else "course-splat")]
    seen = set()
    print("project\tversion\tlicense metadata (verify against upstream)")
    while pending:
        req = pending.pop(0)
        name = canonicalize_name(req.name)
        if name == "plyfile":
            raise RuntimeError("unexpected plyfile dependency")
        dist = distribution(name)
        if not req.specifier.contains(dist.version, prereleases=True):
            raise RuntimeError(f"{req} does not match installed version {dist.version}")
        key = (name, tuple(sorted(req.extras)))
        if key in seen:
            continue
        seen.add(key)
        label = dist.metadata.get("License-Expression") or dist.metadata.get("License") or "CHECK"
        print(f"{name}\t{dist.version}\t{label.strip().splitlines()[0][:64]}")
        for spec in dist.requires or []:
            dep = Requirement(spec)
            if not dep.marker or any(dep.marker.evaluate({"extra": x}) for x in req.extras or {""}):
                pending.append(dep)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gpu", action="store_true")
    inventory(parser.parse_args().gpu)
