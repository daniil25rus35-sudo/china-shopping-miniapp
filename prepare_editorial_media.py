"""Prepare explicitly approved editorial photographs; never publish posts."""
import argparse
import hashlib
import json
import re
import shutil
import tempfile
import urllib.request
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image, ImageOps
from prepare_instagram_media import validate_url, NoRedirect, LIMIT

MAX_JPEG=8*1024*1024

def validate_source(url):
    u=urlsplit(url)
    if u.scheme!="https" or not u.hostname or u.username or u.password or u.port or u.query or u.fragment:
        raise ValueError("Unsafe editorial URL")
    if u.hostname=="upload.wikimedia.org":
        if not u.path.startswith("/wikipedia/") or not u.path.lower().endswith((".jpg",".jpeg",".png",".webp")):
            raise ValueError("Invalid Wikimedia media path")
        return u
    return validate_url(url)

def download_source(url,dst):
    validate_source(url)
    req=urllib.request.Request(url,headers={"User-Agent":"ChinaShoppingEditorial/1.0 (licensed editorial image preparation)","Accept":"image/jpeg,image/png,image/webp"})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=25) as response:
        if not response.headers.get_content_type().startswith("image/"):
            raise ValueError("Not an image")
        data=response.read(LIMIT+1)
    if not data or len(data)>LIMIT:
        raise ValueError("Invalid source size")
    dst.write_bytes(data)

def prepare_local(src,dst):
    if not src.is_file() or src.stat().st_size>LIMIT:
        raise ValueError("Invalid local source")
    with Image.open(src) as original:
        if original.format not in ("JPEG","PNG","WEBP") or original.width*original.height>25_000_000:
            raise ValueError("Unsupported image")
        original.load()
        w,h=original.size
        if original.format=="JPEG" and original.mode=="RGB" and original.getexif().get(274,1)==1 and 320<=w<=1440 and 320<=h<=1800 and .8<=w/h<=1.91 and src.stat().st_size<=MAX_JPEG and not original.info.get("exif") and not original.info.get("xmp") and not original.info.get("comment"):
            shutil.copyfile(src,dst)
        else:
            im=ImageOps.exif_transpose(original).convert("RGBA")
            im.thumbnail((1440,1800),Image.Resampling.LANCZOS)
            bg=Image.new("RGB",im.size,"white")
            bg.paste(im,mask=im.getchannel("A"))
            w,h=bg.size
            cw=max(640,w,(4*h+4)//5)
            ch=max(640,h,(100*cw+190)//191)
            canvas=Image.new("RGB",(cw,ch),"white")
            canvas.paste(bg,((cw-w)//2,(ch-h)//2))
            canvas.save(dst,"JPEG",quality=92,optimize=True)
    if dst.stat().st_size>MAX_JPEG:
        dst.unlink()
        raise ValueError("JPEG too large")

def prepare_request(request,out,local_root=None):
    day=request["date"]
    if date.fromisoformat(day).isoformat()!=day:
        raise ValueError("Invalid date")
    slot=request["slot"]
    slug=request["slug"]
    if slot not in ("morning","school","evening") or not re.fullmatch(r"[a-z0-9-]{1,60}",slug):
        raise ValueError("Invalid slot or slug")
    photos=request["photos"]
    if not isinstance(photos,list) or not 1<=len(photos)<=10:
        raise ValueError("Expected 1–10 approved photographs")
    out.mkdir(parents=True,exist_ok=True)
    records=[]
    with tempfile.TemporaryDirectory() as d:
        for i,photo in enumerate(photos):
            if photo.get("rights_confirmed") is not True or not photo.get("credit") or not photo.get("source"):
                raise ValueError("Editorial rights and attribution required")
            source=photo["source"]
            u=urlsplit(source)
            if u.scheme!="https" or not u.hostname or u.username or u.password:
                raise ValueError("Invalid attribution source")
            temp=Path(d)/("original-"+str(i))
            if "local" in photo:
                if local_root is None or "url" in photo:
                    raise ValueError("Local input disabled or ambiguous")
                root=local_root.resolve()
                path=(root/photo["local"]).resolve()
                if not path.is_relative_to(root) or not path.is_file():
                    raise ValueError("Local input outside approved directory")
                shutil.copyfile(path,temp)
            else:
                download_source(photo["url"],temp)
            if photo.get("sha256") and hashlib.sha256(temp.read_bytes()).hexdigest()!=photo["sha256"]:
                raise ValueError("Source digest mismatch")
            name=f"{day}-{slot}-{slug}"+(f"-{i+1:02d}" if len(photos)>1 else "")+".jpg"
            dst=out/name
            if dst.exists():
                raise ValueError("Refusing to overwrite editorial image")
            prepare_local(temp,dst)
            records.append({"filename":name,"image_sha256":hashlib.sha256(dst.read_bytes()).hexdigest(),"source":source,"credit":photo["credit"]})
    manifest={"date":day,"slot":slot,"slug":slug,"images":records,"failed":[]}
    (out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    return manifest

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--request",required=True)
    parser.add_argument("--output",required=True)
    parser.add_argument("--local-root",type=Path)
    args=parser.parse_args()
    prepare_request(json.loads(Path(args.request).read_text()),Path(args.output),args.local_root)

if __name__=="__main__":
    main()
