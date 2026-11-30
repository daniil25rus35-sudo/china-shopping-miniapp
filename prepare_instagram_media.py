import argparse
import hashlib
import json
import re
import tempfile
import urllib.request
from urllib.parse import urlsplit
from pathlib import Path
from PIL import Image, ImageOps

CDNS=("mi-img.com","alicdn.com","dewu.com","poizon.com","360buyimg.com","pddpic.com","yangkeduo.com","xhscdn.com","douyinpic.com","byteimg.com","snimg.cn","vipstatic.com","vpimg2.com")
LIMIT=20*1024*1024
Image.MAX_IMAGE_PIXELS=25_000_000

def validate_url(url):
    u=urlsplit(url)
    if u.scheme!="https" or not u.hostname or u.username or u.password or u.port or not any(u.hostname==h or u.hostname.endswith("."+h) for h in CDNS):
        raise ValueError("Unapproved image URL")
    return u

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("Image redirect rejected")

def download(url,dst):
    validate_url(url)
    opener=urllib.request.build_opener(NoRedirect())
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Accept":"image/png,image/jpeg,image/webp,image/*"})
    with opener.open(req,timeout=25) as r:
        if not r.headers.get_content_type().startswith("image/"):
            raise ValueError("Not an image")
        data=r.read(LIMIT+1)
    if not data or len(data)>LIMIT:
        raise ValueError("Image size outside limits")
    dst.write_bytes(data)

def convert(src,dst):
    with Image.open(src) as im:
        if im.format not in ("PNG","JPEG","WEBP") or im.width*im.height>25_000_000:
            raise ValueError("Unsupported image")
        im=ImageOps.exif_transpose(im)
        im=im.convert("RGBA")
        im.thumbnail((1440,1440),Image.Resampling.LANCZOS)
        bg=Image.new("RGB",im.size,"white")
        bg.paste(im,mask=im.getchannel("A"))
        # Preserve the entire product; pad to square rather than crop.
        side=max(640,*bg.size)
        canvas=Image.new("RGB",(side,side),"white")
        canvas.paste(bg,((side-bg.width)//2,(side-bg.height)//2))
        canvas.save(dst,"JPEG",quality=92,optimize=True)
    if dst.stat().st_size>8*1024*1024:
        raise ValueError("JPEG too large")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--queue",required=True)
    p.add_argument("--date",required=True)
    p.add_argument("--output",required=True)
    args=p.parse_args()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",args.date):
        raise ValueError("Invalid date")
    posts=json.loads(Path(args.queue).read_text())["posts"]
    if not 2<=len(posts)<=20:
        raise ValueError("Expected 2–20 source photos")
    out=Path(args.output)
    out.mkdir(parents=True,exist_ok=True)
    records=[]
    failed=[]
    with tempfile.TemporaryDirectory() as d:
        for i,post in enumerate(posts):
            try:
                if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}",post["id"]):
                    raise ValueError("Invalid ID")
                name=f"{args.date}-{'school' if i<6 else 'evening'}-{post['id']}.jpg"
                src=Path(d)/"original"
                dst=out/name
                download(post["photo"],src)
                convert(src,dst)
                records.append({"id":post["id"],"filename":name,"image_sha256":hashlib.sha256(dst.read_bytes()).hexdigest(),"source":post.get("source"),"photo":post["photo"]})
                print("READY",post["id"],flush=True)
            except Exception as e:
                failed.append(post["id"])
                print("FAILED",post["id"],type(e).__name__,flush=True)
    (out/"manifest.json").write_text(json.dumps({"date":args.date,"images":records,"failed":failed},ensure_ascii=False,indent=2))
    if failed:
        raise SystemExit(1)

if __name__=="__main__":
    main()
