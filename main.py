import os,re,math,uuid,time,asyncio,threading,requests,psycopg,hashlib,hmac,json,html,secrets,csv,io,base64
from flask import Flask,request,redirect,make_response,g,Response
from telegram import InlineKeyboardButton as B,InlineKeyboardMarkup as M
from telegram.ext import Application,CommandHandler,CallbackQueryHandler,MessageHandler,filters
from datetime import datetime,timezone,timedelta
from urllib.parse import quote,unquote,urlparse

def env(*n,d=""):
 for x in n:
  v=os.getenv(x,"").strip()
  if v:return v
 return d
TOKEN=env("BOT_TOKEN","TELEGRAM_BOT_TOKEN");DB=env("DATABASE_URL");PAY=env("PAYSTACK_SECRET_KEY","PAYSTACK_SECRET")
SUPER=env("SUPER_ADMIN_USERNAME","SUPER_ADMIN",d="hardesoy3").replace("@","").lower()
SITE=env("SITE_URL",d="https://dleoplug.com.ng").rstrip("/");BOTLINK="https://t.me/dLeoShopBot"
WEB_SECRET=TOKEN or secrets.token_hex(32)  # cookie signing key; BOT_TOKEN keeps existing logins valid
SIM=env("FIVESIM_API_URL",d="https://5sim.net/v1").rstrip("/")
if not SIM.endswith("/v1"):SIM+="/v1"
SIMK=env("FIVESIM_API_KEY");GLOBE=env("GLOBERBOOST_API_URL",d="https://globerboost.com/api/v2");GLOBEK=env("GLOBERBOOST_API_KEY")
SH={"Authorization":f"Bearer {SIMK}","Accept":"application/json"};CACHE={};LOCKS=set();LOW=set();UCACHE={};DBLOCAL=threading.local()
PIN_C=["usa","england","canada","australia","germany","france","netherlands","spain","italy","india","nigeria","brazil","indonesia","philippines","vietnam","russia","ukraine","poland","turkey","mexico","ghana","kenya","southafrica"]
PIN_P=["whatsapp","telegram","facebook","instagram","google","signal","gmail","youtube","tiktok","twitter","discord","snapchat","microsoft","apple","amazon","netflix","paypal","binance","uber","linkedin","spotify"]
PLAT=["Instagram","TikTok","WhatsApp","Telegram","Facebook","YouTube","Twitter","Spotify","Snapchat","Discord","Other"]
ALIAS={"uk":"england","united kingdom":"england","america":"usa","united states":"usa","south africa":"southafrica","wa":"whatsapp","tg":"telegram","ig":"instagram","fb":"facebook"}
def label(x):return {"usa":"USA","england":"Uk","southafrica":"South Africa"}.get(x,str(x).replace("_"," ").title())
def now():return datetime.now(timezone.utc).isoformat()
def left(t):
 try:
  c=datetime.fromisoformat(t);c=c.replace(tzinfo=timezone.utc) if c.tzinfo is None else c
  s=max(0,int((c+timedelta(minutes=20)-datetime.now(timezone.utc)).total_seconds()))
 except:s=1200
 return f"{s//60:02d}:{s%60:02d}"
import queue
POOL=queue.LifoQueue()
def conn():
 """Borrow an open Neon connection from the shared pool (opening a new one costs ~0.5-1s)."""
 while True:
  try:c=POOL.get_nowait()
  except queue.Empty:return psycopg.connect(DB,autocommit=True,connect_timeout=10)
  if not c.closed:return c
def q(sql,a=(),one=False):
 for i in range(2):
  c=None
  try:
   c=conn()
   with c.cursor() as cur:
    cur.execute(sql,a)
    r=cur.fetchall()if cur.description else None
   if POOL.qsize()<10:POOL.put(c)
   else:c.close()
   if"settings"in sql and("INSERT"in sql or"UPDATE"in sql or"DELETE"in sql):
    for k in[k for k in list(CACHE)if str(k).startswith("set:")]:CACHE.pop(k,None)
   if r is None:return None
   return (r[0] if r else None) if one else r
  except Exception:
   try:c and c.close()
   except:pass
   if i:raise
def init():
 tables=[
 "CREATE TABLE IF NOT EXISTS users(user_id BIGINT PRIMARY KEY,username TEXT,balance BIGINT DEFAULT 0,spent BIGINT DEFAULT 0,ref_by BIGINT,ref_paid BOOLEAN DEFAULT FALSE,banned BOOLEAN DEFAULT FALSE,restricted BOOLEAN DEFAULT FALSE)",
 "CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT)",
 "CREATE TABLE IF NOT EXISTS number_prices(country TEXT,platform TEXT,server TEXT,price BIGINT,PRIMARY KEY(country,platform,server))",
 "CREATE TABLE IF NOT EXISTS payments(ref TEXT PRIMARY KEY,user_id BIGINT,amount BIGINT,status TEXT)",
 "CREATE TABLE IF NOT EXISTS transactions(id SERIAL PRIMARY KEY,user_id BIGINT,amount BIGINT,type TEXT,note TEXT,created_at TEXT)",
 "CREATE TABLE IF NOT EXISTS number_orders(id SERIAL PRIMARY KEY,user_id BIGINT,number_title TEXT,phone TEXT,price BIGINT,status TEXT,external_id TEXT,code TEXT,created_at TEXT)",
 "CREATE TABLE IF NOT EXISTS boost_orders(id SERIAL PRIMARY KEY,user_id BIGINT,title TEXT,link TEXT,price BIGINT,qty BIGINT,status TEXT DEFAULT 'pending',external_id TEXT,created_at TEXT,refunded BOOLEAN DEFAULT FALSE)",
 "CREATE TABLE IF NOT EXISTS log_products(id SERIAL PRIMARY KEY,category TEXT,title TEXT,price BIGINT,vendor_id BIGINT,status TEXT DEFAULT 'active',description TEXT DEFAULT '')",
 "CREATE TABLE IF NOT EXISTS log_stock(id SERIAL PRIMARY KEY,product_id INT,details TEXT,status TEXT DEFAULT 'available',buyer_id BIGINT)",
 "CREATE TABLE IF NOT EXISTS vendors(user_id BIGINT PRIMARY KEY,username TEXT,status TEXT,role TEXT DEFAULT 'vendor',full_name TEXT,whatsapp_number TEXT,calling_number TEXT,bank_name TEXT,account_number TEXT,account_name TEXT)",
 "CREATE TABLE IF NOT EXISTS support_map(admin_msg_id BIGINT PRIMARY KEY,user_id BIGINT)",
 "CREATE TABLE IF NOT EXISTS payouts(id SERIAL PRIMARY KEY,owner_id BIGINT,role TEXT,order_details TEXT,sale_price BIGINT,percent INT,amount BIGINT,status TEXT,due_at TEXT,bank_details TEXT,created_at TEXT)",
 "CREATE TABLE IF NOT EXISTS category_status(owner_id BIGINT,category TEXT,status TEXT,PRIMARY KEY(owner_id,category))",
 "CREATE TABLE IF NOT EXISTS log_categories(id SERIAL PRIMARY KEY,name TEXT UNIQUE)","CREATE TABLE IF NOT EXISTS admins(user_id BIGINT PRIMARY KEY,username TEXT,added_by TEXT,created_at TIMESTAMP DEFAULT NOW())"]
 cols={"users":"username TEXT,balance BIGINT DEFAULT 0,spent BIGINT DEFAULT 0,ref_by BIGINT,ref_paid BOOLEAN DEFAULT FALSE,banned BOOLEAN DEFAULT FALSE,restricted BOOLEAN DEFAULT FALSE,restrict_until TEXT,email TEXT,password_hash TEXT,created_at TEXT",
 "settings":"value TEXT","number_prices":"country TEXT,platform TEXT,server TEXT,price BIGINT","payments":"user_id BIGINT,amount BIGINT,status TEXT,created_at TEXT",
 "transactions":"user_id BIGINT,amount BIGINT,type TEXT,note TEXT,created_at TEXT",
 "number_orders":"user_id BIGINT,number_title TEXT,phone TEXT,price BIGINT,status TEXT,external_id TEXT,code TEXT,created_at TEXT",
 "boost_orders":"user_id BIGINT,title TEXT,link TEXT,price BIGINT,qty BIGINT,status TEXT DEFAULT 'pending',external_id TEXT,created_at TEXT,refunded BOOLEAN DEFAULT FALSE",
 "log_products":"category TEXT,title TEXT,price BIGINT,vendor_id BIGINT,status TEXT DEFAULT 'active',description TEXT DEFAULT ''",
 "log_stock":"product_id INT,details TEXT,status TEXT DEFAULT 'available',buyer_id BIGINT,sold_price BIGINT,sold_at TEXT,source TEXT,api_product_id TEXT,api_title TEXT,api_category TEXT,api_cost DOUBLE PRECISION,api_response TEXT,external_id TEXT,preview TEXT",
 "vendors":"username TEXT,status TEXT,role TEXT DEFAULT 'vendor',full_name TEXT,whatsapp_number TEXT,calling_number TEXT,bank_name TEXT,account_number TEXT,account_name TEXT",
 "support_map":"user_id BIGINT",
 "payouts":"owner_id BIGINT,role TEXT,order_details TEXT,sale_price BIGINT,percent INT,amount BIGINT,status TEXT,due_at TEXT,bank_details TEXT,created_at TEXT",
 "category_status":"status TEXT"}
 for s in tables:q(s)
 q("INSERT INTO log_categories(name) SELECT DISTINCT category FROM log_products WHERE category IS NOT NULL AND category<>'' ON CONFLICT(name)DO NOTHING")
 for t,cs in cols.items():

  for c in cs.split(","):q(f"ALTER TABLE {t} ADD COLUMN IF NOT EXISTS {c.strip()}")
 # Recover backend details from old column names
 try:
  old_cols=[r[0]for r in q("SELECT column_name FROM information_schema.columns WHERE table_name='log_stock'AND data_type IN('text','character varying')")]
  for c in old_cols:
   if c not in("details","status","sold_at","source","api_product_id","api_title","api_category","api_response","external_id"):
    q(f'UPDATE log_stock SET details="{c}" WHERE (details IS NULL OR details=\'\' OR details=\'None\') AND "{c}" IS NOT NULL AND "{c}"<>\'\'')
 except Exception as e:print("DETAILS MIGRATE",repr(e),flush=True)
def ensure(u,ref=None):
 old=UCACHE.get(u.id)
 if old and old[0]==u.username and time.time()-old[1]<60 and ref is None:return
 q("INSERT INTO users(user_id,username,ref_by,created_at)VALUES(%s,%s,%s,%s)ON CONFLICT(user_id)DO UPDATE SET username=EXCLUDED.username",(u.id,u.username,ref,now()));UCACHE[u.id]=(u.username,time.time())
def bal(uid):
 q("INSERT INTO users(user_id,created_at)VALUES(%s,%s)ON CONFLICT DO NOTHING",(uid,now()));return q("SELECT COALESCE(balance,0),COALESCE(spent,0)FROM users WHERE user_id=%s",(uid,),1)
def flags(uid):
 k=f"flags:{uid}"
 if k in CACHE and time.time()-CACHE[k][0]<15:return CACHE[k][1]
 r=q("SELECT COALESCE(banned,FALSE),COALESCE(restricted,FALSE),restrict_until FROM users WHERE user_id=%s",(uid,),1)
 if not r:r=(False,False)
 else:
  banned,restricted,until=r
  if restricted and until:
   try:
    exp=datetime.fromisoformat(until);exp=exp.replace(tzinfo=timezone.utc)if exp.tzinfo is None else exp
    if exp<=datetime.now(timezone.utc):q("UPDATE users SET restricted=FALSE,restrict_until=NULL WHERE user_id=%s",(uid,));restricted=False
   except:pass
  r=(banned,restricted)
 CACHE[k]=(time.time(),r);return r
def restrict_left(uid):
 r=q("SELECT restrict_until FROM users WHERE user_id=%s AND COALESCE(restricted,FALSE)",(uid,),1)
 if not r or not r[0]:return "until admin unrestrict you"
 try:
  exp=datetime.fromisoformat(r[0]);exp=exp.replace(tzinfo=timezone.utc)if exp.tzinfo is None else exp
  s=max(0,int((exp-datetime.now(timezone.utc)).total_seconds()));d,h,m=s//86400,s%86400//3600,s%3600//60
  return f"{d}d {h}h {m}m"if d else f"{h}h {m}m"if h else f"{m}m"
 except:return "until admin unrestrict you"
def debit(uid,a,n):
 bal(uid)
 r=q("UPDATE users SET balance=balance-%s,spent=spent+%s WHERE user_id=%s AND balance>=%s RETURNING balance",(a,a,uid,a),1)
 if not r:return False
 tx(uid,-a,"purchase",n);return True
def refund(uid,a,n):
 credit(uid,a,n);q("UPDATE users SET spent=GREATEST(COALESCE(spent,0)-%s,0) WHERE user_id=%s",(a,uid))
def credit(uid,a,n):bal(uid);q("UPDATE users SET balance=balance+%s WHERE user_id=%s",(a,uid));tx(uid,a,"credit",n)
def setting(k):
 c=CACHE.get("set:"+k)
 if c and time.time()-c[0]<30:return c[1]
 v=_setting(k);CACHE["set:"+k]=(time.time(),v);return v
def _setting(k):
 r=q("SELECT value FROM settings WHERE key=%s",(k,),1)
 try:return float(r[0]) if r else float(env(k))
 except:return {"FIVESIM_RATE":1600,"FIVESIM_MARKUP":30,"GLOBERBOOST_RATE":1550,"GLOBERBOOST_MARKUP":25,"SUJAN_PCT_DEFAULT":30,"SUJAN_RATE":1,"SUJAN_LOW_NGN":5000,"RESTOCK_SIM_USD":5,"RESTOCK_GLOBE_USD":5,"RESTOCK_SUJAN_NGN":5000}.get(k,0)
def is_super(u):return bool(u and is_admin(u.id,u.username or ""))
is_admin=lambda uid,uname="":bool(uname and uid and int(uid)>0 and uname.lower()==SUPER)
def role(u):
 if is_admin(u.id,u.username or ""):return "admin"
 k=f"role:{u.id}"
 if k in CACHE and time.time()-CACHE[k][0]<15:return CACHE[k][1]
 r=q("SELECT status,role FROM vendors WHERE user_id=%s",(u.id,),1);v="vendor"if r and r[0]=="approved"else"user";CACHE[k]=(time.time(),v);return v
def can(u):return role(u) in("admin","vendor")
def super_id():
  c=CACHE.get("super_id")
  if c and c[1] and time.time()-c[0]<300:return c[1]
  r=q("SELECT user_id FROM users WHERE lower(username)=%s AND user_id>0 ORDER BY user_id LIMIT 1",(SUPER,),1);v=r[0] if r else None;CACHE["super_id"]=(time.time(),v);return v
def send(uid,text,kb=None,parse=None):
 """Send a Telegram message. Returns the message_id (or None). Website-only accounts (id<=0) are skipped."""
 try:
  if not TOKEN or not uid or int(uid)<=0:return None
  d={"chat_id":int(uid),"text":str(text)[:4096]}
  if kb:d["reply_markup"]=kb
  if parse:d["parse_mode"]=parse
  r=requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",json=d,timeout=15)
  try:return(r.json().get("result")or{}).get("message_id")
  except Exception:return None
 except Exception:return None
async def notify(ctx,text,kb=None):
 sid=super_id()
 if sid:
  try:await ctx.bot.send_message(sid,text,reply_markup=kb)
  except:pass
async def ans(qq,text=None,alert=False):
 try:await qq.answer(text,show_alert=alert)
 except:pass
def cached(k,f,ttl=300,stale=False):
 if k in CACHE and time.time()-CACHE[k][0]<ttl:return CACHE[k][1]
 if stale and k in CACHE and CACHE[k][1]:
  if("refresh:"+k)not in LOCKS:
   LOCKS.add("refresh:"+k)
   def bg():
    try:
     v=f()
     if v:CACHE[k]=(time.time(),v)
    except Exception as e:print("REFRESH",k,repr(e),flush=True)
    finally:LOCKS.discard("refresh:"+k)
   threading.Thread(target=bg,daemon=True).start()
  return CACHE[k][1]
 v=f();CACHE[k]=(time.time(),v);return v
def nav(back=None,page=None,total=1,prefix=None):
 r=[]
 if page is not None and total>1:
  x=[]
  if page>0:x.append(B("Previous ⬅️",callback_data=f"{prefix}:{page-1}"))
  if page<total-1:x.append(B("Next ➡️",callback_data=f"{prefix}:{page+1}"))
  if x:r.append(x)
 r.append([B("Back ⬅️",callback_data=back),B("Home 🏠",callback_data="home")]if back else[B("Home 🏠",callback_data="home")])
 return r
def web_code(uid):
 """One-time (10 min) website login link for this Telegram account."""
 q("CREATE TABLE IF NOT EXISTS web_login(code TEXT PRIMARY KEY,user_id BIGINT,expires_at TEXT,used BOOLEAN DEFAULT FALSE)")
 code=secrets.token_urlsafe(24)
 q("INSERT INTO web_login(code,user_id,expires_at)VALUES(%s,%s,%s)",(hashlib.sha256(code.encode()).hexdigest(),uid,(datetime.now(timezone.utc)+timedelta(minutes=10)).isoformat()))
 return f"{SITE}/login?code={code}"
def home_kb(u):
 kb=[[B("Buy Logs🪵",callback_data="logs:0")],[B("Buy Numbers 📞",callback_data="numbers:0")],[B("Boost Accounts 🚀",callback_data="boost")],
 [B("Wallet💰",callback_data="wallet"),B("Profile 👤",callback_data="profile")],[B("Refer & Earn 🎁",callback_data="refer"),B("Support 🎧",callback_data="support")]]
 try:
  kb.append([B("🌐 Open Website",url=web_code(u.id))])
 except Exception as e:print("WEB LOGIN BTN",repr(e),flush=True)
 r=role(u);kb.append([B({"admin":"Admin Dashboard 🛡️","vendor":"Vendor Dashboard 🏪"}.get(r,"Become a vendor 🏪"),callback_data="admin" if r=="admin" else"vendor")])
 return M(kb)
async def show_home(m,u):
 b,s=bal(u.id);t=f"Welcome to DLEO PLUG SHOP! 😊\n\nUSER ID: {u.id}\nTOTAL SPENT: ₦{s:,}\nTOTAL BALANCE: ₦{b:,}"
 try:await m.edit_message_text(t,reply_markup=home_kb(u))
 except:await m.reply_text(t,reply_markup=home_kb(u))
def countries():
 def f():
  try:
   d=requests.get(f"{SIM}/guest/countries",headers=SH,timeout=15).json();n=list(d.keys())if isinstance(d,dict)else[]
  except Exception as e:print("COUNTRIES",repr(e),flush=True);n=[]
  n=n or PIN_C;return[c for c in PIN_C if c in n]+sorted(c for c in n if c not in PIN_C)
 return cached("countries",f,3600)
def products(country):
 def f():
  try:
   d=requests.get(f"{SIM}/guest/products/{country}",headers=SH,timeout=15).json();n=[k for k,v in d.items()if not isinstance(v,dict)or v.get("Qty",1)>0]if isinstance(d,dict)else[]
  except Exception as e:print("PRODUCTS",repr(e),flush=True);n=[]
  n=n or PIN_P;return[p for p in PIN_P if p in n]+sorted(p for p in n if p not in PIN_P)
 return cached(f"prod:{country}",f,1800)
def prices(country,product):
 def f():
  try:
   d=requests.get(f"{SIM}/guest/prices",params={"country":country,"product":product},headers=SH,timeout=15).json();o=[]
   for a in(d or{}).values():
    for b in(a or{}).values():
     for op,v in(b or{}).items():
      if isinstance(v,dict)and v.get("count",0)>0:o.append((float(v.get("cost",0)),op))
   return sorted(o)
  except Exception as e:print("PRICES",repr(e),flush=True);return[]
 return cached(f"price:{country}:{product}",f,180)
def num_opts(country,product):
 man=q("SELECT server,price FROM number_prices WHERE lower(country)=%s AND lower(platform)=%s ORDER BY price",(country,product))
 if man:return[(s,int(p))for s,p in man],[]
 seen=set();u=[]
 for c,op in prices(country,product):
  if c not in seen:u.append((c,op));seen.add(c)
 picks=u if len(u)<=3 else[u[0],u[len(u)//2],u[-1]]
 return[(f"server {i+1}",sim_price(c))for i,(c,op)in enumerate(picks)],[op for c,op in picks]
def globe(action,**kw):
 if not GLOBEK:warn_missing("GLOBERBOOST_API_KEY");return{"error":"GLOBERBOOST_API_KEY missing"}
 try:
  r=requests.post(GLOBE,data={"key":GLOBEK,"action":action,**kw},timeout=20);print("GLOBE",action,r.status_code,r.text[:150],flush=True)
  try:return r.json()
  except Exception:return{"error":f"GloberBoost HTTP {r.status_code}"}
 except Exception as e:print("GLOBE",action,repr(e),flush=True);return{"error":"GloberBoost did not answer. Try again."}
def services():
 def f():
  d=globe("services");return[{"id":str(s.get("service",s.get("id"))),"name":str(s.get("name","")),"cat":str(s.get("category","")),"rate":float(s.get("rate",0)),"min":int(s.get("min",10)),"max":int(s.get("max",100000))}for s in d]if isinstance(d,list)else[]
 return cached("services",f,1800,stale=True)
def plat_of(s):
 t=(s["name"]+" "+s["cat"]).lower()
 for p in PLAT[:-1]:
  if p.lower()in t:return p
 return"Other"
def sim_price(cost):return int(math.ceil(float(cost)*setting("FIVESIM_RATE")*(1+setting("FIVESIM_MARKUP")/100)))  # 5sim: cost($) x rate + markup %
def bcoef():return setting("GLOBERBOOST_RATE")*(1+setting("GLOBERBOOST_MARKUP")/100)/1000  # GloberBoost: ₦ per unit for $1/1k rate
def bprice(rate,qty):return max(50,math.ceil(float(rate)*qty*bcoef()))
# ================= SUJAN LOGS API (auto resell) =================
SUJ=env("SUJAN_API_URL",d="https://api.sujanlogsmarketplace.com/v1").strip().rstrip("/");SUJK=env("SUJAN_API_KEY")
SUJ=SUJ.replace("/reseller/v1","/v1").rstrip("/")  # old reseller path -> correct /v1 base
if not SUJ.endswith("/v1"):SUJ+="/v1"
SUJK=SUJK.strip().strip('"').strip("'")
if SUJK.lower().startswith("bearer "):SUJK=SUJK[7:].strip()  # key pasted with "Bearer " in front
SUJH={"Authorization":f"Bearer {SUJK}","Accept":"application/json","Content-Type":"application/json","User-Agent":"DleoPlug/1.0 (+https://dleoplug.com.ng)"}
def _num(v):
 if v is None or isinstance(v,bool):return None
 try:return float(str(v).replace(",","").replace("₦","").replace("NGN","").strip())
 except:return None
def _pick(o,*keys):
 if not isinstance(o,dict):return None
 for k in keys:
  if o.get(k) not in(None,""):return o[k]
 return None
def _list(d):
 if isinstance(d,list):return d
 if isinstance(d,dict):
  for k in("data","products","items","results","logs","records"):
   v=d.get(k)
   if isinstance(v,list):return v
   if isinstance(v,dict):
    r=_list(v)
    if r:return r
 return []
def suj_raw(path):
 try:
  r=requests.get(f"{SUJ}{path}",headers=SUJH,timeout=20)
  try:return r.status_code,r.json()
  except:return r.status_code,r.text[:3000]
 except Exception as e:return 0,repr(e)
def suj_balance():
 def f():
  if not SUJK:return None
  c,d=suj_raw("/balance")
  dd=d.get("data")if isinstance(d,dict)else None
  for o in(d,dd,dd.get("wallet")if isinstance(dd,dict)else None,d.get("wallet")if isinstance(d,dict)else None):
   if isinstance(o,dict):
    v=_num(_pick(o,"balance_minor","available_balance_minor","wallet_balance_minor","amount_minor"))
    if v is not None:return v/100  # Sujan sends kobo in *_minor fields
    v=_num(_pick(o,"balance","wallet_balance","available_balance","availableBalance","amount"))
   else:v=_num(o)
   if v is not None:return v
  print("SUJAN BAL unreadable",c,str(d)[:300],flush=True);return None
 return cached("suj_bal",f,60,stale=True)
def suj_products():
 def f():
  if not SUJK:return[]
  c,d=suj_raw("/products")
  if c!=200:
   print("SUJAN PRODUCTS HTTP",c,str(d)[:300],flush=True)
   if c in(401,403)and"sujan_key"not in LOW:
    LOW.add("sujan_key");sid=super_id()
    if sid:send(sid,f"⚠️ Sujan rejected SUJAN_API_KEY (HTTP {c}).\nCheck the key in Render → Environment. API logs are hidden from the shop until it works.")
   return CACHE.get("suj_last",(0,[]))[1]
  LOW.discard("sujan_key")
  items=list(_list(d))
  try:  # follow extra pages when Sujan paginates /products
   meta=d.get("meta")if isinstance(d,dict)and isinstance(d.get("meta"),dict)else(d if isinstance(d,dict)else{})
   last=int(_num(_pick(meta,"last_page","total_pages","pages","lastPage","totalPages"))or 1)
   pg=2
   while pg<=min(last,30):
    c2,d2=suj_raw(f"/products?page={pg}")
    if c2!=200:break
    more=_list(d2)
    if not more:break
    items+=more;pg+=1
  except Exception as e:print("SUJAN PAGES",repr(e),flush=True)
  out=[]
  for p in items:
   if not isinstance(p,dict):continue
   pid=_pick(p,"id","product_id","productId")
   pr=p.get("pricing")if isinstance(p.get("pricing"),dict)else{}
   cost=_num(_pick(p,"price_minor","reseller_price_minor","selling_price_minor","unit_price_minor","amount_minor"))
   if cost is None:cost=_num(_pick(pr,"price_minor","unit_price_minor","amount_minor"))
   if cost is not None:cost=cost/100  # Sujan *_minor = kobo -> Naira
   else:
    cost=_num(_pick(p,"price","reseller_price","selling_price","unit_price","amount","cost"))
    if cost is None:cost=_num(_pick(pr,"price","unit_price","amount"))
   if pid is None or cost is None:
    print("SUJAN PRODUCT SKIPPED (no id/price) keys:",list(p.keys())[:25],flush=True);continue
   cat=_pick(p,"category_name","category","subcategory_name","subcategory","platform","parent_category","type")
   if isinstance(cat,dict):cat=_pick(cat,"name","title")
   st=_pick(p,"available_stock","stock_count","stock","available_count","in_stock_count","available","quantity","qty","in_stock","count")
   if isinstance(st,bool):st=1 if st else 0
   elif isinstance(st,(list,dict)):st=len(st)
   else:
    st=_num(st);st=None if st is None else int(st)
   if str(_pick(p,"status")or"").lower()in("inactive","disabled","out_of_stock","unavailable"):st=0
   title=_pick(p,"name","title","product_name")or f"Product {pid}";desc=_pick(p,"description","details","info")or""
   out.append({"id":str(pid),"cat":str(cat or"Other").strip()or"Other","title":str(title),"cost":cost,"stock":st,"desc":str(desc)})
  if out:CACHE["suj_last"]=(time.time(),out)
  elif items:print("SUJAN PRODUCTS: got",len(items),"items but none parsed. First keys:",list(items[0].keys())[:25]if isinstance(items[0],dict)else type(items[0]).__name__,flush=True)
  return out or CACHE.get("suj_last",(0,[]))[1]
 return cached("suj_products",f,120,stale=True)
def suj_pcts():
 def f():
  o={}
  for k,v in(q("SELECT key,value FROM settings WHERE key LIKE %s",("SUJAN_PCT:%",))or[]):
   n=_num(v)
   if n is not None:o[k[10:]]=n
  return o
 return cached("suj_pcts",f,60)
def suj_low(b):
 """ONE Telegram alert when Sujan balance first drops below ₦5,000 (state saved in DB, no resend after restart). Resets only after it goes back above."""
 try:
  if b is None:return
  th=setting("SUJAN_LOW_NGN")or 5000;st=sget("SUJAN_LOW_ALERTED","0")
  if b<th and st!="1":
   if q("INSERT INTO settings(key,value)VALUES('SUJAN_LOW_ALERTED','1')ON CONFLICT(key)DO UPDATE SET value='1' WHERE settings.value IS DISTINCT FROM '1' RETURNING key",(),1):
    sid=super_id()
    if sid:send(sid,f"⚠️ Low Sujan Logs balance: ₦{b:,.2f} (below ₦{th:,.0f})\nOrders your balance cannot cover are blocked (buyer is not charged). Fund your Sujan wallet.\nYou get this alert once; it resets after the balance goes back above ₦{th:,.0f}.")
  elif b>=th and st=="1":sset("SUJAN_LOW_ALERTED","0")
 except Exception as e:print("SUJAN LOW",repr(e),flush=True)
def suj_list():
 ps=suj_products()
 if not ps:return[]
 rate=setting("SUJAN_RATE")or 1;dp=setting("SUJAN_PCT_DEFAULT");pc=suj_pcts();b=suj_balance();out=[]
 for p in ps:
  x=dict(p);pct=pc.get(p["cat"].lower(),dp);x["pct"]=pct
  x["price"]=int(math.ceil(p["cost"]*rate*(1+pct/100)/10)*10)
  out.append(x)
 return out
def suj_get(pid):return next((p for p in suj_list()if p["id"]==str(pid)),None)
def sstock(p):return"Available"if p["stock"]is None else str(p["stock"])
SECRET_W=("password","passwd","pass","pwd","credential","login","secret","token","otp","2fa","twofa","totp","cookie","recovery","backup","pin","private","seed","key","content","details","email_pass","email","mail","username","user_name")
def _secret(k):k=str(k).lower();return any(w in k for w in SECRET_W)
MASK_W=("password","passwd","pass","pwd","login","secret","token","cookie","credential","otp","2fa","totp","session","auth","apikey","api_key","recovery","backup_code")
def suj_mask(o,dep=0):
 """Copy of an API answer with password/login/secret/token/cookie values hidden. Never contains the API key."""
 if dep>8:return"…"
 if isinstance(o,dict):return{k:("••••••"if any(w in str(k).lower()for w in MASK_W)and v not in(None,"")else suj_mask(v,dep+1))for k,v in o.items()}
 if isinstance(o,list):return[suj_mask(x,dep+1)for x in o[:50]]
 if isinstance(o,str)and SUJK and SUJK in o:return o.replace(SUJK,"••••••")
 return o
def _pkey(k):
 k=str(k).replace("_"," ").strip().title()
 return{"Profile Url":"Profile Link","Url":"Link","Profile Link Url":"Profile Link"}.get(k,k)
def suj_stock_rows(d):
 """Find the stock rows. Sujan docs: {"data":{"available_stock":2,"options":[{"id":1045,"public_data":"...","preview":{...}}]}}"""
 for o in((d.get("data")if isinstance(d,dict)else None),d):
  if isinstance(o,list):return o
  if isinstance(o,dict):
   for k in("options","previews","preview_options","public_previews","accounts","items","stocks","stock","available_accounts","inventory","inventory_items","available","list","records","data"):
    if isinstance(o.get(k),list):return o[k]
 return[]
def suj_stock_count(d):
 for o in((d.get("data")if isinstance(d,dict)else None),d):
  if isinstance(o,dict):
   v=_num(_pick(o,"available_stock","stock_count","available","count","stock"))
   if v is not None:return int(v)
 return None
def suj_parse_stock(d):
 """[(stock_id,label,preview_text)] - public preview only, never login details."""
 out=[]
 for i,a in enumerate(suj_stock_rows(d),1):
  if isinstance(a,(str,int)):out.append((str(a),f"Stock #{i}",""));continue
  if not isinstance(a,dict):continue
  st=str(_pick(a,"status","state")or"").lower()
  if st and st not in("available","active","in_stock","instock","unsold","ready","open"):continue
  aid=_pick(a,"id","inventory_item_id","account_id","stock_id","item_id","preview_id","uuid")
  if aid is None:continue
  lab=_pick(a,"label","title","name","display_id")
  if isinstance(lab,dict):lab=_pick(lab,"name","title")
  lines=[];seen=set()
  def add(k,v):
   v=str(v).strip()
   if not v or v.lower() in seen:return
   seen.add(v.lower());lines.append(f"{_pkey(k)}: {v}"if k else v)
  for pk in("preview","attributes","meta","info","public_preview"):
   pv=a.get(pk)
   if isinstance(pv,dict):
    for k,v in pv.items():
     if v in(None,"")or isinstance(v,(dict,list))or _secret(k):continue
     add(k,v)
   elif isinstance(pv,list):
    for v in pv:
     if isinstance(v,(str,int,float)):add("",v)
   elif pv not in(None,""):add("",pv)
  pdx=a.get("public_data")
  if isinstance(pdx,dict):
   for k,v in pdx.items():
    if v not in(None,"")and not isinstance(v,(dict,list))and not _secret(k):add(k,v)
  elif pdx not in(None,""):
   for seg in str(pdx).split("|"):
    seg=seg.strip()
    if not seg:continue
    k,_,v=seg.partition(":")
    val=(v if _ else seg).strip()
    if val.lower() in seen:continue
    if _ and not _secret(k):add(k.strip(),val)
    elif not _:add("",seg)
  skip={"id","inventory_item_id","account_id","stock_id","item_id","preview_id","uuid","label","title","name","display_id","status","state","product_id","created_at","updated_at","price_minor","currency","preview","attributes","meta","info","public_preview","public_data"}
  for k,v in a.items():
   if k in skip or _secret(k)or v in(None,"")or isinstance(v,(dict,list,bool)):continue
   add(k,v)
  out.append((str(aid)[:80],str(lab or f"Stock #{i}")[:120],"\n".join(lines)[:1500]))
 return out
def suj_stock(pid):
 """Try Sujan preview endpoints in parallel, cache result 5 minutes."""
 def f():
  if not SUJK:return[]
  from concurrent.futures import ThreadPoolExecutor
  urls=[f"{SUJ}/products/{pid}/stock",f"{SUJ}/products/{pid}/stocks",f"{SUJ}/products/{pid}/inventory",f"{SUJ}/products/{pid}/accounts",f"{SUJ}/products/{pid}/preview",f"{SUJ}/products/{pid}/options",f"{SUJ}/stock/{pid}",f"{SUJ}/inventory/{pid}","https://api.sujanlogsmarketplace.com/reseller/v1/products/%s/stock"%pid,"https://api.sujanlogsmarketplace.com/api/v1/products/%s/stock"%pid]
  def one(u):
   try:
    r=requests.get(u,headers=SUJH,timeout=8);print("SUJAN STOCK TRY",u,r.status_code,flush=True)
    return suj_parse_stock(r.json())if r.status_code==200 else[]
   except Exception:return[]
  with ThreadPoolExecutor(max_workers=10)as ex:
   for out in ex.map(one,urls):
    if out:return out
  return[]
 return cached(f"suj_stock:{pid}",f,300,stale=True)
SUJ_PICK_FIELD="inventory_item_ids"  # Sujan docs: POST /orders {"product_id":12,"inventory_item_ids":[1045,1046]}
def suj_pick_field():return SUJ_PICK_FIELD  # fixed in code; any old saved setting is ignored
URL_RE=re.compile(r"(https?://[^\s<>'\"]+)")
def linkify(t):
 """Escape text, make links clickable (new tab). Clicking a link never selects/deselects the stock."""
 return URL_RE.sub(lambda m:f"<a href='{m.group(1)}' target=_blank rel='noopener noreferrer' class=plink onclick='event.stopPropagation()'>{m.group(1)}</a>",esc(t))
PICK_JS="""<script>
function pkN(){return document.querySelectorAll('.pick input[name=sel]:checked').length}
function pkT(){var n=pkN();document.querySelectorAll('.pick').forEach(function(e){e.classList.toggle('on',e.querySelector('input').checked)});document.getElementById('pkn').innerText=n;document.getElementById('pkt').innerText='\u20a6'+(n*PKP).toLocaleString();var b=document.getElementById('pkb');b.disabled=!n;b.innerText=n?'Checkout ('+n+')':'Select a log'}
function pkC(e,el){if(e.target.closest('a'))return;var i=el.querySelector('input');if(e.target!==i)i.checked=!i.checked;pkT()}
function pkAll(on){document.querySelectorAll('.pick').forEach(function(e){if(e.style.display!='none')e.querySelector('input').checked=!!on});pkT()}
function pkGo(f){var n=pkN();if(!n)return false;if(f.dataset.busy)return false;if(!confirm('Buy '+n+' for \u20a6'+(n*PKP).toLocaleString()+'?'))return false;f.dataset.busy=1;var b=document.getElementById('pkb');b.classList.add('busy');b.innerText='Processing...';return true}
document.addEventListener('DOMContentLoaded',pkT);
</script>"""
def pick_html(action,opts,price):
 """Stock picker: the next available log is already selected. Buyer can change it or add more; total updates. Login details only after payment."""
 h=f"<form method=post action='{action}' onsubmit='return pkGo(this)' data-own=1><h3>Choose your log</h3><p class=muted>⚡ Instant delivery • 🔐 Safe Checkout!.</p>"
 if len(opts)>3:h+="<input placeholder='Search stock...' oninput=\"var v=this.value.toLowerCase();document.querySelectorAll('.pick').forEach(e=>e.style.display=e.innerText.toLowerCase().includes(v)?'':'none')\"><div style='display:flex;gap:8px;margin:8px 0'><button type=button class='btn btn2' style='margin:0' onclick='pkAll(1)'>Select All</button><button type=button class='btn btn2' style='margin:0' onclick='pkAll(0)'>Clear</button></div>"
 for n,(i,t,x) in enumerate(opts):
  ex=f"<div class=pdet>{linkify(x)}</div>"if x else"<div class=pdet>No public preview for this log.</div>"
  first=n==0
  h+=f"<div class='card pick{' on'if first else''}' onclick='pkC(event,this)'><input type=checkbox name=sel value='{esc(i)}'{' checked'if first else''} onclick='event.stopPropagation();pkT()'><div class=pbody><div class=prow><b>{esc(t)}</b>{'<span class=pnext>Next available</span>'if first else'<span class=pav>Available</span>'}</div>{ex}</div></div>"
 h+=f"<div class=pbar><div class=row><span class=muted>Selected: <b id=pkn>1</b></span><b>Total: <span id=pkt class=price style='font-size:17px'>₦{int(price):,}</span></b></div><button class=btn id=pkb>Checkout (1)</button></div></form><script>var PKP={int(price)};</script>{PICK_JS}"
 return h
def qty_html(action,price,maxq=None):
 """Fallback when previews cannot be loaded: buyer picks a quantity, the next logs are delivered."""
 mx=max(1,min(int(maxq)if maxq else 20,50))
 return(f"<form method=post action='{action}' data-own=1 onsubmit=\"var n=+this.qty.value||1;if(this.dataset.busy)return false;if(!confirm('Buy '+n+' for ₦'+(n*{int(price)}).toLocaleString()+'?'))return false;this.dataset.busy=1;var b=this.querySelector('.btn');b.classList.add('busy');b.innerText='Processing...';return true\">"
  f"<h3>Quantity</h3><p class=muted>You get the next available log(s).</p><div class=qrow><button type=button class='btn btn2 qb' onclick=\"var i=this.form.qty;i.value=Math.max(1,(+i.value||1)-1);qT(this.form)\">−</button><input name=qty type=number min=1 max={mx} value=1 inputmode=numeric oninput='qT(this.form)'><button type=button class='btn btn2 qb' onclick=\"var i=this.form.qty;i.value=Math.min({mx},(+i.value||1)+1);qT(this.form)\">+</button></div>"
  f"<div class=row><span class=muted>Max {mx}</span><b>Total: <span class=price style='font-size:17px' data-qt>₦{int(price):,}</span></b></div><button class=btn>Buy Now</button></form>"
  f"<script>function qT(f){{var n=Math.max(1,Math.min({mx},+f.qty.value||1));f.querySelector('[data-qt]').innerText='₦'+(n*{int(price)}).toLocaleString()}}</script>")
def suj_extract(d):
 ks=("credentials","credential","accounts","account","logs","log","login_details","details","login","content")
 def walk(o,dep=0):
  if dep>5:return None
  if isinstance(o,dict):
   for k in ks:
    if o.get(k)not in(None,"",[],{}):return o[k]
   for k in("data","order","result","items","orders"):
    if isinstance(o.get(k),(dict,list)):
     r=walk(o[k],dep+1)
     if r is not None:return r
  if isinstance(o,list):
   rs=[walk(x,dep+1)for x in o];rs=[x for x in rs if x is not None]
   if rs:return rs if len(rs)>1 else rs[0]
  return None
 def txt(v):
  if isinstance(v,str):return v
  if isinstance(v,list):return"\n".join(txt(x)for x in v)
  if isinstance(v,dict):return"\n".join(f"{k}: {txt(x)}"for k,x in v.items())
  return str(v)
 v=walk(d);return txt(v).strip()if v is not None else""
def suj_buy(uid,pid,uname="",sel=None,exact=True,qty=1):
 """Buy API log(s). sel = exact Sujan stock ids the buyer picked (sent as inventory_item_ids). qty = quantity when no stock was picked. Returns (ok,message,details,product,order_id)."""
 sel=list(dict.fromkeys(str(x).strip()[:80]for x in(sel or[])if str(x).strip()))[:50]
 try:qty=max(1,min(int(qty or 1),50))
 except Exception:qty=1
 n=len(sel)if sel else qty
 if not SUJK:return False,"❌ Log not available.",None,None,None
 key=f"suj:{uid}"
 if key in LOCKS:return False,"⏳ Please wait, your last order is still processing.",None,None,None
 LOCKS.add(key)
 try:
  CACHE.pop("suj_bal",None);p=suj_get(pid)
  if not p:return False,"❌ Log not available.",None,None,None
  if p["stock"]==0:return False,"❌ Out of stock.",None,p,None
  if p["stock"]is not None and p["stock"]<n:return False,f"❌ Only {p['stock']} left. Select fewer.",None,p,None
  p=dict(p);p["unit"]=p["price"];p["qty"]=n;p["price"]=p["unit"]*n;p["cost"]=p["cost"]*n
  if n>1:p["title"]=f"{p['title']} x{n}"
  price=p["price"];rate=setting("SUJAN_RATE")or 1;sb=suj_balance()
  if sb is not None and sb<p["cost"]*rate:
   suj_low(sb)  # one-time low alert only (no message per order)
   return False,"Not available now, try again later",None,p,None
  if not debit(uid,price,"Log "+p["title"]):return False,"❌ Insufficient balance.",None,p,None
  oid=q("INSERT INTO log_stock(product_id,details,status,buyer_id,sold_price,sold_at,source,api_product_id,api_title,api_category,api_cost)VALUES(NULL,'','processing',%s,%s,to_char(NOW(),'YYYY-MM-DD HH24:MI:SS'),'sujan',%s,%s,%s,%s)RETURNING id",(uid,price,p["id"],p["title"],p["cat"],p["cost"]),1)[0]
  sid=super_id()
  try:
   body={"product_id":int(p["id"])if p["id"].isdigit()else p["id"]}
   if sel:body[SUJ_PICK_FIELD]=[int(x)if x.isdigit()else x for x in sel]  # the exact logs the buyer picked
   else:body["quantity"]=n
   r=requests.post(f"{SUJ}/orders",headers=SUJH,json=body,timeout=60)
   if sel and not exact and r.status_code in(400,404,409,422):  # bot "next stock": that one just sold -> any available one
    body.pop(SUJ_PICK_FIELD,None);body["quantity"]=n;r=requests.post(f"{SUJ}/orders",headers=SUJH,json=body,timeout=60)
   try:d=r.json()
   except:d={"raw":r.text[:3000]}
  except Exception as e:
   q("UPDATE log_stock SET status='api_check',api_response=%s WHERE id=%s",(repr(e),oid))
   if sid:send(sid,f"⚠️ SUJAN ORDER NOT CONFIRMED\nOrder ID: Pending (internal {oid})\n{p['cat']} | {p['title']}\nBuyer: @{uname} ({uid}) paid ₦{price:,}\nThe API did not answer. Check your Sujan order history, then deliver the log or refund the buyer.")
   return False,f"⏳ Your order is being confirmed. If it fails, admin will refund you. Order ID: Pending",None,p,None
  raw=json.dumps(d,ensure_ascii=False)[:20000];CACHE.pop("suj_products",None);CACHE.pop("suj_bal",None);CACHE.pop(f"suj_stock:{p['id']}",None)
  m=str(_pick(d,"message","error","error_code")or"")if isinstance(d,dict)else""
  bad=r.status_code>=400 or(isinstance(d,dict)and(d.get("success")is False or d.get("status")is False or str(d.get("status","")).lower()in("error","failed","fail")))
  det=""if bad else suj_extract(d)
  dd=d.get("data")if isinstance(d,dict)and isinstance(d.get("data"),dict)else{}
  ext=_pick(dd,"id","order_id","reference")or _pick(d,"order_id","id","reference")
  if not bad and not det and ext:  # credentials not in POST answer -> GET /orders/{id}
   for _ in range(3):
    try:
     c3,d3=suj_raw(f"/orders/{ext}")
     if c3==200:
      det=suj_extract(d3)
      if det:raw=json.dumps(d3,ensure_ascii=False)[:20000];break
    except Exception as e:print("SUJAN ORDER FETCH",repr(e),flush=True)
    time.sleep(2)
  if bad:
   q("UPDATE log_stock SET status='api_failed',api_response=%s WHERE id=%s",(raw,oid));refund(uid,price,"Refund: log order failed")
   low=any(w in m.lower()for w in("balance","insufficient","fund"))
   if sid:send(sid,f"❌ SUJAN ORDER FAILED (buyer refunded)\nOrder ID: {ext or 'none (internal '+str(oid)+')'}\n{p['cat']} | {p['title']}\nHTTP {r.status_code}: {m[:300]}")
   if low:CACHE.pop("suj_bal",None);suj_low(suj_balance())
   if sel and not low and r.status_code in(400,404,409,422):return False,"❌ That log was just bought by someone else. You were refunded. Open the log again to get the next one.",None,p,None
   return False,"Not available now, try again later",None,p,None
  if not det:det="Order placed ✅\n"+json.dumps(d.get("data",d)if isinstance(d,dict)else d,ensure_ascii=False,indent=1)[:3500]
  q("UPDATE log_stock SET status='sold',details=%s,api_response=%s,external_id=%s WHERE id=%s",(det,raw,str(ext or""),oid))
  if sid:send(sid,f"🔌 API LOG SALE\nOrder ID: {ext or oid}\n{p['cat']} | {p['title']}\nBuyer: @{uname} ({uid})\nSold: ₦{price:,} • Cost: ₦{p['cost']*(setting('SUJAN_RATE')or 1):,.0f}\nProfit: ₦{price-p['cost']*(setting('SUJAN_RATE')or 1):,.0f}")
  return True,"✅ Log Purchased",det,p,str(ext or oid)
 finally:LOCKS.discard(key)
def catcb(c):
 s="logcat:"+str(c)
 return s if len(s.encode())<=64 else"logch:"+hashlib.md5(str(c).lower().encode()).hexdigest()[:12]
API_KEYS=[("BOT_TOKEN",TOKEN,"Telegram bot"),("DATABASE_URL",DB,"Database"),("PAYSTACK_SECRET_KEY",PAY,"Wallet funding (Paystack)"),("FIVESIM_API_KEY",SIMK,"Numbers (5sim)"),("GLOBERBOOST_API_KEY",GLOBEK,"Boost (GloberBoost)"),("SUJAN_API_KEY",SUJK,"Sujan API logs"),("CLOUDINARY_URL",os.getenv("CLOUDINARY_URL")or os.getenv("CLOUDINARY_CLOUD_NAME"),"Photos & videos in support chat")]
def missing_keys():return[(n,w)for n,v,w in API_KEYS if not v]
def warn_missing(name):
 """Tell the super admin once (per restart) that an env var is missing. Never prints the key."""
 if"miss:"+name in LOW:return
 LOW.add("miss:"+name);print(f"WARNING: env {name} is MISSING",flush=True)
 try:
  sid=super_id()if DB else None
  if sid:send(sid,f"⚠️ {name} is missing.\nAdd it in Render → Environment. Until then customers see this service as not available.")
 except Exception:pass
def suj_test_print():
 time.sleep(5)
 for n,v,w in API_KEYS:print(f"API {n}: {'configured' if v else 'MISSING'} ({w})",flush=True)
 print(f"SUJAN BASE URL: {SUJ}",flush=True)
 for n,v,w in API_KEYS:
  if not v and n not in("BOT_TOKEN","DATABASE_URL"):warn_missing(n)
 if not SUJK:print("SUJAN TEST: SUJAN_API_KEY missing",flush=True);return
 for path in("/balance","/products"):
  c,d=suj_raw(path);print(f"SUJAN TEST {path} HTTP {c}",flush=True)
  if path=="/products":
   it=_list(d)
   if it and isinstance(it[0],dict):print("SUJAN /products first item keys:",list(it[0].keys())[:30],flush=True)
   try:print("SUJAN products parsed:",len(suj_products()),flush=True)
   except Exception as e:print("SUJAN parse error",repr(e),flush=True)
  if path=="/balance":
   try:CACHE.pop("suj_bal",None);print("SUJAN balance read:",suj_balance(),flush=True)
   except Exception as e:print("SUJAN balance error",repr(e),flush=True)
async def poll_num(ctx,oid,chat=None,mid=None):
 codes=[];last=0
 for _ in range(120):
  await asyncio.sleep(10);r=q("SELECT user_id,number_title,phone,price,status,external_id,created_at FROM number_orders WHERE id=%s",(oid,),1)
  if not r or r[4]in("cancelled","completed","expired"):return
  try:
   d=await asyncio.to_thread(lambda:requests.get(f"{SIM}/user/check/{r[5]}",headers=SH,timeout=15).json())
   for sms in d.get("sms")or[]:
    code,text=num_sms(sms)
    if code and code not in codes:codes.append(code)
    if await asyncio.to_thread(num_code_add,oid,code,text,r[0],r[1],r[2]):
     await ctx.bot.send_message(r[0],f"✅ Code Received\n\nOrder ID: {r[5]}\n{r[1]}\nNumber: {r[2]}\nCode: {code}\n⏳ Time Left: {left(r[6])}",reply_markup=M(nav("wallet")))
   if chat and mid and time.time()-last>=30:
    last=time.time()
    try:await ctx.bot.edit_message_text(chat_id=chat,message_id=mid,text=f"✅ Number Purchased\n\nOrder ID: {r[5]}\n{r[1]}\nNumber: {r[2]}\nPrice: ₦{r[3]:,}\nStatus: active\n⏳ Expires In: {left(r[6])}\nCode(s): {', '.join(codes)or'waiting'}",reply_markup=M(([[B("❌ Cancel Number",callback_data=f"cancel:{r[5]}")]] if not codes else [])+[[B("My Numbers 📞",callback_data="my_numbers")]]+nav("numbers:0")))
    except:pass
   if str(d.get("status","")).upper()in("CANCELED","CANCELLED","TIMEOUT","BANNED","FINISHED"):break
  except Exception as e:print("POLL NUM",repr(e),flush=True)
 r=q("SELECT user_id,number_title,phone,price,status,external_id,code FROM number_orders WHERE id=%s",(oid,),1)
 if not r or r[4]in("cancelled","completed","expired"):return
 codes=codes or([r[6]]if r[6]else[])
 try:await asyncio.to_thread(requests.get,f"{SIM}/user/{'finish'if codes else'cancel'}/{r[5]}",headers=SH,timeout=15)
 except:pass
 if codes:
  q("UPDATE number_orders SET status='completed' WHERE id=%s AND status='active'",(oid,))
  await ctx.bot.send_message(r[0],f"✅ Order Completed\n\nOrder ID: {r[5]}\n{r[1]}\nNumber: {r[2]}\nCode(s): {', '.join(codes)}\nStatus: completed\n⏳ Time Left: 00:00",reply_markup=M(nav("wallet")))
 else:
  if not q("UPDATE number_orders SET status='expired' WHERE id=%s AND status='active' RETURNING id",(oid,),1):return
  credit(r[0],r[3],"Number refund")
  await ctx.bot.send_message(r[0],f"❌ Order Expired\n\nOrder ID: {r[5]}\n{r[1]}\nNumber: {r[2]}\nStatus: expired\n⏳ Time Left: 00:00\n₦{r[3]:,} refunded.",reply_markup=M(nav("wallet")))
async def poll_boost(ctx,oid):
 for _ in range(180):
  await asyncio.sleep(60);r=q("SELECT user_id,title,status,external_id,price,COALESCE(refunded,FALSE)FROM boost_orders WHERE id=%s",(oid,),1)
  if not r or r[2]=="completed":return
  try:
   d=await asyncio.to_thread(globe,"status",order=r[3]);s=str(d.get("status","")).lower()if isinstance(d,dict)else""
   if s:q("UPDATE boost_orders SET status=%s WHERE id=%s",(s,oid))
   if s in("canceled","cancelled")and not r[5]:
    q("UPDATE boost_orders SET refunded=TRUE WHERE id=%s AND COALESCE(refunded,FALSE)=FALSE",(oid,));credit(r[0],r[4],"Boost canceled refund")
    await ctx.bot.send_message(r[0],f"🚀 Boost Canceled\nOrder ID: {r[3]}\n{r[1]}\nStatus: canceled\n₦{r[4]:,} refunded to wallet.");return
   if s in("completed","partial"):await ctx.bot.send_message(r[0],f"🚀 Boost Update\nOrder ID: {r[3]}\n{r[1]}\nStatus: {s}");return
  except Exception as e:print("POLL BOOST",repr(e),flush=True)
def verify(ref):
 """Check one Paystack payment. Credits the wallet ONCE (atomic status flip). Used by webhook, background checker and Check buttons."""
 try:
  r=q("SELECT user_id,amount,status FROM payments WHERE ref=%s",(ref,),1)
  if not r:return False
  if r[2]=="success":return True
  if not PAY:return False
  d=requests.get(f"https://api.paystack.co/transaction/verify/{quote(str(ref),safe='')}",headers={"Authorization":f"Bearer {PAY}"},timeout=15).json()
  if d.get("status")and isinstance(d.get("data"),dict)and d["data"].get("status")=="success":
   amt=int(d["data"].get("amount")or 0)//100
   done=q("UPDATE payments SET status='success',amount=%s WHERE ref=%s AND status<>'success' RETURNING user_id",(amt,ref),1)
   if not done:return True  # another check already credited it
   credit(r[0],amt,"Paystack funding")
   notify_user(r[0],"💰 Wallet funded",f"💰 Wallet funded\nAmount: +₦{amt:,}\nNew balance: ₦{bal(r[0])[0]:,}\n{fmt_ts(time.time())}","/wallet")
   ref_bonus(r[0])
   return True
 except Exception as e:print("PAY",repr(e),flush=True)
 return False
def payout_loop():
 while 1:
  time.sleep(60)
  try:
   sid=super_id()
   if not sid:continue
   for pid,owner,role,details,sale,pct,amt in q("SELECT id,owner_id,role,order_details,sale_price,percent,amount FROM payouts WHERE status='countdown'AND due_at<=%s",(now(),)):
    v=q("SELECT full_name,whatsapp_number,calling_number,bank_name,account_number,account_name,username FROM vendors WHERE user_id=%s",(owner,),1)
    bank=f"Name: {v[0]}\nWhatsApp: {v[1]}\nCalling: {v[2]}\nBank: {v[3]}\nAccount Number: {v[4]}\nAccount Name: {v[5]}\nUsername: @{v[6]}"if v else"No bank details saved"
    q("UPDATE payouts SET status='ready_to_pay',bank_details=%s WHERE id=%s",(bank,pid))
    E=html.escape;acc=f"\n\nTap to copy account number: <code>{E(v[4])}</code>"if v and v[4]else""
    send(sid,f"⏰ Vendor 24hrs Finished • ✅ Payout Ready\nPayout ID: {pid}\n{E(details)}\nSale: ₦{sale:,}\nVendor earning ({pct}%): ₦{amt:,}\n\n{E(bank)}{acc}",{"inline_keyboard":[[{"text":"Mark as Paid ✅","callback_data":f"paid:{pid}"}]]},"HTML")
    send(owner,f"⏰ 24hrs Finished\nPayout ID: {pid}\nYour earning: ₦{amt:,}\nBank details sent to admin.")
    notify_user(owner,"💸 Payout ready",f"💸 Payout {pid} is ready: ₦{amt:,}. Admin will pay you.","/dashboard/sales",tg=False)
  except Exception as e:print("PAYOUT",repr(e),flush=True)
def low_loop():
 while 1:
  time.sleep(3600)
  try:
   sid=super_id()
   if not sid:continue
   r=requests.get(f"{SIM}/user/profile",headers=SH,timeout=15)if SIMK else None
   if r is not None and r.status_code==200:
    b=float(r.json().get("balance",0))
    if b<.5 and"sim"not in LOW:LOW.add("sim");send(sid,f"⚠️ Low 5sim balance: ${b:.2f}")
    elif b>=.5:LOW.discard("sim")
   d=globe("balance")if GLOBEK else None
   if isinstance(d,dict)and"balance"in d:
    b=float(d.get("balance",0))
    if b<.5 and"globe"not in LOW:LOW.add("globe");send(sid,f"⚠️ Low GloberBoost balance: ${b:.2f}")
    elif b>=.5:LOW.discard("globe")
   CACHE.pop("suj_bal",None);sb=suj_balance();ps=suj_products()
   suj_low(sb)
  except Exception as e:print("LOW",repr(e),flush=True)
async def start(up,ctx):
 ctx.user_data.clear();u=up.effective_user;a0=ctx.args[0]if ctx.args else""
 isnew=not q("SELECT 1 FROM users WHERE user_id=%s",(u.id,),1)
 ref=int(a0)if isnew and re.fullmatch(r"-?\d{1,19}",a0)and int(a0)!=u.id and q("SELECT 1 FROM users WHERE user_id=%s",(int(a0),),1)else None  # no self-referral, new users only
 ensure(u,ref)
 if flags(u.id)[0]:await up.message.reply_text("🚫 You have been banned.");return
 if maint_on()and not is_super(u):await up.message.reply_text(maint_text());return
 if a0=="weblogin":
  try:await up.message.reply_text("🌐 Website Login\n\nTap the button below to log in to the website with this Telegram account. Same wallet, same orders.\nThe link works once and expires in 10 minutes.",reply_markup=M([[B("🌐 Open Website",url=web_code(u.id))]]))
  except Exception as e:print("WEB LOGIN START",repr(e),flush=True)
 await show_home(up.message,u)
 if isnew:bg(ann_send_one,u.id)
async def show_countries(m,ctx,page=0,search=""):
 cs=await asyncio.to_thread(countries)
 if search:cs=[c for c in cs if search.lower()in label(c).lower()or search.lower()in c or(search.lower()=="uk"and c=="england")]
 ctx.user_data["countries"]=cs;per=20;total=max(1,math.ceil(len(cs)/per));page=max(0,min(page,total-1));chunk=cs[page*per:(page+1)*per]
 kb=[[B(label(c),callback_data=f"country:{page*per+j+i}")for i,c in enumerate(chunk[j:j+2])]for j in range(0,len(chunk),2)]
 kb.append([B("Search 🔍",callback_data="search_country")]);kb+=nav(None,page,total,"numbers")
 t=f"📞 Choose Country 🌍\nPage {page+1}/{total}"
 try:await m.edit_message_text(t,reply_markup=M(kb))
 except:await m.reply_text(t,reply_markup=M(kb))
async def show_products(m,ctx,country,page=0,search=""):
 ps=await asyncio.to_thread(products,country)
 if search:ps=[p for p in ps if search.lower()in label(p).lower()or search.lower()in p]
 ctx.user_data.update(products=ps,country=country);per=20;total=max(1,math.ceil(len(ps)/per));page=max(0,min(page,total-1));chunk=ps[page*per:(page+1)*per]
 kb=[[B(label(p),callback_data=f"product:{page*per+j+i}")for i,p in enumerate(chunk[j:j+2])]for j in range(0,len(chunk),2)]
 kb.append([B("Search 🔍",callback_data="search_product")]);kb+=nav("numbers:0",page,total,"products")
 t=f"📞 {label(country)}\nChoose Platform:\nPage {page+1}/{total}"
 try:await m.edit_message_text(t,reply_markup=M(kb))
 except:await m.reply_text(t,reply_markup=M(kb))
async def show_opts(m,ctx,uid,country,product):
 try:await m.edit_message_text(f"⏳ Loading {label(country)} {label(product)} prices...",reply_markup=M(nav("numbers:0")))
 except:pass
 opts,ops=await asyncio.to_thread(num_opts,country,product)
 if not opts:
  t=f"❌ {label(country)} {label(product)} not available right now."
  try:await m.edit_message_text(t,reply_markup=M(nav("numbers:0")))
  except:await m.reply_text(t,reply_markup=M(nav("numbers:0")))
  return
 ctx.user_data["ops"]=ops;kb=[[B(f"{s.title()} - ₦{p:,}",callback_data=f"buynum:{country}:{product}:{i}:{p}")]for i,(s,p)in enumerate(opts)]
 kb.append([B("Add Funds 💰",callback_data="add_funds")]);kb+=nav("numbers:0")
 t=f"📞 {label(country)} {label(product)} Number\n\nBalance: ₦{bal(uid)[0]:,}\nChoose server:"
 try:await m.edit_message_text(t,reply_markup=M(kb))
 except:await m.reply_text(t,reply_markup=M(kb))
def vendor_delete(vid,where,params):
 # vendor delete: removes products + UNSOLD backend only; sold logs stay in buyers' My Logs
 ids=[r[0]for r in q(f"SELECT id FROM log_products WHERE vendor_id=%s AND {where}",(vid,)+tuple(params))or[]]
 for pid in ids:
  q("UPDATE log_stock s SET api_title=COALESCE(s.api_title,p.title),api_category=COALESCE(s.api_category,p.category),sold_price=COALESCE(s.sold_price,p.price),product_id=NULL FROM log_products p WHERE p.id=%s AND s.product_id=p.id AND s.status NOT IN('available','paused')",(pid,))
  q("DELETE FROM log_stock WHERE product_id=%s AND status IN('available','paused')",(pid,));q("DELETE FROM log_products WHERE id=%s AND vendor_id=%s",(pid,vid))
 return len(ids)
async def admin_home(qq):
 miss=missing_keys();warn=("\n\n"+"\n".join(f"⚠️ {n} missing ({w}). Add it in Render → Environment."for n,w in miss))if miss else""
 await qq.edit_message_text("Admin Dashboard 👑"+warn,reply_markup=M([
 [B("Manage Users 👥",callback_data="m_users:0")],
 [B("Manage Vendors 🏪",callback_data="m_vendors:0"),B("Pending Payouts 💸",callback_data="payouts:0")],
 [B("Bulk Price 📝",callback_data="a_bulk_price"),B("Bulk Balance 💰",callback_data="a_bulk_bal")],
 [B("Set Rates 💲",callback_data="a_rates"),B("Stats 📊",callback_data="a_stats")],
 [B("Sales History 🧾",callback_data="a_sales"),B("Manage Categories 🗂️",callback_data="a_cats")],
 [B("My Logs 📋",callback_data="vendor"),B("Broadcast 📢",callback_data="a_broadcast")]]+nav(None)))
async def manage_list(qq,ctx,kind,page):
 if kind=="users":rows=q("SELECT user_id,username,balance FROM users ORDER BY user_id DESC");items=[(r[0],f"@{r[1]} ({r[0]}) ₦{r[2]or 0:,}")for r in rows];title,detail="👥 Manage Users","m_user"
 else:rows=q("SELECT user_id,username,status FROM vendors WHERE COALESCE(role,'vendor')='vendor'ORDER BY user_id DESC");items=[(r[0],f"@{r[1]} ({r[0]}) {r[2]}")for r in rows];title,detail="🏪 Manage Vendors","m_vendor"
 search=ctx.user_data.get(kind+"_search","")
 if search:items=[x for x in items if search.lower()in x[1].lower()]
 per=10;total=max(1,math.ceil(len(items)/per));page=max(0,min(page,total-1))
 kb=[[B(t[:45],callback_data=f"{detail}:{uid}")]for uid,t in items[page*per:(page+1)*per]]
 kb.append([B("Search 🔍",callback_data="search_"+kind[:-1])]);kb+=nav("admin",page,total,"m_"+kind)
 await qq.edit_message_text(f"{title}\nPage {page+1}/{total}",reply_markup=M(kb))
async def boost_list(qq,ctx,platform,page):
 sv=ctx.user_data.get("bsvcs_all")or[];ctx.user_data.update(bplatform=platform,bsvcs=sv);per=10;total=max(1,math.ceil(len(sv)/per));page=max(0,min(page,total-1))
 if not sv:await qq.edit_message_text("❌ No services available.",reply_markup=M(nav("boost")));return
 kb=[[B(f"{s['name'][:38]} - ₦{bprice(s['rate'],1000):,}/1k",callback_data=f"bsvc:{page*per+i}")]for i,s in enumerate(sv[page*per:(page+1)*per])]
 kb.append([B("Search 🔍",callback_data="search_boost")]);kb+=nav("boost",page,total,"bsvcs")
 await qq.edit_message_text(f"Boost Accounts 🚀\n{platform}\nChoose Service:\nPage {page+1}/{total}",reply_markup=M(kb))
async def cb(up,ctx):
 qq=up.callback_query;u=qq.from_user;d=qq.data
 banned,restricted=flags(u.id)if u.id in UCACHE else(False,False)
 if banned and not is_super(u):await ans(qq,"🚫 Banned",True);return
 if restricted and d.startswith(("buynum:","confirmbuy:","sconfirm:","bconfirm","v_apply")):await ans(qq,f"🚫 Restricted. Time left: {restrict_left(u.id)}",True);return
 if maint_on()and not is_super(u):
  await ans(qq,maint_text()[:190],True)
  try:await qq.edit_message_text(maint_text())
  except Exception:pass
  return
 await ans(qq);ensure(u)
 if d in("home","admin","vendor","wallet","boost")or d.startswith(("logs:","numbers:","m_users:","m_vendors:")):ctx.user_data.pop("await",None)
 if d=="home":await show_home(qq,u)
 elif d=="profile":b,s=bal(u.id);await qq.edit_message_text(f"Profile 👤\n\nUSER ID: {u.id}\nUsername: @{u.username}\nTOTAL SPENT: ₦{s:,}\nTOTAL BALANCE: ₦{b:,}",reply_markup=M(nav(None)))
 elif d=="refer":
  c,earn,rows=await asyncio.to_thread(ref_stats,u.id);bl=f"{BOTLINK}?start={u.id}";wl=f"{SITE}/?ref={u.id}"
  lst="\n".join(f"• @{un or rid} — {'✅ ₦100 earned' if pd else '⏳ waiting first funding'}"for rid,un,pd in rows[:10])
  lst=("Your referrals:\n"+lst)if lst else"No referrals yet."
  sh="https://t.me/share/url?url="
  await qq.edit_message_text(f"Refer & Earn 🎁\n\nEarn ₦100 when someone you invite funds their wallet for the first time.\n\n🤖 Telegram link:\n{bl}\n\n🌐 Website link:\n{wl}\n\nTotal referred: {c}\nTotal referral earning: ₦{earn:,}\n\n{lst}",reply_markup=M([[B("📤 Share Telegram link",url=sh+quote(bl,safe="")+"&text="+quote("Join DLEO PLUG – logs, numbers and boost 🚀",safe=""))],[B("📤 Share Website link",url=sh+quote(wl,safe="")+"&text="+quote("Join DLEO PLUG 🚀",safe=""))]]+nav(None)),disable_web_page_preview=True)
 elif d.startswith("paid:"):
  if not is_super(u):await qq.message.reply_text("Only super admin");return
  pid=int(d.split(":")[1]);r=q("SELECT owner_id,amount,status FROM payouts WHERE id=%s",(pid,),1)
  if not r or r[2]in("paid","rejected"):await qq.message.reply_text("Already paid"if r and r[2]=="paid"else"This payout was rejected");return
  q("UPDATE payouts SET status='paid'WHERE id=%s",(pid,));await qq.edit_message_text(f"✅ Payout Paid\nPayout ID: {pid}\nAmount: ₦{r[1]:,}");send(r[0],f"✅ Payment Done\nPayout ID: {pid}\nAmount: ₦{r[1]:,}")
 elif d.startswith("payouts:"):
    if not is_super(u):
        await qq.message.reply_text("Only super admin")
        return
    page = int(d.split(":")[1])
    rows = q("SELECT p.id,p.owner_id,p.role,p.sale_price,p.percent,p.amount,p.status,p.due_at,p.order_details,p.created_at,v.full_name,COALESCE(v.username,uu.username),v.bank_name,v.account_number,v.account_name FROM payouts p LEFT JOIN vendors v ON v.user_id=p.owner_id LEFT JOIN users uu ON uu.user_id=p.owner_id WHERE p.status NOT IN('paid','rejected') ORDER BY p.due_at ASC,p.id")
    per = 5
    total = max(1, math.ceil(len(rows) / per))
    page = max(0, min(page, total - 1))
    chunk = rows[page * per:(page + 1) * per]
    E = html.escape
    lines = [f"<b>Payout {a}</b> • {E(tleft_txt(due)) if st != 'awaiting_bank' else 'Waiting for bank details'}\nVendor: {E(fn or '-')} (@{E(un or '-')})\nProduct: {E(pay_product(det))}\nSale: ₦{s:,} • Vendor {p}%: ₦{amt:,}\nDate: {E(str(cr or '')[:16].replace('T', ' '))} UTC\nBank: {E(bn or '-')}\nAccount Number: <code>{E(an or '-')}</code>\nAccount Name: {E(anm or '-')}" for a, o, r, s, p, amt, st, due, det, cr, fn, un, bn, an, anm in chunk]
    kb = [[B(f"Mark Payout {x[0]} Paid ✅", callback_data=f"paid:{x[0]}")] for x in chunk if x[6] == "ready_to_pay" or (x[6] == "countdown" and due_ms(x[7]) <= time.time() * 1000)]
    kb += [[B("🔄 Refresh countdown", callback_data=f"payouts:{page}")]]
    kb += nav("admin", page, total, "payouts")
    try:await qq.edit_message_text("Pending Payouts 💸\nTap an account number to copy it.\n\n" + "\n\n".join(lines or ["No pending payout."]), reply_markup=M(kb), parse_mode="HTML")
    except Exception as e:
        if "not modified" not in str(e).lower():raise
 elif d=="wallet":b,s=bal(u.id);await qq.edit_message_text(f"Wallet💰\n\nUSER ID: {u.id}\nTOTAL SPENT: ₦{s:,}\nTOTAL BALANCE: ₦{b:,}",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")],[B("My Numbers 📞",callback_data="my_numbers"),B("My Boost 🚀",callback_data="my_boosts")],[B("My Logs 🪵",callback_data="my_logs:0"),B("Transaction History 🧾",callback_data="txh:0")]]+nav(None)))
 elif d.startswith("my_logs:"):
  page=int(d.split(":")[1]);rows=q("SELECT COALESCE(NULLIF(s.external_id,''),s.id::text),COALESCE(p.category,s.api_category),COALESCE(p.title,s.api_title),COALESCE(s.sold_price,p.price),s.sold_at,s.details FROM log_stock s LEFT JOIN log_products p ON p.id=s.product_id WHERE s.buyer_id=%s AND s.status='sold' ORDER BY s.id DESC",(u.id,))
  per=5;total=max(1,math.ceil(len(rows)/per));page=max(0,min(page,total-1));chunk=rows[page*per:(page+1)*per]
  txt="🪵 Logs History\n\n"+("\n\n".join([f"Order ID: {sid}\n{c or '-'} | {ti or 'Deleted log'}\nPrice: ₦{pr or 0:,}\nDate: {(at or 'Not recorded')[:16].replace('T',' ')}\nDetails: {det}"for sid,c,ti,pr,at,det in chunk])or"No logs purchased yet.")
  await qq.edit_message_text(txt,reply_markup=M(nav("wallet",page,total,"my_logs")))
 elif d.startswith("viewlog:"):
  sid=int(d.split(":")[1]);r=q("SELECT COALESCE(p.category,s.api_category),COALESCE(p.title,s.api_title),COALESCE(s.sold_price,p.price),s.sold_at,s.details,COALESCE(NULLIF(s.external_id,''),s.id::text)FROM log_stock s LEFT JOIN log_products p ON p.id=s.product_id WHERE s.id=%s AND s.buyer_id=%s AND s.status='sold'",(sid,u.id),1)
  if not r:await qq.edit_message_text("❌ Log not found.",reply_markup=M(nav("my_logs:0")));return
  await qq.edit_message_text(f"🪵 Log Purchased\n\nOrder ID: {r[5]}\n{r[0] or '-'} | {r[1] or 'Deleted log'}\nPrice: ₦{r[2] or 0:,}\nDate: {(r[3] or 'Not recorded')[:16].replace('T',' ')}\n\nDetails:\n{r[4]}",reply_markup=M(nav("my_logs:0")))
 elif d.startswith(("txh:","funding_history:")):
  page=int(d.split(":")[1]or 0);rows=await asyncio.to_thread(tx_history,u.id,200)
  per=6;total=max(1,math.ceil(len(rows)/per));page=max(0,min(page,total-1));chunk=rows[page*per:(page+1)*per]
  txt="🧾 Transaction History\n\n"+("\n\n".join(f"{x['icon']} {x['title']}\n{x['date']} • {x['amt_txt']} • {x['status']}"for x in chunk)or"No transactions yet.")
  kb=[[B(f"{x['icon']} Open: {x['title'][:30]}",callback_data=x["cb"])]for x in chunk if x.get("cb")]
  try:await qq.edit_message_text(txt[:4000],reply_markup=M(kb+nav("wallet",page,total,"txh")))
  except Exception as e:
   if"not modified"not in str(e).lower():raise
 elif d.startswith(("txn:","txb:")):
  E=html.escape;i=int(d.split(":")[1])
  if d.startswith("txn:"):
   r=q("SELECT number_title,phone,price,status,code,external_id FROM number_orders WHERE id=%s AND user_id=%s",(i,u.id),1)
   t=f"📞 <b>{E(r[0])}</b>\n\nNumber: <code>{E(r[1] or '')}</code>\nOTP: <code>{E(r[4] or 'waiting')}</code>\nPrice: ₦{r[2]:,}\nStatus: {E(NUM_ST.get(r[3],str(r[3])))}\n\nTap the number or OTP to copy."if r else"❌ Not found."
  else:
   r=q("SELECT title,link,qty,price,status FROM boost_orders WHERE id=%s AND user_id=%s",(i,u.id),1)
   t=f"🚀 <b>{E(r[0])}</b>\n\nLink: <code>{E(r[1] or '')}</code>\nQuantity: {r[2]:,}\nPrice: ₦{r[3]:,}\nStatus: {E(str(r[4]).title())}\n\nTap the link to copy."if r else"❌ Not found."
  await qq.edit_message_text(t,reply_markup=M(nav("txh:0")),parse_mode="HTML",disable_web_page_preview=True)
 elif d.startswith("payv:"):
  ref=d.split(":",1)[1];r=q("SELECT amount,status FROM payments WHERE ref=%s AND user_id=%s",(ref,u.id),1)
  if not r:await qq.edit_message_text("❌ Not found.",reply_markup=M(nav("txh:0")));return
  await qq.edit_message_text(f"💰 Wallet funding ₦{r[0] or 0:,}\nStatus: {PAY_ST.get(r[1],r[1])}",reply_markup=M(([[B("✅ Check Payment",callback_data=f"checkpay:{ref}")],[B("❌ Cancel",callback_data=f"cancelpay:{ref}")]]if r[1]=="pending"else[])+nav("txh:0")))
 elif d.startswith("cancelpay:"):
  ref=d.split(":",1)[1];r=q("SELECT amount,status FROM payments WHERE ref=%s AND user_id=%s",(ref,u.id),1)
  if not r:await qq.edit_message_text("❌ Not found.",reply_markup=M(nav("wallet")));return
  if await asyncio.to_thread(verify,ref):await qq.edit_message_text(f"✅ Payment was received, so it was not canceled.\nBalance: ₦{bal(u.id)[0]:,}",reply_markup=M(nav("wallet")));return
  q("UPDATE payments SET status='cancelled' WHERE ref=%s AND user_id=%s AND status='pending'",(ref,u.id))
  await qq.edit_message_text(f"❌ Canceled\nFunding request of ₦{r[0] or 0:,} canceled. You were not charged.",reply_markup=M(nav("wallet")))
 elif d=="add_funds":ctx.user_data["await"]="fund";await qq.edit_message_text("💰 Send amount to fund. Minimum ₦100.",reply_markup=M(nav("wallet")))
 elif d.startswith("checkpay:"):
  if await asyncio.to_thread(verify,d.split(":",1)[1]):await qq.edit_message_text(f"✅ Payment confirmed.\nBalance: ₦{bal(u.id)[0]:,}",reply_markup=M(nav("wallet")))
  else:await qq.edit_message_text("⏳ Payment not received yet.\nTransfer the exact amount, then check again.",reply_markup=M([[B("Check Payment ✅",callback_data=d)],[B("❌ Cancel",callback_data="cancelpay:"+d.split(":",1)[1])]]+nav("wallet")))
 elif d.startswith("numbers:"):await show_countries(qq,ctx,int(d.split(":")[1]))
 elif d=="search_country":ctx.user_data["await"]="search_country";await qq.edit_message_text("Search 🔍\nSend country name:",reply_markup=M(nav("numbers:0")))
 elif d.startswith("country:"):
  cs=ctx.user_data.get("countries")or await asyncio.to_thread(countries);await show_products(qq,ctx,cs[int(d.split(":")[1])],0)
 elif d.startswith("products:"):await show_products(qq,ctx,ctx.user_data.get("country","usa"),int(d.split(":")[1]))
 elif d=="search_product":ctx.user_data["await"]="search_product";await qq.edit_message_text("Search 🔍\nSend platform name:",reply_markup=M(nav("numbers:0")))
 elif d.startswith("product:"):await show_opts(qq,ctx,u.id,ctx.user_data.get("country","usa"),ctx.user_data["products"][int(d.split(":")[1])])
 elif d.startswith("buynum:"):
  _,country,product,idx,price=d.split(":");idx,price=int(idx),int(price);key=f"num:{u.id}"
  if key in LOCKS:await qq.message.reply_text("Please wait");return
  if bal(u.id)[0]<price:await qq.edit_message_text(f"❌ Insufficient balance.\nPrice: ₦{price:,}\nBalance: ₦{bal(u.id)[0]:,}",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")]]+nav("numbers:0")));return
  if not SIMK:warn_missing("FIVESIM_API_KEY");await qq.edit_message_text("❌ Numbers are not available right now. Please try again later.",reply_markup=M(nav("numbers:0")));return
  LOCKS.add(key)
  try:
   await qq.edit_message_text("⏳ Buying number...",reply_markup=M(nav("numbers:0")))
   ops=ctx.user_data.get("ops")or[];op=ops[idx]if idx<len(ops)else"any"
   if not ops:
    allops=await asyncio.to_thread(prices,country,product);op=allops[min(idx,len(allops)-1)][1]if allops else"any"
   def buy():
    try:
     r=requests.get(f"{SIM}/user/buy/activation/{country}/{op}/{product}",headers=SH,timeout=20);print("BUY NUM",r.status_code,r.text[:200],flush=True)
     try:return r.status_code,(r.json()if r.text else{})
     except Exception:return r.status_code,{}
    except Exception as e:print("BUY NUM",repr(e),flush=True);return 0,{}
   code,res=await asyncio.to_thread(buy)
   if not isinstance(res,dict):res={}
   if code!=200 or not res.get("phone"):await qq.edit_message_text("❌ Number unavailable. Try another server.",reply_markup=M(nav("numbers:0")));return
   sid=str(res["id"])
   if not debit(u.id,price,f"{country} {product}"):
    try:await asyncio.to_thread(requests.get,f"{SIM}/user/cancel/{sid}",headers=SH,timeout=15)
    except Exception:pass
    await qq.edit_message_text("❌ Insufficient balance.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")]]+nav("numbers:0")));return
   created=now()
   oid=q("INSERT INTO number_orders(user_id,number_title,phone,price,status,external_id,created_at)VALUES(%s,%s,%s,%s,'active',%s,%s)RETURNING id",(u.id,f"{label(country)} {label(product)}",res["phone"],price,sid,created),1)[0]
   await qq.edit_message_text(f"✅ Number Purchased\n\nOrder ID: {sid}\n{label(country)} {label(product)}\nNumber: {res['phone']}\nPrice: ₦{price:,}\nStatus: active\n⏳ Expires In: {left(created)}\nCode(s): waiting",reply_markup=M([[B("❌ Cancel Number",callback_data=f"cancel:{sid}")],[B("My Numbers 📞",callback_data="my_numbers")]]+nav("numbers:0")))
   asyncio.create_task(poll_num(ctx,oid,qq.message.chat.id,qq.message.message_id));await notify(ctx,f"📞 NUMBER SALE\nOrder ID: {sid}\n{country} {product} ₦{price:,} Buyer {u.id}")
  finally:LOCKS.discard(key)
 elif d.startswith("cancel:"):
  sid=d.split(":",1)[1];row=q("SELECT price,status,code FROM number_orders WHERE external_id=%s AND user_id=%s",(sid,u.id),1)
  if not row or row[1]!="active" or row[2]:await qq.edit_message_text("❌ This number can no longer be cancelled.",reply_markup=M(nav("numbers:0")));return
  try:r=await asyncio.to_thread(requests.get,f"{SIM}/user/cancel/{sid}",headers=SH,timeout=20);okc=r.status_code==200
  except Exception as e:print("CANCEL NUM",repr(e),flush=True);okc=False
  if not okc:await qq.edit_message_text("❌ Could not cancel this number. Please try again shortly.",reply_markup=M([[B("❌ Cancel Number",callback_data=f"cancel:{sid}")]]+nav("numbers:0")));return
  if q("UPDATE number_orders SET status='cancelled' WHERE external_id=%s AND user_id=%s AND status='active' RETURNING id",(sid,u.id),1):credit(u.id,row[0],"Refund cancelled number")
  await qq.edit_message_text(f"✅ Number Cancelled\n\nOrder ID: {sid}\nRefund: ₦{row[0]:,}\nThe money has been returned to your wallet.",reply_markup=M(nav("numbers:0")))
 elif d=="my_numbers":
  rows=q("SELECT external_id,number_title,phone,price,status,code,created_at FROM number_orders WHERE user_id=%s ORDER BY id DESC LIMIT 15",(u.id,))
  lines=[f"Order ID: {a}\n{b} {c} ₦{p:,}\nStatus: {s}\n⏳ Time Left: {left(t)if s=='active'else'00:00'}\nCode(s): {code or'waiting'}"for a,b,c,p,s,code,t in rows]
  await qq.edit_message_text("📞 My Numbers\n\n"+"\n\n".join(lines or["No numbers yet."]),reply_markup=M(nav("wallet")))
 elif d=="boost":
  kb=[[B(p,callback_data=f"boostplat:{p}")for p in PLAT[i:i+2]]for i in range(0,len(PLAT),2)]
  await qq.edit_message_text("Boost Accounts 🚀\nChoose Platform:",reply_markup=M(kb+nav(None)))
 elif d.startswith("boostplat:"):
  p=d.split(":",1)[1];ctx.user_data["bsvcs_all"]=[s for s in await asyncio.to_thread(services)if plat_of(s)==p];await boost_list(qq,ctx,p,0)
 elif d.startswith("bsvcs:"):await boost_list(qq,ctx,ctx.user_data.get("bplatform",""),int(d.split(":")[1]))
 elif d=="search_boost":ctx.user_data["await"]="search_boost";await qq.edit_message_text("Search 🔍\nSend service name:",reply_markup=M(nav("boost")))
 elif d.startswith("bsvc:"):
  s=ctx.user_data["bsvcs"][int(d.split(":")[1])];ctx.user_data.update(bsvc=s);ctx.user_data["await"]="bqty"
  await qq.edit_message_text(f"🚀 {s['name']}\nPrice per 1,000: ₦{bprice(s['rate'],1000):,}\nMin: {s['min']:,} Max: {s['max']:,}\nSend quantity:",reply_markup=M(nav("boost")))
 elif d=="bconfirm":
  s,qty,link=ctx.user_data["bsvc"],ctx.user_data["bqty"],ctx.user_data["blink"];price=bprice(s["rate"],qty);key=f"boost:{u.id}"
  if bal(u.id)[0]<price:await qq.edit_message_text("❌ Insufficient balance.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")]]+nav("boost")));return
  if key in LOCKS:await qq.message.reply_text("Please wait");return
  LOCKS.add(key)
  try:
   if not GLOBEK:warn_missing("GLOBERBOOST_API_KEY");await qq.edit_message_text("❌ Boost is not available right now. Please try again later.",reply_markup=M(nav("boost")));return
   if not debit(u.id,price,"Boost "+s["name"]):await qq.edit_message_text("❌ Insufficient balance.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")]]+nav("boost")));return
   await qq.edit_message_text("⏳ Placing boost order...")
   res=await asyncio.to_thread(globe,"add",service=s["id"],link=link,quantity=qty)
   if not isinstance(res,dict)or"order"not in res:
    refund(u.id,price,"Refund: boost failed");print("BOOST FAILED",str(res)[:300],flush=True)
    await qq.edit_message_text(f"❌ Boost order could not be placed. Please try again later.\n₦{price:,} refunded to your wallet.",reply_markup=M(nav("boost")));return
   sid=str(res["order"])
   oid=q("INSERT INTO boost_orders(user_id,title,link,price,qty,external_id,created_at)VALUES(%s,%s,%s,%s,%s,%s,%s)RETURNING id",(u.id,s["name"],link,price,qty,sid,now()),1)[0]
   await qq.edit_message_text(f"✅ Boost Order Placed\n\nOrder ID: {sid}\n{s['name']}\n{link}\nQuantity: {qty:,}\nPrice: ₦{price:,}\nStatus: pending",reply_markup=M([[B("My Boost 🚀",callback_data="my_boosts")]]+nav("boost")))
   asyncio.create_task(poll_boost(ctx,oid));await notify(ctx,f"🚀 BOOST SALE\nOrder ID: {sid}\n{s['name']} x{qty} ₦{price:,} Buyer {u.id}")
  finally:LOCKS.discard(key)
 elif d=="my_boosts":
  rows=q("SELECT external_id,title,qty,price,status FROM boost_orders WHERE user_id=%s ORDER BY id DESC LIMIT 15",(u.id,))
  await qq.edit_message_text("My Boost 🚀\n\n"+"\n\n".join([f"Order ID: {a}\n{b[:40]} x{c:,} ₦{p:,}\nStatus: {s}"for a,b,c,p,s in rows]or["No boost orders yet."]),reply_markup=M(nav("wallet")))
 elif d.startswith("logs"):
   page=int(d.split(":")[1])if":"in d else 0
   rows=q("SELECT p.id,p.category,p.title,p.price,COUNT(s.id)FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available'AND s.details IS NOT NULL AND s.details<>'' AND s.details<>'None' LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category WHERE p.vendor_id IS NOT NULL AND COALESCE(p.status,'active')='active'AND COALESCE(cs.status,'active')='active'GROUP BY p.id ORDER BY p.id DESC")
   rows=[r for r in rows if r[4]>0];search=ctx.user_data.get("log_search","")
   api=[x for x in await asyncio.to_thread(suj_list)if x["stock"]!=0]
   if search:
    items=[(f"buylog:{pid}",t,p,n)for pid,c,t,p,n in rows if search.lower()in(str(c)+" "+str(t)).lower()]
    items+=[(f"sbuylog:{x['id']}",x["title"],x["price"],sstock(x))for x in api if search.lower()in(x["cat"]+" "+x["title"]).lower()]
    per=10;total=max(1,math.ceil(len(items)/per));page=max(0,min(page,total-1))
    kb=[[B(f"{t[:30]} - ₦{p:,} ({n})",callback_data=cbd)]for cbd,t,p,n in items[page*per:(page+1)*per]]
    kb.append([B("Clear Search ❌",callback_data="clear_log_search")]);kb+=nav(None,page,total,"logs")
    await qq.edit_message_text(f"Buy Logs🪵\nSearch: {search}\nPage {page+1}/{total}",reply_markup=M(kb));return
   cats={};names={}
   for pid,c,t,p,n in rows:k=str(c).lower();names.setdefault(k,c);cats[k]=cats.get(k,0)+n
   for x in api:k=x["cat"].lower();names.setdefault(k,x["cat"]);cats[k]=cats.get(k,0)+(x["stock"]or 1)
   kb=[[B(f"{names[k]} ({n})",callback_data=catcb(names[k]))]for k,n in cats.items()]
   kb.append([B("Search 🔍",callback_data="search_log")]);kb+=nav(None)
   await qq.edit_message_text("Buy Logs🪵\nSelect category:",reply_markup=M(kb))
 elif d=="clear_log_search":ctx.user_data["log_search"]="";await qq.edit_message_text("Search cleared ✅",reply_markup=M([[B("Buy Logs 🪵",callback_data="logs:0")]]))
 elif d.startswith(("logcat:","logch:")):
  cat=d.split(":",1)[1];api=[x for x in await asyncio.to_thread(suj_list)if x["stock"]!=0]
  if d.startswith("logch:"):
   allc=[r[0]for r in(q("SELECT DISTINCT category FROM log_products WHERE category IS NOT NULL")or[])]+[x["cat"]for x in api]
   cat=next((c for c in allc if hashlib.md5(str(c).lower().encode()).hexdigest()[:12]==cat),"")
  rows=q("SELECT p.id,p.title,p.price,COUNT(s.id)FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available'AND s.details IS NOT NULL AND s.details<>'' AND s.details<>'None' LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category WHERE p.vendor_id IS NOT NULL AND lower(p.category)=lower(%s) AND COALESCE(p.status,'active')='active'AND COALESCE(cs.status,'active')='active'GROUP BY p.id ORDER BY p.id DESC",(cat,))
  rows=[r for r in rows if r[3]>0]
  kb=[[B(f"{t[:30]} - ₦{p:,} ({n})",callback_data=f"buylog:{pid}")]for pid,t,p,n in rows]
  kb+=[[B(f"{x['title'][:30]} - ₦{x['price']:,} ({sstock(x)})",callback_data=f"sbuylog:{x['id']}")]for x in api if x["cat"].lower()==str(cat).lower()]
  if len(kb)>90:kb=kb[:90]
  kb.append([B("⬅️ Categories",callback_data="logs:0")])
  await qq.edit_message_text(f"🪵 {cat}\nSelect title:",reply_markup=M(kb))
 elif d=="search_log":ctx.user_data["await"]="search_log";await qq.edit_message_text("Search 🔍\nSend log name:",reply_markup=M(nav("logs:0")))
 elif d.startswith("sbuylog:"):
  x=await asyncio.to_thread(suj_get,d.split(":",1)[1])
  if not x or x["stock"]==0:await qq.edit_message_text("❌ Log not available or out of stock.",reply_markup=M(nav("logs:0")));return
  ds=(x["desc"][:600]+"\n\n")if x["desc"]else""
  try:opts=await asyncio.to_thread(suj_stock,x["id"])
  except Exception as e:print("SUJAN STOCK BOT",repr(e),flush=True);opts=[]
  cb=f"sconfirm:{x['id']}";nx=""
  if opts:
   a=opts[0];nx=f"📋 Your log (next available):\n{a[1]}\n{a[2][:1500]}\n\n"if a[2]else f"📋 Your log (next available): {a[1]}\n\n"
   if len(f"sconfirm:{x['id']}:{a[0]}".encode())<=64:cb=f"sconfirm:{x['id']}:{a[0]}"
  await qq.edit_message_text(f"🪵 Log Details\n\nCategory: {x['cat']}\nTitle: {x['title']}\nPrice: ₦{x['price']:,}\nStock: {sstock(x)}\nYour balance: ₦{bal(u.id)[0]:,}\n\n{ds}{nx}⚡ Instant delivery • 🔐 Safe Checkout!",reply_markup=M([[B("Buy Now ✅",callback_data=cb)],[B("⬅️ Back",callback_data=catcb(x["cat"]))]]))
 elif d.startswith("sconfirm:"):
  await qq.edit_message_text("⏳ Processing your order...")
  _p=d.split(":",2);ok,m,det,x,oid=await asyncio.to_thread(suj_buy,u.id,_p[1],u.username or"",[_p[2]]if len(_p)>2 else None,True)
  if ok:
   t=f"✅ Log Purchased\n\nOrder ID: {oid}\n{x['cat']} | {x['title']}\nPrice: ₦{x['price']:,}\n\nDetails:\n{det}"
   if len(t)>4000:
    await qq.edit_message_text(t[:4000],reply_markup=M(nav("logs:0")))
    for i in range(4000,len(t),4000):await qq.message.reply_text(t[i:i+4000])
   else:await qq.edit_message_text(t,reply_markup=M(nav("logs:0")))
  else:
   kb=[[B("Add Funds 💰",callback_data="add_funds")]]if"Insufficient"in m else[]
   await qq.edit_message_text(m,reply_markup=M(kb+nav("logs:0")))
 elif d.startswith("buylog:"):
  pid=int(d.split(":")[1]);r=q("SELECT p.category,p.title,p.price,COUNT(s.id)FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available'AND s.details IS NOT NULL AND s.details<>'' AND s.details<>'None' WHERE p.id=%s AND p.vendor_id IS NOT NULL GROUP BY p.id",(pid,),1)
  if not r or r[3]<1:await qq.message.reply_text("Log not available");return
  nx=q("SELECT id,preview FROM log_stock WHERE product_id=%s AND status='available' AND details IS NOT NULL AND details<>'' AND details<>'None' ORDER BY id LIMIT 1",(pid,),1);nsid=nx[0]if nx else None;nx=f"📋 Your log (next available):\n{nx[1][:1500]}\n\n"if nx and nx[1]else""
  await qq.edit_message_text(f"🪵 Log Details\n\nCategory: {r[0]}\nTitle: {r[1]}\nPrice: ₦{r[2]:,}\nStock left: {r[3]}\nYour balance: ₦{bal(u.id)[0]:,}\n\n{nx}⚡ Instant delivery • 🔐 Safe Checkout!",reply_markup=M([[B("Buy Now ✅",callback_data=f"confirmbuy:{pid}:{nsid}"if nsid else f"confirmbuy:{pid}")],[B("⬅️ Back",callback_data=catcb(r[0]))]]))
 elif d.startswith("confirmbuy:"):
  _cb=d.split(":");pid=int(_cb[1]);want=int(_cb[2])if len(_cb)>2 and _cb[2].isdigit()else None;key=f"log:{u.id}:{pid}"
  if key in LOCKS:await qq.message.reply_text("Please wait");return
  LOCKS.add(key)
  try:
   r=q("SELECT p.category,p.title,p.price,p.vendor_id,COALESCE(p.status,'active'),COALESCE(cs.status,'active')FROM log_products p LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category WHERE p.id=%s",(pid,),1)
   if not r or not r[3]or r[4]!="active"or r[5]!="active":await qq.edit_message_text("❌ Log not available.",reply_markup=M(nav("logs:0")));return
   if bal(u.id)[0]<r[2]:await qq.edit_message_text("❌ Insufficient balance.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")]]+nav("logs:0")));return
   if want:stock=q("UPDATE log_stock SET status='sold',buyer_id=%s,sold_at=to_char(NOW(),'YYYY-MM-DD HH24:MI:SS'),sold_price=(SELECT price FROM log_products WHERE id=%s) WHERE id=%s AND product_id=%s AND status='available' AND details IS NOT NULL AND details<>'' AND details<>'None' RETURNING id,details",(u.id,pid,want,pid),1)
   else:stock=q("UPDATE log_stock SET status='sold',buyer_id=%s,sold_at=to_char(NOW(),'YYYY-MM-DD HH24:MI:SS'),sold_price=(SELECT price FROM log_products WHERE id=%s) WHERE id=(SELECT id FROM log_stock WHERE product_id=%s AND status='available' AND details IS NOT NULL AND details<>'' AND details<>'None' ORDER BY id LIMIT 1) RETURNING id,details",(u.id,pid,pid),1)
   if not stock:await qq.edit_message_text("❌ That log was just bought by someone else. Open the log again to get the next one."if want else"❌ Out of stock.",reply_markup=M([[B("🔄 Open log again",callback_data=f"buylog:{pid}")]]+nav("logs:0")));return
   if not debit(u.id,r[2],"Log "+str(r[1])):
    q("UPDATE log_stock SET status='available',buyer_id=NULL,sold_at=NULL,sold_price=NULL WHERE id=%s",(stock[0],));await qq.edit_message_text("❌ Insufficient balance.",reply_markup=M(nav("logs:0")));return
   await qq.edit_message_text(f"✅ Log Purchased\n\n{r[0]} | {r[1]}\nPrice: ₦{r[2]:,}\n\nDetails:\n{stock[1]}",reply_markup=M(nav("logs:0")))
   owner=q("SELECT username FROM users WHERE user_id=%s",(r[3],),1)
   if owner and owner[0]and owner[0].lower()==SUPER:await notify(ctx,f"🪵 LOG SALE {r[0]} | {r[1]} ₦{r[2]:,} Buyer @{u.username} ({u.id})")
   else:
    v=q("SELECT role,username FROM vendors WHERE user_id=%s",(r[3],),1);rl=v[0]if v and v[0]else"vendor";pct=80;amt=int(r[2]*pct/100)
    details=f"Log: {r[0]} | {r[1]}\nBuyer: @{u.username} ({u.id})";due=(datetime.now(timezone.utc)+timedelta(hours=24)).isoformat()
    pid2=q("INSERT INTO payouts(owner_id,role,order_details,sale_price,percent,amount,status,due_at,created_at)VALUES(%s,%s,%s,%s,%s,%s,'countdown',%s,%s)RETURNING id",(r[3],rl,details,r[2],pct,amt,due,now()),1)[0]
    name="Vendor";extra="";txt=f"🪵 {name} Log Sale\n\nPayout ID: {pid2}\n{details}\nSale Price: ₦{r[2]:,}\n{name} Earning ({pct}%): ₦{amt:,}{extra}\n⏰ 24hrs countdown started."
    send(r[3],txt);await notify(ctx,txt+f"\nOwner: @{v[1]if v else''} ({r[3]})")
  finally:LOCKS.discard(key)
 elif d=="vendor":
  v=q("SELECT status,role FROM vendors WHERE user_id=%s",(u.id,),1)
  if can(u):
   rl=role(u);title={"admin":"Admin Dashboard 🛡️","vendor":"Vendor Dashboard 🏪"}[rl];pct={"admin":100,"vendor":80}[rl]
   await qq.edit_message_text(f"{title}\nYou earn {pct}% after 24hrs countdown.\nOnly your own logs.",reply_markup=M([[B("Add Log Stock 🪵",callback_data="v_add"),B("My Logs 📋",callback_data="v_my_logs:0")],[B("My Categories 🗂️",callback_data="v_categories:0"),B("My Stats 📊",callback_data="v_stats")],[B("Sales History 🧾",callback_data="v_earnings"),B("Edit Details 🏦",callback_data="v_edit")]]+nav(None)))
  elif v and v[0]=="pending":await qq.edit_message_text("⏳ Vendor application pending.",reply_markup=M(nav(None)))
  else:await qq.edit_message_text("Become a vendor 🏪\nSell logs and earn 80% after 24hrs.",reply_markup=M([[B("Apply ✅",callback_data="v_apply")]]+nav(None)))
 elif d=="v_apply":ctx.user_data.update(apply={});ctx.user_data["await"]="v_name";await qq.edit_message_text("🏪 Vendor Application\n\nSend your name:",reply_markup=M(nav("vendor")))
 elif d=="v_edit":
  r=q("SELECT full_name,whatsapp_number,calling_number,bank_name,account_number,account_name FROM vendors WHERE user_id=%s",(u.id,),1)
  ctx.user_data.update(apply={});ctx.user_data["await"]="e_name"
  cur=f"Current:\nName: {r[0]}\nWhatsApp: {r[1]}\nCalling: {r[2]}\nBank: {r[3]}\nAccount Number: {r[4]}\nAccount Name: {r[5]}\n\n"if r else""
  await qq.edit_message_text(f"🏦 Edit Details\n\n{cur}Send your name:",reply_markup=M(nav("vendor")))
 elif d=="v_add":
   if role(u) not in ("admin","vendor"):await qq.edit_message_text("❌ Only vendors and admins can add logs.",reply_markup=M(nav(None)));return
   rows=q("SELECT id,name FROM log_categories ORDER BY name")
   if not rows:await qq.edit_message_text("❌ No categories available yet.",reply_markup=M(nav("vendor")));return
   kb=[[B(name,callback_data=f"v_addcat:{cid}")]for cid,name in rows];kb+=nav("vendor")
   ctx.user_data.pop("await",None);ctx.user_data.pop("addlog",None)
   await qq.edit_message_text("🪵 Add Log Stock\n\nChoose category:",reply_markup=M(kb))
 elif d.startswith("v_addcat:"):
  r=q("SELECT name FROM log_categories WHERE id=%s",(d.split(":",1)[1],),1)
  if role(u) not in ("admin","vendor") or not r:await qq.edit_message_text("❌ Category not available.",reply_markup=M(nav("vendor")));return
  ctx.user_data["addlog"]={"category":r[0]};ctx.user_data["await"]="v_add_title";await qq.edit_message_text(f"🪵 Category: {r[0]}\n\nSend log title:",reply_markup=M(nav("vendor")))
 elif d.startswith("v_my_logs"):
  page=int(d.split(":")[1])if":"in d else 0;rows=q("SELECT p.id,p.category,p.title,p.price,COALESCE(p.status,'active'),COUNT(s.id)FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available'WHERE p.vendor_id=%s GROUP BY p.id ORDER BY p.id DESC",(u.id,))
  search=ctx.user_data.get("my_log_search","")
  if search:rows=[r for r in rows if search.lower()in(str(r[1])+" "+str(r[2])).lower()]
  per=10;total=max(1,math.ceil(len(rows)/per));page=max(0,min(page,total-1))
  kb=[[B(f"{c} | {t[:22]} - ₦{p:,} ({n}) {s}",callback_data=f"v_product:{pid}")]for pid,c,t,p,s,n in rows[page*per:(page+1)*per]]
  kb.append([B("Search 🔍",callback_data="search_my_log")]);kb+=nav("vendor",page,total,"v_my_logs")
  await qq.edit_message_text(f"📋 My Logs\nPage {page+1}/{total}",reply_markup=M(kb))
 elif d=="search_my_log":ctx.user_data["await"]="search_my_log";await qq.edit_message_text("Search 🔍\nSend log name:",reply_markup=M(nav("v_my_logs:0")))
 elif d.startswith("v_product:"):
  pid=int(d.split(":")[1]);r=q("SELECT category,title,price,COALESCE(status,'active')FROM log_products WHERE id=%s AND vendor_id=%s",(pid,u.id),1)
  if not r:await qq.message.reply_text("Not your log");return
  n=q("SELECT COUNT(*)FROM log_stock WHERE product_id=%s AND status='available'",(pid,),1)[0]
  await qq.edit_message_text(f"🪵 {r[0]} | {r[1]}\nPrice: ₦{r[2]:,}\nBackend: {n}\nStatus: {r[3]}",reply_markup=M([[B("Add Backend ➕",callback_data=f"v_addb:{pid}"),B("Remove Backend ➖",callback_data=f"v_remb:{pid}:0")],[B("Pause Title ⏸️"if r[3]=="active"else"Resume Title ▶️",callback_data=f"v_togt:{pid}")],[B("Delete Title 🗑️",callback_data=f"v_delt:{pid}")]]+nav("v_my_logs:0")))
 elif d.startswith("v_addb:"):ctx.user_data.update(pid=int(d.split(":")[1]));ctx.user_data["await"]="v_addb";await qq.edit_message_text("➕ Send backend, one per line:",reply_markup=M(nav("v_my_logs:0")))
 elif d.startswith("v_remb:"):
  _,pid,page=d.split(":");pid,page=int(pid),int(page);rows=q("SELECT s.id,s.details FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE s.product_id=%s AND p.vendor_id=%s AND s.status='available'ORDER BY s.id",(pid,u.id))
  per=10;total=max(1,math.ceil(len(rows)/per));page=max(0,min(page,total-1))
  kb=[[B(f"Remove #{sid}: {str(det)[:30]}",callback_data=f"v_delb:{sid}:{pid}")]for sid,det in rows[page*per:(page+1)*per]];kb+=nav(f"v_product:{pid}",page,total,f"v_remb:{pid}")
  await qq.edit_message_text(f"➖ Tap backend to remove:\nPage {page+1}/{total}",reply_markup=M(kb))
 elif d.startswith("v_delb:"):
  _,sid,pid=d.split(":");q("DELETE FROM log_stock WHERE id=%s AND status='available' AND product_id IN(SELECT id FROM log_products WHERE vendor_id=%s)",(int(sid),u.id));await qq.edit_message_text("✅ Backend removed.",reply_markup=M(nav(f"v_remb:{pid}:0")))
 elif d.startswith("v_togt:"):
  pid=int(d.split(":")[1]);r=q("SELECT COALESCE(status,'active')FROM log_products WHERE id=%s AND vendor_id=%s",(pid,u.id),1);ns="paused"if r and r[0]=="active"else"active"
  q("UPDATE log_products SET status=%s WHERE id=%s AND vendor_id=%s",(ns,pid,u.id));await qq.edit_message_text(f"✅ Title {ns}.",reply_markup=M(nav("v_my_logs:0")))
 elif d.startswith("v_delt:"):
  pid=int(d.split(":")[1]);vendor_delete(u.id,"id=%s",(pid,));await qq.edit_message_text("🗑️ Title deleted. Only your own log.",reply_markup=M(nav("v_my_logs:0")))
 elif d.startswith("v_categories"):
  page=int(d.split(":")[1])if":"in d else 0;rows=q("SELECT p.category,COALESCE(cs.status,'active'),COUNT(DISTINCT p.id)FROM log_products p LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category WHERE p.vendor_id=%s GROUP BY p.category,cs.status ORDER BY p.category",(u.id,))
  ctx.user_data["cats"]=[r[0]for r in rows];per=10;total=max(1,math.ceil(len(rows)/per));page=max(0,min(page,total-1))
  kb=[[B(f"{c} ({n}) {s}",callback_data=f"v_cat:{page*per+i}")]for i,(c,s,n)in enumerate(rows[page*per:(page+1)*per])];kb+=nav("vendor",page,total,"v_categories")
  await qq.edit_message_text(f"🗂️ My Categories\nPage {page+1}/{total}",reply_markup=M(kb))
 elif d.startswith("v_cat:"):
  i=int(d.split(":")[1]);cat=ctx.user_data["cats"][i];r=q("SELECT status FROM category_status WHERE owner_id=%s AND category=%s",(u.id,cat),1);s=r[0]if r else"active"
  n=q("SELECT COUNT(*)FROM log_products WHERE vendor_id=%s AND category=%s",(u.id,cat),1)[0]
  await qq.edit_message_text(f"🗂️ {cat}\nYour Titles: {n}\nStatus: {s}\nOnly your own logs.",reply_markup=M([[B("Pause Category ⏸️"if s=="active"else"Resume Category ▶️",callback_data=f"v_togc:{i}")],[B("Delete Category 🗑️",callback_data=f"v_delc:{i}")]]+nav("v_categories:0")))
 elif d.startswith("v_togc:"):
  cat=ctx.user_data["cats"][int(d.split(":")[1])];r=q("SELECT status FROM category_status WHERE owner_id=%s AND category=%s",(u.id,cat),1);ns="paused"if(r[0]if r else"active")=="active"else"active"
  q("INSERT INTO category_status(owner_id,category,status)VALUES(%s,%s,%s)ON CONFLICT(owner_id,category)DO UPDATE SET status=EXCLUDED.status",(u.id,cat,ns));await qq.edit_message_text(f"✅ Your category {ns}. Others not affected.",reply_markup=M(nav("v_categories:0")))
 elif d.startswith("v_delc:"):
  cat=ctx.user_data["cats"][int(d.split(":")[1])];vendor_delete(u.id,"category=%s",(cat,));q("DELETE FROM category_status WHERE owner_id=%s AND category=%s",(u.id,cat));await qq.edit_message_text("🗑️ Your category deleted. Others not affected.",reply_markup=M(nav("v_categories:0")))
 elif d=="v_stats":
  t=q("SELECT COUNT(*),COALESCE(SUM(sale_price),0),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s",(u.id,),1);p=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status='paid'",(u.id,),1);pend=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status NOT IN('paid','rejected')",(u.id,),1)
  stock=q("SELECT COUNT(*)FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE p.vendor_id=%s AND s.status='available'",(u.id,),1)[0];titles=q("SELECT COUNT(*)FROM log_products WHERE vendor_id=%s",(u.id,),1)[0]
  await qq.edit_message_text(f"📊 My Stats\n\nSales: {t[0]}\nSale Amount: ₦{t[1]:,}\nEarnings: ₦{t[2]:,}\nPaid: {p[0]} (₦{p[1]:,})\nPending: {pend[0]} (₦{pend[1]:,})\nTitles: {titles}\nBackend: {stock}",reply_markup=M([[B("Sales History 🧾",callback_data="v_earnings")]]+nav("vendor")))
 elif d=="v_earnings":
  rows=q("SELECT id,order_details,sale_price,percent,amount,status,due_at,created_at FROM payouts WHERE owner_id=%s ORDER BY id DESC LIMIT 15",(u.id,))
  try:await qq.edit_message_text("🧾 My Sales History\n\n"+"\n\n".join([f"Payout ID: {a}\n{'✅ Paid'if s=='paid'else tleft_txt(due)}\n{b}\nSale: ₦{c:,}\nEarning ({p}%): ₦{amt:,}\nDate: {str(cr or'')[:16].replace('T',' ')} UTC"for a,b,c,p,amt,s,due,cr in rows]or["No sales yet."]),reply_markup=M([[B("🔄 Refresh countdown",callback_data="v_earnings")]]+nav("vendor")))
  except Exception as e:
   if"not modified"not in str(e).lower():raise
 elif d=="support":ctx.user_data.pop("support_tid",None);ctx.user_data["await"]="support";await qq.edit_message_text("Support 🎧\nSend your message:",reply_markup=M(nav(None)))
 elif d.startswith("supt:"):
  try:ctx.user_data["support_tid"]=int(d.split(":")[1])
  except Exception:ctx.user_data.pop("support_tid",None)
  ctx.user_data["await"]="support";await qq.message.reply_text("Support 🎧\nSend your reply:",reply_markup=M(nav(None)))
 elif d=="admin":
  if not is_super(u):await qq.message.reply_text("Only super admin");return
  await admin_home(qq)
 elif d.startswith(("m_users:","m_vendors:")):
  if not is_super(u):await qq.message.reply_text("Only super admin");return
  await manage_list(qq,ctx,d.split(":")[0][2:],int(d.split(":")[1]))
 elif d in("search_user","search_vendor"):ctx.user_data["await"]=d;await qq.edit_message_text("Search 🔍\nSend ID or username:",reply_markup=M(nav("admin")))
 elif d.startswith("m_user:"):
  uid=int(d.split(":")[1]);r=q("SELECT username,balance,spent,COALESCE(banned,FALSE),COALESCE(restricted,FALSE)FROM users WHERE user_id=%s",(uid,),1)
  await qq.edit_message_text(f"👥 User\nUSER ID: {uid}\nUsername: @{r[0]}\nTOTAL SPENT: ₦{r[2]or 0:,}\nTOTAL BALANCE: ₦{r[1]or 0:,}\nBanned: {r[3]}\nRestricted: {r[4]}",reply_markup=M([[B("Add Balance ➕",callback_data=f"m_bal:{uid}"),B("Remove Balance ➖",callback_data=f"m_balneg:{uid}")],[B("Unban ✅"if r[3]else"Ban 🚫",callback_data=f"m_ban:{uid}"),B("Unrestrict ✅"if r[4]else"Restrict 🚫",callback_data=f"m_restrict:{uid}")]]+nav("m_users:0")))
 elif d.startswith("m_bal"):
  neg=d.startswith("m_balneg");uid=int(d.split(":")[1]);ctx.user_data.update(target=uid);ctx.user_data["await"]="m_balneg"if neg else"m_bal";await qq.edit_message_text("Send amount:",reply_markup=M(nav(f"m_user:{uid}")))
 elif d.startswith("m_ban:"):uid=int(d.split(":")[1]);q("UPDATE users SET banned=NOT COALESCE(banned,FALSE)WHERE user_id=%s",(uid,));CACHE.pop(f"flags:{uid}",None);await qq.edit_message_text("✅ Ban updated.",reply_markup=M(nav("admin")))
 elif d.startswith("m_rdur:"):
  p=d.split(":");uid=int(p[1]);hrs=int(p[2]);until=(datetime.now(timezone.utc)+timedelta(hours=hrs)).isoformat();q("UPDATE users SET restricted=TRUE,restrict_until=%s WHERE user_id=%s",(until,uid));CACHE.pop(f"flags:{uid}",None);send(uid,f"🚫 Restricted for {hrs} hour(s).");await qq.edit_message_text(f"✅ Restricted for {hrs} hour(s).",reply_markup=M(nav("admin")))
 elif d.startswith("m_rcustom:"):uid=int(d.split(":")[1]);ctx.user_data.update(target=uid);ctx.user_data["await"]="m_rcustom";await qq.edit_message_text("Send restrict time, example 12h or 2d:",reply_markup=M(nav("admin")))
 elif d.startswith("m_restrict:"):
  uid=int(d.split(":")[1])
  if flags(uid)[1]:q("UPDATE users SET restricted=FALSE,restrict_until=NULL WHERE user_id=%s",(uid,));CACHE.pop(f"flags:{uid}",None);send(uid,"✅ Restriction removed.");await qq.edit_message_text("✅ Unrestricted.",reply_markup=M(nav("admin")))
  else:await qq.edit_message_text("🚫 Restrict for how long?",reply_markup=M([[B("1 Hour",callback_data=f"m_rdur:{uid}:1"),B("24 Hours",callback_data=f"m_rdur:{uid}:24")],[B("7 Days",callback_data=f"m_rdur:{uid}:168"),B("30 Days",callback_data=f"m_rdur:{uid}:720")],[B("Custom Time",callback_data=f"m_rcustom:{uid}")]]+nav("admin")))
 elif d.startswith("m_vendor:"):
  uid=int(d.split(":")[1]);r=q("SELECT username,status,full_name,whatsapp_number,calling_number,bank_name,account_number,account_name FROM vendors WHERE user_id=%s",(uid,),1);s=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s",(uid,),1)
  await qq.edit_message_text(f"🏪 Vendor\nUSER ID: {uid}\nUsername: @{r[0]}\nStatus: {r[1]}\nName: {r[2]}\nWhatsApp: {r[3]}\nCalling: {r[4]}\nBank: {r[5]}\nAccount Number: {r[6]}\nAccount Name: {r[7]}\nSales: {s[0]} Earnings: ₦{s[1]:,}",reply_markup=M([[B("Approve ✅",callback_data=f"m_vapp:{uid}"),B("Reject ❌",callback_data=f"m_vrej:{uid}")],[B("Remove Vendor 🗑️",callback_data=f"m_vrm:{uid}")],[B("Ban/Unban 🚫",callback_data=f"m_ban:{uid}"),B("Restrict/Unrestrict 🚫",callback_data=f"m_restrict:{uid}")]]+nav("m_vendors:0")))
 elif d.startswith("m_vapp:"):uid=int(d.split(":")[1]);q("UPDATE vendors SET status='approved',role='vendor'WHERE user_id=%s",(uid,));CACHE.pop(f"role:{uid}",None);send(uid,"✅ Vendor approved.");await qq.edit_message_text("✅ Vendor approved.",reply_markup=M(nav(f"m_vendor:{uid}")))
 elif d.startswith("m_vrej:"):uid=int(d.split(":")[1]);q("UPDATE vendors SET status='rejected'WHERE user_id=%s",(uid,));CACHE.pop(f"role:{uid}",None);send(uid,"❌ Vendor application rejected.");await qq.edit_message_text("✅ Vendor rejected.",reply_markup=M(nav(f"m_vendor:{uid}")))
 elif d.startswith("m_vrm:"):uid=int(d.split(":")[1]);q("UPDATE vendors SET status='removed'WHERE user_id=%s",(uid,));CACHE.pop(f"role:{uid}",None);send(uid,"🏪 Removed as vendor.");await qq.edit_message_text("✅ Vendor removed.",reply_markup=M(nav("m_vendors:0")))
 elif d=="a_sales":
  p=q("SELECT id,owner_id,role,order_details,sale_price,amount,status,created_at FROM payouts ORDER BY id DESC LIMIT 10");n=q("SELECT external_id,number_title,price,status,created_at FROM number_orders ORDER BY id DESC LIMIT 5");b=q("SELECT external_id,title,price,status,created_at FROM boost_orders ORDER BY id DESC LIMIT 5")
  t="🧾 Admin Sales History\n\nLOG PAYOUTS:\n"+"\n\n".join([f"Payout ID: {a}\nOwner: {o} ({r})\n{det}\nSale: ₦{s:,} Earning: ₦{amt:,}\nStatus: {st}\nDate: {cr}"for a,o,r,det,s,amt,st,cr in p]or["No log payouts."])
  t+="\n\nNUMBERS:\n"+"\n".join([f"{a} {b} ₦{c:,} {s} {cr}"for a,b,c,s,cr in n]or["None"]);t+="\n\nBOOST:\n"+"\n".join([f"{a} {b[:30]} ₦{c:,} {s} {cr}"for a,b,c,s,cr in b]or["None"])
  await qq.edit_message_text(t[:3900],reply_markup=M(nav("admin")))
 elif d=="a_bulk_price":ctx.user_data["await"]="a_bulk_price";await qq.edit_message_text("📝 Bulk Price one per line:\nUsa | WhatsApp | server 1 | 3400\nUk | Signal | server 1 | 1027\nSend 0 clear all.",reply_markup=M(nav("admin")))
 elif d=="a_bulk_bal":ctx.user_data["await"]="a_bulk_bal";await qq.edit_message_text("💰 Bulk Balance:\n123456789 | 5000",reply_markup=M(nav("admin")))
 elif d=="a_rates":ctx.user_data["await"]="a_rates";await qq.edit_message_text(f"💲 Set Rates (send lines like: FIVESIM_MARKUP 30)\n\n📞 Numbers\nFIVESIM_RATE {setting('FIVESIM_RATE'):g}\nFIVESIM_MARKUP {setting('FIVESIM_MARKUP'):g}\n\n🚀 Boost\nGLOBERBOOST_RATE {setting('GLOBERBOOST_RATE'):g}\nGLOBERBOOST_MARKUP {setting('GLOBERBOOST_MARKUP'):g}\n\nPrice = cost × rate + markup %.",reply_markup=M(nav("admin")))
 elif d=="a_stats":await qq.edit_message_text(f"📊 Stats\nUsers: {q('SELECT COUNT(*)FROM users',one=1)[0]}\nNumbers: {q('SELECT COUNT(*)FROM number_orders',one=1)[0]}\nBoost: {q('SELECT COUNT(*)FROM boost_orders',one=1)[0]}\nLog stock: {q('SELECT COUNT(*)FROM log_stock WHERE status=%s',('available',),1)[0]}",reply_markup=M(nav("admin")))
 elif d=="a_add_log":ctx.user_data["await"]="v_add";await qq.edit_message_text("Send log like this:\n\nCategory | Title | Price Per Log\nBackend Log 1\nBackend Log 2",reply_markup=M(nav("admin")))
 elif d=="a_cats":
   if not is_super(u):await qq.edit_message_text("❌ Only super admin.",reply_markup=M(nav("admin")));return
   rows=q("SELECT c.id,c.name,COUNT(p.id)FROM log_categories c LEFT JOIN log_products p ON lower(p.category)=lower(c.name)GROUP BY c.id ORDER BY c.name")
   kb=[[B("Add Category ➕",callback_data="a_addcat")],[B("Remove Category 🗑️",callback_data="a_removecats")]];kb+=nav("admin")
   txt="🗂️ Manage Categories\n"+"\n".join(f"• {name} ({n})"for cid,name,n in rows)
   await qq.edit_message_text(txt,reply_markup=M(kb))
 elif d=="a_addcat":
   if not is_super(u):await qq.edit_message_text("❌ Only super admin.",reply_markup=M(nav("admin")));return
   ctx.user_data["await"]="a_addcat_name";await qq.edit_message_text("Send new category name:",reply_markup=M(nav("a_cats")))
 elif d=="a_removecats":
  if not is_super(u):await qq.edit_message_text("❌ Only super admin.",reply_markup=M(nav("admin")));return
  rows=q("SELECT c.id,c.name,COUNT(p.id)FROM log_categories c LEFT JOIN log_products p ON lower(p.category)=lower(c.name)GROUP BY c.id ORDER BY c.name")
  kb=[[B(f"🗑️ {name} ({n})",callback_data=f"a_delcat:{cid}")]for cid,name,n in rows];kb.append([B("⬅️ Back",callback_data="a_cats")])
  await qq.edit_message_text("🗑️ Tap category wey you wan remove:",reply_markup=M(kb))
 elif d.startswith("a_delcat:"):
  if not is_super(u):await qq.edit_message_text("❌ Only super admin.",reply_markup=M(nav("admin")));return
  cid=int(d.split(":")[1]);r=q("SELECT c.name,COUNT(p.id)FROM log_categories c LEFT JOIN log_products p ON lower(p.category)=lower(c.name)WHERE c.id=%s GROUP BY c.id",(cid,),1)
  if not r:await qq.edit_message_text("❌ Category no dey again.",reply_markup=M([[B("⬅️ Back",callback_data="a_removecats")]]));return
  if r[1]:await qq.edit_message_text(f"⚠️ {r[0]} still get {r[1]} title(s).\nRemove/move those titles first.",reply_markup=M([[B("⬅️ Back",callback_data="a_removecats")]]));return
  kb=[[B("✅ Yes, Remove",callback_data=f"a_delcat_yes:{cid}")],[B("⬅️ Back",callback_data="a_removecats")]]
  await qq.edit_message_text(f"🗑️ Remove {r[0]}?",reply_markup=M(kb))
 elif d.startswith("a_delcat_yes:"):
  if not is_super(u):await qq.edit_message_text("❌ Only super admin.",reply_markup=M(nav("admin")));return
  cid=int(d.split(":")[1]);q("DELETE FROM log_categories WHERE id=%s",(cid,))
  await qq.edit_message_text("✅ Category removed.",reply_markup=M([[B("⬅️ Back",callback_data="a_cats")]]))
 elif d=="a_broadcast":ctx.user_data["await"]="a_broadcast";await qq.edit_message_text("📢 Send broadcast:",reply_markup=M(nav("admin")))
  
async def approve_cmd(up,ctx):
 if is_super(up.effective_user)and ctx.args and ctx.args[0].isdigit():uid=int(ctx.args[0]);q("UPDATE vendors SET status='approved',role='vendor'WHERE user_id=%s",(uid,));CACHE.pop(f"role:{uid}",None);await ctx.bot.send_message(uid,"✅ Vendor approved.");await up.message.reply_text("✅ Vendor approved.")
async def msg(up,ctx):
 u=up.effective_user;ensure(u);text=(up.message.text or up.message.caption or "").strip()
 if flags(u.id)[0]and not is_super(u):await up.message.reply_text("🚫 Banned.");return
 if maint_on()and not is_super(u):await up.message.reply_text(maint_text());return
 if text.lower()in("hi","hello","hey","cancel","/cancel"):ctx.user_data.pop("await",None)
 if is_super(u)and up.message.reply_to_message:
  support_init();r=q("SELECT user_id,ticket_id FROM support_map WHERE admin_msg_id=%s",(up.message.reply_to_message.message_id,),1)
  if r:
   if not text:await up.message.reply_text("❌ Send your reply as text.");return
   where=await asyncio.to_thread(sup_admin_reply,r[1],r[0],text,u.id)
   await up.message.reply_text("✅ Reply sent."if where=="telegram"else"✅ Reply saved in the website chat (this user has no Telegram).");return
 rt=up.message.reply_to_message
 if not is_super(u)and rt and text and"Support 🎧 Reply"in(rt.text or""):
  mm=re.search(r"Ticket #(\d+)",rt.text or"");ctx.user_data["await"]="support"
  if mm:ctx.user_data["support_tid"]=int(mm.group(1))
  else:ctx.user_data.pop("support_tid",None)
 pend=q("SELECT id,order_details,amount FROM payouts WHERE owner_id=%s AND role='coadmin'AND status='awaiting_bank'ORDER BY id LIMIT 1",(u.id,),1)
 if pend and"|"in text and not ctx.user_data.get("await"):
  q("UPDATE payouts SET status='ready_to_pay',bank_details=%s WHERE id=%s",(text,pend[0]));sid=super_id()
  if sid:send(sid,f"🏦 Co-Admin Bank\nPayout ID: {pend[0]}\n{pend[1]}\nEarning: ₦{pend[2]:,}\nCo-Admin: @{u.username} ({u.id})\n{text}",{"inline_keyboard":[[{"text":"Mark as Paid ✅","callback_data":f"paid:{pend[0]}"}]]})
  await up.message.reply_text("✅ Bank details sent to super admin.");return
 aw=ctx.user_data.pop("await",None)
 if aw=="a_addcat_name":
  name=text.strip()
  if role(u)!="admin":await up.message.reply_text("❌ Only super admin can add categories.");return
  if not name or len(name)>50:ctx.user_data["await"]="a_addcat_name";await up.message.reply_text("Send a valid category name (max 50 characters):");return
  if q("SELECT id FROM log_categories WHERE lower(name)=lower(%s)",(name,),1):await up.message.reply_text(f"⚠️ Category already exists: {name}",reply_markup=M([[B("Manage Categories 🗂️",callback_data="a_cats")]]+nav(None)));return
  q("INSERT INTO log_categories(name)VALUES(%s)",(name,))
  await up.message.reply_text(f"✅ Category added: {name}",reply_markup=M([[B("Manage Categories 🗂️",callback_data="a_cats")]]+nav(None)));return
 if aw=="v_add_title":
  title=text.strip();dlog=ctx.user_data.get("addlog") or {}
  if not dlog:await up.message.reply_text("❌ Start again from Add Log Stock.",reply_markup=M([[B("Add Log Stock 🪵",callback_data="v_add")]]+nav(None)));return
  if not title or len(title)>100:ctx.user_data["await"]="v_add_title";await up.message.reply_text("Send a valid log title (max 100 characters):");return
  dlog["title"]=title;ctx.user_data["addlog"]=dlog;ctx.user_data["await"]="v_add_price";await up.message.reply_text(f"🪵 {dlog['category']} | {title}\n\nSend price per log (numbers only, e.g. 5000):",reply_markup=M(nav("vendor")));return
 if aw=="v_add_price":
  dlog=ctx.user_data.get("addlog") or {};raw=text.replace(",","").replace("₦","").strip()
  if not dlog:await up.message.reply_text("❌ Start again from Add Log Stock.",reply_markup=M([[B("Add Log Stock 🪵",callback_data="v_add")]]+nav(None)));return
  try:price=int(float(raw))
  except:price=0
  if price<=0 or price>10000000:ctx.user_data["await"]="v_add_price";await up.message.reply_text("Send a valid price, numbers only (e.g. 5000):");return
  dlog["price"]=price;ctx.user_data["addlog"]=dlog;ctx.user_data["await"]="v_add_stock";await up.message.reply_text(f"🪵 {dlog['category']} | {dlog['title']}\n💰 ₦{price:,} per log\n\nSend stock quantity (e.g. 20):",reply_markup=M(nav("vendor")));return
 if aw=="v_add_stock":
   dlog=ctx.user_data.get("addlog") or {};qty=int(re.sub(r"[^0-9]","",text)or 0)
   if not dlog:await up.message.reply_text("❌ Start again from Add Log Stock.",reply_markup=M([[B("Add Log Stock 🪵",callback_data="v_add")]]+nav(None)));return
   if qty<=0 or qty>500:ctx.user_data["await"]="v_add_stock";await up.message.reply_text("Send valid stock quantity (1-500, e.g. 20):");return
   dlog["qty"]=qty;ctx.user_data["addlog"]=dlog;ctx.user_data["await"]="v_add_backends";await up.message.reply_text(f"🪵 {dlog['category']} | {dlog['title']}\n💰 ₦{dlog['price']:,} per log\n📦 Quantity: {qty}\n\nSend {qty} backend log(s), one per line:",reply_markup=M(nav("vendor")));return
 if aw=="v_add_backends":
   dlog=ctx.user_data.get("addlog") or {};backends=[x.strip() for x in text.splitlines() if x.strip()]
   if not dlog:await up.message.reply_text("❌ Start again from Add Log Stock.",reply_markup=M([[B("Add Log Stock 🪵",callback_data="v_add")]]+nav(None)));return
   if len(backends)!=dlog.get("qty"):ctx.user_data["await"]="v_add_backends";await up.message.reply_text(f"❌ You send {len(backends)}, but quantity na {dlog.get('qty')}. Send exactly {dlog.get('qty')} backend log(s), one per line:");return
   pid=q("INSERT INTO log_products(category,title,price,vendor_id,status)VALUES(%s,%s,%s,%s,'active')RETURNING id",(dlog["category"],dlog["title"],dlog["price"],u.id),1)[0]
   for line in backends:q("INSERT INTO log_stock(product_id,details)VALUES(%s,%s)",(pid,line))
   ctx.user_data.pop("addlog",None);ctx.user_data.pop("await",None)
   await up.message.reply_text(f"✅ Log added.\n{dlog['category']} | {dlog['title']} | ₦{dlog['price']:,}\nBackend: {len(backends)}",reply_markup=home_kb(u));return
 if aw=="search_country":await show_countries(up.message,ctx,0,text);return
 if aw=="search_product":await show_products(up.message,ctx,ctx.user_data.get("country","usa"),0,text);return
 if aw=="search_log":ctx.user_data["log_search"]=text;await up.message.reply_text("Search 🔍 ready:",reply_markup=M([[B("Buy Logs🪵",callback_data="logs:0")]]+nav(None)));return
 if aw=="search_my_log":ctx.user_data["my_log_search"]=text;await up.message.reply_text("Search 🔍 ready:",reply_markup=M([[B("My Logs 📋",callback_data="v_my_logs:0")]]+nav("vendor")));return
 if aw=="search_boost":
  sv=[s for s in ctx.user_data.get("bsvcs_all")or[]if text.lower()in s["name"].lower()];ctx.user_data["bsvcs"]=sv
  kb=[[B(f"{s['name'][:38]} - ₦{bprice(s['rate'],1000):,}/1k",callback_data=f"bsvc:{i}")]for i,s in enumerate(sv[:10])]
  await up.message.reply_text("Search 🔍 Boost:",reply_markup=M(kb+nav("boost")));return
 if aw in("search_user","search_vendor"):
  kind=aw.split("_")[1]+"s";ctx.user_data[kind+"_search"]=text;await up.message.reply_text("Search 🔍 ready:",reply_markup=M([[B("Open Result",callback_data=f"m_{kind}:0")]]+nav("admin")));return
 if aw=="m_rcustom"and is_super(u):
  uid=ctx.user_data.pop("target",None);mm=re.fullmatch(r"(\d+)\s*([hdm])",text.lower())
  if not mm:await up.message.reply_text("❌ Send like 30m, 12h or 2d.",reply_markup=M(nav("admin")));return
  hrs=int(mm.group(1))*{"m":1/60,"h":1,"d":24}[mm.group(2)];until=(datetime.now(timezone.utc)+timedelta(hours=hrs)).isoformat();q("UPDATE users SET restricted=TRUE,restrict_until=%s WHERE user_id=%s",(until,uid));CACHE.pop(f"flags:{uid}",None);send(uid,f"🚫 Restricted for {text.lower()}.");await up.message.reply_text(f"✅ Restricted for {text.lower()}.",reply_markup=M(nav("admin")));return
 if aw in("m_bal","m_balneg")and is_super(u):
  uid=ctx.user_data.pop("target",None);amt=int(re.sub(r"[^0-9]","",text)or 0);amt=-amt if aw=="m_balneg"else amt;credit(uid,amt,"Admin balance");send(uid,f"Wallet💰 Admin updated balance by ₦{amt:,}. New: ₦{bal(uid)[0]:,}");await up.message.reply_text("✅ Balance updated.",reply_markup=M(nav(f"m_user:{uid}")));return
 steps={"v_name":("full_name","v_wa","Send your WhatsApp number:"),"e_name":("full_name","e_wa","Send your WhatsApp number:"),
 "v_wa":("whatsapp_number","v_call","Send your calling number:"),"e_wa":("whatsapp_number","e_call","Send your calling number:"),
 "v_call":("calling_number","v_bank","Send your bank name:"),"e_call":("calling_number","e_bank","Send your bank name:"),
 "v_bank":("bank_name","v_accno","Send your account number:"),"e_bank":("bank_name","e_accno","Send your account number:"),
 "v_accno":("account_number","v_accname","Send your account name:"),"e_accno":("account_number","e_accname","Send your account name:")}
 if aw in steps:
  field,nxt,prompt=steps[aw];ctx.user_data.setdefault("apply",{})[field]=text;ctx.user_data["await"]=nxt;await up.message.reply_text(prompt);return
 if aw in("v_accname","e_accname"):
  info=ctx.user_data.pop("apply",{});status="pending"if aw=="v_accname"else"approved"
  q("UPDATE vendors SET username=%s,full_name=%s,whatsapp_number=%s,calling_number=%s,bank_name=%s,account_number=%s,account_name=%s"+(",status='pending',role='vendor'"if aw=="v_accname"else"")+" WHERE user_id=%s",(u.username,info.get("full_name"),info.get("whatsapp_number"),info.get("calling_number"),info.get("bank_name"),info.get("account_number"),text,u.id))
  q("INSERT INTO vendors(user_id,username,status,role,full_name,whatsapp_number,calling_number,bank_name,account_number,account_name) SELECT %s,%s,%s,'vendor',%s,%s,%s,%s,%s,%s WHERE NOT EXISTS (SELECT 1 FROM vendors WHERE user_id=%s)",(u.id,u.username,status,info.get("full_name"),info.get("whatsapp_number"),info.get("calling_number"),info.get("bank_name"),info.get("account_number"),text,u.id))
  CACHE.pop(f"role:{u.id}",None);await up.message.reply_text("✅ Application sent."if aw=="v_accname"else"✅ Details updated.",reply_markup=home_kb(u))
  await notify(ctx,f"🏪 {'VENDOR APPLICATION'if aw=='v_accname'else'DETAILS UPDATED'}\n@{u.username} ({u.id})\nName: {info.get('full_name')}\nWhatsApp: {info.get('whatsapp_number')}\nCalling: {info.get('calling_number')}\nBank: {info.get('bank_name')}\nAccount Number: {info.get('account_number')}\nAccount Name: {text}",M([[B("Approve ✅",callback_data=f"m_vapp:{u.id}"),B("Reject ❌",callback_data=f"m_vrej:{u.id}")]])if aw=="v_accname"else None);return
 if aw=="v_addb":
  pid=ctx.user_data.pop("pid",None)
  if not q("SELECT 1 FROM log_products WHERE id=%s AND vendor_id=%s",(pid,u.id),1):await up.message.reply_text("❌ Not your log.");return
  lines=[x.strip()for x in text.splitlines()if x.strip()and x.strip()!="None"]
  for line in lines:q("INSERT INTO log_stock(product_id,details)VALUES(%s,%s)",(pid,line))
  await up.message.reply_text(f"✅ {len(lines)} backend added.",reply_markup=home_kb(u));return
 if aw=="v_add":
  lines=[x.strip()for x in text.splitlines()if x.strip()]
  if len(lines)<2:await up.message.reply_text("❌ Send:\nCategory | Title | Price Per Log\nBackend Log 1\nBackend Log 2");return
  parts=[x.strip()for x in lines[0].split("|")]
  if len(parts)!=3:await up.message.reply_text("❌ First line: Category | Title | Price Per Log");return
  cat,title,price=parts;price=int(re.sub(r"[^0-9]","",price)or 0);backends=[x for x in lines[1:]if x!="None"]
  if not backends:await up.message.reply_text("❌ Backend empty.");return
  pid=q("INSERT INTO log_products(category,title,price,vendor_id,status)VALUES(%s,%s,%s,%s,'active')RETURNING id",(cat,title,price,u.id),1)[0]
  for line in backends:q("INSERT INTO log_stock(product_id,details)VALUES(%s,%s)",(pid,line))
  await up.message.reply_text(f"✅ Log added.\n{cat} | {title} | ₦{price:,}\nBackend: {len(backends)}",reply_markup=home_kb(u));return
 if aw=="fund":
  amt=int(re.sub(r"[^0-9]","",text)or 0)
  if amt<100:await up.message.reply_text("❌ Minimum ₦100.");return
  if not PAY:warn_missing("PAYSTACK_SECRET_KEY");await up.message.reply_text("❌ Wallet funding is not available right now. Please try again later.");return
  ref="DLEO"+uuid.uuid4().hex[:16];q("INSERT INTO payments(ref,user_id,amount,status,created_at)VALUES(%s,%s,%s,'pending',%s)",(ref,u.id,amt,now()))
  try:r=await asyncio.to_thread(requests.post,"https://api.paystack.co/charge",headers={"Authorization":f"Bearer {PAY}"},json={"email":f"user{u.id}@dleoshop.com","amount":amt*100,"reference":ref,"bank_transfer":{"account_expires_at":(datetime.now(timezone.utc)+timedelta(minutes=30)).isoformat()}},timeout=20);res=r.json()
  except Exception as e:print("PAYSTACK",repr(e),flush=True);res={"status":False,"message":"Payment service did not answer. Please try again."}
  if not isinstance(res,dict):res={"status":False,"message":"Payment service error. Please try again."}
  d=res.get("data") or {}
  print("PAYSTACK:",res)
  if res.get("status") and d.get("account_number"):await up.message.reply_text(f"🏦 *Fund ₦{amt:,}*\n\nBank: *{(d.get('bank') or {}).get('name') or d.get('bank_name') or 'Paystack'}*\nAccount Number: `{d['account_number']}`\nAccount Name: *{d.get('account_name','')}*\nAmount: `{amt}` (₦{amt:,})\n\nTap the account number or amount to copy.\n⚠️ Transfer the exact amount only. This account expires in 30 minutes.",parse_mode="Markdown",reply_markup=M([[B("✅ Check Payment",callback_data=f"checkpay:{ref}")],[B("❌ Cancel",callback_data=f"cancelpay:{ref}")]]))
  else:await up.message.reply_text(f"❌ {res.get('message')}")
  return
 if aw=="bqty":
  qty=int(re.sub(r"[^0-9]","",text)or 0);s=ctx.user_data.get("bsvc")
  if not s:await up.message.reply_text("❌ Boost session expired. Start again.",reply_markup=home_kb(u));return
  if qty<s["min"]or qty>s["max"]:ctx.user_data["await"]="bqty";await up.message.reply_text(f"❌ Quantity {s['min']:,}-{s['max']:,}. Send again:");return
  ctx.user_data.update(bqty=qty);ctx.user_data["await"]="blink";await up.message.reply_text(f"Quantity: {qty:,}\nPrice: ₦{bprice(s['rate'],qty):,}\nSend link:");return
 if aw=="blink":
  if not ctx.user_data.get("bsvc"):await up.message.reply_text("❌ Boost session expired. Start again.",reply_markup=home_kb(u));return
  ctx.user_data["blink"]=text;s,qty=ctx.user_data["bsvc"],ctx.user_data["bqty"]
  await up.message.reply_text(f"🚀 Confirm Boost\n{s['name']}\n{text}\nQuantity: {qty:,}\nPrice: ₦{bprice(s['rate'],qty):,}\nBalance: ₦{bal(u.id)[0]:,}",reply_markup=M([[B("Confirm ✅",callback_data="bconfirm")],[B("Cancel ❌",callback_data="boost")]]));return
 if aw=="support":
  if not text:ctx.user_data["await"]="support";await up.message.reply_text("Send your support message as text:");return
  tid=ctx.user_data.pop("support_tid",None)
  await asyncio.to_thread(sup_user_msg,u.id,u.username or"",text,tid,"telegram")
  await up.message.reply_text("✅ Support message sent.",reply_markup=home_kb(u));return
 if aw=="a_bulk_price"and is_super(u):
  if text=="0":q("DELETE FROM number_prices");await up.message.reply_text("✅ Bulk prices cleared.");return
  done=0
  for line in text.splitlines():
   p=[x.strip()for x in line.split("|")]
   if len(p)!=4:continue
   country=ALIAS.get(p[0].lower(),p[0].lower().replace(" ",""));platform=ALIAS.get(p[1].lower(),p[1].lower())
   q("INSERT INTO number_prices(country,platform,server,price)VALUES(%s,%s,%s,%s)ON CONFLICT(country,platform,server)DO UPDATE SET price=EXCLUDED.price",(country,platform,p[2].lower(),int(re.sub(r"[^0-9]","",p[3]))));done+=1
  CACHE.clear();await up.message.reply_text(f"✅ {done} bulk price saved.",reply_markup=M(nav("admin")));return
 if aw=="a_bulk_bal"and is_super(u):
  done=0
  for line in text.splitlines():
   p=[x.strip()for x in line.split("|")]
   if len(p)==2 and p[0].isdigit():credit(int(p[0]),int(p[1]),"Admin bulk");send(int(p[0]),f"Wallet💰 Balance updated by ₦{int(p[1]):,}. New: ₦{bal(int(p[0]))[0]:,}");done+=1
  await up.message.reply_text(f"✅ {done} balance updated.",reply_markup=M(nav("admin")));return
 if aw=="a_rates"and is_super(u):
  done=0
  for line in text.splitlines():
   m=re.match(r"(FIVESIM_RATE|FIVESIM_MARKUP|GLOBERBOOST_RATE|GLOBERBOOST_MARKUP)\s*[:=]?\s*([0-9.]+)",line.strip().upper())
   if m:q("INSERT INTO settings(key,value)VALUES(%s,%s)ON CONFLICT(key)DO UPDATE SET value=EXCLUDED.value",(m.group(1),m.group(2)));done+=1
  await up.message.reply_text(f"✅ {done} rates saved. New prices are live.",reply_markup=M(nav("admin")));return
 if aw=="a_broadcast"and is_super(u):
  sent=0
  for(uid,)in q("SELECT user_id FROM users"):
   try:await (ctx.bot.send_photo(uid,up.message.photo[-1].file_id,caption=text or None) if up.message.photo else ctx.bot.send_video(uid,up.message.video.file_id,caption=text or None) if up.message.video else ctx.bot.send_message(uid,text));sent+=1
   except:pass
  await up.message.reply_text(f"✅ Broadcast sent to {sent}.");return
 low=" "+re.sub(r"[^a-z0-9 ]"," ",text.lower())+" "
 for a,r in ALIAS.items():low=low.replace(f" {a} ",f" {r} ")
 cs=await asyncio.to_thread(countries);country=next((c for c in cs if f" {c} "in low),None);product=next((p for p in PIN_P if f" {p} "in low),None)
 if country and product and any(w in low for w in[" buy "," want "," need "," price "," how much "," number "]):await show_opts(up.message,ctx,u.id,country,product);return
 if" balance "in low or" wallet "in low:await up.message.reply_text(f"Wallet💰\nBalance: ₦{bal(u.id)[0]:,}",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")]]+nav(None)));return
 if" boost "in low:
  kb=[[B(p,callback_data=f"boostplat:{p}")for p in PLAT[i:i+2]]for i in range(0,len(PLAT),2)];await up.message.reply_text("Boost Accounts 🚀",reply_markup=M(kb+nav(None)));return
 if" log "in low or" logs "in low:await up.message.reply_text("Buy Logs🪵",reply_markup=M([[B("Buy Logs🪵",callback_data="logs:0")]]+nav(None)));return
 await up.message.reply_text("I can help you buy foreign numbers, logs and boost services. Please type what you need, for example: I want to buy USA WhatsApp.",reply_markup=home_kb(u))
async def err(up,ctx):
 print("BOT ERROR",repr(ctx.error),flush=True)
 try:
  if up and up.effective_message:await up.effective_message.reply_text("❌ Something went wrong. Press Home 🏠 and try again.")
 except:pass
web=Flask(__name__)
def web_sig(uid):return hmac.new(WEB_SECRET.encode(),str(uid).encode(),hashlib.sha256).hexdigest()
def web_uid():
 c=request.cookies.get("dleo_uid","")
 try:
  uid,sig=c.split(".",1);uid=int(uid)
  return uid if hmac.compare_digest(sig,web_sig(uid)) else None
 except:return None
@web.route("/login")
def web_login():
 code=request.args.get("code","")
 if not code:return redirect("/")
 h=hashlib.sha256(code.encode()).hexdigest()
 r=q("SELECT user_id FROM web_login WHERE code=%s AND used=FALSE AND expires_at>%s",(h,datetime.now(timezone.utc).isoformat()),1)
 if not r:return page(None,"Login","home","<div class=card style='margin-top:16px'><h3>Login link expired</h3><p class=muted>This link was already used or is older than 10 minutes. Tap Log In and use Continue with Telegram again.</p><a class=btn href='/?login=1'>Log In</a></div>"),401
 q("UPDATE web_login SET used=TRUE WHERE code=%s",(h,))
 return set_login(r[0],unquote(request.cookies.get("dleo_next","")))
def esc(x):return html.escape(str(x or ""))
CSS="*{box-sizing:border-box}body{font-family:Inter,system-ui,sans-serif;background:#050505;color:#fff;margin:0;padding:18px 16px 96px}a{color:inherit;text-decoration:none}.top{display:flex;justify-content:space-between;align-items:center;max-width:760px;margin:auto}.logo{font-size:21px;font-weight:900;letter-spacing:.5px}.logo b{color:#ffb800}.bal{background:#161616;border:1px solid #2c2c2c;padding:9px 13px;border-radius:999px;font-weight:800;color:#ffb800}.wrap{max-width:760px;margin:auto}h1{font-size:28px;margin:22px 0 6px}.sub{color:#a9aaad;margin:0 0 18px}.hero{background:linear-gradient(135deg,#ffd000,#fc8f01);color:#050505;border-radius:22px;padding:20px;margin:16px 0}.hero small{font-weight:700;opacity:.75}.hero strong{display:block;font-size:34px;margin:4px 0}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.card{background:#121212;border:1px solid #262626;border-radius:18px;padding:16px}.card h3{margin:8px 0;font-size:16px;line-height:1.35}.muted{color:#a9aaad;font-size:13px}.price{font-size:19px;font-weight:900;color:#ffb800}.btn{display:block;width:100%;text-align:center;background:#ffb800;color:#050505;border:0;padding:13px;border-radius:13px;font-weight:900;font-size:15px;cursor:pointer;margin-top:12px}.btn2{background:#1f1f1f;color:#fff}.chip{display:inline-block;padding:9px 14px;margin:0 6px 8px 0;background:#161616;border:1px solid #2c2c2c;border-radius:999px;font-weight:700}.chip.on{background:#ffb800;color:#050505;border-color:#ffb800}input,select,textarea{width:100%;background:#121212;color:#fff;border:1px solid #2c2c2c;border-radius:14px;padding:14px;font-size:16px;margin:8px 0}label{font-weight:800;font-size:14px}.row{display:flex;justify-content:space-between;gap:12px;align-items:center}.list{display:block;background:#121212;border:1px solid #262626;border-radius:16px;padding:15px;margin:10px 0}.tag{font-size:11px;font-weight:900;letter-spacing:.6px;text-transform:uppercase;color:#ffb800}.ok{color:#ffb800}.bad{color:#ffffff}pre{white-space:pre-wrap;word-break:break-word;background:#0c0c0c;border:1px solid #2c2c2c;padding:14px;border-radius:14px}.nav{position:fixed;left:12px;right:12px;bottom:12px;max-width:760px;margin:auto;background:rgba(18,18,18,.96);border:1px solid #2c2c2c;border-radius:22px;display:flex;padding:8px;z-index:9}.nav a{flex:1;text-align:center;color:#a9aaad;font-size:11px;font-weight:800;padding:7px 2px;border-radius:15px}.nav span{display:block;font-size:20px;line-height:1.1}.nav a.on{background:#ffb800;color:#050505}@media(max-width:520px){.grid{grid-template-columns:1fr 1fr;gap:10px}.card{padding:13px}}"
CSS+=".grid{align-items:stretch}.grid>.card{display:flex;flex-direction:column;min-width:0;height:100%}.grid>.card h3{overflow-wrap:anywhere;word-break:break-word}.grid>.card>:last-child{margin-top:auto}.grid>.card>:nth-last-child(2){margin-bottom:12px}.btn,.chip,.sbtn,.nav a,.dbtn,.list,button{touch-action:manipulation;-webkit-user-select:none;user-select:none;transition:transform .08s,opacity .08s}.btn:active,.chip:active,.sbtn:active,.nav a:active,.dbtn:active,a.list:active,button:active{transform:scale(.97);opacity:.85}.btn.busy,.sbtn.busy{pointer-events:none;opacity:.75;position:relative}.btn.busy:after{content:'';display:inline-block;width:14px;height:14px;margin-left:8px;vertical-align:-2px;border:2px solid currentColor;border-right-color:transparent;border-radius:50%;animation:spin .6s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}#topbar{position:fixed;top:0;left:0;height:3px;width:0;background:#ffb800;z-index:999;transition:width .25s}.pick{display:flex;gap:10px;align-items:flex-start;margin:8px 0;cursor:pointer;border-color:#262626}.pick.on{border-color:#ffb800;background:#121212;box-shadow:0 0 0 1px #ffb800 inset}.pick input{width:22px;height:22px;flex:none;margin:2px 0 0;accent-color:#ffb800}.pbody{flex:1;min-width:0}.prow{display:flex;justify-content:space-between;gap:8px;align-items:center}.pnext{background:#ffb800;color:#050505;font-size:11px;font-weight:900;border-radius:999px;padding:3px 8px;flex:none}.pav{color:#a9aaad;font-size:12px;flex:none}.pdet{white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word;color:#d4d5d7;font-size:13px;line-height:1.55;margin-top:6px}.plink{color:#ffb800;text-decoration:underline}.pbar{position:sticky;bottom:84px;background:#121212;border:1px solid #2c2c2c;border-radius:16px;padding:12px;margin-top:10px;z-index:5}body:has(.pbar) .fab{bottom:200px}.qrow{display:flex;gap:8px;align-items:center}.qrow input{text-align:center;margin:8px 0}.qb{width:56px;flex:none;margin:0}.rex{color:#d4d5d7;background:#050505;border:1px solid #262626;border-radius:14px;padding:12px;font-size:14px;margin:10px 0 0}"
FAST_JS="<script>(function(){\nvar SAFE=['/','/numbers','/boost','/wallet','/profile','/my-logs','/my-numbers','/my-boosts','/refer'],PRE=['/product/','/sproduct/','/numbers/','/boost/'],done={};\nfunction ok(u){if(u.origin!==location.origin||u.search.indexOf('login=')>=0)return false;var p=u.pathname;return SAFE.indexOf(p)>=0||PRE.some(function(x){return p.indexOf(x)===0})}\nfunction pre(a){try{var u=new URL(a.href,location.href);if(!ok(u)||done[u.href]||u.href===location.href)return;done[u.href]=1;var l=document.createElement('link');l.rel='prefetch';l.href=u.href;document.head.appendChild(l)}catch(e){}}\nfunction bar(){var b=document.getElementById('topbar');if(!b){b=document.createElement('div');b.id='topbar';document.body.appendChild(b)}b.style.width='70%'}\ndocument.addEventListener('touchstart',function(e){var a=e.target.closest&&e.target.closest('a[href]');if(a)pre(a)},{passive:true,capture:true});\ndocument.addEventListener('mouseover',function(e){var a=e.target.closest&&e.target.closest('a[href]');if(a)pre(a)},{passive:true});\ndocument.addEventListener('click',function(e){if(e.defaultPrevented||e.metaKey||e.ctrlKey||e.shiftKey)return;var a=e.target.closest&&e.target.closest('a[href]');if(!a||a.target==='_blank'||a.hasAttribute('download')||a.getAttribute('href').charAt(0)==='#'||a.getAttribute('href').indexOf('javascript')===0)return;try{if(new URL(a.href,location.href).origin!==location.origin)return}catch(x){return}if(a.dataset.busy){e.preventDefault();return}a.dataset.busy=1;if(a.classList.contains('btn')||a.classList.contains('sbtn'))a.classList.add('busy');bar();setTimeout(function(){delete a.dataset.busy;a.classList.remove('busy')},6000)});\ndocument.addEventListener('submit',function(e){var f=e.target;if(e.defaultPrevented)return;if(f.dataset.busy&&!f.dataset.own){e.preventDefault();return}f.dataset.busy=1;var b=e.submitter||f.querySelector('button:not([type=button]),.btn');if(b&&!b.classList.contains('busy')){b.classList.add('busy');b.style.pointerEvents='none'}bar();setTimeout(function(){delete f.dataset.busy;if(b){b.classList.remove('busy');b.style.pointerEvents=''}},15000)});\nwindow.addEventListener('pageshow',function(){document.querySelectorAll('.busy').forEach(function(b){b.classList.remove('busy');b.style.pointerEvents=''});document.querySelectorAll('[data-busy]').forEach(function(x){delete x.dataset.busy});var t=document.getElementById('topbar');if(t)t.style.width='0'});\nvar idle=window.requestIdleCallback||function(f){setTimeout(f,800)};idle(function(){document.querySelectorAll('.nav a[href]').forEach(pre)});\n})();</script>"
FONT="<link rel=preconnect href='https://fonts.googleapis.com'><link rel=preconnect href='https://fonts.gstatic.com' crossorigin><link href='https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800;900&display=swap' rel=stylesheet>"
LOGO_WEBP=base64.b64decode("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")
LOGO_PNG192=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAIAAADdvvtQAABaJUlEQVR42u19eXxcVfn+855z7p2ZzGRrm3Qv3Vu6UaDQshQQcAMEBFERBEFBZFMRQWXHjS+IIIu7KH6RRdlE2UEo0AXaUqD73rRN0qTZk9nuPee8vz/OnUlaCgJfUPpjXvOJaZhkMnOf+553ed7nBUpWspKVrGQlK1nJSlaykpWsZCUrWclKVrKSlaxkJStZyf4/MSq9BSUrWclKVrKSlaxkJStFtCUrWQlYJStZyUpWspKVrGQlK1nJSlay/1+yWSpltqWc//16R7j07rzJVOkt2KXXYYBoF/ApYajkgf7N2+FwQzuCiQvQ4beFEX30fFUJQDujx0FHUPS1QwMzLBeQtCOG6M2/hT9CMCoBaGf0CEAQpIASECLyOqGBsbAMu6MrQp+Tbgf3w4WH/f/+vskSdPoCqIgeX4IYkhGTYAspYXfEAlH0AUAABEiBmIQUBR/00bg3SwDqBUSEHoInIRhjBuOXl6rTj1J1W+2GRsT86BSjHWHnfkpJeIS8hrbwJCSB+SOBoRKAdnY/QsCXsAa/+JY8+jAe1t8euTc9u5A7umGpz8mF3lhbCXgCFWX4xmfpmFm0to7SOeCjgSFRgs7OSHJ+CAjyrDv4Z3/imlpx2HQKgsi1RCcXQTjYCfgerMEVZ3k/vdq75Bxc+VUyBkr2/nIqAej/V+MdTzEUwppEDNffZevb+MRPqCAv3REmCaLw0ddpgVGeoE/tb57/p+3cqsYNZwIE91YE8KaDj0oA+v/SFblLywzloaEFdc1i1Ejr+eH+ewIWcQVBUcgcuR+CElCERAxGc1KZsir12HwRMiAKv20n9/amL3ZrMJUq0bsOqK1FMoGaSnDe6jR/68u0tl48+Lz1Pdiwt64oBeIKYYBrzsbIoRg9iNkGc5fYGO0iz3/LA3R3rhuVPBBoxwPGhTiWkUqgX6UgIiNICnnNN+TgWhgTRUIu248rdGdw+dfEqcdDWBhLIE6VAbyDS+v7IQCJ6DdQ4dn7HnYlAO3e55czY1FVjsoUwxO/fQRNTRhYE/7wawQTFXukQJmPnixO+7S46IuMLFZuplxI5AlPwfZJ7qhvbE6QAlJGhUolepGE3RNDJQDteJpQdKWZMbAfxeLQgXnwOb75XoM8jv0Ynf9FmcshphBXyGdx7MHy5m8LUliwFJfczMZYwCgfDAhRKG1TFC1JgiQogidQ5iGhkPCgRG8wVAqi/z9BkiBYg4H9QQnb0Q3L9NdneP4bEp747qk0ZRzBAAZ7jsGvLuVEBW9tURf/HOkMhJSQiMd39D3U63s8iZiHhEKYh9UIA8QklNjBCZUAtNsjSBCsxeD+gMcdacplWSlc+Rve3mRTZfrn3xZxRQP70Z+uVv36c2ur/eqVen09W4K2EorK/OiddXGSJHgCSsITiPtIehhQhstOFX/9kTrvWPIJvuxN7nY7FJWysB1iIOcJGJACU8YQ4mJDI7Z1oDyJ19bby39Nv7lSzpiKy86iYQPshD1MNuud95Nw0XJOJdGVQT7QgPU9CEAKKAkGJEFJCAIxwjzyhDsuFUceQKZHfWJ/s2Eb/vkypIJlEPfmdyUA7U7Grh5IvTl8RRKjhgsQr93M3TlID+Up/HMO3/MoTv6U+dqnBMWUDsy514VPzuPyCgQhAs2BZihKlSEmOe5BAMYgCGHyiHsYUkuTx9AR+9ERM+2f/s4zp5k9B0ht9U7kNdqtMKRKvmenANYBaHgNDaux6LHL1kKKiMuhfPzgl2bP0WL63oScvfI2uu9pW55EJoAC8iG0JSjhKxsYeBnkDAZUYtwI2m8KHTCFpo7hYUMFyOba+POfppw2N/0BLy9FIoZAlwqJu63voR3BJAVsiKEDUZ6yQVpu2mqkhLbQBkLABrjgev72WfTSAvv7h1CZRDaEEDBANkA2Dxgb97HfFDpyfxo/jPcah7EjiMoBZaGlboPN2/gA+cgTuPQW050FJEzQy1YrAWi3N0HIG0weDaSoYb3Ytt14HrQFCNrA97B2K3/5EkOEZAI5DQaMBRPCHPIhmTTO+gxfcppAOWAtSCKPhs28dDWWbbSnH+3178f1W+jGO0wmDygEIawFcy96SjHQbnaEFZ0QFy6gFJg1RSJuX1gcLt+GSh8WUfXPMqRCKgVjENqI4eqCmDDE9k4p+5lqRTpQ65cHG7bQ6s1YuJw3beaNdXzOF9G/MiQhr/u92djMKo50DqEpuB/u7X6UALTbxkOEfIBxQ2j6RGu72Vo6cTZ7gra3Y3MzN7UjDGAJQsL3oAjawhLYwjA8he/doh+Zj55u2lwfrtuCbIbZGk9BSewzjS79CpGwjzyFf7xgZQyZPIyFtr002d03gf2oJ/C9TFaFTB7Xnim+fxGhxSBBkIRQht22abvZ1CRWbuEXXuPX16BpOzIBlA8hEZrIb4UaaYMEIAV8D3EfSiKhoEP84nvy6MPQ1oRPfdM0tsAK5EKEBqGFZRjudWa7l5UYiRCIOhgAhAAYY4eLYbXc3MpZLUOtYDketxWDaMQose8knDALX/i4OmiG9D1e14iWHsQI8RisBQgpH74HktFpqCSyWRw2U1x8pkfC3no3P/YS+wlkQ2gLU2Dp8257Q5emMlzmJQQBgBKIK5gQSiEZQyqBWIy8GAbXYMooGjeMJw43U8fIsloPFKLbrt3I9z5PDz6LTVtZxWAYxgIAMwTBk0h4YEt/+REdchA2rxfHf0u3ZpDTCAxCC2NhGMyw2F0HOUoA2nXhzgM8gAENGMACPpAQSCYwaSTtO00cvq89aCqS1YCVzdvl7x8KbrmPu9JIlSGvIyzGFHSAT88Wf7qGiPiym/jOf7KMoSeP0EU/FhYwHGGOd89379+8lR8F9IwaPXrwoMFsjWVmhhCuMszMzIAU5HmytaWlYeOamEA+RDaAJ7HfJDrzeHnsoTJVHiLHryzH1XfgpcWcSEQzQDEFE9L//oSOOITXrqDjvm0zGnmNnIY2MAxTmFfEblsH+kh7ICICsx+L/+9f7k0kEplsFgylJAnBzNZaAESC2Y4YMWL+3Lnf+uZ51QlJZASgBGwIYbHnOPraCTjpUPYSCPLy53fzDX+2SiHmI5/H3hPpkRuFn+DvXs9/fpRjZUg792Mi9NjCICJKhcTdEUCWec8991TKe+SRfyaTZSAQEUBCCCmFIJJKZdKZru70q4tfARAYpANUxaJpQ+Fj6To+98d4dA5dfR6NG2m/dwZNHEXfuxn5gBMSpx0j/Cq7aY14Yp7148iFO+KmT+lwN/X9H3UAAZg2bVo2l0uVp8pT5QwmIgIJSYIECeEpGY/Hawb0X/LaEgDxOH/xU+Kv/7DkIzQgDV+hPI6nF/CKtbj6QnncEXz8J3jEQHXmFRrEn9oPMPTgs9zSCS8G7QJnG5UNeVfFzL4j0sWggnb8ZymN/7AAiJlPO/2MIDS5XFZ5HpHwPKU8KaWSUkghSIhEoqyqquLPv/9NLgj3HEGP3htTZP/xEic8gKNYOBZHNo9H/8W5AAdMoaHDaL9xqrafPXQGtzTjyl+jO4fARACyb3I5xUFpxz4D9bIZd+Irfti4i+qjjB5rbSKRGDdu/Oo168rKygQJIhJSEAkR/UMYYwcNGrilbkNnTxqQ+09jDrPfvUDE4/KSn5h4DARoi2wAJZGI88138vbtdN03zb6T7F5jCT796zWs32pUAqGO0MN9/EovEbEwqdhXYgbo7XK4H+w7os8lAP3X3c/kSZNTqVQ+yCcSCQKEEEIIBoiISCgltdYjhg97+slHGQDogH0sCPkOvuA8CKZLfsrxOAygLZgBRqoC9z7BuYB+8T0Skk3A9zzOlhBo2ILvoT5ex40pujTeGlgLXSgt9tLcAAH4CoKgGbrQPvswYOgjDSAAe02fHmrrKS8ei4OICFIIUOSJpFQEKKUWLnwFQHWZPXi6IDZSca6JzztP+D5dfK2VsSgnZwObQ3kS9z/LFvj5VWL+AvvyGyw85MMIPYJAAgCsRWiQL6AkKdCvAv0rqSKF6hTiPvsKbNGZpe4ebGvjxlb0hCAgoWA4auXa/3b16KMLIGYGsO++Mzo7u1KpZCwec9UfIiJBUkgpJcCpVHl7e/ua1asBTBuHUSPZ5ACQ53HYZs86V/oxec4PTDwGZhgGLLpy8OP46zPmtTVIZ8EiYoM4VmsQIscAUAaMH4xJY2jSGEwdR8MH8LBari4nX0L5ABjkOnEweerO8IZ6LFrB/5iH55ewtogr5M1/3w+pj6z7sdaWl5ePnzCxsak5mUxKKaPDCxBSKKmUlMba2tqBL89/KZ8PADljqqUk6054iklAAGGzOf0MMpYuuJxjMYAjbpAJ4MWwrh4gkAQBOkSPBYDRA/CxfenjB9DMKRg5AqhmSEIeSBNYggFroAAmhOAM53PsSaoqwz4TsM9knH0CvbRMXvkr8+IKjivkzC5C8hKA/kMB0NSpUwcMGNC4bVtZWRkzE5GLn5Xn+b7vKZXL56uqKhYvXuh+asZeDAGhQCKKUaRE0MJnfk2UxeQ5l2ooEEFbCIIJoQSMRVcePrD3KDryQDp0Jk0ebT0ptrfRq6vtX57iphZu6URbF0wAISwElycwrJaGD6IZE3jmJBEvN7oL2ji2EAlBB+/F/7xJnPQD+8Rijquoc1IC0H/UhBDW2gMOOBAg3/PjsZhlFkSe78X8mJTSxUOeUoBdtPBlAP1TfOB0gmYhwBRpMIDgeQhb+Yunw1jx1UttzIcQMBaCEFj0S+KwqdhvEkYOpJ6AHn6Wr/4lr91iOtII+xynIhqw4kKxhwGUCxq7hznjaJxzLMhSod7I+XZblsBvvkWzLkBLF6Q7IksA+k+aMQbAQQcd1JPu8WOxyOEoJYSUsjgrx5XVFdsaG9euXQdg7wkYsQfZgIlAgrhAH2SGZM5v1qecTJLkWd8z5LiLFiGjfy1g6C+PYvXWKAGXgKJoTIz6qnZyITVDFPwwePlGnHcb1tbJG7+lkA3dk3oSQRrDhoujZ/Jvn7RlCsb+12qMH0UAufOrtrZ21Jixra1tVZWVsZivlASI2RIJIQQRwiCoqKx85pmnQ20AedC+jCTrDnie4w8RW46a9QaeQbCZv3gygcXpl9qEBw2wxWtr8NoaFkBMggSYCx14C7Y7VKCLlSH0UYr1FGp9/P4fZvYkOuFIBN0sFQAiQQxMG/Mex1nfR7R9FCdThRAA9tprr+qqak95lRXlsZgvhVRS+X7M8zylpOf5UinP8+bPmwtAgmbsxbAsJIEAyxwAOUIeyIHzQAjPIFhlvvhZ/t8bpDbRSGFcRIOnoUXgaEBcoJIxLGCLXwCM6DuOaGYY2iKvoQl3Pas5x5JIMLncncgaJ+LwDorTO828cskD/d8rQAcfdLCnZMz3hCxMpgsSQoDhOmJlZclcLvvKKy8DqK22e08BAggG8uCAYBiGyBIbkAEbhiWpOb+aPn+c0AFOvcx4BEKBrop/rwPUl5fooiHnqwyjrhUmZCWEBRFbaxkSGxsZOyLjraADguAdfA+XAFSEAvWZ63wr59zblSz8yAEHHhgEQSzmSyFc+51EQaxHkDGmsrJ844YNmzdvBjBtTxo6jEyXIcusAcOwBAM2ha8tsQUsPEawzHzpU6zzdP4NnM+DuLf/8A5VN3tHfDhyS1VlkCCrAcEMUh7rDBavhHCn4Vu+P32kiag3Pu9LgPxoHWFEjmghpZQulHHEnaIZu2srft8Yo7WuGTBg7NhxmUzG83whpVJKKimFkEIoJZWSgqi8vHzhwoXaWEAesA8BZLqADCgHygFZIAfkGHlCHhQwBUwBEECFrNfgtKPkHoMpsDso3r/zW79XrZxAwH6jBXkUhhaarYUopyVrafFaxGUvgN6sPxzpWRE8gZgHTyCmoIryoO9HX3a38UBSSpc9cZ/pqVQqVVlZmUwmk8lkLBYrhjhEVHRL7vGuzANACJnP5w455JBkKtnd0+17vhCSBEWX2fVRCaykp9SLL70IICbo4L0tOpjyTjsI0AzDEdfVMpiIwZbYMDEbA69SLlkh1tRpRX2OsPcU7YIRF/jUDAWrnTNjxRSTf37UZgzK1M6/mfr4HtdoU4S4h3wWyTJkslACIBgL837E0mq3cDnGGJd4x2KxadOm7bvvvlOnThs9enT//gPKy8t9z3fEC/e2CRIkIjw4rnx0cBA5ZIHAltvbO3zPdwVoEoLc0VXohMfj8Y7OjiWvLnIB0LRRQAsLDSKXdlHh5IraUS6lIiYwm4C8GOav0IFBTMKa9wgdp0Cd09h/LB040dgslJBGWq+aX19q737WlsligXFX6HHCIAIxD5kMnftlOvsr9PST5spfgFwfzYIJ9H9TaFQfcq9ThM5hhx167LHHzZ59yMBBg4mE1jqTTmezue6eNJB2nsn5HoAI7PhgJAQBEXBch52Ei5F9zyMpKXI5RXABILamvLz89Tde31y3BaDJE7imDHorpAI4ytvJElwq7kp8TpyFwZagCQIvvhbFze/B/RTTeCUQGFx0FHxhwoCkL6hCWmV+8GvbkUfCaelFf3SvSF7UwBdQAskYcj044VP42ZVADuNPpz8/xEvXQSpYN0BS0AN9b/7oQwogl2kbY3zfP/XUU0877fQJEyeGoelob6+vb7DW9gmGhCDheVF5RBSoNAW4OH4qgUAQQjjKauScCqwfBzoSrg8PaG1TqdSC+fMtM6AO3sciBGcZHtiCLLMlWBCjd6zLkmWAwYyYQHcPvbKcCdGUz3twP4LgK/SEOGkmnXAIggxJxca33iD61R30xKuc8qLJ/L7xshSRPl+kAeojn8GhM8WvbxRBq/YrxJwFYku9ScQor1kUYmqHoZ1HvHdfADnHA+Bzn/vcRRd9Z/yEidu3t2zcWEcgqWTM9x3p3XU93Z0jClFMYVecoAJeCmCCcz/RN0ThoHPQIYrAFwmmKhDmzZsHQBAfNIXQyhSCNeB8TAErYDAzMRUHS62BqqBlm83mbfAImt+T+yEoAWMwsBw/PZ2IWHqwHnlDedEiXPFrW6aQt4XSQCEc9iSMhgUScbBF3IcJMGIYfnkTJZk5Tpu28kXXcKABwUSQTp5RgC20gX1Po0Xqw4mePfbY46abbjry459obNi2ds1apVQiEScSLhZ2PsM5DMfGIiGK6TwV6GCFtNzhiQsuyQEKxSOLilE3RfBLJPzW1tZFixYCGFrL04cINFnqvVWJ7Y5LnVyozsQMk2eU0bx5rN2mH/PufY+rQQtkQ9x6thg9hHUG5MMbgu1tOPMq7slDSljbm6O5IcZ8iEmjkIjhjVXoX4EwQP8KuvN2MbTK6CzlSZ77PVO3lb0EciEEQUoIIJ2DAGIeAlOM6HZPADknYIw58cTP3XTTTb4fW71qDQmRTCYjAQxHdxcFZ1E4etzhVdAXI6AQR0f+J/pf5HGo98wqIKmXCATAWptMJhcuWtTQ0ADQjCmo8jnogYwRW4pKfBbMvf4uCiEYAEsBxOmF5b3trfcQ+iQUugJcfqL43GEcdrHwhajlnBSn/4BXbrGJwuHF6EUPMfYcSf+8Q/UfYC+50j7wCCfL8Ysf0/TJyDUj3h/nf9u88honypHL94o3hgZf+BQ1tWDuq+xL5E0UTvFuByB3WY2xl19++WWXX1FXt6V5e0s8EWd275FwJHdEWRIVp9mpF0sOJnAAAkH0ARiKLocgSABM0XEG6oUVkQCHVin1wgsvMAOQh+3D6GYOmSRFg4YAmHvXzDEIYIp65V5MtPbYRau5WIN+t6FPwkNXQKfPFtd+2fkeooHWpsRXL7ZPLOJyH7lwZ1Z13EM6g2MP5eGjddjKt92kxo6mZ58PP3kIo8vGq+mq63D/o5ysQDYAFRJ7ncP1V4rTT+Zcuzz+bDvnVaskrNkNPZC7dtba22+7/atfO2vV6tUAEvE4M4QkTyohhZCSCIULSL2QKXxFfZHgZgbRFx8oJvFExOBeh0WFTA0wxoahzuby8+fPA+ArPnAc0MKC4KJmjgpL1KeNGR2rIFgLqsaSJjS2wSOE/K59T5mHrgCfnUG//SY4sJBCDgaXi7MutXf/iyt85DSKTdhirK1DDK7GMZ+WNmuZYTrtt75JwwbSGRfiR1fQ0w/glj9weQXyYQSOMh89nbjkm+L00ym30cb72/IUDMOjd11a/DAAiISQxujbb//l2Wd/femyZcWSoJLS85SUspCig4srcCI1hMJJVLikRMJltMVKYrF3QUTRfyqirfCZ2erQaK3DUAshmpubl73xBoCRQ3lSDdk1TMrxN3p/xkXQRAwCSSaPoAALDKcXX2IGSADmXZ5cHroCfGov+vOlUMJoJn8Y64Q48xL+3ycK6OFe9BDBc7QQpt/eTLMOZlNHXopBNmjC5z6LIYPpBz+k+fNs/2pkC+iJ+ejpwonH0Xe/yfkGjg+mhx/BU3NtWaw3rXvnKf1/H0Bu8uHqq64+++yzV6xcWZZIuMpxLBbzPMXMO3iWQsoKEr0Mq+hUKqq0UDEkiRL5XtSIPmADMxtjtDZaG8sWzGEYVlf3mzvvpaamZkDMnMplAnkN5SEqZRfqLVRsBUnAB2LMEgKEGL2w0AA7r8h8e/REazcCHDdD/OW7SCrOM8VGc5rl6RfwAy9Yh54daoYERUh4yGbwi2voyCMRrLAqDc4SDYDwEHTygQeJieNwyVX0yNNcVg4G4hLdPThklrj5etKdJlYlFi+ii68xnkS+j0TabhMDSSm11l/4whd/cNnla9eui8fiADwlfd8jIVDMuQqnlLv/LbM1RkrheZ6nFLnduO5hjvjZ1+sUCkvMHIYaYGutNkZr1xkzzGysZWsZyOUDz/fmzZvr4uLZk4EesOwVEIoQJEASUIBHIIYAC1iGSmJLE7+xGuKdBUBUwIEv0R3g1Nni998mn22eERuLxlZx8rftnNf6+J6Cf3D3QzyG7gwuPVuceSaHa6F6iImpC5wDDYBMUNDO1WX2dzfTpN+K62+z8QTIYORw3PozjhkmjzZt5rO+a7tyYILu+xS7BYAcr3TsmLG33XZrfX29Kwz6vqc8FYUWQhQPKTCTIGstAxXlFclkmTGmvb1je0urS6dtodtVbHs5zDGzlNJaq7Wpqak1VutQu94qW8sMZssMa9laY7TJZDIvzHkBQMLnA8cAnSwkwCABSGIPQjALhnRujYvRL2tGFb28iNvS8J1s2b9zPAA8AQH0hPjucXT9mbDGBj5io3nxG+Irl/DyLVHUbIuLfDlK9RMe0hl89ghx5fegt4BaAQEyxGDKE9eTGgZZzUEnSYuLvo0J49QlV2iS9MCdavgAbXLoYfH1i+2WRog48rk+e813FwC5wPnmm2/2/Fgm05JMJv2YL4jYpcgkhOgt0JMURhvXN136xtJH/vHIC3PmrF+3rq2tTRvrgNIbnRRaWi7o9j0vl8/PPnj23+6/v7u9y2kqsLXGOATBsrWWjdZCym2NjcuWvgFg/EiaMFCYdVomCM7fKCYRXUIisMNN9HzMBJTRC6/yOz25CDGJvEbMw2+/Ic46isNuSwMotgfd9wDOu9p2Z5H0kA16uw3FirMvEeQxc7L45fVAG1MjiBnGVRnIWPb6i2efFG+06m+fRwiQb7JHH4MhteLK67ipEaPGCh3wt76DRa9zLImefKRz9R5UPtV/8fAyxnz+pC8c+fFPbNy0qbKy0vNkMcMCQUQpVhT4GmNqa2vXrVt79TXXPnD//fl87p0/V5bIMs+aNTORiDduy0uhGBEJhC0ba5mttRwEQXW/6kWvvNrR2QWIWVNZJThIsIwXyDSFcNflcSDuPdoIKg4dYO5ii7ctx0W/Q8AXyGiMGUi/vwCHzeB8GrHhxJW46nr89LfsCSgV5Vy9hFeKKs7aoKaa7riFqpMcLIeyjqcLyyABr4J++7C94g9mexbr6+n6HyAWo9w2u/c+8vYb6OKrwi+0iDde4/uftFWV6M5GA9f2PbXt1H/R95SVlV151RWdnR0V5Unf97iQYvWp60SNBm30gJqa+/563wXnn9/S0gJAKcXu7HkHd42LjQ448OCWlrYgCAUZgJ2WlIuDHJZy+dzwZHL+/PnugP3YPgZZQz5I9JliFxHRpnc5PAEEy1DltLqeV22CpLeMoN3DfQm2yGicdKC49VwaWG1zIccnia0NdM537aNzbbmH0EDrHVVgXLfLLf6R+O11GDPShsvgGTAxmIyFp5iVvOS3uOEhMyCGoUncfr/d1kh3/gLxMoTtdsRg3HW7vPEW+t0dujIFrSNmiuX3OOSq/kvuR2htvnjyyZMnT25sbIzFYi7Z6m2I95IMyRhTM2DAH+6442tf/aqDjiOFvXOwGmsHDxo8dtzYtrY2rQ1YW8uWbZGMZgwz23w+1FovXrwIQEWKD5gg0GNIgYqcG2ISYAEQMfWpxhCsBvph3jzOhIhJBOatW6QSWY3qBF1/Kl14AkBskhQfhL8/iYuutRubOeUjH/ayiLgPMUgQlEJ3gKvPFp88loIlVmZc446MJS+BpnaceYt9cjFXKrTkMSKOy74oTzrIeluZaoVMWZMhT5jv/0CMGkXf/ylnw/fIF/hvAohAxljf988799xcLud5nutV9S3eoJB1aWsqKyuffOqpc77+ddeif+fQKYbqxpgDDzywsqJyXfN6pZTLwoyLgCJKI1trle9v2bJl+bKlACaNtsP7kdkM4RV1XBlE7HKuYuxMUcGAGPDpuUW9FI43Rzy+hNHIahw+hX5xLk2ZTPm8iQ2mvBFX/BC3/NlKIFmYordv8Uusxsj+OPtLbOtYdpPwXAeXVSWtqVOf/0n4+mau8jG8Rhy+H8460k6eAORhs6BGcD+ifmwtdLP94hfFkKHy8+drzuxuhDIhhTHmkEMOnT59eltbmyOnkivk7MgZZkYsFuvs6jznnHO01sUu/Xuwgw4+uKOzK5PNxXzfsgkdgowt6Nghnw+GVFW9tmRRZ1cPIA7dm4nYEqQCu4hMRFVIRuEUI7D7qy1UGWUyYtEyjYJoZu/rBZSEAHIaA1K46lRx7lEQccsxig0XL87Fd35kF67mlAdtexMu3oUrhRTIacyeSYOHI1zGqqD8QjG691/2ol8H3T2ojqEjj28cRj+5gLDZ5puM8khIwZa5CSIQVMskGZKGDmYSvU343YxQduKJJzqPIvo00vugh4gQhjqVTN50002bNm5USr1b3+PMGOMptdde05uamq21uSDvsGO0I0obBhMol8t6nlcIgOjQfYE8wwPcHA8x77T+VMD5pGiKo4qWbrAb6qFoBw0XKaAIOQMBnHo4XXkyxo1iIwmDqb0dP72Gf3UX5wzcsbVLx7PD0S/AwNixEtKSAYPZAkQMrKwT7Rm2zMqi3MPP7jG2W1z1JelJN/zDRIAEtzHHhD/UPvccf++n3NYFJRHivW9Z+E8DiIiMMalU6sgjj8hmc0opd3r1aY9GD2PmeDzevH377373Wxd0v+dS04QJE4YOHbZuwwYppM7r0BjsQMVnAD09WaNDx2Ed2I/3G0fIWBHru96dIz0fikoxUQ5GbBlcQXNfR2gRkzAmYqNKQs5AA4dMoStOoSP3BySjgmWS7n9MXHWTXbGZkxKeQjZ8R26AAQH0LwdCYmNBJATYMge45jR5+pH2/F/j+de4PAYJ/M8jtiNNt31DQDMzkyCyZKqg9rBLXhUnn20yIWKqt7G/ewBIkDBspk6dNnLkyHQ67ajyVEBMH0oPW8vl5Ymnn3l6y+YtDgfvGUAzZ85iUCaT9ZQKQm2ZoySMwWzDUHd1d2dz+YaGho3r1wHYayIPqCadBimQZLiSj8OQa8GJ4hwyWwYESPGLhQCoCJ0QmDqSLjkRpxxOVMbsM9XSstXyyp/bh/9lFZD0EOh3wbp3d1h3j+WIGBX5bmOYs6a2gjozANCVxYgBdNEn6NSDGKElISAAZhMnNYaam/C179ishfCRDSMO0G4QAxWaoASL/WbMUEqxZZI7Hlq9rMooTZ770kuObPreAGSZXQDU1tamdejCZ2usqzAaY9KZTHd3dzabHTVq5MqVy7vTWUAevo+FsVZAeb0eKCpJEbsSIgOWWSlSSSgfdRuwcCl7ApKQNQiBScNw4fHiy4ejrJKhGLXU3Ew3/Zh/fa/pzCHpITS9Dc53fgUZWLWByYNMEdLMsCBBEqoMZ1/L81ZxvwSd/jF8+wQaPgTIsNVEgkGwvqQ9bDags7+F1ZvYiyMbRAn8bhBEi0Jk4Oq2U6dNK95Q5I4wLtac3RiOy57s8uXLuZeG8+6rTcaUl5dPmLjn1vp6rS1cx8LaMNDZbLa7p8daI4TIZnP9+1U/++SjAISg2fsSsix8kFfoygqAwERMbEHEUHGWSbJZzF0q7nuSH3rWNrciZIQW+4/FOUfTSYdRqooBxkDRncbv7sAtf7J12xEjxGXE6Xm394Q28AlLXkdPq0z2MybDrvasquV3b7H3LLBf/Rhd8BnaawwjtLqLhCQoMBhC8CBWVXTRN/nJBTZZhp5cofqMDz2AlIC26J/CoGpasdUCGD1qFAoDXL3dc44+u0wnCEIpc+l0+v8SbzHzlClTkslUR2dnzI8BHARhOp1OZzJhGDpAs2WlZCKRWLJkMYDhg+3UseAeJg+QhcNLQDOD4fkkywAptmzBQw/z357gV5aaoACEj+9DZ30Kx85ArIrgARWc0+LuB/HzP/DyjayAhEJoItLWu7pyEXOfkfCxdjM//Kg99RS2rZA5yHL+1X32haX2X9fQx6YDoQ17IBSkAlyeaMhUwxvCN96AO/7OqQQy+d6ZfHzIAaQktMGs8eLk2fjx/QxmIUR1dbW1VhDtVC52/x+GOgiCTDZbXl7er18/ovc4P+kOvv33n9mTzoA5DIPunp50OmO0BsjFzswc6Hy/ftWZnq61a9cCmDmNyyvhAiCWYIJheBJekuCju43mzMG9T/Fz87mhLcLAoAocsz+d+kk6dF+CtMyMWpHL0j1/59v+wq+uZidsqA3y/4eI1e1k0QZS4qY/8icPw4DBhO1YtIyljwXXC5JW94AkSd8xlRiCiEmXszcWD9xLV91iU3Fkw0L1+X25vh+47zE4aQZd/QU67ue2udMRmvxEWRmzRaF5XkzCjLH5fD4fBEbrIAhANG3atIceeui9YciFTfvss2/jtm1d3d3ZbD4IAjf4Y6xx6bcgYYzu16//0qVLQ20B+bEZljVbBQgIAZWCjFHQhQWv0kNz8MQLvHpTdKCWCUwZi88fKk6ajRGDLGJAnFHBnZ3ivr/iV38xr69lOOjY/xN0+vohzUjF8MYmfnGRPOFzHGoeM5xmjGRoDnMQHki4oj5bAixMHN5YWrQA513NykfeQBuYD7+4AgEkoC2+8yn5s1PoiJ/odY1QkrSB2yHgqsCF0gozcz4f5PJ5HWpjjdFGh2br1oajj/7MT3/yE23Mu42jXeY/aNDAQYOHzn95oTGhm9hxv8TaqKzDYGPMoIG1Dz94H4CyGB2yl6S88SuAJOkeLFiKJ+bj0ef5tVW2WIYaXUNH7oMvHobZ00mlLIxAXCDFW7bRX+7FXQ/y8joLICFh+P2BTt97sjWDM48SR30StpOVx1WjEWyDDCFlgeAmAJBghHH4o3nrVnXahbo7y9IdoO/TZiCX5qgPCD1O5u2qY3H1mXTr3/CvlVAymrLL53Kdnd3uApMkZoRhmM1mgzB0ZRkdlYlNe2Pn2LGjf3bjjRdeeCEAJWWBkvyO2m3G2P32m2ksd3Z2VFRUWGOYYdkWeImODA2plFRy2dLXAUwdbybtpcJmenk5P7OInp5rFy7nsIDb2nIcshd99mD6+F5cMzCicOQZsoxXN6rf3GL++rhtakccSPqFlQZuiV0fF4JdbTUAoinjnfYZ7MTwEoS8xlGzxK0/EnEy1jCImFkMJJ2ASENqdiIhVrEtJ38kNTXgpK/rTY2sYsgF70/c0/e1fCAAcui5/iR89zhavdRc9SAEuQUR7DpT9Q0NM2bsw8xBEObyuXwu0FpbZqNdlm211lprZl61as1Jnz/Zj8V+9MNrt26tf7fn1777zmhrby/2QNxQc1RTYLg22PBhwzra27ds3kJEyTK+/Ab9z+ewfB3rwkxXdRkOnIhjD6CP74NRIwHfIkRAEHEIn6WAKuOrLtUPPBe153MAgg/ErzPAAj+8WJT1M/lt7MUIDCKhBKthQADkBfIMwagkVOCNRXT2xfzqGk70Qc/7q4T3/gPI5Vw/+DS++2kgoJv/xe1ZVgUhSHcSLV+29PjjPpNOp/P5MNQazFqbUGtjtDGuVGPc18bYBS+/MmvWwY8//tQzzzwzf/68urpNnZ2dzLYPUwO9JOnCaCrAUsi9995n5Zp1MT8WRaFR0x+e5ynlCSm7Ojs7OzsWLniRmX0lnnuZ//Vy9A7XVGDmeBy9Hx05BWNHACmAWTOYIZJQCuQBioSAZb7hEvTvJxoaQRbaMlM0Ymw5op/uTJYojhIXvyjo1UdcEQMhsHA1t3WBiuPrDEk46/vmjh/T1ElkckwWKk6ZwHvovmD6JBqxB6kEAkMbVuLBx3DH3aY1jbiPbNArgva+nzbvK09DwFh8fj+67xtk89zYRZOvsV3ZwltT4JEdeeTHH3ro4U11m6SQWht3ZGnH0nCw0UYbwxF52WRz2Zgfq6qqKi9PCUIYBsZaR2eWQqA3srGWmUBah8yslGpobFq+YlUs5gEgkr7ve54Kg6Czq3PTprpNG9Y21G9ubmoMde/RMbwGsyfSUfti9mSMGAzEAWLNsAoyDuGBBeCUfoWjChFbErCICRgZ6de5qN/20Rzj4ihRnwXjTH0qwdT7nwxDUC4rx38u2NIUVdEipR+JrMa/ficPPRg2Y03IKikuvJJ+/5AZUI5+1ZCKgoC3NaM9QJkC3JaFD0zT/v30QIJgLcYNxK9PRtBt/UrxzEJ0ZiJUFU8WIpo796WVK1eVV5Sn0xlrbRiGvXAJdQSmQrucmQWJdLqnra3VWEtOP9AYx6JwyZwxJghDthzqMAhCtoYd4RkilSqPx/0wDNva2jesW1Nfv3lz3camxoaeTC+n0VM0bQSOnCo/NsHuP4GrBwAKEKwFrICMQcYgJVhGIWoEBMscgg0IbCxxJxOHHBbqg311DwufqZCQR6IqFmwjP1QMi5hh8vBq5dy13Bc9TnMzE+J3P1aHHW64mY30/AF86bX6Vw+hNoWePNq2RMV3pVDmI9S9TLEPSMNVve+H9E2fE9UVnOki32LeeruTAqSjuGez2Tvv/OOPf/zjRa++5inPnVZhMXiOkGPCUFtriSLeoFJKAdoYWCuEct0Fd+QJIZSUeRMSiXg8LqQUhCAIWlvbNm7c0NS4dcvmTU3bGrp7+pJfaMQAMXMMDhlvDxzFk0dQrJohGRIhMXskE5A+pAI7QnSRqaSZjdukSrBM7NitJCzYANZpOjMsseW+E/UFPV8UvgnACTMUnJMbWSS2FhS3Ly42LqBkE42f9gT41qnia6dKbqet9eaUa83gAfTY80h46MiCuVAxZ+QNWP9fyWL/UQA5N3P4RBw9lcMsx3wC0NS1ixdgrRVC/PGOO0455cvl5RWNDY3xeCwMw1BrrY21JhrXMoYd2d1VbArUL2OjwXRHaHXa8pBSSGWY0j09nZ3tW7fU1W/d0lC/uaW5KZ3N9wVNvxRNH4oDR/GhEzB9pB1QoyJhH5/zxDIBESPlMzxAARKQLvsHNKCJTUFStXBfE7s5I9ddI3KJExMsky2mUugttPNOqkGFnc29g64QmojlS68ZgB2N1VfoCXD6Z+SNVwnTEtpueeH/0ItvGAHEJUJT0FrYsXL9n2gzvL+/7txDBRTbgCxBKjGkggiGdq6oMhFlspmvf/3sf/zj0a7OjpbWNkf3KULEGrbWAFwkvaOwA1cQKc+TUhpr8/kgCPKdnR11dZsbGrZua9ja2LC1s6M9v8NMjShPYOpQHDwGs0bwjKE8vIagGNZxekL08/JWbe/WA/tZESfyovMrStUMcQiEDA0UPIrzNAU0cCQzZaMHFPRfaAesRB/UKy2OPqM63MuHYkvKo9Z2Wr0++pavkA7x5aPpd9cZzpIMxDk/1n9fyJUx5HS0coV3a6FxIhiLyjIcMIphoDxoAwT2SzPwqznRA/rWM6y1QsqlS18/66wzfvvbP2RzQWNjYyKRQDQsARApT7lsSghJRMaafD6fzWYzmXRra+u2xoambY3bGuubm5s6O9qzuZ3yZjGgHJNqsf9ozBrB0wdjzADABzRDAHFCTEBjW5rmL7Vz1tunFvPRB4gbrkGYtkqCGWQIBhwSORVf7c4mJ2VXFLejAnp6WX3un1GUw31iIBfD2sJol5NniGL3QhTkmishYSgvWmWaOrjcQ3eIwOCqs9TVF5PNa5E3F11Pv3+akx7SwQcb3/wHAQQwMKZWDKoioy1J8iSHWT54El1xrPfDRzTASkQBXYQhYzylnn766c997oQ/3PHHEcOHrl23IQzDUBtBzNZmM7nOzo6Ojo6enq72trZtjQ3NzU0d7a2dnR093T1m5/dMlMWwRz9MG4K9h2DGEJ5Yy0OrCXFEEgceECP4oiuLtY1yzhp+bpmeswzdAdwI+4/OlfCJesABIQSHgAbZSMWXLMEUMVRUCC/ITNmIUQAbCeABBSF6jr6mwttkqSjSACoKQveSrMkykMJzr3JoYS2mj6MrL8BnP26QI5GVF11nbnrYlnnI63et/vFhP8KMcQOBhdXr0uocrj1BVMZw7T/QlYtckYyG2mGN9pRcvHjRMUd98oQTTly1ek17W1sun8vlstlMJpNOZ3PZfC54i8qpSMYxogrja7BnLe87jKcN4eGVlIgDDIQMBiQDhDgCIVe30Px1/OJK+8Iq3txmAUAmDz/soDUrX9/W1JTwae/xITpBaZBhDiMcsKXIFTGTJXZXzBTDGoo6nE4wmiO9RFeXKjb5irrhvTP7tMOmy4guTwCYBKQApHh1tZ0+DmefRF/+rJcqN8iZ5nqc82P70Dwuc8T7D8G6wvdtgav7LQkfy68VI2o4zMFTIJC1bA28GNY1id+/xPcvsutbdgGFtyXGRKy7qjIMq8SQCozrz+MH0sQaHtUPQ8pRligcH6ZwIngAI22pLqMWbLIvrccrG83yzdFvq6yunTRx3IQJ40aMHHXI7NmnnHxSU3PL7Gny+d9azjKFvQdW5IEK2XgU9xgq+J6CyKY7xbi3P0G9yXrhgKcCaqhQcKLoc6QvJKg44CErsDKHq/6Au66DH2eQhKUn5tiLfmZXbkVCRXWdD8n65vfHAzEgBTIB/udJ/OpsEnk2BkpBCGK2QY7G1vJ1J+HyI2lJPS3ezMsbsKmdt3VSJnRhshBSCMGSkPRQHuPqMh5cQYMqMCjFg8t5UCUNq+QBCcQkIBlRLQjWEgxDRTSi1rxY02QXNYj5dXhtq11VXxDoEfE99hg8ccL48RMnDho0NJ4oC0Pdv3//RYsWNTW3AOKAqRBKhj1aMUVC9Mbhg8mgoMZacEsG6O3JFYfwuU+fq0AwiADkqtFMTmdPFGTNBApj0r20a2tJ1sh5z/CMccYfJDIbsXAN/+p+fuBpa4CYRO6/uh3sAzzC3IasXz9nayvENZ8TMJYD1hZsISV0yDqLZAyzJ/LsSZHIss5TNiAnbECwQpAA+8SegKvHRPQFCwhGYastCFBu4wnaOlG3XaxvF4s22yUNtHIb17dxQZaH+vUbMHr0yIkT9xw8dER5RWUiHnOVplwuFwTBkCGT5r70nHvkrFGG24EcsS3WeBz7xi0zANuoGcHFWk5UO45gU0yiORqn5aLATIGEX5gKor5E/cLiH4oYjxbMCfHGeuMZXPdzPPAMXl1hLeALAAjMh25v/PsZA1mGIFz7d/vSOvH948VhY+ElLTQhJIRMEtrCZtiYiCMqwHFJIBYAMbN1dyZZy8ICuuDbfYIgaKTzdluG6rqwqgnLG3nVNl7bjK0dLvOJLJVKDRk8aPiIkSP2GF1V3b+6X7XvqVwusFpnMsatcpJSSqWU57lNcrXVNHuCpE7j5Ys1noK/ceWfYr5N3GdTN/dqdIuC3gK48HVhi0SEHi4eUkU8FU40RDOnAnCaH2wWv2HnLnfFbHgEKRB++KDzgdSBLEMK/Gu5/ddy7DWSjpiMg8fRnoMwKEVVMZayOIqH3uJs1A8qNIwsp/OiM0ttabutGw1dtLkTG7bbda3Y2sHbujgb7BwiVVdVTZo8adToMSP2GDli+B7JZMqPx7Q2WmslpePDKyXd7KJSCoCUqrmpae2aNQCmjuRETLV1CNF3g5fzMa53wYUiryiyVQrOQ6LA/QMESBYuc2GEPuqDCZACqYJ8Je3QUi2MKZJl9n3esBFL17MiCAlroe27lnr9D8fR779JsQORxfdQW4FBlahNUWVClMe5TEEKCAG2sBaBRnce6YB6crY1wy096MiiJ49Q77rmJKi4648YnEqVV/frT4BrgjBbx4Z2AuNcDGa50L4nEKinp7uzs5NAyQRXxKOkWhBxX6IOFQaXuSBcxYVmP7hAKNqlb+hbWXbLTh1EIkQRoq+LsbY7+iShJ8etXf+1DYQfCgAVe6vCORf73n9D31U3zO8Pla5kuweAdniOwirQt3nK4g1ZbAm9c5HT98a7L5Ibid7PF/t/hzhzCUBvCyYwhHhLRb6iwuF7nggr2UcFYlKU3uDd2+R/FIsEJZEqAwNHzqDGNgThzr6HiCorKy/+znc6Ojqy2WwQBKWLVLJeZ/PTc8QjPxU//grxc7T+z+qnZ8uE3xspO62Fa66+JpvNtra1feITnyh+s2Qf7XOQQITqCrQ8qIK/y/wDIn8v8cOCX1CHTicHLzfpPHDgwKamJmbu6OjYY489ojVeH0oT4t990C6++VZvTu/HbnVlxX/svWbG148T/auM0KwEoGCEfX0FL1kbkald1Pztb3+7traWmefNm7///vs7itm7BKvbJCfezZ8nlVLv1tVZ++8+eBffJEDJnYXYdvgohchvvsPAKE/SijvkkDKjAyiPjIHqz8dfib8/z1KCWTDz6FGjX1m0sKKiYvPmza0tLR0dHV865dTurs58Pv/OoVOUwXP64m+fxzkF+76PcaVql+S/jaJe3MfwIVAyuguJ+lx47tWqLpYw3D+DEJsbkAmif7qHVZXD92AMBIEJ2TzSmd0GQP8JdQ4poA2OPxhDB7DuhJAINfuD5FOL+JE5RggYAynJWnvttdf0q67O5nKZdGbYsGHPPvvsGV/5yq233hLJT739sxQWrA7o33/s2LH19Q1btm5BYRLt7dF24AEHHHrYYXV1dffcc09fIT0iwWzf9EQwBp/7NN1xG+k0pOCIndE76QVE6wTZDcGyZRCEoLyhui1814O46Q+wmgPG6BF47l6ViMtsNk8kkjXexZcHf7yPnShFCUAAYCw8RecfQ5y3kCAJQejK4fJfWtdAcNd+xoz9vvCFL+TyeWvM0GFDlyx5bfSo0UuWPJDL5d5eXrOwa8xUVVWddtpp3/rWt/bYY4+Ojo4bbrjh9ttv7+7ufjOG3HeMMTNnzvzhD394+OGHu/PrjDPOeOzxx0aMGNHT3f3ss88+//ycN2PXuZOPHUReGUTOSlFo5pJTKywo0UWPZrZgAUEAQQieNJp/cp03biSfeakGMHuWGDGR0RagGmCLhF2zjgC2H9n6VzEY7Jt8Hbmv5GdU8CD0Pyl8lPgV+dtLo9iZCnnWAw8+yMzdPT35fL67p+e++/56551/Vsp7+yBaFPY+febYY1etXs3MbtI+n8sx8/Lly6dOmYLCFl/0yfU8z7vuuuvy+TwzZzLpTCbT09PjhhWLdtNNNwkh+v6sO5XKfFr+rLR1CNZAr4VZS8Fq5FdRfhVyK5BfgfwK5FYgvxK5FcgtR34F9CrSKxAsQ7iMgjcEr6ZZ00HAnbdI2yiyy6HXkt2E9c+jvAxEECL67L54m3e7+Jg3P5LeFMXLwue3+hD0X4VO38JgBA4BAL+7iPh5EfwD+gmyL1DL03Ls8Ojluct5xOFHaK17enrSmTQzv/LKwsWLFh99zDFvn8a7S+v7/h//+Edm1tr09PR0dXV1dHTk8/nOjk5m3lpfP3ToULdPs/jbhgwZ8vLLL2tjurq60ulMJpNJp9PGWGbe3ry9rq6us7Orrb2dmb/85S8DUFIVswEA0yaKcJ20K6FXwayBXS14i+B64q3EW4m39PmoA9cRb5a8nPRi2CVkFlNuHvEq+Z3TBYAljxBvQLicwmXEdfTXm9+fC+hQ8h+Ii9+3qQwXyhiG56G6ijo7OR9Ef0ptFR0zCxyw8MmARbn440N23RYoCWMIgoUQV151lRCCGToIW9KtlVWVa1avfvzxx/sGxbsMeoYOHfqnP/3pyCOPzGZzYRgy20SizPe9+vqGVCrV1t4+dMiQc88997LLLhNCSgljzPjx4x/956Mgam1praqqzOfz8Xjc87zX33jj4YceuvPOO4lo8eLFLS0tnvLOOecbd999t7HR3+Daw9P2hIqxTpOQDANSfPfdtGYjeYq5QKcngtPgVYqMxsf3w35TiXNgywjAmjIZrqrExKFAB0mLMGBIsfB1EPHA/lSRhJNWBRCEXNew67bP0EFIJiIWJBHSOWxtRDF+GjgAg2rI3clC9PbpijzsgkhTlDQwqLOH1276z+4Lc0GlMfB9uugkfOUoUR2TzW3hzx6ke5+1+RDHHUSDhnC+CzJGXgKtbbjxf5kI1kai458/6fOHHDI7nU77vt/Y2AqiMAhvvfVWa8xbuR8HrFEjRz319FNjx45taGwsS5QpJVOpyuXLl99448/XrVv3xBOP53ryuVx+9OjRAKQQQRiOGTP2mWeezeayYK6srMxkMlVVVY2Njddcc+2df/5TLpsD4Hted3d3V1d3LBYfP37ckCGDt2zZSkK4nWIADpoO5Jiz7Age3SEuut42tb7VO8QAtmwXM/ejsM0oRZ4FZczLb/Ch+4l4inSDIQnFQDfNX2KZ8etrxVGHItvN0pOxJL20yBz+ZUM77uxhRr9KvHSPHFpDOqQwr8tqxG/+QhdcpbXBQfuIi87EQXty/yrHK47G+CMqrWMvUa8yJQBtyK+mex/GyeeZvtPoHyCAHHiNwcB+dNYx+NJs2nMoOxJU7RD86fvywhPo3JvNp2cyC4gYWDJV0p1/420tkBLWEJg9z/ve97/ngtwgyFdXV7e1tS1YsODZZ599K/fjQuBhw4Y9/sTjY8eO7ezojPkx3/dzuewll1zy61//uru7+447/lhWVrZs2fIZM2ZsWL8BgGUuLy+///6/DR48qKmpuaampru7u1//fo899vi5532jblOdOw211iNHjqyqrm7ctq0sHg9DbQrvJQHWQCocMBVoBXpgwapMrNhArR3GU333gO98g+09VSDLHMAtgu1sE8s26NNPJOTYBJCSpI9tLXhjLVeW08wp8HJGEUxgVYJefU0wo29eJgiGMXk8jaxh22M8Sb6FDO38RWDGKceLP14nvLxFB5tOQwXfwwSSIIVo7paiLURuaoQMAPHyq71X9oMFkBAR0ef8z4tvniDHVmiwDfOwREKCQdxl9hnN/7qRpE8IIRSTxy2N+Nmf2TlPKYU25vTTT9977727urvZspCCmZubm+65527zFu7H5VxlZWX333//hAkTWltbAVRVVa1fv/7kL33p1cWLAXznou+cccZXHn744cGDB7e1tf7yV78kQGt9/fXXT58+vbW1tbq6uqura8CA/rfedvs3v3khW+t2uDiFq099+tPlqVT//v0haP36dQ0NDW5g3b3kMSNoYi24jYlhLVBGC5bBMiTB7JJapsGg6aMtupks6YD9FJatRRDS7EkWLSzdGJpHr62yXWkcNpMGDiDTBgbYCGRpzqJo+HmnW3fWXmDLQRaeB2E5aBVzXuYJY+iPVwvVYIKAlSRm1kxCMDulehmlOAziwnCjo/kLC+6gl5dE66o+WAA5F9evAndeIY45GE3rTCYLPwbyICWrMkIZwTJyiFOk1W0te5Xyd3/lba0sJawlY20ikbj00ku11sYYa2wynly9Yc28efOfe+65t3E/xpibb7555syZrW1tbLmqunrTpk2f+tQnN27cBOCC8y+44Wc3LF++fI+RIydPmnTCiSfW19cDmD37kHPOOSeTyXi+393dPXBg7W233XbhBRcIEiSE1tqJplVUVJx73vnbW1rTPT3NTU3Pz5mDwmpOFwDNmoKYQpCFUuAQCPHMK9ZVmd/KBtbwnkPB3UxMVoMlHnvZ1PbD5MGCu4wghBpI4ZUVIMKsqUyBsT1EYMWcCcXS9Qz0ZX5HF/iwGYKyVuRh8pA+bWqkrU38u3PI6zC5NvgxUAilCHECCyiGh2h5g3S8bMGBtU4rwkIKqt9OK9YWRJc/OAA5ubHB/fHkjTR2EHXU2QHVLDyyRLJaQvPcpfbllVxTQdPGyPGDjUfMDOVTxzb+5b221/1oc9ppp0+YMGF7SwtAUsp0OtPe3n733Xdba3fpflzgfOKJJ5511lktLa0uzNywYcPBBx+0ffv2Gfvue+n3v3fCZ09YtXothNp7+uSrrrr60X/+0/OU1uaKyy9n5kwmGwTBwIEDH3744QsuuEBKyYVtBw4lV1x+RU3NgLq6upaWViXFPXffjYL+kHtbD55GyDA0mCEtZTNsCJPHUVTB5l6lYsedh8AlZ1KlQJBj5UMAlMdDz/P0PckXHGYhFIRmBDR3OZhx4GSJDkMZWAsVw4p6W1cP6uMVXPiYSmHKMKCNlYHRjDi98BqD+MiJ4Fb2QAiIFRrb6dI7eOM2dn+S6KMlI6W4/QoxaYAJMwBDVGDZetvZ3Svq/YEAyP0d/Svw1M2YMoSatvPAfpzXpCTLKvHEAnHDneaFRdBsAfzPuTz1y6TTFoKoDH9/krduc4xpMsYmk8mLL744k826hkNZWdm6dev+8cgjCxe+skv345L2mpqam2/+RU867c64skTZD278/qGHHHLa6ad//BOfiMdib7yxlIFRI0deeun3rr/+f2IxPwiCQw857Igjj+js7DLGJJPJLVs2n3XWWa5IWBDUUVrrj3/8Exd+88J0JtOyvWXc+PFLl76xYsWKYhnTWCiFWeMJ3SwZMMQML4+HLyNBRJKKPEo3vkxEsJCCoVk3w/cQhuwlxZJVtLLOfPV4IBvNgXgSre1YtIJjPqYOsugAWZAhxGnROli7iwBo0hgalrS6GeSDNAB6ZgHGjqQ9BgneZkjBhPAq6do/8l3P7BoO5Unb3yN0QzCMBhgvvcpRcGI+GABRQUXqj98XYwdSZwcP7G+1oVglMoYuuJbveCQAEJfQBpeegktOZptnKQFmGHnnY9Yd3g4fXzn9K2PHjmloaJRS+r5vTDhnzpx777v3rZuXFsDll102bNjQxsZtvu8TiUwmc+01P+zXr186nVmzZm0qmRw5cmRDQ/3pp5/28MMPe55njGHG8ccfL4RwsuWVlRUXXHh+S0uLlMoYXUTPpEmT//znP3d19zQ3NWmty8oS3734YhSYr+6+HD0C4waC25gcYR+gPGSeyamVFed/UJC4Z7dQkqTkfEhKsga+8wcWArMnARkmAQaQpBVr0daJfSbT8H6w7UwegQFFC5bzLnOXWXtBKNKGhSZhWefx0jL+9GwiwdpEdaAgK557zbjiYd8TVghYS4fsTwOrSTcY8iEtYGjuG+/u/HrX3XinnnnRF+kzh6GjjSrLbaChUtzYRZ+8AHc8wlLC95Az+MGZ6qfnyVwaQpAxQnr0+jJ+cQkDsByFGhd956KenjQRaa1TyeRjjz52991/aWxoePNuHud7JkyY8OCDD371a19r7+hUyrPW5vM5Y21ZMpnNZqUUQ4cOae9o/5/rrzvggFkOPWEYChJSysOPOKK7u0drU5ZMvvDiS3f/5e6ik3PoGTdu/OOPP55KJXvSPZu3bG5vazvjjDNWr15d/GMcPmZOEfE4tC2MdAkYwBA0IzQIDbSFNght9IW2ZAESEErEKigU9OXr7XOv2z2G0p4jBEKQgLWEGOatBhEOni5kggzIpV35LF5etnNU6y7wzD2BPAsFEESCNm5D/XaePYmRZnbSrTGsaeL1W9lYaB2pxkbasQxjefrEoioISUVNrfT6Gsa73L2i3l3axRg9jK46UwTtdlA/bUB+OVoDcdSF5rW1UUs5CHHV6XT1N0RHg62sYBMCGqigvzzN2jgmg9Raf+lLXxo9evTWrQ3KU3Hfz2Qyjz762MJXXtll09TJu9bX1yeTKT8W7+5pkVJJIfv176+1zmYz9Vvr58596fEnHn/yiSez2awQJAhhGO6///7Dhw+fNWvW+PHj29raiFCeSt137z1O7wywAGmtD5g165577+0/oH+Qz2+uq9Ohfm7O848/9tibm2iz9yaEXBxgllLIZEHmsy+hvq+SLwuEtjstXlwirrk7fGUNBGHyaJSXQbeDJAQASy++zsw4eCojywxYyzJBda20qQFSgCha3eqeI5WkGaMJnRYga4EyMfdlADhgokTeCMXGQJXRa3UMRszbuagjBITFzPEWaYaAtZApen2FaOswOwnxvJ8AcnHcVV9BecJ2b4csI5acg/jcd/m1tYj7cBo9N3yDLj4eW5bp4VPV4sWiX5xHjeRsl3pwjnb1UmtNIpE4//wLulyb05iyyoonn3jitdeWsLWCyBaHJVxDXAi3C7ynpycIwiAIrWEhOJ/P/+iH176xdOnKFSs3bdyQzeWcr3IhS01NzeWXX37w7ENWrFi5atWKbC4XhloI0dPT89KLL7o9ZdpaAGefdfb1N9wgpezpSS9ftnzN2rW+px579FHsOLZhDKTE/mOBbgZgLak4VmzFDQ+xy84I7GRZJRWWfrDrJfP2Dizbore0AkDMQz6kA6cAObYMCSiFjm68vIqVwtThQJpJEIOQFC/MR25XTJbRI8SYodJuCUgxDED2qVe4dgCNqmXuBLm1v554ZrF1Nd439bcRi9P+EwkZCMHGMnx6ZaUpUifefwC5w2vccHzuYNgsUuWktfWqxTW/xPOLbSKGbB5VKdxxtf/ZWeapZ3m/vfDIs+bJOfSTsyjM8kvLzfqtLAgkBGtz6imnTJ48aevWeiFELB5vqG+4/vobli1b5hTsI0YY4JaamkI4XV1VNWHC+DAMLNtEIvH0009dffXVxTPO970gCK21vu+fdtppF1z4zQnjx2/dsuX+v/21X79qKUQ6k6mqqqyvr1+xcqXjbMycOfPKK6886tNHbWtuZuZNGzc2NW0bOnTQxd+5uKGhoa/7cffl2BG0Zw3bVhYKxjJi4pFX+U/P8jvPXokQaIBw6N4CWQOCtZBJvL4aLe0YPwqjBjC6SCpYS7Dcpe0hMymuogoTCXgKuQCfOBAyb0JAAJ4i1jTvDZ42mhRZbVl4pBRxzhw+EzIF34uIbG7axUFk9B4YWAaTAUkIQwBcsPVup2DUO3/xFjjhUFFWibCdpWAvgZVr8It7WQpk89h3T7rzB5g81i5bhP33E48v4tOuMed/RlZW+0EY/H1upBfp1u1e+M1vdnZ1W2ZrzIDy1P9cd92iRQsdpVVJOK1N97yDBw/ee++9Z8yYMXP/mYOHDB7Qv38Q5MEQJIJ80De+DgK7x4gRxx1//KmnnrrfjP2at2+fN2/+Cy/MWbRoYU1NDQPxeJyZE2VlH/vYxyrKK75w8hePOfoYpVR9Q4NS6vU33iDQxIkTv/Slk9esWbMTgcS9/L33ZF8hNJAqIm7MX8VK9pGh7RWq7j3NivNuTmyVGUNqefJAi6wLgACPFqwCgKnjRSwhdLsWBEmwnbjo47joMwSDohxM9DlrTQukgjYkY6hrkZub7awpYEsWLBhCwab5tANx2scJkca6K4QUqG4GuoUFgS1JgY4uLHn3AdC7AJB7g46eKdqaEeY4IWxFgm78i+3OIObj/OPph6dRueLXF5jRE9TTy8WpVwfWYo+hCE3YmcXzSwhgIZQ2+phjjpkwYeLadesrKyuSyeSG9et//etfuXvdXbNUMrnPvvseccQRBx988OTJkwcOHJjLBc3NzT09PaHWQgilZFd312Ef+9hll102b+7cVHn5lClTZu6///6zZg0eNCgIwsWvvhqGOp/PPf30U/X19Q319U8+8fRnjj1my+bNqfLUgw8+7Hmesaa9vV1rDVBb2/bx48e/vGDBGWec3tDQ8Fb0o4MmwalEuLy6q1ssXsvasGOvvqMwQAAGM/akyjiHHVAx5A3B0qI1DKAiCWjWIXxZiBnai8QghtuQGi3ahFCFNY8+LZhvmLFmE1MgCaw1pCIGgjbmFreYMYK127rqJAyU5+49lglauQGNzXi3AdA7BZDLYPtV0JSRvG6DHV3L6bygdqzcwp/9mLjsy3LfsbqrgV+uo2lT8bdX+IxrAgFmQk2F3dogNrSrdVsDANpYAN/4xnnZXL6sLGGNqaqsuOaqK7u7u90T7bffjM+ecMIxR39mzJgxsVhca93V1VlXV8eMdDrtFoQXThZiwpVXXR0GoWWOx2Ja6+7urrXr1re3dwweNGjd+nWXXfb9119/w/e8IAyvvvqKo476xMBBA5uamvO5fEHtFZ7vVVdVpFLJu+7634svvjgMQ/mmEhQBxoAEZk0UNmO1BZgpIZZuQn0L07spu7nYer/xZAxpY21AgtDejoUrGcCC11h3ctyHNpFgGfcqeBAYLud3m2KMAVvE4gSNX/6TAby2Abc8QheeSAgQ6e152EHEk3q9ogndxD+xATxasIJ2are9rx6IAMaowRRXMmO4qhKCbWDwyJXUvz+BbPMWymraZ7r9/u/4xvutIBgg6YtkjAi0po7zIfueDEJzyCGHHH74YXV1W0iI8oqKl16ae/MvflFTM+Azxx536imnHnTQgZ7nt7W1d3Z2MXd6vt/R3tnR0Z7LZ1esWHnLLb8YO278X//612wup8NQKbWtcRtzJAYsiIy1yWSqpqbmgfvv//a3v9Xd3S2lDMJQCLFixfKjjz76xz/+ydRp07UOjda+78cT8Vwu98zTT1133XWLFi0iAglh3tSScPHfnqNoxniF5iBeJkACFbxopQFHvdJ3uPHUWEiBT+8NaZFIShiLcrFkua1rYiWwcgN/5w/yJ6eIZFxHbVjR632iQkKEhkg0OJ/Fd+6wL6yISszf/F342npx6sdoQNx6EtLbsUzDBMBoTlZiWA1sGpAgJhjMX/keBQzonSbwFtPH0iu3UX0TjRzIVrOTmHA7Y+FLkaCLbjG/fNgKgYKyEt91TeKTk4MLbzd3/Qu+J4LQPvjgg5MnTdbGplKpquqqq666MpFInH/e+UOGDM5mcx0dHVprImG0zmSz2Ww2mUpmetIvvDjn5zfdtLmuDsD5551/6223NjVv12HoFiEQIKQsTyUrKyvr6uquvPKKu+++eyc2tBTCWEtEP/zhjw488MARI0ak0+k5c57/3/+9a+HCVwB4UhpjC3XkHVJx59iHDRKHTqV8j/V9kBDW8oJVdlNztBOj72A/U5+lr33CIPcdz8NnZlIcUTvT82n1Fn5lHYvCcoTRtTR9JPuKhOyzRpb6bnMkJ5VsLC9Zy6u2cd+/Yaeq7w7PzvAU8hrnnyxu/RoHDax8IiDDNOVbdtO2d9fEeBcAcq9CSTz2P+rIA0zQxO61ucDI749NrerrPzZPvWKLPlAQLNOlp8gTZ9tv/NwuXiOIeMrkKY8/8fjrr72+7377BUGYSMSZbVVldWdXZyaTgdvpbHQY6lgsFo/Huro6X3pp7j333jP3xRd70mkicu2qk0/+0uVXXD5i+HCQkEoJIcC8du2aBx944Pbbb29ubpZSuH1kfV+Ci2w4SuiqM+nufKgBeFIIAluLgnAMdhSBcNdNawRvenNjolfHhfEmIgT1AVDhAlt+O6rNTiXjdx5gAEjEkEiQENCGI9Vh2+dPoqgQU9Of7v8pTY+xyYKJlU8LN9EBl1j3YP4gPFAfBhPdeZk4Zh8LQ5CEBMMXdz1hv/Uz29oZOfO+r2rmJLriVDr7RjS0EmB+85vfHHDggURiwICaIAiklEJQLpdTUpEgrbUgkUwmU6nUqlUrH3zwgbvuumvDhg19OUDFL8qTyfETJ9bW1k6aNMnz/VcXL3rppbkOhaoAlKKGaHFgTwjypTDWBiF7ElJJY9gaaziSxdsFm6ePIJ0n4UkUu5IFZWdYG6nYMEPbSO3z38YSAgWRpELEUszjdtjH8nZhRVHrHLEYnv6NmDiI8zkQQyiAIywK6iPdyFThcUqDewiS83mOV4qr78E199niRqUPiv9aDNG/+HH6yTcotPTSG3z3U3h2gS0SPHZ6eUNq6OxP40d3kbZ2xPARzzzzzPIVK2bOnBWGIRFZtgQCkdHG973KqkohxIL58/7whzseeOB+NwvmevLReoMde/K7COiUYmsIXBQWchM2dhcrQkkAceJUHMkySpVxZTlVpqgihcoKrq5ERTnKy1EWF8kEkgnEffY8xHz4PqsCNT1qBFi2hoyBsawN5QMEIfIBZQN0ZyiT40zOdnQj3UPtXWjvRlcPOtPc3YPuNLoy6An/TfBAO/qwN2dJzmlN21O8/geJurBXHK2PcOwO28VDGAuSCEPEYmjpEXtdahrbgfckK/MuKtFcWGJ079P89xeZgVwuAjhjZ7fs/pKeDC9rgLYCwJdPOy0XBLUDBzHYMgsiF+sIKWtqapjN4489etttt73wwgtFNFhrdgkUY4wjyUsiElET0xhrjWbe+daPAdVJVJVTTT8MGYghA7i2RtT2o0G1trY/VZWLygqkymxZAiQBRdGeA1EYB7S2t8CDgr6doF6B1V45M3qTu+DetqqTWzQEpwKryWREewdau7m5HVsaqbEZ27bbzc2o347mVmzv4M7MOzrOXI1q0mgOMzrXAy9W1KVmKtAN++xWIAGWQrDhmI8gpDN+ZRva3kv081668e7vEALZXO/Iztuc6MZi+XoCbCwWO+6445Xyhg8bHoYhAWEQgjBk8CAG/+1vf/vFzb9YsuRVFOb9rLV9B/z6DgyJggqzNbyTckeFh/6VNLA/Btfw0EFi1FDeYwgG14qhA2y/CqSSgsosJCAKWwgswH0yKCoEqVzoqjPBCDi9+gBhSPlAZPOkQwSBzeY4n+N8QNkcsjkEAfIBAo0gQC6PIHB9eDbOBVoGgwQrCSFJSvIUx3xyTq46SYPGsr+nUEpAQ1vbkxVtXbKlI2xpN42dqGuiba1o6+L2LuTDXbznxx5AnkdepY3UbXsPAlHcEhTF1UwwQF68uALfv8/OXcvvGT3vkVBmC1T+f8u7TmexciMB9pijjx40aFA6k83l81IKY0xNzQBPqX/885Gf//ymlxcsKE54uU1yO42YEaJRc+5zEsUVBvfD8EE0dhj2HIkJI8SYEVzbj6orWCY50scEuy3F1oBhOA8hAI+hHDGPwAwNhCIXoCfHXT1ob6O2DrR38vYW29JOnR1o60JPhju60JPldI4zWQ40ghBByNrAWLgQ6t2If7/NfgsjAE8hGbflZToZR7IMyTIohcG1PLg/0j3IhdTYyo3tETBc1vL8fF73Ooc6uqsj3irv5H5AxJaxvQuLNvDCDfzewvb3PAP03oj3RET33nff9Ol7K6G0talUqrw8tWTJ4muuvvrZZ58FIKVgjug+bt2zuyd2emH9Uhg1iCbvwRNGicmjeOwwGlbLlZWAH2mpwgCatQUThIT0AU/AaZNbQkhhzrZ3UksnbW+zDY20pYkam7mplZvb0NqJjh5OZ5DLIW8Q7uoK7yDvXGSk09vBZBeKd4Xv7pTko6Cy8E5WC77zqYl3mMF9SAHkDqMpU6a+NHfegvnzxo8fP3DQoNWrV91www2OKiqlfBv9jVQcE4Zj2jix93ieNkaMHWIHV5Mo4+iQD2FCGAZJSAXhE2KAxyABw7m0aGlDQxM2bBGbG83Grajbhm0tvL2du9PIBAjfnBO5oHXH6cxigYeLkSzvcMnxFukb3qXORt9aUd9yAGEXUh67hBQR3vqvedMxgv+T43k/58L+LYAOPuggtnbp0qUjR4287Affv/XWW90htXPDUkASVSR58ijst6c4aDLtNYZHDQSVFTx1HmHIYTtIwveBGGSSJAFGZDPc2EgbGmjdJrOqDus2Y3OjbWpBRzcHO0bVyj2Rgiw0KG2xAMgwDJgd8VGYeulb7eEd09KdnMtOF5HeyhXtiJg3e6O+NaR32Kz8z9sH7oGI6L77/vrU00899eSTlZWVr7/+Ot4kvOJOBMsYN1ScezL2HMwTBtLIWobgUJMxLAh+DPAJPsBks1zfLjc02tWbsWw9Vm3ium1oauXOLN6MFdFX2Zx7aydvvv2Z3unt++b7fHeRdd6dAOTe08rKyunT954z5/k+Pqk3hHR6AMYAoIED+LiD8LkDMG2kHFjJIIYHJAlEpocbWrByCy/dSK+t4eWbUNfIbT1vOoNkVFOIIgnu9SJ9L/gub3p6i6ME78BtfJTtP6TF4HSc+pKd+/r/sjh+cAq+dLQ3aqxAl968yTa2yWQ5t3Ta19bR4nW0dK3dtA2d6R2umqSCd+FeB4NiCY13PlNQuuq7KYDeSuIpEcOh0+mYA8VeY9hafmOTt3AVL11rVm9hqRig7p6dEUMFxFh+11FqyXZjD7RTPRDAiIE4Yj8M7EerN9GilXZz866TTNcqKuoHlqxkhTKgvzOqlISUUVRE9H6uHyjZ/1ceaIdTSQL8ljsPSlaykpWsZCUrWclKVrKSlaxkJStZyUpWspKVrGQlK1nJSlaykpWsZCUrWclKVrKSlaxkJStZyUpWspKVrGQlK1nJSlaykpWsZCUrWclKVrKSlaxkb7bSOH/JSlaykpWsZCUr2UfC/h+VoEv0zkMXNgAAAABJRU5ErkJggg==")
LOGO_PNG512=base64.b64decode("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ZCOftwC0Z58qXp15wc9Xmu1Olyx34SrPD42gLcAA0ej227vxXUJlmk5SyP/m8COrYtCSxBF0ABm8MXtwgBoztGXkDPCI719d0dm7n++V4IrvucRPvEthRj7R5P9yeTRqNDa7BL0eThPcKwT7+LgOfACKS6guIfgxqgY1hN5W+w3UjBP+hU+N+N5/KbH0rvZx8a+wc7MpU9ugCuAA828R/q9j9dtOq1nvD44p0bHv05lANaK50eh2+52t+hmU+E2S+A0dx8HDYmNVDtDmHno2/CacYzab52f1rU6/2xhRezjubkG5GOkQegZy60uTAY3gxbuPbPlzGzmQfc26j7nXDujJXdN8cLXYr0Nnj5c8GBeQY5OuIr77SL/vtqCCd+KSPNvvXqvZ21Cd7rafwjwUot5ulYL+YDtuJ/HSq+/e2MpHiwzM/6wkzAGXoQDAZnA16afblWa921DBeCk2hm+S+sE0vjHob6EMvuTshWbwH6j8C1MVVIRqlUQfXmtVeKBntAqFSgBD56O+lbZoZpMaoh/Dwr2ZM9KvO4X2FlJ47jz6afkHWImhhY6WnOB7/0Fq/ZFy9gYha+6TpmxE/zIZCzPDIinBVc9C54SrMrgL3V3ekQCHjrYi1Gc+As5vATQLD3lB9JPRjunpqn41p3XWp6t+8j0pogeAMmsABTda7bUw2iU78wee2JNKakT8mVr6N9Ms+1a9P1IBfy+zGoN5+HS04MV6rOT8HwZ4+e9brDE/7paPPYQuH0l8ACLvoQtZ8yjF7sAVv12TvH8kOSDa6T/K4it9ksmjON+iOy3MPQBjryH0efud4y5i3l3xkvWPxQA0M1XE/D+ME/CHzU5DDeU+jH666PtPd0vb+s3W0osrAUyzmNF+rU2+GVx3mv0GiCLfMwDyEVM/EBa9xEdZBTLT6ZPV6oRLoZRaoT6efBWwK4gY9YVPbS/Qy3f648S6ZmaKR8r6+CtB7GbPyBmg0RUuoQlzAMjhQ+odW761i4EiueJtfXzq37o47jdRu85mYozzVxu9+m5JUr9YSaAWs+pjV+qNcdx3Lgrb0s8vXgSId3bL3u2PQsM/4n4AnYNc9jcY27vPy0D1nTZy131pW75DNxn27rNepz9S6Y183nXTDbTupc+/8XDOzvrdMqVd3exvqYba6EOZL9+a2wC9Ut+ExP8RJfbdemtYuHj6tODIdX9b2N9qkPvmBzDUY5nn1OTbcnt8f4NUdZoys7+FaDUMQ+3Wpbu/ncq/2S33LmRuf3v5L8jcXkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQkJCQuLjwf8P2WZUrGcomZ4AAAAASUVORK5CYII=")
LOGO_DATA="data:image/webp;base64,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"  # tiny copy inside the page = shows instantly, no flicker
LOGO="/logo.webp?v=2"  # 9 KB instead of the 1 MB PNG; cached for a year
CSS+="body{accent-color:#ffb800;-webkit-tap-highlight-color:transparent}button,input,select,textarea{font-family:inherit}:focus{outline:none}:focus-visible{outline:2px solid #ffb800;outline-offset:2px}input:focus,select:focus,textarea:focus{border-color:#ffb800}a{color:inherit}summary{color:#a9aaad}[hidden]{display:none!important}.ghost{background:transparent;color:#fff;border:1px solid #2c2c2c}.chip{color:#fff;cursor:pointer;font-size:14px}.chip.on{color:#050505}.cats{display:flex;flex-wrap:nowrap;gap:8px;overflow-x:auto;scrollbar-width:none;-webkit-overflow-scrolling:touch;padding:2px 0 10px;margin:4px 0 6px}.cats::-webkit-scrollbar{display:none}.cats .chip{flex:none;white-space:nowrap;margin:0}.back{margin:14px 0 4px}.dgrid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:12px 0}.dbtn{position:relative;display:flex;flex-direction:column;justify-content:center;gap:6px;min-height:104px;padding:16px 14px;background:#121212;border:1px solid #262626;border-radius:20px;color:#fff;text-decoration:none}.dbtn .de{font-size:30px;line-height:1}.dbtn b{font-size:15px;color:#fff}.dbtn small{color:#a9aaad;font-size:12px}.dbtn:active{border-color:#ffb800}.dbtn i{position:absolute;top:10px;right:10px;min-width:22px;height:22px;padding:0 6px;border-radius:11px;background:#ffb800;color:#050505;font-style:normal;font-size:12px;font-weight:900;display:flex;align-items:center;justify-content:center}.sec{font-size:13px;font-weight:900;letter-spacing:.6px;text-transform:uppercase;color:#a9aaad;margin:20px 0 4px}.fab{position:fixed;right:16px;bottom:96px;z-index:10;width:58px;height:58px;display:flex;align-items:center;justify-content:center;background:#ffb800;color:#050505;border-radius:50%;font-size:26px;box-shadow:0 8px 24px rgba(0,0,0,.45);text-decoration:none}.fab i{position:absolute;top:-4px;right:-4px;min-width:22px;height:22px;padding:0 6px;border-radius:11px;background:#050505;color:#ffb800;border:2px solid #ffb800;font-style:normal;font-size:11px;font-weight:900;display:flex;align-items:center;justify-content:center}"
# login card (popup)
CSS+=".lm{display:none;position:fixed;inset:0;z-index:100;align-items:center;justify-content:center;padding:16px}.lm.open{display:flex}.lmback{position:absolute;inset:0;background:rgba(0,0,0,.78)}.lmcard{position:relative;width:100%;max-width:420px;max-height:92vh;overflow:auto;background:#121212;border:1px solid #2c2c2c;border-radius:22px;padding:22px 18px 18px;color:#fff}.lmx{position:absolute;top:10px;right:10px;width:36px;height:36px;border-radius:50%;border:0;background:#1f1f1f;color:#fff;font-size:22px;line-height:1;cursor:pointer}.lmlogo{display:block;width:64px;height:64px;border-radius:50%;object-fit:cover;margin:0 auto 6px;background:#ffb800}.lmh{text-align:center;margin:4px 0 0;font-size:22px;color:#fff}.lmh b{color:#ffb800}.lmsub{text-align:center;color:#a9aaad;margin:4px 0 14px;font-size:14px}.lmerr{background:rgba(255,255,255,.12);color:#ffffff;border-radius:12px;padding:10px 12px;font-size:14px;margin-bottom:10px}.lmtabs{display:flex;gap:6px;background:#050505;border:1px solid #262626;border-radius:14px;padding:4px;margin-bottom:6px}.lmtabs button{flex:1;border:0;border-radius:11px;padding:10px;background:transparent;color:#a9aaad;font-weight:800;font-size:14px;cursor:pointer}.lmtabs button.on{background:#ffb800;color:#050505}.lmor{display:flex;align-items:center;gap:10px;color:#6b6c70;font-size:12px;margin:14px 0 4px}.lmor:before,.lmor:after{content:'';flex:1;height:1px;background:#2c2c2c}.lmtg{display:block;text-align:center;background:#1f1f1f;color:#fff;border:1px solid #ffb800;padding:13px;border-radius:13px;font-weight:900;margin-top:8px;text-decoration:none}.lmnote{color:#a9aaad;font-size:12px;text-align:center;margin:10px 0 0}"
# WhatsApp-style support (logo colours only)
CSS+=".clist{margin-top:8px}.citem{display:flex;gap:12px;align-items:center;padding:12px 4px;border-bottom:1px solid #1c1c1c;color:#fff;text-decoration:none}.cav{width:50px;height:50px;border-radius:50%;object-fit:cover;flex:none;background:#ffb800}.cav2{display:flex;align-items:center;justify-content:center;background:#2c2c2c;color:#fff;font-weight:900;font-size:20px}.cmid{flex:1;min-width:0}.crow{display:flex;justify-content:space-between;align-items:center;gap:8px}.crow b{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#fff}.crow time{color:#a9aaad;font-size:12px;flex:none}.citem.unread time{color:#ffb800;font-weight:800}.cprev{color:#a9aaad;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}.cbadge{flex:none;min-width:22px;height:22px;border-radius:11px;background:#ffb800;color:#050505;font-style:normal;font-size:12px;font-weight:900;display:flex;align-items:center;justify-content:center;padding:0 6px}.cst{display:inline-block;font-size:10px;font-weight:900;text-transform:uppercase;letter-spacing:.5px;padding:2px 8px;border-radius:999px;margin:4px 4px 0 0;background:#1f1f1f;color:#c8c9cc}.cst-open{background:rgba(255,184,0,.14);color:#ffb800}.cst-closed{background:#1f1f1f;color:#a9aaad}"
CSS+=".bexp{font-size:13px;font-style:italic;color:inherit;opacity:.7;padding:2px 0}"
CSS+=".chatbody{padding:0;margin:0;background:#050505;overflow:hidden}.chat{display:flex;flex-direction:column;height:100vh;height:100dvh;max-width:760px;margin:auto;background:#050505;position:fixed;top:0;left:0;right:0}.chead{display:flex;align-items:center;gap:10px;padding:10px 12px;background:#121212;border-bottom:1px solid #262626;flex:none}.cback{color:#fff;font-size:24px;font-weight:900;padding:4px 8px;text-decoration:none}.chav{width:40px;height:40px;border-radius:50%;object-fit:cover;background:#ffb800;flex:none}.chav2{display:flex;align-items:center;justify-content:center;background:#2c2c2c;color:#fff;font-weight:900}.cname{flex:1;min-width:0}.cname b{display:block;color:#fff;font-size:16px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.cname small{display:block;color:#a9aaad;font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.cact{background:#1f1f1f;color:#fff;border:1px solid #2c2c2c;border-radius:999px;padding:8px 12px;font-weight:800;font-size:12px;cursor:pointer;margin:0;text-decoration:none;display:inline-block}.cacts{display:flex;gap:6px;flex:none}.cacts form{margin:0}.cmsgs{flex:1;overflow-y:auto;padding:12px 10px 16px;-webkit-overflow-scrolling:touch}.cday{text-align:center;margin:12px 0}.cday span{display:inline-block;background:#1c1c1c;color:#c8c9cc;font-size:12px;font-weight:700;padding:5px 12px;border-radius:999px}.crow2{display:flex;align-items:flex-end;gap:6px;margin:4px 0}.crow2.mine{justify-content:flex-end}.bav{width:28px;height:28px;border-radius:50%;object-fit:cover;flex:none;background:#ffb800}.bav2{display:flex;align-items:center;justify-content:center;background:#2c2c2c;color:#fff;font-size:13px;font-weight:900}.bub{max-width:78%;padding:7px 10px 5px;border-radius:16px;font-size:15px;line-height:1.4;box-shadow:0 1px 1px rgba(0,0,0,.3);min-width:0}.mine .bub{border-bottom-right-radius:4px}.theirs .bub{border-bottom-left-radius:4px}.b-adm{background:#ffb800;color:#050505}.b-usr{background:#1f1f1f;color:#fff}.bname{font-size:12px;font-weight:900;margin-bottom:2px}.b-adm .bname{color:#050505}.b-usr .bname{color:#ffb800}.btxt{white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word}.bmeta{display:flex;justify-content:flex-end;align-items:center;gap:4px;font-size:11px;margin-top:2px}.b-usr .bmeta{color:#a9aaad}.b-adm .bmeta{color:rgba(5,5,5,.65)}.tick{letter-spacing:-3px;padding-right:3px;font-weight:900}.b-usr .tick{color:#8b8c90}.b-usr .tick.read{color:#ffb800}.b-adm .tick{color:rgba(5,5,5,.4)}.b-adm .tick.read{color:#050505}.ccomp{display:flex;align-items:flex-end;gap:8px;padding:8px 10px calc(8px + env(safe-area-inset-bottom));background:#050505;border-top:1px solid #1c1c1c;flex:none;margin:0}.ccomp textarea{flex:1;margin:0;resize:none;border-radius:22px;padding:11px 16px;min-height:44px;max-height:120px;background:#121212;color:#fff;border:1px solid #2c2c2c;font-size:16px;line-height:1.35}.csend{width:46px;height:46px;border-radius:50%;background:#ffb800;border:0;display:flex;align-items:center;justify-content:center;flex:none;cursor:pointer;padding:0}.cempty{text-align:center;color:#a9aaad;font-size:14px;margin:30px 12px}"
LOGIN_MODAL="""<div id=loginmodal class=lm><div class=lmback onclick='closeLogin()'></div><div class=lmcard role=dialog aria-modal=true aria-label='Log in'><button type=button class=lmx onclick='closeLogin()' aria-label=Close>&times;</button><img class=lmlogo src='/logo.webp?v=2' width=64 height=64 alt='DLEO PLUG'><h2 class=lmh>DLEO <b>PLUG</b></h2><p class=lmsub>Log in to continue. You'll come right back here.</p><p class=lmnote style='background:#161616;border:1px solid #ffb800;border-radius:10px;padding:10px;text-align:center'>✈️ <b>Recommended:</b> Sign up or log in with Telegram for faster access and to keep the same account and wallet on the bot and website.</p><div class=lmerr id=lmerr hidden></div><div class=lmtabs><button type=button id=tab-login class=on onclick="lmTab('login')">Log In</button><button type=button id=tab-register onclick="lmTab('register')">Create Account</button></div><form id=lm-login method=post action='/email-login'><input type=hidden name=next class=lmnext value='/'><label>Email</label><input type=email name=email required autocomplete=email><label>Password</label><input type=password name=password required autocomplete=current-password><button class=btn>Log In</button></form><form id=lm-register method=post action='/register' hidden><input type=hidden name=next class=lmnext value='/'><label>Username</label><input name=username required autocomplete=username maxlength=32><label>Email</label><input type=email name=email required autocomplete=email><label>Password</label><input type=password name=password required minlength=6 autocomplete=new-password><button class=btn>Create Account</button></form><div class=lmor><span>or</span></div><a class=lmtg href='https://t.me/dLeoShopBot?start=weblogin' target=_blank rel=noopener onclick='lmTg()'>✈️ Continue with Telegram</a><p class=lmnote>The bot opens and sends you a 🌐 Open Website button. Tap it to log in with the same Telegram account and wallet.</p></div></div>"""
AUTH_JS="""<script>
var LM_NEXT='/';
var LM_ERR={bad:'Incorrect email or password.',invalid:'Enter a username, a valid email and a password of at least 6 characters.',taken:'That username is not available. Choose another one.',email:'An account with this email already exists. Please log in.'};
function lmClean(){var p=new URLSearchParams(location.search);['login','lerr','next','tab'].forEach(function(k){p.delete(k)});var s=p.toString();return location.pathname+(s?'?'+s:'')}
function lmTab(t){var l=t!='register';document.getElementById('lm-login').hidden=!l;document.getElementById('lm-register').hidden=l;document.getElementById('tab-login').className=l?'on':'';document.getElementById('tab-register').className=l?'':'on'}
function openLogin(next,err,tab){LM_NEXT=next||lmClean();document.querySelectorAll('.lmnext').forEach(function(i){i.value=LM_NEXT});var e=document.getElementById('lmerr');if(err&&LM_ERR[err]){e.textContent=LM_ERR[err];e.hidden=false}else{e.hidden=true}lmTab(tab||(err&&err!='bad'?'register':'login'));document.getElementById('loginmodal').classList.add('open');document.body.style.overflow='hidden'}
function closeLogin(){document.getElementById('loginmodal').classList.remove('open');document.body.style.overflow='';if(/[?&]login=1/.test(location.search))history.replaceState(null,'',lmClean())}
function lmTg(){document.cookie='dleo_next='+encodeURIComponent(LM_NEXT)+';path=/;max-age=1800;samesite=lax'}
(function(){
var AUTH=['/wallet','/profile','/my-logs','/my-numbers','/my-boosts','/vendor','/dashboard','/become-vendor','/support','/admin','/inbox','/refer'];
function needs(p){return AUTH.some(function(a){return p==a||p.indexOf(a+'/')==0})}
document.addEventListener('click',function(e){var a=e.target.closest?e.target.closest('a[href]'):null;if(!a||a.closest('#loginmodal'))return;var u;try{u=new URL(a.href,location.href)}catch(x){return}if(u.origin!=location.origin||!needs(u.pathname))return;e.preventDefault();e.stopPropagation();openLogin(u.pathname+u.search)},true);
document.addEventListener('submit',function(e){var f=e.target;if(f.closest('#loginmodal'))return;if((f.getAttribute('method')||'get').toLowerCase()=='post'){e.preventDefault();e.stopPropagation();openLogin(lmClean())}},true);
document.addEventListener('keydown',function(e){if(e.key=='Escape')closeLogin()});
var p=new URLSearchParams(location.search);if(p.get('login')=='1')openLogin(p.get('next')||lmClean(),p.get('lerr'),p.get('tab'));
})();
</script>"""
UNREAD_JS="""<script>(function(){var pn=-1,pi=-1,ov=document.getElementById('chatov');
function toast(m){var t=document.getElementById('stoast');if(!t)return;t.textContent=m;t.classList.add('on');clearTimeout(t._h);t._h=setTimeout(function(){t.classList.remove('on')},6000)}
window.openChat=function(){if(!ov)return true;ov.classList.add('open');ov.setAttribute('aria-hidden','false');var p=document.getElementById('chatovp');if(!p.firstChild){var f=document.createElement('iframe');f.src='/support/open?embed=1';f.title='Support chat';f.allow='clipboard-write';p.appendChild(f)}document.documentElement.style.overflow='hidden';var t=document.getElementById('stoast');if(t)t.classList.remove('on');return false};
window.closeChat=function(){if(!ov)return;ov.classList.remove('open');ov.setAttribute('aria-hidden','true');document.getElementById('chatovp').innerHTML='';document.documentElement.style.overflow='';u()};
document.addEventListener('keydown',function(e){if(e.key=='Escape'&&ov&&ov.classList.contains('open'))closeChat()});
function u(){fetch('/support/unread',{credentials:'same-origin',cache:'no-store'}).then(function(r){return r.json()}).then(function(d){var b=document.getElementById('supbadge'),open=ov&&ov.classList.contains('open');
 if(b){if(d.n>0){b.textContent=d.n>99?'99+':d.n;b.hidden=false}else{b.hidden=true}}
 if(pn>=0&&d.n>pn&&!open)toast(ADMINV?'💬 New support message':'💬 New message from DLEO PLUG Support — tap to open');
 var bl=document.querySelector('.bell');if(bl&&d.i!=null){var i=bl.querySelector('i');if(d.i>0){if(!i){i=document.createElement('i');bl.appendChild(i)}i.textContent=d.i>99?'99+':d.i}else if(i)i.remove();if(pi>=0&&d.i>pi&&!(d.n>pn&&pn>=0))toast('🔔 '+(d.it||'New notification'))}
 pn=d.n;if(d.i!=null)pi=d.i}).catch(function(){})}
var ADMINV=!ov;u();setInterval(function(){if(!document.hidden)u()},6000);document.addEventListener('visibilitychange',function(){if(!document.hidden)u()})})()</script>"""
CHATOV="""<div id=chatov class=chatov aria-hidden=true><div class=chatovb onclick='closeChat()'></div><div class=chatovp id=chatovp></div></div><div id=stoast class=stoast role=status onclick='openChat()'></div>"""
def fab_html(uid,href="/support"):
 if not uid:return f"<a class=fab href='{href}' aria-label=Support>🎧</a>"
 if href!="/support":return f"<a class=fab href='{href}' aria-label=Support>🎧<i id=supbadge hidden></i></a>"+UNREAD_JS
 return f"<a class=fab href='/support' onclick='return openChat()' aria-label=Support>🎧<i id=supbadge hidden></i></a>"+CHATOV+UNREAD_JS
def safe_next(n):
 n=(n or"").strip()
 if not n.startswith("/")or n.startswith("//")or"\\\\"in n or n.split("?")[0]in("/login","/logout","/email-login","/register","/guest"):return"/"
 return n
def need_login():
 """Not logged in: open the login card on top of the shop, then come back to this exact page after login."""
 if request.method=="GET":nxt=request.full_path.rstrip("?")
 else:
  ref=urlparse(request.referrer or"");nxt=(ref.path+("?"+ref.query if ref.query else""))if ref.netloc in("",request.host)else"/"
 return redirect("/?login=1&next="+quote(safe_next(nxt),safe=""))
def login_page(msg=""):return need_login()
def login_back(err,tab="login"):
 """Login/register failed: show the login card again on the page the person was on, with the error."""
 nxt=safe_next(request.form.get("next","/"));ref=urlparse(request.referrer or"")
 back=ref.path if ref.netloc in("",request.host)and ref.path and ref.path not in("/email-login","/register","/login")else"/"
 return redirect(back+"?login=1&lerr="+err+"&tab="+tab+"&next="+quote(nxt,safe=""))
def ico(n):
 """Small yellow line icons for wallet/profile (match logo colours)."""
 p={"num":"<rect x='7' y='2.5' width='10' height='19' rx='2.5'/><path d='M11 18.5h2'/>","log":"<rect x='5' y='3' width='14' height='18' rx='2.5'/><path d='M8.5 8h7M8.5 12h7M8.5 16h4'/>","boost":"<path d='M5 19c1-3 2.5-4.5 4-5M14 4c3.5 0 6 2.5 6 6-1.8 3-5 6.5-9 8l-5-5c1.5-4 5-7.2 8-9z'/><circle cx='14.5' cy='9.5' r='1.6'/>","wallet":"<rect x='3' y='6' width='18' height='14' rx='3'/><path d='M3 10h18M16 15h2M6 6l9-3 1 3'/>","bell":"<path d='M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 20.5a2 2 0 0 0 4 0'/>","ref":"<circle cx='9' cy='8' r='3.2'/><path d='M3 19c.6-3.2 3-5 6-5s5.4 1.8 6 5M16 5.5a3 3 0 0 1 0 5.8M18 14c1.7.6 2.8 2.2 3 5'/>","sup":"<path d='M4 14v-2a8 8 0 0 1 16 0v2'/><rect x='3' y='13' width='4' height='6' rx='1.5'/><rect x='17' y='13' width='4' height='6' rx='1.5'/><path d='M19 19c0 1.5-2 2.5-5 2.5'/>","dash":"<rect x='3.5' y='3.5' width='7' height='7' rx='1.5'/><rect x='13.5' y='3.5' width='7' height='7' rx='1.5'/><rect x='3.5' y='13.5' width='7' height='7' rx='1.5'/><rect x='13.5' y='13.5' width='7' height='7' rx='1.5'/>","mail":"<rect x='3' y='5.5' width='18' height='13' rx='2.5'/><path d='M3.5 7l8.5 6 8.5-6'/>","out":"<path d='M10 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4M15 8l4 4-4 4M19 12H9'/>","spent":"<rect x='3' y='6' width='18' height='14' rx='3'/><path d='M16 13h2'/>"}.get(n,"")
 return f"<svg viewBox='0 0 24 24' width=20 height=20 fill=none stroke='#ffb800' stroke-width=1.8 stroke-linecap=round stroke-linejoin=round aria-hidden=true>{p}</svg>"
def short_naira(v):
 v=int(v or 0)
 if v>=1000000:return f"₦{v/1000000:.1f}".rstrip("0").rstrip(".")+"m"
 if v>=10000:return f"₦{v//1000}k"
 return f"₦{v:,}"
CSS+=".pt{margin:14px 0 2px}.pt+.sub{margin-bottom:12px}.wbal{display:flex;justify-content:space-between;align-items:flex-end;gap:10px;background:linear-gradient(135deg,#1c1c1c,#0b0b0b);border:1px solid #ffb800;border-radius:16px;padding:14px 16px;margin:0 0 14px;box-shadow:0 0 18px rgba(255,184,0,.12)}.wbal>div{min-width:0}.wbal small{display:block;color:#a9aaad;font-size:12px}.wbal strong{display:block;font-size:28px;line-height:1.15;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.wbal .wsp{text-align:right;flex:none}.wbal .wsp b{color:#fff;font-size:14px}.wh{font-size:16px;margin:14px 0 8px;color:#fff}.wchips{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin:0 0 8px}.wchips button{background:#121212;border:1px solid #2c2c2c;color:#fff;border-radius:10px;padding:9px 2px;font-weight:800;font-size:13px;cursor:pointer;margin:0}.wchips button.on{background:#ffb800;border-color:#ffb800;color:#050505}.wfund .amtin{background:#121212;margin:0 0 8px;padding-right:10px}.wfund .amtin input{flex:1;min-width:0;padding:11px 8px}.wfund .amtin em{color:#6b6c70;font-style:normal;font-size:12px;flex:none}.wfund .btn{margin:0}.wsc{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:14px 0 4px}.wsc a{display:flex;flex-direction:column;align-items:center;gap:6px;background:#121212;border:1px solid #262626;border-radius:14px;padding:12px 4px;font-size:12.5px;font-weight:700;color:#fff;text-decoration:none;text-align:center}.wsc a:active{border-color:#ffb800}.wtx .txr{border-radius:12px;margin:6px 0}.wtx .txr summary{padding:9px 12px;gap:10px}.wtx .txi{width:32px;height:32px;font-size:15px}.wtx .txm b{font-size:13.5px}.wtx .txm small,.wtx .txa small{font-size:11px}.wtx .txa b,.wtx .txa b.ok,.wtx .txa b.bad{color:#fff;font-size:13.5px}.wtx .txa small.sg{color:#22c55e}.wtx .txa small.sr{color:#ef4444}.wtx .txa small.sy{color:#ffb800}"
CSS+=".prof .phead{padding:12px;margin:0 0 10px}.prof .cav.big{background:#ffb800;color:#050505;width:48px;height:48px}.prof .pm b{white-space:nowrap}.prof .pstats{margin:0 0 10px;gap:6px}.prof .pstats a{display:flex;flex-direction:column;align-items:center;gap:2px;padding:9px 2px;text-decoration:none;color:#fff;min-width:0}.prof .pstats b{font-size:15px;max-width:100%}.prof .pstats small{font-size:11px}.pmenu{background:#121212;border:1px solid #262626;border-radius:16px;overflow:hidden;margin:0 0 10px}.pmenu>a,.pmenu summary{display:flex;align-items:center;gap:12px;padding:11px 12px;border-bottom:1px solid #1f1f1f;color:#fff;text-decoration:none;min-width:0}.pmenu>a:last-child{border:0}.pmenu .pi{width:34px;height:34px;border-radius:10px;background:#1c1c1c;display:flex;align-items:center;justify-content:center;flex:none}.pmenu .pl{flex:1;min-width:0;font-size:14.5px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.pmenu .pl small{display:block;color:#a9aaad;font-size:11.5px;font-weight:400;overflow:hidden;text-overflow:ellipsis}.pmenu .pb{flex:none;font-size:11.5px;font-weight:800;color:#ffb800;background:rgba(255,184,0,.1);border:1px solid rgba(255,184,0,.25);border-radius:999px;padding:2px 8px;max-width:110px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.pmenu .pc{flex:none;color:#6b6c70;font-size:18px;line-height:1;transition:transform .2s}.pmenu details summary{list-style:none;cursor:pointer;border:0}.pmenu details summary::-webkit-details-marker{display:none}.pmenu details[open] .pc{transform:rotate(90deg)}.pmenu details form{padding:0 12px 12px}.pmenu details .btn{margin-bottom:0}.plog{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;max-width:220px;margin:6px auto 12px;padding:10px;border:1px solid #2c2c2c;border-radius:12px;background:#121212;color:#c8c9cc;font-weight:700;font-size:14px;text-decoration:none}.plog:active{border-color:#ffb800}"
def page(uid,title,active,body):
 b,s=bal(uid)if uid else(0,0)
 nav="".join(f"<a class='{'on'if active==k else''}' href='{u}'><span>{i}</span>{t}</a>"for k,u,i,t in[("home","/","🏠","Home"),("numbers","/numbers","📞","Numbers"),("boost","/boost","🚀","Boost"),("wallet","/wallet","💰","Wallet"),("profile","/profile","👤","Profile")])
 css=CSS
 support=""if active=="support"else fab_html(uid)
 pill=f"<a class=bal href='/wallet'>₦{b:,}</a>"if uid else"<a class=bal href='/?login=1' onclick='openLogin();return false'>Log In</a>"
 modal=""if uid else LOGIN_MODAL+AUTH_JS
 n=inbox_unread(uid)if uid else 0
 bell=f"<a class=bell href='/inbox' aria-label=Notifications>🔔{f'<i>{n if n<100 else chr(57)+chr(57)+chr(43)}</i>'if n else''}</a>"if uid else""
 return f"<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>{FONT}<link rel='manifest' href='/manifest.json'><link rel='apple-touch-icon' href='/icon-192.png'><link rel=icon type='image/png' href='/icon-192.png'><link rel=preload as=image href='{LOGO}' fetchpriority=high><meta name='mobile-web-app-capable' content='yes'><meta name='apple-mobile-web-app-capable' content='yes'><meta name='apple-mobile-web-app-title' content='DLEO PLUG'><meta name='apple-mobile-web-app-status-bar-style' content='black-translucent'><meta name='theme-color' content='#050505'><meta name='description' content='Nigeria No.1 site for the cheapest logs, virtual numbers and boosting. Instant delivery. 24/7 Support. Sell as a vendor and earn 80% per sale.'><title>{title} | DLEO PLUG</title><style>{css}</style></head><body><div class=top><a class=logo href='/'><img class=tlogo src='{LOGO_DATA}' width=34 height=34 alt='' decoding=sync>DLEO <b>PLUG</b></a><div style='display:flex;gap:8px;align-items:center'>{bell}{pill}</div></div><main class=wrap>{body}</main>{support}<nav class=nav>{nav}</nav>{modal}{ann_html()}{pwa_html()}{FAST_JS}</body></html>"
def pw_hash(p,salt=None):
 salt=salt or secrets.token_hex(16);return salt+"$"+hashlib.pbkdf2_hmac("sha256",p.encode(),bytes.fromhex(salt),200000).hex()
def set_login(uid,nxt="/"):
 resp=make_response(redirect(safe_next(nxt)));resp.set_cookie("dleo_uid",f"{uid}.{web_sig(uid)}",max_age=2592000,httponly=True,secure=True,samesite="Lax");resp.delete_cookie("dleo_next");return resp
@web.route("/email-login",methods=["POST"])
def web_email_login():
 email=request.form.get("email","").strip().lower();p=request.form.get("password","");r=q("SELECT user_id,password_hash FROM users WHERE lower(email)=%s",(email,),1)
 if not r or not r[1] or not hmac.compare_digest(pw_hash(p,r[1].split("$")[0]),r[1]):return login_back("bad")
 if flags(r[0])[0]:return login_back("bad")
 return set_login(r[0],request.form.get("next","/"))
@web.route("/register",methods=["POST"])
def web_register():
 uname=request.form.get("username","").strip().replace("@","");email=request.form.get("email","").strip().lower();p=request.form.get("password","")
 if not uname or len(uname)>32 or "@"not in email or len(p)<6:return login_back("invalid","register")
 if uname.lower()==SUPER or uname.lower().startswith("guest_") or q("SELECT 1 FROM users WHERE lower(username)=lower(%s)",(uname,),1):return login_back("taken","register")
 if q("SELECT 1 FROM users WHERE lower(email)=%s",(email,),1):return login_back("email","login")
 uid=-secrets.randbelow(900000000)-100000000;rc=request.cookies.get("dleo_ref","");refid=int(rc)if re.fullmatch(r"-?\d{1,19}",rc)else None
 if refid==uid or(refid and not q("SELECT 1 FROM users WHERE user_id=%s",(refid,),1)):refid=None  # website referral link: saved once, no self-referral
 q("INSERT INTO users(user_id,username,email,password_hash,ref_by,created_at)VALUES(%s,%s,%s,%s,%s,%s)",(uid,uname,email,pw_hash(p),refid,now()))
 resp=set_login(uid,request.form.get("next","/"));resp.delete_cookie("dleo_ref");return resp
@web.route("/set-email",methods=["POST"])
def web_set_email():
 uid=web_uid()
 if not uid:return need_login()
 email=request.form.get("email","").strip().lower();p=request.form.get("password","")
 if "@"not in email or len(p)<6:return page(uid,"Profile","profile","<div class=card>Enter a valid email and a password of at least 6 characters.<a class=btn href='/profile'>Back to Profile</a></div>")
 if q("SELECT 1 FROM users WHERE lower(email)=%s AND user_id<>%s",(email,uid),1):return page(uid,"Profile","profile","<div class=card>That email is already used by another account.<a class=btn href='/profile'>Back to Profile</a></div>")
 q("UPDATE users SET email=%s,password_hash=%s WHERE user_id=%s",(email,pw_hash(p),uid));return page(uid,"Profile","profile","<div class=card>Email and password saved. You can now log in on the website without Telegram.<a class=btn href='/profile'>Back to Profile</a></div>")
@web.route("/")
def home_page():
 uid=web_uid()
 b,s=bal(uid)if uid else(0,0);cat=request.args.get("cat","")
 rows=q("SELECT p.id,p.category,p.title,p.price,COUNT(s.id)FROM log_products p LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available'AND s.details IS NOT NULL AND s.details<>''AND s.details<>'None'WHERE COALESCE(p.status,'active')='active'AND COALESCE(cs.status,'active')='active'AND p.vendor_id IS NOT NULL GROUP BY p.id,p.category,p.title,p.price ORDER BY p.category,p.title")or[]
 items=[(f"/product/{r[0]}",r[1],r[2],r[3],r[4],r[4]>0)for r in rows]
 items+=[(f"/sproduct/{x['id']}",x["cat"],x["title"],x["price"],sstock(x),x["stock"]!=0)for x in suj_list()]
 cats=sorted(set(r[1]for r in items if r[1]),key=lambda c:str(c).lower());shown=sorted([r for r in items if not cat or r[1]==cat],key=lambda r:not r[5])  # in stock on top, out of stock last
 hero=f"<section class=hero><small>Wallet Balance</small><strong>₦{b:,}</strong><span>Total spent ₦{s:,}</span><a class=btn style='background:#050505;color:#ffb800' href='/wallet'>Add Funds</a></section>"if uid else"<section class=hero><small>Welcome to DLEO PLUG</small><strong style='font-size:26px'>Logs • Numbers • Boost</strong><span>Browse freely. Log in when you are ready to buy.</span><a class=btn style='background:#050505;color:#ffb800' href='/?login=1' onclick='openLogin();return false'>Log In / Create Account</a></section>"
 h=bc_banner()+INSTALL_BAR+hero+f"<h1>Buy Logs</h1><p class=sub>Instant delivery. Real stock, updated live.</p><input id=q placeholder='Search logs...' oninput=\"document.querySelectorAll('.item').forEach(e=>e.style.display=e.innerText.toLowerCase().includes(this.value.toLowerCase())?'':'none')\"><div class=cats><button type=button class='chip{' on'if not cat else''}' onclick=\"filterCat(this,'')\">All</button>"
 for c in cats:h+=f"<button type=button class='chip{' on'if c==cat else''}' data-cat='{esc(c)}' onclick='filterCat(this,this.dataset.cat)'>{esc(c)}</button>"
 h+="</div><div class=grid>"
 for link,c,t,pr,stk,ok in shown:
  btn=f"<a class=btn href='{link}'>View Details</a>"if ok else"<button class='btn btn2' disabled>Out of Stock</button>"
  h+=f"<article class='card item' data-cat='{esc(c)}'><span class=tag>{esc(c)}</span><h3>{esc(t)}</h3><div class=price>₦{pr:,}</div><div class=muted>Stock: {esc(stk if ok else 0)}</div>{btn}</article>"
 h+="</div>"if shown else"</div><div class=card>No logs available yet.</div>"
 h+="<script>function filterCat(btn,cat){document.querySelectorAll('.chip').forEach(e=>e.classList.remove('on'));btn.classList.add('on');try{btn.scrollIntoView({inline:'center',block:'nearest',behavior:'smooth'})}catch(x){};document.querySelectorAll('.item').forEach(e=>e.style.display=!cat||e.dataset.cat==cat?'':'none')}</script>"
 return page(uid,"Nigerian No.1 Site for Cheapest Logs, Numbers & Boosting","home",h)
@web.route("/product/<int:pid>")
def product(pid):
  r=q("SELECT category,title,price,description FROM log_products WHERE id=%s AND status='active'",(pid,),1)
  if not r:return page(web_uid(),"Not found","home","<div class=card>❌ Product not found.<a class=btn href='/'>Back to Shop</a></div>")
  s=q("SELECT COUNT(*)FROM log_stock WHERE product_id=%s AND status='available'",(pid,),1)[0]
  d=esc(r[3]or"No description yet.").replace(chr(10),"<br>")
  b=qty_html(f"/buy/{pid}",r[2],1)if s else"<button class='btn btn2' disabled>Out of Stock</button>"
  if s:
   sv=q("SELECT id,preview FROM log_stock WHERE product_id=%s AND status='available' AND details IS NOT NULL AND details<>'' AND details<>'None' ORDER BY id LIMIT 300",(pid,))or[]
   if sv:b=pick_html(f"/buy/{pid}",[(i,f"Stock #{n}",pv or"")for n,(i,pv) in enumerate(sv,1)],r[2])
  return page(web_uid(),r[1],"home",f"<p><a href='/'>← Back to Shop</a></p><div class=card><span class=tag>{esc(r[0])}</span><h1>{esc(r[1])}</h1><div class=price>₦{r[2]:,}</div><p class=muted>Stock available: {s}</p><h3>Description</h3><p style='line-height:1.7'>{d}</p>{b}</div>")
@web.route("/sproduct/<pid>")
def web_sproduct(pid):
 uid=web_uid()
 x=suj_get(pid)
 if not x:return page(uid,"Not found","home","<div class=card>❌ Product not found.<a class=btn href='/'>Back to Shop</a></div>")
 d=esc(x["desc"]or"No description yet.").replace(chr(10),"<br>")
 b=qty_html(f"/sbuy/{esc(x['id'])}",x["price"],x["stock"])if x["stock"]!=0 else"<button class='btn btn2' disabled>Out of Stock</button>"
 try:opts=suj_stock(x["id"])if x["stock"]!=0 else[]
 except Exception as e:print("SUJAN STOCK PAGE",repr(e),flush=True);opts=[]
 if opts:b=pick_html(f"/sbuy/{esc(x['id'])}",opts,x["price"])
 return page(uid,x["title"],"home",f"<p><a href='/'>← Back to Shop</a></p><div class=card><span class=tag>{esc(x['cat'])}</span><h1>{esc(x['title'])}</h1><div class=price>₦{x['price']:,} <small class=muted style='font-size:13px'>each</small></div><p class=muted>Stock available: {esc(sstock(x))}</p><h3>Description</h3><p style='line-height:1.7'>{d}</p>{b}</div>")
def success_card(item,rows,extra="",buttons="",title="Purchase successful"):
 """Same success card for logs, numbers and boosts: item, amount, order id, new balance, date + time."""
 r="".join(f"<div class=srow><span>{esc(a)}</span><b>{b}</b></div>"for a,b in rows)
 return f"<div class=sov id=sov><div class=sovc role=dialog aria-modal=true><div class=sok>✓</div><h2>{esc(title)}</h2><p class=sitem>{esc(item)}</p>{r}{extra}<div class=sbtns>{buttons}</div></div></div>"
def _log_done(uid,cat,title,amount,oid,details,note=""):
 b=bal(uid)[0]
 rows=[("Order ID",esc(oid)),("Log",esc(title)),("Amount paid",f"₦{amount:,}"),("New balance",f"₦{b:,}"),("Date",esc(fmt_ts(time.time())))]
 ex=f"{note}<label>Backend Details</label><textarea id=backend readonly rows=6>{esc(details)}</textarea><button type=button class=btn onclick=\"navigator.clipboard.writeText(document.getElementById('backend').value);this.textContent='Copied ✅'\">📋 Copy All</button>"
 return page(uid,"Log Purchased","home",success_card(cat,rows,ex,"<a class='btn btn2' href='/my-logs'>My Logs</a><a class='btn btn2' href='/'>Close</a>"))
@web.route("/sbuy/<pid>",methods=["POST"])
def web_sbuy(pid):
 uid=web_uid()
 if not uid:return need_login()
 if flags(uid)[0]:return page(uid,"Blocked","home","<div class=card>🚫 Your account is banned.</div>")
 me=q("SELECT username FROM users WHERE user_id=%s",(uid,),1);uname=me[0]if me and me[0]else""
 ok,m,det,x,oid=suj_buy(uid,pid,uname,request.form.getlist("sel"),True,request.form.get("qty","1"))
 if not ok:return page(uid,"Order","home",f"<div class=card>{esc(m)}<a class=btn href='/wallet'>Wallet</a><a class='btn btn2' href='/'>Back to Shop</a></div>")
 return _log_done(uid,x['cat'],x['title']+(f" × {x['qty']}"if x.get('qty',1)>1 else""),x['price'],oid,det)
@web.route("/buy/<int:pid>",methods=["POST"])
def web_buy(pid):
 uid=web_uid()
 if not uid:return need_login()
 r=q("SELECT p.category,p.title,p.price,p.vendor_id,COALESCE(p.status,'active'),COALESCE(cs.status,'active')FROM log_products p LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category WHERE p.id=%s",(pid,),1)
 if not r or not r[3]or r[4]!="active"or r[5]!="active":return page(uid,"Order","home","<div class=card>❌ Log not available.<a class=btn href='/'>Back to Shop</a></div>")
 sels=list(dict.fromkeys(int(x)for x in request.form.getlist("sel")if str(x).isdigit()))[:100]
 if not sels:
  try:sels=[None]*max(1,min(int(request.form.get("qty","1")or 1),50))
  except Exception:sels=[None]
 if bal(uid)[0]<r[2]*len(sels):return page(uid,"Order","home","<div class=card>❌ Insufficient balance.<a class=btn href='/wallet'>Add Funds</a><a class='btn btn2' href='/'>Back to Shop</a></div>")
 key=f"log:{uid}:{pid}"
 if key in LOCKS:return page(uid,"Order","home","<div class=card>⏳ Please wait, your last order is still processing.<a class=btn href='/my-logs'>My Logs</a></div>")
 LOCKS.add(key)
 try:
  me=q("SELECT username FROM users WHERE user_id=%s",(uid,),1);uname=me[0]if me and me[0]else""
  owner=q("SELECT username FROM users WHERE user_id=%s",(r[3],),1);got=[];miss=0
  for sel in sels:
   if sel:stock=q("UPDATE log_stock SET status='sold',buyer_id=%s,sold_at=to_char(NOW(),'YYYY-MM-DD HH24:MI:SS'),sold_price=(SELECT price FROM log_products WHERE id=%s) WHERE id=%s AND product_id=%s AND status='available' AND details IS NOT NULL AND details<>'' AND details<>'None' RETURNING id,details",(uid,pid,sel,pid),1)
   else:stock=q("UPDATE log_stock SET status='sold',buyer_id=%s,sold_at=to_char(NOW(),'YYYY-MM-DD HH24:MI:SS'),sold_price=(SELECT price FROM log_products WHERE id=%s) WHERE id=(SELECT id FROM log_stock WHERE product_id=%s AND status='available' AND details IS NOT NULL AND details<>'' AND details<>'None' ORDER BY id LIMIT 1) RETURNING id,details",(uid,pid,pid),1)
   if not stock:miss+=1;continue
   if not debit(uid,r[2],"Log "+str(r[1])):
    q("UPDATE log_stock SET status='available',buyer_id=NULL,sold_at=NULL,sold_price=NULL WHERE id=%s",(stock[0],));break
   got.append(stock)
   if owner and owner[0]and owner[0].lower()==SUPER:
    send(r[3],f"🪵 LOG SALE {r[0]} | {r[1]} ₦{r[2]:,} Buyer @{uname} ({uid}) [Website]")
   else:
    v=q("SELECT role,username FROM vendors WHERE user_id=%s",(r[3],),1);rl=v[0]if v and v[0]else"vendor";pct=80;amt=int(r[2]*pct/100)
    details=f"Log: {r[0]} | {r[1]}\nBuyer: @{uname} ({uid})";due=(datetime.now(timezone.utc)+timedelta(hours=24)).isoformat()
    pid2=q("INSERT INTO payouts(owner_id,role,order_details,sale_price,percent,amount,status,due_at,created_at)VALUES(%s,%s,%s,%s,%s,%s,'countdown',%s,%s)RETURNING id",(r[3],rl,details,r[2],pct,amt,due,now()),1)[0]
    name="Vendor";extra=""
    txt=f"🪵 {name} Log Sale\n\nPayout ID: {pid2}\n{details}\nSale Price: ₦{r[2]:,}\n{name} Earning ({pct}%): ₦{amt:,}{extra}\n⏰ 24hrs countdown started."
    send(r[3],txt)
    sup=q("SELECT user_id FROM users WHERE lower(username)=%s AND user_id>0 LIMIT 1",(SUPER,),1)
    if sup:send(sup[0],txt+f"\nOwner: @{v[1]if v else''} ({r[3]})")
 finally:LOCKS.discard(key)
 if not got:
  m="❌ That stock was just bought by someone else. Please pick another."if any(sels)else"❌ Out of stock."
  return page(uid,"Order","home",f"<div class=card>{m}<a class=btn href='/product/{pid}'>Back to Log</a><a class='btn btn2' href='/'>Back to Shop</a></div>")
 allx="\n\n".join(x[1]for x in got);note=f"<p class=muted>{miss} selected stock was just sold to someone else, so you were not charged for it.</p>"if miss else""
 return _log_done(uid,r[0],r[1]+(f" × {len(got)}"if len(got)>1 else""),r[2]*len(got),"#"+",".join(str(x[0])for x in got),allx,note)
def num_sms(sms):
 """(otp, full sms text) from one 5sim sms entry."""
 text=str(sms.get("text")or"").strip();code=str(sms.get("code")or"").strip()
 if not code:
  m=re.search(r"(?<!\d)(\d{4,8})(?!\d)",text);code=m.group(1)if m else text[:40]
 return code,text
def num_code_add(oid,code,text,uid=None,title="",phone=""):
 """Save a code for this number. True only the first time (polling repeats are ignored)."""
 if not code:return False
 r=q("INSERT INTO number_codes(order_id,code,sms,created_at)VALUES(%s,%s,%s,%s)ON CONFLICT DO NOTHING RETURNING id",(oid,code[:80],text[:600],now()),1)
 if not r:return False
 allc=[x[0]for x in(q("SELECT code FROM number_codes WHERE order_id=%s ORDER BY id",(oid,))or[])]
 q("UPDATE number_orders SET code=%s WHERE id=%s",(", ".join(allc),oid))
 if uid:
  try:notif_add(uid,"✅ Code received",f"{title}\nNumber: {phone}\nCode: {code}\n{fmt_ts(time.time())}","/my-numbers","tx");push_user(uid,"✅ Code received",f"{title} • {phone} • Code {code}","/my-numbers")
  except Exception as e:print("CODE NOTIFY",repr(e),flush=True)
 return True
def num_finalize(oid):
 """Number time is over: finish it at 5sim if it got a code, else cancel + refund once."""
 r=q("SELECT user_id,number_title,phone,price,status,external_id,code FROM number_orders WHERE id=%s",(oid,),1)
 if not r or r[4]in("cancelled","completed","expired"):return
 codes=[r[6]]if r[6]else[]
 try:requests.get(f"{SIM}/user/{'finish'if codes else'cancel'}/{r[5]}",headers=SH,timeout=15)
 except:pass
 if codes:q("UPDATE number_orders SET status='completed' WHERE id=%s AND status='active'",(oid,))
 elif q("UPDATE number_orders SET status='expired' WHERE id=%s AND status='active' RETURNING id",(oid,),1):credit(r[0],r[3],"Number refund");send(r[0],f"❌ Number expired. ₦{r[3]:,} refunded.")
def web_poll_num(oid):
 codes=[]
 for _ in range(120):
  time.sleep(10);r=q("SELECT user_id,number_title,phone,price,status,external_id,created_at,code FROM number_orders WHERE id=%s",(oid,),1)
  if not r or r[4]in("cancelled","completed","expired"):return
  try:
   d=requests.get(f"{SIM}/user/check/{r[5]}",headers=SH,timeout=15).json()
   for sms in d.get("sms")or[]:
    code,text=num_sms(sms)
    if code and code not in codes:codes.append(code)
    if num_code_add(oid,code,text,r[0],r[1],r[2]):send(r[0],f"✅ Code Received\n\n{r[1]}\nNumber: {r[2]}\nCode: {code}\n⏳ Time Left: {left(r[6])}")
   if str(d.get("status","")).upper()in("CANCELED","CANCELLED","TIMEOUT","BANNED","FINISHED"):break
  except Exception as e:print("WEB POLL NUM",repr(e),flush=True)
 num_finalize(oid)
@web.route("/numbers")
def web_numbers():
 uid=web_uid()
 s=request.args.get("q","").strip().lower();cs=[c for c in countries()if not s or s in label(c).lower()or s in c]
 h=f"<h1>Buy Numbers</h1><p class=sub>Choose country. Real numbers, live prices.</p><form><input name=q value='{esc(s)}' placeholder='Search country...'></form><a class=list href='/my-numbers'><b>My Numbers</b><div class=muted>View codes and active orders</div></a><div class=grid>"
 for c in cs[:80]:h+=f"<a class=card href='/numbers/{esc(c)}'><span class=tag>Country</span><h3>{esc(label(c))}</h3><div class=muted>Tap to choose platform</div></a>"
 return page(uid,"Numbers","numbers",h+"</div>")
@web.route("/numbers/<country>")
def web_number_products(country):
 uid=web_uid()
 s=request.args.get("q","").strip().lower();ps=[p for p in products(country)if not s or s in label(p).lower()or s in p]
 h=f"<h1>{esc(label(country))}</h1><p class=sub>Choose platform.</p><form><input name=q value='{esc(s)}' placeholder='Search platform...'></form><div class=grid>"
 for p in ps[:80]:h+=f"<a class=card href='/numbers/{esc(country)}/{esc(p)}'><span class=tag>Platform</span><h3>{esc(label(p))}</h3><div class=muted>See live servers and prices</div></a>"
 return page(uid,"Numbers","numbers",h+"</div>")
@web.route("/numbers/<country>/<product>")
def web_number_opts(country,product):
 uid=web_uid()
 opts,ops=num_opts(country,product);h=f"<h1>{esc(label(country))} {esc(label(product))}</h1><p class=sub>{('Balance ₦'+format(bal(uid)[0],',')+'. ')if uid else''}Choose server.</p>"
 if not opts:h+="<div class=card>Not available right now. Try another country or platform.</div>"
 for i,(server,price)in enumerate(opts):
  h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(server)}</span><div class=price>₦{price:,}</div><form method=post action='/numbers/buy' onsubmit=\"return confirm('Buy this number for ₦{price:,}?')\"><input type=hidden name=country value='{esc(country)}'><input type=hidden name=product value='{esc(product)}'><input type=hidden name=idx value='{i}'><button class=btn>Buy Number</button></form></div>"
 return page(uid,"Numbers","numbers",h)
@web.route("/numbers/buy",methods=["POST"])
def web_number_buy():
 uid=web_uid()
 if not uid:return need_login()
 banned,restricted=flags(uid)
 if banned:return page(uid,"Numbers","numbers","<div class=card>🚫 Account banned.</div>")
 if restricted:return page(uid,"Numbers","numbers",f"<div class=card>🚫 Restricted. Time left: {esc(restrict_left(uid))}</div>")
 country,product,idx=request.form.get("country",""),request.form.get("product",""),int(request.form.get("idx",0))
 opts,ops=num_opts(country,product)
 if idx>=len(opts):return page(uid,"Numbers","numbers","<div class=card>❌ Server unavailable. <a href='/numbers'>Try again</a></div>")
 price=opts[idx][1]
 if bal(uid)[0]<price:return page(uid,"Numbers","numbers",f"<div class=card>❌ Insufficient balance.<br>Price ₦{price:,}<br>Balance ₦{bal(uid)[0]:,}<a class=btn href='/wallet'>Add Funds</a></div>")
 op=ops[idx]if idx<len(ops)else"any"
 if not ops:
  allops=prices(country,product);op=allops[min(idx,len(allops)-1)][1]if allops else"any"
 if not SIMK:warn_missing("FIVESIM_API_KEY");return page(uid,"Numbers","numbers","<div class=card>❌ Numbers are not available right now. Please try again later.<a class=btn href='/numbers'>Back to Numbers</a></div>")
 key=f"num:{uid}"
 if key in LOCKS:return page(uid,"Numbers","numbers","<div class=card>⏳ Your last number order is still processing.<a class=btn href='/my-numbers'>My Numbers</a></div>")
 LOCKS.add(key)
 try:return _web_number_buy(uid,country,product,op,price)
 finally:LOCKS.discard(key)
def _web_number_buy(uid,country,product,op,price):
 try:
  r=requests.get(f"{SIM}/user/buy/activation/{country}/{op}/{product}",headers=SH,timeout=20);code=r.status_code
  try:res=r.json()if r.text else{}
  except Exception:res={}
 except Exception as e:print("WEB BUY NUM",repr(e),flush=True);code,res=0,{}
 if not isinstance(res,dict):res={}
 if code!=200 or not res.get("phone"):return page(uid,"Numbers","numbers","<div class=card>❌ Number unavailable. Try another server.<a class=btn href='/numbers'>Back to Numbers</a></div>")
 sid=str(res["id"])
 if not debit(uid,price,f"{country} {product}"):
  try:requests.get(f"{SIM}/user/cancel/{sid}",headers=SH,timeout=15)
  except Exception:pass
  return page(uid,"Numbers","numbers","<div class=card>❌ Insufficient balance.<a class=btn href='/wallet'>Add Funds</a></div>")
 created=now();oid=q("INSERT INTO number_orders(user_id,number_title,phone,price,status,external_id,created_at)VALUES(%s,%s,%s,%s,'active',%s,%s)RETURNING id",(uid,f"{label(country)} {label(product)}",res["phone"],price,sid,created),1)[0]
 threading.Thread(target=web_poll_num,args=(oid,),daemon=True).start()
 sup=super_id()
 if sup:send(sup,f"📞 NUMBER SALE\nOrder ID: {sid}\n{country} {product} ₦{price:,} Buyer {uid} [Website]")
 return redirect(f"/my-numbers?new={quote(sid,safe='')}")
NUMCHK={}
def left_s(t):
 try:
  c=datetime.fromisoformat(t);c=c.replace(tzinfo=timezone.utc)if c.tzinfo is None else c
  return max(0,int((c+timedelta(minutes=20)-datetime.now(timezone.utc)).total_seconds()))
 except Exception:return 0
def num_live_check(oid,ext,uid,title,phone,created):
 """Ask 5sim for new codes (at most every 4 s per number). Works even after a restart; codes are saved once."""
 if time.time()-NUMCHK.get(oid,0)<4:return
 NUMCHK[oid]=time.time()
 if left_s(created)<=0:num_finalize(oid);return
 if not SIMK:return
 try:
  d=requests.get(f"{SIM}/user/check/{ext}",headers=SH,timeout=6).json()
  for sms in(d.get("sms")or[])if isinstance(d,dict)else[]:
   code,text=num_sms(sms)
   if num_code_add(oid,code,text,uid,title,phone):send(uid,f"✅ Code Received\n\n{title}\nNumber: {phone}\nCode: {code}\n⏳ Time Left: {left(created)}")
 except Exception as e:print("NUM LIVE",repr(e),flush=True)
def num_rows(uid,sync=False):
 rows=q("SELECT id,external_id,number_title,phone,price,status,created_at FROM number_orders WHERE user_id=%s ORDER BY id DESC LIMIT 30",(uid,))or[]
 if sync:
  for oid,ext,title,phone,price,st,created in rows:
   if st=="active":num_live_check(oid,ext,uid,title,phone,created)
  rows=q("SELECT id,external_id,number_title,phone,price,status,created_at FROM number_orders WHERE user_id=%s ORDER BY id DESC LIMIT 30",(uid,))or[]
 ids=[r[0]for r in rows];cm={}
 if ids:
  for oid,c,t,at in q("SELECT order_id,code,sms,created_at FROM number_codes WHERE order_id=ANY(%s) ORDER BY id DESC",(ids,))or[]:cm.setdefault(oid,[]).append({"c":c,"t":t or"","at":datetime.fromtimestamp(_ts(at)or time.time(),WAT).strftime("%I:%M:%S %p")})
 out=[]
 for oid,ext,title,phone,price,st,created in rows:
  cs=cm.get(oid,[])
  out.append({"id":str(ext),"title":title or"","phone":phone or"","price":int(price or 0),"status":st or"","left":left_s(created)if st=="active"else 0,"codes":cs,"cancel":st=="active"and not cs,"date":fmt_ts(_ts(created))})
 return out
@web.route("/my-numbers/live")
def web_numbers_live():
 uid=web_uid()
 if not uid:return {"ok":False,"login":True},401
 return {"ok":True,"rows":num_rows(uid,True)}
NUM_JS="""<div id=nlist class=nlist></div><div id=ntoast class=toast></div><script>(function(){
var D=__DATA__,box=document.getElementById('nlist'),seen={},first=true,tm=null;
function e(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function mm(s){s=Math.max(0,s|0);return String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0')}
window.ncp=function(t,b){function ok(){var o=b.textContent;b.textContent='Copied ✅';b.classList.add('done');setTimeout(function(){b.textContent=o;b.classList.remove('done')},1400)}
 if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(t).then(ok,function(){fb()});else fb();
 function fb(){var x=document.createElement('textarea');x.value=t;document.body.appendChild(x);x.select();try{document.execCommand('copy')}catch(z){}x.remove();ok()}};
function toast(m){var t=document.getElementById('ntoast');t.textContent=m;t.classList.add('on');clearTimeout(t._h);t._h=setTimeout(function(){t.classList.remove('on')},4500)}
function card(o){var st=o.status,act=st==='active';
 var codes=o.codes.length?o.codes.map(function(c,i){return "<div class='ncode"+(i===0?" new":"")+"'><div><b>"+e(c.c)+"</b><small>"+e(c.at)+(c.t&&c.t!==c.c?" • "+e(c.t):"")+"</small></div><button type=button class='sbtn y' data-c='"+e(c.c)+"' onclick='ncp(this.dataset.c,this)'>Copy Code</button></div>"}).join(''):(act?"<div class=nwait><i></i>Waiting for code…</div>":"<div class=nwait>No code received</div>");
 return "<div class='ncard "+e(st)+"' id='n"+e(o.id)+"'><div class=nh><span class='nbadge "+e(st)+"'>"+e(st.toUpperCase())+"</span><b class=nt>"+e(o.title)+"</b>"+(act?"<span class=ntime data-l='"+o.left+"'>⏳ "+mm(o.left)+"</span>":"")+"</div>"
 +"<div class=nnum><span>"+e(o.phone)+"</span><button type=button class=sbtn data-c='"+e(o.phone)+"' onclick='ncp(this.dataset.c,this)'>Copy Number</button></div>"
 +"<div class=nmeta>Order "+e(o.id)+" • ₦"+o.price.toLocaleString()+" • "+e(o.date)+"</div><div class=ncodes>"+codes+"</div>"
 +(o.cancel?"<form method=post action='/numbers/cancel/"+encodeURIComponent(o.id)+"' onsubmit='return confirm(&quot;Cancel this number and get a refund?&quot;)'><button class='sbtn nx'>Cancel Number</button></form>":"")+"</div>"}
function draw(rows){var fresh=[];rows.forEach(function(o){var k=o.id,n=o.codes.length;if(!first&&seen[k]!==undefined&&n>seen[k])fresh.push(o);seen[k]=n});
 box.innerHTML=rows.length?rows.map(card).join(''):"<div class=card>No numbers yet.<a class=btn href='/numbers'>Buy Number</a></div>";
 fresh.forEach(function(o){var c=document.getElementById('n'+o.id);if(c){c.classList.add('flash');c.scrollIntoView({behavior:'smooth',block:'center'})}toast('✅ New code for '+o.phone+': '+o.codes[0].c);try{navigator.vibrate&&navigator.vibrate([120,60,120])}catch(z){}});
 first=false;clearTimeout(tm);if(rows.some(function(o){return o.status==='active'}))tm=setTimeout(poll,document.hidden?15000:4000)}
function poll(){fetch('/my-numbers/live',{credentials:'same-origin',cache:'no-store'}).then(function(r){return r.json()}).then(function(d){if(d&&d.ok)draw(d.rows);else tm=setTimeout(poll,8000)}).catch(function(){tm=setTimeout(poll,8000)})}
setInterval(function(){document.querySelectorAll('.ntime').forEach(function(t){var l=(+t.dataset.l||0)-1;t.dataset.l=l;t.textContent='⏳ '+mm(l)})},1000);
document.addEventListener('visibilitychange',function(){if(!document.hidden){clearTimeout(tm);poll()}});
draw(D);setTimeout(poll,1500);
})();</script>"""
@web.route("/my-numbers")
def web_my_numbers():
 uid=web_uid()
 if not uid:return need_login()
 rows=num_rows(uid)
 h="<h1>My Numbers</h1><p class=sub>New codes show here by themselves. Keep this page open.</p>"
 new=request.args.get("new","")
 if new:
  o=next((x for x in rows if x["id"]==new),None)
  if o:h+=success_card(o["title"],[("Order ID",esc(o["id"])),("Number",esc(o["phone"])),("Amount paid",f"₦{o['price']:,}"),("New balance",f"₦{bal(uid)[0]:,}"),("Date",esc(o["date"]))],"","<button type=button class=btn onclick=\"document.getElementById('sov').remove();history.replaceState(null,'','/my-numbers')\">View Number & Code</button>","Number purchased")
 h+=NUM_JS.replace("__DATA__",json.dumps(rows).replace("</","<\\/"))
 return page(uid,"My Numbers","numbers",h)
@web.route("/numbers/cancel/<sid>",methods=["POST"])
def web_number_cancel(sid):
 uid=web_uid()
 if not uid:return need_login()
 row=q("SELECT price,status,code FROM number_orders WHERE external_id=%s AND user_id=%s",(sid,uid),1)
 if row and row[1]=="active"and not row[2]:
  try:okc=requests.get(f"{SIM}/user/cancel/{sid}",headers=SH,timeout=20).status_code==200
  except Exception as e:print("WEB CANCEL NUM",repr(e),flush=True);okc=False
  if okc and q("UPDATE number_orders SET status='cancelled' WHERE external_id=%s AND user_id=%s AND status='active' RETURNING id",(sid,uid),1):credit(uid,row[0],"Refund cancelled number")
 return redirect("/my-numbers")
def web_poll_boost(oid):
 for _ in range(180):
  time.sleep(60);r=q("SELECT user_id,title,status,external_id,price,COALESCE(refunded,FALSE)FROM boost_orders WHERE id=%s",(oid,),1)
  if not r or r[2]=="completed":return
  try:
   d=globe("status",order=r[3]);s=str(d.get("status","")).lower()if isinstance(d,dict)else""
   if s:q("UPDATE boost_orders SET status=%s WHERE id=%s",(s,oid))
   if s in("canceled","cancelled")and not r[5]:
    q("UPDATE boost_orders SET refunded=TRUE WHERE id=%s AND COALESCE(refunded,FALSE)=FALSE",(oid,));credit(r[0],r[4],"Boost canceled refund");send(r[0],f"🚀 Boost canceled. ₦{r[4]:,} refunded.");return
   if s in("completed","partial"):send(r[0],f"🚀 Boost {s}\n{r[1]}");return
  except Exception as e:print("WEB POLL BOOST",repr(e),flush=True)
@web.route("/boost")
def web_boost():
 uid=web_uid()
 h="<h1>Boost Accounts</h1><p class=sub>Choose platform. Real services, live prices.</p><a class=list href='/my-boosts'><b>My Boost Orders</b><div class=muted>Track status</div></a><div class=grid>"
 for p in PLAT:h+=f"<a class=card href='/boost/{esc(p)}'><span class=tag>Platform</span><h3>{esc(p)}</h3><div class=muted>View services</div></a>"
 return page(uid,"Boost","boost",h+"</div>")
@web.route("/boost/<platform>")
def web_boost_services(platform):
 uid=web_uid()
 s=request.args.get("q","").strip().lower();rows=[x for x in services()if plat_of(x)==platform and(not s or s in x["name"].lower()or s in x["cat"].lower())]
 h=f"<h1>{esc(platform)} Boost</h1><p class=sub>{len(rows)} services available.</p><form><input name=q value='{esc(s)}' placeholder='Search followers, likes, views...'></form>"
 if not rows:h+="<div class=card>No service found.</div>"
 for x in rows[:60]:
  h+=f"<a class=list href='/boost/service/{esc(x['id'])}'><span class=tag>{esc(x['cat'])}</span><h3>{esc(x['name'])}</h3><div class=price>₦{bprice(x['rate'],1000):,} <small class=muted>/ 1,000</small></div><div class=muted>Min {x['min']:,} • Max {x['max']:,}</div></a>"
 return page(uid,"Boost","boost",h)
@web.route("/boost/service/<sid>")
def web_boost_service(sid):
 uid=web_uid()
 x=next((s for s in services()if s["id"]==sid),None)
 if not x:return page(uid,"Boost","boost","<div class=card>❌ Service not found.<a class=btn href='/boost'>Back</a></div>")
 coef=x["rate"]*bcoef()
 h=f"<h1>{esc(plat_of(x))} Boost</h1><div class=card><span class=tag>{esc(x['cat'])}</span><h3>{esc(x['name'])}</h3><div class=price>₦{bprice(x['rate'],1000):,} / 1,000</div><p class=muted>Min {x['min']:,} • Max {x['max']:,}{(' • Balance ₦'+format(bal(uid)[0],','))if uid else''}</p><form method=post action='/boost/buy'><input type=hidden name=sid value='{esc(sid)}'><label>Quantity</label><input id=qty name=qty type=number required min='{x['min']}' max='{x['max']}' value='{x['min']}' oninput=\"document.getElementById('amt').innerText='₦'+Math.max(50,Math.ceil({coef}*this.value)).toLocaleString()\"><label>Link / Username</label><input name=link required placeholder='Paste link or username'><div class=row><span class=muted>Total</span><span class=price id=amt>₦{bprice(x['rate'],x['min']):,}</span></div><button class=btn onclick=\"return confirm('Place this boost order?')\">Place Order</button></form></div>"
 return page(uid,"Boost","boost",h)
@web.route("/boost/buy",methods=["POST"])
def web_boost_buy():
 uid=web_uid()
 if not uid:return need_login()
 banned,restricted=flags(uid)
 if banned or restricted:return page(uid,"Boost","boost","<div class=card>🚫 Account restricted or banned.</div>")
 sid,link=request.form.get("sid",""),request.form.get("link","").strip();qty=int(re.sub(r"[^0-9]","",request.form.get("qty",""))or 0)
 x=next((s for s in services()if s["id"]==sid),None)
 if not x or not link or qty<x["min"]or qty>x["max"]:return page(uid,"Boost","boost","<div class=card>❌ Check quantity and link.<a class=btn href='/boost'>Back</a></div>")
 price=bprice(x["rate"],qty)
 if bal(uid)[0]<price:return page(uid,"Boost","boost",f"<div class=card>❌ Insufficient balance.<br>Price ₦{price:,}<br>Balance ₦{bal(uid)[0]:,}<a class=btn href='/wallet'>Add Funds</a></div>")
 if not GLOBEK:warn_missing("GLOBERBOOST_API_KEY");return page(uid,"Boost","boost","<div class=card>❌ Boost is not available right now. Please try again later.<a class=btn href='/boost'>Back</a></div>")
 key=f"boost:{uid}"
 if key in LOCKS:return page(uid,"Boost","boost","<div class=card>⏳ Please wait, your last order is still processing.<a class=btn href='/my-boosts'>My Boost</a></div>")
 LOCKS.add(key)
 try:
  if not debit(uid,price,"Boost "+x["name"]):return page(uid,"Boost","boost","<div class=card>❌ Insufficient balance.<a class=btn href='/wallet'>Add Funds</a></div>")
  res=globe("add",service=x["id"],link=link,quantity=qty)
  if not isinstance(res,dict)or"order"not in res:
   refund(uid,price,"Refund: boost failed");print("WEB BOOST FAILED",str(res)[:300],flush=True)
   return page(uid,"Boost","boost",f"<div class=card>❌ Boost order could not be placed. Please try again later.<br>₦{price:,} refunded to your wallet.<a class=btn href='/boost'>Back</a></div>")
 finally:LOCKS.discard(key)
 oid_ext=str(res["order"])
 oid=q("INSERT INTO boost_orders(user_id,title,link,price,qty,external_id,created_at)VALUES(%s,%s,%s,%s,%s,%s,%s)RETURNING id",(uid,x["name"],link,price,qty,oid_ext,now()),1)[0]
 threading.Thread(target=web_poll_boost,args=(oid,),daemon=True).start()
 sup=super_id()
 if sup:send(sup,f"🚀 BOOST SALE\nOrder ID: {oid_ext}\n{x['name']} x{qty} ₦{price:,} Buyer {uid} [Website]")
 return redirect(f"/my-boosts?new={quote(oid_ext,safe='')}")
@web.route("/my-boosts")
def web_my_boosts():
 uid=web_uid()
 if not uid:return need_login()
 rows=q("SELECT external_id,title,link,qty,price,status,created_at FROM boost_orders WHERE user_id=%s ORDER BY id DESC LIMIT 30",(uid,))or[]
 h="<h1>My Boost</h1><p class=sub>Order status updates automatically.</p>"
 new=request.args.get("new","")
 if new:
  o=next((x for x in rows if str(x[0])==new),None)
  if o:h+=success_card(o[1],[("Order ID",esc(o[0])),("Boosted",esc(o[2])),("Quantity",f"{o[3]:,}"),("Amount paid",f"₦{o[4]:,}"),("New balance",f"₦{bal(uid)[0]:,}"),("Date",esc(fmt_ts(_ts(o[6]))))],"","<button type=button class=btn onclick=\"document.getElementById('sov').remove();history.replaceState(null,'','/my-boosts')\">Done</button>","Boost order placed")
 if not rows:h+="<div class=card>No boost orders yet.<a class=btn href='/boost'>Boost Account</a></div>"
 for ext,title,link,qty,price,status,created in rows:
  st=str(status or"pending").lower()
  h+=f"<div class=bcard><div class=nh><span class='nbadge {esc(st)}'>{esc(st.upper())}</span><b class=nt>{esc(title)}</b></div><div class=btarget><small>Boosted</small><b>{esc(link)}</b></div><div class=nmeta>Qty {qty:,} • ₦{price:,} • Order {esc(ext)} • {esc(fmt_ts(_ts(created)))}</div></div>"
 return page(uid,"My Boost","boost",h)
@web.route("/wallet")
def web_wallet():
 uid=web_uid()
 if not uid:return need_login()
 b,s=bal(uid)
 chips="".join(f"<button type=button onclick=\"var i=this.form.amount;i.value={a};this.parentNode.querySelectorAll('button').forEach(function(x){{x.className=''}});this.className='on'\">₦{a:,}</button>"for a in(500,1000,2000,5000))
 h=f"<h1 class=pt>Wallet</h1><p class=sub>Manage funds & transactions</p><section class=wbal><div><small>Wallet Balance</small><strong>₦{b:,}</strong></div><div class=wsp><small>Total spent</small><b>₦{s:,}</b></div></section><h3 class=wh>Add Money</h3><form class=wfund method=post action='/wallet/fund' onsubmit=\"var b=this.querySelector('button.btn');b.disabled=true;b.innerText='Generating account…'\"><div class=wchips>{chips}</div><div class=amtin><span>₦</span><input name=amount type=number min=100 inputmode=numeric required placeholder='Enter amount' aria-label='Amount (minimum ₦100)' oninput=\"this.form.querySelectorAll('.wchips button').forEach(function(x){{x.className=x.textContent.replace(/[^0-9]/g,'')==this.value?'on':''}},this)\"><em>Min ₦100</em></div><button class=btn>Get Account Number →</button></form><div class=wsc><a href='/my-numbers'>{ico('num')}My Numbers</a><a href='/my-logs'>{ico('log')}My Logs</a><a href='/my-boosts'>{ico('boost')}My Boost</a></div><h3 class=wh>Transaction History</h3><div class=wtx>"
 h+=tx_html(uid)+"</div>"
 return page(uid,"Wallet","wallet",h)
@web.route("/wallet/fund",methods=["POST"])
def web_wallet_fund():
 uid=web_uid()
 if not uid:return need_login()
 amt=int(re.sub(r"[^0-9]","",request.form.get("amount",""))or 0)
 if amt<100:return page(uid,"Wallet","wallet","<div class=card>❌ Minimum ₦100.<a class=btn href='/wallet'>Back</a></div>")
 if not PAY:warn_missing("PAYSTACK_SECRET_KEY");return page(uid,"Wallet","wallet","<div class=card>❌ Wallet funding is not available right now. Please try again later.<a class=btn href='/wallet'>Back</a></div>")
 ref="DLEO"+uuid.uuid4().hex[:16];q("INSERT INTO payments(ref,user_id,amount,status,created_at)VALUES(%s,%s,%s,'pending',%s)",(ref,uid,amt,now()))
 try:
  r=requests.post("https://api.paystack.co/charge",headers={"Authorization":f"Bearer {PAY}"},json={"email":f"user{uid}@dleoshop.com","amount":amt*100,"reference":ref,"bank_transfer":{"account_expires_at":(datetime.now(timezone.utc)+timedelta(minutes=30)).isoformat()}},timeout=20);res=r.json()
 except Exception as e:print("PAYSTACK",repr(e),flush=True);res={"status":False,"message":"Payment service did not answer. Please try again."}
 if not isinstance(res,dict):res={"status":False,"message":"Payment service error. Please try again."}
 d=res.get("data")or{}
 if not res.get("status")or not d.get("account_number"):return page(uid,"Wallet","wallet",f"<div class=card>❌ {esc(res.get('message')or'Could not generate account')}<a class=btn href='/wallet'>Try Again</a></div>")
 bank=(d.get("bank")or{}).get("name")or d.get("bank_name")or"Paystack"
 exp=int(time.time()+1800)
 h=f"<h1>Add ₦{amt:,}</h1><p class=sub>Send exactly this amount to the account below.</p><div class='card payacc'><div class=pa-row><small>Bank</small><b>{esc(bank)}</b></div><div class='pa-row big'><small>Account number</small><div class=pa-v><b id=facc>{esc(d['account_number'])}</b><button type=button class='sbtn y' onclick=\"copyEl('facc',this)\">Copy</button></div></div><div class=pa-row><small>Account name</small><b>{esc(d.get('account_name'))}</b></div><div class='pa-row big'><small>Amount</small><div class=pa-v><b>₦<span id=famt>{amt}</span></b><button type=button class='sbtn y' onclick=\"copyEl('famt',this)\">Copy</button></div></div><div class=pa-exp>⏳ Expires in <b id=fexp data-t='{exp}'>30:00</b> • at {(datetime.now(WAT)+timedelta(minutes=30)).strftime('%I:%M %p')}</div></div><div class='list fst' id=fst><i class=spin></i> Waiting for your transfer… this updates by itself.</div><script>setInterval(function(){{var e=document.getElementById('fexp');if(!e)return;var l=Math.max(0,+e.dataset.t-Math.floor(Date.now()/1000));e.textContent=String(Math.floor(l/60)).padStart(2,'0')+':'+String(l%60).padStart(2,'0')}},1000)</script><a class=btn href='/wallet/check/{esc(ref)}'>✅ I Have Paid — Complete</a><button type=button class='btn btn2' onclick='fchk(1)'>🔄 Check Payment</button><a class='btn ghost' href='/wallet/cancel/{esc(ref)}' onclick=\"return confirm('Cancel this funding?')\">❌ Cancel</a></div><script>function fchk(m){{fetch('/wallet/status/{esc(ref)}',{{credentials:'same-origin',cache:'no-store'}}).then(function(r){{return r.json()}}).then(function(d){{var e=document.getElementById('fst');if(d.status=='success'){{e.innerHTML='💰 Wallet funded ✅ New balance ₦'+(d.balance||0).toLocaleString();setTimeout(function(){{location.href='/wallet'}},2500)}}else if(d.status=='cancelled'){{e.textContent='❌ Canceled'}}else if(m){{e.textContent='⏳ Payment not received yet.'}}}}).catch(function(){{}})}}setInterval(fchk,8000)</script>{COPY_JS}"
 return page(uid,"Add Funds","wallet",h)
@web.route("/wallet/cancel/<ref>")
def web_wallet_cancel(ref):
 uid=web_uid()
 if not uid:return need_login()
 r=q("SELECT amount,status FROM payments WHERE ref=%s AND user_id=%s",(ref,uid),1)
 if not r:return redirect("/wallet")
 if verify(ref):return page(uid,"Wallet","wallet",f"<div class=card><h3>✅ Payment received</h3><p class=muted>Your transfer arrived, so this was not canceled.</p><div class=price>💰 Wallet funded ₦{r[0] or 0:,}. New balance ₦{bal(uid)[0]:,}</div><a class=btn href='/wallet'>Back to Wallet</a></div>")
 q("UPDATE payments SET status='cancelled' WHERE ref=%s AND user_id=%s AND status='pending'",(ref,uid))
 return page(uid,"Wallet","wallet",f"<div class=card><h3>❌ Canceled</h3><p class=muted>Funding request of ₦{r[0] or 0:,} was canceled. You were not charged.</p><a class=btn href='/wallet'>Back to Wallet</a></div>")
@web.route("/wallet/check/<ref>")
def web_wallet_check(ref):
 uid=web_uid()
 if not uid:return need_login()
 r=q("SELECT amount,status FROM payments WHERE ref=%s AND user_id=%s",(ref,uid),1)
 if not r:return redirect("/wallet")
 ok=verify(ref);b=bal(uid)[0]
 if ok:h=f"<div class=card><h3>💰 Wallet funded</h3><div class=price>₦{r[0] or 0:,} added • New balance ₦{b:,}</div><a class=btn href='/wallet'>Back to Wallet</a></div>"
 elif r[1]=="cancelled":h="<div class=card><h3>❌ Canceled</h3><p class=muted>This funding request was canceled.</p><a class=btn href='/wallet'>Back to Wallet</a></div>"
 else:h=f"<div class=card><h3>⏳ Payment not received yet</h3><p class=muted>Transfer the exact amount, then check again. We also keep checking in the background and credit you once it arrives.</p><a class=btn href='/wallet/check/{esc(ref)}'>Check Again</a><a class='btn ghost' href='/wallet/cancel/{esc(ref)}' onclick=\"return confirm('Cancel this funding?')\">❌ Cancel</a><a class='btn btn2' href='/wallet'>Back to Wallet</a></div>"
 return page(uid,"Wallet","wallet",h)
@web.route("/my-logs")
def web_my_logs():
 uid=web_uid()
 if not uid:return need_login()
 rows=q("SELECT COALESCE(NULLIF(s.external_id,''),s.id::text),COALESCE(p.category,s.api_category),COALESCE(p.title,s.api_title),COALESCE(s.sold_price,p.price),s.sold_at,s.details FROM log_stock s LEFT JOIN log_products p ON p.id=s.product_id WHERE s.buyer_id=%s AND s.status='sold'ORDER BY s.id DESC LIMIT 50",(uid,))or[]
 h="<h1>My Logs</h1><p class=sub>All logs wey you don buy.</p>"
 if not rows:h+="<div class=card>No logs purchased yet.<a class=btn href='/'>Buy Logs</a></div>"
 for sid,cat,title,price,created,details in rows:
  h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(cat)}</span><h3>{esc(title)}</h3><p class=muted>Order {sid} • ₦{(price or 0):,} • {esc(str(created or'')[:16])}</p><pre>{esc(details)}</pre></div>"
 return page(uid,"My Logs","profile",h)
@web.route("/profile")
def web_profile():
 uid=web_uid()
 if not uid:return need_login()
 bal(uid);r=q("SELECT COALESCE(u.balance,0),COALESCE(u.spent,0),u.username,u.email,(SELECT COUNT(*)FROM users WHERE ref_by=u.user_id),(SELECT COUNT(*)FROM log_stock WHERE buyer_id=u.user_id AND status='sold'),(SELECT COUNT(*)FROM number_orders WHERE user_id=u.user_id),(SELECT COUNT(*)FROM boost_orders WHERE user_id=u.user_id),(SELECT status FROM vendors WHERE user_id=u.user_id),FALSE FROM users u WHERE u.user_id=%s",(uid,),1)
 b,s,uname,uemail,refs,logs,nums,boosts,vst,adm=r;uname=uname or"";uemail=uemail or""
 link=f"https://t.me/dLeoShopBot?start={uid}";isadm=bool(adm or(uid>0 and uname.lower()==SUPER));rl="vendor"if vst=="approved"else"pending"if vst=="pending"else("admin"if isadm else"user");dash={"vendor":"Vendor Dashboard 🏪","pending":"Vendor Application Pending ⏳"}.get(rl,"Become a Vendor 🏪")
 n_in=inbox_unread(uid)
 dl,dt,db=("/admin","Admin Dashboard","Admin")if isadm else("/vendor",{"vendor":"Vendor Dashboard","pending":"Vendor Application"}.get(rl,"Become a Vendor"),{"vendor":"Vendor","pending":"Pending"}.get(rl,"New"))
 def row(href,ic,lab,badge="",extra=""):return f"<a href='{href}'{extra}><span class=pi>{ico(ic)}</span><span class=pl>{lab}</span>{f'<span class=pb>{badge}</span>'if badge else''}<span class=pc>›</span></a>"
 h=f"<h1 class=pt>Profile</h1><p class=sub>Account & settings</p><div class=prof><div class=phead><div class='cav cav2 big'>{esc((uname or '?')[:1].upper())}</div><div class=pm><b>@{esc(uname or 'user')}</b><small>ID {uid}{' • '+esc(uemail) if uemail else ''}</small></div><a class=pbal href='/wallet'><small>Balance</small><b>₦{b:,}</b></a></div>"
 h+=f"<div class=pstats><a href='/my-logs'><small>Logs</small><b>{logs:,}</b></a><a href='/my-numbers'><small>Numbers</small><b>{nums:,}</b></a><a href='/my-boosts'><small>Boosts</small><b>{boosts:,}</b></a><a href='/wallet'><small>Spent</small><b>{short_naira(s)}</b></a></div>"
 h+="<div class=pmenu>"+row("/wallet","wallet","Wallet",f"₦{b:,}")+row("/inbox","bell","Notifications",f"{n_in if n_in<100 else '99+'}"if n_in else"")+row("/refer","ref","Refer & Earn","Earn ₦100")+row("/support","sup","Support","", " onclick='return window.openChat?openChat():true'")+row(dl,"dash",dt,db)+"</div>"
 h+=f"<div class=pmenu><details><summary><span class=pi>{ico('mail')}</span><span class=pl>Email Login<small>{esc(uemail) if uemail else 'Add email & password to log in without Telegram'}</small></span><span class=pc>›</span></summary><form method=post action='/set-email'><label>Email</label><input type=email name=email required value='{esc(uemail)}'><label>Password</label><input type=password name=password required minlength=6><button class=btn>Save Email & Password</button></form></details></div>"
 h+=f"<a class=plog href='/logout'>{ico('out')}Log Out</a></div>{INSTALL_CARD}"
 return page(uid,"Profile","profile",h)
@web.route("/logout")
def web_logout():
 resp=make_response(redirect("/"));resp.delete_cookie("dleo_uid");return resp
@web.route("/dashboard")
def web_dashboard_old():return redirect("/vendor")
@web.route("/vendor")
def web_dashboard():
 uid=web_uid()
 if not uid:return need_login()
 if web_is_admin(uid):return redirect("/admin")
 me=q("SELECT username FROM users WHERE user_id=%s",(uid,),1);uname=me[0]if me and me[0]else"";v=q("SELECT status,role FROM vendors WHERE user_id=%s",(uid,),1);rl="vendor"if v and v[0]=="approved"else"pending"if v and v[0]=="pending"else("adminonly"if is_admin(uid,uname)else"user")
 if rl=="user":
  h="<h1>Become a Vendor 🏪</h1><p class=sub>Sell logs and earn 80% after 24hrs.</p><div class=card><form method=post action='/become-vendor'><label>Full Name</label><input name=full_name required><label>WhatsApp Number</label><input name=whatsapp_number required><label>Calling Number</label><input name=calling_number required><label>Bank Name</label><input name=bank_name required><label>Account Number</label><input name=account_number required inputmode=numeric><label>Account Name</label><input name=account_name required><button class=btn>Apply ✅</button></form></div>"
 elif rl=="adminonly":h="<h1>Dashboard</h1><div class=card>Admin tools are on your private admin page.<a class=btn href='/admin'>Open Admin</a><a class='btn btn2' href='/profile'>Back to Profile</a></div>"
 elif rl=="pending":h="<h1>Vendor Application ⏳</h1><div class=card>Your application dey pending approval.<a class=btn href='/profile'>Back to Profile</a></div>"
 else:
  title={"admin":"Admin Dashboard 🛡️","vendor":"Vendor Dashboard 🏪"}[rl];pct={"admin":100,"vendor":80}[rl];titles=q("SELECT COUNT(*)FROM log_products WHERE vendor_id=%s",(uid,),1)[0];stock=q("SELECT COUNT(*)FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE p.vendor_id=%s AND s.status='available'",(uid,),1)[0];sales=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s",(uid,),1);pend=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status NOT IN('paid','rejected')",(uid,),1);extra="";btns="<div class=dgrid>"+dcard("/dashboard/add-log","➕","Add Log Stock")+dcard("/dashboard/my-logs","📋","My Logs",f"{titles} titles • {stock} in stock")+dcard("/dashboard/sales","🧾","Sales & Payouts",f"{pend[0]} pending")+dcard("/dashboard/my-categories","🗂️","My Categories","Pause / resume")+dcard("/dashboard/edit-details","🏦","Bank Details","For payouts")+dcard("/support","🎧","Support","Chat with admin")+"</div>"
  h=f"<h1>{title}</h1><p class=sub>You earn {pct}% of every sale, paid 24 hours after the sale.</p><div class=stats><div class=stat><small>Total earned</small><b>₦{sales[1]:,}</b></div><div class=stat><small>Pending</small><b>₦{pend[1]:,}</b><em>{pend[0]} payouts</em></div><div class=stat><small>Sales</small><b>{sales[0]:,}</b></div><div class=stat><small>In stock</small><b>{stock:,}</b><em>{titles} titles</em></div></div>{extra}{btns}<a class='btn btn2' href='/profile'>Back to Profile</a>"
 return page(uid,"Dashboard","dashboard",h)
@web.route("/become-vendor",methods=["POST"])
def web_become_vendor():
 uid=web_uid()
 if not uid:return need_login()
 try:
  f=request.form;vals=[f.get(k,"").strip()for k in("full_name","whatsapp_number","calling_number","bank_name","account_number","account_name")]
  if not all(vals):return page(uid,"Become a Vendor","profile","<div class=card>❌ Fill all fields.<a class=btn href='/vendor'>Back</a></div>")
  me=q("SELECT username FROM users WHERE user_id=%s",(uid,),1);uname=me[0]if me and me[0]else""
  q("UPDATE vendors SET username=%s,status='pending',role='vendor',full_name=%s,whatsapp_number=%s,calling_number=%s,bank_name=%s,account_number=%s,account_name=%s WHERE user_id=%s",(uname,*vals,uid))
  q("INSERT INTO vendors(user_id,username,status,role,full_name,whatsapp_number,calling_number,bank_name,account_number,account_name) SELECT %s,%s,'pending','vendor',%s,%s,%s,%s,%s,%s WHERE NOT EXISTS (SELECT 1 FROM vendors WHERE user_id=%s)",(uid,uname,*vals,uid))
  CACHE.pop(f"role:{uid}",None)
  try:
   sup=super_id()
   if sup:send(sup,f"🏪 VENDOR APPLICATION (Website)\n@{uname} ({uid})\nName: {vals[0]}\nWhatsApp: {vals[1]}\nCalling: {vals[2]}\nBank: {vals[3]}\nAccount Number: {vals[4]}\nAccount Name: {vals[5]}")
  except Exception as e:print("VENDOR NOTIFY",repr(e),flush=True)
  return page(uid,"Become a Vendor","profile","<div class=card>✅ Application submitted. Admin go review am.<a class=btn href='/profile'>Back to Profile</a></div>")
 except Exception as e:
  print("VENDOR APPLY ERROR",repr(e),flush=True)
  return page(uid,"Become a Vendor","profile",f"<div class=card>❌ Error: {esc(repr(e))}<a class=btn href='/vendor'>Back</a></div>")
def tx(uid,amt,typ,note):
 try:q("INSERT INTO transactions(user_id,amount,type,note,created_at)VALUES(%s,%s,%s,%s,%s)",(uid,amt,typ,note,now()))
 except Exception as e:print("TX",repr(e),flush=True)
 try:bg(tx_notify,uid,amt,typ,note)
 except Exception as e:print("TX NOTIFY",repr(e),flush=True)
def tx_notify(uid,amt,typ,note):
 """Inbox + phone notification for every wallet transaction: what happened, amount, new balance, date and time."""
 try:
  n=str(note or"");low=n.lower();amt=int(amt or 0)
  if n in("Paystack funding","Referral bonus"):return  # these two send their own notification
  if typ=="purchase":
   if low.startswith("log "):t,l,what="🪵 Log purchased","/my-logs",n[4:]
   elif low.startswith("boost "):t,l,what="🚀 Boost order placed","/my-boosts",n[6:]
   else:t,l,what="📞 Number purchased","/my-numbers",n
  elif"refund"in low:t,l,what="↩️ Refund","/wallet",n
  elif low.startswith("admin"):t,l,what="🛠️ Balance updated by admin","/wallet",n
  else:t,l,what="💳 Wallet credit","/wallet",n
  b=bal(uid)[0];body=f"{what}\nAmount: {'+'if amt>0 else'-'}₦{abs(amt):,}\nNew balance: ₦{b:,}\n{fmt_ts(time.time())}"
  notif_add(uid,t,body,l,"tx");push_user(uid,t,body.replace("\n"," • "),l)
 except Exception as e:print("TX NOTIFY",repr(e),flush=True)
@web.route("/guest")
def web_guest():
 # guest accounts are no longer created; anyone can browse without an account
 return redirect("/")
SUPINIT=[]
def support_init():
 """Support tables. Only ADDs (IF NOT EXISTS) so live chats survive. Runs once per process."""
 if SUPINIT:return
 q("CREATE TABLE IF NOT EXISTS support_tickets(id SERIAL PRIMARY KEY,user_id BIGINT,subject TEXT,status TEXT DEFAULT 'open',created_at TEXT)")
 q("CREATE TABLE IF NOT EXISTS support_messages(id SERIAL PRIMARY KEY,ticket_id INT,sender_id BIGINT,is_admin BOOLEAN DEFAULT FALSE,message TEXT,created_at TEXT)")
 for c in("updated_at TEXT","source TEXT"):q(f"ALTER TABLE support_tickets ADD COLUMN IF NOT EXISTS {c}")
 # no DEFAULT on purpose: old messages stay NULL = already read, so nobody gets a flood of old unread badges
 for c in("read_by_admin BOOLEAN","read_by_user BOOLEAN","media_url TEXT","media_type TEXT","media_poster TEXT","media_public_id TEXT","media_uploaded_at TEXT","media_expired BOOLEAN"):q(f"ALTER TABLE support_messages ADD COLUMN IF NOT EXISTS {c}")
 q("ALTER TABLE support_map ADD COLUMN IF NOT EXISTS ticket_id INT")
 q("CREATE INDEX IF NOT EXISTS support_messages_ticket_idx ON support_messages(ticket_id)")
 q("CREATE INDEX IF NOT EXISTS support_tickets_user_idx ON support_tickets(user_id)")
 SUPINIT.append(1)
def web_role(uid):
 me=q("SELECT username FROM users WHERE user_id=%s",(uid,),1);uname=me[0]if me and me[0]else""
 if uid>0 and uname.lower()==SUPER:return"admin",uname
 v=q("SELECT status,role FROM vendors WHERE user_id=%s",(uid,),1)
 return((v[1]or"vendor")if v and v[0]=="approved"else"pending"if v and v[0]=="pending"else"user"),uname
def web_is_admin(uid):
 """Only the super admin (SUPER_ADMIN_USERNAME, Telegram account) is admin on the website."""
 try:
  if not uid or int(uid)<=0:return False
  r=q("SELECT username FROM users WHERE user_id=%s",(uid,),1)
  return bool(r and r[0]and r[0].lower()==SUPER)
 except Exception:return False
def _uinfo(uid):
 r=q("SELECT username,COALESCE(balance,0)FROM users WHERE user_id=%s",(uid,),1)
 return((r[0]or"")if r else""),(r[1]if r else 0)
def cld_cfg():
 """Cloudinary from CLOUDINARY_URL (cloudinary://KEY:SECRET@CLOUD) or the 3 separate variables. Never printed."""
 u=(os.getenv("CLOUDINARY_URL")or"").strip()
 m=re.match(r"cloudinary://([^:]+):([^@]+)@(.+)$",u)
 if m:return m.group(3).strip(),m.group(1).strip(),m.group(2).strip()
 c,k,x=[(os.getenv(n)or"").strip()for n in("CLOUDINARY_CLOUD_NAME","CLOUDINARY_API_KEY","CLOUDINARY_API_SECRET")]
 return(c,k,x)if c and k and x else None
CLD_FOLDER="dleoplug/support"
SUP_MAX=20*1024*1024;SUP_KEEP_DAYS=30
def cld_sign(params,secret):
 return hashlib.sha1(("&".join(f"{k}={params[k]}"for k in sorted(params))+secret).encode()).hexdigest()
def cld_media(f):
 """Check a finished Cloudinary upload (signed by Cloudinary) and build fast delivery links. None if no/invalid media."""
 pid=(f.get("media_id")or"").strip();ver=(f.get("media_ver")or"").strip();sig=(f.get("media_sig")or"").strip();rt=(f.get("media_rt")or"").strip();fmt=re.sub(r"[^a-z0-9]","",(f.get("media_fmt")or"").lower())[:8]
 cfg=cld_cfg()
 if not(pid and ver and sig and cfg)or rt not in("image","video")or not pid.startswith(CLD_FOLDER+"/")or not re.fullmatch(r"[A-Za-z0-9_\-/]+",pid)or not ver.isdigit():return None
 c,_,sec=cfg
 if not hmac.compare_digest(hashlib.sha1(f"public_id={pid}&version={ver}{sec}".encode()).hexdigest(),sig):return None
 b=f"https://res.cloudinary.com/{c}/{rt}/upload"
 try:sz=int(f.get("media_bytes")or 0)
 except Exception:sz=0
 if sz>SUP_MAX:return None  # 20MB limit for photos and videos
 if rt=="image":return{"url":f"{b}/f_auto,q_auto,c_limit,w_1600/v{ver}/{pid}","type":"image","poster":"","pid":pid}
 try:big=int(f.get("media_bytes")or 0)>40*1024*1024
 except Exception:big=False
 url=f"{b}/v{ver}/{pid}.{fmt or 'mp4'}"if big else f"{b}/q_auto,vc_auto,c_limit,w_720/v{ver}/{pid}.mp4"
 return{"url":url,"type":"video","poster":f"{b}/so_0,c_limit,w_480,q_auto/v{ver}/{pid}.jpg","pid":pid}
def media_label(m):return("📷 Photo"if m and m.get("type")=="image"else"🎥 Video")if m else""
def sup_text(msg,m):
 """Text for Telegram/admin alerts: caption + the photo/video link."""
 return((msg+"\n")if msg else"")+(f"{media_label(m)}: {m['url']}"if m else"")
@web.route("/support/media/sign",methods=["POST"])
def web_media_sign():
 uid=web_uid()
 if not uid:return{"ok":False,"error":"Please log in."},401
 cfg=cld_cfg()
 if not cfg:return{"ok":False,"error":"Photo and video sending is not set up yet."},503
 c,k,sec=cfg;rt="video"if request.form.get("kind")=="video"else"image";ts=str(int(time.time()))
 p={"folder":CLD_FOLDER,"timestamp":ts}
 return{"ok":True,"url":f"https://api.cloudinary.com/v1_1/{c}/{rt}/upload","api_key":k,"timestamp":ts,"folder":CLD_FOLDER,"signature":cld_sign(p,sec)}
def sup_notify(tid,uid,body,head,subj=None):
 """Telegram notification to super admin. Swipe-reply on it answers this exact ticket (support_map)."""
 try:
  sid=super_id()
  if not sid:return
  uname,b=_uinfo(uid)
  t=f"{head}\n@{uname or '-'}\nUser ID: {uid}\nBalance: ₦{b:,}"+(f"\nSubject: {subj}"if subj else"")+f"\n\n{str(body)[:3300]}\n\nSwipe-reply to reply."
  mid=send(sid,t)
  if mid:q("INSERT INTO support_map(admin_msg_id,user_id,ticket_id)VALUES(%s,%s,%s)ON CONFLICT(admin_msg_id)DO UPDATE SET user_id=EXCLUDED.user_id,ticket_id=EXCLUDED.ticket_id",(mid,uid,tid))
 except Exception as e:print("SUPPORT NOTIFY",repr(e),flush=True)
def sup_add(tid,sender,is_admin,text,media=None):
 """Save one chat message (text and/or one photo/video). A user message re-opens a closed ticket."""
 m=media or{}
 mid=q("INSERT INTO support_messages(ticket_id,sender_id,is_admin,message,created_at,read_by_admin,read_by_user,media_url,media_type,media_poster,media_public_id,media_uploaded_at)VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)RETURNING id",(tid,sender,bool(is_admin),text,now(),bool(is_admin),not is_admin,m.get("url"),m.get("type"),m.get("poster"),m.get("pid"),now()if m.get("url")else None),1)[0]
 q("UPDATE support_tickets SET updated_at=%s"+(""if is_admin else",status='open'")+" WHERE id=%s",(now(),tid))
 return mid
def sup_new(uid,subj,text,source="web",media=None):
 tid=q("INSERT INTO support_tickets(user_id,subject,status,created_at,updated_at,source)VALUES(%s,%s,'open',%s,%s,%s)RETURNING id",(uid,subj,now(),now(),source),1)[0]
 sup_add(tid,uid,False,text,media);return tid
def sup_user_msg(uid,uname,text,tid=None,source="telegram"):
 """Message from a user in the bot: goes into their ticket (or a new one) and to admin Telegram."""
 support_init()
 t=q("SELECT id,subject FROM support_tickets WHERE id=%s AND user_id=%s",(tid,uid),1)if tid else None
 if not t:t=q("SELECT id,subject FROM support_tickets WHERE user_id=%s AND COALESCE(source,'web')=%s AND status='open' ORDER BY id DESC LIMIT 1",(uid,source),1)
 if t:
  tid,subj=t;sup_add(tid,uid,False,text);head=f"Support 🎧 • Ticket #{tid}"
 else:
  subj="Telegram Support";tid=sup_new(uid,subj,text,source);head=f"Support 🎧 • New Ticket #{tid}"
 sup_notify(tid,uid,text,head,subj);return tid
def sup_admin_reply(tid,uid,text,admin_id=0,media=None):
 """Admin reply (Telegram swipe-reply or dashboard). Saved in the website chat and sent to the user's Telegram."""
 support_init()
 if tid:
  t=q("SELECT user_id FROM support_tickets WHERE id=%s",(tid,),1)
  if t:
   uid=t[0];sup_add(tid,admin_id or super_id()or 0,True,text,media)
   q("UPDATE support_messages SET read_by_admin=TRUE WHERE ticket_id=%s AND is_admin=FALSE AND read_by_admin=FALSE",(tid,))
  else:tid=None
 try:push_user(uid,"🎧 Support reply",str(text or media_label(media))[:150],f"/support/{tid}"if tid else"/support")
 except Exception as e:print("SUPPORT PUSH",repr(e),flush=True)
 if uid and int(uid)>0:
  kb={"inline_keyboard":[[{"text":"Reply 🎧","callback_data":f"supt:{tid}"if tid else"support"}]]}
  if media:
   cap=(f"Support 🎧 Reply\n\n{text}"if text else"Support 🎧 Reply")+(f"\n\nTicket #{tid}"if tid else"")
   j=tg_call("sendPhoto"if media["type"]=="image"else"sendVideo",{"chat_id":uid,("photo"if media["type"]=="image"else"video"):media["url"],"caption":cap[:1000],"reply_markup":kb})
   if not(isinstance(j,dict)and j.get("ok")):send(uid,cap+f"\n\n{media_label(media)}: {media['url']}",kb)
   return"telegram"
  send(uid,f"Support 🎧 Reply\n\n{text}"+(f"\n\nTicket #{tid}"if tid else""),kb);return"telegram"
 return"web"
def sup_unread(uid,admin=False):
 support_init()
 if admin:return q("SELECT COUNT(*)FROM support_messages WHERE is_admin=FALSE AND read_by_admin=FALSE",(),1)[0]
 return q("SELECT COUNT(*)FROM support_messages m JOIN support_tickets t ON t.id=m.ticket_id WHERE t.user_id=%s AND m.is_admin=TRUE AND m.read_by_user=FALSE",(uid,),1)[0]
def sup_mark(tid,admin):
 if admin:q("UPDATE support_messages SET read_by_admin=TRUE WHERE ticket_id=%s AND is_admin=FALSE AND read_by_admin=FALSE",(tid,))
 else:q("UPDATE support_messages SET read_by_user=TRUE WHERE ticket_id=%s AND is_admin=TRUE AND read_by_user=FALSE",(tid,))
def sup_poll(tid,admin):
 try:after=int(request.args.get("after",0)or 0)
 except Exception:after=0
 if request.args.get("seen"):sup_mark(tid,admin)
 rows=q("SELECT id,is_admin,message,created_at,media_url,media_type,media_poster,COALESCE(media_expired,FALSE)FROM support_messages WHERE ticket_id=%s AND id>%s ORDER BY id LIMIT 500",(tid,after))or[]
 # highest id of the viewer's own messages that the other side has read (NULL = old message = read)
 lr=q("SELECT COALESCE(MAX(id),0)FROM support_messages WHERE ticket_id=%s AND is_admin=%s AND COALESCE("+("read_by_user"if admin else"read_by_admin")+",TRUE)",(tid,bool(admin)),1)[0]
 st=q("SELECT status FROM support_tickets WHERE id=%s",(tid,),1)
 return{"msgs":[{"id":i,"me":bool(a)==bool(admin),"admin":bool(a),"text":m or"","at":c or"","media":""if ex else(mu or""),"mt":mt or"","poster":""if ex else(mp or""),"expired":bool(ex)}for i,a,m,c,mu,mt,mp,ex in rows],"lastread":lr,"status":st[0]if st else""}
def sup_list(uid=None,admin=False,st=""):
 un="m.is_admin=FALSE AND m.read_by_admin=FALSE"if admin else"m.is_admin=TRUE AND m.read_by_user=FALSE"
 sql=("SELECT t.id,t.subject,t.status,t.user_id,u.username,l.message,l.created_at,l.is_admin,(SELECT COUNT(*)FROM support_messages m WHERE m.ticket_id=t.id AND "+un+"),COALESCE(t.source,'web'),t.created_at "
  "FROM support_tickets t LEFT JOIN users u ON u.user_id=t.user_id LEFT JOIN LATERAL(SELECT id,COALESCE(NULLIF(message,''),CASE media_type WHEN 'image' THEN '📷 Photo' WHEN 'video' THEN '🎥 Video' END)message,created_at,is_admin FROM support_messages WHERE ticket_id=t.id ORDER BY id DESC LIMIT 1)l ON TRUE")
 conds=[];a=[]
 if not admin:conds.append("t.user_id=%s");a.append(uid)
 if st in("open","closed"):conds.append("t.status=%s");a.append(st)
 if conds:sql+=" WHERE "+" AND ".join(conds)
 return q(sql+" ORDER BY COALESCE(l.id,0)DESC,t.id DESC LIMIT 150",tuple(a))or[]
SUP_TIME_JS="<script>document.querySelectorAll('time[data-t]').forEach(function(e){var d=new Date(e.dataset.t);if(isNaN(d))return;var t=new Date(),y=new Date();y.setDate(t.getDate()-1);e.textContent=d.toDateString()==t.toDateString()?d.toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}):d.toDateString()==y.toDateString()?'Yesterday':d.toLocaleDateString([],{day:'numeric',month:'short'})})</script>"
def sup_list_html(rows,admin,base):
 h="<div class=clist>"
 for tid,subj,st,owner,un,last,at,lastadm,unread,src,cr in rows:
  av=f"<div class='cav cav2'>{esc((un or '?')[:1].upper())}</div>"if admin else f"<img class=cav src='{LOGO}' alt=''>"
  prev=("You: "if last is not None and bool(lastadm)==bool(admin)else"")+(last or"")
  who=f"@{esc(un or owner)} • "if admin else""
  badge=f"<i class=cbadge>{unread}</i>"if unread else""
  tg=" <span class=cst>Telegram</span>"if src=="telegram"else""
  h+=f"<a class='citem{' unread'if unread else''}' href='{base}/{tid}'>{av}<div class=cmid><div class=crow><b>{esc(subj or 'Support')}</b><time data-t='{esc(at or cr or '')}'></time></div><div class=crow><span class=cprev>{who}{esc(prev[:90])}</span>{badge}</div><div><span class='cst {'cst-open'if st=='open'else'cst-closed'}'>{esc(st or 'open')}</span>{tg}</div></div></a>"
 return h+"</div>"+SUP_TIME_JS
CHAT_TPL="""<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1,interactive-widget=resizes-content'><meta name=robots content=noindex><meta name=theme-color content='#121212'>__FONT__<title>Support | DLEO PLUG</title><style>__CSS__</style></head><body class=chatbody><div class=chat id=chat><header class=chead><a class=cback href='__BACK__' aria-label=Back>&#8592;</a>__AVATAR__<div class=cname><b>__NAME__</b><small>__SUB__</small></div>__ACTION__</header><div class=cmsgs id=msgs><div class=cempty id=empty>Loading messages...</div></div><div class=cprevbar id=pbar hidden><div class=cpthumb id=pthumb></div><div class=cpinfo><b id=pname></b><div class=cpbar><i id=pprog></i></div><small id=pstat>Ready to send</small></div><button type=button class=cpx id=pclear aria-label='Remove file'>✕</button></div><form class=ccomp id=comp method=post action='__BASE__'><button type=button class=cattach id=attach aria-label='Send photo or video' __MEDIAHIDE__><svg viewBox='0 0 24 24' width=22 height=22 aria-hidden=true><path fill='#a9aaad' d='M16.5 6v11.5a4 4 0 0 1-8 0V5a2.5 2.5 0 0 1 5 0v10.5a1 1 0 0 1-2 0V6H10v9.5a2.5 2.5 0 0 0 5 0V5a4 4 0 0 0-8 0v12.5a5.5 5.5 0 0 0 11 0V6z'/></svg></button><input type=file id=file accept='image/jpeg,image/png,image/webp,image/gif,image/heic,image/heif,video/mp4,video/quicktime,video/webm,video/3gpp' hidden><textarea id=box name=message rows=1 placeholder='Type a message' maxlength=4000></textarea><button class=csend id=sendbtn aria-label=Send><svg viewBox='0 0 24 24' width=22 height=22 aria-hidden=true><path fill='#050505' d='M3 20.5v-6.2l9-2.3-9-2.3V3.5L22 12z'/></svg></button></form></div><div class=lbox id=lbox hidden onclick="this.hidden=true;this.innerHTML=''"></div><script>
(function(){
var EMBED=__EMBED__;if(EMBED){var cb=document.querySelector('.cback');cb.addEventListener('click',function(e){e.preventDefault();try{parent.closeChat()}catch(x){location.href='/support'}})}
var BASE='__BASE__',ADMIN=__ADMIN__,OTHER=__OTHER__,LOGO='/logo.webp?v=2',last=0,lastRead=0,lastDay='',box=document.getElementById('box'),msgs=document.getElementById('msgs'),busy=false,loaded=false;
function dkey(d){return d.toDateString()}
function dlabel(d){var t=new Date(),y=new Date();y.setDate(t.getDate()-1);if(dkey(d)==dkey(t))return'Today';if(dkey(d)==dkey(y))return'Yesterday';return d.toLocaleDateString([],{day:'numeric',month:'short',year:'numeric'})}
function hm(d){return d.toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})}
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e}
function add(m){var d=new Date(m.at);if(isNaN(d))d=new Date();var k=dkey(d);if(k!=lastDay){lastDay=k;var s=el('div','cday');s.appendChild(el('span','',dlabel(d)));msgs.appendChild(s)}
var row=el('div','crow2 '+(m.me?'mine':'theirs'));
if(!m.me){var av;if(m.admin){av=el('img','bav');av.src=LOGO;av.alt=''}else{av=el('div','bav bav2',(OTHER||'?').charAt(0).toUpperCase())}row.appendChild(av)}
var b=el('div','bub '+(m.admin?'b-adm':'b-usr'));
if(!m.me)b.appendChild(el('div','bname',m.admin?'DLEO PLUG Support':'@'+OTHER));
if(m.expired){b.appendChild(el('div','bexp',m.mt=='video'?'🎥 Video expired':'📷 Photo expired'))}else if(m.media){var mw=el('div','bmedia');if(m.mt=='video'){var v=document.createElement('video');v.controls=true;v.preload='none';v.setAttribute('playsinline','');if(m.poster)v.poster=m.poster;v.src=m.media;mw.appendChild(v)}else{var im=document.createElement('img');im.loading='lazy';im.decoding='async';im.alt='Photo';im.src=m.media.replace('w_1600','w_600');im.onclick=function(){var l=document.getElementById('lbox');l.innerHTML='';var big=document.createElement('img');big.src=m.media;l.appendChild(big);l.hidden=false};mw.appendChild(im)}b.appendChild(mw);if(!m.text)b.className+=' bonly'}
if(m.text)b.appendChild(el('div','btxt',m.text));
var meta=el('div','bmeta');meta.appendChild(el('span','',hm(d)));
if(m.me){var tk=el('span','tick','✓✓');tk.setAttribute('data-id',m.id);if(m.id<=lastRead)tk.className+=' read';meta.appendChild(tk)}
b.appendChild(meta);row.appendChild(b);msgs.appendChild(row);if(m.id>last)last=m.id}
function ticks(){var t=msgs.querySelectorAll('.tick');for(var i=0;i<t.length;i++){if(+t[i].getAttribute('data-id')<=lastRead&&t[i].className.indexOf('read')<0)t[i].className+=' read'}}
function near(){return msgs.scrollHeight-msgs.scrollTop-msgs.clientHeight<140}
function down(){msgs.scrollTop=msgs.scrollHeight}
function poll(first){if(BASE.slice(-4)=='/new'){if(!loaded){loaded=true;msgs.innerHTML='';var e0=el('div','cempty','Send us a message, photo or video. We reply here and on Telegram.');e0.id='empty';msgs.appendChild(e0)}return}fetch(BASE+'/poll?after='+last+(document.hidden?'':'&seen=1'),{credentials:'same-origin',cache:'no-store'}).then(function(r){return r.json()}).then(function(d){var n=near(),mine=false;if(!loaded){loaded=true;var e=document.getElementById('empty');if(e)e.remove()}lastRead=d.lastread||lastRead;(d.msgs||[]).forEach(function(m){if(m.id>last){add(m);if(m.me)mine=true}});ticks();if(!msgs.children.length){var e2=el('div','cempty','No messages yet. Say hello 👋');e2.id='empty';msgs.appendChild(e2)}if(first===true||n||mine)down()}).catch(function(){})}
function grow(){box.style.height='auto';box.style.height=Math.min(box.scrollHeight,120)+'px'}
var picked=null,fileIn=document.getElementById('file'),pbar=document.getElementById('pbar'),sb=document.getElementById('sendbtn');
var IMGT=/^image.(jpeg|png|webp|gif|heic|heif)$/,VIDT=/^video.(mp4|quicktime|webm|3gpp)$/;
function setStat(t,p){document.getElementById('pstat').textContent=t;if(p!=null)document.getElementById('pprog').style.width=p+'%'}
function clearPick(){picked=null;fileIn.value='';pbar.hidden=true;document.getElementById('pthumb').innerHTML='';setStat('Ready to send',0)}
document.getElementById('pclear').onclick=function(){if(!busy)clearPick()};
var at=document.getElementById('attach');if(at)at.onclick=function(){if(!busy)fileIn.click()};
fileIn.onchange=function(){var f=fileIn.files&&fileIn.files[0];if(!f)return;var isV=VIDT.test(f.type)||/[.](mp4|mov|webm|3gp)$/i.test(f.name),isI=IMGT.test(f.type)||/[.](jpe?g|png|webp|gif|heic|heif)$/i.test(f.name);
 if(!isV&&!isI){alert('Only photos (JPG, PNG, WEBP, GIF, HEIC) and videos (MP4, MOV, WEBM, 3GP) can be sent.');fileIn.value='';return}
 if(isV&&f.size>20*1024*1024){alert('Video is too large. Maximum is 20MB.');fileIn.value='';return}
 if(isI&&f.size>20*1024*1024){alert('Photo is too large. Maximum is 20MB.');fileIn.value='';return}
 picked={file:f,kind:isV?'video':'image'};var th=document.getElementById('pthumb');th.innerHTML='';var u=URL.createObjectURL(f);
 if(isV){var v=document.createElement('video');v.src=u;v.muted=true;v.preload='metadata';th.appendChild(v)}else{var i=document.createElement('img');i.src=u;th.appendChild(i)}
 document.getElementById('pname').textContent=(isV?'🎥 ':'📷 ')+f.name;setStat((f.size/1048576).toFixed(1)+' MB • tap send',0);pbar.hidden=false;box.focus()};
function shrink(f){if(!/^image.(jpeg|png|webp)$/.test(f.type))return Promise.resolve(f);return new Promise(function(res){var im=new Image();im.onload=function(){var w=im.naturalWidth,h=im.naturalHeight,r=Math.min(1,1600/Math.max(w,h));if(r==1&&f.size<700000){res(f);return}var c=document.createElement('canvas');c.width=Math.round(w*r);c.height=Math.round(h*r);c.getContext('2d').drawImage(im,0,0,c.width,c.height);c.toBlob(function(b){res(b&&b.size<f.size?b:f)},'image/jpeg',0.82)};im.onerror=function(){res(f)};im.src=URL.createObjectURL(f)})}
function upload(p){var fd0=new FormData();fd0.append('kind',p.kind);return fetch('/support/media/sign',{method:'POST',body:fd0,credentials:'same-origin'}).then(function(r){return r.json()}).then(function(sg){if(!sg.ok)throw new Error(sg.error||'Upload not available');return(p.kind=='image'?shrink(p.file):Promise.resolve(p.file)).then(function(f){if(f.size>20*1024*1024)throw new Error((p.kind=='video'?'Video':'Photo')+' is too large. Maximum is 20MB.');return new Promise(function(res,rej){var fd=new FormData();fd.append('file',f,p.file.name);fd.append('api_key',sg.api_key);fd.append('timestamp',sg.timestamp);fd.append('signature',sg.signature);fd.append('folder',sg.folder);var x=new XMLHttpRequest();x.open('POST',sg.url);x.upload.onprogress=function(e){if(e.lengthComputable)setStat('Uploading '+Math.round(e.loaded/e.total*100)+'%',Math.round(e.loaded/e.total*100))};x.onload=function(){try{var j=JSON.parse(x.responseText)}catch(z){j={}}if(x.status==200&&j.public_id)res({j:j,size:f.size});else rej(new Error((j.error&&j.error.message)||'Upload failed'))};x.onerror=function(){rej(new Error('Upload failed. Check your connection.'))};x.send(fd)})})})}
function post(f,t){return fetch(BASE,{method:'POST',body:f,headers:{'X-Requested-With':'fetch'},credentials:'same-origin'}).then(function(r){if(!r.ok)throw 0;return r.json().catch(function(){return{}})}).then(function(d){if(d&&d.tid&&BASE.slice(-4)=='/new'){BASE=(ADMIN?'/admin/support/':'/support/')+d.tid;loaded=false}busy=false;sb.disabled=false;poll(true)})}
function send(){var t=box.value.trim();if((!t&&!picked)||busy)return;busy=true;sb.disabled=true;var e=document.getElementById('empty');if(e)e.remove();var f=new FormData();f.append('message',t);
 if(!picked){box.value='';grow();post(f,t).catch(function(){busy=false;sb.disabled=false;box.value=t;grow();alert('Message not sent. Check your connection and try again.')});return}
 var p=picked;setStat('Preparing…',3);upload(p).then(function(u){var j=u.j;f.append('media_id',j.public_id);f.append('media_ver',j.version);f.append('media_sig',j.signature);f.append('media_rt',j.resource_type);f.append('media_fmt',j.format||'');f.append('media_bytes',u.size);setStat('Sending…',100);box.value='';grow();return post(f,t).then(clearPick)}).catch(function(err){busy=false;sb.disabled=false;setStat('❌ '+(err&&err.message?err.message:'Not sent'),0);alert((err&&err.message)||'Not sent. Try again.')})}
document.getElementById('comp').addEventListener('submit',function(e){e.preventDefault();send();box.focus()});
box.addEventListener('keydown',function(e){if(e.key=='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();send()}});
box.addEventListener('input',grow);
function fit(){var v=window.visualViewport;document.getElementById('chat').style.height=(v?v.height:window.innerHeight)+'px';window.scrollTo(0,0)}
if(window.visualViewport){window.visualViewport.addEventListener('resize',function(){var n=near();fit();if(n)down()})}
window.addEventListener('resize',fit);fit();
box.addEventListener('focus',function(){setTimeout(function(){fit();down()},300)});
poll(true);setInterval(poll,3000);document.addEventListener('visibilitychange',function(){if(!document.hidden)poll()});
})();
</script></body></html>"""
def chat_page(tid,subj,status,admin,other,back,base,action="",embed=False):
 if admin:
  av=f"<div class='chav chav2'>{esc((other or '?')[:1].upper())}</div>";name=esc(subj or"Support");sub=f"@{esc(other)} • Ticket #{tid} • {esc(status)}"
 else:
  av=f"<img class=chav src='{LOGO}' alt='' width=40 height=40>";name="DLEO PLUG Support";sub=f"{esc(subj or 'Support')} • Ticket #{tid} • {esc(status)}"if tid else"We usually reply fast"
 r=CHAT_TPL
 # fixed values first, user-provided values last
 for k,v in[("__FONT__",FONT),("__CSS__",CSS),("__EMBED__","true"if embed else"false"),("__MEDIAHIDE__",""if cld_cfg()else"hidden"),("__BACK__",back),("__BASE__",base),("__ADMIN__","true"if admin else"false"),("__ACTION__",action),("__AVATAR__",av),("__OTHER__",json.dumps(str(other or"")).replace("</","<\\/")),("__SUB__",sub),("__NAME__",name)]:r=r.replace(k,v)
 return r
@web.route("/support",methods=["GET","POST"])
def web_support():
 uid=web_uid()
 if not uid:return need_login()
 support_init()
 if web_is_admin(uid):return redirect("/admin/support")
 if request.method=="POST":
  msg=request.form.get("message","").strip()[:4000];subj=(request.form.get("subject","Support").strip()or"Support")[:80]
  if msg:
   tid=sup_new(uid,subj,msg,"web");sup_notify(tid,uid,msg,f"🎧 Website Support Ticket #{tid}",subj)
   return redirect(f"/support/{tid}")
  return redirect("/support")
 rows=sup_list(uid,False)
 h="<div class=row style='margin-top:18px'><h1 style='margin:0'>Support 🎧</h1><button type=button class=btn style='width:auto;margin:0;padding:10px 16px' onclick=\"var f=document.getElementById('newchat');f.hidden=!f.hidden;if(!f.hidden)f.querySelector('input').focus()\">✏️ New Chat</button></div><p class=sub>Chat with DLEO PLUG Support. Replies show here and on Telegram.</p>"
 h+=f"<div id=newchat class=card{'' if not rows else ' hidden'}><form method=post><label>Subject</label><input name=subject maxlength=80 placeholder='Payment, number, log, boost...'><label>Message</label><textarea name=message required rows=3 maxlength=4000 placeholder='Write your message...'></textarea><button class=btn>Start Chat</button></form></div>"
 h+=sup_list_html(rows,False,"/support")if rows else"<div class=card style='margin-top:12px'>No chats yet. Write your first message above.</div>"
 h+="<script>(function(){var n=-1;function u(){fetch('/support/unread',{credentials:'same-origin'}).then(function(r){return r.json()}).then(function(d){if(n>=0&&d.n!=n&&document.getElementById('newchat').hidden)location.reload();n=d.n}).catch(function(){})}u();setInterval(u,8000)})()</script>"
 return page(uid,"Support","support",h)
@web.route("/support/unread")
def web_support_unread():
 uid=web_uid()
 if not uid:return{"n":0}
 try:
  o={"n":sup_unread(uid,web_is_admin(uid))}
  try:
   o["i"]=inbox_unread(uid)
   if o["i"]:
    t=q("SELECT title FROM notifications WHERE user_id=%s OR user_id IS NULL ORDER BY id DESC LIMIT 1",(uid,),1);o["it"]=t[0]if t else""
  except Exception:pass
  return o
 except Exception:return{"n":0}
@web.route("/support/<int:tid>",methods=["GET","POST"])
def web_support_ticket(tid):
 uid=web_uid()
 if not uid:return need_login()
 support_init()
 if web_is_admin(uid):return redirect(f"/admin/support/{tid}")
 t=q("SELECT user_id,subject,status FROM support_tickets WHERE id=%s",(tid,),1)
 if not t or t[0]!=uid:return page(uid,"Support","support","<div class=card style='margin-top:16px'>❌ Chat not found.<a class=btn href='/support'>Back to Support</a></div>")
 if request.method=="POST":
  msg=request.form.get("message","").strip()[:4000];md=cld_media(request.form)
  if msg or md:sup_add(tid,uid,False,msg,md);sup_notify(tid,uid,sup_text(msg,md),f"🎧 Ticket #{tid} • New Reply (Website)",t[1])
  if request.headers.get("X-Requested-With")=="fetch":return{"ok":True}
  return redirect(f"/support/{tid}")
 sup_mark(tid,False)
 emb=request.args.get("embed")=="1"
 return chat_page(tid,t[1],t[2],False,"","/support",f"/support/{tid}",embed=emb)
@web.route("/support/open")
def web_support_open():
 """Floating 🎧 button: opens the latest chat (or a new one) right on top of the current page."""
 uid=web_uid()
 if not uid:return need_login()
 support_init()
 if web_is_admin(uid):return redirect("/admin/support")
 t=q("SELECT id,subject,status FROM support_tickets WHERE user_id=%s ORDER BY COALESCE(updated_at,created_at)DESC,id DESC LIMIT 1",(uid,),1)
 emb=request.args.get("embed")=="1"
 if t:sup_mark(t[0],False);return chat_page(t[0],t[1],t[2],False,"","/support",f"/support/{t[0]}",embed=emb)
 return chat_page(0,"Support","open",False,"","/support","/support/new",embed=emb)
@web.route("/support/new",methods=["POST"])
def web_support_new():
 uid=web_uid()
 if not uid:return{"ok":False},401
 support_init()
 msg=request.form.get("message","").strip()[:4000];md=cld_media(request.form)
 if not(msg or md):return{"ok":False},400
 tid=sup_new(uid,"Support",msg,"web",md);sup_notify(tid,uid,sup_text(msg,md),f"🎧 Website Support Ticket #{tid}","Support")
 return{"ok":True,"tid":tid}
@web.route("/support/<int:tid>/poll")
def web_support_poll(tid):
 uid=web_uid()
 if not uid:return{"msgs":[]},401
 t=q("SELECT user_id FROM support_tickets WHERE id=%s",(tid,),1)
 if not t or t[0]!=uid:return{"msgs":[]},404
 return sup_poll(tid,False)
def dash_guard(uid,admin=False):
 rl,uname=web_role(uid)
 if admin and rl!="admin":return None
 if rl not in("admin","vendor"):return None
 return rl,uname
@web.route("/dashboard/add-log",methods=["GET","POST"])
def dash_add_log():
 uid=web_uid()
 if not uid:return need_login()
 if not dash_guard(uid):return redirect("/dashboard")
 if request.method=="POST":
  cat=request.form.get("category","").strip();title=request.form.get("title","").strip();price=int(re.sub(r"[^0-9]","",request.form.get("price",""))or 0);desc=request.form.get("description","").strip();backs=stock_from_form()
  if not cat or not title or price<=0 or not backs:return vpage(uid,"Add Log","<div class=card>❌ Fill category, title, price and at least one Log box (preview is optional).<a class=btn href='/dashboard/add-log'>Back</a></div>")
  pid=q("INSERT INTO log_products(category,title,price,vendor_id,status,description)VALUES(%s,%s,%s,%s,'active',%s)RETURNING id",(cat,title,price,uid,desc),1)[0]
  stock_insert(pid,backs)
  return vpage(uid,"Add Log",f"<div class=card>✅ Log added.<br>{esc(cat)} | {esc(title)} | ₦{price:,}<br>Backend: {len(backs)}<a class=btn href='/dashboard/my-logs'>My Logs</a></div>")
 cats=q("SELECT name FROM log_categories ORDER BY name")or[]
 opts="".join(f"<option>{esc(c[0])}</option>"for c in cats)
 h=f"<h1>Add Log Stock 🪵</h1><div class=card><form method=post><label>Category</label><select name=category>{opts}</select><label>Title</label><input name=title required><label>Description</label><textarea name=description rows=4 placeholder='Write product details...'></textarea><label>Price Per Log</label><input name=price type=number required min=1><h3>Stock</h3><p class=muted>One log per box. Add a preview for each so buyers can choose before paying.</p>"+STOCK_BOXES+"<button class=btn>Add Log</button></form></div>"
 return vpage(uid,"Add Log",h)
@web.route("/dashboard/my-logs")
def dash_my_logs():
 uid=web_uid()
 if not uid:return need_login()
 if not dash_guard(uid):return redirect("/dashboard")
 rows=q("SELECT p.id,p.category,p.title,p.price,COALESCE(p.status,'active'),COUNT(s.id)FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available'WHERE p.vendor_id=%s GROUP BY p.id ORDER BY p.id DESC",(uid,))or[]
 h="<h1>My Logs 📋</h1><a class=btn href='/dashboard/add-log'>Add Log Stock 🪵</a>"
 if not rows:h+="<div class=card style='margin-top:12px'>No logs yet.</div>"
 for pid,cat,title,price,status,n in rows:h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(cat)} • {esc(status)}</span><h3>{esc(title)}</h3><div class=price>₦{price:,}</div><p class=muted>Backend available: {n}</p><div class=acts><a class=sbtn href='/dashboard/my-logs/{pid}/edit'>✏️ Edit</a><a class=sbtn href='/dashboard/my-logs/{pid}/backend'>🔑 Backend</a></div><form method=post action='/dashboard/my-logs/{pid}/toggle'><button class='btn btn2'>{'⏸ Pause'if status=='active'else'▶️ Resume'} Title</button></form><form method=post action='/dashboard/my-logs/{pid}/add'><label>Add Backend, one per line</label><textarea name=backends rows=3></textarea><button class=btn>Add Backend</button></form><form method=post action='/dashboard/my-logs/{pid}/delete' onsubmit=\"return confirm('Delete this title?')\"><button class='btn btn2'>Delete Title 🗑️</button></form></div>"
 return vpage(uid,"My Logs",h)
@web.route("/dashboard/my-logs/<int:pid>/<action>",methods=["POST"])
def dash_my_log_action(pid,action):
 uid=web_uid()
 if not uid:return need_login()
 if not dash_guard(uid):return redirect("/dashboard")
 if action=="toggle":
  r=q("SELECT COALESCE(status,'active')FROM log_products WHERE id=%s AND vendor_id=%s",(pid,uid),1);ns="paused"if r and r[0]=="active"else"active";q("UPDATE log_products SET status=%s WHERE id=%s AND vendor_id=%s",(ns,pid,uid))
 elif action=="add":
  if q("SELECT 1 FROM log_products WHERE id=%s AND vendor_id=%s",(pid,uid),1):
   for line in[x.strip()for x in request.form.get("backends","").splitlines()if x.strip()]:q("INSERT INTO log_stock(product_id,details)VALUES(%s,%s)",(pid,line))
 elif action=="delete":
  vendor_delete(uid,"id=%s",(pid,))
 return redirect("/dashboard/my-logs")
@web.route("/dashboard/my-categories")
def dash_my_cats():
 uid=web_uid()
 if not uid:return need_login()
 if not dash_guard(uid):return redirect("/dashboard")
 rows=q("SELECT p.category,COALESCE(cs.status,'active'),COUNT(DISTINCT p.id)FROM log_products p LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category WHERE p.vendor_id=%s GROUP BY p.category,cs.status ORDER BY p.category",(uid,))or[]
 h="<h1>My Categories 🗂️</h1>"
 if not rows:h+="<div class=card>No categories yet.</div>"
 for cat,status,n in rows:h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(status)}</span><h3>{esc(cat)}</h3><p class=muted>Your titles: {n}</p><form method=post action='/dashboard/my-categories/toggle'><input type=hidden name=category value='{esc(cat)}'><button class='btn btn2'>{'Pause'if status=='active'else'Resume'} Category</button></form></div>"
 return vpage(uid,"My Categories",h)
@web.route("/dashboard/my-categories/toggle",methods=["POST"])
def dash_my_cat_toggle():
 uid=web_uid();cat=request.form.get("category","")
 if not uid:return need_login()
 if not dash_guard(uid):return redirect("/dashboard")
 r=q("SELECT status FROM category_status WHERE owner_id=%s AND category=%s",(uid,cat),1);ns="paused"if(r[0]if r else"active")=="active"else"active"
 q("INSERT INTO category_status(owner_id,category,status)VALUES(%s,%s,%s)ON CONFLICT(owner_id,category)DO UPDATE SET status=EXCLUDED.status",(uid,cat,ns));return redirect("/dashboard/my-categories")
@web.route("/dashboard/my-stats")
def dash_my_stats():
 uid=web_uid()
 if not uid:return need_login()
 if not dash_guard(uid):return redirect("/dashboard")
 t=q("SELECT COUNT(*),COALESCE(SUM(sale_price),0),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s",(uid,),1);p=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status='paid'",(uid,),1);pend=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status NOT IN('paid','rejected')",(uid,),1)
 h=f"<h1>My Stats 📊</h1><div class=card><div class=row><span class=muted>Sales</span><b>{t[0]}</b></div><div class=row><span class=muted>Sale Amount</span><b>₦{t[1]:,}</b></div><div class=row><span class=muted>Earnings</span><b>₦{t[2]:,}</b></div><div class=row><span class=muted>Paid</span><b>{p[0]} (₦{p[1]:,})</b></div><div class=row><span class=muted>Pending</span><b>{pend[0]} (₦{pend[1]:,})</b></div></div>"
 return vpage(uid,"My Stats",h)
@web.route("/dashboard/sales")
def dash_sales():
 uid=web_uid()
 if not uid:return need_login()
 if not dash_guard(uid):return redirect("/dashboard")
 rows=q("SELECT id,order_details,sale_price,percent,amount,status,created_at,due_at FROM payouts WHERE owner_id=%s ORDER BY id DESC LIMIT 30",(uid,))or[]
 h="<h1>Sales History 🧾</h1><p class=sub>Your earning is paid after the 24-hour countdown.</p>"
 if not rows:h+="<div class=card>No sales yet.</div>"
 for pid,det,sale,pct,amt,status,created,due in rows:h+=f"<div class=card style='margin:10px 0'><span class=tag>Payout {pid}</span>{pay_badge(status,due)}<pre>{esc(det)}</pre><p>Sale ₦{sale:,} • Earning ({pct}%) ₦{amt:,}</p><p class=muted>{esc(str(created or'')[:16].replace('T',' '))} UTC</p></div>"
 return vpage(uid,"Sales",h+COUNT_JS)
@web.route("/dashboard/edit-details",methods=["GET","POST"])
def dash_edit():
 uid=web_uid()
 if not uid:return need_login()
 if not dash_guard(uid):return redirect("/dashboard")
 if request.method=="POST":
  vals=[request.form.get(k,"").strip()for k in("full_name","whatsapp_number","calling_number","bank_name","account_number","account_name")]
  q("UPDATE vendors SET full_name=%s,whatsapp_number=%s,calling_number=%s,bank_name=%s,account_number=%s,account_name=%s WHERE user_id=%s",(*vals,uid));return redirect("/dashboard")
 r=q("SELECT full_name,whatsapp_number,calling_number,bank_name,account_number,account_name FROM vendors WHERE user_id=%s",(uid,),1)or("","","","","","")
 labels=["Full Name","WhatsApp Number","Calling Number","Bank Name","Account Number","Account Name"];keys=["full_name","whatsapp_number","calling_number","bank_name","account_number","account_name"]
 h="<h1>Edit Details 🏦</h1><div class=card><form method=post>"+"".join(f"<label>{labels[i]}</label><input name={keys[i]} value='{esc(r[i])}' required>"for i in range(6))+"<button class=btn>Save Details</button></form></div>"
 return vpage(uid,"Edit Details",h)
@web.route("/admin/users")
def dash_users():
 uid=admin_uid()
 if not uid:return admin_denied()
 if not uid:return redirect("/admin")
 s=request.args.get("q","").strip().lstrip("@")[:60]
 base="SELECT user_id,username,COALESCE(balance,0),COALESCE(spent,0),COALESCE(banned,FALSE),COALESCE(restricted,FALSE),email FROM users "
 rows=(q(base+"WHERE user_id::text=%s OR username ILIKE %s OR email ILIKE %s ORDER BY (user_id::text=%s)DESC,username NULLS LAST LIMIT 100",(s,f"%{s}%",f"%{s}%",s))if s else q(base+"ORDER BY COALESCE(created_at,'')DESC,user_id DESC LIMIT 100"))or[]
 total=q("SELECT COUNT(*)FROM users",(),1)[0]
 h=f"<div class=shead><h1>Users 👥</h1><button type=button class=newmsg onclick='openPick()' aria-label='Message a user'>💬</button></div><p class=sub>{total:,} users • tap a user for full details</p><form><input name=q type=search value='{esc(s)}' placeholder='Search username, email or ID'></form>"+USER_PICK+"<div class=ulist>"
 for user_id,uname,b,spent,banned,restricted,em in rows:
  tags=("<span class='nbadge cancelled'>Banned</span>"if banned else"")+("<span class='nbadge pending'>Restricted</span>"if restricted else"")
  h+=f"<a class=urow href='/admin/users/{user_id}'><div class='cav cav2'>{esc((uname or '?')[:1].upper())}</div><div class=um><b>@{esc(uname or '-')}</b><small>ID {user_id}{(' • '+esc(em))if em else''}</small></div><div class=ua><b>₦{b:,}</b>{tags}</div></a>"
 h+="</div>"+("<div class=card>No user found.</div>"if not rows else"")
 return apage(uid,"Users","dashboard",h)
@web.route("/admin/users/<int(signed=True):target>/<action>",methods=["POST"])
def dash_user_action(target,action):
 uid=admin_uid()
 if not uid or not uid:return redirect("/admin")
 if action=="balance":
  try:amt=int(request.form.get("amount","0").replace(",","")or 0)
  except ValueError:amt=0
  if amt:credit(target,amt,"Admin balance");send(target,f"Wallet💰 Admin updated balance by ₦{amt:,}. New: ₦{bal(target)[0]:,}")if amt else None
 elif action=="ban":q("UPDATE users SET banned=NOT COALESCE(banned,FALSE)WHERE user_id=%s",(target,));CACHE.pop(f"flags:{target}",None)
 elif action=="restrict":
  if flags(target)[1]:q("UPDATE users SET restricted=FALSE,restrict_until=NULL WHERE user_id=%s",(target,))
  else:q("UPDATE users SET restricted=TRUE,restrict_until=%s WHERE user_id=%s",((datetime.now(timezone.utc)+timedelta(hours=24)).isoformat(),target))
  CACHE.pop(f"flags:{target}",None)
 return redirect(f"/admin/users/{target}?saved=1")
@web.route("/admin/users/<int(signed=True):target>")
def dash_user_detail(target):
 uid=admin_uid()
 if not uid:return admin_denied()
 r=q("SELECT user_id,username,email,COALESCE(balance,0),COALESCE(spent,0),COALESCE(banned,FALSE),COALESCE(restricted,FALSE),restrict_until,created_at,ref_by,password_hash IS NOT NULL FROM users WHERE user_id=%s",(target,),1)
 if not r:return apage(uid,"User","dashboard","<div class=card>❌ User not found.<a class=btn href='/admin/users'>Back to Users</a></div>")
 tid,un,em,b,sp,ban,rst,ru,cr,rb,haspw=r
 tg=tid>0
 kind="Telegram + Website login"if tg and em else"Telegram account"if tg else"Website account (email)"
 first=q("SELECT MIN(x)FROM(SELECT MIN(created_at)x FROM transactions WHERE user_id=%s UNION ALL SELECT MIN(created_at)FROM payments WHERE user_id=%s UNION ALL SELECT MIN(created_at)FROM number_orders WHERE user_id=%s UNION ALL SELECT MIN(created_at)FROM boost_orders WHERE user_id=%s)z",(tid,tid,tid,tid),1)
 joined=esc(fmt_ts(_ts(cr)))if cr else("Not recorded (old account)"+(f" • first activity {esc(fmt_ts(_ts(first[0])))}"if first and first[0]else""))
 fund=q("SELECT COALESCE(SUM(amount),0),COUNT(*)FROM transactions WHERE user_id=%s AND note='Paystack funding'",(tid,),1)
 logs=q("SELECT COUNT(*)FROM log_stock WHERE buyer_id=%s AND status='sold'",(tid,),1)[0];nums=q("SELECT COUNT(*)FROM number_orders WHERE user_id=%s",(tid,),1)[0];bos=q("SELECT COUNT(*)FROM boost_orders WHERE user_id=%s",(tid,),1)[0]
 refs=q("SELECT COUNT(*)FROM users WHERE ref_by=%s",(tid,),1)[0];vs=q("SELECT status FROM vendors WHERE user_id=%s",(tid,),1)
 ref_un=q("SELECT username FROM users WHERE user_id=%s",(rb,),1)if rb else None
 st="🚫 Banned"if ban else(f"⏸ Restricted • {esc(restrict_left(tid))} left"if rst else"✅ Active")
 info=[("Username",f"@{esc(un or '-')}"),("User ID",f"<span id=uidv>{tid}</span> <button type=button class=sbtn style='margin:0 0 0 6px;padding:4px 9px' onclick=\"copyEl('uidv',this)\">Copy</button>"),("Email",esc(em or"— not added")),("Account type",kind),("Telegram linked","✅ Yes"if tg else"❌ No"),("Email login","✅ Password set"if haspw else"❌ Not set"),("Joined",joined),("Status",st),("Balance",f"<b class=price style='font-size:16px'>₦{b:,}</b>"),("Total spent",f"₦{sp:,}"),("Total funded",f"₦{int(fund[0] or 0):,} ({fund[1]} times)"),("Orders",f"{logs} logs • {nums} numbers • {bos} boosts"),("Referred by",(f"@{esc(ref_un[0])} ({rb})"if ref_un and ref_un[0]else str(rb))if rb else"—"),("Referrals",str(refs)),("Vendor",esc(vs[0])if vs and vs[0]else"—")]
 h=f"<div class=uhead><div class='cav cav2 big'>{esc((un or '?')[:1].upper())}</div><div><h1 style='margin:0'>@{esc(un or '-')}</h1><small class=muted>{kind}</small></div><a class=newmsg href='/admin/support/start/{tid}' aria-label='Message user' title='Message user'>💬</a></div>"
 h+="<div class=card>"+"".join(f"<div class=row><span class=muted>{a}</span><b>{v}</b></div>"for a,v in info)+"</div>"
 h+=f"<div class=card style='margin-top:10px'><h3 style='margin-top:0'>Actions</h3><form method=post action='/admin/users/{tid}/balance' onsubmit=\"return confirm('Change this user balance?')\" class=inl><input name=amount type=number placeholder='Amount (use - to remove)' required><button class='sbtn y'>Update Balance</button></form><div class=acts><form method=post action='/admin/users/{tid}/ban' onsubmit=\"return confirm('{'Unban' if ban else 'Ban'} this user?')\"><button class=sbtn>{'✅ Unban' if ban else '🚫 Ban'}</button></form><form method=post action='/admin/users/{tid}/restrict'><button class=sbtn>{'▶️ Unrestrict' if rst else '⏸ Restrict 24h'}</button></form><a class=sbtn href='/admin/support/start/{tid}'>💬 Message</a></div></div>"
 txs=q("SELECT amount,type,note,created_at FROM transactions WHERE user_id=%s ORDER BY id DESC LIMIT 15",(tid,))or[]
 h+="<div class=sec>Recent transactions</div>"+("".join(f"<div class=arow><div class=am><b>{esc(n)}</b><small>{esc(fmt_ts(_ts(c)))}</small></div><div class=aa><b class={'ok'if a>0 else'bad'}>{'+'if a>0 else'-'}₦{abs(a):,}</b></div></div>"for a,t,n,c in txs)or"<div class=card>No transactions yet.</div>")
 return apage(uid,"User","dashboard",h+COPY_JS)
@web.route("/admin/vendors")
def dash_vendors():
 uid=admin_uid()
 if not uid:return admin_denied()
 rows=q("SELECT user_id,username,status,full_name,whatsapp_number,bank_name,account_number,account_name FROM vendors WHERE COALESCE(role,'vendor')='vendor' AND COALESCE(status,'')!='removed' ORDER BY CASE status WHEN 'pending' THEN 0 WHEN 'approved' THEN 1 ELSE 2 END,user_id DESC LIMIT 100")or[]
 h="<h1>Manage Vendors 🏪</h1>"
 if not rows:h+="<div class=card>No vendors yet.</div>"
 for user_id,uname,status,name,wa,bank,accno,accname in rows:
  st=str(status or"").lower()
  btns=""
  if st=="pending":btns=f"<form method=post action='/admin/vendors/{user_id}/approve'><button class=btn>Approve ✅</button></form><form method=post action='/admin/vendors/{user_id}/reject'><button class='btn btn2'>Reject ❌</button></form>"
  elif st=="approved":btns=f"<form method=post action='/admin/vendors/{user_id}/remove' onsubmit=\"return confirm('Remove this vendor and delete all their products? Balance go stay.')\"><button class='btn btn2'>Remove Vendor</button></form>"
  else:btns=f"<form method=post action='/admin/vendors/{user_id}/approve'><button class=btn>Approve ✅</button></form><form method=post action='/admin/vendors/{user_id}/remove' onsubmit=\"return confirm('Delete this vendor card?')\"><button class='btn btn2'>Remove Vendor</button></form>"
  h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(status)}</span><h3>@{esc(uname)} ({user_id})</h3><p class=muted>{esc(name)} • {esc(wa)}<br>{esc(bank)} • {esc(accno)} • {esc(accname)}</p>{btns}</div>"
 return apage(uid,"Vendors","dashboard",h)
@web.route("/admin/vendors/<target>/<action>",methods=["POST"])
def dash_vendor_action(target,action):
 uid=admin_uid()
 if not uid:return redirect("/admin")
 try:target=int(target)
 except:return redirect("/admin/vendors")
 if action=="remove":
  for sql in("DELETE FROM log_stock WHERE product_id IN (SELECT id FROM log_products WHERE vendor_id=%s)","DELETE FROM log_products WHERE vendor_id=%s","DELETE FROM vendor_categories WHERE vendor_id=%s","DELETE FROM log_categories WHERE vendor_id=%s","DELETE FROM vendors WHERE user_id=%s"):
   try:q(sql,(target,))
   except Exception as e:print("VENDOR REMOVE",sql,repr(e),flush=True)
  CACHE.pop(f"role:{target}",None);send(target,"🏪 You have been removed as a vendor. This may be due to incorrect details or listing unauthorized or incorrect products. Please review everything carefully before applying again. Your buyer profile and balance remain active.")
 elif action in("approve","reject"):
  status="approved"if action=="approve"else"rejected"
  q("UPDATE vendors SET status=%s,role='vendor' WHERE user_id=%s",(status,target));CACHE.pop(f"role:{target}",None);send(target,f"🏪 Vendor status: {status}.")
 return redirect("/admin/vendors")
def due_ms(due):
 try:c=datetime.fromisoformat(str(due));c=c.replace(tzinfo=timezone.utc)if c.tzinfo is None else c;return int(c.timestamp()*1000)
 except:return 0
def tleft_txt(due):
 x=max(0,int(due_ms(due)/1000-time.time()))
 return"✅ Payout Ready"if x<=0 else f"⏳ {x//3600:02d}:{x%3600//60:02d}:{x%60:02d}"
COUNT_JS="<script>function pdTick(){document.querySelectorAll('[data-due]').forEach(function(e){var s=Math.max(0,Math.floor((+e.dataset.due-Date.now())/1000));if(s>0){e.innerText='⏳ '+String(Math.floor(s/3600)).padStart(2,'0')+':'+String(Math.floor(s%3600/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0')}else{e.innerText='✅ Payout Ready';var b=e.dataset.btn&&document.getElementById(e.dataset.btn);if(b)b.style.display=''}})}pdTick();setInterval(pdTick,1000)</script>"
def pay_badge(status,due,btn=""):
 if status=="paid":return"<b style='color:#ffb800'>✅ Paid</b>"
 if status=="rejected":return"<b class=muted>✖ Rejected</b>"
 if status=="awaiting_bank":return"<b class=muted>Waiting for bank details</b>"
 return f"<b class=pcount data-due='{due_ms(due)}' data-btn='{btn}'>{tleft_txt(due)}</b>"
def pay_product(det):
 for l in str(det or"").splitlines():
  if l.startswith("Log:"):return l[4:].strip()
 return str(det or"").splitlines()[0]if det else"-"
@web.route("/admin/payouts")
def dash_payouts():
 uid=admin_uid()
 if not uid:return admin_denied()
 if not uid:return redirect("/admin")
 sel="SELECT p.id,p.owner_id,p.role,p.order_details,p.sale_price,p.percent,p.amount,p.status,p.bank_details,p.due_at,p.created_at,v.full_name,COALESCE(v.username,u.username),v.bank_name,v.account_number,v.account_name FROM payouts p LEFT JOIN vendors v ON v.user_id=p.owner_id LEFT JOIN users u ON u.user_id=p.owner_id "
 rows=q(sel+"WHERE p.status NOT IN('paid','rejected') ORDER BY p.due_at ASC,p.id LIMIT 80")or[]
 paid=q(sel+"WHERE p.status IN('paid','rejected') ORDER BY p.id DESC LIMIT 20")or[]
 h="<h1>Payouts 💸</h1><p class=sub>24-hour countdown from each sale. Approve when ready, or reject.</p>"
 if not rows:h+="<div class=card>No pending payout.</div>"
 for pid,owner,rl,det,sale,pct,amt,status,bank,due,cr,fn,un,bn,an,anm in rows:
  ready=status=="ready_to_pay"or(status=="countdown"and due_ms(due)<=time.time()*1000)
  bk=f"<div class=row><span class=muted>Bank</span><b>{esc(bn or'-')}</b></div><div class=row><span class=muted>Account Number</span><b id=ac{pid} style='letter-spacing:1px'>{esc(an or'-')}</b></div><div class=row><span class=muted>Account Name</span><b>{esc(anm or'-')}</b></div>"+(f"<button type=button class='sbtn y' onclick=\"copyEl('ac{pid}',this)\">📋 Copy Account Number</button>"if an else"<p class=muted>No bank details saved by this vendor.</p>")
  h+=f"<div class=pcard><div class=ph><div><b>{esc(fn or('@'+un if un else str(owner)))}</b><small>@{esc(un or '-')} • ID {owner} • #{pid}</small></div><b class=pamt>₦{amt:,}</b></div><div class=pmeta>{esc(pay_product(det))} • Sale ₦{sale:,} • {pct}% • {esc(fmt_ts(_ts(cr)))}</div><div class=pbank>{('<span>'+esc(bn or '-')+'</span> • <b id=ac'+str(pid)+'>'+esc(an)+'</b> • <span>'+esc(anm or '-')+'</span> <button type=button class=sbtn style=margin:0 onclick=copyEl(&#39;ac'+str(pid)+'&#39;,this)>Copy</button>')if an else'<span class=muted>No bank details saved yet</span>'}</div><div class=pfoot>{pay_badge(status,due,'pb'+str(pid))}<div class=pacts><form method=post action='/admin/payouts/{pid}/paid' id=pb{pid} style='{'' if ready else 'display:none'}' onsubmit=\"return confirm('Approve payout {pid} and mark it paid?')\"><button class='sbtn y'>✅ Approve</button></form><form method=post action='/admin/payouts/{pid}/reject' onsubmit=\"return confirm('Reject payout {pid}? The vendor will be told.')\"><button class='sbtn r'>✖ Reject</button></form></div></div></div>"
 if paid:
  h+="<div class=sec>Paid History</div>"+"".join(f"<div class=arow><div class=am><b>{esc(fn or '@'+str(un or owner))}</b><small>{esc(pay_product(det))} • #{pid}</small></div><div class=aa><b>₦{amt:,}</b><span class='nbadge {'completed'if status=='paid'else'cancelled'}'>{'Paid'if status=='paid'else'Rejected'}</span></div></div>"for pid,owner,rl,det,sale,pct,amt,status,bank,due,cr,fn,un,bn,an,anm in paid)
 return apage(uid,"Payouts","dashboard",h+COUNT_JS)
@web.route("/admin/payouts/<int:pid>/reject",methods=["POST"])
def dash_payout_reject(pid):
 uid=admin_uid()
 if not uid:return admin_denied()
 r=q("UPDATE payouts SET status='rejected' WHERE id=%s AND status NOT IN('paid','rejected') RETURNING owner_id,amount",(pid,),1)
 if r:
  send(r[0],f"❌ Payout Rejected\nPayout ID: {pid}\nAmount: ₦{r[1]:,}\nContact support if you have questions.")
  try:notif_add(r[0],"❌ Payout rejected",f"Payout #{pid} • ₦{r[1]:,}\n{fmt_ts(time.time())}","/dashboard/sales","tx")
  except Exception:pass
 return redirect("/admin/payouts?saved=1")
@web.route("/admin/payouts/<int:pid>/paid",methods=["POST"])
def dash_payout_paid(pid):
 uid=admin_uid()
 if uid and uid:
  r=q("SELECT owner_id,amount,status FROM payouts WHERE id=%s",(pid,),1)
  if r and r[2]not in("paid","rejected"):q("UPDATE payouts SET status='paid'WHERE id=%s",(pid,));send(r[0],f"✅ Payment Done\nPayout ID: {pid}\nAmount: ₦{r[1]:,}")
 return redirect("/admin/payouts?saved=1")
@web.route("/admin/bulk-price",methods=["GET","POST"])
def dash_bulk_price():
 uid=admin_uid()
 if not uid:return admin_denied()
 if not uid:return redirect("/admin")
 if request.method=="POST":
  text=request.form.get("text","").strip()
  if text=="0":q("DELETE FROM number_prices")
  else:
   for line in text.splitlines():
    p=[x.strip()for x in line.split("|")]
    if len(p)==4:
     country=ALIAS.get(p[0].lower(),p[0].lower().replace(" ",""));platform=ALIAS.get(p[1].lower(),p[1].lower())
     q("INSERT INTO number_prices(country,platform,server,price)VALUES(%s,%s,%s,%s)ON CONFLICT(country,platform,server)DO UPDATE SET price=EXCLUDED.price",(country,platform,p[2].lower(),int(re.sub(r"[^0-9]","",p[3])or 0)))
  CACHE.clear();return redirect("/admin/bulk-price?saved=1")
 h="<h1>Bulk Price 📝</h1><div class=card><form method=post><label>One per line: Usa | WhatsApp | server 1 | 3400. Send 0 to clear all.</label><textarea name=text rows=8></textarea><button class=btn>Save Bulk Prices</button></form></div>"
 return apage(uid,"Bulk Price","dashboard",h)
@web.route("/admin/bulk-balance",methods=["GET","POST"])
def dash_bulk_balance():
 uid=admin_uid()
 if not uid:return admin_denied()
 if not uid:return redirect("/admin")
 if request.method=="POST":
  for line in request.form.get("text","").splitlines():
   p=[x.strip()for x in line.split("|")]
   try:
    if len(p)==2 and re.fullmatch(r"-?\d+",p[0])and re.fullmatch(r"-?\d+",p[1].replace(",","")):amt=int(p[1].replace(",",""));credit(int(p[0]),amt,"Admin bulk");send(int(p[0]),f"Wallet💰 Balance updated by ₦{amt:,}. New: ₦{bal(int(p[0]))[0]:,}")
   except Exception as e:print("BULK BAL",repr(e),flush=True)
  return redirect("/admin/bulk-balance?saved=1")
 h="<h1>Bulk Balance 💰</h1><div class=card><form method=post><label>One per line: 123456789 | 5000</label><textarea name=text rows=8></textarea><button class=btn>Update Balances</button></form></div>"
 return apage(uid,"Bulk Balance","dashboard",h)
@web.route("/admin/rates",methods=["GET","POST"])
def dash_rates():
 uid=admin_uid()
 if not uid:return admin_denied()
 if request.method=="POST":
  keys={"sim":("FIVESIM_RATE","FIVESIM_MARKUP"),"globe":("GLOBERBOOST_RATE","GLOBERBOOST_MARKUP")}.get(request.form.get("grp",""),())
  for k in keys:
   v=_num(request.form.get(k,""))
   if v is not None and v>=0:sset(k,f"{v:g}")
  return redirect("/admin/rates?saved=1")
 def card(grp,title,unit,rk,mk,sample,note):
  r,m=setting(rk),setting(mk)
  return(f"<div class=card style='margin-top:12px'><h3 style='margin-top:0'>{title}</h3><p class=muted>{note}</p><form method=post><input type=hidden name=grp value={grp}>"
   f"<label>Exchange rate (₦ per $1)</label><input id={grp}r name={rk} value='{r:g}' inputmode=decimal oninput='rp_{grp}()'>"
   f"<label>Markup %</label><input id={grp}m name={mk} value='{m:g}' inputmode=decimal oninput='rp_{grp}()'>"
   f"<p class=rex id={grp}p></p><button class=btn>Save {title}</button></form></div>"
   f"<script>function rp_{grp}(){{var r=parseFloat(document.getElementById('{grp}r').value)||0,m=parseFloat(document.getElementById('{grp}m').value)||0,f=Math.ceil(r*(1+m/100)-1e-9);{'f=Math.max(50,f);' if grp=='globe' else ''}var u='{unit}'=='per 1,000'?' per 1,000':'';document.getElementById('{grp}p').innerHTML='Example: $1'+u+' × ₦'+r.toLocaleString()+' + '+m+'% = <b class=price style=font-size:16px>₦'+f.toLocaleString()+'</b>'+u}}rp_{grp}()</script>")
 h="<h1>Set Rates 💲</h1><p class=sub>Each service has its own rate and markup. Changing one never changes the other. New prices show on the website and bot immediately; old orders keep their price.</p>"
 h+=card("sim","📞 Numbers (5sim)","per number","FIVESIM_RATE","FIVESIM_MARKUP","0.10","Final price = cost × rate + markup %. Manual Bulk Prices still override.")
 h+=card("globe","🚀 Boost (GloberBoost)","per 1,000","GLOBERBOOST_RATE","GLOBERBOOST_MARKUP","1.00","Final price = cost × rate + markup % (minimum ₦50 per order).")
 h+="<div class=card style='margin-top:12px'><p class=muted style='margin:0'>Sujan log markups stay on the 🔌 Sujan API page.</p><a class=sbtn href='/admin/sujan'>Open Sujan markups</a></div>"
 return apage(uid,"Rates","dashboard",h)
@web.route("/admin/sujan",methods=["GET","POST"])
def dash_sujan():
 uid=admin_uid()
 if not uid:return admin_denied()
 if not uid:return redirect("/admin")
 if request.method=="POST":
  f=request.form
  for k in("SUJAN_PCT_DEFAULT","SUJAN_RATE"):
   v=f.get(k,"").strip()
   if _num(v)is not None:q("INSERT INTO settings(key,value)VALUES(%s,%s)ON CONFLICT(key)DO UPDATE SET value=EXCLUDED.value",(k,v))
  for k,v in f.items():
   if k.startswith("pct:"):
    key="SUJAN_PCT:"+k[4:].lower();v=v.strip()
    if v=="":q("DELETE FROM settings WHERE key=%s",(key,))
    elif _num(v)is not None:q("INSERT INTO settings(key,value)VALUES(%s,%s)ON CONFLICT(key)DO UPDATE SET value=EXCLUDED.value",(key,v))
  for k in("suj_pcts","suj_bal","suj_products"):CACHE.pop(k,None)
  return redirect("/admin/sujan?saved=1")
 if not SUJK:return apage(uid,"Sujan API","dashboard",f"<h1>Sujan Logs API 🔌</h1><div class='card awarn'>⚠️ SUJAN_API_KEY is missing. Add it in Render → Environment. Base URL in use: {esc(SUJ)}</div>")
 CACHE.pop("suj_bal",None);b=suj_balance();ps=suj_list();pc=suj_pcts();dp=setting("SUJAN_PCT_DEFAULT")
 cats=sorted(set(x["cat"]for x in ps),key=str.lower)
 h=f"<h1>Sujan Logs API 🔌</h1><div class=card><div class=row><span class=muted>Sujan wallet balance</span><b>{'🟢 ₦'+format(b,',.2f') if b is not None else 'Could not read'}</b></div><div class=row><span class=muted>API products</span><b>{len(ps)}</b></div><div class=row><span class=muted>In stock</span><b>{sum(1 for x in ps if x['stock']!=0)}</b></div><div class=row><span class=muted>Base URL</span><b style='font-size:13px'>{esc(SUJ)}</b></div><a class=sbtn href='/admin/orders?src=sujan'>🛍️ Sujan orders + backend</a><a class=sbtn href='/admin/products?src=sujan'>📦 Sujan logs</a><a class='sbtn y' href='/admin/sujan/preview'>🔍 Preview Test</a><a class=sbtn href='/admin/sujan'>🔄 Refresh / API test</a></div>"
 h+=f"<div class=card style='margin-top:12px'><form method=post><label>Default markup % (for categories without their own %)</label><input name=SUJAN_PCT_DEFAULT value='{dp:g}'><label>Currency rate (leave 1 if Sujan prices are in Naira)</label><input name=SUJAN_RATE value='{setting('SUJAN_RATE'):g}'><h3>Markup % per category</h3><p class=muted>Leave empty to use the default.</p>"
 for c in cats:
  ex=next(x for x in ps if x["cat"]==c);h+=f"<label>{esc(c)}</label><input name='pct:{esc(c)}' value='{pc[c.lower()]:g}' placeholder='{dp:g} (default)'>"if c.lower()in pc else f"<label>{esc(c)}</label><input name='pct:{esc(c)}' value='' placeholder='{dp:g} (default)'>"
  h+=f"<p class=muted>Example: {esc(ex['title'][:40])} costs ₦{ex['cost']:,.0f} → you sell ₦{ex['price']:,}</p>"
 h+="<button class=btn>Save Markups</button></form></div>"
 rate=setting("SUJAN_RATE")or 1
 h+="<div class=card style='margin-top:12px'><h3 style='margin-top:0'>Sujan products</h3><p class=muted>Cost → markup → your selling price. Real Sujan stock is always shown. If your Sujan balance cannot cover an order, the buyer is not charged and sees: Not available now, try again later.</p>"+("".join(f"<div class=list><span class=tag>{esc(x['cat'])}</span><b style='display:block'>{esc(x['title'])}</b><div class=muted>Cost ₦{x['cost']*rate:,.0f} • Markup {x['pct']:g}% • Sells <b class=price style='font-size:15px'>₦{x['price']:,}</b> • {'Stock '+esc(sstock(x))if x['stock']!=0 else'Out of stock'}</div></div>"for x in ps[:300])or"<p class=muted>No products returned by the API.</p>")+"</div>"
 c1,d1=suj_raw("/balance");c2,d2=suj_raw("/products")
 h+=f"<div class=card style='margin-top:12px'><h3>API test (raw reply)</h3><p class=muted>Copy this and send it to whoever is fixing your code if prices or stock look wrong.</p><pre>/balance HTTP {c1}\n{esc(json.dumps(suj_mask(d1),ensure_ascii=False,indent=1)[:2000])}\n\n/products HTTP {c2}\n{esc(json.dumps(suj_mask(d2),ensure_ascii=False,indent=1)[:4000])}</pre></div>"
 h+="<div class=card style='margin-top:12px'><h3 style='margin-top:0'>🔍 Stock Preview Test</h3><p class=muted>Choose a product and see exactly what Sujan sends for its stock previews, and what buyers will see.</p><a class=btn href='/admin/sujan/preview'>Open Preview Test</a></div>"
 last=q("SELECT id,status,api_title,api_response FROM log_stock WHERE source='sujan' ORDER BY id DESC LIMIT 5")or[]
 if last:
  h+="<div class=card style='margin-top:12px'><h3>Last API orders</h3>"+"".join(f"<p><b>#{i}</b> {esc(st)} • {esc(t)}</p><pre>{esc(_mask_txt(r)[:1500])}</pre>"for i,st,t,r in last)+"</div>"
 return apage(uid,"Sujan API","dashboard",h)
def _mask_txt(r):
 try:return json.dumps(suj_mask(json.loads(r)),ensure_ascii=False,indent=1)
 except Exception:return(r or"").replace(SUJK,"••••••")if SUJK else(r or"")
@web.route("/admin/sujan/preview")
def dash_sujan_preview():
 uid=admin_uid()
 if not uid:return admin_denied()
 h="<h1>Stock Preview Test 🔍</h1><p class=sub>Admin only. Tests GET /products/{id}/stock. Passwords, logins, secrets, tokens and cookies are hidden. Your API key is never shown.</p>"
 if not SUJK:return apage(uid,"Preview Test","dashboard",h+"<div class='card awarn'>⚠️ SUJAN_API_KEY is missing.</div>")
 ps=suj_list();sq=request.args.get("q","").strip().lower();pid=request.args.get("pid","").strip()
 sh=[x for x in ps if not sq or sq in(x["cat"]+" "+x["title"]+" "+x["id"]).lower()]
 opts="".join(f"<option value='{esc(x['id'])}'{' selected'if x['id']==pid else''}>{esc(x['cat'])} • {esc(x['title'][:60])} • stock {esc(sstock(x))}</option>"for x in sh[:400])
 h+=f"<div class=card><form method=get><label>Search product</label><input name=q value='{esc(request.args.get('q',''))}' placeholder='Type name or category, then Search'><button class='btn btn2'>Search</button></form><form method=get><input type=hidden name=q value='{esc(request.args.get('q',''))}'><label>Product ({len(sh)})</label><select name=pid>{opts or '<option value=>No product found</option>'}</select><button class=btn>Test Preview</button></form></div>"
 if not pid:return apage(uid,"Preview Test","dashboard",h)
 x=suj_get(pid);c,d=suj_raw(f"/products/{quote(pid,safe='')}/stock");CACHE.pop(f"suj_stock:{pid}",None)
 rows=suj_stock_rows(d)if c==200 else[];parsed=suj_parse_stock(d)if c==200 else[];cnt=suj_stock_count(d)if c==200 else None
 top=list(d.keys())if isinstance(d,dict)else(f"list ({len(d)})"if isinstance(d,list)else type(d).__name__)
 dk=list(d["data"].keys())if isinstance(d,dict)and isinstance(d.get("data"),dict)else[]
 f0=list(rows[0].keys())if rows and isinstance(rows[0],dict)else[]
 ok=c==200
 h+=f"<div class=card style='margin-top:12px'><h3 style='margin-top:0'>{esc(x['title']if x else pid)}</h3><div class=row><span class=muted>HTTP status</span><b class={'ok'if ok else'bad'}>{c if c else 'No answer'}{' ✅'if ok else' ❌'}</b></div><div class=row><span class=muted>Response keys</span><b style='font-size:13px'>{esc(', '.join(map(str,top))if isinstance(top,list)else top)}</b></div>"+(f"<div class=row><span class=muted>data keys</span><b style='font-size:13px'>{esc(', '.join(map(str,dk)))}</b></div>"if dk else"")+f"<div class=row><span class=muted>Stock rows</span><b>{len(rows)}</b></div><div class=row><span class=muted>available_stock</span><b>{'—'if cnt is None else cnt}</b></div><div class=row><span class=muted>Buyers will see</span><b>{len(parsed)} preview(s)</b></div><div class=row><span class=muted>First row fields</span><b style='font-size:13px'>{esc(', '.join(map(str,f0)))or'—'}</b></div></div>"
 if not ok:h+=f"<div class='card awarn' style='margin-top:12px'><b>Stock endpoint failed: HTTP {c if c else 'no answer'}</b><pre>{esc(json.dumps(suj_mask(d),ensure_ascii=False,indent=1)[:3000]if not isinstance(d,str)else suj_mask(d)[:3000])}</pre><p class=muted>Buyers still can buy: they get a quantity box instead of previews.</p></div>"
 elif not rows:h+="<div class='card awarn' style='margin-top:12px'>Sujan answered but sent no stock rows. Buyers get a quantity box instead of previews.</div>"
 if parsed:
  h+="<div class=card style='margin-top:12px'><h3 style='margin-top:0'>Public preview (what buyers see)</h3>"+"".join(f"<div class=list><div class=row><b>{esc(t)}</b><span class=muted>id {esc(a)}</span></div><div class=pdet>{linkify(pv)if pv else 'No public preview'}</div></div>"for a,t,pv in parsed[:10])+"</div>"
 if rows and isinstance(rows[0],dict):h+=f"<div class=card style='margin-top:12px'><h3 style='margin-top:0'>First row (masked)</h3><pre>{esc(json.dumps(suj_mask(rows[0]),ensure_ascii=False,indent=1)[:2500])}</pre></div>"
 if ok:h+=f"<details class=card style='margin-top:12px'><summary>Full raw reply (masked)</summary><pre>{esc(json.dumps(suj_mask(d),ensure_ascii=False,indent=1)[:6000])}</pre></details>"
 return apage(uid,"Preview Test","dashboard",h)
@web.route("/admin/activity")
def admin_activity():
 uid=admin_uid()
 if not uid:return admin_denied()
 tab=request.args.get("t","num")
 if tab not in("num","boost","pay"):tab="num"
 v=request.args.get("q","").strip().lstrip("@")[:60]
 chips="<div class=cats>"+"".join(f"<a class='chip{' on'if tab==k else''}' href='/admin/activity?t={k}'>{t}</a>"for k,t in(("num","📞 Numbers"),("boost","🚀 Boost"),("pay","💰 Fundings")))+"</div>"
 h=f"<h1>Numbers, Boost & Fundings</h1>{chips}<form><input type=hidden name=t value='{tab}'><input name=q value='{esc(v)}' placeholder='Search user ID, username, order ID…'></form>"
 w,a="",()
 if v:w=" AND(x.user_id::text=%s OR u.username ILIKE %s OR x.{c}::text=%s)";a=(v,f"%{v}%",v)
 if tab=="num":
  rows=q("SELECT x.external_id,x.number_title,x.phone,x.price,x.status,x.code,x.created_at,x.user_id,u.username FROM number_orders x LEFT JOIN users u ON u.user_id=x.user_id WHERE TRUE"+w.format(c="external_id")+" ORDER BY x.id DESC LIMIT 80",a)or[]
  for ext,t,ph,p,st,c,cr,ou,un in rows:h+=f"<div class=arow><div class=am><b>{esc(t)}</b><small>{esc(ph)} • Code: {esc(c or'—')}</small><small>@{esc(un or'-')} ({ou}) • Order {esc(ext)} • {esc(fmt_ts(_ts(cr)))}</small></div><div class=aa><b>₦{int(p or 0):,}</b><span class='nbadge {esc(st)}'>{esc(st)}</span></div></div>"
 elif tab=="boost":
  rows=q("SELECT x.external_id,x.title,x.link,x.qty,x.price,x.status,x.created_at,x.user_id,u.username FROM boost_orders x LEFT JOIN users u ON u.user_id=x.user_id WHERE TRUE"+w.format(c="external_id")+" ORDER BY x.id DESC LIMIT 80",a)or[]
  for ext,t,l,qt,p,st,cr,ou,un in rows:h+=f"<div class=arow><div class=am><b>{esc(t)}</b><small>Boosted: {esc(l)} • Qty {int(qt or 0):,}</small><small>@{esc(un or'-')} ({ou}) • Order {esc(ext)} • {esc(fmt_ts(_ts(cr)))}</small></div><div class=aa><b>₦{int(p or 0):,}</b><span class='nbadge {esc(str(st or'pending').lower())}'>{esc(st or'pending')}</span></div></div>"
 else:
  rows=q("SELECT x.ref,x.amount,x.status,x.created_at,x.user_id,u.username FROM payments x LEFT JOIN users u ON u.user_id=x.user_id WHERE TRUE"+w.format(c="ref")+" ORDER BY x.created_at DESC NULLS LAST LIMIT 80",a)or[]
  for ref,am,st,cr,ou,un in rows:h+=f"<div class=arow><div class=am><b>@{esc(un or'-')} ({ou})</b><small>Ref {esc(ref)} • {esc(fmt_ts(_ts(cr)))}</small></div><div class=aa><b>₦{int(am or 0):,}</b><span class='nbadge {esc(st)}'>{esc(PAY_ST.get(str(st),st))}</span></div></div>"
 if not rows:h+="<div class=card>Nothing found.</div>"
 return apage(uid,"Activity","dashboard",h)
@web.route("/admin/stats")
def dash_stats():
 uid=admin_uid()
 if not uid:return admin_denied()
 if not uid:return redirect("/admin")
 def per(since):
  a=q("SELECT COALESCE(SUM(-amount),0),COUNT(*)FROM transactions WHERE type='purchase'"+(" AND created_at>=%s"if since else""),((since,)if since else()),1)
  f=q("SELECT COALESCE(SUM(amount),0)FROM transactions WHERE note='Paystack funding'"+(" AND created_at>=%s"if since else""),((since,)if since else()),1)[0]
  r=q("SELECT COALESCE(SUM(amount),0)FROM transactions WHERE type<>'purchase' AND amount>0 AND lower(note) LIKE '%%refund%%'"+(" AND created_at>=%s"if since else""),((since,)if since else()),1)[0]
  return int(a[0]or 0),a[1],int(f or 0),int(r or 0)
 h="<h1>Sales Stats 📊</h1><div class=sgrid>"
 for name,since in(("Today",day_start_utc()),("Last 7 days",day_start_utc(6)),("Last 30 days",day_start_utc(29)),("All time",None)):
  a,n,f,r=per(since)
  h+=f"<div class=card><span class=tag>{name}</span><div class=row><span class=muted>Sales</span><b class=price style='font-size:17px'>₦{a:,}</b></div><div class=row><span class=muted>Orders</span><b>{n:,}</b></div><div class=row><span class=muted>Wallet funded</span><b>₦{f:,}</b></div><div class=row><span class=muted>Refunds</span><b>₦{r:,}</b></div></div>"
 h+=f"</div><div class=card style='margin-top:10px'><div class=row><span class=muted>Users</span><b>{q('SELECT COUNT(*)FROM users',(),1)[0]:,}</b></div><div class=row><span class=muted>Number orders</span><b>{q('SELECT COUNT(*)FROM number_orders',(),1)[0]:,}</b></div><div class=row><span class=muted>Boost orders</span><b>{q('SELECT COUNT(*)FROM boost_orders',(),1)[0]:,}</b></div><div class=row><span class=muted>Logs sold</span><b>{q('SELECT COUNT(*)FROM log_stock WHERE status=%s',('sold',),1)[0]:,}</b></div><div class=row><span class=muted>Log stock available</span><b>{q('SELECT COUNT(*)FROM log_stock WHERE status=%s',('available',),1)[0]:,}</b></div><div class=row><span class=muted>Total in user wallets</span><b>₦{int(q('SELECT COALESCE(SUM(balance),0)FROM users',(),1)[0]or 0):,}</b></div></div>"
 return apage(uid,"Stats","dashboard",h)
@web.route("/admin/admin-sales")
def dash_admin_sales():
 uid=admin_uid()
 if not uid:return admin_denied()
 if not uid:return redirect("/admin")
 rows=q("SELECT id,owner_id,role,order_details,sale_price,amount,status,created_at FROM payouts ORDER BY id DESC LIMIT 30")or[]
 h="<h1>Admin Sales History 🧾</h1>"
 if not rows:h+="<div class=card>No log payouts yet.</div>"
 for pid,owner,rl,det,sale,amt,status,created in rows:h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(status)}</span><h3>Payout {pid} • {owner} ({esc(rl)})</h3><pre>{esc(det)}</pre><p>Sale ₦{sale:,} • Earning ₦{amt:,}</p><p class=muted>{esc(str(created or'')[:16])}</p></div>"
 return apage(uid,"Admin Sales","dashboard",h)
@web.route("/admin/categories",methods=["GET","POST"])
def dash_categories():
 uid=admin_uid()
 if not uid:return admin_denied()
 if not uid:return redirect("/admin")
 if request.method=="POST":
  name=request.form.get("name","").strip()
  if name and not q("SELECT id FROM log_categories WHERE lower(name)=lower(%s)",(name,),1):q("INSERT INTO log_categories(name)VALUES(%s)",(name,))
  return redirect("/admin/categories")
 rows=q("SELECT c.id,c.name,COUNT(p.id)FROM log_categories c LEFT JOIN log_products p ON lower(p.category)=lower(c.name)GROUP BY c.id ORDER BY c.name")or[]
 h="<h1>Manage Categories 🗂️</h1><div class=card><form method=post><label>New Category</label><input name=name required><button class=btn>Add Category ➕</button></form></div>"
 for cid,name,n in rows:
  delete_btn='<form method=post action=/admin/categories/'+str(cid)+'/delete><button class="btn btn2">Remove Category 🗑️</button></form>'if not n else'<p class=muted>Remove titles first before deleting.</p>'
  h+=f"<div class=card style='margin:10px 0'><h3>{esc(name)} ({n})</h3>{delete_btn}</div>"
 return apage(uid,"Categories","dashboard",h)
@web.route("/admin/categories/<int:cid>/delete",methods=["POST"])
def dash_category_delete(cid):
 uid=admin_uid()
 if uid and uid:q("DELETE FROM log_categories WHERE id=%s AND NOT EXISTS(SELECT 1 FROM log_products p JOIN log_categories c ON lower(p.category)=lower(c.name)WHERE c.id=%s)",(cid,cid))
 return redirect("/admin/categories")
@web.route("/admin/broadcast",methods=["GET","POST"])
def dash_broadcast():
 uid=admin_uid()
 if not uid:return admin_denied()
 if request.method=="POST":
  f=request.form;ch=f.get("channel","both");body=f.get("message","").strip()[:3500];title=f.get("title","").strip()[:120];bt=f.get("btn_text","").strip()[:40];bl=clean_link(f.get("btn_link",""))
  if ch not in("website","telegram","both"):ch="both"
  if not body:return apage(uid,"Broadcast","dashboard","<div class='card awarn'>⚠️ Write a message.</div><a class=btn href='/admin/broadcast'>Back</a>")
  bc_create(title,body,bt if bl else"",bl,ch,(f.get("nonce")or secrets.token_hex(8))[:40])
  return redirect("/admin/broadcast?sent=1")
 rows=q("SELECT id,title,body,channel,status,created_at,tg_total,tg_sent,tg_failed,push_sent,web_posted FROM broadcasts ORDER BY id DESC LIMIT 30")or[]
 busy=any(r[4]=="sending"for r in rows)
 h=("<meta http-equiv=refresh content=6>"if busy else"")+"<h1>Broadcast 📢</h1><p class=sub>Sends in the background. You can leave this page.</p>"+("<div class='card anote'>✅ Broadcast started. Delivery counts update below.</div>"if request.args.get("sent")else"")
 h+=f"<div class=card><form method=post onsubmit=\"var b=this.querySelector('button[type=submit]');if(b.disabled)return false;b.disabled=true;b.innerText='Sending...'\"><input type=hidden name=nonce value='{secrets.token_hex(10)}'><label>Send to</label><select name=channel><option value=both>🌐 Website + 🤖 Telegram (both)</option><option value=website>🌐 Website only (bell, home banner, phone notification)</option><option value=telegram>🤖 Telegram only</option></select><label>Title (optional)</label><input name=title maxlength=120><label>Message</label><textarea name=message required rows=6 maxlength=3500></textarea><label>Button text (optional)</label><input name=btn_text maxlength=40 placeholder='e.g. Buy now'><label>Button link (optional)</label><input name=btn_link placeholder='https://... or /numbers'><button type=submit class=btn>Send Broadcast</button></form></div>"
 h+="<div class=sec>History</div>"
 if not rows:h+="<div class=card>No broadcasts yet.</div>"
 for i,t,b,ch,st,cr,tt,ts,tf,ps,wp in rows:
  lab={"both":"Website + Telegram","website":"Website","telegram":"Telegram"}.get(ch,ch)
  stb="<span class='badge b-wait'>Sending…</span>"if st=="sending"else"<span class='badge b-ok'>Done</span>"if st=="done"else"<span class='badge b-bad'>Error</span>"
  tgl=f"Telegram: {ts or 0:,} sent • {tf or 0:,} failed of {tt or 0:,}"if ch in("telegram","both")else""
  wl=f"Website: {'posted ✅'if wp else 'waiting'} • Phone push: {ps or 0:,}"if ch in("website","both")else""
  h+=f"<div class=list><span class=tag>{esc(lab)}</span> {stb}<b style='display:block;margin-top:6px'>{esc(t or (b or '')[:60])}</b><div class=muted>{esc(fmt_ts(_ts(cr)))}</div><div class=muted>{esc(tgl)}</div><div class=muted>{esc(wl)}</div></div>"
 return apage(uid,"Broadcast","dashboard",h+push_warn_html())
# ================= WEB ADMIN (/admin) — uses the normal website login, admin = super admin only =================
ADMIN_CSS=".ahead{display:flex;justify-content:space-between;align-items:center;gap:12px;background:#0c0c0c;border:1px solid #262626;border-radius:18px;padding:12px 14px;max-width:760px;margin:auto}.abrand{display:flex;align-items:center;gap:12px;color:#fff;text-decoration:none}.abadge{width:46px;height:46px;border-radius:50%;object-fit:cover;background:#ffb800;flex:none}.abrand b{display:block;font-size:19px;color:#fff}.abrand small{color:#a9aaad}.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:12px 0}.stat{background:#121212;border:1px solid #262626;border-radius:16px;padding:12px 6px;text-align:center}.stat small{color:#a9aaad;font-size:12px}.stat b{display:block;font-size:22px;margin-top:4px}.badge{display:inline-block;padding:4px 10px;border-radius:999px;font-size:11px;font-weight:900;text-transform:uppercase;letter-spacing:.4px;margin:6px 6px 0 0}.b-ok{background:rgba(255,184,0,.14);color:#ffb800}.b-wait{background:rgba(255,184,0,.14);color:#ffb800}.b-bad{background:rgba(255,255,255,.14);color:#ffffff}.b-info{background:rgba(169,170,173,.14);color:#d4d5d7}.sbtn{display:inline-block;padding:9px 14px;border-radius:11px;font-weight:800;font-size:13px;border:0;cursor:pointer;margin:8px 6px 0 0;background:#1f1f1f;color:#fff;font-family:inherit;text-decoration:none}.sbtn.y{background:#ffb800;color:#050505}.sbtn.r{background:#2c2c2c;color:#fff}.acts form{display:inline}.filters{display:grid;grid-template-columns:1fr 1fr;gap:8px}.awarn{border-color:#ffb800;color:#ffb800;margin:10px 0}.anote{border-color:#ffb800;color:#ffb800;margin:10px 0}.apis .row{padding:6px 0;border-bottom:1px solid #1c1c1c}.apis .row:last-child{border:0}.bk{white-space:pre-wrap;word-break:break-word;background:#0c0c0c;border:1px solid #2c2c2c;padding:12px;border-radius:12px;margin:8px 0;font-family:ui-monospace,Menlo,monospace;font-size:13px;color:#fff}@media(max-width:520px){.stats{grid-template-columns:repeat(2,1fr)}}"
COPY_JS="<script>function copyEl(id,b){var e=document.getElementById(id);if(!e)return;var t=e.tagName=='TEXTAREA'?e.value:e.innerText;var done=function(){var o=b.textContent;b.textContent='Copied ✅';setTimeout(function(){b.textContent=o},1500)};if(navigator.clipboard){navigator.clipboard.writeText(t).then(done)}else{var x=document.createElement('textarea');x.value=t;document.body.appendChild(x);x.select();document.execCommand('copy');x.remove();done()}}</script>"
def admin_uid():
 """Logged-in website user who is the super admin, else None. Every admin route checks this server-side."""
 uid=web_uid();return uid if web_is_admin(uid)else None
def admin_ok():return bool(admin_uid())
def admin_denied():
 if not web_uid():return need_login()
 return redirect("/profile")
def dcard(href,emoji,title,note="",count=0):
 return f"<a class=dbtn href='{href}'><span class=de>{emoji}</span><b>{title}</b>{f'<small>{note}</small>'if note else''}{f'<i>{count}</i>'if count else''}</a>"
def apage(uid,title,active,body):
 """Same layout for every admin page: logo header, Back to Admin Dashboard, floating support."""
 path=request.path.rstrip("/");home=path=="/admin"
 b=bal(uid)[0]if uid else 0
 back="<a class='btn btn2' href='/profile'>⬅️ Back to Profile</a>"if home else"<a class='btn btn2' href='/admin'>⬅️ Back to Admin Dashboard</a>"
 saved="<div class='card anote'>✅ Saved. Changes are live now.</div>"if request.args.get("saved")else""
 fab=""if path.startswith("/admin/support")else fab_html(uid,"/admin/support")
 return f"<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><meta name=robots content=noindex><meta name='theme-color' content='#050505'>{FONT}<title>{esc(title)} | Admin</title><style>{CSS}{ADMIN_CSS}body{{padding-bottom:110px}}</style></head><body><div class=ahead><a class=abrand href='/admin'><img class=abadge src='{LOGO_DATA}' width=40 height=40 alt='DLEO PLUG'><div><b>dLeo Plug</b><small>Admin Dashboard</small></div></a><a class=bal href='/wallet'>₦{b:,}</a></div><main class=wrap>{'' if home else back}{saved}{body}{back}</main>{fab}{COPY_JS}{FAST_JS}</body></html>"
def vpage(uid,title,body):
 """Vendor tool pages: inside Admin Dashboard layout for admin, Vendor Dashboard for vendors."""
 if web_is_admin(uid):return apage(uid,title,"dashboard",body)
 return page(uid,title,"dashboard","<a class='btn btn2 back' href='/vendor'>⬅️ Back to Vendor Dashboard</a>"+body+COPY_JS)
def day_start_utc(days=0):
 """Midnight in Nigeria (WAT) as UTC ISO text, minus `days` days."""
 d=datetime.now(WAT).replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(days=days)
 return d.astimezone(timezone.utc).isoformat()
def paystack_balance():
 if not PAY:return None
 try:
  j=requests.get("https://api.paystack.co/balance",headers={"Authorization":f"Bearer {PAY}"},timeout=12).json()
  for x in(j.get("data")or[])if isinstance(j,dict)else[]:
   if str(x.get("currency","NGN")).upper()=="NGN":return float(x.get("balance")or 0)/100
 except Exception as e:print("BAL PAYSTACK",repr(e),flush=True)
 return None
def api_balances(fresh=False):
 """Every provider balance at once (in parallel, cached 60 s). None = the API did not answer or does not allow it."""
 c=CACHE.get("api_bal")
 if c and not fresh and time.time()-c[0]<60:return c[1]
 out={}
 def run(k,f):
  try:out[k]=f()
  except Exception as e:print("BAL",k,repr(e),flush=True);out[k]=None
 def sim():
  if not SIMK:return None
  r=requests.get(f"{SIM}/user/profile",headers=SH,timeout=12)
  return float(r.json().get("balance",0))if r.status_code==200 else None
 def glob():
  if not GLOBEK:return None
  d=globe("balance")
  return(float(d.get("balance")or 0),str(d.get("currency")or"USD"))if isinstance(d,dict)and"balance"in d else None
 def suj():
  if not SUJK:return None
  CACHE.pop("suj_bal",None);return suj_balance()
 th=[threading.Thread(target=run,args=a,daemon=True)for a in(("paystack",paystack_balance),("sim",sim),("globe",glob),("sujan",suj))]
 for t in th:t.start()
 for t in th:t.join(15)
 g=out.get("globe")
 rows=[{"k":"paystack","name":"Paystack","what":"Wallet funding","set":bool(PAY),"val":None if out.get("paystack")is None else f"₦{out['paystack']:,.2f}"},
  {"k":"sim","name":"5sim","what":"Numbers","set":bool(SIMK),"val":None if out.get("sim")is None else f"${out['sim']:,.2f}"},
  {"k":"globe","name":"GloberBoost","what":"Boost","set":bool(GLOBEK),"val":None if not g else(("$"if g[1].upper()=="USD"else("₦"if g[1].upper()=="NGN"else g[1]+" "))+f"{g[0]:,.2f}")},
  {"k":"sujan","name":"Sujan","what":"API logs","set":bool(SUJK),"val":None if out.get("sujan")is None else f"₦{out['sujan']:,.2f}"},
  {"k":"cloud","name":"Cloudinary","what":"Chat photos & videos","set":bool(cld_cfg()),"val":"Ready"if cld_cfg()else None,"nobal":True}]
 CACHE["api_bal"]=(time.time(),rows);return rows
@web.route("/admin/api-balances")
def admin_api_balances():
 if not admin_ok():return{"rows":[]},401
 return{"rows":api_balances(request.args.get("fresh")=="1"),"at":datetime.now(WAT).strftime("%I:%M %p")}
API_BAL_HTML="""<div class='card apibal'><div class=row style='margin:0 0 6px'><h3 style='margin:0'>API Balances</h3><button type=button class=sbtn style='margin:0' onclick='apiBal(1,this)'>🔄 Refresh</button></div><div id=apib><div class=muted>Loading balances…</div></div><small class=muted id=apiat></small></div><script>
function apiBal(f,b){if(b){b.disabled=true;b.textContent='Loading…'}fetch('/admin/api-balances'+(f?'?fresh=1':''),{credentials:'same-origin',cache:'no-store'}).then(function(r){return r.json()}).then(function(d){var h='';(d.rows||[]).forEach(function(x){var st=!x.set?"<span class='badge b-bad'>Key missing</span>":x.val==null?"<span class='badge b-wait'>No answer</span>":x.nobal?"<span class='badge b-ok'>"+x.val+"</span>":"<b class=apiv>"+x.val+"</b>";h+="<div class=apir><div><b>"+x.name+"</b><small>"+x.what+"</small></div>"+st+"</div>"});document.getElementById('apib').innerHTML=h;document.getElementById('apiat').textContent='Updated '+(d.at||'');if(b){b.disabled=false;b.textContent='🔄 Refresh'}}).catch(function(){if(b){b.disabled=false;b.textContent='🔄 Refresh'}})}apiBal(0)</script>"""
def api_status_html():
 rows=[]
 for n,v,w in API_KEYS:
  if n in("BOT_TOKEN","DATABASE_URL"):continue
  st="<span class='badge b-ok'>Configured</span>"if v else"<span class='badge b-bad'>Missing</span>"
  if n=="SUJAN_API_KEY"and v:
   sb=suj_balance()
   st="<span class='badge b-wait'>No answer</span>"if sb is None else f"<span class='badge b-ok'>🟢 ₦{sb:,.0f}</span>"
  rows.append(f"<div class=row><span>{esc(w)} <small class=muted>{n}</small></span>{st}</div>")
 return"<div class='card apis' style='margin-top:12px'><h3 style='margin-top:0'>API Status</h3>"+"".join(rows)+"</div>"
@web.route("/admin")
def web_admin_root():
 uid=admin_uid()
 if not uid:return admin_denied()
 support_init()
 users=q("SELECT COUNT(*)FROM users",(),1)[0];open_t=q("SELECT COUNT(*)FROM support_tickets WHERE status='open'",(),1)[0];unread=sup_unread(uid,True)
 chk=q("SELECT COUNT(*)FROM log_stock WHERE status IN('api_check','processing')",(),1)[0];ready=q("SELECT COUNT(*)FROM payouts WHERE status='ready_to_pay'",(),1)[0]
 pv=q("SELECT COUNT(*)FROM vendors WHERE status='pending'",(),1)[0];prods=q("SELECT COUNT(*)FROM log_products",(),1)[0]
 warn="".join(f"<div class='card awarn'>⚠️ <b>{n}</b> is missing, so {esc(w)} will not work. Add it in Render → Environment.</div>"for n,w in missing_keys())
 t0=day_start_utc();td=q("SELECT COALESCE(SUM(-amount),0),COUNT(*)FROM transactions WHERE type='purchase' AND created_at>=%s",(t0,),1);tf=q("SELECT COALESCE(SUM(amount),0)FROM transactions WHERE note='Paystack funding' AND created_at>=%s",(t0,),1)[0]
 nu=q("SELECT COUNT(*)FROM users WHERE created_at>=%s",(t0,),1)[0]
 alerts="".join(f"<a class='achip{' hot'if hot else''}' href='{u}'>{t} <b>{n}</b></a>"for u,t,n,hot in[("/admin/support","🎧 Unread chats",unread,1),("/admin/orders","🛍️ Needs check",chk,1),("/admin/payouts","💸 Payouts ready",ready,1),("/admin/vendors","🏪 Vendors pending",pv,0)]if n)
 h=f"<div class=shead><h1>Admin Dashboard 🛡️</h1><button type=button class=newmsg onclick='openPick()' aria-label='Message a user' title='Message a user'>💬</button></div>{warn}"
 h+=f"<div class=stats><div class=stat><small>Sales today</small><b>₦{int(td[0] or 0):,}</b></div><div class=stat><small>Orders today</small><b>{td[1]:,}</b></div><div class=stat><small>Funded today</small><b>₦{int(tf or 0):,}</b></div><div class=stat><small>Users</small><b>{users:,}</b><em>+{nu} today</em></div></div>"
 h+=(f"<div class=achips>{alerts}</div>"if alerts else"<div class=achips><span class=achip>✅ Nothing waiting for you</span></div>")+API_BAL_HTML+USER_PICK
 h+="<div class=sec>Daily</div><div class=dgrid>"+dcard("/admin/support","🎧","Support",f"{open_t} open",unread)+dcard("/admin/orders","🛍️","Log Orders",f"{chk} need check"if chk else"All log orders",chk)+dcard("/admin/activity","📞","Numbers & Boost","Orders + fundings")+dcard("/admin/users","👥","Users",f"{users:,} users")+dcard("/admin/payouts","💸","Payouts",f"{ready} ready"if ready else"Approve / reject",ready)+dcard("/admin/vendors","🏪","Vendors",f"{pv} pending"if pv else"Approve / reject",pv)+"</div>"
 h+="<div class=sec>Shop</div><div class=dgrid>"+dcard("/admin/products","📦","Logs & Products",f"{prods} titles + Sujan")+dcard("/admin/products/new","➕","Add Log")+dcard("/admin/categories","🗂️","Categories")+dcard("/admin/bulk-price","📝","Bulk Price")+dcard("/admin/restock","🔔","Restock Alerts")+dcard("/admin/stats","📊","Sales Stats","Today • 7 days • all")+"</div>"
 h+="<div class=sec>Money & APIs</div><div class=dgrid>"+dcard("/admin/rates","💲","Rates","5sim + GloberBoost")+dcard("/admin/sujan","🔌","Sujan API","Markup, rate, test")+dcard("/admin/bulk-balance","💰","Bulk Balance")+"</div>"
 h+="<div class=sec>Website & Bot</div><div class=dgrid>"+dcard("/admin/broadcast","📢","Broadcast","Website • Telegram")+dcard("/admin/announcement","📣","Announcement","Popup + Telegram")+dcard("/admin/maintenance","🛠️","Maintenance","ON"if maint_on()else"OFF")+dcard("/admin/export","🗄️","Backup / Export","CSV")+"</div>"
 h+=push_warn_html()
 return apage(uid,"Admin Dashboard","home",h)
@web.route("/admin/support")
def admin_support():
 uid=admin_uid()
 if not uid:return admin_denied()
 support_init();st=request.args.get("st","open")
 if st not in("open","closed","all"):st="open"
 rows=sup_list(None,True,""if st=="all"else st)
 chips="<div class=cats>"+"".join(f"<a class='chip{' on'if st==k else''}' href='/admin/support?st={k}'>{t}</a>"for k,t in[("open","Open"),("closed","Closed"),("all","All")])+"</div>"
 h=f"<div class=shead><h1>Support 🎧</h1><button type=button class=newmsg onclick='openPick()' aria-label='Message a user' title='Message a user'>💬</button></div><p class=sub>All chats from the website and Telegram. Replies sync both ways.</p>{chips}"+USER_PICK
 h+=sup_list_html(rows,True,"/admin/support")if rows else"<div class=card>No chats here.</div>"
 h+="<script>(function(){var n=-1;function u(){fetch('/support/unread',{credentials:'same-origin'}).then(function(r){return r.json()}).then(function(d){if(n>=0&&d.n!=n)location.reload();n=d.n}).catch(function(){})}u();setInterval(u,8000)})()</script>"
 return apage(uid,"Support","support",h)
@web.route("/admin/support/start",methods=["POST"])
@web.route("/admin/support/start/<int(signed=True):target>")
def admin_support_start(target=None):
 uid=admin_uid()
 if not uid:return admin_denied()
 support_init()
 if target is None:
  v=request.form.get("target","").strip().lstrip("@")
  r=q("SELECT user_id FROM users WHERE user_id::text=%s OR lower(username)=lower(%s) LIMIT 1",(v,v),1)
  if not r:return redirect("/admin/support?st=all")
  target=r[0]
 if not q("SELECT user_id FROM users WHERE user_id=%s",(target,),1):return redirect("/admin/users")
 t=q("SELECT id FROM support_tickets WHERE user_id=%s AND status='open' ORDER BY id DESC LIMIT 1",(target,),1)
 if t:return redirect(f"/admin/support/{t[0]}")
 tid=q("INSERT INTO support_tickets(user_id,subject,status,created_at,updated_at,source)VALUES(%s,'Admin Message','open',%s,%s,'web')RETURNING id",(target,now(),now()),1)[0]
 return redirect(f"/admin/support/{tid}")
@web.route("/admin/support/<int:tid>",methods=["GET","POST"])
def admin_support_chat(tid):
 uid=admin_uid()
 if not uid:return admin_denied()
 support_init();t=q("SELECT t.user_id,t.subject,t.status,u.username FROM support_tickets t LEFT JOIN users u ON u.user_id=t.user_id WHERE t.id=%s",(tid,),1)
 if not t:return redirect("/admin/support")
 if request.method=="POST":
  msg=request.form.get("message","").strip()[:4000];md=cld_media(request.form)
  if msg or md:sup_admin_reply(tid,t[0],msg,uid,md)
  if request.headers.get("X-Requested-With")=="fetch":return{"ok":True}
  return redirect(f"/admin/support/{tid}")
 sup_mark(tid,True)
 act=f"<div class=cacts><form method=post action='/admin/support/{tid}/status'><button class=cact>{'Close'if t[2]=='open'else'Reopen'}</button></form><a class=cact href='/admin'>🏠</a></div>"
 return chat_page(tid,t[1],t[2],True,t[3]or str(t[0]),"/admin/support",f"/admin/support/{tid}",act)
@web.route("/admin/support/<int:tid>/poll")
def admin_support_poll(tid):
 if not admin_ok():return{"msgs":[]},401
 return sup_poll(tid,True)
@web.route("/admin/support/<int:tid>/status",methods=["POST"])
def admin_support_status(tid):
 if not admin_ok():return admin_denied()
 q("UPDATE support_tickets SET status=CASE WHEN status='open' THEN 'closed' ELSE 'open' END,updated_at=%s WHERE id=%s",(now(),tid))
 return redirect(f"/admin/support/{tid}")
USER_PICK="""<div id=upick class=lm><div class=lmback onclick='closePick()'></div><div class='lmcard upcard' role=dialog aria-modal=true><button type=button class=lmx onclick='closePick()' aria-label=Close>✕</button><h3>Message a user</h3><input id=upq type=search placeholder='Search username, email or ID' autocomplete=off><div id=upl class=upl><div class=muted>Loading…</div></div></div></div><script>
(function(){var t=null,n=0;function e(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function load(){var k=++n,v=document.getElementById('upq').value.trim();fetch('/admin/users/find?q='+encodeURIComponent(v),{credentials:'same-origin'}).then(function(r){return r.json()}).then(function(d){if(k!==n)return;var l=document.getElementById('upl');var r=d.rows||[];l.innerHTML=r.length?r.map(function(u){return "<a class=upi href='/admin/support/start/"+u.id+"'><div class='cav cav2'>"+e((u.u||'?').charAt(0).toUpperCase())+"</div><div><b>@"+e(u.u||'-')+"</b><small>ID "+u.id+(u.e?' • '+e(u.e):'')+" • ₦"+Number(u.b||0).toLocaleString()+(u.open?' • open chat':'')+"</small></div></a>"}).join(''):"<div class=muted>No user found.</div>"}).catch(function(){})}
window.openPick=function(){document.getElementById('upick').classList.add('open');var i=document.getElementById('upq');i.value='';load();setTimeout(function(){i.focus()},50)};
window.closePick=function(){document.getElementById('upick').classList.remove('open')};
document.getElementById('upq').addEventListener('input',function(){clearTimeout(t);t=setTimeout(load,220)});
document.addEventListener('keydown',function(x){if(x.key=='Escape')closePick()})})();</script>"""
@web.route("/admin/users/find")
def admin_users_find():
 if not admin_ok():return{"rows":[]},401
 v=request.args.get("q","").strip().lstrip("@")[:60]
 base="SELECT u.user_id,u.username,u.email,COALESCE(u.balance,0),EXISTS(SELECT 1 FROM support_tickets t WHERE t.user_id=u.user_id AND t.status='open')FROM users u "
 if v:rows=q(base+"WHERE u.user_id::text=%s OR u.username ILIKE %s OR u.email ILIKE %s ORDER BY (u.user_id::text=%s)DESC,u.username NULLS LAST LIMIT 30",(v,f"%{v}%",f"%{v}%",v))or[]
 else:rows=q(base+"ORDER BY COALESCE(u.created_at,'')DESC,u.user_id DESC LIMIT 30")or[]
 return{"rows":[{"id":a,"u":b or"","e":c or"","b":int(d or 0),"open":bool(o)}for a,b,c,d,o in rows]}
def _cats():
 return sorted({r[0]for r in(q("SELECT name FROM log_categories")or[])+(q("SELECT DISTINCT category FROM log_products WHERE category IS NOT NULL AND category<>''")or[])if r[0]},key=str.lower)
def _badge(st):
 c={"active":"b-ok","sold":"b-ok","paused":"b-wait","processing":"b-wait","api_check":"b-wait","api_failed":"b-bad","api_refunded":"b-bad"}.get(st,"b-info")
 t={"sold":"Delivered","api_check":"Needs check","api_failed":"Failed • refunded","api_refunded":"Refunded","processing":"Processing"}.get(st,st)
 return f"<span class='badge {c}'>{esc(t)}</span>"
@web.route("/admin/products")
def admin_products():
 uid=admin_uid()
 if not uid:return admin_denied()
 sid=super_id()or uid;s=request.args.get("q","").strip().lower();cat=request.args.get("cat","");st=request.args.get("st","");vf=request.args.get("v","");src=request.args.get("src","")
 rows=q("SELECT p.id,p.category,p.title,p.price,COALESCE(p.status,'active'),p.vendor_id,COALESCE(NULLIF(v.full_name,''),u.username,''),COUNT(s.id),(SELECT COUNT(*)FROM log_stock x WHERE x.product_id=p.id AND x.status='paused'),COALESCE(cs.status,'active')FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available'AND s.details IS NOT NULL AND s.details<>''AND s.details<>'None' LEFT JOIN users u ON u.user_id=p.vendor_id LEFT JOIN vendors v ON v.user_id=p.vendor_id LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category GROUP BY p.id,u.username,v.full_name,cs.status ORDER BY p.id DESC")or[]
 api=suj_list()if SUJK else[]
 owners={}
 for r in rows:owners.setdefault(str(r[5]),"Admin (me)"if r[5]==sid or r[5]==uid else(r[6]or f"Vendor {r[5]}"))
 tot=len(rows)+len(api);act=sum(1 for r in rows if r[4]=="active")+sum(1 for x in api if x["stock"]!=0);pau=sum(1 for r in rows if r[4]=="paused");emp=sum(1 for r in rows if r[7]==0)+sum(1 for x in api if x["stock"]==0)
 def ok_st(status,n):return not st or(st=="out"and n==0)or(st=="active"and status=="active"and n!=0)or(st=="paused"and status=="paused")
 shown=[]if src=="sujan"else[r for r in rows if(not s or s in f"{r[1]} {r[2]} {r[6]}".lower())and(not cat or r[1]==cat)and(not vf or str(r[5])==vf)and ok_st(r[4],r[7])]
 ashown=[]if src=="store"or vf else[x for x in api if(not s or s in f"{x['cat']} {x['title']} sujan".lower())and(not cat or x["cat"]==cat)and ok_st("active",x["stock"])]
 allc=sorted(set(_cats())|{x["cat"]for x in api},key=str.lower)
 opts="<option value=''>All Categories</option>"+"".join(f"<option{' selected'if c==cat else''}>{esc(c)}</option>"for c in allc)
 sts="".join(f"<option value='{k}'{' selected'if k==st else''}>{t}</option>"for k,t in[("","All Status"),("active","Active"),("paused","Paused"),("out","Out of stock")])
 vos="<option value=''>All Vendors</option>"+"".join(f"<option value='{esc(k)}'{' selected'if k==vf else''}>{esc(n)}</option>"for k,n in sorted(owners.items(),key=lambda x:x[1].lower()))
 srs="".join(f"<option value='{k}'{' selected'if k==src else''}>{t}</option>"for k,t in[("","Store + Sujan API"),("store","Store logs only"),("sujan","Sujan API only")])
 h=f"<h1>Logs & Products 📦</h1><p class=sub>Your logs, every vendor's logs and Sujan API logs.</p><a class=btn href='/admin/products/new'>+ New Product</a><form class=card style='margin-top:12px'><input name=q value='{esc(s)}' placeholder='Search title, category, vendor...'><div class=filters><select name=cat>{opts}</select><select name=st>{sts}</select><select name=v>{vos}</select><select name=src>{srs}</select></div><button class='btn btn2'>Search</button></form><div class=stats><div class=stat><small>Total</small><b>{tot}</b></div><div class=stat><small>Active</small><b class=ok>{act}</b></div><div class=stat><small>Paused</small><b class=price style='font-size:22px'>{pau}</b></div><div class=stat><small>Out of stock</small><b class=bad>{emp}</b></div></div>"
 if not shown and not ashown:h+="<div class=card>No logs found.</div>"
 for pid,c,t,pr,stt,vid,owner,n,pn,cst in shown[:200]:
  who=owners.get(str(vid),owner or f"Vendor {vid}")
  extra=(f"<span class='badge b-wait'>Category paused</span>"if cst!="active"else"")+(f"<span class='badge b-wait'>{pn} backend paused</span>"if pn else"")
  h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(c)}</span><h3>{esc(t)}</h3><p class=muted>by {esc(who)} • <b class=price style='font-size:15px'>₦{(pr or 0):,}</b></p>{_badge(stt)}<span class='badge {'b-ok'if n else'b-bad'}'>Stock {n}</span>{extra}<div class=acts><a class=sbtn href='/admin/products/{pid}/edit'>✏️ Edit</a><a class=sbtn href='/admin/products/{pid}/backend'>🔑 Backend</a><form method=post action='/admin/products/{pid}/toggle'><button class='sbtn y'>{'⏸ Pause'if stt=='active'else'▶️ Resume'}</button></form><form method=post action='/admin/products/{pid}/delete' onsubmit=\"return confirm('Remove this log and its unsold backend? Sold logs stay in buyers\\' history.')\"><button class='sbtn r'>🗑 Remove</button></form></div></div>"
 if len(shown)>200:h+="<p class=muted>Showing first 200 store logs. Use search to find others.</p>"
 for x in ashown[:200]:
  rate=setting("SUJAN_RATE")or 1
  h+=f"<div class=card style='margin:10px 0'><span class=tag>Sujan API • {esc(x['cat'])}</span><h3>{esc(x['title'])}</h3><p class=muted>Cost ₦{x['cost']*rate:,.0f} • Markup {x['pct']:g}% • Sells ₦{x['price']:,}</p><span class='badge {'b-ok'if x['stock']!=0 else'b-bad'}'>{'Stock '+esc(sstock(x))if x['stock']!=0 else'Out of stock'}</span><div class=acts><a class=sbtn href='/admin/sujan'>🔌 Markup settings</a><a class=sbtn href='/admin/orders?src=sujan'>🛍️ Sujan orders</a></div></div>"
 return apage(uid,"Products","products",h)
def _product_form(action,cat="",title="",desc="",price="",new=False,cancel="/admin/products"):
 opts="".join(f"<option{' selected'if c==cat else''}>{esc(c)}</option>"for c in _cats())
 back="<h3>Stock</h3><p class=muted>One log per box, with its own preview.</p>"+STOCK_BOXES if new else""
 return f"<div class=card><form method=post action='{action}'><label>Category</label><select name=category required>{opts}</select><label>Title</label><input name=title required value='{esc(title)}'><label>Description</label><textarea name=description rows=4>{esc(desc)}</textarea><label>Price (₦)</label><input name=price type=number min=1 required value='{esc(price)}'>{back}<button class=btn>Save</button></form><a class='btn btn2' href='{cancel}'>Cancel</a></div>"
def _pform():
 f=request.form;return f.get("category","").strip(),f.get("title","").strip(),f.get("description","").strip(),int(re.sub(r"[^0-9]","",f.get("price",""))or 0)
@web.route("/admin/products/new",methods=["GET","POST"])
def admin_product_new():
 uid=admin_uid()
 if not uid:return admin_denied()
 if request.method=="POST":
  cat,title,desc,price=_pform();sid=uid
  if not sid:return apage(uid,"New Product","products","<div class=card>❌ Open the Telegram bot once with your admin Telegram account first, so admin products have an owner.<a class=btn href='/admin/products'>Back</a></div>")
  if not cat or not title or price<=0:return apage(uid,"New Product","products","<div class=card>❌ Fill category, title and price.</div>"+_product_form("/admin/products/new",cat,title,desc,price,True))
  backs=stock_from_form()
  if not backs:return apage(uid,"New Product","products","<div class='card awarn'>❌ Add at least one log in a Log box (preview is optional).</div>"+_product_form("/admin/products/new",cat,title,desc,price,True))
  pid=q("INSERT INTO log_products(category,title,price,vendor_id,status,description)VALUES(%s,%s,%s,%s,'active',%s)RETURNING id",(cat,title,price,sid,desc),1)[0]
  stock_insert(pid,backs)
  return redirect(f"/admin/products/{pid}/backend")
 return apage(uid,"New Product","products","<h1>New Product</h1>"+_product_form("/admin/products/new",new=True))
@web.route("/admin/products/<int:pid>/edit",methods=["GET","POST"])
def admin_product_edit(pid):
 uid=admin_uid()
 if not uid:return admin_denied()
 r=q("SELECT category,title,description,price FROM log_products WHERE id=%s",(pid,),1)
 if not r:return redirect("/admin/products")
 if request.method=="POST":
  cat,title,desc,price=_pform()
  if not cat or not title or price<=0:return apage(uid,"Edit Product","products","<div class=card>❌ Fill category, title and price.</div>"+_product_form(f"/admin/products/{pid}/edit",cat,title,desc,price))
  q("UPDATE log_products SET category=%s,title=%s,description=%s,price=%s WHERE id=%s",(cat,title,desc,price,pid));return redirect("/admin/products?saved=1")
 return apage(uid,"Edit Product","products","<h1>Edit Product</h1>"+_product_form(f"/admin/products/{pid}/edit",r[0],r[1],r[2]or"",r[3]))
@web.route("/admin/products/<int:pid>/toggle",methods=["POST"])
def admin_product_toggle(pid):
 if not admin_ok():return admin_denied()
 q("UPDATE log_products SET status=CASE WHEN COALESCE(status,'active')='active'THEN'paused'ELSE'active'END WHERE id=%s",(pid,));return redirect(request.referrer if(request.referrer or"").find("/admin/products")>=0 else"/admin/products")
@web.route("/admin/products/<int:pid>/delete",methods=["POST"])
def admin_product_delete(pid):
 if not admin_ok():return admin_denied()
 # keep sold logs in buyers' history: copy title/category/price onto sold rows, then detach them
 q("UPDATE log_stock s SET api_title=COALESCE(s.api_title,p.title),api_category=COALESCE(s.api_category,p.category),sold_price=COALESCE(s.sold_price,p.price),product_id=NULL FROM log_products p WHERE p.id=%s AND s.product_id=p.id AND s.status NOT IN('available','paused')",(pid,))
 q("DELETE FROM log_stock WHERE product_id=%s AND status IN('available','paused')",(pid,));q("DELETE FROM log_products WHERE id=%s",(pid,));return redirect("/admin/products")
STOCK_BOXES="<div id=stockboxes></div><button type=button class='btn btn2' onclick='addStock()'>+ Add Stock</button><script>var _sn=0;function addStock(){_sn++;var d=document.createElement('div');d.className='card';d.style.margin='10px 0';d.innerHTML=\"<span class=tag>Stock \"+_sn+\"</span><label>Log * required (buyer sees it only after payment)</label><textarea name=log rows=3 placeholder='email|password|2fa...'></textarea><label>Preview Details (optional, buyer sees this before buying)</label><textarea name=preview rows=2 placeholder='e.g. profile link: || Page link: || or other preview details'></textarea><button type=button class='sbtn r' onclick='this.parentNode.remove()'>🗑 Remove</button>\";document.getElementById('stockboxes').appendChild(d)}addStock();(function(){var f=document.getElementById('stockboxes').closest('form');if(f&&!f._sk){f._sk=1;f.addEventListener('submit',function(e){var ok=[].some.call(f.querySelectorAll('textarea[name=log]'),function(t){return t.value.trim()});if(!ok){e.preventDefault();e.stopImmediatePropagation();alert('Add at least one log in a Log box. Preview is optional.')}})}})()</script>"
def stock_from_form():
 """Log + Preview boxes from the form (one log per box). Old one-per-line box still accepted."""
 f=request.form;logs=f.getlist("log");pv=f.getlist("preview");out=[]
 for i,l in enumerate(logs):
  l=l.strip()
  if l and l!="None":out.append((l,(pv[i]if i<len(pv)else"").strip()))
 for l in f.get("backends","").splitlines():
  l=l.strip()
  if l and l!="None":out.append((l,""))
 return out
def stock_insert(pid,rows):
 for l,p in rows:q("INSERT INTO log_stock(product_id,details,preview)VALUES(%s,%s,%s)",(pid,l,p))
 return len(rows)
def backend_html(pid,base,edit_url,back_url):
 """Full (unmasked) backend list for one log. Unsold: edit / pause / remove. Sold: view + copy only."""
 r=q("SELECT category,title,price,COALESCE(status,'active')FROM log_products WHERE id=%s",(pid,),1)
 if not r:return None
 rows=q("SELECT s.id,s.details,s.status,s.buyer_id,u.username,s.sold_at,s.sold_price,s.preview FROM log_stock s LEFT JOIN users u ON u.user_id=s.buyer_id WHERE s.product_id=%s ORDER BY CASE s.status WHEN 'available' THEN 0 WHEN 'paused' THEN 1 ELSE 2 END,s.id",(pid,))or[]
 av=sum(1 for x in rows if x[2]=="available");pa=sum(1 for x in rows if x[2]=="paused");so=len(rows)-av-pa
 h=f"<h1>Backend 🔑</h1><div class=card><span class=tag>{esc(r[0])}</span><h3>{esc(r[1])}</h3><p class=muted>₦{r[2]:,} • Title {esc(r[3])}</p><span class='badge b-ok'>Available {av}</span><span class='badge b-wait'>Paused {pa}</span><span class='badge b-info'>Sold {so}</span><div class=acts><a class=sbtn href='{edit_url}'>✏️ Edit Log</a><a class=sbtn href='{back_url}'>⬅️ Back to Logs</a></div></div>"
 h+=f"<div class=card style='margin-top:12px'><h3 style='margin-top:0'>Add Stock</h3><p class=muted>One log per box. Each stock gets its own preview that buyers see and choose from before paying.</p><form method=post action='{base}/add'>"+STOCK_BOXES+"<button class=btn>Save Stock</button></form></div>"
 if not av:h+="<div class='card awarn'>No available backend. Customers see this log as out of stock.</div>"
 for i,(sid_,det,stt,buyer,un,at,sp,pv) in enumerate(rows[:400],1):
  if stt in("available","paused"):
   tg="<span class='badge b-ok'>Available</span>"if stt=="available"else"<span class='badge b-wait'>Paused • not for sale</span>"
   pz="<button class='sbtn' name=act value=pause>⏸ Pause</button>"if stt=="available"else"<button class='sbtn y' name=act value=resume>▶️ Resume</button>"
   h+=f"<div class=card style='margin:10px 0'><span class=tag>#{i} • ID {sid_}</span> {tg}<form method=post action='{base}/{sid_}'><label>Log</label><textarea id=bk{sid_} name=details rows=3>{esc(det)}</textarea><label>Preview Details</label><textarea name=preview rows=2 placeholder='What buyers see before buying'>{esc(pv)}</textarea><button type=button class=sbtn onclick=\"copyEl('bk{sid_}',this)\">📋 Copy</button><button class='sbtn y' name=act value=save>💾 Save</button>{pz}<button class='sbtn r' name=act value=delete onclick=\"return confirm('Remove this backend?')\">🗑 Remove</button></form></div>"
  else:
   h+=f"<div class=card style='margin:10px 0'><span class=tag>#{i} • ID {sid_}</span> {_badge(stt)}<p class=muted>Buyer @{esc(un or '-')} ({buyer or '-'}) • ₦{(sp or 0):,} • {esc(str(at or 'Not recorded')[:16])}</p>{('<p class=muted>Preview: '+esc(pv)+'</p>')if pv else''}<div class=bk id=bk{sid_}>{esc(det)}</div><button type=button class=sbtn onclick=\"copyEl('bk{sid_}',this)\">📋 Copy</button><p class=muted>Sold backend is view-only to protect the buyer's history.</p></div>"
 if len(rows)>400:h+="<p class=muted>Showing first 400.</p>"
 return h
def backend_add(pid):return stock_insert(pid,stock_from_form())
def backend_act(pid,sid_):
 a=request.form.get("act","save")
 if a=="delete":q("DELETE FROM log_stock WHERE id=%s AND product_id=%s AND status IN('available','paused')",(sid_,pid))
 elif a=="pause":q("UPDATE log_stock SET status='paused' WHERE id=%s AND product_id=%s AND status='available'",(sid_,pid))
 elif a=="resume":q("UPDATE log_stock SET status='available' WHERE id=%s AND product_id=%s AND status='paused'",(sid_,pid))
 else:
  d=request.form.get("details","").strip()
  if d:q("UPDATE log_stock SET details=%s WHERE id=%s AND product_id=%s AND status IN('available','paused')",(d,sid_,pid))
  if"preview"in request.form:q("UPDATE log_stock SET preview=%s WHERE id=%s AND product_id=%s AND status IN('available','paused')",(request.form.get("preview","").strip(),sid_,pid))
@web.route("/admin/products/<int:pid>/backend",methods=["GET"])
def admin_product_backend(pid):
 uid=admin_uid()
 if not uid:return admin_denied()
 h=backend_html(pid,f"/admin/products/{pid}/backend",f"/admin/products/{pid}/edit","/admin/products")
 if h is None:return redirect("/admin/products")
 return apage(uid,"Backend","products",h)
@web.route("/admin/products/<int:pid>/backend/add",methods=["POST"])
def admin_backend_add(pid):
 if not admin_ok():return admin_denied()
 if q("SELECT 1 FROM log_products WHERE id=%s",(pid,),1):backend_add(pid)
 return redirect(f"/admin/products/{pid}/backend?saved=1")
@web.route("/admin/products/<int:pid>/backend/<int:sid_>",methods=["POST"])
def admin_backend_edit(pid,sid_):
 if not admin_ok():return admin_denied()
 backend_act(pid,sid_)
 return redirect(f"/admin/products/{pid}/backend?saved=1")
def _own(pid,uid):return bool(q("SELECT 1 FROM log_products WHERE id=%s AND vendor_id=%s",(pid,uid),1))
@web.route("/dashboard/my-logs/<int:pid>/backend",methods=["GET"])
def dash_backend(pid):
 uid=web_uid()
 if not uid:return need_login()
 if not dash_guard(uid)or not _own(pid,uid):return redirect("/dashboard/my-logs")
 return vpage(uid,"Backend",backend_html(pid,f"/dashboard/my-logs/{pid}/backend",f"/dashboard/my-logs/{pid}/edit","/dashboard/my-logs"))
@web.route("/dashboard/my-logs/<int:pid>/backend/add",methods=["POST"])
def dash_backend_add(pid):
 uid=web_uid()
 if not uid:return need_login()
 if dash_guard(uid)and _own(pid,uid):backend_add(pid)
 return redirect(f"/dashboard/my-logs/{pid}/backend")
@web.route("/dashboard/my-logs/<int:pid>/backend/<int:sid_>",methods=["POST"])
def dash_backend_edit(pid,sid_):
 uid=web_uid()
 if not uid:return need_login()
 if dash_guard(uid)and _own(pid,uid):backend_act(pid,sid_)
 return redirect(f"/dashboard/my-logs/{pid}/backend")
@web.route("/dashboard/my-logs/<int:pid>/edit",methods=["GET","POST"])
def dash_log_edit(pid):
 uid=web_uid()
 if not uid:return need_login()
 if not dash_guard(uid)or not _own(pid,uid):return redirect("/dashboard/my-logs")
 r=q("SELECT category,title,description,price FROM log_products WHERE id=%s AND vendor_id=%s",(pid,uid),1)
 if request.method=="POST":
  cat,title,desc,price=_pform()
  if not cat or not title or price<=0:return vpage(uid,"Edit Log","<div class=card>❌ Fill category, title and price.</div>"+_product_form(f"/dashboard/my-logs/{pid}/edit",cat,title,desc,price,cancel="/dashboard/my-logs"))
  q("UPDATE log_products SET category=%s,title=%s,description=%s,price=%s WHERE id=%s AND vendor_id=%s",(cat,title,desc,price,pid,uid));return redirect("/dashboard/my-logs")
 return vpage(uid,"Edit Log","<h1>Edit Log ✏️</h1>"+_product_form(f"/dashboard/my-logs/{pid}/edit",r[0],r[1],r[2]or"",r[3],cancel="/dashboard/my-logs"))
@web.route("/admin/orders")
def admin_orders():
 uid=admin_uid()
 if not uid:return admin_denied()
 src=request.args.get("src","");w=" AND COALESCE(s.source,'')='sujan'"if src=="sujan"else(" AND COALESCE(s.source,'')<>'sujan'"if src=="store"else"")
 t=q("SELECT COUNT(*),COUNT(*)FILTER(WHERE status='sold'),COALESCE(SUM(sold_price)FILTER(WHERE status='sold'),0),COUNT(*)FILTER(WHERE status IN('api_check','processing'))FROM log_stock s WHERE status NOT IN('available','paused')"+w,(),1)
 rows=q("SELECT s.id,COALESCE(p.category,s.api_category),COALESCE(p.title,s.api_title),COALESCE(s.sold_price,p.price),s.status,s.sold_at,s.buyer_id,u.username,COALESCE(s.source,''),s.details,s.api_cost,COALESCE(NULLIF(s.external_id,''),s.id::text)FROM log_stock s LEFT JOIN log_products p ON p.id=s.product_id LEFT JOIN users u ON u.user_id=s.buyer_id WHERE s.status NOT IN('available','paused')"+w+" ORDER BY(s.status='api_check')DESC,s.id DESC LIMIT 100")or[]
 chips="<div class=cats>"+"".join(f"<a class='chip{' on'if src==k else''}' href='/admin/orders{('?src='+k)if k else''}'>{lab}</a>"for k,lab in[("","All"),("store","Store"),("sujan","Sujan API")])+"</div>"
 h=f"<h1>Orders 🛍️</h1><p class=sub>All log purchases • Admin + Vendor + Sujan API</p>{chips}<div class=stats><div class=stat><small>Orders</small><b>{t[0]}</b></div><div class=stat><small>Delivered</small><b class=ok>{t[1]}</b></div><div class=stat><small>Revenue</small><b style='font-size:17px'>₦{t[2]:,}</b></div><div class=stat><small>Needs check</small><b class=bad>{t[3]}</b></div></div><a class=sbtn href='/admin/admin-sales'>🧾 Vendor payout history</a>"
 if not rows:h+="<div class=card>No orders yet.</div>"
 for oid,c,ti,pr,stt,at,buyer,un,src_,det,cost,shown_id in rows:
  costs=f" • Cost ₦{(cost or 0)*(setting('SUJAN_RATE')or 1):,.0f}"if src_=="sujan"and cost else""
  h+=f"<div class=card style='margin:10px 0'><span class=tag>{'Sujan API'if src_=='sujan'else'Store'} • Order {esc(shown_id)if stt!='api_check'else'Pending'}</span><h3>{esc(' | '.join(x for x in(c,ti)if x))}</h3><p class=muted>@{esc(un or'-')} ({buyer}) • ₦{(pr or 0):,}{costs} • {esc(str(at or'')[:16])}</p>{_badge(stt)}"
  if stt=="api_check":h+=f"<p class=muted>Sujan did not answer. Check your Sujan order history, then deliver or refund.</p><form method=post action='/admin/orders/{oid}/deliver'><textarea name=details rows=3 required placeholder='Paste the log details from Sujan'></textarea><button class='sbtn y'>Deliver</button></form><form method=post action='/admin/orders/{oid}/refund' onsubmit=\"return confirm('Refund this buyer?')\"><button class='sbtn r'>Refund</button></form>"
  elif det:h+=f"<details><summary class=muted style='margin-top:8px;cursor:pointer'>Show backend</summary><div class=bk id=od{oid}>{esc(det)}</div><button type=button class=sbtn onclick=\"copyEl('od{oid}',this)\">📋 Copy</button></details>"
  h+="</div>"
 return apage(uid,"Orders","orders",h)
@web.route("/admin/orders/<int:oid>/deliver",methods=["POST"])
def admin_order_deliver(oid):
 if not admin_ok():return admin_denied()
 d=request.form.get("details","").strip()
 r=q("UPDATE log_stock SET status='sold',details=%s WHERE id=%s AND status='api_check'RETURNING buyer_id,api_title,COALESCE(NULLIF(external_id,''),id::text)",(d,oid),1)if d else None
 if r:send(r[0],f"✅ Your log order {r[2]} is ready.\n{r[1] or''}\n\n{d}")
 return redirect("/admin/orders")
@web.route("/admin/orders/<int:oid>/refund",methods=["POST"])
def admin_order_refund(oid):
 if not admin_ok():return admin_denied()
 r=q("UPDATE log_stock SET status='api_refunded' WHERE id=%s AND status='api_check'RETURNING buyer_id,sold_price,COALESCE(NULLIF(external_id,''),id::text)",(oid,),1)
 if r and r[1]:refund(r[0],r[1],f"Refund: log order {r[2]}");send(r[0],f"↩️ Log order {r[2]} could not be completed. ₦{r[1]:,} has been refunded to your wallet.")
 return redirect("/admin/orders")
@web.route("/paystack/callback")
def pay_cb():
 ref=request.args.get("reference")or request.args.get("trxref")
 if ref:verify(ref)
 return redirect("/wallet")if web_uid()else"Payment received. Return to Telegram or the website."
@web.route("/paystack/webhook",methods=["POST"])
def pay_hook():
 sig=request.headers.get("x-paystack-signature","");raw=request.get_data()
 if not PAY or not hmac.compare_digest(hmac.new(PAY.encode(),raw,hashlib.sha512).hexdigest(),sig):return"bad signature",401
 d=request.get_json(silent=True)or{}
 if d.get("event")=="charge.success":verify(d["data"]["reference"])
 return"ok"
# ================= ADDED: settings text helpers, inbox, push, referral, history, maintenance, announcement, restock, broadcast, export =================
WAT=timezone(timedelta(hours=1))  # Nigeria time for dates shown to people
VAPID_PUB=env("VAPID_PUBLIC_KEY");VAPID_PRIV=env("VAPID_PRIVATE_KEY");VAPID_SUB=env("VAPID_SUBJECT",d="mailto:admin@dleoplug.com.ng")
if VAPID_SUB and not VAPID_SUB.startswith(("mailto:","https://")):VAPID_SUB="mailto:"+VAPID_SUB
try:from pywebpush import webpush,WebPushException
except Exception:webpush=None;WebPushException=Exception
def bg(fn,*a):threading.Thread(target=fn,args=a,daemon=True).start()
def sall():
 """All settings as text (cached 15s). Cleared automatically when settings change."""
 c=CACHE.get("set:__all")
 if c and time.time()-c[0]<15:return c[1]
 try:v={k:(x if x is not None else"")for k,x in(q("SELECT key,value FROM settings")or[])}
 except Exception as e:print("SETTINGS",repr(e),flush=True);v=c[1]if c else{}
 CACHE["set:__all"]=(time.time(),v);return v
def sget(k,d=""):
 v=sall().get(k);return d if v is None else v
def sset(k,v):q("INSERT INTO settings(key,value)VALUES(%s,%s)ON CONFLICT(key)DO UPDATE SET value=EXCLUDED.value",(k,str(v)))
def _ts(s):
 s=str(s or"").strip()
 if not s:return 0
 try:
  d=datetime.fromisoformat(s.replace("Z","+00:00").replace(" ","T",1))
  if d.tzinfo is None:d=d.replace(tzinfo=timezone.utc)
  return d.timestamp()
 except Exception:return 0
def fmt_ts(ts):return datetime.fromtimestamp(ts,WAT).strftime("%d %b %Y, %I:%M %p")if ts else"—"
def parse_local(s):
 """datetime-local value typed in Nigeria time -> UTC ISO text ('' when empty/invalid)."""
 try:return datetime.fromisoformat(s.strip()).replace(tzinfo=WAT).astimezone(timezone.utc).isoformat()if s and s.strip()else""
 except Exception:return""
def to_local_input(iso):
 t=_ts(iso);return datetime.fromtimestamp(t,WAT).strftime("%Y-%m-%dT%H:%M")if t else""
def clean_link(s):
 s=str(s or"").strip()
 if s.startswith("//")or not s.startswith(("https://","http://","/")):return""
 return s[:500]
def full_link(s):
 s=clean_link(s);return(SITE+s)if s.startswith("/")else s
def init2():
 """New tables/columns only (IF NOT EXISTS). Never drops or renames anything."""
 for s in["CREATE TABLE IF NOT EXISTS notifications(id SERIAL PRIMARY KEY,user_id BIGINT,title TEXT,body TEXT,link TEXT,kind TEXT,created_at TEXT)",
 "CREATE TABLE IF NOT EXISTS notif_seen(user_id BIGINT PRIMARY KEY,last_id BIGINT DEFAULT 0)",
 "CREATE TABLE IF NOT EXISTS push_subs(endpoint TEXT PRIMARY KEY,user_id BIGINT,p256dh TEXT,auth TEXT,created_at TEXT)",
 "CREATE TABLE IF NOT EXISTS broadcasts(id SERIAL PRIMARY KEY,nonce TEXT UNIQUE,title TEXT,body TEXT,btn_text TEXT,btn_link TEXT,channel TEXT,status TEXT,created_at TEXT,tg_total INT DEFAULT 0,tg_sent INT DEFAULT 0,tg_failed INT DEFAULT 0,push_sent INT DEFAULT 0,web_posted BOOLEAN DEFAULT FALSE)",
 "CREATE TABLE IF NOT EXISTS ann_stats(ann_id TEXT,kind TEXT,n BIGINT DEFAULT 0,PRIMARY KEY(ann_id,kind))",
 "CREATE TABLE IF NOT EXISTS ann_images(id TEXT PRIMARY KEY,mime TEXT,data BYTEA)",
 "CREATE INDEX IF NOT EXISTS notifications_user_idx ON notifications(user_id)",
 "CREATE INDEX IF NOT EXISTS push_subs_user_idx ON push_subs(user_id)",
 "ALTER TABLE payments ADD COLUMN IF NOT EXISTS reminders INT DEFAULT 0",
 "CREATE TABLE IF NOT EXISTS number_codes(id SERIAL PRIMARY KEY,order_id INT,code TEXT,sms TEXT,created_at TEXT,UNIQUE(order_id,code))",
 "CREATE INDEX IF NOT EXISTS number_codes_order_idx ON number_codes(order_id)",
 "CREATE INDEX IF NOT EXISTS number_orders_user_idx ON number_orders(user_id)"]:
  try:q(s)
  except Exception as e:print("INIT2",s[:60],repr(e),flush=True)
 if not q("SELECT 1 FROM settings WHERE key='NUMCODES_V1'",(),1):  # one time: copy old saved codes into the new codes list
  try:q("INSERT INTO number_codes(order_id,code,sms,created_at)SELECT id,trim(c),'',created_at FROM number_orders,unnest(string_to_array(code,','))c WHERE COALESCE(code,'')<>'' AND trim(c)<>'' ON CONFLICT DO NOTHING");sset("NUMCODES_V1","1")
  except Exception as e:print("NUMCODES COPY",repr(e),flush=True)
 if not q("SELECT 1 FROM settings WHERE key='PRICING_V2'",(),1):  # one time: switch from old fixed profit to rate + markup %
  for k,v in(("FIVESIM_RATE","1600"),("FIVESIM_MARKUP","30"),("GLOBERBOOST_RATE","1550"),("GLOBERBOOST_MARKUP","25")):sset(k,v)
  sset("PRICING_V2","1")
# ---------- Telegram sending (bulk safe) ----------
def tg_call(method,data):
 if not TOKEN:return False,{}
 for i in range(3):
  try:
   j=requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}",json=data,timeout=20).json()
   if j.get("ok"):return True,j
   ra=(j.get("parameters")or{}).get("retry_after")
   if ra:time.sleep(min(int(ra),30)+1);continue
   return False,j
  except Exception:time.sleep(1)
 return False,{}
def tg_users():return[r[0]for r in(q("SELECT user_id FROM users WHERE user_id>0 AND NOT COALESCE(banned,FALSE)ORDER BY user_id")or[])]
# ---------- Website inbox ----------
def notif_add(uid,title,body,link="",kind="user"):
 try:q("INSERT INTO notifications(user_id,title,body,link,kind,created_at)VALUES(%s,%s,%s,%s,%s,%s)",(uid,str(title or"")[:200],str(body or"")[:4000],clean_link(link),kind,now()))
 except Exception as e:print("NOTIF",repr(e),flush=True)
def inbox_unread(uid):
 try:
  since=(datetime.now(timezone.utc)-timedelta(days=30)).isoformat()
  return q("SELECT COUNT(*)FROM notifications WHERE(user_id=%s OR user_id IS NULL)AND id>COALESCE((SELECT last_id FROM notif_seen WHERE user_id=%s),0)AND created_at>=%s",(uid,uid,since),1)[0]
 except Exception:return 0
# ---------- Home Screen push (Web Push; keys from env or auto-created once in the database) ----------
_VLOCK=threading.Lock()
def load_vapid():
 """Home Screen push keys. Uses Render env VAPID_PUBLIC_KEY/VAPID_PRIVATE_KEY if you set them;
 otherwise creates a key pair ONCE and keeps it in the settings table, so you don't need to add anything."""
 global VAPID_PUB,VAPID_PRIV
 if VAPID_PUB and VAPID_PRIV:return VAPID_PUB
 with _VLOCK:
  if VAPID_PUB and VAPID_PRIV:return VAPID_PUB
  try:
   pub,priv=sget("VAPID_AUTO_PUB"),sget("VAPID_AUTO_PRIV")
   if not(pub and priv):
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import serialization
    k=ec.generate_private_key(ec.SECP256R1())
    b64=lambda b:base64.urlsafe_b64encode(b).decode().rstrip("=")
    priv=b64(k.private_numbers().private_value.to_bytes(32,"big"))
    pub=b64(k.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint))
    q("INSERT INTO settings(key,value)VALUES('VAPID_AUTO_PRIV',%s)ON CONFLICT(key)DO NOTHING",(priv,))
    q("INSERT INTO settings(key,value)VALUES('VAPID_AUTO_PUB',%s)ON CONFLICT(key)DO NOTHING",(pub,))
    pub,priv=sget("VAPID_AUTO_PUB"),sget("VAPID_AUTO_PRIV")  # re-read so every worker uses the same pair
   if pub and priv:VAPID_PUB,VAPID_PRIV=pub,priv
  except Exception as e:print("VAPID AUTO",repr(e),flush=True)
 return VAPID_PUB
def pwa_html():return PWA_HTML.replace("__VAPID__",re.sub(r"[^A-Za-z0-9_\-]","",load_vapid()or""))
def push_ready():load_vapid();return bool(VAPID_PUB and VAPID_PRIV and webpush)
def push_send(uids,title,body,url="/",wait=False):
 """Push to the given user ids (None = every subscriber). Expired subscriptions are removed. Never crashes."""
 if not push_ready():return 0
 def run():
  n=0
  try:
   rows=q("SELECT endpoint,p256dh,auth FROM push_subs"+(" WHERE user_id=ANY(%s)"if uids is not None else""),((list(uids),)if uids is not None else()))or[]
   payload=json.dumps({"title":str(title)[:80],"body":str(body)[:220],"url":clean_link(url)or"/","icon":"/icon-192.png"})
   for ep,p,a in rows:
    try:webpush(subscription_info={"endpoint":ep,"keys":{"p256dh":p,"auth":a}},data=payload,vapid_private_key=VAPID_PRIV,vapid_claims={"sub":VAPID_SUB},ttl=86400);n+=1
    except WebPushException as e:
     sc=getattr(getattr(e,"response",None),"status_code",0)
     if sc in(404,410):q("DELETE FROM push_subs WHERE endpoint=%s",(ep,))
     else:print("PUSH FAIL",sc,flush=True)
    except Exception as e:print("PUSH",repr(e)[:160],flush=True)
  except Exception as e:print("PUSH RUN",repr(e)[:160],flush=True)
  return n
 if wait:return run()
 bg(run);return 0
def push_user(uid,title,body,url="/"):
 if uid is not None:push_send([int(uid)],title,body,url)
def notify_user(uid,title,body,link="/",tg=True,kb=None):
 """One person: website inbox + Telegram (if they have it) + Home Screen push."""
 try:
  notif_add(uid,title,body,link,"user")
  if tg and uid and int(uid)>0:send(uid,body,kb)
  push_user(uid,title,body,link)
 except Exception as e:print("NOTIFY USER",repr(e),flush=True)
def push_warn_html():
 if push_ready():return""
 why="Add pywebpush to requirements.txt and redeploy."if not webpush else"the notification keys could not be created (check the database connection)."
 return f"<div class='card awarn'>⚠️ Home Screen notifications are off: {esc(why)} Everything else keeps working.</div>"
# ---------- Referral ----------
def ref_bonus(uid):
 """₦100 to the referrer ONCE, on the referred person's first successful funding. No self-referral, no double bonus."""
 try:
  if(q("SELECT COUNT(*)FROM payments WHERE user_id=%s AND status='success'",(uid,),1)or[0])[0]>1:return
  r=q("UPDATE users SET ref_paid=TRUE WHERE user_id=%s AND ref_by IS NOT NULL AND ref_by<>user_id AND NOT COALESCE(ref_paid,FALSE)RETURNING ref_by",(uid,),1)
  if not r or not q("SELECT 1 FROM users WHERE user_id=%s",(r[0],),1):return
  credit(r[0],100,"Referral bonus")
  un=(q("SELECT username FROM users WHERE user_id=%s",(uid,),1)or[""])[0]or str(uid)
  notify_user(r[0],"🎁 Referral bonus",f"🎁 Referral bonus: @{un} funded their wallet for the first time.\nAmount: +₦100\nNew balance: ₦{bal(r[0])[0]:,}\n{fmt_ts(time.time())}","/refer")
 except Exception as e:print("REF BONUS",repr(e),flush=True)
def ref_stats(uid):
 c=(q("SELECT COUNT(*)FROM users WHERE ref_by=%s AND user_id<>%s",(uid,uid),1)or[0])[0]
 earn=(q("SELECT COALESCE(SUM(amount),0)FROM transactions WHERE user_id=%s AND note LIKE 'Referral%%' AND amount>0",(uid,),1)or[0])[0]
 rows=q("SELECT user_id,username,COALESCE(ref_paid,FALSE)FROM users WHERE ref_by=%s AND user_id<>%s ORDER BY COALESCE(ref_paid,FALSE)DESC,user_id DESC LIMIT 100",(uid,uid))or[]
 return c,int(earn or 0),rows
# ---------- Transaction History (one list, newest first) ----------
PAY_ST={"success":"Successful","pending":"Pending","cancelled":"Canceled","canceled":"Canceled","expired":"Canceled"}
LOG_ST={"sold":"Delivered","api_check":"Processing","processing":"Processing","api_failed":"Failed • refunded","api_refunded":"Refunded"}
NUM_ST={"active":"Active","completed":"Completed","cancelled":"Canceled","expired":"Expired • refunded"}
def tx_history(uid,limit=100):
 out=[]
 def add(icon,title,at,amt,status,kind,id_,extra=None,cb=None):
  ts=_ts(at);out.append({"icon":icon,"title":str(title or"")[:80],"ts":ts,"date":fmt_ts(ts),"amt":int(amt or 0),"amt_txt":("+₦"if(amt or 0)>0 else"-₦"if(amt or 0)<0 else"₦")+format(abs(int(amt or 0)),","),"status":status,"kind":kind,"id":id_,"extra":extra or{},"cb":cb})
 for ref,a,st,at in q("SELECT ref,amount,status,created_at FROM payments WHERE user_id=%s ORDER BY created_at DESC NULLS LAST LIMIT %s",(uid,limit))or[]:
  s=PAY_ST.get(str(st),str(st or"Pending").title())
  add("💰","Wallet funding",at,a if st=="success"else 0 if s=="Canceled"else a,s,"pay",ref,{"ref":ref,"pending":st=="pending"},f"payv:{ref}"if st=="pending"else None)
 for i,a,ty,n,at in q("SELECT id,amount,type,note,created_at FROM transactions WHERE user_id=%s AND COALESCE(type,'')<>'purchase' AND COALESCE(note,'') NOT IN('Paystack funding','Wallet funding') ORDER BY id DESC LIMIT %s",(uid,limit))or[]:
  n=str(n or"");low=n.lower()
  if low.startswith("referral"):add("🎁","Referral bonus",at,a,"Successful","ref",i)
  elif"refund"in low:add("↩️",n,at,a,"Refunded","refund",i)
  elif low.startswith("admin"):add("🛠️","Admin credit"if(a or 0)>=0 else"Admin debit",at,a,"Successful","admin",i)
  else:add("💳",n or"Wallet credit",at,a,"Successful","credit",i)
 for i,c,t,p,st,at,det in q("SELECT s.id,COALESCE(p.category,s.api_category),COALESCE(p.title,s.api_title),COALESCE(s.sold_price,p.price),s.status,s.sold_at,s.details FROM log_stock s LEFT JOIN log_products p ON p.id=s.product_id WHERE s.buyer_id=%s AND s.status NOT IN('available','paused') ORDER BY s.id DESC LIMIT %s",(uid,limit))or[]:
  add("🪵"," | ".join(x for x in(c,t)if x)or"Log",at,-(p or 0),LOG_ST.get(st,str(st).title()),"log",i,{"log":det if st=="sold"else""},f"viewlog:{i}"if st=="sold"else None)
 for i,t,ph,p,st,code,at in q("SELECT id,number_title,phone,price,status,code,created_at FROM number_orders WHERE user_id=%s ORDER BY id DESC LIMIT %s",(uid,limit))or[]:
  add("📞",f"{t} number",at,-(p or 0),NUM_ST.get(st,str(st).title()),"num",i,{"phone":ph or"","code":code or""},f"txn:{i}")
 for i,t,l,qt,p,st,at in q("SELECT id,title,link,qty,price,status,created_at FROM boost_orders WHERE user_id=%s ORDER BY id DESC LIMIT %s",(uid,limit))or[]:
  add("🚀",f"Boost • {t}",at,-(p or 0),str(st or"pending").title(),"boost",i,{"link":l or"","qty":qt},f"txb:{i}")
 out.sort(key=lambda x:x["ts"],reverse=True);return out[:limit]
def tx_html(uid,limit=100):
 rows=tx_history(uid,limit)
 if not rows:return"<div class=card>No transactions yet.</div>"
 h=""
 for x in rows:
  k=x["kind"];e=x["extra"];key=f"{k}{x['id']}".replace("-","_")
  if k=="log"and e.get("log"):d=f"<label>Log details</label><textarea id=t{esc(key)} readonly rows=4>{esc(e['log'])}</textarea><button type=button class='sbtn y' onclick=\"copyEl('t{esc(key)}',this)\">📋 Copy log</button>"
  elif k=="num":d=f"<div class=row><span class=muted>Number</span><b id=n{esc(key)}>{esc(e['phone'])}</b></div><div class=row><span class=muted>OTP</span><b id=o{esc(key)}>{esc(e['code']or'waiting...')}</b></div><textarea id=b{esc(key)} hidden>{esc(e['phone'])}\n{esc(e['code'])}</textarea><button type=button class='sbtn y' onclick=\"copyEl('n{esc(key)}',this)\">📋 Copy number</button>"+(f"<button type=button class=sbtn onclick=\"copyEl('o{esc(key)}',this)\">📋 Copy OTP</button><button type=button class=sbtn onclick=\"copyEl('b{esc(key)}',this)\">📋 Copy both</button>"if e.get("code")else"")
  elif k=="boost":d=f"<div class=row><span class=muted>Quantity</span><b>{int(e.get('qty')or 0):,}</b></div><p id=l{esc(key)} style='word-break:break-all'>{esc(e['link'])}</p><button type=button class='sbtn y' onclick=\"copyEl('l{esc(key)}',this)\">📋 Copy link</button>"
  elif k=="pay"and e.get("pending"):d=f"<p class=muted>Waiting for your transfer.</p><a class='sbtn y' href='/wallet/check/{esc(e['ref'])}'>✅ Check Payment</a><a class=sbtn href='/wallet/cancel/{esc(e['ref'])}' onclick=\"return confirm('Cancel this funding?')\">❌ Cancel</a>"
  else:d="<p class=muted>No extra details.</p>"
  cl="ok"if x["amt"]>0 else"bad"if x["amt"]<0 else"muted"
  h+=f"<details class=txr><summary><span class=txi>{x['icon']}</span><div class=txm><b>{esc(x['title'])}</b><small>{esc(x['date'])}</small></div><div class=txa><b class={cl}>{esc(x['amt_txt'])}</b><small class={'sg'if x['status']in('Successful','Completed','Success','Delivered','Refunded')else'sr'if x['status']in('Failed','Canceled','Cancelled','Rejected','Expired')else'sy'}>{esc(x['status'])}</small></div></summary><div class=txd>{d}</div></details>"
 return h+COPY_JS
# ---------- Support media 30-day auto-wipe ----------
def _sup_pid(pid,url):
 """Cloudinary public_id of a support photo/video. Old messages: read it from the saved link. Only the support folder."""
 p=(pid or"").strip()
 if not p and url:
  m=re.search(r"/upload/(?:[^/]+/)*?v\d+/(.+?)(?:\.[A-Za-z0-9]{2,5})?$",str(url))
  p=m.group(1)if m else""
 return p if p.startswith(CLD_FOLDER+"/")and re.fullmatch(r"[A-Za-z0-9_\-/]+",p)else""
def cld_destroy(pid,rt):
 """Delete one file from Cloudinary. True when it is gone (deleted now or already missing)."""
 cfg=cld_cfg()
 if not cfg:return False
 c,k,sec=cfg;ts=str(int(time.time()));p={"public_id":pid,"timestamp":ts,"invalidate":"true"}
 r=requests.post(f"https://api.cloudinary.com/v1_1/{c}/{rt}/destroy",data={**p,"api_key":k,"signature":cld_sign(p,sec)},timeout=20)
 j=r.json()if r.content else{}
 return r.status_code==200 and j.get("result")in("ok","not found")
def sup_media_cleanup():
 """Delete support photos/videos older than 30 days from Cloudinary, then mark the message expired. Failures stay for tomorrow."""
 support_init();cut=(datetime.now(timezone.utc)-timedelta(days=SUP_KEEP_DAYS)).isoformat();done=fail=0
 rows=q("SELECT id,media_public_id,media_url,media_type FROM support_messages WHERE media_url IS NOT NULL AND COALESCE(media_expired,FALSE)=FALSE AND COALESCE(media_uploaded_at,created_at)<%s ORDER BY id LIMIT 500",(cut,))or[]
 for i,pid,url,mt in rows:
  p=_sup_pid(pid,url);rt="video"if mt=="video"else"image"
  if not p:continue  # not in the support folder: never touched
  try:ok=cld_destroy(p,rt)
  except Exception as e:ok=False;print("SUPPORT MEDIA DELETE",i,repr(e),flush=True)
  if ok:q("UPDATE support_messages SET media_expired=TRUE,media_url=NULL,media_poster=NULL,media_public_id=%s WHERE id=%s",(p,i));done+=1
  else:fail+=1;print("SUPPORT MEDIA DELETE FAILED",i,"retry tomorrow",flush=True)
 print(f"SUPPORT MEDIA CLEANUP: {done} expired, {fail} failed",flush=True)
def sup_media_loop():
 time.sleep(180)
 while 1:
  try:
   if DB and cld_cfg():
    last=float(sget("SUP_MEDIA_CLEAN","0")or 0)
    if time.time()-last>=86400:
     # Mark the run complete only after cleanup succeeds. If Cloudinary or the
     # database fails, leave the previous timestamp so the next hourly pass retries.
     sup_media_cleanup()
     sset("SUP_MEDIA_CLEAN",str(int(time.time())))
  except Exception as e:print("SUPPORT MEDIA CLEANUP",repr(e),flush=True)
  time.sleep(3600)
# ---------- Maintenance ----------
def maint_on():
 try:
  if sget("MAINT_ON","0")!="1":return False
  end=_ts(sget("MAINT_END",""))
  if end and time.time()>=end:sset("MAINT_ON","0");return False  # optional end time reached
  return True
 except Exception:return False
def maint_text():
 m=sget("MAINT_MSG","").strip()or"🛠️ DLEO PLUG is under maintenance. We'll be back soon."
 end=_ts(sget("MAINT_END",""))
 return m+(f"\n\nExpected back: {fmt_ts(end)} (Nigeria time)"if end else"")
def maint_page():
 t=esc(maint_text()).replace("\n","<br>")
 return f"<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>{FONT}<link rel=manifest href='/manifest.json'><meta name=theme-color content='#050505'><title>Maintenance | DLEO PLUG</title><style>{CSS}</style></head><body><main class=wrap style='text-align:center;padding-top:40px'><img src='{LOGO}' alt='DLEO PLUG' style='width:84px;height:84px;border-radius:50%;object-fit:cover;background:#ffb800'><h1>DLEO <span style='color:#ffb800'>PLUG</span></h1><div class=card style='text-align:center'><div style='font-size:44px'>🛠️</div><h3>Under maintenance</h3><p style='line-height:1.7'>{t}</p><p class=muted>Buying and wallet funding are paused for now. Your balance is safe.</p><a class=btn href='/'>🔄 Try again</a></div><details style='margin-top:18px'><summary class=muted style='cursor:pointer'>Admin login</summary><div class=card style='text-align:left;margin-top:8px'><form method=post action='/email-login'><input type=hidden name=next value='/admin'><label>Email</label><input type=email name=email required><label>Password</label><input type=password name=password required><button class=btn>Log In</button></form><a class='btn btn2' href='{BOTLINK}?start=weblogin'>✈️ Continue with Telegram</a></div></details></main></body></html>"
@web.before_request
def _gate():
 try:
  r=request.args.get("ref","")
  if r and re.fullmatch(r"-?\d{1,19}",r):g.setref=r
  if not maint_on():return None
  p=request.path
  if p.startswith(("/static","/admin","/paystack","/ann/","/push/"))or p in("/manifest.json","/sw.js","/login","/email-login","/logout","/favicon.ico","/support/unread","/logo.webp","/icon-192.png","/icon-512.png"):return None
  if web_is_admin(web_uid()):return None
  return maint_page(),503
 except Exception as e:print("GATE",repr(e),flush=True);return None
@web.after_request
def _after(resp):
 try:
  r=getattr(g,"setref",None)
  if r and not request.cookies.get("dleo_ref")and str(web_uid()or"")!=r:resp.set_cookie("dleo_ref",r,max_age=30*86400,httponly=True,secure=True,samesite="Lax")
 except Exception:pass
 return resp
# ---------- Announcement popup ----------
def ann():
 s=sall();a={k:(s.get("ANN_"+k)or"")for k in("ON","ID","TITLE","TEXT","IMG","BTN","LINK","EXP")}
 a["img_url"]=(f"/ann/img/{a['ID']}"if a["IMG"]=="upload"else a["IMG"])
 exp=_ts(a["EXP"]);a["expired"]=bool(exp and time.time()>=exp)
 a["active"]=a["ON"]=="1"and bool(a["ID"])and bool(a["TITLE"]or a["TEXT"])and not a["expired"]
 return a
def ann_stat(aid,kind,n=1):
 try:q("INSERT INTO ann_stats(ann_id,kind,n)VALUES(%s,%s,%s)ON CONFLICT(ann_id,kind)DO UPDATE SET n=ann_stats.n+EXCLUDED.n",(aid,kind,n))
 except Exception as e:print("ANN STAT",repr(e),flush=True)
def ann_card(title,text,img,btn,link):
 im=f"<img class=annimg src='{esc(img)}' alt=''>"if img else""
 b=f"<a class=btn href='{esc(link)}' onclick='annClick()'>{esc(btn)}</a>"if btn and link else""
 return f"<div class=anncard><button type=button class=annx onclick='annClose()' aria-label=Close>&times;</button>{im}<h2>{esc(title)}</h2><div class=anntxt>{esc(text)}</div>{b}</div>"
def ann_html():
 try:a=ann()
 except Exception:return""
 if not a["active"]:return""
 aid=re.sub(r"[^a-zA-Z0-9]","",a["ID"])
 return f"<div id=annpop class=annp hidden><div class=annback onclick='annClose()'></div>{ann_card(a['TITLE'],a['TEXT'],a['img_url'],a['BTN'],clean_link(a['LINK']))}</div><script>(function(){{var id='{aid}',k='ann_closed_'+id,p=document.getElementById('annpop');function ev(t){{try{{navigator.sendBeacon('/ann/ev?k='+t+'&id='+id)}}catch(e){{}}}}window.annClose=function(){{try{{sessionStorage.setItem(k,1)}}catch(e){{}}p.hidden=true;ev('close')}};window.annClick=function(){{try{{sessionStorage.setItem(k,1)}}catch(e){{}}ev('click')}};var s=null;try{{s=sessionStorage.getItem(k)}}catch(e){{}}if(s)return;p.hidden=false;try{{if(!sessionStorage.getItem('ann_v_'+id)){{sessionStorage.setItem('ann_v_'+id,1);ev('view')}}}}catch(e){{ev('view')}}}})()</script>"
def ann_tg_one(uid,a,st):
 txt=((f"📣 {a['TITLE']}\n\n"if a["TITLE"]else"📣 ")+a["TEXT"]).strip()
 kb={"inline_keyboard":[[{"text":a["BTN"][:60],"url":f"{SITE}/ann/go?id={a['ID']}"}]]}if a["BTN"]and clean_link(a["LINK"])else None
 img=a["img_url"]
 if img:
  d={"chat_id":uid,"photo":st.get("photo")or(SITE+img if img.startswith("/")else img)}
  if len(txt)<=1024:
   d["caption"]=txt
   if kb:d["reply_markup"]=kb
  ok,j=tg_call("sendPhoto",d)
  if ok:
   try:st["photo"]=j["result"]["photo"][-1]["file_id"]
   except Exception:pass
   if"caption"in d:return True
 d={"chat_id":uid,"text":txt[:4096]}
 if kb:d["reply_markup"]=kb
 return tg_call("sendMessage",d)[0]
def ann_tg_all(aid):
 a=ann()
 if a["ID"]!=aid or not a["active"]:return
 push_send(None,a["TITLE"]or"DLEO PLUG",a["TEXT"][:200],clean_link(a["LINK"])if clean_link(a["LINK"]).startswith("/")else"/")
 st={};ok=bad=0
 for i,uid in enumerate(tg_users()):
  if ann_tg_one(uid,a,st):ok+=1
  else:bad+=1
  time.sleep(0.04)
  if i%25==24:ann_stat(aid,"tg_sent",ok);ann_stat(aid,"tg_fail",bad);ok=bad=0
 ann_stat(aid,"tg_sent",ok);ann_stat(aid,"tg_fail",bad)
def ann_send_one(uid):
 """New Telegram user: first /start gets the active announcement once."""
 try:
  a=ann()
  if a["active"]:ann_stat(a["ID"],"tg_sent"if ann_tg_one(uid,a,{})else"tg_fail")
 except Exception as e:print("ANN NEW USER",repr(e),flush=True)
@web.route("/ann/ev",methods=["POST"])
def ann_ev():
 k=request.args.get("k","");a=ann()
 if k in("view","click","close")and request.args.get("id")==re.sub(r"[^a-zA-Z0-9]","",a["ID"])and a["ID"]:ann_stat(a["ID"],k)
 return"",204
@web.route("/ann/go")
def ann_go():
 a=ann();link=clean_link(a["LINK"])or"/"
 if request.args.get("id")==a["ID"]and a["ID"]:ann_stat(a["ID"],"tg_click")
 return redirect(link)
@web.route("/ann/img/<aid>")
def ann_img(aid):
 r=q("SELECT mime,data FROM ann_images WHERE id='current'",(),1)
 if not r:return"",404
 return Response(bytes(r[1]),mimetype=r[0]or"image/png",headers={"Cache-Control":"public, max-age=86400"})
# ---------- Restock alerts (generic text only, never provider names) ----------
RESTOCK={"sim":("Numbers are fully in stock ✅","/numbers","numbers:0","RESTOCK_SIM_USD","5sim balance ($)"),
 "globe":("Boost services are fully available ✅","/boost","boost","RESTOCK_GLOBE_USD","GloberBoost balance ($)"),
 "sujan":("Logs are fully in stock ✅","/","logs:0","RESTOCK_SUJAN_NGN","Sujan balance (₦)")}
def prov_balances():
 o={"sim":None,"globe":None,"sujan":None}
 try:
  if SIMK:
   r=requests.get(f"{SIM}/user/profile",headers=SH,timeout=15)
   if r.status_code==200:o["sim"]=float(r.json().get("balance",0))
 except Exception as e:print("BAL SIM",repr(e),flush=True)
 try:
  if GLOBEK:
   d=globe("balance")
   if isinstance(d,dict)and"balance"in d:o["globe"]=float(d.get("balance")or 0)
 except Exception as e:print("BAL GLOBE",repr(e),flush=True)
 try:
  if SUJK:CACHE.pop("suj_bal",None);o["sujan"]=suj_balance()
 except Exception as e:print("BAL SUJAN",repr(e),flush=True)
 return o
def restock_send(k):
 msg,web_url,cb,_,_=RESTOCK[k]
 def run():
  notif_add(None,"🔔 Restock",msg,web_url,"restock");push_send(None,"DLEO PLUG",msg,web_url,wait=True)
  kb={"inline_keyboard":[[{"text":"🛒 Buy now","callback_data":cb}],[{"text":"🌐 Open website","url":SITE+web_url}]]}
  for uid in tg_users():tg_call("sendMessage",{"chat_id":uid,"text":f"🔔 {msg}\n\nTap below to buy now.","reply_markup":kb});time.sleep(0.04)
 bg(run)
def restock_check(bals):
 for k,b in bals.items():
  if b is None:continue
  key="RESTOCK_STATE_"+k;th=setting(RESTOCK[k][3]);st=sget(key,"");above=b>=th
  if st=="":sset(key,"1"if above else"0");continue  # first run: remember, no alert
  if above and st=="0":
   if q("UPDATE settings SET value='1' WHERE key=%s AND value='0' RETURNING key",(key,),1):restock_send(k)  # once per crossing
  elif not above and st=="1":sset(key,"0")
def monitor_loop():
 time.sleep(30)
 while 1:
  try:
   b=prov_balances()
   if b["sujan"]is not None:suj_low(b["sujan"])
   restock_check(b)
  except Exception as e:print("MONITOR",repr(e),flush=True)
  time.sleep(300)
# ---------- Wallet funding background checker ----------
def pay_loop():
 """Checks pending payments even after the person closes the site/app. Credits once (verify), 2 reminders max, then Canceled."""
 time.sleep(40)
 while 1:
  try:
   if PAY and DB:
    old=(datetime.now(timezone.utc)-timedelta(minutes=35)).isoformat()
    for ref,in q("SELECT ref FROM payments WHERE status='pending' AND created_at IS NOT NULL AND created_at<%s ORDER BY created_at DESC LIMIT 40",(old,))or[]:
     if not verify(ref):q("UPDATE payments SET status='cancelled' WHERE ref=%s AND status='pending'",(ref,))
    for ref,uid,amt,cr,rem in q("SELECT ref,user_id,amount,created_at,COALESCE(reminders,0)FROM payments WHERE status='pending' AND created_at>=%s ORDER BY created_at LIMIT 60",(old,))or[]:
     if verify(ref):continue
     age=time.time()-_ts(cr)
     if(rem==0 and age>=600)or(rem==1 and age>=1200):
      if q("UPDATE payments SET reminders=%s WHERE ref=%s AND status='pending' AND COALESCE(reminders,0)=%s RETURNING ref",(rem+1,ref,rem),1):
       notify_user(uid,"⏳ Funding not completed",f"⏳ Your ₦{amt or 0:,} wallet funding is still waiting.\nTransfer the exact amount to the account shown, then tap Check Payment. It cancels 30 minutes after you started.","/wallet",kb={"inline_keyboard":[[{"text":"✅ Check Payment","callback_data":f"checkpay:{ref}"}],[{"text":"❌ Cancel","callback_data":f"cancelpay:{ref}"}]]})
  except Exception as e:print("PAY LOOP",repr(e),flush=True)
  time.sleep(60)
# ---------- Broadcast engine ----------
def bc_run(bid):
 try:
  r=q("SELECT title,body,btn_text,btn_link,channel FROM broadcasts WHERE id=%s",(bid,),1)
  if not r:return
  title,body,bt,bl,ch=r;title=title or"";link=full_link(bl);rel=clean_link(bl)
  if ch in("website","both"):
   notif_add(None,title or"📢 Announcement",body,rel,"broadcast")
   n=push_send(None,title or"DLEO PLUG",body,rel if rel.startswith("/")else"/inbox",wait=True)
   q("UPDATE broadcasts SET web_posted=TRUE,push_sent=%s WHERE id=%s",(n,bid))
  if ch in("telegram","both"):
   us=tg_users();q("UPDATE broadcasts SET tg_total=%s WHERE id=%s",(len(us),bid))
   txt=((f"📢 {title}\n\n"if title else"📢 ")+body)[:4096];kb={"inline_keyboard":[[{"text":(bt or"Open")[:60],"url":link}]]}if link else None
   ok=bad=0
   for i,uid in enumerate(us):
    d={"chat_id":uid,"text":txt}
    if kb:d["reply_markup"]=kb
    if tg_call("sendMessage",d)[0]:ok+=1
    else:bad+=1
    time.sleep(0.04)
    if i%20==19:q("UPDATE broadcasts SET tg_sent=%s,tg_failed=%s WHERE id=%s",(ok,bad,bid))
   q("UPDATE broadcasts SET tg_sent=%s,tg_failed=%s WHERE id=%s",(ok,bad,bid))
  q("UPDATE broadcasts SET status='done' WHERE id=%s",(bid,))
 except Exception as e:
  print("BROADCAST",repr(e),flush=True)
  try:q("UPDATE broadcasts SET status='error' WHERE id=%s",(bid,))
  except Exception:pass
def bc_create(title,body,bt,bl,ch,nonce):
 r=q("INSERT INTO broadcasts(nonce,title,body,btn_text,btn_link,channel,status,created_at)VALUES(%s,%s,%s,%s,%s,%s,'sending',%s)ON CONFLICT(nonce)DO NOTHING RETURNING id",(nonce,title,body,bt,clean_link(bl),ch,now()),1)
 if r:bg(bc_run,r[0])
 return bool(r)
def bc_banner():
 """Home banner: latest website broadcast (7 days). Close hides it on this phone."""
 try:
  since=(datetime.now(timezone.utc)-timedelta(days=7)).isoformat()
  r=q("SELECT id,title,body,link FROM notifications WHERE user_id IS NULL AND kind='broadcast' AND created_at>=%s ORDER BY id DESC LIMIT 1",(since,),1)
  if not r:return""
  i,t,b,l=r;btn=f"<a class=btn href='{esc(l)}'>Open</a>"if l else""
  return f"<div class='card bcban' id=bc{i} hidden><div class=row><span class=tag>📢 Announcement</span><button type=button class=lmx style='position:static;width:30px;height:30px;font-size:18px' onclick=\"localStorage.setItem('bc_x_{i}',1);this.closest('.card').remove()\">&times;</button></div><h3>{esc(t)}</h3><p style='white-space:pre-wrap;margin:0'>{esc(b)}</p>{btn}</div><script>try{{if(!localStorage.getItem('bc_x_{i}'))document.getElementById('bc{i}').hidden=false}}catch(e){{document.getElementById('bc{i}').hidden=false}}</script>"
 except Exception:return""
# ---------- PWA: manifest, service worker, install + push buttons ----------
CSS+=(".bell{position:relative;display:inline-flex;align-items:center;justify-content:center;width:40px;height:40px;border-radius:50%;background:#161616;border:1px solid #2c2c2c;font-size:18px;text-decoration:none}.bell i{position:absolute;top:-4px;right:-4px;min-width:20px;height:20px;padding:0 5px;border-radius:10px;background:#ffb800;color:#050505;font-style:normal;font-size:11px;font-weight:900;display:flex;align-items:center;justify-content:center}"
".txr{background:#121212;border:1px solid #262626;border-radius:16px;margin:8px 0;overflow:hidden}.txr summary{display:flex;align-items:center;gap:10px;padding:12px 14px;cursor:pointer;list-style:none;color:#fff}.txr summary::-webkit-details-marker{display:none}.txr[open]{border-color:#ffb800}.txi{width:40px;height:40px;border-radius:50%;background:#1f1f1f;display:flex;align-items:center;justify-content:center;font-size:19px;flex:none}.txm{flex:1;min-width:0}.txm b{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:14px}.txm small,.txa small{display:block;color:#a9aaad;font-size:12px}.txa{text-align:right;flex:none}.txa b{display:block;font-size:14px}.txd{padding:4px 14px 14px;border-top:1px solid #1c1c1c}"
".sbtn{display:inline-block;padding:9px 14px;border-radius:11px;font-weight:800;font-size:13px;border:0;cursor:pointer;margin:8px 6px 0 0;background:#1f1f1f;color:#fff;font-family:inherit;text-decoration:none}.sbtn.y{background:#ffb800;color:#050505}"
".annp{position:fixed;inset:0;z-index:120;display:flex;align-items:center;justify-content:center;padding:16px}.annback{position:absolute;inset:0;background:rgba(0,0,0,.8)}.anncard{position:relative;width:100%;max-width:420px;max-height:90vh;overflow:auto;background:#121212;border:1px solid #ffb800;border-radius:22px;padding:22px 18px 18px;color:#fff;text-align:center}.annimg{display:block;width:100%;max-height:260px;object-fit:cover;border-radius:14px;margin:6px 0 10px;background:#050505}.anncard h2{margin:6px 0;font-size:21px;color:#ffb800}.anntxt{color:#fff;white-space:pre-wrap;line-height:1.55;font-size:15px}.annx{position:absolute;top:10px;right:10px;width:34px;height:34px;border-radius:50%;border:0;background:#1f1f1f;color:#fff;font-size:20px;cursor:pointer}"
".instbar{display:flex;align-items:center;gap:8px;background:#121212;border:1px solid #ffb800;border-radius:16px;padding:10px 12px;margin:12px 0}.instbar span{flex:1;font-size:14px;font-weight:700}.instbar button{border:0;border-radius:10px;padding:8px 12px;font-weight:900;cursor:pointer;background:#ffb800;color:#050505;font-family:inherit}.instbar button.x{background:#1f1f1f;color:#fff}.ihelp{white-space:pre-line;text-align:left;line-height:1.8;font-size:15px}.bcban{border-color:#ffb800;margin-top:12px}")
MANIFEST=json.dumps({"name":"DLEO PLUG","short_name":"DLEO PLUG","description":"Logs • Numbers • Boost","id":"/","start_url":"/?source=app","scope":"/","display":"standalone","orientation":"portrait","background_color":"#050505","theme_color":"#050505","icons":[{"src":"/icon-192.png","sizes":"192x192","type":"image/png","purpose":"any"},{"src":"/icon-512.png","sizes":"512x512","type":"image/png","purpose":"any"},{"src":"/icon-512.png","sizes":"512x512","type":"image/png","purpose":"maskable"}]})
SW_JS="""self.addEventListener('install',function(e){self.skipWaiting()});
self.addEventListener('activate',function(e){e.waitUntil(self.clients.claim())});
self.addEventListener('fetch',function(e){var u=new URL(e.request.url);if(u.origin===self.location.origin&&(u.pathname==='/logo.webp'||u.pathname==='/icon-192.png')){e.respondWith(caches.open('dleo-logo-v2').then(function(c){return c.match(e.request).then(function(r){return r||fetch(e.request).then(function(n){if(n.ok)c.put(e.request,n.clone());return n})})}));return}if(e.request.mode!=='navigate')return;e.respondWith(fetch(e.request).catch(function(){return new Response('<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><body style="background:#050505;color:#fff;font-family:sans-serif;text-align:center;padding:48px 20px"><h2>DLEO <span style="color:#ffb800">PLUG</span></h2><p style="color:#a9aaad">You are offline. Check your connection and try again.</p></body>',{headers:{'Content-Type':'text/html; charset=utf-8'}})}))});
self.addEventListener('push',function(e){var d={};try{d=e.data.json()}catch(x){d={title:'DLEO PLUG',body:e.data?e.data.text():''}}e.waitUntil(self.registration.showNotification(d.title||'DLEO PLUG',{body:d.body||'',icon:d.icon||'/icon-192.png',badge:'/icon-192.png',data:{url:d.url||'/'}}))});
self.addEventListener('notificationclick',function(e){e.notification.close();var u=new URL((e.notification.data&&e.notification.data.url)||'/',self.location.origin).href;e.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(function(cs){for(var i=0;i<cs.length;i++){var c=cs[i];if(c.url.indexOf(self.location.origin)===0&&'focus' in c){return c.focus().then(function(w){return w&&w.navigate?w.navigate(u):null}).catch(function(){return clients.openWindow(u)})}}return clients.openWindow(u)}))});
"""
web.add_url_rule("/robots.txt",endpoint="robots_txt",view_func=lambda:("User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /wallet\nSitemap: https://dleoplug.com.ng/sitemap.xml\n",200,{"Content-Type":"text/plain"}))
web.add_url_rule("/sitemap.xml",endpoint="sitemap_xml",view_func=lambda:("<?xml version='1.0' encoding='UTF-8'?><urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'><url><loc>https://dleoplug.com.ng/</loc></url></urlset>",200,{"Content-Type":"application/xml"}))
IMG_CACHE={"Cache-Control":"public, max-age=31536000, immutable"}
web.add_url_rule("/logo.webp",endpoint="logo_webp",view_func=lambda:(LOGO_WEBP,200,dict(IMG_CACHE,**{"Content-Type":"image/webp"})))
web.add_url_rule("/icon-192.png",endpoint="icon_192",view_func=lambda:(LOGO_PNG192,200,dict(IMG_CACHE,**{"Content-Type":"image/png"})))
web.add_url_rule("/icon-512.png",endpoint="icon_512",view_func=lambda:(LOGO_PNG512,200,dict(IMG_CACHE,**{"Content-Type":"image/png"})))
web.add_url_rule("/manifest.json",endpoint="web_manifest2",view_func=lambda:(MANIFEST,200,{"Content-Type":"application/manifest+json","Cache-Control":"no-cache"}))
web.add_url_rule("/sw.js",endpoint="web_sw",view_func=lambda:(SW_JS,200,{"Content-Type":"application/javascript","Service-Worker-Allowed":"/","Cache-Control":"no-cache"}))
PWA_HTML="""<div id=insthelp class=lm><div class=lmback onclick="document.getElementById('insthelp').classList.remove('open')"></div><div class=lmcard><button type=button class=lmx onclick="document.getElementById('insthelp').classList.remove('open')">&times;</button><img class=lmlogo src='/logo.webp?v=2' width=64 height=64 alt=''><h2 class=lmh>Install DLEO <b>PLUG</b></h2><div class=ihelp id=ihtext></div><button type=button class=btn onclick="document.getElementById('insthelp').classList.remove('open')">OK</button></div></div><script>
var VAPID='__VAPID__',DEFER=null;
if('serviceWorker' in navigator){navigator.serviceWorker.register('/sw.js').catch(function(){})}
function isIOS(){return /iphone|ipad|ipod/i.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1)}
function isAndroid(){return /android/i.test(navigator.userAgent)}
function isApp(){return (window.matchMedia&&matchMedia('(display-mode: standalone)').matches)||navigator.standalone===true}
function instShow(){document.querySelectorAll('.instonly').forEach(function(e){e.hidden=isApp()});var b=document.getElementById('instbar');if(b){var x=null;try{x=localStorage.getItem('inst_x')}catch(e){}b.hidden=isApp()||!!x}}
window.addEventListener('beforeinstallprompt',function(e){e.preventDefault();DEFER=e;instShow()});
window.addEventListener('appinstalled',function(){DEFER=null;instShow()});
function installApp(){if(isApp()){alert('DLEO PLUG is already on your Home Screen ✅');return}if(DEFER){DEFER.prompt();DEFER.userChoice.then(function(){DEFER=null;instShow()});return}
var t;if(isIOS()){t=/crios|fxios|edgios/i.test(navigator.userAgent)?'On iPhone/iPad:\\n1. Tap the Share button ⬆️ (top or bottom of the browser).\\n2. Tap “Add to Home Screen” ➕.\\n3. Tap “Add”.\\n\\nIf you don’t see it, open this site in Safari and do the same.':'On iPhone/iPad (Safari):\\n1. Tap the Share button ⬆️ at the bottom of Safari.\\n2. Scroll down and tap “Add to Home Screen” ➕.\\n3. Tap “Add”. DLEO PLUG now opens like an app.\\n\\nTo get notifications: open DLEO PLUG from your Home Screen, then tap 🔔 Turn on notifications.'}
else if(isAndroid()){t='On Android (Chrome):\\n1. Tap the menu ⋮ at the top right.\\n2. Tap “Install app” or “Add to Home screen”.\\n3. Tap “Install”.\\n\\nSamsung Internet: tap ☰ → “Add page to” → “Home screen”.'}
else{t='On computer (Chrome / Edge):\\nClick the install icon ⊕ in the address bar, or open the menu ⋮ → “Install DLEO PLUG”.'}
document.getElementById('ihtext').textContent=t;document.getElementById('insthelp').classList.add('open')}
function instDismiss(){try{localStorage.setItem('inst_x',1)}catch(e){}var b=document.getElementById('instbar');if(b)b.hidden=true}
function b64u(s){var p='='.repeat((4-s.length%4)%4),b=(s+p).replace(/-/g,'+').replace(/_/g,'/'),r=atob(b),o=new Uint8Array(r.length);for(var i=0;i<r.length;i++)o[i]=r.charCodeAt(i);return o}
function pushSave(s){return fetch('/push/subscribe',{method:'POST',headers:{'Content-Type':'application/json'},credentials:'same-origin',body:JSON.stringify(s)})}
function enablePush(btn){if(!('serviceWorker' in navigator)||!('PushManager' in window)||!window.Notification){alert(isIOS()?'On iPhone: first add DLEO PLUG to your Home Screen (Share ⬆️ → Add to Home Screen), open it from the Home Screen, then tap this button again.':'This browser does not support notifications. Try Chrome.');return}
if(!VAPID){alert('Notifications are not available yet. Please try again later.');return}
Notification.requestPermission().then(function(p){if(p!=='granted'){alert('Notifications are blocked. Allow notifications for this site in your browser settings.');return}
navigator.serviceWorker.ready.then(function(reg){return reg.pushManager.getSubscription().then(function(s){return s||reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:b64u(VAPID)})})}).then(pushSave).then(function(){if(btn)btn.textContent='🔔 Notifications on ✅'}).catch(function(){alert('Could not turn on notifications. Please try again.')})})}
document.addEventListener('DOMContentLoaded',function(){instShow();if(window.Notification&&Notification.permission==='granted'){document.querySelectorAll('.pushbtn').forEach(function(b){b.textContent='🔔 Notifications on ✅'});if(VAPID&&'serviceWorker' in navigator&&'PushManager' in window){navigator.serviceWorker.ready.then(function(r){return r.pushManager.getSubscription()}).then(function(s){if(s)pushSave(s)}).catch(function(){})}}});
</script>"""
INSTALL_CARD="<div class=card style='margin-top:12px'><h3 style='margin-top:0'>📲 DLEO PLUG App</h3><p class=muted>Add DLEO PLUG to your Home Screen and get notifications for wallet funding, restocks, replies and more.</p><button type=button class='btn instonly' onclick='installApp()'>📲 Install App / Add to Home Screen</button><button type=button class='btn btn2 pushbtn' onclick='enablePush(this)'>🔔 Turn on notifications</button></div>"
INSTALL_BAR="<div class=instbar id=instbar hidden><span>📲 Add DLEO PLUG to your Home Screen</span><button type=button onclick='installApp()'>Install</button><button type=button class=x onclick='instDismiss()' aria-label=Close>✕</button></div>"
@web.route("/push/subscribe",methods=["POST"])
def push_subscribe():
 d=request.get_json(silent=True)or{};ep=str(d.get("endpoint")or"");k=d.get("keys")or{}
 if not ep.startswith("https://")or not k.get("p256dh")or not k.get("auth"):return{"ok":False},400
 uid=web_uid()
 q("INSERT INTO push_subs(endpoint,user_id,p256dh,auth,created_at)VALUES(%s,%s,%s,%s,%s)ON CONFLICT(endpoint)DO UPDATE SET user_id=COALESCE(EXCLUDED.user_id,push_subs.user_id),p256dh=EXCLUDED.p256dh,auth=EXCLUDED.auth",(ep[:1000],uid,str(k["p256dh"])[:300],str(k["auth"])[:100],now()))
 return{"ok":True}
# ---------- Inbox + Refer & Earn pages ----------
@web.route("/inbox")
def web_inbox():
 uid=web_uid()
 if not uid:return need_login()
 since=(datetime.now(timezone.utc)-timedelta(days=60)).isoformat()
 rows=q("SELECT id,title,body,link,created_at FROM notifications WHERE(user_id=%s OR user_id IS NULL)AND created_at>=%s ORDER BY id DESC LIMIT 60",(uid,since))or[]
 seen=(q("SELECT last_id FROM notif_seen WHERE user_id=%s",(uid,),1)or[0])[0]or 0
 if rows:q("INSERT INTO notif_seen(user_id,last_id)VALUES(%s,%s)ON CONFLICT(user_id)DO UPDATE SET last_id=GREATEST(notif_seen.last_id,EXCLUDED.last_id)",(uid,rows[0][0]))
 h="<h1>Notifications 🔔</h1><p class=sub>Wallet, referral, restock and announcements.</p><button type=button class='btn btn2 pushbtn' onclick='enablePush(this)'>🔔 Turn on phone notifications</button>"
 if not rows:h+="<div class=card style='margin-top:12px'>No notifications yet.</div>"
 for i,t,b,l,at in rows:
  new=""
  h+=f"<div class='nrow{' new'if i>seen else''}'><div class=nm><div class=nt2><b>{esc(t)}</b><time>{esc(fmt_ts(_ts(at)))}</time></div><p>{esc(b)}</p></div>{f'<a class=sbtn href={chr(39)}{esc(l)}{chr(39)}>Open</a>'if l else''}</div>"
 return page(uid,"Notifications","profile",h)
@web.route("/refer")
def web_refer():
 uid=web_uid()
 if not uid:return need_login()
 c,earn,rows=ref_stats(uid);wl=f"{SITE}/?ref={uid}";bl=f"{BOTLINK}?start={uid}"
 hist=q("SELECT amount,created_at FROM transactions WHERE user_id=%s AND note LIKE 'Referral%%' AND amount>0 ORDER BY id DESC LIMIT 50",(uid,))or[]
 def box(i,lab,v):return f"<label>{lab}</label><input id={i} readonly value='{esc(v)}' onclick='this.select()'><div style='display:flex;gap:8px'><button type=button class='btn' style='margin-top:4px' onclick=\"copyEl('{i}',this)\">📋 Copy</button><button type=button class='btn btn2' style='margin-top:4px' onclick=\"refShare('{esc(v)}')\">📤 Share</button></div>"
 h=f"<h1>Refer & Earn 🎁</h1><p class=sub>Earn ₦100 when someone you invite funds their wallet for the first time.</p><div class=stats style='display:grid;grid-template-columns:1fr 1fr;gap:10px'><div class=card style='text-align:center'><small class=muted>Total referred</small><div class=price style='font-size:26px'>{c:,}</div></div><div class=card style='text-align:center'><small class=muted>Total earned</small><div class=price style='font-size:26px'>₦{earn:,}</div></div></div><div class=card style='margin-top:12px'>{box('rw','🌐 Website link',wl)}{box('rb','🤖 Telegram bot link',bl)}</div>"
 h+="<div class=sec>Your referrals</div>"+("".join(f"<div class=list><div class=row><b>@{esc(un or ru)}</b><span class={'ok'if pd else'muted'}>{'✅ ₦100 earned'if pd else'⏳ Waiting first funding'}</span></div></div>"for ru,un,pd in rows)or"<div class=card>No referrals yet. Share your link to start earning.</div>")
 h+="<div class=sec>Referral earnings</div>"+("".join(f"<div class=list><div class=row><b>🎁 Referral bonus</b><span class=ok>+₦{a:,}</span></div><div class=muted>{esc(fmt_ts(_ts(at)))}</div></div>"for a,at in hist)or"<div class=card>No referral earnings yet.</div>")
 h+="<script>function refShare(u){var t='Join DLEO PLUG – logs, numbers and boost 🚀';if(navigator.share){navigator.share({title:'DLEO PLUG',text:t,url:u}).catch(function(){})}else{location.href='https://wa.me/?text='+encodeURIComponent(t+' '+u)}}</script>"+COPY_JS
 return page(uid,"Refer & Earn","profile",h)
@web.route("/wallet/status/<ref>")
def web_wallet_status(ref):
 uid=web_uid()
 if not uid:return{"status":"login"},401
 r=q("SELECT status FROM payments WHERE ref=%s AND user_id=%s",(ref,uid),1)
 if not r:return{"status":"missing"},404
 st=r[0]
 if st=="pending"and verify(ref):st="success"
 return{"status":st,"balance":bal(uid)[0]}
# ---------- Admin: Maintenance ----------
@web.route("/admin/maintenance",methods=["GET","POST"])
def admin_maint():
 uid=admin_uid()
 if not uid:return admin_denied()
 if request.method=="POST":
  was=maint_on();on=request.form.get("on")=="1"
  sset("MAINT_ON","1"if on else"0");sset("MAINT_MSG",request.form.get("msg","").strip()[:1500]);sset("MAINT_END",parse_local(request.form.get("end","")))
  return redirect("/admin/maintenance?saved=1"+("&off=1"if was and not on else""))
 on=maint_on();m=sget("MAINT_MSG","");end=to_local_input(sget("MAINT_END",""))
 st="<span class='badge b-wait'>ON • users see maintenance</span>"if on else"<span class='badge b-ok'>OFF • shop is open</span>"
 h=f"<h1>Maintenance 🛠️</h1><p class=sub>Only you can see and control this. While ON, users can't buy or fund; you can still use the full site, admin and bot to test.</p><div class=card>{st}<form method=post><label>Mode</label><select name=on><option value=0{'' if on else ' selected'}>OFF – shop open</option><option value=1{' selected' if on else ''}>ON – maintenance</option></select><label>Message users see (website + bot)</label><textarea name=msg rows=4 placeholder='🛠️ DLEO PLUG is under maintenance. We will be back soon.'>{esc(m)}</textarea><label>Optional end time (Nigeria time). Maintenance turns off by itself at this time.</label><input type=datetime-local name=end value='{esc(end)}'><button class=btn>Save</button></form></div>"
 h+=f"<div class=card style='margin-top:12px{';border-color:#ffb800'if request.args.get('off')else''}'><h3 style='margin-top:0'>We are back 📢</h3><p class=muted>Optional: tell everybody the shop is open again (website + Telegram + phone notifications).</p><form method=post action='/admin/maintenance/back' onsubmit=\"this.querySelector('button').disabled=true\"><input type=hidden name=nonce value='{secrets.token_hex(8)}'><button class='btn btn2'>Send “We are back” broadcast</button></form></div>"
 return apage(uid,"Maintenance","dashboard",h)
@web.route("/admin/maintenance/back",methods=["POST"])
def admin_maint_back():
 uid=admin_uid()
 if not uid:return admin_denied()
 bc_create("✅ We are back!","DLEO PLUG is open again. You can buy and fund your wallet now. Thank you for waiting 💛","Open DLEO PLUG","/","both",request.form.get("nonce")or secrets.token_hex(8))
 return redirect("/admin/broadcast?sent=1")
# ---------- Admin: Backup / Export ----------
EXPORT_KINDS={"users":"👥 Users","orders":"🛍️ Orders","transactions":"💳 Transactions","vendors":"🏪 Vendors","payouts":"💸 Payouts"}
@web.route("/admin/export")
def admin_export():
 uid=admin_uid()
 if not uid:return admin_denied()
 f0=esc(request.args.get("from",""));t0=esc(request.args.get("to",""))
 h=f"<h1>Backup / Export 🗄️</h1><p class=sub>Download CSV files. Passwords, API keys and tokens are never included. Log login details and OTP codes are left out too.</p><div class=card><form id=exf><div class=filters><div><label>From</label><input type=date name=from value='{f0}'></div><div><label>To</label><input type=date name=to value='{t0}'></div></div><p class=muted>Leave dates empty to download everything. Users have no sign-up date, so the users file is always complete.</p></form>"
 for k,lab in EXPORT_KINDS.items():h+=f"<button type=button class=sbtn onclick=\"var f=new FormData(document.getElementById('exf'));location.href='/admin/export/{k}.csv?'+new URLSearchParams(f).toString()\">⬇️ {lab}</button>"
 return apage(uid,"Backup / Export","dashboard",h+"</div>")
@web.route("/admin/export/<kind>.csv")
def admin_export_csv(kind):
 uid=admin_uid()
 if not uid:return admin_denied()
 if kind not in EXPORT_KINDS:return redirect("/admin/export")
 f0=request.args.get("from","");t0=request.args.get("to","")
 f0=f0 if re.fullmatch(r"\d{4}-\d{2}-\d{2}",f0)else"";t0=t0 if re.fullmatch(r"\d{4}-\d{2}-\d{2}",t0)else""
 def dc(col):
  s="";a=[]
  if f0:s+=f" AND LEFT(COALESCE({col},''),10)>=%s";a.append(f0)
  if t0:s+=f" AND LEFT(COALESCE({col},''),10)<=%s";a.append(t0)
  return s,tuple(a)
 rows=[]
 if kind=="users":
  head=["user_id","username","email","balance","spent","referred_by","referral_bonus_paid","banned","restricted","restrict_until"]
  rows=q("SELECT user_id,username,email,balance,spent,ref_by,ref_paid,banned,restricted,restrict_until FROM users ORDER BY user_id")or[]
 elif kind=="orders":
  head=["type","order_id","user_id","username","item","quantity","price","status","date","source","phone_or_link"]
  s,a=dc("s.sold_at");rows+=[("log",)+tuple(r)for r in(q("SELECT COALESCE(NULLIF(s.external_id,''),s.id::text),s.buyer_id,u.username,COALESCE(p.category||' | '||p.title,s.api_category||' | '||s.api_title,s.api_title),1,COALESCE(s.sold_price,p.price),s.status,s.sold_at,COALESCE(s.source,'store'),'' FROM log_stock s LEFT JOIN log_products p ON p.id=s.product_id LEFT JOIN users u ON u.user_id=s.buyer_id WHERE s.status NOT IN('available','paused')"+s+" ORDER BY s.id",a)or[])]
  s,a=dc("n.created_at");rows+=[("number",)+tuple(r)for r in(q("SELECT n.external_id,n.user_id,u.username,n.number_title,1,n.price,n.status,n.created_at,'numbers',n.phone FROM number_orders n LEFT JOIN users u ON u.user_id=n.user_id WHERE TRUE"+s+" ORDER BY n.id",a)or[])]
  s,a=dc("b.created_at");rows+=[("boost",)+tuple(r)for r in(q("SELECT b.external_id,b.user_id,u.username,b.title,b.qty,b.price,b.status,b.created_at,'boost',b.link FROM boost_orders b LEFT JOIN users u ON u.user_id=b.user_id WHERE TRUE"+s+" ORDER BY b.id",a)or[])]
 elif kind=="transactions":
  head=["source","id","user_id","username","amount","type","note","status","date"]
  s,a=dc("t.created_at");rows+=[("wallet",)+tuple(r)for r in(q("SELECT t.id,t.user_id,u.username,t.amount,t.type,t.note,'done',t.created_at FROM transactions t LEFT JOIN users u ON u.user_id=t.user_id WHERE TRUE"+s+" ORDER BY t.id",a)or[])]
  s,a=dc("p.created_at");rows+=[("funding",)+tuple(r)for r in(q("SELECT p.ref,p.user_id,u.username,p.amount,'funding','Paystack',p.status,p.created_at FROM payments p LEFT JOIN users u ON u.user_id=p.user_id WHERE TRUE"+s+" ORDER BY p.created_at",a)or[])]
 elif kind=="vendors":
  head=["user_id","username","status","role","full_name","whatsapp_number","calling_number","bank_name","account_number","account_name"]
  rows=q("SELECT user_id,username,status,role,full_name,whatsapp_number,calling_number,bank_name,account_number,account_name FROM vendors ORDER BY user_id")or[]
 else:
  head=["payout_id","owner_id","role","order_details","sale_price","percent","amount","status","due_at","bank_details","created_at"]
  s,a=dc("created_at");rows=q("SELECT id,owner_id,role,order_details,sale_price,percent,amount,status,due_at,bank_details,created_at FROM payouts WHERE TRUE"+s+" ORDER BY id",a)or[]
 def cell(v):
  v=""if v is None else str(v)
  return"'"+v if v[:1]in("=","+","@","\t","\r")or(v[:1]=="-"and not re.fullmatch(r"-?\d+(\.\d+)?",v))else v
 out=io.StringIO();w=csv.writer(out);w.writerow(head)
 for r in rows:w.writerow([cell(x)for x in r])
 fn=f"dleoplug-{kind}-{(f0 or 'all')}-{(t0 or datetime.now(WAT).strftime('%Y-%m-%d'))}.csv"
 return Response("\ufeff"+out.getvalue(),mimetype="text/csv",headers={"Content-Disposition":f"attachment; filename={fn}","Cache-Control":"no-store"})
# ---------- Admin: Announcement ----------
@web.route("/admin/announcement",methods=["GET","POST"])
def admin_ann():
 uid=admin_uid()
 if not uid:return admin_denied()
 cur=ann();err=""
 if request.method=="POST":
  f=request.form;title=f.get("title","").strip()[:120];text=f.get("text","").strip()[:2000];btn=f.get("btn","").strip()[:40];link=clean_link(f.get("link",""))
  img=cur["IMG"];sig=sget("ANN_IMGSIG","");fl=request.files.get("imgfile");iu=f.get("img","").strip()
  if f.get("rmimg"):img=""
  elif fl and fl.filename:
   data=fl.read(2500001)
   if len(data)>2500000 or not(fl.mimetype or"").startswith("image/"):err="Image must be a picture under 2.5 MB."
   else:
    q("INSERT INTO ann_images(id,mime,data)VALUES('current',%s,%s)ON CONFLICT(id)DO UPDATE SET mime=EXCLUDED.mime,data=EXCLUDED.data",(fl.mimetype,data))
    sig=hashlib.sha1(data).hexdigest();sset("ANN_IMGSIG",sig);img="upload"
  elif iu:img=iu if iu.startswith(("https://","http://"))else img
  if btn and not link:err="Add a button link (https://... or /page) or leave the button text empty."
  if not(title or text):err="Write a title or details."
  if not err:
   aid=hashlib.sha1(f"{title}|{text}|{img}|{sig if img=='upload'else''}|{btn}|{link}".encode()).hexdigest()[:12]
   for k,v in(("ON","1"if f.get("on")else"0"),("ID",aid),("TITLE",title),("TEXT",text),("IMG",img),("BTN",btn),("LINK",link),("EXP",parse_local(f.get("exp","")))):sset("ANN_"+k,v)
   return redirect("/admin/announcement?saved=1")
  cur=dict(cur,TITLE=title,TEXT=text,BTN=btn,LINK=link)
 a=cur;st={k:n for k,n in(q("SELECT kind,n FROM ann_stats WHERE ann_id=%s",(a["ID"],))or[])}if a["ID"]else{}
 badge=("<span class='badge b-ok'>ON • showing</span>"if a["active"]else"<span class='badge b-info'>Expired</span>"if a["expired"]else"<span class='badge b-info'>OFF</span>")
 sent=sget("ANN_TG_SENT","")==a["ID"]and a["ID"]
 h=f"<h1>Announcement 📣</h1><p class=sub>Popup shows once each time someone opens the website/app. Closing hides it until they come back again.</p>"+(f"<div class='card awarn'>⚠️ {esc(err)}</div>"if err else"")
 h+=f"<div class=card>{badge}<form method=post enctype=multipart/form-data><label style='display:flex;gap:8px;align-items:center'><input type=checkbox name=on value=1 style='width:22px;height:22px;margin:0'{' checked'if a['ON']=='1'else''}> Show popup (ON)</label><label>Title</label><input id=at name=title maxlength=120 value='{esc(a['TITLE'])}'><label>Details / text</label><textarea id=ax name=text rows=5 maxlength=2000>{esc(a['TEXT'])}</textarea><label>Image (optional): upload</label><input type=file name=imgfile accept='image/*' id=af><label>or image link</label><input id=ai name=img placeholder='https://...' value='{esc(a['IMG']if a['IMG']!='upload'else'')}'>"+(f"<label style='display:flex;gap:8px;align-items:center'><input type=checkbox name=rmimg value=1 style='width:22px;height:22px;margin:0'> Remove current image</label>"if a["IMG"]else"")+f"<label>Button text (optional)</label><input id=ab name=btn maxlength=40 value='{esc(a['BTN'])}' placeholder='e.g. Buy now'><label>Button link</label><input id=al name=link value='{esc(a['LINK'])}' placeholder='https://... or /numbers'><label>Expiry (optional, Nigeria time)</label><input type=datetime-local name=exp value='{esc(to_local_input(a['EXP']))}'><button class=btn>Save Announcement</button></form></div>"
 h+=f"<div class=sec>Live preview</div><div style='position:relative;background:#050505;border:1px dashed #2c2c2c;border-radius:18px;padding:18px'><div id=apv></div></div><script>(function(){{var CUR='{esc(a['img_url'])}';function v(i){{return document.getElementById(i).value}}var fileUrl='';document.getElementById('af').addEventListener('change',function(){{var f=this.files[0];fileUrl=f?URL.createObjectURL(f):'';r()}});function r(){{var c=document.createElement('div');c.className='anncard';var x=document.createElement('button');x.type='button';x.className='annx';x.innerHTML='&times;';c.appendChild(x);var im=fileUrl||v('ai')||CUR;if(im){{var g=document.createElement('img');g.className='annimg';g.src=im;c.appendChild(g)}}var h=document.createElement('h2');h.textContent=v('at');c.appendChild(h);var t=document.createElement('div');t.className='anntxt';t.textContent=v('ax');c.appendChild(t);if(v('ab')){{var b=document.createElement('a');b.className='btn';b.textContent=v('ab');b.href='javascript:void(0)';c.appendChild(b)}}var p=document.getElementById('apv');p.innerHTML='';p.appendChild(c)}}['at','ax','ai','ab','al'].forEach(function(i){{document.getElementById(i).addEventListener('input',r)}});r()}})()</script>"
 h+=f"<div class=card style='margin-top:12px'><h3 style='margin-top:0'>Telegram</h3><p class=muted>Sends the same title, text, image and button to every bot user once (plus phone notifications). New users also get it on their first /start while it is ON.</p>"+(f"<p class=ok>✅ Already sent for this announcement.</p>"if sent else f"<form method=post action='/admin/announcement/telegram' onsubmit=\"if(!confirm('Send to all Telegram users now?'))return false;this.querySelector('button').disabled=true\"><button class='btn'{'' if a['active'] else ' disabled'}>📤 Send to Telegram (once)</button></form>"+(""if a["active"]else"<p class=muted>Turn the announcement ON first.</p>"))+"</div>"
 h+=f"<div class=sec>Stats (this announcement)</div><div class=stats><div class=stat><small>Website views</small><b>{st.get('view',0):,}</b></div><div class=stat><small>Button clicks</small><b>{st.get('click',0):,}</b></div><div class=stat><small>Closed</small><b>{st.get('close',0):,}</b></div><div class=stat><small>TG sent</small><b>{st.get('tg_sent',0):,}</b></div></div><div class=stats style='grid-template-columns:1fr 1fr'><div class=stat><small>TG failed</small><b>{st.get('tg_fail',0):,}</b></div><div class=stat><small>TG button clicks</small><b>{st.get('tg_click',0):,}</b></div></div>"
 return apage(uid,"Announcement","dashboard",h)
@web.route("/admin/announcement/telegram",methods=["POST"])
def admin_ann_tg():
 uid=admin_uid()
 if not uid:return admin_denied()
 a=ann()
 if a["active"]and q("INSERT INTO settings(key,value)VALUES('ANN_TG_SENT',%s)ON CONFLICT(key)DO UPDATE SET value=EXCLUDED.value WHERE settings.value IS DISTINCT FROM EXCLUDED.value RETURNING key",(a["ID"],),1):bg(ann_tg_all,a["ID"])
 return redirect("/admin/announcement?saved=1")
# ---------- Admin: Restock ----------
@web.route("/admin/restock",methods=["GET","POST"])
def admin_restock():
 uid=admin_uid()
 if not uid:return admin_denied()
 if request.method=="POST":
  for k,(_,_,_,key,_)in RESTOCK.items():
   v=_num(request.form.get(key,""))
   if v is not None and v>=0:sset(key,f"{v:g}")
  return redirect("/admin/restock?saved=1")
 b=prov_balances()
 h="<h1>Restock Alerts 🔔</h1><p class=sub>When a balance goes UP past its threshold, everybody gets one generic alert (Telegram + website + phone). No spam: it waits until the balance drops below and crosses up again. Users never see provider names.</p><div class=card><form method=post>"
 for k,(msg,_,_,key,lab)in RESTOCK.items():
  cur=b.get(k);st=sget("RESTOCK_STATE_"+k,"")
  h+=f"<label>{esc(lab)} threshold</label><input name={key} value='{setting(key):g}' inputmode=decimal><p class=muted>Now: {('—' if cur is None else (('₦' if k=='sujan' else '$')+format(cur,',.2f')))} • {'above (alert sent)' if st=='1' else 'below (waiting)' if st=='0' else 'not checked yet'} • Users see: “{esc(msg)}”</p>"
 h+="<button class=btn>Save thresholds</button></form></div><div class=card style='margin-top:12px'><h3 style='margin-top:0'>Send Restock Alert now</h3>"
 for k,(msg,_,_,_,_)in RESTOCK.items():h+=f"<form method=post action='/admin/restock/send/{k}' onsubmit=\"if(!confirm('Send “{esc(msg)}” to everybody?'))return false;this.querySelector('button').disabled=true\"><button class=sbtn>📢 {esc(msg)}</button></form>"
 return apage(uid,"Restock","dashboard",h+"</div>")
@web.route("/admin/restock/send/<k>",methods=["POST"])
def admin_restock_send(k):
 uid=admin_uid()
 if not uid:return admin_denied()
 if k in RESTOCK and time.time()-_ts(sget("RESTOCK_MANUAL_"+k,""))>60:sset("RESTOCK_MANUAL_"+k,now());restock_send(k)
 return redirect("/admin/restock?saved=1")
CSS+="""body{padding:14px 14px 92px;font-size:15px;line-height:1.45}h1{font-size:22px;line-height:1.25;margin:14px 0 6px}h3{font-size:16px}.sub{font-size:13.5px;margin:0 0 12px}.logo{display:inline-flex;align-items:center;gap:8px}.tlogo{width:34px;height:34px;border-radius:50%;object-fit:cover;flex:none;display:block;background:#050505}.card{padding:14px;border-radius:16px}.list{padding:12px 14px;border-radius:14px;margin:8px 0}.btn{padding:12px 14px;font-size:15px;border-radius:12px;min-height:46px}input,select,textarea{font-size:16px;padding:11px 12px;border-radius:11px}.sbtn{padding:8px 12px;font-size:13px;border-radius:10px;min-height:36px;margin:6px 6px 0 0;transition:transform .08s,opacity .15s}.sbtn:active,.btn:active,.dbtn:active,.newmsg:active{transform:scale(.97)}.sbtn:disabled,.btn:disabled{opacity:.6}.sbtn.y{background:#ffb800;color:#050505}.sbtn.r{background:#1f1f1f;color:#fff;border:1px solid #3a3a3a}.sbtn.nx{background:transparent;border:1px solid #3a3a3a;color:#d4d5d7}.sbtn.done{background:#ffd000;color:#050505}.hero{padding:16px 18px;border-radius:18px;margin:12px 0}.hero strong{font-size:30px}.dgrid{grid-template-columns:repeat(2,1fr);gap:10px;margin:8px 0 4px}@media(min-width:560px){.dgrid{grid-template-columns:repeat(3,1fr)}}.dbtn{min-height:84px;padding:12px;border-radius:16px;gap:4px}.dbtn .de{font-size:22px;line-height:1}.dbtn b{font-size:14px}.dbtn small{font-size:12px;color:#a9aaad;line-height:1.3}.sec{margin:18px 0 6px;font-size:12px;font-weight:800;letter-spacing:.6px;text-transform:uppercase;color:#a9aaad}.stats{gap:8px;margin:10px 0}.stat{padding:10px 6px;border-radius:14px}.stat b{font-size:18px;margin-top:2px}.stat em{display:block;font-style:normal;font-size:11px;color:#a9aaad;margin-top:2px}.shead,.uhead{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:12px 0 4px}.shead h1,.uhead h1{margin:0}.uhead>div:nth-child(2){flex:1;min-width:0}.newmsg{flex:none;width:44px;height:44px;border-radius:50%;border:0;background:#ffb800;color:#050505;font-size:20px;display:inline-flex;align-items:center;justify-content:center;cursor:pointer;text-decoration:none;box-shadow:0 4px 14px rgba(255,184,0,.25)}.achips{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 10px}.achip{display:inline-flex;gap:6px;align-items:center;padding:7px 12px;border-radius:999px;background:#161616;border:1px solid #2c2c2c;color:#d4d5d7;font-size:13px;text-decoration:none}.achip.hot{border-color:#ffb800;color:#ffb800}.achip b{color:#fff}.apibal{margin:6px 0 4px}.apir{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid #1f1f1f}.apir:last-child{border:0}.apir small{display:block;color:#a9aaad;font-size:12px}.apiv{color:#ffb800;font-variant-numeric:tabular-nums}.upcard{max-width:440px;width:100%}.upcard h3{margin:0 0 10px}.upl{max-height:55vh;overflow:auto;margin-top:8px}.upi{display:flex;gap:10px;align-items:center;padding:9px 4px;border-bottom:1px solid #1f1f1f;color:#fff;text-decoration:none}.upi small{display:block;color:#a9aaad;font-size:12px}.upi .cav{width:38px;height:38px;font-size:16px}.ulist{margin-top:8px}.urow,.arow,.nrow{display:flex;align-items:center;gap:10px;padding:10px 12px;margin:6px 0;background:#121212;border:1px solid #262626;border-radius:14px;color:#fff;text-decoration:none}.urow .cav{width:40px;height:40px;font-size:17px;flex:none}.um,.am,.nm{flex:1;min-width:0}.um b,.am b{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.um small,.am small{display:block;color:#a9aaad;font-size:12px;overflow-wrap:anywhere}.ua,.aa{text-align:right;display:flex;flex-direction:column;align-items:flex-end;gap:4px;flex:none}.cav.big{width:52px;height:52px;font-size:22px;flex:none}.inl{display:flex;gap:8px;align-items:center}.inl input{flex:1;margin:0;min-width:0}.inl .sbtn{margin:0}.acts{display:flex;flex-wrap:wrap;gap:6px}.acts .sbtn{margin:8px 0 0}.nrow{align-items:flex-start}.nrow.new{border-color:#ffb800}.nt2{display:flex;justify-content:space-between;gap:8px}.nt2 time{color:#a9aaad;font-size:11.5px;white-space:nowrap}.nrow p{margin:3px 0 0;white-space:pre-wrap;color:#d4d5d7;font-size:13.5px}.nrow .sbtn{margin:0;flex:none}.pcard,.ncard,.bcard{background:#121212;border:1px solid #262626;border-radius:16px;padding:12px;margin:10px 0}.ph{display:flex;justify-content:space-between;gap:10px}.ph small{display:block;color:#a9aaad;font-size:12px}.pamt{color:#ffb800;font-size:18px;white-space:nowrap}.pmeta,.nmeta{color:#a9aaad;font-size:12.5px;margin:6px 0}.pbank{font-size:13px;background:#0c0c0c;border:1px solid #1f1f1f;border-radius:10px;padding:8px 10px;overflow-wrap:anywhere}.pbank b{letter-spacing:.5px}.pfoot{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:8px;flex-wrap:wrap}.pacts{display:flex;gap:6px}.pacts .sbtn{margin:0}.pcount{color:#ffb800;font-variant-numeric:tabular-nums;font-size:15px}.nh{display:flex;align-items:center;gap:8px}.nt{flex:1;min-width:0;font-size:14.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.ntime{color:#ffb800;font-weight:800;font-size:13px;font-variant-numeric:tabular-nums;white-space:nowrap}.nbadge{display:inline-block;padding:3px 8px;border-radius:999px;font-size:10.5px;font-weight:900;letter-spacing:.4px;text-transform:uppercase;background:#1f1f1f;color:#d4d5d7;white-space:nowrap}.nbadge.active,.nbadge.success,.nbadge.in.progress,.nbadge.processing{background:rgba(255,184,0,.16);color:#ffb800}.nbadge.completed,.nbadge.paid{background:rgba(255,208,0,.12);color:#ffd000}.nbadge.pending{background:rgba(252,143,1,.16);color:#fc8f01}.nbadge.cancelled,.nbadge.canceled,.nbadge.expired,.nbadge.partial{background:#1a1a1a;color:#8b8c90}.nnum{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:8px 0 2px}.nnum span{font-size:21px;font-weight:800;letter-spacing:.5px;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}.nnum .sbtn{margin:0;flex:none}.ncodes{margin-top:6px}.ncode{display:flex;align-items:center;justify-content:space-between;gap:10px;background:#0c0c0c;border:1px solid #262626;border-radius:12px;padding:8px 10px;margin-top:6px}.ncode.new{border-color:#ffb800}.ncode b{display:block;font-size:22px;letter-spacing:2px;color:#ffb800;font-variant-numeric:tabular-nums}.ncode small{display:block;color:#a9aaad;font-size:11.5px;overflow-wrap:anywhere}.ncode .sbtn{margin:0;flex:none}.nwait{display:flex;align-items:center;gap:8px;color:#a9aaad;font-size:14px;padding:8px 2px}.nwait i{width:8px;height:8px;border-radius:50%;background:#ffb800;animation:pulse 1.2s infinite}@keyframes pulse{0%,100%{opacity:.3;transform:scale(.8)}50%{opacity:1;transform:scale(1.15)}}.ncard.cancelled,.ncard.expired{opacity:.72}.ncard form .sbtn{margin:8px 0 0}.flash{animation:flash 1.6s ease 2}@keyframes flash{0%,100%{box-shadow:0 0 0 0 rgba(255,184,0,0)}40%{box-shadow:0 0 0 3px rgba(255,184,0,.75)}}.btarget{background:#0c0c0c;border:1px solid #1f1f1f;border-radius:10px;padding:8px 10px;margin:8px 0 0}.btarget small{display:block;color:#a9aaad;font-size:11.5px}.btarget b{display:block;font-size:15px;overflow-wrap:anywhere}.toast,.stoast{position:fixed;left:50%;bottom:92px;transform:translate(-50%,20px);max-width:min(92vw,420px);background:#161616;border:1px solid #ffb800;color:#fff;padding:11px 14px;border-radius:14px;font-size:14px;font-weight:700;box-shadow:0 10px 30px rgba(0,0,0,.5);opacity:0;pointer-events:none;transition:.25s;z-index:140}.toast.on,.stoast.on{opacity:1;transform:translate(-50%,0);pointer-events:auto}.stoast{cursor:pointer}.sov{position:fixed;inset:0;z-index:130;background:rgba(0,0,0,.8);display:flex;align-items:center;justify-content:center;padding:16px}.sovc{width:100%;max-width:440px;max-height:90vh;overflow:auto;background:#121212;border:1px solid #2c2c2c;border-radius:20px;padding:18px;animation:pop .22s ease}@keyframes pop{from{transform:scale(.94);opacity:0}to{transform:none;opacity:1}}.sok{width:52px;height:52px;border-radius:50%;background:linear-gradient(135deg,#ffd000,#fc8f01);color:#050505;font-size:28px;font-weight:900;display:flex;align-items:center;justify-content:center;margin:0 auto 6px}.sovc h2{text-align:center;margin:2px 0 2px;font-size:19px}.sitem{text-align:center;color:#a9aaad;margin:0 0 10px;font-size:14px}.srow{display:flex;justify-content:space-between;gap:12px;padding:8px 0;border-bottom:1px solid #1f1f1f;font-size:14px}.srow span{color:#a9aaad;flex:none}.srow b{text-align:right;overflow-wrap:anywhere}.sovc label{margin-top:10px}.sbtns{margin-top:8px}.phead{display:flex;align-items:center;gap:12px;background:#121212;border:1px solid #262626;border-radius:16px;padding:12px;margin:12px 0 10px}.pm{flex:1;min-width:0}.pm b{display:block;font-size:17px;overflow:hidden;text-overflow:ellipsis}.pm small{display:block;color:#a9aaad;font-size:12px;overflow-wrap:anywhere}.pbal{text-align:right;flex:none}.pbal small{display:block;color:#a9aaad;font-size:11.5px}.pbal b{color:#ffb800;font-size:18px}.pstats{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}.pstats a{background:#121212;border:1px solid #262626;border-radius:14px;padding:10px 4px;text-align:center}.pstats b{display:block;font-size:16px;overflow:hidden;text-overflow:ellipsis}.pstats small{color:#a9aaad;font-size:11.5px}.menu{background:#121212;border:1px solid #262626;border-radius:16px;margin:10px 0;overflow:hidden}.menu a{display:flex;align-items:center;gap:12px;padding:12px 14px;border-bottom:1px solid #1f1f1f}.menu a:last-child{border:0}.menu span{font-size:20px;width:26px;text-align:center}.menu b{display:block;font-size:14.5px}.menu small{color:#a9aaad;font-size:12px}.fold{margin:10px 0}.fold summary{cursor:pointer;list-style:none;display:flex;flex-direction:column;gap:2px}.fold summary::-webkit-details-marker{display:none}.fold[open] summary{margin-bottom:6px}.qamt{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin:10px 0 4px}.qamt button{background:#1f1f1f;border:1px solid #2c2c2c;color:#fff;border-radius:10px;padding:9px 2px;font-weight:800;font-size:13px;cursor:pointer;font-family:inherit}.qamt button:active{background:#ffb800;color:#050505}.amtin{display:flex;align-items:center;background:#0c0c0c;border:1px solid #2c2c2c;border-radius:11px;padding-left:12px}.amtin span{color:#a9aaad;font-weight:800}.amtin input{border:0;background:transparent;margin:0}.payacc{padding:4px 14px}.pa-row{padding:11px 0;border-bottom:1px solid #1f1f1f}.pa-row small{display:block;color:#a9aaad;font-size:12px;margin-bottom:2px}.pa-row b{font-size:15.5px}.pa-row.big b{font-size:22px;letter-spacing:1px;color:#ffb800;font-variant-numeric:tabular-nums}.pa-v{display:flex;align-items:center;justify-content:space-between;gap:10px}.pa-v .sbtn{margin:0;flex:none}.pa-exp{padding:11px 0;color:#a9aaad;font-size:13px}.pa-exp b{color:#fff}.fst{display:flex;align-items:center;gap:10px}.spin{width:16px;height:16px;border-radius:50%;border:2px solid #2c2c2c;border-top-color:#ffb800;animation:spin .8s linear infinite;flex:none}@keyframes spin{to{transform:rotate(360deg)}}.sgrid{display:grid;grid-template-columns:1fr;gap:10px}@media(min-width:560px){.sgrid{grid-template-columns:1fr 1fr}}.cattach{flex:none;width:40px;height:44px;border:0;background:transparent;display:flex;align-items:center;justify-content:center;cursor:pointer;padding:0}.cattach[hidden]{display:none}.cprevbar{display:flex;align-items:center;gap:10px;padding:8px 12px;background:#121212;border-top:1px solid #262626}.cprevbar[hidden]{display:none}.cpthumb{width:48px;height:48px;border-radius:10px;overflow:hidden;background:#0c0c0c;flex:none}.cpthumb img,.cpthumb video{width:100%;height:100%;object-fit:cover}.cpinfo{flex:1;min-width:0}.cpinfo b{display:block;font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.cpinfo small{color:#a9aaad;font-size:12px}.cpbar{height:4px;background:#262626;border-radius:4px;margin:4px 0;overflow:hidden}.cpbar i{display:block;height:100%;width:0;background:#ffb800;transition:width .2s}.cpx{width:32px;height:32px;border-radius:50%;border:0;background:#1f1f1f;color:#fff;cursor:pointer;flex:none}.bmedia{margin:2px 0 4px}.bmedia img{display:block;width:100%;max-width:260px;max-height:320px;object-fit:cover;border-radius:12px;cursor:zoom-in;background:#0c0c0c}.bmedia video{display:block;width:100%;max-width:280px;max-height:360px;border-radius:12px;background:#000}.lbox{position:fixed;inset:0;z-index:200;background:rgba(0,0,0,.92);display:flex;align-items:center;justify-content:center;padding:12px}.lbox[hidden]{display:none}.lbox img{max-width:100%;max-height:100%;border-radius:8px}.chatov{position:fixed;inset:0;z-index:150;display:none}.chatov.open{display:block}.chatovb{position:absolute;inset:0;background:rgba(0,0,0,.6)}.chatovp{position:absolute;inset:0;background:#050505;overflow:hidden;animation:pop .2s ease}.chatovp iframe{width:100%;height:100%;border:0;display:block}@media(min-width:760px){.chatovp{left:auto;right:18px;top:18px;bottom:18px;width:420px;border:1px solid #2c2c2c;border-radius:18px;box-shadow:0 20px 60px rgba(0,0,0,.6)}}"""  # clean, balanced sizes (added last so it wins)
ADMIN_CSS+=".abadge{width:40px;height:40px}.abrand b{font-size:17px}.ahead{border-radius:16px;padding:10px 12px}"
def main():
 if not DB:print("WARNING: env DATABASE_URL is MISSING - the bot and website cannot load data.",flush=True)
 try:init();support_init();init2()
 except Exception as e:print("DB INIT FAILED",repr(e),flush=True)
 threading.Thread(target=lambda:web.run(host="0.0.0.0",port=int(os.getenv("PORT","10000"))),daemon=True).start()
 threading.Thread(target=low_loop,daemon=True).start();threading.Thread(target=payout_loop,daemon=True).start();threading.Thread(target=pay_loop,daemon=True).start();threading.Thread(target=monitor_loop,daemon=True).start();threading.Thread(target=sup_media_loop,daemon=True).start()
 threading.Thread(target=countries,daemon=True).start();threading.Thread(target=services,daemon=True).start();threading.Thread(target=suj_test_print,daemon=True).start()
 if not TOKEN:
  print("WARNING: env BOT_TOKEN is MISSING - Telegram bot is off, website keeps running.",flush=True)
  while True:time.sleep(3600)
 app=Application.builder().token(TOKEN).concurrent_updates(True).build()
 app.add_handler(CommandHandler("start",start));app.add_handler(CommandHandler("approve_vendor",approve_cmd))
 app.add_handler(CallbackQueryHandler(cb));app.add_handler(MessageHandler((filters.TEXT|filters.PHOTO|filters.VIDEO)&~filters.COMMAND,msg));app.add_error_handler(err)
 print("BOT STARTED",flush=True);app.run_polling(drop_pending_updates=True)
if __name__=="__main__":main()
