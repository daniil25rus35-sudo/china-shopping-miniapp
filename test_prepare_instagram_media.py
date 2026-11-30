import unittest
from prepare_instagram_media import validate_url, convert
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image

class MediaTests(unittest.TestCase):
    def test_allowed_cdn(self):
        for host in ("cdn.cnbj1.fds.api.mi-img.com", "img.alicdn.com", "cdn-fast.dewu.com", "img10.360buyimg.com"):
            self.assertEqual(validate_url("https://"+host+"/a.png").hostname, host)
    def test_reject_unsafe_url(self):
        for url in ("http://img.alicdn.com/a.png","https://img.alicdn.com.evil.example/a.png","https://localhost/a.png","https://user@img.alicdn.com/a.png","https://img.alicdn.com:8443/a.png"):
            with self.assertRaises(ValueError):
                validate_url(url)
    def test_png_to_jpeg(self):
        with TemporaryDirectory() as d:
            src=Path(d)/"original.png"
            dst=Path(d)/"output.jpg"
            Image.new("RGBA",(640,640),(255,0,0,128)).save(src)
            convert(src,dst)
            with Image.open(dst) as im:
                self.assertEqual(im.format,"JPEG")
                self.assertEqual(im.size,(640,640))
    def test_invalid_image(self):
        with TemporaryDirectory() as d:
            src=Path(d)/"original.png"
            src.write_bytes(b"<html>not an image</html>")
            with self.assertRaises(Exception):
                convert(src,Path(d)/"out.jpg")

if __name__=="__main__":
    unittest.main()
