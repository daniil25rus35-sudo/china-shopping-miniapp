# -*- coding: utf-8 -*-
import base64
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import prepare_product_media as ppm  # noqa: E402


def make_png(color=(200, 200, 200), size=(640, 640)):
    img = Image.new("RGB", size, color)
    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    img.save(tmp.name)
    return Path(tmp.name).read_bytes()


def make_request(path, photos):
    payload = {"date": "2026-12-02", "slug": "test-run", "photos": photos}
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


class TestPrepareProductMedia(unittest.TestCase):
    def run_cli(self, request, output):
        return subprocess.run(
            [sys.executable, str(ROOT / "prepare_product_media.py"),
             "--request", str(request), "--output", str(output)],
            capture_output=True, text=True)

    def test_valid_photo_produces_webp_and_manifest(self):
        raw = make_png()
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            req = make_request(td / "2026-12-02-test-run.json", [{
                "id": "test-item-1",
                "sha256": hashlib.sha256(raw).hexdigest(),
                "credit": "Тестовый источник",
                "rights": "press",
                "data_base64": base64.b64encode(raw).decode(),
            }])
            out = td / "out"
            result = self.run_cli(req, out)
            self.assertEqual(result.returncode, 0, result.stderr)
            webp = out / "img" / "test-item-1.webp"
            self.assertTrue(webp.is_file())
            with Image.open(webp) as im:
                im.load()
                self.assertEqual(im.size, (640, 640))
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["photos"][0]["id"], "test-item-1")
            self.assertEqual(manifest["photos"][0]["original_sha256"],
                             hashlib.sha256(raw).hexdigest())

    def test_sha256_mismatch_rejected(self):
        raw = make_png()
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            req = make_request(td / "2026-12-02-test-run.json", [{
                "id": "test-item-2",
                "sha256": "0" * 64,
                "credit": "Тест",
                "rights": "press",
                "data_base64": base64.b64encode(raw).decode(),
            }])
            result = self.run_cli(req, td / "out")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("sha256 mismatch", result.stderr)

    def test_bad_rights_rejected(self):
        raw = make_png()
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            req = make_request(td / "2026-12-02-test-run.json", [{
                "id": "test-item-3",
                "sha256": hashlib.sha256(raw).hexdigest(),
                "credit": "Тест",
                "rights": "unknown",
                "data_base64": base64.b64encode(raw).decode(),
            }])
            result = self.run_cli(req, td / "out")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("rights", result.stderr)

    def test_filename_must_match_date_slug(self):
        raw = make_png()
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            req = make_request(td / "wrong-name.json", [{
                "id": "test-item-4",
                "sha256": hashlib.sha256(raw).hexdigest(),
                "credit": "Тест",
                "rights": "press",
                "data_base64": base64.b64encode(raw).decode(),
            }])
            result = self.run_cli(req, td / "out")
            self.assertNotEqual(result.returncode, 0)

    def test_watermark_standard_constants(self):
        self.assertEqual(ppm.TEXT, "CHINA SHOPPING")
        self.assertEqual(ppm.TARGET_WIDTH_RATIO, 0.20)
        self.assertEqual(ppm.OPACITY, 128)
        self.assertEqual(ppm.MARGIN_RATIO, 0.03)
        self.assertEqual(ppm.COLOR_DARK_BG, (255, 255, 255, 128))
        self.assertEqual(ppm.COLOR_LIGHT_BG, (85, 85, 85, 128))


if __name__ == "__main__":
    unittest.main()
