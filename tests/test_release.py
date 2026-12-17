"""Release checks use synthetic inputs and never need an account or network."""
import hashlib
import io
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1]/"tools"), *sys.path]):
    from check_release import check_text
    from prepare_release import PAGE, PLATES, SOURCE, check_sdist, gallery, snapshot, source_zip


class ReleaseTests(unittest.TestCase):
    def test_private_patterns(self):
        for sample in ("private" + "@example.org", "ghp_" + "a"*30, "C:" + "/Users/name",
                       "/ho" + "me/user/files", "-----BEGIN " + "PRIVATE KEY-----"):
            with self.subTest(kind=sample[:3]), self.assertRaises(ValueError):
                check_text("example", sample.encode())

    def test_snapshot_only_copies_listed_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in [*SOURCE, ".git/config", ".env", "out/private.ply", "demo.json"]:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"nonsecret")
            z = root / "source.zip"
            alias = root / "tests" / ".."
            source_zip(z, snapshot(alias))
            with zipfile.ZipFile(z) as archive:
                self.assertEqual(set(archive.namelist()), {"course-splat/"+s for s in SOURCE})
                self.assertEqual(archive.comment, b"")
            (root/"LICENSE").unlink()
            with self.assertRaises(ValueError):
                snapshot(root)

    def test_demo_only_embeds_approved_stills(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            PLATES, {"example.webp": hashlib.sha256(b"abc").hexdigest()}, clear=True
        ):
            root = Path(directory)
            page = root / PAGE
            page.parent.mkdir(parents=True)
            image = page.with_name("example.webp")
            page.write_bytes(b"file: 'example.webp'")
            image.write_bytes(b"abc")
            page.with_name("other.webp").write_bytes(b"not approved")
            entries, standalone = gallery(root)
            self.assertEqual(set(entries), {PAGE, "docs/demo/example.webp"})
            self.assertEqual(standalone, b"file: 'data:image/webp;base64,YWJj'")
            page.write_bytes(b"file: 'other.webp'")
            with self.assertRaisesRegex(ValueError, "reference"):
                gallery(root)
            page.write_bytes(b"file: 'example.webp'")
            image.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "unreviewed"):
                gallery(root)

    def test_malformed_sdist(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.tar.gz"
            for name in ("private.csv", "../LICENSE", "LICENSE"):
                with tarfile.open(path, "w:gz") as archive:
                    for member in ("PKG-INFO", name):
                        info = tarfile.TarInfo("sample/"+member)
                        info.size = 3
                        archive.addfile(info, io.BytesIO(b"bad"))
                with self.assertRaises(ValueError):
                    check_sdist(path, {"LICENSE": b"good"})
