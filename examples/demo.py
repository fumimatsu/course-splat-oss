"""Generate a synthetic ring of splats. Run after installing course-splat."""
import argparse

import numpy as np

from course_splat import ply


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dest")
    args = parser.parse_args()
    n = 4096
    a = np.linspace(0., np.pi * 2, n, endpoint=False)
    rows = np.zeros(n, dtype=ply.dtype(ply.BASE + ply.rest(1)))
    rows["x"], rows["y"], rows["z"] = 2*np.cos(a), 2*np.sin(a), .4*np.sin(3*a)
    rows["opacity"], rows["rot_0"] = 2 + np.cos(64*a), 1
    for i in range(3):
        rows[f"scale_{i}"] = np.log(.04 + .01 * np.sin(64*a))
        rows[f"f_dc_{i}"] = 1.2*np.cos(a + i * np.pi * 2/3)
    ply.write(args.dest, ply.Cloud(rows, 1))


if __name__ == "__main__":
    main()
