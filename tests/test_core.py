"""All models are created from scratch. No CUDA, race data or PLY library needed."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

import numpy as np

from course_splat import cameras, cli, files, ply, reduction


def fixture(degree=1, n=12):
    rows = np.zeros(n, dtype=ply.dtype((ply.BASE + ply.rest(degree))[::-1]))
    rows["x"] = np.arange(n)
    rows["rot_0"] = 1
    rows["opacity"] = np.linspace(-5, 5, n)
    for i, field in enumerate(ply.rest(degree)):
        rows[field] = 1 + i
    return ply.Cloud(rows, degree)


class Core(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.d = Path(self.directory.name)
        self.src = self.d / "model.ply"
        self.out = self.d / "output.ply"
        self.npz = self.d / "scores.npz"
        ply.write(self.src, fixture())

    def command(self, *args, status=0):
        out, error = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(error):
            code = cli.main(list(map(str, args)))
        self.assertEqual(code, status, error.getvalue())
        if status == 0:
            return json.loads(out.getvalue())
        self.assertFalse(self.out.exists())
        return error.getvalue()

    def test_all_sh_degrees_and_unusual_order(self):
        for degree in range(4):
            f = self.d / f"sh{degree}.ply"
            cloud = fixture(degree)
            ply.write(f, cloud)
            reread = ply.read(f)
            self.assertEqual(reread.degree, degree)
            np.testing.assert_array_equal(reread.rows, cloud.rows)
            del reread

    def test_unity_pads_each_color(self):
        self.command("export", self.src, self.out, "--unity")
        full = ply.read(self.out)
        self.assertEqual(full.degree, 3)
        self.assertEqual(full.rows.dtype.itemsize, 248)
        self.assertEqual(full.rows.dtype.names, ply.XYZ + ply.NORMALS + ply.BASE[3:] + ply.rest(3))
        for c in range(3):
            channel = ply.columns(full.rows, ply.rest(3))[0, c*15:c*15+15]
            np.testing.assert_array_equal(channel[:3], np.arange(c*3+1, c*3+4))
            self.assertFalse(channel[3:].any())
        back = self.d / "back.ply"
        self.command("export", self.out, back, "--sh-degree", 1)
        np.testing.assert_array_equal(ply.columns(ply.read(back).rows, ply.rest(1)),
                                      ply.columns(fixture().rows, ply.rest(1)))

    def test_header_errors(self):
        data = self.src.read_bytes()
        for bad in [data[:-1], data+b"X", data.replace(b"little", b"big"),
                    data.replace(b"binary_little_endian", b"ascii"),
                    data.replace(b"float x", b"float y"),
                    data.replace(b"f_rest_8", b"f_rest_9"),
                    data.replace(b"float y", b"int y"),
                    data.replace(b"end_header", b"element face 0\nend_header"),
                    data.replace(b"vertex 12", b"vertex -1"), b"ply\n" + b"X"*10000]:
            self.out.write_bytes(bad)
            with self.assertRaises(ValueError):
                ply.read(self.out)

    def test_private_comment_not_copied(self):
        data = self.src.read_bytes().replace(b"end_header", b"comment secret\nend_header")
        self.src.write_bytes(data)
        self.command("export", self.src, self.out)
        self.assertNotIn(b"secret", self.out.read_bytes())

    def test_invalid_values_leave_no_output(self):
        for name, value in [("x", float("nan")), ("f_dc_0", float("inf")),
                            ("rot_0", 0), ("scale_0", 1024)]:
            cloud = fixture()
            cloud.rows[name][-1] = value
            with patch.object(ply, "BATCH", 3), self.assertRaises(ValueError):
                ply.write(self.out, cloud)
            self.assertFalse(self.out.exists())
            self.assertFalse(list(self.d.glob("*.part")))

    def test_atomic_publication_and_no_overwrite(self):
        before = self.src.read_bytes()
        self.command("export", self.src, self.src, status=1)
        self.assertEqual(self.src.read_bytes(), before)
        with self.assertRaises(FileExistsError):
            with files.output(self.out) as f:
                f.write(b"ours")
                self.out.write_bytes(b"other")
        self.assertEqual(self.out.read_bytes(), b"other")

    def test_cpu_only_and_order(self):
        with patch.dict(sys.modules, {"torch": None, "gsplat": None, "plyfile": None}):
            self.assertEqual(self.command("inspect", self.src)["max_xyz"], [11, 0, 0])
            self.command("reduce", self.src, self.out, "--area", "--count", 3)
            info = self.command("rank", self.src, self.npz, "--area")
            self.assertEqual(info["method"], "area")
            saved = self.d / "copy.ply"
            self.command("export", self.src, saved, "--scores", self.npz, "--count", 3)
        self.assertEqual(saved.read_bytes(), self.out.read_bytes())
        np.testing.assert_array_equal(ply.read(saved).rows["x"], [9, 10, 11])

    def test_rank_is_source_bound(self):
        self.command("rank", self.src, self.npz, "--area")
        other = self.d / "different.ply"
        cloud = fixture()
        cloud.rows["x"][0] = 55
        ply.write(other, cloud)
        message = self.command("export", other, self.out, "--scores", self.npz, "--count", 4, status=1)
        self.assertIn("does not match", message)

    def test_reject_invalid_scores_and_budget(self):
        for count in (0, -1, 13):
            self.command("reduce", self.src, self.out, "--count", count, "--area", status=1)
        self.command("export", self.src, self.out, "--count", 2, status=1)
        for values in (np.array([None], object), np.full(12, np.nan), np.zeros(11)):
            with self.assertRaises(ValueError):
                reduction.check_scores(values, 12)
            meta = dict(schema=reduction.SCHEMA, count=12, source_sha256=files.digest(self.src))
            np.savez(self.npz, metadata=np.array(json.dumps(meta)), scores=values)
            self.command("export", self.src, self.out, "--scores", self.npz, "--count", 3, status=1)
            self.npz.unlink()

    def test_selection(self):
        scores = np.array([2, 2, 1, 2, 3, 2])
        np.testing.assert_array_equal(reduction.select(scores, 3), [0, 1, 4])
        self.assertIsNone(reduction.select(scores, 6))
        for indices in ([1, 1], [-1, 0], [1, 0], [12]):
            with self.assertRaises(ValueError):
                ply.write(self.out, fixture(), np.array(indices))

    def test_orbit(self):
        result = self.command("orbit", self.out, "--center", 0, 0, 0, "--radius", 20,
                              "--meters-per-unit", .1, "--frames", 4)
        self.assertEqual(result["frames"], 4)
        scene = cameras.load(self.out)
        for v, k, w, h in scene.frames:
            np.testing.assert_allclose(v[:3, 3], [0, 0, 2], atol=1e-6)
            np.testing.assert_allclose(k[:2, 2], [w/2, h/2])

    def test_path_and_rotation(self):
        path = self.d / "eyes.csv"
        header = "x,y,z,tx,ty,tz,ux,uy,uz\n"
        path.write_text(header+"0,0,0,0,0,1,0,0,1\n")
        self.command("path", path, self.out, "--hz", 5, status=1)
        path.write_text(header+"0,-1,0,0,0,0,0,0,1\n")
        self.command("path", path, self.out, "--hz", 5)
        v = cameras.load(self.out).frames[0][0]
        np.testing.assert_allclose(v[:3, :3], [[1,0,0],[0,0,-1],[0,1,0]])
        data = json.loads(self.out.read_text())
        data["frames"][0]["w2c"][0][0] = -1
        self.out.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            cameras.load(self.out)

    def test_no_pose_leakage(self):
        self.command("orbit", self.out, "--center", 0, 0, 0, "--radius", 5)
        from course_splat.refine import fit
        views = cameras.load(self.out)
        with self.assertRaisesRegex(ValueError, "overlap"):
            fit(fixture(), fixture(), self.d/"fitted.ply", views, 2, views)


if __name__ == "__main__":
    unittest.main()
