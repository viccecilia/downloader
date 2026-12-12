"""Third bounded collection pass: fill only underrepresented product categories.

Resume downloaded candidate images, read official public data exports instead of
hammering product APIs, and preserve review evidence. No shop publication.
"""
import collect as c
import collect_snapshot as s
import collections, gzip, hashlib, json, pathlib, re, subprocess, tempfile, time
from PIL import Image

c.DEADLINE=time.monotonic()+750
TARGETS=(0,4,5,7)
BASE_CATEGORY=c.category
PATS={
4:r"洗濯|洗たく|柔軟剤|衣料用|衣類用|洗濯槽|洗たく槽|ランドリー|laundry|fabric.softener|washing.powder|washing.machine.cleaner|アリエール|アタック|ボールド|レノア|ハミング|ソフラン|ナノックス|nanox|n[ae]nox|さらさ|ニュービーズ|ワイドハイター|衣料.*漂白",
5:r"ティッシュ|トイレット|トイレ.*ペーパー|ペーパー.*タオル|生理用品|ナプキン|おむつ|オムツ|パンティライナー|歯ブラシ|歯磨き|歯みがき|歯磨剤|マウスウォッシュ|手指.*消毒|ハンドソープ|石けん|石鹸|ハンド.*ウォッシュ|ウェット.*ティッシュ|除菌.*シート|綿棒|衛生マスク|toilet.paper|facial.tissue|sanitary.pad|diapers?|toothpaste|toothbrush|mouthwash|wet.wipes|hand.soap|hand.wash|cotton.swabs|cotton.buds|hand.sanitizer|menstrual",
7:r"台所|キッチン|食器|食洗機|食洗器|食品用ラップ|サランラップ|クレラップ|ゴミ袋|ごみ袋|ポリ袋|アルミホイル|ホイル|スポンジ|ふきん|クッキングシート|保存袋|ジップロック|水切りネット|掃除用|住宅用洗剤|浴室用|お風呂.*洗剤|トイレ用洗剤|トイレ.*クリーナー|フローリング.*シート|排水口|クイックル|バスマジックリン|トイレマジックリン|paper.towel|kitchen|dishwashing|dish.soap|dish.detergent|cling.film|food.wrap|alumini?um.foil|garbage.bag|trash.bag|cleaning.wipes|surface.cleaner|bathroom.cleaner|toilet.cleaner|ziplock|ziploc"}
FOOD=r"レトルト|カレー|ラーメン|即席|インスタント|カップ麺|うどん|そば|焼そば|焼きそば|ごはん|ご飯|おかゆ|粥|缶詰|スープ|パスタ|冷凍食品|餅|切り餅|米飯|noodles?|ramen|ready.meal|instant.rice|canned.(fish|tuna|beans|vegetables|meat)|soup|pasta|rice|retort"
FOOD_BAD=r"カレールウ|カレールー|カレー粉|調味料|カレー.*スパイス|カレー.*せんべい|カレー.*スナック|カレー.*チップ|チョコ|キャンディ|せんべい|ビスケット|クッキー|ポテトチップ|rice.cracker|seasoning|spice|curry.powder|curry.roux|snacks|confectioner|beverages|coffee.drinks"
BAD=r"医療機器|医薬品|処方|殺虫|農薬|除草|毒物|劇物|カセットガス|ライター|ガソリン|bleach.*industrial|pesticide|insecticide|medication|medical.device|batteries|battery|electronics|electronic|ゲーム|ゲーム機|lego|玩具|フィギュア|トレーディングカード"
SCAN=collections.Counter()
EXPORT="https://www.data.gouv.fr/api/1/datasets/r/53104bea-7cd5-4dbe-b421-54b7a56c8dba"
DATASET="https://www.data.gouv.fr/datasets/open-products-facts"
ODBL="https://opendatacommons.org/licenses/odbl/1-0/"

def classify(p,db,preferred=None):
    n,b,q,t=c.norm(p)
    hay=n+" "+t
    if re.search(c.EXCLUDE+"|"+BAD,n+" "+b+" "+t,re.I):
        return None
    if db=="food":
        if re.search(FOOD,n,re.I) and not re.search(FOOD_BAD,hay,re.I):return 0
        if re.search(FOOD,t,re.I) and not re.search(FOOD_BAD,hay,re.I):return 0
        return None
    # Kitchen paper belongs to household; facial tissue to hygiene.
    if re.search(PATS[7],n,re.I):return 7
    if re.search(PATS[4],hay,re.I):return 4
    if re.search(PATS[5],hay,re.I):return 5
    if re.search(PATS[7],hay,re.I):return 7
    return None

c.category=classify

def normalize(p):
    p=s.normalize(p)
    if not p.get("product_name_ja") and p.get("product_name_ja_JP"):
        p["product_name_ja"]=p["product_name_ja_JP"]
    if not p.get("brands") and p.get("brands_tags"):
        p["brands"]=", ".join(str(x).split(":",1)[-1] for x in p["brands_tags"] if isinstance(x,str))
    return p

def eligible(p,db):
    p=normalize(p)
    code=str(p.get("code") or "")
    if not c.valid(code) or code.lstrip("0") in c.rows or code in c.PROTECTED or p.get("obsolete"):return None
    n,b,q,t=c.norm(p)
    if not all((n,b,q)) or q.strip() in ("0","?","-","unknown","不明"):return None
    if not (code.startswith(("45","49")) or p.get("lang")=="ja" or re.search("[ぁ-んァ-ン]",n)):return None
    if not c.japan(p):return None
    i=classify(p,db)
    if i not in TARGETS or c.count(i)>=c.NEED[i]+4:return None
    urls,author,im,role=c.photo(p,db)
    if not urls or not author:return None
    return p,i

def collect_one(p,db):
    a=eligible(p,db)
    if a is None:return
    p,i=a
    code=str(p["code"])
    before=len(c.rows)
    c.add(p,db,i)
    if len(c.rows)>before:
        row=c.rows[code.lstrip("0")]
        row["data_source"]=DATASET if db=="products" else "https://huggingface.co/datasets/openfoodfacts/product-database"
        row["data_license"]=ODBL
        # preserve homogeneous CSV fields; old rows get blank values at report time.
        SCAN["downloaded_"+str(i)]+=1

def enough(indices):
    return all(c.count(i)>=c.NEED[i]+4 for i in indices)

def opf_bulk():
    if enough((4,5,7)):return
    if time.monotonic()>c.DEADLINE-180:return
    with tempfile.TemporaryDirectory() as tmp:
        p=pathlib.Path(tmp)/"opf.jsonl.gz"
        cmd=["curl","--fail","--silent","--show-error","--location","--max-redirs","4","--proto","=https","--proto-redir","=https","--connect-timeout","20","--max-time","180","--max-filesize","650000000","--user-agent",c.UA,"--output",str(p),EXPORT]
        subprocess.run(cmd,check=True,timeout=190)
        print("OPF_EXPORT_BYTES",p.stat().st_size,flush=True)
        if p.stat().st_size>650000000:raise ValueError("export too large")
        pools={i:[] for i in (4,5,7)}
        codes=set()
        with gzip.open(p,"rb") as f:
            for line in f:
                if time.monotonic()>c.DEADLINE-110:break
                SCAN["opf_scanned"]+=1
                if len(line)>8000000:continue
                # Fast prefilter retains Japanese JAN, Japan market or Japanese records.
                if not (b'"code":"49' in line or b'"code":"45' in line or b'"code": "49' in line or b'"code": "45' in line or b'en:japan' in line or b'"lang":"ja"' in line or b'"lang": "ja"' in line or b'"lc":"ja"' in line):continue
                try:raw=json.loads(line)
                except (ValueError,UnicodeError):continue
                a=eligible(raw,"products")
                if a is None:continue
                raw,i=a
                code=str(raw["code"])
                if code in codes or len(pools[i])>=180:continue
                codes.add(code);pools[i].append(raw)
                SCAN["opf_eligible_"+str(i)]+=1
                if all(len(pools[j])>=min(180,(c.NEED[j]+4-c.count(j))*4) for j in pools):break
        print("OPF_SCAN",dict(SCAN),{c.CATS[i]:len(a) for i,a in pools.items()},flush=True)
        # Interleave the sparse household categories.
        for k in range(max(map(len,pools.values()),default=0)):
            for i in (4,5,7):
                if k<len(pools[i]) and c.count(i)<c.NEED[i]+4:collect_one(pools[i][k],"products")
            if enough((4,5,7)):break

def food_more():
    # Resume beyond the first three pages of the already successful snapshot.
    for where,start,n in [('"lang"=\'ja\'',180,8),('"code">=\'4900000000000\' AND "code"<\'5000000000000\'',180,5)]:
        for offset in range(start,start+60*n,60):
            if enough((0,)):return
            if time.monotonic()>c.DEADLINE-20:raise c.Deadline()
            try:
                data=c.query("https://datasets-server.huggingface.co/filter",{"dataset":"openfoodfacts/product-database","config":"default","split":"food","where":where,"offset":offset,"length":60},"snapshot")
                rs=data.get("rows",[])
                print("FOOD_PAGE",offset,len(rs),flush=True)
                if not rs:break
                for row in rs:collect_one(row.get("row",{}),"food")
            except c.Deadline:raise
            except Exception as e:c.log_error("food_page",e);break

def beauty_more():
    import pyarrow.parquet as pq
    from huggingface_hub import hf_hub_download
    if enough((4,5,7)):return
    path=hf_hub_download(repo_id="openfoodfacts/product-database",repo_type="dataset",filename="beauty.parquet",etag_timeout=15)
    pf=pq.ParquetFile(path)
    cols=[x for x in ("code","product_name","brands","brands_tags","quantity","product_quantity","product_quantity_unit","lang","countries_tags","categories","categories_tags","images","obsolete") if x in pf.schema_arrow.names]
    for batch in pf.iter_batches(columns=cols,batch_size=2048):
        if time.monotonic()>c.DEADLINE-15:raise c.Deadline()
        for row in batch.to_pylist():collect_one(row,"beauty")
        if enough((4,5,7)):break

def main():
    s.resume()
    # Target the known scarce categories first. All network work is bounded.
    try:
        for label,fn in (("opf_bulk",opf_bulk),("food_snapshot",food_more),("beauty_snapshot",beauty_more)):
            try:fn()
            except c.Deadline:raise
            except Exception as e:c.log_error(label,e)
    except (c.Deadline,KeyboardInterrupt):print("Time bound reached; preserving candidates",flush=True)
    finally:
        # The existing CSV writer uses the first row schema.
        for row in c.rows.values():
            row.setdefault("data_source","")
            row.setdefault("data_license","")
        c.atomic(c.R/"round3-scan.json",dict(SCAN))
        c.report()

if __name__=="__main__":main()
