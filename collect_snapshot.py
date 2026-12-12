"""Second bounded pass. Resume candidate bytes; use published datasets rather
than repeatedly calling the rate-limited product API. Never deploy.
"""
import collect as c
import json, re, time, os, pathlib, hashlib
from collections import Counter

c.DEADLINE=time.monotonic()+660
# No live barcode lookup in this bulk pass. Use public dataset metadata only.
def disabled(*args,**kwargs):
    raise RuntimeError("bulk pass: no live product lookup")
c.product=disabled

def resume():
    p=c.R/"candidates.json"
    if not p.exists():return
    for r in json.loads(p.read_text(encoding="utf-8")):
        f=c.R/r["file"]
        if f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest()==r["sha256"]:
            c.rows[r["code"].lstrip("0")]=r
    print("RESUMED",len(c.rows),flush=True)

def pick_text(v):
    if isinstance(v,list) and any(isinstance(x,dict) for x in v):
        for k in ("ja","main","en"):
            for x in v:
                if isinstance(x,dict) and x.get("lang")==k and x.get("text"):return str(x["text"])
        return next((str(x.get("text")) for x in v if isinstance(x,dict) and x.get("text")),"")
    return c.txt(v)

def normalize(p):
    p=dict(p)
    p["product_name"]=pick_text(p.get("product_name"))
    if isinstance(p.get("brands"),list):
        p["brands"]=", ".join(str(x).split(":",1)[-1] for x in p["brands"] if isinstance(x,str))
    if not p.get("quantity") and p.get("product_quantity") and p.get("product_quantity_unit"):
        p["quantity"]=str(p["product_quantity"])+" "+str(p["product_quantity_unit"])
    if isinstance(p.get("selected_images"),dict):
        # Preserve matching source uploader; indexed uploaded images can fill
        # absent uploader only if their id is the same.
        uploaded={str(x.get("id")):x for x in p.get("uploaded_images") or [] if isinstance(x,dict)}
        front=p["selected_images"].get("front")
        if isinstance(front,list):
            for f in front:
                if not isinstance(f,dict):continue
                src=f.get("source") or {}
                x=uploaded.get(str(src.get("id"))) or {}
                if not src.get("uploader") and x.get("uploader"):src["uploader"]=x["uploader"]
    return p

def try_add(p,db,preferred=None):
    p=normalize(p)
    n,b,q,t=c.norm(p)
    if not all((n,b,q)):return
    if not c.japan(p):return
    # Restrict to Japanese-labelled or JAN-prefix products to avoid using
    # unrelated imports that merely have a Japan sales tag.
    if not (str(p.get("code","")).startswith(("45","49")) or p.get("lang")=="ja" or re.search("[ぁ-んァ-ン]",n)):return
    i=c.category(p,db,preferred)
    if i is None or c.count(i)>=c.NEED[i]+4:return
    urls,author,im,role=c.photo(p,db)
    if not urls or not author:return
    c.add(p,db,i)

def snapshot_filter(split,where,max_pages):
    # Hugging Face's documented dataset-viewer filter, not the OFF product API.
    for page in range(max_pages):
        if time.monotonic()>c.DEADLINE-20:break
        db="food" if split=="food" else "beauty"
        if split=="food" and all(c.count(i)>=c.NEED[i]+4 for i in range(4)):break
        params={"dataset":"openfoodfacts/product-database","config":"default","split":split,"where":where,"offset":page*60,"length":60}
        try:
            response=c.query("https://datasets-server.huggingface.co/filter",params,"snapshot")
            rs=response.get("rows",[])
            print("SNAPSHOT",split,page,"rows",len(rs),"total",response.get("num_rows_total"),flush=True)
            if not rs:break
            for row in rs:
                p=row.get("row",{})
                try_add(p,db)
            if len(rs)<60:break
        except c.Deadline:raise
        except Exception as e:
            c.log_error("snapshot:"+split,e);break

def direct_search():
    # One page per term. Use only metadata already returned by the search index.
    terms=[
      (0,"カレー"),(2,"チョコレート"),(3,"味噌"),(1,"緑茶"),
      (0,"ラーメン"),(2,"ポテトチップス"),(3,"しょうゆ"),
      (0,"レトルト"),(2,"ビスケット"),(3,"ソース"),
      (1,"コーヒー"),(0,"うどん"),(3,"砂糖"),(2,"お菓子")
    ]
    fields="code,product_name,brands,quantity,product_quantity,product_quantity_unit,lang,countries,categories,selected_images,uploaded_images,obsolete"
    for i,term in terms:
        if c.count(i)>=c.NEED[i]+4:continue
        if ("search.openfoodfacts.org","all") in c.blocked or ("search.openfoodfacts.org","search") in c.blocked:break
        try:
            response=c.query("https://search.openfoodfacts.org/search",{"q":term+' AND countries:"en:japan"',"langs":"ja,en","page_size":60,"fields":fields},"search")
            hits=response.get("hits") or []
            print("DIRECT SEARCH",term,len(hits),flush=True)
            for hit in hits:
                try_add(hit.get("_source",hit),"food",i)
        except c.Deadline:raise
        except Exception as e:c.log_error("direct:"+term,e)

def beauty_file():
    # Small published parquet dataset (~71 MB); one data export, no barcode loop.
    import pyarrow.parquet as pq
    from huggingface_hub import hf_hub_download
    path=hf_hub_download(repo_id="openfoodfacts/product-database",repo_type="dataset",filename="beauty.parquet",etag_timeout=15)
    pf=pq.ParquetFile(path)
    columns=[k for k in ("code","product_name","brands","quantity","product_quantity","product_quantity_unit","lang","countries_tags","categories","categories_tags","images","obsolete") if k in pf.schema_arrow.names]
    print("BEAUTY PARQUET",pf.metadata.num_rows,columns,flush=True)
    for batch in pf.iter_batches(columns=columns,batch_size=2048):
        if time.monotonic()>c.DEADLINE-10:raise c.Deadline()
        for p in batch.to_pylist():
            try_add(p,"beauty")

def main():
    resume()
    try:
        # Japanese-language snapshot is an independent, documented bulk-data route.
        snapshot_filter("food", '"lang"=\'ja\'', 3)
        direct_search()
        if time.monotonic()<c.DEADLINE-90:
            try:beauty_file()
            except c.Deadline:raise
            except Exception as e:c.log_error("beauty parquet",e)
        if time.monotonic()<c.DEADLINE-30:
            snapshot_filter("food", '"code">=\'4900000000000\' AND "code"<\'5000000000000\'', 3)
    except (c.Deadline,KeyboardInterrupt):print("Bound reached; preserving candidates",flush=True)
    finally:c.report()

if __name__=="__main__":main()
