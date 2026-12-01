import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
from prepare_editorial_media import validate_source, prepare_local, prepare_request

class EditorialTests(unittest.TestCase):
    def test_exact_wikimedia_host(self):
        self.assertEqual(validate_source("https://upload.wikimedia.org/wikipedia/commons/a/ab/example.jpg").hostname,"upload.wikimedia.org")
        for url in ("http://upload.wikimedia.org/a.jpg","https://upload.wikimedia.org.evil.test/a.jpg","https://user@upload.wikimedia.org/a.jpg","https://upload.wikimedia.org:8443/a.jpg","https://upload.wikimedia.org/a.jpg?token=secret"):
            with self.assertRaises(ValueError): validate_source(url)
    def test_local_jpeg_unchanged(self):
        with TemporaryDirectory() as d:
            src=Path(d)/"original.jpg"
            dst=Path(d)/"output.jpg"
            Image.new("RGB",(1080,1350),"white").save(src)
            prepare_local(src,dst)
            self.assertEqual(src.read_bytes(),dst.read_bytes())
    def test_portrait_png(self):
        with TemporaryDirectory() as d:
            src=Path(d)/"original.png"
            dst=Path(d)/"output.jpg"
            Image.new("RGBA",(1080,1350),"red").save(src)
            prepare_local(src,dst)
            with Image.open(dst) as im:
                self.assertEqual(im.format,"JPEG")
                self.assertEqual(im.size,(1080,1350))
    def test_invalid_image(self):
        with TemporaryDirectory() as d:
            src=Path(d)/"original.jpg"
            src.write_bytes(b"<html>not an image</html>")
            with self.assertRaises(Exception): prepare_local(src,Path(d)/"out.jpg")
    def test_reject_bad_slot_and_slug(self):
        for slot,slug in (("bad","good"),("morning","../escape")):
            with self.assertRaises(ValueError): prepare_request({"date":"2026-12-01","slot":slot,"slug":slug,"photos":[]},Path("."))

if __name__=="__main__": unittest.main()
