"""Cloud adaptation of HIBI V2.1: collect candidates, never publish a shop.
Public open data only. Bounded requests, no proxy rotation, no credentials.
"""
import collections, csv, hashlib, html, io, json, pathlib, re, time, urllib.parse, urllib.request, urllib.error
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from PIL import Image
R=pathlib.Path("review"); R.mkdir(exist_ok=True)
for d in ("images","evidence"): (R/d).mkdir(exist_ok=True)
CATS=["食品","飲料","お菓子","調味料","洗濯・洗剤","衛生・ケア","美容・ヘアケア","生活雑貨"]
NEED=[17,20,17,16,20,20,20,20]
PROTECTED=set("4901002173340 4901002173357 4902402905302 4901330647384 4901360363988 4903333264230 4901001527182 4904001000341 4904001022596 4902713121545".split())
EXACT=[
"01-05:4902388580043 01-09:4902120025573 01-11:4904110090752 01-14:4901133081347 01-17:4904110094361",
"02-01:4970111470077 02-02:4901777062702 02-03:4901085244487 02-04:4944405160012 02-05:4909411090708 02-06:4909411089047 02-07:4549944130160 02-08:4549944130092 02-09:4901201146602 02-10:4902102139410 02-11:4901777254770 02-14:4901777216891 02-15:4902102112147 02-18:4970111470015",
"03-01:4571365752829 03-02:4956248015800 03-04:4549944099757 03-05:4901330650032 03-07:4901035115133 03-08:4902750765337 03-09:4902555170893 03-10:4901951929142 03-11:4901330524210 03-12:4901330504854 03-13:4902777219608 03-15:4901360363131 03-16:4903326115020 03-17:4902130361579 03-18:49212686 03-19:4902757581008 03-20:4902201183093",
"04-01:4902106971542 04-02:4901515512438 04-04:4902663011910 04-05:4902713127738 04-06:4901515520211 04-08:4902713135436 04-09:4903001012101 04-10:4975693509481 04-13:4904670149877 04-15:4901515115172 04-16:4902713126045 04-17:4902713122801 04-18:4901515008696",
"",
"06-01:4901750227470 06-02:4582699252541 06-03:4902011720181 06-04:4901750404659 06-05:4902011713619 06-06:4901750413316 06-07:4902011729245 06-08:4902011821734 06-09:4902011822830 06-10:4901750140045 06-11:4901750227302 06-12:4901750153502 06-13:4902727100178 06-14:4901750417352 06-16:4902011122961 06-17:4902011712827 06-18:4580287283731 06-20:4901750282745",
"07-01:4987176100368 07-05:4987176100559 07-07:4987176100375 07-09:4902111765709 07-10:4901301448736 07-11:4987176100436 07-12:4987176100306 07-18:4901301450135",
"08-01:4901750332457 08-02:4901750378295 08-04:4904118590766 08-05:4901422153502 08-06:4901670110197 08-07:4901670110180 08-08:4902011107760 08-10:4901422152505 08-11:4902011724028 08-12:4901121335032 08-14:4901301418609 08-15:4987176118820 08-17:4902011824568 08-18:4903301380832 08-19:4901301435934"]
DOM={"food":"openfoodfacts.org","beauty":"openbeautyfacts.org","products":"openproductsfacts.org"}
HOSTS={"search.openfoodfacts.org","openfoodfacts-images.s3.eu-west-3.amazonaws.com","datasets-server.huggingface.co"}
for d in DOM.values(): HOSTS.update(["world."+d,"images."+d])
TAGS=[["ready-meals","instant-noodles","canned-foods","rice","soups"],["beverages","teas","waters","coffee-drinks"],["snacks","biscuits-and-cakes","confectioneries","chocolates"],["condiments","sauces","seasonings","sugars","vinegars"]]
PAT=[
r"カレー|ラーメン|うどん|そば|レトルト|インスタント|ごはん|缶詰|スープ|パスタ|curry|noodles?|ready.meal|canned|rice",
r"飲料|お茶|麦茶|緑茶|紅茶|天然水|ジュース|コーヒー|炭酸|beverages?|bottled.water|tea|coffee.drinks",
r"チョコ|ビスケット|クッキー|せんべい|ポテトチップ|キャンディ|お菓子|snacks?|chocolate|biscuit|candies|confection",
r"醤油|しょうゆ|調味料|みりん|味噌|みそ|砂糖|食塩|コンソメ|ドレッシング|ソース|condiment|seasoning|soy.sauce|sugar|vinegar|sauces",
r"洗濯|柔軟剤|衣料用|洗たく|漂白剤|laundry|fabric.softener|アタック|アリエール|ハミング|ボールド|レノア|n[ae]nox",
r"ティッシュ|トイレット|生理|ナプキン|おむつ|衛生|歯ブラシ|歯磨|歯みが|マスク|toilet.paper|tissue|sanitary|diaper|toothpaste|toothbrush|mouthwash|wet.wipes|hand.soap|ハンドソープ",
r"シャンプー|コンディショナー|トリートメント|ヘア|ボディソープ|洗顔|化粧|クレンジング|乳液|美容|日焼け止め|shampoo|conditioner|hair.care|body.wash|facial|cosmetic|moisturi|sunscreen|skincare|lip.balm",
r"キッチン|台所|食器|食品用ラップ|サランラップ|クレラップ|ゴミ袋|ごみ袋|ポリ袋|アルミホイル|ホイル|スポンジ|paper.towel|kitchen|cling.film|food.wrap|foil|garbage.bag|dishwash|dish.soap|食洗|クッキングシート|ふきん|保存袋|ziplock|ジップロック"]
TERMS=[["S&B","House Foods","Nissin","日清"],["Ito En","Suntory","Asahi","伊藤園"],["Calbee","Bourbon","Meiji","カルビー"],["Kikkoman","Ajinomoto","Mizkan","味の素"],["Kao","Lion","P&G","アタック","洗濯洗剤","laundry"],["Unicharm","Kobayashi","Kao","Lion","歯磨き","tissue"],["Shiseido","Kao","Kracie","Kose","資生堂","シャンプー"],["Kureha","Asahi Kasei","Lion","クレハ","スコッティ","キッチン"]]
EXCLUDE=r"アルコール飲料|ビール|ワイン|ウイスキー|日本酒|焼酎|チューハイ|\bbeer\b|\bwine\b|whisk[ey]+|alcoholic beverages|医薬品|処方薬|prescription|たばこ|cigarette|vape|アンパンマン|anpanman|ポケモン|pokemon|disney|ディズニー|サンリオ|hello kitty"
FIELDS="code,product_name,product_name_ja,brands,quantity,lang,countries_tags,categories,categories_tags,image_front_url,images,obsolete"
UA="HIBIPhotoCollectorCloud/2.2 (small bounded catalogue audit; github.com/viccecilia/downloader)"
POLICY="https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/tutorials/license-be-on-the-legal-side/"
LIC="https://creativecommons.org/licenses/by-sa/3.0/"
rows={}; errors=[]; stats=collections.Counter(); blocked=set(); last={}; seen=set()
DEADLINE=time.monotonic()+720
def atomic(p,x):
    t=p.with_suffix(".tmp");t.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding="utf-8");t.replace(p)
def host_ok(u):
    p=urllib.parse.urlparse(u)
    return p.scheme=="https" and p.hostname in HOSTS and not p.username and not p.password and p.port in (None,443)
class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,h,newurl):
        if not host_ok(newurl):raise ValueError("redirect host not allowed")
        return super().redirect_request(req,fp,code,msg,h,newurl)
opener=urllib.request.build_opener(Redirect())
class Deadline(Exception):pass
def fetch(url,kind="product"):
    if time.monotonic()>DEADLINE:raise Deadline()
    if not host_ok(url):raise ValueError("host not allowed")
    h=urllib.parse.urlparse(url).hostname; key=(h,kind)
    if key in blocked or (h,"all") in blocked:raise RuntimeError("source paused")
    spacing={"search":7,"product":1.3,"image":1,"snapshot":8}[kind]
    group="search" if kind=="search" else key
    for attempt in range(2):
        time.sleep(max(0,spacing-(time.monotonic()-last.get(group,0))))
        if time.monotonic()>DEADLINE:raise Deadline()
        last[group]=time.monotonic();stats[kind]+=1
        try:
            with opener.open(urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"image/*" if kind=="image" else "application/json"}),timeout=15) as r:
                b=r.read(16*1024*1024+1)
            if len(b)>16*1024*1024:raise ValueError("response too big")
            return b if kind=="image" else json.loads(b)
        except urllib.error.HTTPError as e:
            if e.code in (403,429):
                blocked.add((h,"all"));raise
            if e.code not in (408,500,502,503,504):raise
            if attempt:
                if kind!="image":blocked.add(key)
                raise
            ra=e.headers.get("Retry-After","")
            try:delay=max(5,float(ra))
            except ValueError:
                try:delay=max(5,(parsedate_to_datetime(ra)-datetime.now(timezone.utc)).total_seconds())
                except Exception:delay=5
            if delay>60:blocked.add(key);raise
            print("HTTP",e.code,h,kind,"retry",delay,flush=True);time.sleep(delay)
        except (urllib.error.URLError,TimeoutError,ConnectionError,OSError):
            if attempt:
                if kind!="image":blocked.add(key)
                raise
            time.sleep(3)
def query(url,args,kind="product"):
    return fetch(url+"?"+urllib.parse.urlencode(args),kind)
def product(db,c):
    return query("https://world."+DOM[db]+"/api/v2/product/"+c+".json",{"fields":FIELDS}).get("product") or {}
def txt(v):
    if isinstance(v,str):return v
    if isinstance(v,dict):return next((v[k] for k in ("ja","main","en") if isinstance(v.get(k),str) and v[k]),"")
    if isinstance(v,list):return " ".join(txt(x.get("text") if isinstance(x,dict) else x) for x in v)
    return str(v or "")
def valid(c):
    return len(c) in (8,12,13,14) and c.isascii() and c.isdigit() and (sum(int(d)*(3 if i%2==0 else 1) for i,d in enumerate(reversed(c[:-1])))+int(c[-1]))%10==0
def norm(p):
    n=txt(p.get("product_name_ja")) or txt(p.get("product_name"));b=txt(p.get("brands"));q=txt(p.get("quantity"));t=txt(p.get("categories_tags") or p.get("categories"))
    if not q:
        m=re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|mg|g|ml|mL|L|個|本|枚|袋|錠|組|ロール)(?:\s*[×xX*]\s*\d+\s*(?:個|本|枚|袋|組|ロール)?)?",n,re.I)
        q=m.group() if m else ""
    return n,b,q,t
def japan(p):
    c=str(p.get("code") or "");n,b,q,t=norm(p)
    return (len(c)==13 and c.startswith(("45","49"))) or "japan" in txt(p.get("countries_tags") or p.get("countries")).lower() or (p.get("lang")=="ja" and bool(re.search("[ぁ-んァ-ン一-龯]",n)))
def category(p,db,preferred):
    n,b,q,t=norm(p);hay=n+" "+t
    if re.search(EXCLUDE,n+" "+b+" "+t,re.I):return None
    if db=="food":
        if preferred in range(4) and any(x in t for x in TAGS[preferred]):return preferred
        for i in (1,2,3,0):
            if re.search(PAT[i],hay,re.I) or any(x in t for x in TAGS[i]):return i
    else:
        for i in (7,4,5,6):
            if re.search(PAT[i],hay,re.I):return i
    return None
def count(i):
    return sum(x["category"]==CATS[i] and x["metadata_complete"] and bool(x["author"]) for x in rows.values())
def photo(p,db):
    c=str(p.get("code") or "");front=p.get("image_front_url") or "";imgs=p.get("images") or {}
    if isinstance(imgs,list):imgs={str(x.get("key")):x for x in imgs if isinstance(x,dict) and x.get("key") is not None}
    if not isinstance(imgs,dict):imgs={}
    # Search and snapshot rows carry a separate selected-images structure.
    selected=p.get("selected_images") or {}
    if isinstance(selected,dict):
        for f in selected.get("front") or []:
            if not isinstance(f,dict):continue
            s=f.get("source") or {};i=str(s.get("id") or "");lc=str(f.get("lc") or "")
            if i.isdigit() and re.fullmatch("[a-z]{2}",lc):
                imgs["front_"+lc]={"imgid":i,"rev":f.get("rev")}
                imgs[i]={"uploader":s.get("uploader") or ""}
    h="images."+DOM[db]
    folder="/".join((c.zfill(13)[:3],c.zfill(13)[3:6],c.zfill(13)[6:9],c.zfill(13)[9:])) if len(c)>=12 else c
    if isinstance(front,str) and host_ok(front):
        u=urllib.parse.urlparse(front)
        if u.hostname==h and u.path.startswith("/images/products/"):
            f=u.path.rsplit("/",1)[0].split("/images/products/",1)[1]
            if f.replace("/","").lstrip("0")==c.lstrip("0"):folder=f
            else:front=""
        else:front=""
    else:front=""
    choices=[(k,v) for k,v in imgs.items() if re.fullmatch("front(?:_[a-z]{2})?",k) and isinstance(v,dict)]
    nested=imgs.get("selected") or {}
    if isinstance(nested,dict):
        for lc,v in (nested.get("front") or {}).items():
            if isinstance(v,dict):choices.append(("front_"+lc,v))
    choices.sort(key=lambda t:(t[0]!="front_ja",t[0]!="front_en",t[0]))
    for k,v in choices:
        im=str(v.get("imgid") or "")
        if not im.isdigit():continue
        raw=imgs.get(im) or (imgs.get("uploaded") or {}).get(im) or {}
        author=str(raw.get("uploader") or "") if isinstance(raw,dict) else ""
        urls=["https://"+h+"/images/products/"+folder+"/"+im+".jpg"]
        if db=="food":urls.insert(0,"https://openfoodfacts-images.s3.eu-west-3.amazonaws.com/data/"+folder+"/"+im+".jpg")
        # Prefer untouched originals; do not associate an unrelated selected front with this image id.
        return urls,author,im,k
    return [],"","",""
def log_error(k,e):
    if isinstance(e,Deadline):raise e
    errors.append({"job":k,"error":str(e)[:450]})
    print("ERROR",k,str(e)[:160],flush=True)
def add(p,db,preferred,sku=""):
    c=str(p.get("code") or "")
    if not valid(c) or c in PROTECTED or p.get("obsolete") or c.lstrip("0") in rows:return
    n,b,q,t=norm(p)
    if not n or re.search(EXCLUDE,n+" "+b+" "+t,re.I):return
    if not sku and not japan(p):return
    i=preferred if sku else category(p,db,preferred)
    if i is None or count(i)>=NEED[i]+4:return
    urls,author,im,role=photo(p,db)
    if not urls or not author or not b or not q:
        k=(db,c)
        if k in seen:return
        seen.add(k)
        try:
            p2=product(db,c)
        except Exception as e:
            log_error("detail:"+db+":"+c,e);return
        if str(p2.get("code") or "")!=c:return
        p=p2;n,b,q,t=norm(p)
        if not n or re.search(EXCLUDE,n+" "+b+" "+t,re.I):return
        if not sku and (not japan(p) or category(p,db,preferred)!=i):return
        urls,author,im,role=photo(p,db)
    if not urls or not author or not all((n,b,q)):return
    for u in dict.fromkeys(urls):
        try:
            data=fetch(u,"image")
            with Image.open(io.BytesIO(data)) as pic:
                if min(pic.size)<100 or pic.width*pic.height>40000000:raise ValueError("image dimensions")
                ext={"JPEG":"jpg","PNG":"png","WEBP":"webp"}.get(pic.format)
                if not ext:raise ValueError("image format")
                pic.verify()
            with Image.open(io.BytesIO(data)) as pic:pic.load()
            digest=hashlib.sha256(data).hexdigest()
            if any(r["sha256"]==digest for r in rows.values()):return
            path="images/"+c+"-"+im+"."+ext;(R/path).write_bytes(data)
            evidence="evidence/"+c+".json";atomic(R/evidence,p)
            rows[c.lstrip("0")]={"category":CATS[i],"code":c,"name":n,"brand":b,"quantity":q,"original_sku_candidate":sku,"route":"EXACT_CODE_REVIEW" if sku else "REPLACEMENT_REVIEW","metadata_complete":True,"file":path,"sha256":digest,"bytes":len(data),"author":author,"image_id":im,"role":role,"source_url":"https://world."+DOM[db]+"/product/"+c,"image_url":u,"license_claim":"CC BY-SA 3.0 library policy; image and packaging rights review required","license_url":LIC,"license_evidence":POLICY if db=="food" else "https://world."+DOM[db]+"/terms-of-use","evidence_file":evidence,"price_status":"UNVERIFIED","approved":False}
            atomic(R/"candidates.json",list(rows.values()))
            print("IMAGE",CATS[i],c,len(data),"count",count(i),"/",NEED[i],flush=True)
            return
        except Exception as e:log_error("image:"+c,e)
def search_food(i,tag,page):
    args={"q":'countries:"en:japan" AND categories:"en:'+tag+'"',"langs":"ja,en","page_size":40,"page":page,"fields":"code,product_name,brands,quantity,lang,countries,categories,selected_images,uploaded_images,obsolete"}
    data=query("https://search.openfoodfacts.org/search",args,"search")
    hits=data.get("hits")
    if not isinstance(hits,list):raise ValueError("search result has no hits: "+str(list(data)))
    print("SEARCH food",i,tag,page,len(hits),flush=True)
    for hit in hits:
        if count(i)>=NEED[i]+4:break
        p=hit.get("_source",hit)
        if isinstance(p,dict):add(p,"food",i)
def search_other(db,term,preferred,page=1):
    args={"fields":FIELDS,"page_size":40,"page":page,"countries_tags_en":"japan"}
    if term:args["search_terms"]=term
    data=query("https://world."+DOM[db]+"/api/v2/search",args,"search")
    ps=data.get("products")
    if not isinstance(ps,list):raise ValueError("no products")
    print("SEARCH",db,term or "japan",len(ps),flush=True)
    for p in ps:
        if isinstance(p,dict):add(p,db,preferred)
def report():
    a=list(rows.values());atomic(R/"candidates.json",a);atomic(R/"errors.json",errors)
    s={"existing_protected":10,"missing_target":150,"downloaded_candidate_products":len(a),"approved_new":0,"published_new":0,"categories":[{"category":c,"needed":NEED[i],"downloaded_candidates":count(i)} for i,c in enumerate(CATS)],"requests":dict(stats),"paused_sources":sorted([list(x) for x in blocked]),"error_count":len(errors),"note":"Candidates only; prices, packaging rights, SKU and actual photo content require review."}
    atomic(R/"summary.json",s)
    with (R/"candidates.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(a[0]) if a else ["category","code","file"]);w.writeheader();w.writerows(a)
    esc=lambda x:html.escape(str(x),quote=True)
    cards=[]
    for r in a:
        cards.append('<article><img loading="lazy" src="'+esc(r["file"])+'"><h3>'+esc(r["name"])+'</h3><p>'+esc(r["category"]+" | "+r["brand"]+" | "+r["quantity"]+" | "+r["code"])+'</p><p>Photographer: '+esc(r["author"])+' · <a href="'+esc(r["source_url"])+'">source</a> · <a href="'+LIC+'">CC BY-SA 3.0 policy</a> · REVIEW REQUIRED</p></article>')
    (R/"review.html").write_text('<!doctype html><meta charset="utf-8"><title>Candidate photo review</title><style>body{font:15px system-ui;background:#f4f6f1;color:#234;padding:20px}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}article{background:white;padding:12px;border-radius:8px}img{width:100%;height:230px;object-fit:contain}p{overflow-wrap:anywhere}</style><h1>Photo candidates, not approved for shop publication</h1><pre>'+esc(json.dumps(s,ensure_ascii=False,indent=2))+'</pre><main>'+"".join(cards)+'</main>',encoding="utf-8")
    print("SUMMARY",json.dumps(s,ensure_ascii=False),flush=True)
def main():
    try:
        # Round robin across categories; avoid exhausting all runtime on food.
        for i in range(4):
            try:search_food(i,TAGS[i][0],1)
            except Exception as e:log_error("food:"+TAGS[i][0],e)
        for db in ("products","beauty"):
            try:search_other(db,"",None)
            except Exception as e:log_error("japan:"+db,e)
        for i in range(4,8):
            for term in TERMS[i][:2]:
                if count(i)>=NEED[i]+4:break
                for db in (("beauty","products") if i in (5,6) else ("products","beauty")):
                    if ("world."+DOM[db],"search") in blocked or ("world."+DOM[db],"all") in blocked:continue
                    try:search_other(db,term,i)
                    except Exception as e:log_error(db+":"+term,e)
        for i in range(4):
            for tag in TAGS[i][1:]:
                if count(i)>=NEED[i]+4 or ("search.openfoodfacts.org","search") in blocked:break
                try:search_food(i,tag,1)
                except Exception as e:log_error("food:"+tag,e)
        # Existing barcode leads, do not presume retailer JAN equals selling pack.
        for i,items in enumerate(EXACT):
            for token in items.split():
                if count(i)>=NEED[i]+4:break
                sku,c=token.split(":")
                if not valid(c):continue
                dbs=("food",) if i<4 else ("beauty","products") if i in (5,6) else ("products","beauty")
                for db in dbs:
                    if ("world."+DOM[db],"product") in blocked or ("world."+DOM[db],"all") in blocked:continue
                    try:
                        p=product(db,c)
                        if p and str(p.get("code") or "")==c:add(p,db,i,sku);break
                    except Exception as e:log_error("exact:"+db+":"+c,e)
    except (Deadline,KeyboardInterrupt):print("Time bound reached; saving results",flush=True)
    finally:report()
if __name__=="__main__":main()
