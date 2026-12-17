"""Local-only smoke tests against the installed CLI and studio assets."""
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest

import numpy as np

from course_splat import cameras, ply
from course_splat.cli import parser
from course_splat.gui import Server
from course_splat.workspace import Workspace, camera_pair, separate


def model(path):
    rows = np.zeros(32, dtype=ply.dtype(ply.BASE))
    rows["rot_0"] = 1
    rows["x"] = np.arange(32)
    rows["opacity"] = np.arange(32) / 8
    ply.write(path, ply.Cloud(rows, 0))


class StudioTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.src = self.root / "input.ply"
        model(self.src)
        self.ws = Workspace(self.root)
        self.addCleanup(setattr, self.ws, "cloud", None)

    def test_installed_studio_language_controls(self):
        from importlib.resources import files
        package = files("course_splat")
        page = package.joinpath("studio.html").read_text(encoding="utf-8")
        self.assertEqual(page.count('id="language"'), 1)
        for label in ('data-en="Score splats">点を選別', 'data-en="Compare counts">候補を比較',
                      'data-en-label="Evaluation view"', 'data-en="Export PLY ↓"'):
            self.assertIn(label, page)

    def test_camera_modes(self):
        args = dict(center=[15, 0, 0], radius=36, elevation=30, fov=55, unit=1, yaw=25)
        train, test = camera_pair("orbit", args, None, None)
        self.assertTrue(separate(train, test))
        self.assertEqual(len(test.frames), 12)
        fixed, same = camera_pair("top", args, None, None)
        self.assertIs(fixed, same)
        self.assertEqual(len(fixed.frames), 1)
        with self.assertRaises(ValueError):
            camera_pair("path", {}, None, None)
        self.ws.open(self.src, "test", train=train, test=test)
        self.ws.score({"mode": "area"})
        with self.assertRaises(ValueError):
            self.ws.set_camera(True, train)
        self.ws.set_camera(False, test)
        self.assertIsNone(self.ws.test)
        self.assertIsNone(self.ws.scores)

    def test_no_clobber_and_input_stamp(self):
        before = self.src.read_bytes()
        self.ws.open(self.src, "test")
        self.ws.score({"mode": "area"})
        with self.assertRaises(FileExistsError):
            self.ws.export(10, self.src)
        self.assertEqual(before, self.src.read_bytes())
        for bad in [0, 33, 10.5, True]:
            with self.assertRaises(ValueError):
                self.ws.indices(bad)
        self.assertIsNone(self.ws.indices(32))
        with self.assertRaises(ValueError):
            self.ws.render({"count": 3, "frame": 0})
        other = self.root / "changed.ply"
        other.write_bytes(before + b"x")
        with self.assertRaises(ValueError):
            self.ws.check_file(other, self.ws.stamp)

    @unittest.skipUnless(os.environ.get("COURSE_SPLAT_TEST_GPU") == "1", "GPU test disabled")
    def test_circuit_recommendation_inputs(self):
        self.ws.sample()
        self.ws.score({"mode": "path"})
        result = self.ws.render(dict(count=120000, frame=7))
        self.assertGreater(result["gaps"], 0)
        self.assertNotEqual(result["after"], result["marked"])
        for n in (120000, 200000):
            scan = self.ws.render(dict(count=n), scan=True)
            self.assertEqual(scan["frames"], 8)
            self.assertEqual(scan["gaps"] == 0, n == 200000)
            self.assertEqual(scan["worst"]["db"] >= 35, n == 200000)
        self.ws.export(200000, self.root / "sample.ply")
        self.assertEqual(len(ply.read(self.root / "sample.ply")), 200000)

    def test_app(self):
        self.assertTrue(parser().parse_args(["gui", "--demo"]).demo)
        with Server(self.ws) as srv:
            self.assertEqual(srv.server_address[0], "127.0.0.1")
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            try:
                def call(path, body=b"{}", method="POST", code=200, **extra):
                    headers = {"Origin": "http://" + srv.host, "X-Key": srv.key,
                               "X-Version": str(self.ws.version), **extra}
                    conn = http.client.HTTPConnection(srv.host, timeout=10)
                    try:
                        conn.request(method, path, body, headers)
                        res = conn.getresponse()
                        raw = res.read()
                        self.assertEqual(res.status, code, raw[:150])
                        return raw if method == "GET" else json.loads(raw)
                    finally:
                        conn.close()

                for url in ("/", "/studio.js", "/studio.css"):
                    self.assertGreater(len(call(url, method="GET")), 1000)
                call("/input.ply", method="GET", code=404)
                call("/status", code=403, Origin="https://example.org")
                call("/status", code=403, Host="example.org")
                call("/model", code=403, **{"X-Key": "invalid"})
                call("/model", b"not a ply", code=400)
                self.assertIsNone(self.ws.cloud)
                loaded = call("/model", self.src.read_bytes())
                self.assertEqual(loaded["model"]["n"], 32)
                call("/train", b"{}", code=400)
                route = cameras.orbit([0,0,0], 4, 8, 35, 45, 128, 96, 1., 0.)
                self.assertEqual(call("/train", json.dumps(route).encode())["train"], 8)
                call("/validation", json.dumps(route).encode(), code=400)
                call("/export", b'{"count":10}', code=400)
                call("/rank", b'{"mode":"area"}')
                call("/preview", b'{"count":10,"frame":0}', code=400)
                call("/export", b'{"count":10}', code=409, **{"X-Version": str(loaded["version"])})
                item = call("/export", b'{"count":10}')
                data = call(item["url"], method="GET")
                self.assertEqual(len(data), item["bytes"])
                result = self.root / "test.ply"
                result.write_bytes(data)
                np.testing.assert_array_equal(ply.read(result).rows["x"], np.arange(22,32))
                call("/export", b'{"count":20}')
                call(item["url"], method="GET", code=404)
            finally:
                srv.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
