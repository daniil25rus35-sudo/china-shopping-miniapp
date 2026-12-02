# -*- coding: utf-8 -*-
"""
Подготовка товарных фото подборок CHINA SHOPPING для Mini App.

Вход: product-media/requests/YYYY-MM-DD-<slug>.json
  {
    "date": "YYYY-MM-DD",
    "slug": "kebab-case",
    "photos": [
      {
        "id": "stable-item-id",          # совпадает с id строки в catalog-data.json
        "sha256": "hex64",               # SHA-256 декодированного оригинала
        "credit": "Источник: ...",        # обязательная атрибуция
        "rights": "press|seller|fair-use",
        "data_base64": "..."             # оригинал фото (PNG/JPEG/WebP)
      }
    ]
  }

Проверки: схема, sha256, полный декод, размеры, права/атрибуция.
Обработка: водяной знак по утверждённому регламенту (Montserrat SemiBold 600,
ширина 20%, непрозрачность 50%, #FFFFFF на тёмном / #555555 на светлом,
низ справа, отступ 3%, fallback — низ по центру).

Выход: <output>/img/<id>.webp + <output>/manifest.json (размеры, MD5, кредиты).
"""

import argparse
import base64
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

TEXT = "CHINA SHOPPING"
TARGET_WIDTH_RATIO = 0.20
OPACITY = 128
MARGIN_RATIO = 0.03
DARK_THRESHOLD = 110
BUSY_THRESHOLD = 0.25
COLOR_DARK_BG = (255, 255, 255, OPACITY)
COLOR_LIGHT_BG = (85, 85, 85, OPACITY)
MIN_SIDE = 320
MAX_PHOTOS = 12
ID_RE = re.compile(r"^[a-z0-9-]{1,50}$")


def font_for_width(text, target_width, font_path):
    lo, hi = 8, 512
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    best = 8
    while lo <= hi:
        mid = (lo + hi) // 2
        font = ImageFont.truetype(font_path, mid)
        w = probe.textbbox((0, 0), text, font=font)[2]
        if w <= target_width:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    font = ImageFont.truetype(font_path, best)
    try:
        font.set_variation_by_axes([600])  # Montserrat variable → SemiBold
    except Exception:
        pass
    return font


def band_is_busy(photo_rgb, y0, y1, x0, x1):
    band = np.asarray(photo_rgb.crop((x0, y0, x1, y1))).astype(float)
    if band.size == 0:
        return False
    med = np.median(band, axis=(0, 1))
    return (np.abs(band - med).sum(axis=2) > 60).mean() > BUSY_THRESHOLD


def is_dark_photo(photo_rgb):
    w, h = photo_rgb.size
    strip = np.asarray(photo_rgb.crop((0, int(h * 0.75), w, h))).astype(float)
    return strip.mean() < DARK_THRESHOLD


def add_watermark(photo_rgb, font_path):
    w, h = photo_rgb.size
    dark = is_dark_photo(photo_rgb)
    color = COLOR_DARK_BG if dark else COLOR_LIGHT_BG
    margin = int(w * MARGIN_RATIO)
    font = font_for_width(TEXT, int(w * TARGET_WIDTH_RATIO), font_path)

    layer = Image.new("RGBA", photo_rgb.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    bbox = draw.textbbox((0, 0), TEXT, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    band_h = th + 2 * margin

    if not band_is_busy(photo_rgb, h - band_h, h, w - tw - 2 * margin, w):
        x = w - tw - margin - bbox[0]
    else:
        x = (w - tw) // 2 - bbox[0]
    y = h - th - margin - bbox[1]
    draw.text((x, y), TEXT, font=font, fill=color)

    out = photo_rgb.convert("RGBA")
    out.alpha_composite(layer)
    return out.convert("RGB")


def fail(msg):
    sys.exit(f"product-media: {msg}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--font", default="assets/Montserrat-shop-600.ttf")
    args = parser.parse_args()

    request_path = Path(args.request)
    payload = json.loads(request_path.read_text(encoding="utf-8"))

    date = payload.get("date", "")
    slug = payload.get("slug", "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        fail("invalid date")
    if not re.fullmatch(r"[a-z0-9-]{1,60}", slug):
        fail("invalid slug")
    if request_path.stem != f"{date}-{slug}":
        fail("filename must be <date>-<slug>.json")
    photos = payload.get("photos")
    if not isinstance(photos, list) or not (1 <= len(photos) <= MAX_PHOTOS):
        fail(f"photos must be a list of 1..{MAX_PHOTOS}")

    font_path = Path(args.font)
    if not font_path.is_file():
        fail(f"font not found: {font_path}")

    out_dir = Path(args.output)
    img_dir = out_dir / "img"
    img_dir.mkdir(parents=True, exist_ok=True)

    seen = set()
    entries = []
    for photo in photos:
        pid = photo.get("id", "")
        if not ID_RE.fullmatch(pid) or pid in seen:
            fail(f"bad or duplicate id: {pid!r}")
        seen.add(pid)
        credit = str(photo.get("credit", "")).strip()
        rights = str(photo.get("rights", "")).strip()
        if not credit or len(credit) > 300:
            fail(f"photo {pid}: credit required (<=300 chars)")
        if rights not in ("press", "seller", "fair-use"):
            fail(f"photo {pid}: rights must be press|seller|fair-use")
        sha = str(photo.get("sha256", "")).lower()
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            fail(f"photo {pid}: sha256 must be 64 hex chars")
        try:
            raw = base64.b64decode(photo["data_base64"], validate=True)
        except Exception:
            fail(f"photo {pid}: invalid base64")
        if hashlib.sha256(raw).hexdigest() != sha:
            fail(f"photo {pid}: sha256 mismatch")

        src = out_dir / f"{pid}.orig"
        src.write_bytes(raw)
        try:
            with Image.open(src) as im:
                im.load()  # полный декод
                rgb = im.convert("RGB")
        except Exception:
            fail(f"photo {pid}: cannot decode image")
        w, h = rgb.size
        if min(w, h) < MIN_SIDE:
            fail(f"photo {pid}: too small {w}x{h}")

        watermarked = add_watermark(rgb, str(font_path))
        webp_path = img_dir / f"{pid}.webp"
        watermarked.save(webp_path, "WEBP", quality=88, method=6)
        webp_bytes = webp_path.read_bytes()
        entries.append({
            "id": pid,
            "width": w,
            "height": h,
            "original_bytes": len(raw),
            "original_md5": hashlib.md5(raw).hexdigest(),
            "original_sha256": sha,
            "webp_bytes": len(webp_bytes),
            "webp_md5": hashlib.md5(webp_bytes).hexdigest(),
            "credit": credit,
            "rights": rights,
        })
        src.unlink()

    manifest = {"date": date, "slug": slug, "photos": entries}
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"processed": len(entries)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
