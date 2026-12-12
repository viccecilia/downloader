"""Download the licensed lifestyle photograph and apply the isolated Hero patch.

Usage: python hero_asset.py --prepare OUTPUT
       python hero_asset.py --apply SHOP_ROOT --assets OUTPUT
Only touches the shop hero and its license metadata; never deploys.
"""
import argparse, hashlib, html, io, json, pathlib, re, urllib.request
from datetime import datetime, timezone
from PIL import Image, ImageOps
SOURCE="https://www.pexels.com/photo/clear-glass-jars-on-table-3847411/"
URL="https://images.pexels.com/photos/3847411/pexels-photo-3847411.jpeg?auto=compress&dpr=1&h=750&w=1260"
LICENSE="https://www.pexels.com/license/"
AUTHOR="ready made"
PHOTO="assets/hero/daily-essentials.webp"
NOTE='<span class="hero-art-note"><a href="'+SOURCE+'" rel="noopener" target="_blank">暮らしのイメージ写真</a></span>'
MARKUP='<div class="hero-art"><img class="hero-photo" src="'+PHOTO+'" alt="ガラスの保存容器と木のキッチン用品のある暮らし" width="1260" height="840" fetchpriority="high" decoding="async">'+NOTE+'</div>'
CSS=".hero-art>.hero-photo{display:block;position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center}.hero-art-note a{color:inherit;text-decoration:none}.hero-art-note a:hover{text-decoration:underline}"
def prepare(out):
    out=pathlib.Path(out);path=out/"site"/PHOTO;path.parent.mkdir(parents=True,exist_ok=True)
    req=urllib.request.Request(URL,headers={"User-Agent":"HIBI-MARCHE website image asset preparation/1.0","Accept":"image/*"})
    with urllib.request.urlopen(req,timeout=45) as r:
        raw=r.read(12*1024*1024+1)
        if r.status!=200 or len(raw)>12*1024*1024 or not r.headers.get("Content-Type","").startswith("image/"):
            raise ValueError("Invalid photo response")
    with Image.open(io.BytesIO(raw)) as image:
        image=ImageOps.exif_transpose(image).convert("RGB")
        if image.width<900 or image.height<500:raise ValueError("Insufficient image resolution")
        image=ImageOps.fit(image,(1260,840),method=Image.Resampling.LANCZOS,centering=(.5,.5))
        image.save(path,"WEBP",quality=86,method=6)
    with Image.open(path) as image:image.load();assert image.size==(1260,840)
    manifest={"source":SOURCE,"download_url":URL,"author":AUTHOR,"license":"Pexels License, website use only; no standalone resale or redistribution; no endorsement","license_url":LICENSE,"usage":"Generic lifestyle image, not a photograph of specific stock or a manufacturer endorsement","changes":"Cropped to 3:2 and compressed as WebP","path":PHOTO,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"bytes":path.stat().st_size,"width":1260,"height":840,"downloaded_at":datetime.now(timezone.utc).isoformat(),"visual_review":"Required before release"}
    (out/"site"/"assets"/"hero"/"source.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    (out/"site"/"hero-preview.html").write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>日々マルシェ Hero preview</title><style>body{margin:0;padding:5vw;background:#f8f9f2;color:#294036;font:16px system-ui}.hero{display:grid;grid-template-columns:.92fr 1.08fr;min-height:400px;overflow:hidden;background:#edf1e5;border-radius:14px}.hero-copy{align-self:center;padding:40px}.hero h1{font-size:clamp(24px,3.2vw,44px);line-height:1.5}.hero-art{position:relative;min-height:300px}.hero-art-note{position:absolute;right:12px;bottom:12px;background:#ffffffe0;padding:4px 8px;font-size:11px;border-radius:4px}'+CSS+'@media(max-width:650px){.hero{grid-template-columns:1fr}.hero-art{min-height:220px}}</style><section class="hero"><div class="hero-copy"><small>FOOD & DAILY ESSENTIALS</small><h1>毎日の暮らしに、<br>ちょうどいいもの。</h1><p>おいしい食品から、毎日使う日用品まで。</p></div>'+MARKUP+'</section><p>Photo: <a href="'+SOURCE+'">'+AUTHOR+'</a> via Pexels. <a href="'+LICENSE+'">License</a> · 暮らしのイメージ。商品写真ではありません。</p></html>',encoding="utf-8")
    print("HERO_DOWNLOADED",json.dumps(manifest,ensure_ascii=False),flush=True)
def patch(root,out):
    root=pathlib.Path(root);out=pathlib.Path(out)
    asset=out/"site"/PHOTO
    meta=out/"site"/"assets"/"hero"/"source.json"
    manifest=json.loads(meta.read_text(encoding="utf-8"))
    if hashlib.sha256(asset.read_bytes()).hexdigest()!=manifest["sha256"]:raise ValueError("Hero checksum mismatch")
    template=root/"source"/"index.template.html"
    text=template.read_text(encoding="utf-8")
    if text.count("__CATALOG_JSON__")!=1:raise ValueError("Not the expected shop template")
    if MARKUP not in text:
        pattern=r'<div class="hero-art" aria-hidden="true"><svg\b.*?</svg><span class="hero-art-note">商品イメージ・イラスト</span></div>'
        text,n=re.subn(pattern,lambda m:MARKUP,text,count=1,flags=re.S)
        if n!=1:raise ValueError("Expected Hero illustration not found; no changes")
    if CSS not in text:
        if "</style>" not in text:raise ValueError("Missing style")
        text=text.replace("</style>",CSS+"</style>",1)
    target=root/"site"/PHOTO;target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(asset.read_bytes())
    data=root/"data";data.mkdir(exist_ok=True)
    (data/"hero-license.json").write_bytes(meta.read_bytes())
    template.write_text(text,encoding="utf-8")
    print("HERO_PATCH_APPLIED",template,flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument("--prepare");g.add_argument("--apply");p.add_argument("--assets")
    a=p.parse_args()
    if a.prepare:prepare(a.prepare)
    else:
        if not a.assets:p.error("--apply requires --assets")
        patch(a.apply,a.assets)
