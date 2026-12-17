"""Opt in with COURSE_SPLAT_TEST_GPU=1 after configuring torch and gsplat."""
import os
import tempfile
import unittest
from pathlib import Path

import numpy as np

from course_splat import cameras, files, ply, reduction, refine


@unittest.skipUnless(os.environ.get("COURSE_SPLAT_TEST_GPU") == "1", "GPU test disabled")
class GPU(unittest.TestCase):
    def test_gpu_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            def orbit(offset):
                path = Path(tmp) / f"{offset}.json"
                files.save_json(path, cameras.orbit([0,0,0], 4, 5, 35, 45, 128, 96, 1., offset))
                return cameras.load(path)

            train, test = orbit(0), orbit(18)
            raw = np.zeros(80, dtype=ply.dtype(ply.BASE))
            raw["x"] = np.linspace(-1, 1, len(raw))
            raw["rot_0"] = 1
            for name in ply.SCALE:
                raw[name] = -2.8
            cloud = ply.Cloud(raw, 0)
            scores = reduction.rank(cloud, train)
            self.assertGreater(scores.max(), scores.min())
            light = ply.Cloud(raw[reduction.select(scores, 40)], 0)
            tuned = Path(tmp) / "tuned.ply"
            result = refine.fit(cloud, light, tuned, train, 5, test)
            self.assertEqual(len(ply.read(tuned)), 40)
            metric = refine.compare(cloud, ply.read(tuned), test)
            self.assertAlmostEqual(metric["mean_psnr_db"], result["after_db"], delta=.01)
