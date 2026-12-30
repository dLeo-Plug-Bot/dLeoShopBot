import os,re,math,uuid,time,asyncio,threading,requests,psycopg,hashlib,hmac,json,html,secrets
from flask import Flask,request,redirect,make_response
from telegram import InlineKeyboardButton as B,InlineKeyboardMarkup as M
from telegram.ext import Application,CommandHandler,CallbackQueryHandler,MessageHandler,filters
from datetime import datetime,timezone,timedelta

def env(*n,d=""):
 for x in n:
  v=os.getenv(x,"").strip()
  if v:return v
 return d
TOKEN=env("BOT_TOKEN","TELEGRAM_BOT_TOKEN");DB=env("DATABASE_URL");PAY=env("PAYSTACK_SECRET_KEY","PAYSTACK_SECRET")
SUPER=env("SUPER_ADMIN_USERNAME","SUPER_ADMIN",d="hardesoy3").replace("@","").lower()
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
def conn():
 c=getattr(DBLOCAL,"c",None)
 if c is None or c.closed:
  c=psycopg.connect(DB,autocommit=True,connect_timeout=10);DBLOCAL.c=c
 return c
def q(sql,a=(),one=False):
 for i in range(2):
  try:
   with conn().cursor() as cur:
    cur.execute(sql,a)
    if cur.description:
     r=cur.fetchall();return (r[0] if r else None) if one else r
   return None
  except Exception:
   try:DBLOCAL.c.close()
   except:pass
   DBLOCAL.c=None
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
 cols={"users":"username TEXT,balance BIGINT DEFAULT 0,spent BIGINT DEFAULT 0,ref_by BIGINT,ref_paid BOOLEAN DEFAULT FALSE,banned BOOLEAN DEFAULT FALSE,restricted BOOLEAN DEFAULT FALSE,restrict_until TEXT,email TEXT,password_hash TEXT",
 "settings":"value TEXT","number_prices":"country TEXT,platform TEXT,server TEXT,price BIGINT","payments":"user_id BIGINT,amount BIGINT,status TEXT,created_at TEXT",
 "transactions":"user_id BIGINT,amount BIGINT,type TEXT,note TEXT,created_at TEXT",
 "number_orders":"user_id BIGINT,number_title TEXT,phone TEXT,price BIGINT,status TEXT,external_id TEXT,code TEXT,created_at TEXT",
 "boost_orders":"user_id BIGINT,title TEXT,link TEXT,price BIGINT,qty BIGINT,status TEXT DEFAULT 'pending',external_id TEXT,created_at TEXT,refunded BOOLEAN DEFAULT FALSE",
 "log_products":"category TEXT,title TEXT,price BIGINT,vendor_id BIGINT,status TEXT DEFAULT 'active',description TEXT DEFAULT ''",
 "log_stock":"product_id INT,details TEXT,status TEXT DEFAULT 'available',buyer_id BIGINT,sold_price BIGINT,sold_at TEXT,source TEXT,api_product_id TEXT,api_title TEXT,api_category TEXT,api_cost DOUBLE PRECISION,api_response TEXT,external_id TEXT",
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
 q("INSERT INTO users(user_id,username,ref_by)VALUES(%s,%s,%s)ON CONFLICT(user_id)DO UPDATE SET username=EXCLUDED.username",(u.id,u.username,ref));UCACHE[u.id]=(u.username,time.time())
def bal(uid):
 q("INSERT INTO users(user_id)VALUES(%s)ON CONFLICT DO NOTHING",(uid,));return q("SELECT COALESCE(balance,0),COALESCE(spent,0)FROM users WHERE user_id=%s",(uid,),1)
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
 r=q("SELECT value FROM settings WHERE key=%s",(k,),1)
 try:return float(r[0]) if r else float(env(k))
 except:return {"FIVESIM_RATE":1600,"FIVESIM_PROFIT":1000,"GLOBERBOOST_RATE":1500,"GLOBERBOOST_PROFIT":1000,"SUJAN_PCT_DEFAULT":30,"SUJAN_RATE":1}.get(k,0)
def is_super(u):return bool(u and is_admin(u.id,u.username or ""))
is_admin=lambda uid,uname="":bool((uname and uid and int(uid)>0 and uname.lower()==SUPER)or q("SELECT user_id FROM admins WHERE user_id=%s",(uid,),1))
def role(u):
 if is_admin(u.id,u.username or ""):return "admin"
 k=f"role:{u.id}"
 if k in CACHE and time.time()-CACHE[k][0]<15:return CACHE[k][1]
 r=q("SELECT status,role FROM vendors WHERE user_id=%s",(u.id,),1);v="vendor"if r and r[0]=="approved"else"user";CACHE[k]=(time.time(),v);return v
def can(u):return role(u) in("admin","vendor")
def super_id():
  r=q("SELECT user_id FROM users WHERE lower(username)=%s AND user_id>0 ORDER BY user_id LIMIT 1",(SUPER,),1);return r[0] if r else None
def send(uid,text,kb=None):
 try:
  d={"chat_id":uid,"text":text}
  if kb:d["reply_markup"]=kb
  requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",json=d,timeout=15)
 except:pass
async def notify(ctx,text,kb=None):
 sid=super_id()
 if sid:
  try:await ctx.bot.send_message(sid,text,reply_markup=kb)
  except:pass
async def ans(qq,text=None,alert=False):
 try:await qq.answer(text,show_alert=alert)
 except:pass
def cached(k,f,ttl=300):
 if k in CACHE and time.time()-CACHE[k][0]<ttl:return CACHE[k][1]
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
def home_kb(u):
 kb=[[B("Buy Logs🪵",callback_data="logs:0")],[B("Buy Numbers 📞",callback_data="numbers:0")],[B("Boost Accounts 🚀",callback_data="boost")],
 [B("Wallet💰",callback_data="wallet"),B("Profile 👤",callback_data="profile")],[B("Refer & Earn 🎁",callback_data="refer"),B("Support 🎧",callback_data="support")]]
 try:
  q("CREATE TABLE IF NOT EXISTS web_login(code TEXT PRIMARY KEY,user_id BIGINT,expires_at TEXT,used BOOLEAN DEFAULT FALSE)")
  code=secrets.token_urlsafe(24)
  q("INSERT INTO web_login(code,user_id,expires_at)VALUES(%s,%s,%s)",(hashlib.sha256(code.encode()).hexdigest(),u.id,(datetime.now(timezone.utc)+timedelta(minutes=10)).isoformat()))
  kb.append([B("🌐 Open Website",url=f"https://dleoplug.onrender.com/login?code={code}")])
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
 return[(f"server {i+1}",math.ceil(c*setting("FIVESIM_RATE")+setting("FIVESIM_PROFIT")))for i,(c,op)in enumerate(picks)],[op for c,op in picks]
def globe(action,**kw):
 r=requests.post(GLOBE,data={"key":GLOBEK,"action":action,**kw},timeout=20);print("GLOBE",action,r.status_code,r.text[:150],flush=True);return r.json()
def services():
 def f():
  d=globe("services");return[{"id":str(s.get("service",s.get("id"))),"name":str(s.get("name","")),"cat":str(s.get("category","")),"rate":float(s.get("rate",0)),"min":int(s.get("min",10)),"max":int(s.get("max",100000))}for s in d]if isinstance(d,list)else[]
 return cached("services",f,1800)
def plat_of(s):
 t=(s["name"]+" "+s["cat"]).lower()
 for p in PLAT[:-1]:
  if p.lower()in t:return p
 return"Other"
def bprice(rate,qty):return max(50,math.ceil(rate/1000*qty*setting("GLOBERBOOST_RATE")+setting("GLOBERBOOST_PROFIT")/1000*qty)) 
# ================= SUJAN LOGS API (auto resell) =================
SUJ=env("SUJAN_API_URL",d="https://api.sujanlogsmarketplace.com/reseller/v1").rstrip("/");SUJK=env("SUJAN_API_KEY")
SUJH={"Authorization":f"Bearer {SUJK}","Accept":"application/json","Content-Type":"application/json"}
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
  for o in(d,d.get("data")if isinstance(d,dict)else None):
   if isinstance(o,dict):
    v=_num(_pick(o,"balance","wallet_balance","available_balance","availableBalance","amount"))
   else:v=_num(o)
   if v is not None:return v
  print("SUJAN BAL unreadable",c,str(d)[:300],flush=True);return None
 return cached("suj_bal",f,60)
def suj_products():
 def f():
  if not SUJK:return[]
  c,d=suj_raw("/products")
  if c!=200:print("SUJAN PRODUCTS",c,str(d)[:300],flush=True);return CACHE.get("suj_last",(0,[]))[1]
  out=[]
  for p in _list(d):
   if not isinstance(p,dict):continue
   pid=_pick(p,"id","product_id","productId");cost=_num(_pick(p,"price","reseller_price","selling_price","unit_price","amount","cost"))
   if pid is None or cost is None:continue
   cat=_pick(p,"category_name","category","platform","parent_category","type")
   if isinstance(cat,dict):cat=_pick(cat,"name","title")
   st=_pick(p,"stock","stock_count","available_stock","available","quantity","qty","in_stock","count")
   if isinstance(st,bool):st=1 if st else 0
   elif isinstance(st,(list,dict)):st=len(st)
   else:
    st=_num(st);st=None if st is None else int(st)
   if str(_pick(p,"status")or"").lower()in("inactive","disabled","out_of_stock","unavailable"):st=0
   title=_pick(p,"name","title","product_name")or f"Product {pid}";desc=_pick(p,"description","details","info")or""
   out.append({"id":str(pid),"cat":str(cat or"Other").strip()or"Other","title":str(title),"cost":cost,"stock":st,"desc":str(desc)})
  CACHE["suj_last"]=(time.time(),out);return out
 return cached("suj_products",f,120)
def suj_pcts():
 def f():
  o={}
  for k,v in(q("SELECT key,value FROM settings WHERE key LIKE %s",("SUJAN_PCT:%",))or[]):
   n=_num(v)
   if n is not None:o[k[10:]]=n
  return o
 return cached("suj_pcts",f,60)
def suj_low(b):
 if"sujan"in LOW:return
 LOW.add("sujan");sid=super_id()
 if sid:send(sid,f"⚠️ Low Sujan Logs balance: ₦{b:,.2f}\nSome API logs now show Out of stock. Fund your Sujan wallet.")
def suj_list():
 ps=suj_products()
 if not ps:return[]
 rate=setting("SUJAN_RATE")or 1;dp=setting("SUJAN_PCT_DEFAULT");pc=suj_pcts();b=suj_balance();out=[]
 for p in ps:
  x=dict(p);pct=pc.get(p["cat"].lower(),dp);x["pct"]=pct
  x["price"]=int(math.ceil(p["cost"]*rate*(1+pct/100)/10)*10)
  if b is not None and b<p["cost"]and x["stock"]!=0:x["stock"]=0;suj_low(b)
  out.append(x)
 return out
def suj_get(pid):return next((p for p in suj_list()if p["id"]==str(pid)),None)
def sstock(p):return"Available"if p["stock"]is None else str(p["stock"])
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
def suj_buy(uid,pid,uname=""):
 """Buy one API log. Returns (ok,message,details,product,order_id)."""
 if not SUJK:return False,"❌ Log not available.",None,None,None
 key=f"suj:{uid}"
 if key in LOCKS:return False,"⏳ Please wait, your last order is still processing.",None,None,None
 LOCKS.add(key)
 try:
  CACHE.pop("suj_bal",None);p=suj_get(pid)
  if not p:return False,"❌ Log not available.",None,None,None
  if p["stock"]==0:return False,"❌ Out of stock.",None,p,None
  price=p["price"]
  if not debit(uid,price,"Log "+p["title"]):return False,"❌ Insufficient balance.",None,p,None
  oid=q("INSERT INTO log_stock(product_id,details,status,buyer_id,sold_price,sold_at,source,api_product_id,api_title,api_category,api_cost)VALUES(NULL,'','processing',%s,%s,to_char(NOW(),'YYYY-MM-DD HH24:MI:SS'),'sujan',%s,%s,%s,%s)RETURNING id",(uid,price,p["id"],p["title"],p["cat"],p["cost"]),1)[0]
  sid=super_id()
  try:
   r=requests.post(f"{SUJ}/orders",headers=SUJH,json={"product_id":int(p["id"])if p["id"].isdigit()else p["id"],"quantity":1},timeout=60)
   try:d=r.json()
   except:d={"raw":r.text[:3000]}
  except Exception as e:
   q("UPDATE log_stock SET status='api_check',api_response=%s WHERE id=%s",(repr(e),oid))
   if sid:send(sid,f"⚠️ SUJAN ORDER NOT CONFIRMED\nOrder ID: {oid}\n{p['cat']} | {p['title']}\nBuyer: @{uname} ({uid}) paid ₦{price:,}\nThe API did not answer. Check your Sujan order history, then deliver the log or refund the buyer.")
   return False,f"⏳ Your order is being confirmed. If it fails, admin will refund you. Order ID: {oid}",None,p,oid
  raw=json.dumps(d,ensure_ascii=False)[:20000];CACHE.pop("suj_products",None);CACHE.pop("suj_bal",None)
  m=str(_pick(d,"message","error","error_code")or"")if isinstance(d,dict)else""
  bad=r.status_code>=400 or(isinstance(d,dict)and(d.get("success")is False or d.get("status")is False or str(d.get("status","")).lower()in("error","failed","fail")))
  det=""if bad else suj_extract(d)
  if bad:
   q("UPDATE log_stock SET status='api_failed',api_response=%s WHERE id=%s",(raw,oid));refund(uid,price,"Refund: log order failed")
   low=any(w in m.lower()for w in("balance","insufficient","fund"))
   if sid:send(sid,f"❌ SUJAN ORDER FAILED (buyer refunded)\nOrder ID: {oid}\n{p['cat']} | {p['title']}\nHTTP {r.status_code}: {m[:300]}")
   if low:LOW.discard("sujan");suj_low(suj_balance()or 0)
   return False,f"❌ {'Out of stock right now' if low or 'stock' in m.lower() else 'Order failed'}. ₦{price:,} refunded to your wallet.",None,p,oid
  if not det:det="Order placed ✅\n"+json.dumps(d.get("data",d)if isinstance(d,dict)else d,ensure_ascii=False,indent=1)[:3500]
  dd=d.get("data")if isinstance(d,dict)and isinstance(d.get("data"),dict)else{}
  ext=_pick(dd,"order_id","id","reference")or _pick(d,"order_id","reference")
  q("UPDATE log_stock SET status='sold',details=%s,api_response=%s,external_id=%s WHERE id=%s",(det,raw,str(ext or""),oid))
  if sid:send(sid,f"🔌 API LOG SALE\nOrder ID: {oid}\n{p['cat']} | {p['title']}\nBuyer: @{uname} ({uid})\nSold: ₦{price:,} • Cost: ₦{p['cost']*(setting('SUJAN_RATE')or 1):,.0f}\nProfit: ₦{price-p['cost']*(setting('SUJAN_RATE')or 1):,.0f}")
  return True,"✅ Log Purchased",det,p,oid
 finally:LOCKS.discard(key)
def catcb(c):
 s="logcat:"+str(c)
 return s if len(s.encode())<=64 else"logch:"+hashlib.md5(str(c).lower().encode()).hexdigest()[:12]
def suj_test_print():
 time.sleep(5)
 if not SUJK:print("SUJAN TEST: SUJAN_API_KEY not set",flush=True);return
 for path in("/balance","/products"):
  c,d=suj_raw(path);print(f"SUJAN TEST {path} HTTP {c}:",json.dumps(d,ensure_ascii=False)[:3000]if not isinstance(d,str)else d[:3000],flush=True)
async def poll_num(ctx,oid,chat=None,mid=None):
 codes=[];last=0
 for _ in range(120):
  await asyncio.sleep(10);r=q("SELECT user_id,number_title,phone,price,status,external_id,created_at FROM number_orders WHERE id=%s",(oid,),1)
  if not r or r[4]in("cancelled","completed","expired"):return
  try:
   d=await asyncio.to_thread(lambda:requests.get(f"{SIM}/user/check/{r[5]}",headers=SH,timeout=15).json())
   for sms in d.get("sms")or[]:
    code=str(sms.get("code")or sms.get("text")or"").strip()
    if code and code not in codes:
     codes.append(code);q("UPDATE number_orders SET code=%s WHERE id=%s",(", ".join(codes),oid))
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
  q("UPDATE number_orders SET status='completed',code=%s WHERE id=%s",(", ".join(codes),oid))
  await ctx.bot.send_message(r[0],f"✅ Order Completed\n\nOrder ID: {r[5]}\n{r[1]}\nNumber: {r[2]}\nCode(s): {', '.join(codes)}\nStatus: completed\n⏳ Time Left: 00:00",reply_markup=M(nav("wallet")))
 else:
  credit(r[0],r[3],"Number refund");q("UPDATE number_orders SET status='expired'WHERE id=%s",(oid,))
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
    try:
        r = q("SELECT user_id,amount,status FROM payments WHERE ref=%s", (ref,), 1)
        if not r or r[2] == "cancelled":
            return False
        if r[2] == "success":
            return True
        d = requests.get(f"https://api.paystack.co/transaction/verify/{ref}", headers={"Authorization": f"Bearer {PAY}"}, timeout=15).json()
        if d.get("status") and d["data"]["status"] == "success":
            amt = d["data"]["amount"] // 100
            first = not q("SELECT 1 FROM payments WHERE user_id=%s AND status='success'", (r[0],), 1)
            done = q("UPDATE payments SET status='success',amount=%s WHERE ref=%s AND status='pending' RETURNING user_id", (amt, ref), 1)
            if not done:
                return True
            credit(r[0], amt, "Paystack funding")
            send(r[0], f"✅ Payment confirmed. ₦{amt:,} added. Balance: ₦{bal(r[0])[0]:,}")
            if first:
                u = q("SELECT ref_by,ref_paid FROM users WHERE user_id=%s", (r[0],), 1)
                if u and u[0] and not u[1]:
                    credit(u[0], 100, "Referral")
                    q("UPDATE users SET ref_paid=TRUE WHERE user_id=%s", (r[0],))
                    send(u[0], "🎁 ₦100 referral bonus credited.")
            return True
    except Exception as e:
        print("PAY", repr(e), flush=True)
    return False
def payout_loop():
 while 1:
  time.sleep(60)
  try:
   sid=super_id()
   if not sid:continue
   for pid,owner,role,details,sale,pct,amt in q("SELECT id,owner_id,role,order_details,sale_price,percent,amount FROM payouts WHERE status='countdown'AND due_at<=%s",(now(),)):
    if q("SELECT 1 FROM admins WHERE user_id=%s",(owner,),1):
     q("UPDATE payouts SET status='awaiting_bank'WHERE id=%s",(pid,));send(owner,f"⏰ 24hrs Finished\nPayout ID: {pid}\n{details}\nSale: ₦{sale:,}\nYour earning ({pct}%): ₦{amt:,}\nMaintenance: ₦{sale-amt:,}\nSend bank details:\nBank Name | Account Number | Account Name")
    else:
     v=q("SELECT full_name,whatsapp_number,calling_number,bank_name,account_number,account_name,username FROM vendors WHERE user_id=%s",(owner,),1)
     bank=f"Name: {v[0]}\nWhatsApp: {v[1]}\nCalling: {v[2]}\nBank: {v[3]}\nAccount Number: {v[4]}\nAccount Name: {v[5]}\nUsername: @{v[6]}"if v else"No bank details saved"
     q("UPDATE payouts SET status='ready_to_pay',bank_details=%s WHERE id=%s",(bank,pid))
     send(sid,f"⏰ Vendor 24hrs Finished\nPayout ID: {pid}\n{details}\nSale: ₦{sale:,}\nVendor earning ({pct}%): ₦{amt:,}\n\n{bank}",{"inline_keyboard":[[{"text":"Mark as Paid ✅","callback_data":f"paid:{pid}"}]]})
     send(owner,f"⏰ 24hrs Finished\nPayout ID: {pid}\nYour earning: ₦{amt:,}\nBank details sent to admin.")
  except Exception as e:print("PAYOUT",repr(e),flush=True)
def low_loop():
 while 1:
  time.sleep(3600)
  try:
   sid=super_id()
   if not sid:continue
   r=requests.get(f"{SIM}/user/profile",headers=SH,timeout=15)
   if r.status_code==200:
    b=float(r.json().get("balance",0))
    if b<.5 and"sim"not in LOW:LOW.add("sim");send(sid,f"⚠️ Low 5sim balance: ${b:.2f}")
    elif b>=.5:LOW.discard("sim")
   d=globe("balance")
   if isinstance(d,dict):
    b=float(d.get("balance",0))
    if b<.5 and"globe"not in LOW:LOW.add("globe");send(sid,f"⚠️ Low GloberBoost balance: ${b:.2f}")
    elif b>=.5:LOW.discard("globe")
   CACHE.pop("suj_bal",None);sb=suj_balance();ps=suj_products()
   if sb is not None and ps:
    if sb>=min(p["cost"]for p in ps):LOW.discard("sujan")
    else:suj_low(sb)
  except Exception as e:print("LOW",repr(e),flush=True)
def add_coadmin(uid):
 row=q("SELECT username FROM users WHERE user_id=%s",(uid,),1);uname=row[0]if row else""
 q("INSERT INTO admins(user_id,username)VALUES(%s,%s)ON CONFLICT(user_id)DO UPDATE SET username=EXCLUDED.username",(uid,uname or ""))
 q("UPDATE vendors SET status='approved',role='vendor' WHERE user_id=%s",(uid,))
 q("INSERT INTO vendors(user_id,username,status,role,full_name,whatsapp_number,calling_number,bank_name,account_number,account_name) SELECT %s,%s,'approved','vendor','','','','','','' WHERE NOT EXISTS (SELECT 1 FROM vendors WHERE user_id=%s)",(uid,uname or "",uid))
 CACHE.pop(f"role:{uid}",None)
async def start(up,ctx):
 ctx.user_data.clear();u=up.effective_user;ref=int(ctx.args[0])if ctx.args and ctx.args[0].isdigit()and int(ctx.args[0])!=u.id else None;ensure(u,ref)
 if flags(u.id)[0]:await up.message.reply_text("🚫 You have been banned.");return
 await show_home(up.message,u)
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
async def admin_home(qq):
 await qq.edit_message_text("Admin Dashboard 👑",reply_markup=M([
 [B("Manage Users 👥",callback_data="m_users:0"),B("Manage Admins 🛡️",callback_data="m_admins:0")],
 [B("Manage Vendors 🏪",callback_data="m_vendors:0"),B("Pending Payouts 💸",callback_data="payouts:0")],
 [B("Bulk Price 📝",callback_data="a_bulk_price"),B("Bulk Balance 💰",callback_data="a_bulk_bal")],
 [B("Set Rates 💲",callback_data="a_rates"),B("Stats 📊",callback_data="a_stats")],
 [B("Sales History 🧾",callback_data="a_sales"),B("Manage Categories 🗂️",callback_data="a_cats")],
 [B("My Logs 📋",callback_data="vendor"),B("Broadcast 📢",callback_data="a_broadcast")]]+nav(None)))
async def manage_list(qq,ctx,kind,page):
 if kind=="users":rows=q("SELECT user_id,username,balance FROM users ORDER BY user_id DESC");items=[(r[0],f"@{r[1]} ({r[0]}) ₦{r[2]or 0:,}")for r in rows];title,detail="👥 Manage Users","m_user"
 elif kind=="admins":rows=q("SELECT user_id,username FROM admins ORDER BY user_id DESC");items=[(r[0],f"@{r[1]} ({r[0]})")for r in rows];title,detail="🛡️ Manage Admins","m_admin"
 else:rows=q("SELECT user_id,username,status FROM vendors WHERE COALESCE(role,'vendor')='vendor'ORDER BY user_id DESC");items=[(r[0],f"@{r[1]} ({r[0]}) {r[2]}")for r in rows];title,detail="🏪 Manage Vendors","m_vendor"
 search=ctx.user_data.get(kind+"_search","")
 if search:items=[x for x in items if search.lower()in x[1].lower()]
 per=10;total=max(1,math.ceil(len(items)/per));page=max(0,min(page,total-1))
 kb=[[B(t[:45],callback_data=f"{detail}:{uid}")]for uid,t in items[page*per:(page+1)*per]]
 if kind=="admins":kb.append([B("Add Co-Admin ➕",callback_data="m_add_admin")])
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
 await ans(qq);ensure(u)
 if d in("home","admin","vendor","wallet","boost")or d.startswith(("logs:","numbers:","m_users:","m_admins:","m_vendors:")):ctx.user_data.pop("await",None)
 if d=="home":await show_home(qq,u)
 elif d=="profile":b,s=bal(u.id);await qq.edit_message_text(f"Profile 👤\n\nUSER ID: {u.id}\nUsername: @{u.username}\nTOTAL SPENT: ₦{s:,}\nTOTAL BALANCE: ₦{b:,}",reply_markup=M(nav(None)))
 elif d=="refer":c=q("SELECT COUNT(*)FROM users WHERE ref_by=%s",(u.id,),1)[0];await qq.edit_message_text(f"Refer & Earn 🎁\n\nhttps://t.me/dLeoShopBot?start={u.id}\n\nReferrals: {c}\nEarn ₦100 when referral first funds.",reply_markup=M(nav(None)))
 elif d.startswith("paid:"):
  if not is_super(u):await qq.message.reply_text("Only super admin");return
  pid=int(d.split(":")[1]);r=q("SELECT owner_id,amount,status FROM payouts WHERE id=%s",(pid,),1)
  if not r or r[2]=="paid":await qq.message.reply_text("Already paid");return
  q("UPDATE payouts SET status='paid'WHERE id=%s",(pid,));await qq.edit_message_text(f"✅ Payout Paid\nPayout ID: {pid}\nAmount: ₦{r[1]:,}");send(r[0],f"✅ Payment Done\nPayout ID: {pid}\nAmount: ₦{r[1]:,}")
 elif d.startswith("payouts:"):
    if not is_super(u):
        await qq.message.reply_text("Only super admin")
        return
    page = int(d.split(":")[1])
    rows = q("SELECT id,owner_id,role,sale_price,percent,amount,status,due_at FROM payouts WHERE status!='paid'ORDER BY id DESC")
    per = 8
    total = max(1, math.ceil(len(rows) / per))
    page = max(0, min(page, total - 1))
    chunk = rows[page * per:(page + 1) * per]
    lines = [f"Payout ID: {a}\nOwner: {o} ({r})\nSale: ₦{s:,} Earning ({p}%): ₦{amt:,}\nStatus: {st}\nDue: {due}" for a, o, r, s, p, amt, st, due in chunk]
    kb = [[B(f"Mark Payout {a} Paid ✅", callback_data=f"paid:{a}")] for a, *_ in chunk if _[-2] == "ready_to_pay"]
    kb += nav("admin", page, total, "payouts")
    await qq.edit_message_text("Pending Payouts 💸\n\n" + "\n\n".join(lines or ["No pending payout."]), reply_markup=M(kb))
 elif d=="wallet":b,s=bal(u.id);await qq.edit_message_text(f"Wallet💰\n\nUSER ID: {u.id}\nTOTAL SPENT: ₦{s:,}\nTOTAL BALANCE: ₦{b:,}",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")],[B("My Numbers 📞",callback_data="my_numbers"),B("My Boost 🚀",callback_data="my_boosts")],[B("My Logs 🪵",callback_data="my_logs:0"),B("Funding History 💰",callback_data="funding_history:0")]]+nav(None)))
 elif d.startswith("my_logs:"):
  page=int(d.split(":")[1]);rows=q("SELECT s.id,COALESCE(p.category,s.api_category),COALESCE(p.title,s.api_title),COALESCE(s.sold_price,p.price),s.sold_at,s.details FROM log_stock s LEFT JOIN log_products p ON p.id=s.product_id WHERE s.buyer_id=%s AND s.status='sold' ORDER BY s.id DESC",(u.id,))
  per=5;total=max(1,math.ceil(len(rows)/per));page=max(0,min(page,total-1));chunk=rows[page*per:(page+1)*per]
  txt="🪵 Logs History\n\n"+("\n\n".join([f"Order ID: {sid}\n{c or '-'} | {ti or 'Deleted log'}\nPrice: ₦{pr or 0:,}\nDate: {(at or 'Not recorded')[:16].replace('T',' ')}\nDetails: {det}"for sid,c,ti,pr,at,det in chunk])or"No logs purchased yet.")
  await qq.edit_message_text(txt,reply_markup=M(nav("wallet",page,total,"my_logs")))
 elif d.startswith("viewlog:"):
  sid=int(d.split(":")[1]);r=q("SELECT COALESCE(p.category,s.api_category),COALESCE(p.title,s.api_title),COALESCE(s.sold_price,p.price),s.sold_at,s.details FROM log_stock s LEFT JOIN log_products p ON p.id=s.product_id WHERE s.id=%s AND s.buyer_id=%s AND s.status='sold'",(sid,u.id),1)
  if not r:await qq.edit_message_text("❌ Log not found.",reply_markup=M(nav("my_logs:0")));return
  await qq.edit_message_text(f"🪵 Log Purchased\n\nOrder ID: {sid}\n{r[0] or '-'} | {r[1] or 'Deleted log'}\nPrice: ₦{r[2] or 0:,}\nDate: {(r[3] or 'Not recorded')[:16].replace('T',' ')}\n\nDetails:\n{r[4]}",reply_markup=M(nav("my_logs:0")))
 elif d.startswith("funding_history:"):
  page=int(d.split(":")[1]);rows=q("SELECT ref,amount,status,created_at FROM payments WHERE user_id=%s ORDER BY created_at DESC NULLS LAST,ref DESC",(u.id,))
  per=5;total=max(1,math.ceil(len(rows)/per));page=max(0,min(page,total-1));chunk=rows[page*per:(page+1)*per]
  txt="💰 Funding History\n\n"+("\n\n".join([f"Amount: ₦{a or 0:,}\nStatus: {s}\nRef: {ref}\nDate: {(at or 'Not recorded')[:16].replace('T',' ')}"for ref,a,s,at in chunk])or"No funding yet.")
  await qq.edit_message_text(txt,reply_markup=M(nav("wallet",page,total,"funding_history")))
 elif d=="add_funds":ctx.user_data["await"]="fund";await qq.edit_message_text("💰 Send amount to fund. Minimum ₦100.",reply_markup=M(nav("wallet")))
 elif d.startswith("checkpay:"):
  if await asyncio.to_thread(verify,d.split(":",1)[1]):await qq.edit_message_text(f"✅ Payment confirmed.\nBalance: ₦{bal(u.id)[0]:,}",reply_markup=M(nav("wallet")))
  else:await qq.edit_message_text("⏳ Payment not confirmed yet.",reply_markup=M([[B("Check Payment ✅",callback_data=d)]]+nav("wallet")))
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
  LOCKS.add(key)
  try:
   await qq.edit_message_text("⏳ Buying number...",reply_markup=M(nav("numbers:0")))
   ops=ctx.user_data.get("ops")or[];op=ops[idx]if idx<len(ops)else"any"
   if not ops:
    allops=await asyncio.to_thread(prices,country,product);op=allops[min(idx,len(allops)-1)][1]if allops else"any"
   def buy():
    r=requests.get(f"{SIM}/user/buy/activation/{country}/{op}/{product}",headers=SH,timeout=20);print("BUY NUM",r.status_code,r.text[:200],flush=True);return r.status_code,(r.json()if r.text else{})
   code,res=await asyncio.to_thread(buy)
   if code!=200 or not res.get("phone"):await qq.edit_message_text("❌ Number unavailable. Try another server.",reply_markup=M(nav("numbers:0")));return
   sid=str(res["id"]);debit(u.id,price,f"{country} {product}");created=now()
   oid=q("INSERT INTO number_orders(user_id,number_title,phone,price,status,external_id,created_at)VALUES(%s,%s,%s,%s,'active',%s,%s)RETURNING id",(u.id,f"{label(country)} {label(product)}",res["phone"],price,sid,created),1)[0]
   await qq.edit_message_text(f"✅ Number Purchased\n\nOrder ID: {sid}\n{label(country)} {label(product)}\nNumber: {res['phone']}\nPrice: ₦{price:,}\nStatus: active\n⏳ Expires In: {left(created)}\nCode(s): waiting",reply_markup=M([[B("❌ Cancel Number",callback_data=f"cancel:{sid}")],[B("My Numbers 📞",callback_data="my_numbers")]]+nav("numbers:0")))
   asyncio.create_task(poll_num(ctx,oid,qq.message.chat.id,qq.message.message_id));await notify(ctx,f"📞 NUMBER SALE\nOrder ID: {sid}\n{country} {product} ₦{price:,} Buyer {u.id}")
  finally:LOCKS.discard(key)
 elif d.startswith("cancel:"):
  sid=d.split(":",1)[1];row=q("SELECT price,status,code FROM number_orders WHERE external_id=%s AND user_id=%s",(sid,u.id),1)
  if not row or row[1]!="active" or row[2]:await qq.edit_message_text("❌ This number can no longer be cancelled.",reply_markup=M(nav("numbers:0")));return
  r=await asyncio.to_thread(requests.get,f"{SIM}/user/cancel/{sid}",headers=SH,timeout=20)
  if r.status_code!=200:await qq.edit_message_text("❌ Could not cancel this number. Please try again shortly.",reply_markup=M([[B("❌ Cancel Number",callback_data=f"cancel:{sid}")]]+nav("numbers:0")));return
  q("UPDATE number_orders SET status='cancelled' WHERE external_id=%s AND user_id=%s AND status='active'",(sid,u.id));credit(u.id,row[0],"Refund cancelled number")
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
   await qq.edit_message_text("⏳ Placing boost order...")
   res=await asyncio.to_thread(globe,"add",service=s["id"],link=link,quantity=qty)
   if not isinstance(res,dict)or"order"not in res:await qq.edit_message_text(f"❌ Boost failed: {str(res)[:180]}",reply_markup=M(nav("boost")));return
   sid=str(res["order"]);debit(u.id,price,"Boost "+s["name"])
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
  await qq.edit_message_text(f"🪵 Log Details\n\nCategory: {x['cat']}\nTitle: {x['title']}\nPrice: ₦{x['price']:,}\nStock: {sstock(x)}\nYour balance: ₦{bal(u.id)[0]:,}\n\n{ds}⚡ Instant delivery • 🔐 Safe Checkout!",reply_markup=M([[B("Buy Now ✅",callback_data=f"sconfirm:{x['id']}")],[B("⬅️ Back",callback_data=catcb(x["cat"]))]]))
 elif d.startswith("sconfirm:"):
  await qq.edit_message_text("⏳ Processing your order...")
  ok,m,det,x,oid=await asyncio.to_thread(suj_buy,u.id,d.split(":",1)[1],u.username or"")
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
  await qq.edit_message_text(f"🪵 Log Details\n\nCategory: {r[0]}\nTitle: {r[1]}\nPrice: ₦{r[2]:,}\nStock left: {r[3]}\nYour balance: ₦{bal(u.id)[0]:,}\n\n⚡ Instant delivery • 🔐 Safe Checkout!",reply_markup=M([[B("Buy Now ✅",callback_data=f"confirmbuy:{pid}")],[B("⬅️ Back",callback_data=catcb(r[0]))]]))
 elif d.startswith("confirmbuy:"):
  pid=int(d.split(":")[1]);key=f"log:{u.id}:{pid}"
  if key in LOCKS:await qq.message.reply_text("Please wait");return
  LOCKS.add(key)
  try:
   r=q("SELECT p.category,p.title,p.price,p.vendor_id,COALESCE(p.status,'active'),COALESCE(cs.status,'active')FROM log_products p LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category WHERE p.id=%s",(pid,),1)
   if not r or not r[3]or r[4]!="active"or r[5]!="active":await qq.edit_message_text("❌ Log not available.",reply_markup=M(nav("logs:0")));return
   if bal(u.id)[0]<r[2]:await qq.edit_message_text("❌ Insufficient balance.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")]]+nav("logs:0")));return
   stock=q("UPDATE log_stock SET status='sold',buyer_id=%s,sold_at=to_char(NOW(),'YYYY-MM-DD HH24:MI:SS'),sold_price=(SELECT price FROM log_products WHERE id=%s) WHERE id=(SELECT id FROM log_stock WHERE product_id=%s AND status='available' AND details IS NOT NULL AND details<>'' AND details<>'None' ORDER BY id LIMIT 1) RETURNING id,details",(u.id,pid,pid),1)
   if not stock:await qq.edit_message_text("❌ Out of stock.",reply_markup=M(nav("logs:0")));return
   if not debit(u.id,r[2],"Log "+str(r[1])):
    q("UPDATE log_stock SET status='available',buyer_id=NULL WHERE id=%s",(stock[0],));await qq.edit_message_text("❌ Insufficient balance.",reply_markup=M(nav("logs:0")));return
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
  _,sid,pid=d.split(":");q("DELETE FROM log_stock WHERE id=%s AND product_id IN(SELECT id FROM log_products WHERE vendor_id=%s)",(int(sid),u.id));await qq.edit_message_text("✅ Backend removed.",reply_markup=M(nav(f"v_remb:{pid}:0")))
 elif d.startswith("v_togt:"):
  pid=int(d.split(":")[1]);r=q("SELECT COALESCE(status,'active')FROM log_products WHERE id=%s AND vendor_id=%s",(pid,u.id),1);ns="paused"if r and r[0]=="active"else"active"
  q("UPDATE log_products SET status=%s WHERE id=%s AND vendor_id=%s",(ns,pid,u.id));await qq.edit_message_text(f"✅ Title {ns}.",reply_markup=M(nav("v_my_logs:0")))
 elif d.startswith("v_delt:"):
  pid=int(d.split(":")[1]);q("DELETE FROM log_stock WHERE product_id=%s AND product_id IN(SELECT id FROM log_products WHERE vendor_id=%s)",(pid,u.id));q("DELETE FROM log_products WHERE id=%s AND vendor_id=%s",(pid,u.id));await qq.edit_message_text("🗑️ Title deleted. Only your own log.",reply_markup=M(nav("v_my_logs:0")))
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
  cat=ctx.user_data["cats"][int(d.split(":")[1])];q("DELETE FROM log_stock WHERE product_id IN(SELECT id FROM log_products WHERE vendor_id=%s AND category=%s)",(u.id,cat));q("DELETE FROM log_products WHERE vendor_id=%s AND category=%s",(u.id,cat));q("DELETE FROM category_status WHERE owner_id=%s AND category=%s",(u.id,cat));await qq.edit_message_text("🗑️ Your category deleted. Others not affected.",reply_markup=M(nav("v_categories:0")))
 elif d=="v_stats":
  t=q("SELECT COUNT(*),COALESCE(SUM(sale_price),0),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s",(u.id,),1);p=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status='paid'",(u.id,),1);pend=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status!='paid'",(u.id,),1)
  stock=q("SELECT COUNT(*)FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE p.vendor_id=%s AND s.status='available'",(u.id,),1)[0];titles=q("SELECT COUNT(*)FROM log_products WHERE vendor_id=%s",(u.id,),1)[0]
  await qq.edit_message_text(f"📊 My Stats\n\nSales: {t[0]}\nSale Amount: ₦{t[1]:,}\nEarnings: ₦{t[2]:,}\nPaid: {p[0]} (₦{p[1]:,})\nPending: {pend[0]} (₦{pend[1]:,})\nTitles: {titles}\nBackend: {stock}",reply_markup=M([[B("Sales History 🧾",callback_data="v_earnings")]]+nav("vendor")))
 elif d=="v_earnings":
  rows=q("SELECT id,order_details,sale_price,percent,amount,status,due_at,created_at FROM payouts WHERE owner_id=%s ORDER BY id DESC LIMIT 15",(u.id,))
  await qq.edit_message_text("🧾 My Sales History\n\n"+"\n\n".join([f"Payout ID: {a}\n{b}\nSale: ₦{c:,}\nEarning ({p}%): ₦{amt:,}\nStatus: {s}\nDate: {cr}\nDue: {due}"for a,b,c,p,amt,s,due,cr in rows]or["No sales yet."]),reply_markup=M(nav("vendor")))
 elif d=="support":ctx.user_data["await"]="support";await qq.edit_message_text("Support 🎧\nSend your message:",reply_markup=M(nav(None)))
 elif d=="admin":
  if not is_super(u):await qq.message.reply_text("Only super admin");return
  await admin_home(qq)
 elif d.startswith(("m_users:","m_admins:","m_vendors:")):
  if not is_super(u):await qq.message.reply_text("Only super admin");return
  await manage_list(qq,ctx,d.split(":")[0][2:],int(d.split(":")[1]))
 elif d in("search_user","search_admin","search_vendor"):ctx.user_data["await"]=d;await qq.edit_message_text("Search 🔍\nSend ID or username:",reply_markup=M(nav("admin")))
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
 elif d=="m_add_admin":ctx.user_data["await"]="m_add_admin";await qq.edit_message_text("🛡️ Send co-admin USER ID:",reply_markup=M(nav("m_admins:0")))
 elif d.startswith("m_admin:"):
  uid=int(d.split(":")[1]);r=q("SELECT username,full_name,whatsapp_number,calling_number FROM vendors WHERE user_id=%s",(uid,),1)
  await qq.edit_message_text(f"🛡️ Co-Admin\nUSER ID: {uid}\nUsername: @{r[0]}\nName: {r[1]}\nWhatsApp: {r[2]}\nCalling: {r[3]}",reply_markup=M([[B("Remove Co-Admin 🗑️",callback_data=f"m_admin_rm:{uid}")],[B("Ban/Unban 🚫",callback_data=f"m_ban:{uid}"),B("Restrict/Unrestrict 🚫",callback_data=f"m_restrict:{uid}")]]+nav("m_admins:0")))
 elif d.startswith("m_admin_rm:"):
  uid=int(d.split(":")[1])
  q("DELETE FROM admins WHERE user_id=%s",(uid,))
  q("UPDATE vendors SET role='vendor',status='approved'WHERE user_id=%s",(uid,))
  CACHE.pop(f"role:{uid}",None)
  send(uid,"🛡️ Removed as co-admin.")
  await qq.edit_message_text("✅ Co-admin removed.",reply_markup=M(nav("m_admins:0")))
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
 elif d=="a_rates":ctx.user_data["await"]="a_rates";await qq.edit_message_text(f"💲 Set Rates:\nFIVESIM_RATE {setting('FIVESIM_RATE'):g}\nFIVESIM_PROFIT {setting('FIVESIM_PROFIT'):g}\nGLOBERBOOST_RATE {setting('GLOBERBOOST_RATE'):g}\nGLOBERBOOST_PROFIT {setting('GLOBERBOOST_PROFIT'):g}",reply_markup=M(nav("admin")))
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
async def coadmin_cmd(up,ctx):
 if is_super(up.effective_user)and ctx.args and ctx.args[0].isdigit():
  uid=int(ctx.args[0])
  try:add_coadmin(uid);await ctx.bot.send_message(uid,"✅ You are now co-admin, 90% after 24hrs.");await up.message.reply_text("✅ Co-admin added.")
  except Exception as e:print("COADMIN",repr(e),flush=True);await up.message.reply_text(f"❌ Co-admin failed: {e}")
async def msg(up,ctx):
 u=up.effective_user;ensure(u);text=(up.message.text or up.message.caption or "").strip()
 if flags(u.id)[0]and not is_super(u):await up.message.reply_text("🚫 Banned.");return
 if text.lower()in("hi","hello","hey","cancel","/cancel"):ctx.user_data.pop("await",None)
 if is_super(u)and up.message.reply_to_message:
  r=q("SELECT user_id FROM support_map WHERE admin_msg_id=%s",(up.message.reply_to_message.message_id,),1)
  if r:await ctx.bot.send_message(r[0],f"Support 🎧 Reply\n\n{text}");await up.message.reply_text("✅ Reply sent.");return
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
 if aw in("search_user","search_admin","search_vendor"):
  kind=aw.split("_")[1]+"s";ctx.user_data[kind+"_search"]=text;await up.message.reply_text("Search 🔍 ready:",reply_markup=M([[B("Open Result",callback_data=f"m_{kind}:0")]]+nav("admin")));return
 if aw=="m_rcustom"and is_super(u):
  uid=ctx.user_data.pop("target",None);mm=re.fullmatch(r"(\d+)\s*([hdm])",text.lower())
  if not mm:await up.message.reply_text("❌ Send like 30m, 12h or 2d.",reply_markup=M(nav("admin")));return
  hrs=int(mm.group(1))*{"m":1/60,"h":1,"d":24}[mm.group(2)];until=(datetime.now(timezone.utc)+timedelta(hours=hrs)).isoformat();q("UPDATE users SET restricted=TRUE,restrict_until=%s WHERE user_id=%s",(until,uid));CACHE.pop(f"flags:{uid}",None);send(uid,f"🚫 Restricted for {text.lower()}.");await up.message.reply_text(f"✅ Restricted for {text.lower()}.",reply_markup=M(nav("admin")));return
 if aw in("m_bal","m_balneg")and is_super(u):
  uid=ctx.user_data.pop("target",None);amt=int(re.sub(r"[^0-9]","",text)or 0);amt=-amt if aw=="m_balneg"else amt;credit(uid,amt,"Admin balance");send(uid,f"Wallet💰 Admin updated balance by ₦{amt:,}. New: ₦{bal(uid)[0]:,}");await up.message.reply_text("✅ Balance updated.",reply_markup=M(nav(f"m_user:{uid}")));return
 if aw=="m_add_admin"and is_super(u):
  if text.isdigit():
   uid=int(text)
   try:add_coadmin(uid);send(uid,"✅ You are now co-admin, 90% after 24hrs.");await up.message.reply_text("✅ Co-admin added.",reply_markup=M(nav("m_admins:0")))
   except Exception as e:print("COADMIN",repr(e),flush=True);await up.message.reply_text(f"❌ Co-admin failed: {e}",reply_markup=M(nav("admin")))
  else:await up.message.reply_text("❌ USER ID only. Waiting cancelled.",reply_markup=M(nav("admin")))
  return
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
  ref="DLEO"+uuid.uuid4().hex[:16];q("INSERT INTO payments(ref,user_id,amount,status)VALUES(%s,%s,%s,'pending')",(ref,u.id,amt))
  r=await asyncio.to_thread(requests.post,"https://api.paystack.co/charge",headers={"Authorization":f"Bearer {PAY}"},json={"email":f"user{u.id}@dleoshop.com","amount":amt*100,"reference":ref,"bank_transfer":{"account_expires_at":None}},timeout=20);res=r.json();d=res.get("data") or {}
  print("PAYSTACK:",res)
  if res.get("status") and d.get("account_number"):await up.message.reply_text(f"🏦 *Fund ₦{amt:,}*\n\nBank: *{(d.get('bank') or {}).get('name') or d.get('bank_name') or 'Paystack'}*\nAccount Number: `{d['account_number']}`\nAccount Name: *{d.get('account_name','')}*\nAmount: *₦{amt:,}*\n\n⚠️ Transfer exact amount only. This account go expire soon.",parse_mode="Markdown",reply_markup=M([[B("✅ Check Payment",callback_data=f"checkpay:{ref}")]]))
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
  sid=super_id()
  if sid:
   sent=await ctx.bot.send_message(sid,f"Support 🎧\n@{u.username} ({u.id})\nBalance: ₦{bal(u.id)[0]:,}\n\n{text}\nSwipe-reply to reply.")
   q("INSERT INTO support_map(admin_msg_id,user_id)VALUES(%s,%s)ON CONFLICT(admin_msg_id)DO UPDATE SET user_id=EXCLUDED.user_id",(sent.message_id,u.id))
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
   m=re.match(r"(FIVESIM_RATE|FIVESIM_PROFIT|GLOBERBOOST_RATE|GLOBERBOOST_PROFIT)\s*[:=]?\s*([0-9.]+)",line.strip().upper())
   if m:q("INSERT INTO settings(key,value)VALUES(%s,%s)ON CONFLICT(key)DO UPDATE SET value=EXCLUDED.value",(m.group(1),m.group(2)));done+=1
  CACHE.clear();await up.message.reply_text(f"✅ {done} rates saved.",reply_markup=M(nav("admin")));return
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
def web_sig(uid):return hmac.new(TOKEN.encode(),str(uid).encode(),hashlib.sha256).hexdigest()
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
 if not r:return"Login code don expire. Go bot click Open Website again.",401
 q("UPDATE web_login SET used=TRUE WHERE code=%s",(h,))
 resp=make_response(redirect("/"));resp.set_cookie("dleo_uid",f"{r[0]}.{web_sig(r[0])}",max_age=2592000,httponly=True,secure=True,samesite="Lax");return resp
def esc(x):return html.escape(str(x or ""))
def page(uid,title,active,body):
 b,s=bal(uid)
 nav="".join(f"<a class='{'on'if active==k else''}' href='{u}'><span>{i}</span>{t}</a>"for k,u,i,t in[("home","/","🏠","Home"),("numbers","/numbers","📱","Numbers"),("boost","/boost","🚀","Boost"),("wallet","/wallet","💰","Wallet"),("profile","/profile","👤","Profile")])
 css="*{box-sizing:border-box}body{font-family:Inter,system-ui,sans-serif;background:#09090d;color:#fff;margin:0;padding:18px 16px 96px}a{color:inherit;text-decoration:none}.top{display:flex;justify-content:space-between;align-items:center;max-width:760px;margin:auto}.logo{font-size:21px;font-weight:900;letter-spacing:.5px}.logo b{color:#ffd54a}.bal{background:#17171f;border:1px solid #2a2a35;padding:9px 13px;border-radius:999px;font-weight:800;color:#ffd54a}.wrap{max-width:760px;margin:auto}h1{font-size:28px;margin:22px 0 6px}.sub{color:#a7a7b3;margin:0 0 18px}.hero{background:linear-gradient(135deg,#ffd54a,#ff9f1a);color:#171200;border-radius:22px;padding:20px;margin:16px 0}.hero small{font-weight:700;opacity:.75}.hero strong{display:block;font-size:34px;margin:4px 0}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.card{background:#14141b;border:1px solid #24242f;border-radius:18px;padding:16px}.card h3{margin:8px 0;font-size:16px;line-height:1.35}.muted{color:#a7a7b3;font-size:13px}.price{font-size:19px;font-weight:900;color:#ffd54a}.btn{display:block;width:100%;text-align:center;background:#ffd54a;color:#171200;border:0;padding:13px;border-radius:13px;font-weight:900;font-size:15px;cursor:pointer;margin-top:12px}.btn2{background:#22222c;color:#fff}.chip{display:inline-block;padding:9px 14px;margin:0 6px 8px 0;background:#17171f;border:1px solid #2a2a35;border-radius:999px;font-weight:700}.chip.on{background:#ffd54a;color:#171200;border-color:#ffd54a}input,select,textarea{width:100%;background:#14141b;color:#fff;border:1px solid #2a2a35;border-radius:14px;padding:14px;font-size:16px;margin:8px 0}label{font-weight:800;font-size:14px}.row{display:flex;justify-content:space-between;gap:12px;align-items:center}.list{display:block;background:#14141b;border:1px solid #24242f;border-radius:16px;padding:15px;margin:10px 0}.tag{font-size:11px;font-weight:900;letter-spacing:.6px;text-transform:uppercase;color:#ffd54a}.ok{color:#4ade80}.bad{color:#fb7185}pre{white-space:pre-wrap;word-break:break-word;background:#0f0f14;border:1px solid #2a2a35;padding:14px;border-radius:14px}.nav{position:fixed;left:12px;right:12px;bottom:12px;max-width:760px;margin:auto;background:rgba(20,20,27,.96);border:1px solid #2a2a35;border-radius:22px;display:flex;padding:8px;z-index:9}.nav a{flex:1;text-align:center;color:#a7a7b3;font-size:11px;font-weight:800;padding:7px 2px;border-radius:15px}.nav span{display:block;font-size:20px;line-height:1.1}.nav a.on{background:#ffd54a;color:#171200}@media(max-width:520px){.grid{grid-template-columns:1fr 1fr;gap:10px}.card{padding:13px}}"
 support=""if active=="support"else"<a href='/support' style='position:fixed;right:16px;bottom:96px;z-index:10;width:58px;height:58px;display:flex;align-items:center;justify-content:center;background:#ffd54a;color:#171200;border-radius:50%;font-size:26px;box-shadow:0 8px 24px rgba(0,0,0,.45)'>🎧</a>"
 return f"<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><link rel='manifest' href='/manifest.json'><link rel='apple-touch-icon' href='/static/icon.png.PNG'><meta name='mobile-web-app-capable' content='yes'><meta name='apple-mobile-web-app-capable' content='yes'><meta name='apple-mobile-web-app-title' content='dLeo Plug'><meta name='theme-color' content='#09090d'><title>{title} | DLEO PLUG</title><style>{css}</style></head><body><div class=top><a class=logo href='/'>DLEO <b>PLUG</b></a><a class=bal href='/wallet'>₦{b:,}</a></div><main class=wrap>{body}</main>{support}<nav class=nav>{nav}</nav></body></html>"
def pw_hash(p,salt=None):
 salt=salt or secrets.token_hex(16);return salt+"$"+hashlib.pbkdf2_hmac("sha256",p.encode(),bytes.fromhex(salt),200000).hex()
def set_login(uid):
 resp=make_response(redirect("/"));resp.set_cookie("dleo_uid",f"{uid}.{web_sig(uid)}",max_age=2592000,httponly=True,secure=True,samesite="Lax");return resp
def login_page(msg=""):
 inp="width:100%;box-sizing:border-box;background:#14141b;color:#fff;border:1px solid #2a2a35;border-radius:14px;padding:14px;font-size:16px;margin:8px 0";btn="display:block;width:100%;text-align:center;background:#ffd54a;color:#171200;border:0;padding:13px;border-radius:13px;font-weight:900;font-size:15px;cursor:pointer;margin-top:12px";card="background:#14141b;border:1px solid #24242f;border-radius:18px;padding:16px;margin:16px 0"
 return f"<meta name=viewport content='width=device-width,initial-scale=1'><body style='font-family:Inter,system-ui,sans-serif;background:#09090d;color:#fff;padding:24px 16px;max-width:520px;margin:auto'><h2>DLEO <span style='color:#ffd54a'>PLUG</span></h2>{('<div style='+chr(39)+card+chr(39)+'>'+esc(msg)+'</div>')if msg else''}<div id=login style='{card}'><form method=post action='/email-login'><label>Email</label><input style='{inp}' type=email name=email required autocomplete=email><label>Password</label><input style='{inp}' type=password name=password required autocomplete=current-password><button style='{btn}'>Log In</button></form><p style='text-align:center;color:#a7a7b3'>New here? <a href='#' onclick='showForm(\"register\");return false' style='color:#ffd54a;font-weight:800'>Create an Account</a></p></div><div id=register style='{card};display:none'><h3>Create Account</h3><form method=post action='/register'><label>Username</label><input style='{inp}' name=username required autocomplete=username><label>Email</label><input style='{inp}' type=email name=email required autocomplete=email><label>Password</label><input style='{inp}' type=password name=password required minlength=6 autocomplete=new-password><button style='{btn}'>Create Account</button></form><p style='text-align:center;color:#a7a7b3'>Already have an account? <a href='#' onclick='showForm(\"login\");return false' style='color:#ffd54a;font-weight:800'>Log In</a></p></div><a href='/guest' style='{btn};background:#22222c;color:#fff;text-decoration:none'>Continue as Guest</a><p style='color:#a7a7b3'>Already have a Telegram account? Log in through the bot once, then add your email and password from your Profile so both accounts stay linked.</p><script>function showForm(id){{document.getElementById('login').style.display=id=='login'?'block':'none';document.getElementById('register').style.display=id=='register'?'block':'none'}}</script></body>"
@web.route("/email-login",methods=["POST"])
def web_email_login():
 email=request.form.get("email","").strip().lower();p=request.form.get("password","");r=q("SELECT user_id,password_hash FROM users WHERE lower(email)=%s",(email,),1)
 if not r or not r[1] or not hmac.compare_digest(pw_hash(p,r[1].split("$")[0]),r[1]):return login_page("Incorrect email or password.")
 return set_login(r[0])
@web.route("/register",methods=["POST"])
def web_register():
 uname=request.form.get("username","").strip().replace("@","");email=request.form.get("email","").strip().lower();p=request.form.get("password","")
 if not uname or "@"not in email or len(p)<6:return login_page("Enter a username, a valid email, and a password of at least 6 characters.")
 if uname.lower()==SUPER or uname.lower().startswith("guest_") or q("SELECT 1 FROM users WHERE lower(username)=lower(%s)",(uname,),1):return login_page("That username is not available. Choose another one.")
 if q("SELECT 1 FROM users WHERE lower(email)=%s",(email,),1):return login_page("An account with this email already exists. Please log in.")
 uid=-secrets.randbelow(900000000)-100000000;q("INSERT INTO users(user_id,username,email,password_hash)VALUES(%s,%s,%s,%s)",(uid,uname,email,pw_hash(p)));return set_login(uid)
@web.route("/set-email",methods=["POST"])
def web_set_email():
 uid=web_uid()
 if not uid:return redirect("/")
 email=request.form.get("email","").strip().lower();p=request.form.get("password","")
 if "@"not in email or len(p)<6:return page(uid,"Profile","profile","<div class=card>Enter a valid email and a password of at least 6 characters.<a class=btn href='/profile'>Back to Profile</a></div>")
 if q("SELECT 1 FROM users WHERE lower(email)=%s AND user_id<>%s",(email,uid),1):return page(uid,"Profile","profile","<div class=card>That email is already used by another account.<a class=btn href='/profile'>Back to Profile</a></div>")
 q("UPDATE users SET email=%s,password_hash=%s WHERE user_id=%s",(email,pw_hash(p),uid));return page(uid,"Profile","profile","<div class=card>Email and password saved. You can now log in on the website without Telegram.<a class=btn href='/profile'>Back to Profile</a></div>")
@web.route("/")
def home_page():
 uid=web_uid()
 if not uid:return login_page()
 b,s=bal(uid);cat=request.args.get("cat","")
 rows=q("SELECT p.id,p.category,p.title,p.price,COUNT(s.id)FROM log_products p LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available'AND s.details IS NOT NULL AND s.details<>''AND s.details<>'None'WHERE COALESCE(p.status,'active')='active'AND COALESCE(cs.status,'active')='active'AND p.vendor_id IS NOT NULL GROUP BY p.id,p.category,p.title,p.price ORDER BY p.category,p.title")or[]
 items=[(f"/product/{r[0]}",r[1],r[2],r[3],r[4],r[4]>0)for r in rows]
 items+=[(f"/sproduct/{x['id']}",x["cat"],x["title"],x["price"],sstock(x),x["stock"]!=0)for x in suj_list()]
 cats=sorted(set(r[1]for r in items if r[1]),key=lambda c:str(c).lower());shown=[r for r in items if not cat or r[1]==cat]
 h=f"<section class=hero><small>Wallet Balance</small><strong>₦{b:,}</strong><span>Total spent ₦{s:,}</span><a class=btn style='background:#171200;color:#ffd54a' href='/wallet'>Add Funds</a></section><h1>Buy Logs</h1><p class=sub>Instant delivery. Real stock, updated live.</p><input id=q placeholder='Search logs...' oninput=\"document.querySelectorAll('.item').forEach(e=>e.style.display=e.innerText.toLowerCase().includes(this.value.toLowerCase())?'':'none')\"><div><a class='chip{' on'if not cat else''}' href='/'>All</a>"
 for c in cats:h+=f"<button class=chip data-cat='{esc(c)}' onclick='filterCat(this,this.dataset.cat)'>{esc(c)}</button>"
 h+="</div><div class=grid>"
 for link,c,t,pr,stk,ok in shown:
  btn=f"<a class=btn href='{link}'>View Details</a>"if ok else"<button class='btn btn2' disabled>Out of Stock</button>"
  h+=f"<article class='card item' data-cat='{esc(c)}'><span class=tag>{esc(c)}</span><h3>{esc(t)}</h3><div class=price>₦{pr:,}</div><div class=muted>Stock: {esc(stk if ok else 0)}</div>{btn}</article>"
 h+="</div>"if shown else"</div><div class=card>No logs available yet.</div>"
 h+="<script>function filterCat(btn,cat){document.querySelectorAll('.chip').forEach(e=>e.classList.remove('on'));btn.classList.add('on');document.querySelectorAll('.item').forEach(e=>e.style.display=!cat||e.dataset.cat==cat?'':'none')}</script>"
 return page(uid,"Home","home",h)
@web.route("/product/<int:pid>")
def product(pid):
  r=q("SELECT category,title,price,description FROM log_products WHERE id=%s AND status='active'",(pid,),1)
  if not r:return "❌ Product not found. <a href='/'>Back</a>"
  s=q("SELECT COUNT(*)FROM log_stock WHERE product_id=%s AND status='available'",(pid,),1)[0]
  d=esc(r[3]or"No description yet.").replace(chr(10),"<br>")
  b=f"<form method=post action='/buy/{pid}' onsubmit=\"return confirm('Buy for ₦{r[2]:,}?')\"><button class=btn>Buy Now</button></form>"if s else"<button class='btn btn2' disabled>Out of Stock</button>"
  return page(web_uid(),r[1],"home",f"<p><a href='/'>← Back to Shop</a></p><div class=card><span class=tag>{esc(r[0])}</span><h1>{esc(r[1])}</h1><div class=price>₦{r[2]:,}</div><p class=muted>Stock available: {s}</p><h3>Description</h3><p style='line-height:1.7'>{d}</p>{b}</div>")
@web.route("/sproduct/<pid>")
def web_sproduct(pid):
 uid=web_uid()
 if not uid:return login_page()
 x=suj_get(pid)
 if not x:return page(uid,"Not found","home","<div class=card>❌ Product not found.<a class=btn href='/'>Back to Shop</a></div>")
 d=esc(x["desc"]or"No description yet.").replace(chr(10),"<br>")
 b=f"<form method=post action='/sbuy/{esc(x['id'])}' onsubmit=\"this.querySelector('button').disabled=true;this.querySelector('button').innerText='Processing...';return confirm('Buy for ₦{x['price']:,}?')\"><button class=btn>Buy Now</button></form>"if x["stock"]!=0 else"<button class='btn btn2' disabled>Out of Stock</button>"
 return page(uid,x["title"],"home",f"<p><a href='/'>← Back to Shop</a></p><div class=card><span class=tag>{esc(x['cat'])}</span><h1>{esc(x['title'])}</h1><div class=price>₦{x['price']:,}</div><p class=muted>Stock available: {esc(sstock(x))}</p><h3>Description</h3><p style='line-height:1.7'>{d}</p>{b}</div>")
@web.route("/sbuy/<pid>",methods=["POST"])
def web_sbuy(pid):
 uid=web_uid()
 if not uid:return redirect("/")
 if flags(uid)[0]:return page(uid,"Blocked","home","<div class=card>🚫 Your account is banned.</div>")
 me=q("SELECT username FROM users WHERE user_id=%s",(uid,),1);uname=me[0]if me and me[0]else""
 ok,m,det,x,oid=suj_buy(uid,pid,uname)
 if not ok:return page(uid,"Order","home",f"<div class=card>{esc(m)}<a class=btn href='/wallet'>Wallet</a><a class='btn btn2' href='/'>Back to Shop</a></div>")
 return page(uid,"Log Purchased","home",f"<div style='position:fixed;inset:0;z-index:50;background:rgba(0,0,0,.78);display:flex;align-items:center;justify-content:center;padding:16px'><div class=card style='width:100%;max-width:520px;max-height:88vh;overflow:auto'><div class=tag>✅ Purchased • Order {oid}</div><h1 style='font-size:24px'>{esc(x['cat'])}</h1><p class=muted>{esc(x['title'])}</p><p class=price>₦{x['price']:,}</p><label>Backend Details</label><textarea id=backend readonly rows=8>{esc(det)}</textarea><button class=btn onclick=\"navigator.clipboard.writeText(document.getElementById('backend').value);this.textContent='Copied ✅'\">📋 Copy All</button><a class='btn btn2' href='/my-logs'>My Logs</a><a class='btn btn2' href='/'>Close</a></div></div>")
@web.route("/buy/<int:pid>",methods=["POST"])
def web_buy(pid):
 uid=web_uid()
 if not uid:return redirect("/")
 r=q("SELECT p.category,p.title,p.price,p.vendor_id,COALESCE(p.status,'active'),COALESCE(cs.status,'active')FROM log_products p LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category WHERE p.id=%s",(pid,),1)
 if not r or not r[3]or r[4]!="active"or r[5]!="active":return"❌ Log not available. <a href='/'>Back</a>"
 if bal(uid)[0]<r[2]:return"❌ Insufficient balance. <a href='/'>Back</a>"
 stock=q("UPDATE log_stock SET status='sold',buyer_id=%s,sold_at=to_char(NOW(),'YYYY-MM-DD HH24:MI:SS'),sold_price=(SELECT price FROM log_products WHERE id=%s) WHERE id=(SELECT id FROM log_stock WHERE product_id=%s AND status='available' AND details IS NOT NULL AND details<>'' AND details<>'None' ORDER BY id LIMIT 1) RETURNING id,details",(uid,pid,pid),1)
 if not stock:return"❌ Out of stock. <a href='/'>Back</a>"
 if not debit(uid,r[2],"Log "+str(r[1])):
  q("UPDATE log_stock SET status='available',buyer_id=NULL WHERE id=%s",(stock[0],));return"❌ Insufficient balance. <a href='/'>Back</a>"
 me=q("SELECT username FROM users WHERE user_id=%s",(uid,),1);uname=me[0]if me and me[0]else""
 owner=q("SELECT username FROM users WHERE user_id=%s",(r[3],),1)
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
 return page(uid,"Log Purchased","home",f"<div style='position:fixed;inset:0;z-index:50;background:rgba(0,0,0,.78);display:flex;align-items:center;justify-content:center;padding:16px'><div class=card style='width:100%;max-width:520px;max-height:88vh;overflow:auto'><div class=tag>✅ Purchased</div><h1 style='font-size:24px'>{html.escape(r[0])}</h1><p class=muted>{html.escape(r[1])}</p><p class=price>₦{r[2]:,}</p><label>Backend Details</label><textarea id=backend readonly rows=8>{html.escape(stock[1])}</textarea><button class=btn onclick=\"navigator.clipboard.writeText(document.getElementById('backend').value);this.textContent='Copied ✅'\">📋 Copy All</button><a class='btn btn2' href='/'>Close</a></div></div>")
def web_poll_num(oid):
 codes=[]
 for _ in range(120):
  time.sleep(10);r=q("SELECT user_id,number_title,phone,price,status,external_id,created_at,code FROM number_orders WHERE id=%s",(oid,),1)
  if not r or r[4]in("cancelled","completed","expired"):return
  try:
   d=requests.get(f"{SIM}/user/check/{r[5]}",headers=SH,timeout=15).json()
   for sms in d.get("sms")or[]:
    code=str(sms.get("code")or sms.get("text")or"").strip()
    if code and code not in codes:
     codes.append(code);q("UPDATE number_orders SET code=%s WHERE id=%s",(", ".join(codes),oid));send(r[0],f"✅ Code Received\n\n{r[1]}\nNumber: {r[2]}\nCode: {code}\n⏳ Time Left: {left(r[6])}")
   if str(d.get("status","")).upper()in("CANCELED","CANCELLED","TIMEOUT","BANNED","FINISHED"):break
  except Exception as e:print("WEB POLL NUM",repr(e),flush=True)
 r=q("SELECT user_id,number_title,phone,price,status,external_id,code FROM number_orders WHERE id=%s",(oid,),1)
 if not r or r[4]in("cancelled","completed","expired"):return
 codes=codes or([r[6]]if r[6]else[])
 try:requests.get(f"{SIM}/user/{'finish'if codes else'cancel'}/{r[5]}",headers=SH,timeout=15)
 except:pass
 if codes:q("UPDATE number_orders SET status='completed',code=%s WHERE id=%s",(", ".join(codes),oid))
 else:credit(r[0],r[3],"Number refund");q("UPDATE number_orders SET status='expired'WHERE id=%s",(oid,));send(r[0],f"❌ Number expired. ₦{r[3]:,} refunded.")
@web.route("/numbers")
def web_numbers():
 uid=web_uid()
 if not uid:return login_page()
 s=request.args.get("q","").strip().lower();cs=[c for c in countries()if not s or s in label(c).lower()or s in c]
 h=f"<h1>Buy Numbers</h1><p class=sub>Choose country. Real numbers, live prices.</p><form><input name=q value='{esc(s)}' placeholder='Search country...'></form><a class=list href='/my-numbers'><b>My Numbers</b><div class=muted>View codes and active orders</div></a><div class=grid>"
 for c in cs[:80]:h+=f"<a class=card href='/numbers/{esc(c)}'><span class=tag>Country</span><h3>{esc(label(c))}</h3><div class=muted>Tap to choose platform</div></a>"
 return page(uid,"Numbers","numbers",h+"</div>")
@web.route("/numbers/<country>")
def web_number_products(country):
 uid=web_uid()
 if not uid:return login_page()
 s=request.args.get("q","").strip().lower();ps=[p for p in products(country)if not s or s in label(p).lower()or s in p]
 h=f"<h1>{esc(label(country))}</h1><p class=sub>Choose platform.</p><form><input name=q value='{esc(s)}' placeholder='Search platform...'></form><div class=grid>"
 for p in ps[:80]:h+=f"<a class=card href='/numbers/{esc(country)}/{esc(p)}'><span class=tag>Platform</span><h3>{esc(label(p))}</h3><div class=muted>See live servers and prices</div></a>"
 return page(uid,"Numbers","numbers",h+"</div>")
@web.route("/numbers/<country>/<product>")
def web_number_opts(country,product):
 uid=web_uid()
 if not uid:return login_page()
 opts,ops=num_opts(country,product);h=f"<h1>{esc(label(country))} {esc(label(product))}</h1><p class=sub>Balance ₦{bal(uid)[0]:,}. Choose server.</p>"
 if not opts:h+="<div class=card>Not available right now. Try another country or platform.</div>"
 for i,(server,price)in enumerate(opts):
  h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(server)}</span><div class=price>₦{price:,}</div><form method=post action='/numbers/buy' onsubmit=\"return confirm('Buy this number for ₦{price:,}?')\"><input type=hidden name=country value='{esc(country)}'><input type=hidden name=product value='{esc(product)}'><input type=hidden name=idx value='{i}'><button class=btn>Buy Number</button></form></div>"
 return page(uid,"Numbers","numbers",h)
@web.route("/numbers/buy",methods=["POST"])
def web_number_buy():
 uid=web_uid()
 if not uid:return redirect("/")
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
 r=requests.get(f"{SIM}/user/buy/activation/{country}/{op}/{product}",headers=SH,timeout=20);res=r.json()if r.text else{}
 if r.status_code!=200 or not res.get("phone"):return page(uid,"Numbers","numbers","<div class=card>❌ Number unavailable. Try another server.<a class=btn href='/numbers'>Back to Numbers</a></div>")
 sid=str(res["id"])
 if not debit(uid,price,f"{country} {product}"):
  requests.get(f"{SIM}/user/cancel/{sid}",headers=SH,timeout=15);return page(uid,"Numbers","numbers","<div class=card>❌ Insufficient balance.</div>")
 created=now();oid=q("INSERT INTO number_orders(user_id,number_title,phone,price,status,external_id,created_at)VALUES(%s,%s,%s,%s,'active',%s,%s)RETURNING id",(uid,f"{label(country)} {label(product)}",res["phone"],price,sid,created),1)[0]
 threading.Thread(target=web_poll_num,args=(oid,),daemon=True).start()
 sup=super_id()
 if sup:send(sup,f"📞 NUMBER SALE\nOrder ID: {sid}\n{country} {product} ₦{price:,} Buyer {uid} [Website]")
 return redirect("/my-numbers")
@web.route("/my-numbers")
def web_my_numbers():
 uid=web_uid()
 if not uid:return login_page()
 rows=q("SELECT external_id,number_title,phone,price,status,code,created_at FROM number_orders WHERE user_id=%s ORDER BY id DESC LIMIT 30",(uid,))or[]
 h="<h1>My Numbers</h1><p class=sub>Codes update automatically. Refresh this page.</p><meta http-equiv=refresh content=15>"
 if not rows:h+="<div class=card>No numbers yet.<a class=btn href='/numbers'>Buy Number</a></div>"
 for sid,title,phone,price,status,code,created in rows:
  cancel=f"<form method=post action='/numbers/cancel/{esc(sid)}' onsubmit=\"return confirm('Cancel and refund?')\"><button class='btn btn2'>Cancel Number</button></form>"if status=="active"and not code else""
  h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(status)}</span><h3>{esc(title)}</h3><div class=price>{esc(phone)}</div><p class=muted>Order {esc(sid)} • ₦{price:,} • Time left {left(created)if status=='active'else'00:00'}</p><pre>Code: {esc(code or'waiting...')}</pre>{cancel}</div>"
 return page(uid,"My Numbers","numbers",h)
@web.route("/numbers/cancel/<sid>",methods=["POST"])
def web_number_cancel(sid):
 uid=web_uid()
 if not uid:return redirect("/")
 row=q("SELECT price,status,code FROM number_orders WHERE external_id=%s AND user_id=%s",(sid,uid),1)
 if row and row[1]=="active"and not row[2]:
  r=requests.get(f"{SIM}/user/cancel/{sid}",headers=SH,timeout=20)
  if r.status_code==200:
   q("UPDATE number_orders SET status='cancelled'WHERE external_id=%s AND user_id=%s AND status='active'",(sid,uid));credit(uid,row[0],"Refund cancelled number")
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
 if not uid:return login_page()
 h="<h1>Boost Accounts</h1><p class=sub>Choose platform. Real services, live prices.</p><a class=list href='/my-boosts'><b>My Boost Orders</b><div class=muted>Track status</div></a><div class=grid>"
 for p in PLAT:h+=f"<a class=card href='/boost/{esc(p)}'><span class=tag>Platform</span><h3>{esc(p)}</h3><div class=muted>View services</div></a>"
 return page(uid,"Boost","boost",h+"</div>")
@web.route("/boost/<platform>")
def web_boost_services(platform):
 uid=web_uid()
 if not uid:return login_page()
 s=request.args.get("q","").strip().lower();rows=[x for x in services()if plat_of(x)==platform and(not s or s in x["name"].lower()or s in x["cat"].lower())]
 h=f"<h1>{esc(platform)} Boost</h1><p class=sub>{len(rows)} services available.</p><form><input name=q value='{esc(s)}' placeholder='Search followers, likes, views...'></form>"
 if not rows:h+="<div class=card>No service found.</div>"
 for x in rows[:60]:
  h+=f"<a class=list href='/boost/service/{esc(x['id'])}'><span class=tag>{esc(x['cat'])}</span><h3>{esc(x['name'])}</h3><div class=price>₦{bprice(x['rate'],1000):,} <small class=muted>/ 1,000</small></div><div class=muted>Min {x['min']:,} • Max {x['max']:,}</div></a>"
 return page(uid,"Boost","boost",h)
@web.route("/boost/service/<sid>")
def web_boost_service(sid):
 uid=web_uid()
 if not uid:return login_page()
 x=next((s for s in services()if s["id"]==sid),None)
 if not x:return page(uid,"Boost","boost","<div class=card>❌ Service not found.<a class=btn href='/boost'>Back</a></div>")
 coef=x["rate"]/1000*setting("GLOBERBOOST_RATE")+setting("GLOBERBOOST_PROFIT")/1000
 h=f"<h1>{esc(plat_of(x))} Boost</h1><div class=card><span class=tag>{esc(x['cat'])}</span><h3>{esc(x['name'])}</h3><div class=price>₦{bprice(x['rate'],1000):,} / 1,000</div><p class=muted>Min {x['min']:,} • Max {x['max']:,} • Balance ₦{bal(uid)[0]:,}</p><form method=post action='/boost/buy'><input type=hidden name=sid value='{esc(sid)}'><label>Quantity</label><input id=qty name=qty type=number required min='{x['min']}' max='{x['max']}' value='{x['min']}' oninput=\"document.getElementById('amt').innerText='₦'+Math.max(50,Math.ceil({coef}*this.value)).toLocaleString()\"><label>Link / Username</label><input name=link required placeholder='Paste link or username'><div class=row><span class=muted>Total</span><span class=price id=amt>₦{bprice(x['rate'],x['min']):,}</span></div><button class=btn onclick=\"return confirm('Place this boost order?')\">Place Order</button></form></div>"
 return page(uid,"Boost","boost",h)
@web.route("/boost/buy",methods=["POST"])
def web_boost_buy():
 uid=web_uid()
 if not uid:return redirect("/")
 banned,restricted=flags(uid)
 if banned or restricted:return page(uid,"Boost","boost","<div class=card>🚫 Account restricted or banned.</div>")
 sid,link=request.form.get("sid",""),request.form.get("link","").strip();qty=int(re.sub(r"[^0-9]","",request.form.get("qty",""))or 0)
 x=next((s for s in services()if s["id"]==sid),None)
 if not x or not link or qty<x["min"]or qty>x["max"]:return page(uid,"Boost","boost","<div class=card>❌ Check quantity and link.<a class=btn href='/boost'>Back</a></div>")
 price=bprice(x["rate"],qty)
 if bal(uid)[0]<price:return page(uid,"Boost","boost",f"<div class=card>❌ Insufficient balance.<br>Price ₦{price:,}<br>Balance ₦{bal(uid)[0]:,}<a class=btn href='/wallet'>Add Funds</a></div>")
 res=globe("add",service=x["id"],link=link,quantity=qty)
 if not isinstance(res,dict)or"order"not in res:return page(uid,"Boost","boost",f"<div class=card>❌ Boost failed: {esc(str(res)[:180])}<a class=btn href='/boost'>Back</a></div>")
 oid_ext=str(res["order"])
 if not debit(uid,price,"Boost "+x["name"]):return page(uid,"Boost","boost","<div class=card>❌ Insufficient balance.</div>")
 oid=q("INSERT INTO boost_orders(user_id,title,link,price,qty,external_id,created_at)VALUES(%s,%s,%s,%s,%s,%s,%s)RETURNING id",(uid,x["name"],link,price,qty,oid_ext,now()),1)[0]
 threading.Thread(target=web_poll_boost,args=(oid,),daemon=True).start()
 sup=super_id()
 if sup:send(sup,f"🚀 BOOST SALE\nOrder ID: {oid_ext}\n{x['name']} x{qty} ₦{price:,} Buyer {uid} [Website]")
 return redirect("/my-boosts")
@web.route("/my-boosts")
def web_my_boosts():
 uid=web_uid()
 if not uid:return login_page()
 rows=q("SELECT external_id,title,link,qty,price,status,created_at FROM boost_orders WHERE user_id=%s ORDER BY id DESC LIMIT 30",(uid,))or[]
 h="<h1>My Boost</h1><p class=sub>Order status updates automatically.</p>"
 if not rows:h+="<div class=card>No boost orders yet.<a class=btn href='/boost'>Boost Account</a></div>"
 for ext,title,link,qty,price,status,created in rows:
  h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(status)}</span><h3>{esc(title)}</h3><p class=muted>{esc(link)}</p><div class=row><span>Qty {qty:,}</span><span class=price>₦{price:,}</span></div><p class=muted>Order {esc(ext)} • {esc(str(created)[:16])}</p></div>"
 return page(uid,"My Boost","boost",h)
@web.route("/wallet")
def web_wallet():
 uid=web_uid()
 if not uid:return login_page()
 b,s=bal(uid);pays=q("SELECT ref,amount,status,created_at FROM payments WHERE user_id=%s ORDER BY created_at DESC NULLS LAST,ref DESC LIMIT 15",(uid,))or[];txs=q("SELECT amount,note,created_at FROM transactions WHERE user_id=%s ORDER BY id DESC LIMIT 15",(uid,))or[]
 h=f"<section class=hero><small>Wallet Balance</small><strong>₦{b:,}</strong><span>Total spent ₦{s:,}</span></section><div class=card><h3>Add Funds</h3><p class=muted>Minimum ₦100. You go get Paystack bank account for exact amount.</p><form method=post action='/wallet/fund'><label>Amount</label><input name=amount type=number min=100 required placeholder='1000'><button class=btn>Generate Account</button></form></div><div class=grid style='margin-top:12px'><a class=card href='/my-numbers'><span class=tag>Orders</span><h3>My Numbers</h3></a><a class=card href='/my-boosts'><span class=tag>Orders</span><h3>My Boost</h3></a><a class=card href='/my-logs'><span class=tag>Orders</span><h3>My Logs</h3></a><a class=card href='/profile'><span class=tag>Account</span><h3>Profile</h3></a></div><h1>Funding History</h1>"
 if not pays:h+="<div class=card>No funding yet.</div>"
 for ref,amt,status,created in pays:
  check=f"<a class='btn btn2' href='/wallet/check/{esc(ref)}'>Check Payment</a>"if status!="success"else""
  h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(status)}</span><div class=price>₦{(amt or 0):,}</div><p class=muted>{esc(ref)} • {esc(str(created or'')[:16])}</p>{check}</div>"
 h+="<h1>Transactions</h1>"
 if not txs:h+="<div class=card>No transactions yet.</div>"
 for amt,note,created in txs:
  h+=f"<div class=list><div class=row><b>{esc(note)}</b><span class='{'ok'if amt>0 else'bad'}'>{'₦'+format(amt,',')if amt>0 else'-₦'+format(abs(amt),',')}</span></div><div class=muted>{esc(str(created or'')[:16])}</div></div>"
 return page(uid,"Wallet","wallet",h)
@web.route("/wallet/fund",methods=["POST"])
def web_wallet_fund():
 uid=web_uid()
 if not uid:return redirect("/")
 amt=int(re.sub(r"[^0-9]","",request.form.get("amount",""))or 0)
 if amt<100:return page(uid,"Wallet","wallet","<div class=card>❌ Minimum ₦100.<a class=btn href='/wallet'>Back</a></div>")
 ref="DLEO"+uuid.uuid4().hex[:16];q("INSERT INTO payments(ref,user_id,amount,status,created_at)VALUES(%s,%s,%s,'pending',%s)",(ref,uid,amt,now()))
 r=requests.post("https://api.paystack.co/charge",headers={"Authorization":f"Bearer {PAY}"},json={"email":f"user{uid}@dleoshop.com","amount":amt*100,"reference":ref,"bank_transfer":{"account_expires_at":(datetime.now(timezone.utc)+timedelta(minutes=30)).isoformat()}},timeout=20);res=r.json();d=res.get("data")or{}
 if not res.get("status")or not d.get("account_number"):return page(uid,"Wallet","wallet",f"<div class=card>❌ {esc(res.get('message')or'Could not generate account')}<a class=btn href='/wallet'>Try Again</a></div>")
 bank=(d.get("bank")or{}).get("name")or d.get("bank_name")or"Paystack"
 h=f"<h1>Fund ₦{amt:,}</h1><div class=card><span class=tag>Bank Transfer</span><h3>{esc(bank)}</h3><p class=muted>Account Number</p><div class=price>{esc(d['account_number'])} <button style=\"font-size:14px;vertical-align:middle;margin-left:8px;padding:4px 10px;border:0;border-radius:8px;background:#f5c518;font-weight:700\" onclick=\"navigator.clipboard.writeText('{d['account_number']}');this.innerText='Copied ✅'\">📋 Copy</button></div><p class=muted>Account Name</p><b>{esc(d.get('account_name'))}</b><p class=muted>Please transfer the exact amount only.</p><p class=muted>⏳ This account expires at: <b>{(datetime.now(timezone(timedelta(hours=1)))+timedelta(minutes=30)).strftime('%I:%M %p')}</b></p><a class=btn href='/wallet/check/{esc(ref)}'>I Have Paid, Verify Payment</a><a class='btn ghost' href='/wallet/cancel/{esc(ref)}'>Cancel</a></div>"
 return page(uid,"Add Funds","wallet",h)
@web.route("/wallet/cancel/<ref>")
def web_wallet_cancel(ref):
 uid=web_uid()
 if not uid:return redirect("/")
 q("UPDATE payments SET status='cancelled' WHERE ref=%s AND user_id=%s AND status='pending'",(ref,uid))
 return redirect("/wallet")
@web.route("/wallet/check/<ref>")
def web_wallet_check(ref):
 uid=web_uid()
 if not uid:return redirect("/")
 ok=verify(ref);b=bal(uid)[0]
 h=f"<div class=card><h3>{'✅ Payment confirmed'if ok else'⏳ Payment not confirmed yet'}</h3><div class=price>Balance ₦{b:,}</div><a class=btn href='/wallet'>Back to Wallet</a>{''if ok else f'<a class=btn href=/wallet/check/{esc(ref)}>Check Again</a>'}</div>"
 return page(uid,"Wallet","wallet",h)
@web.route("/my-logs")
def web_my_logs():
 uid=web_uid()
 if not uid:return login_page()
 rows=q("SELECT s.id,COALESCE(p.category,s.api_category),COALESCE(p.title,s.api_title),COALESCE(s.sold_price,p.price),s.sold_at,s.details FROM log_stock s LEFT JOIN log_products p ON p.id=s.product_id WHERE s.buyer_id=%s AND s.status='sold'ORDER BY s.id DESC LIMIT 50",(uid,))or[]
 h="<h1>My Logs</h1><p class=sub>All logs wey you don buy.</p>"
 if not rows:h+="<div class=card>No logs purchased yet.<a class=btn href='/'>Buy Logs</a></div>"
 for sid,cat,title,price,created,details in rows:
  h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(cat)}</span><h3>{esc(title)}</h3><p class=muted>Order {sid} • ₦{(price or 0):,} • {esc(str(created or'')[:16])}</p><pre>{esc(details)}</pre></div>"
 return page(uid,"My Logs","profile",h)
web.add_url_rule("/manifest.json",endpoint="web_manifest",view_func=lambda:('{"name":"dLeo Plug","short_name":"dLeo Plug","start_url":"/","display":"standalone","background_color":"#0b0b0f","theme_color":"#0b0b0f","icons":[{"src":"/static/icon.png.PNG","sizes":"512x512","type":"image/png","purpose":"any maskable"}]}',200,{"Content-Type":"application/manifest+json"}))
@web.route("/profile")
def web_profile():
 uid=web_uid()
 if not uid:return login_page()
 b,s=bal(uid);me=q("SELECT username,email FROM users WHERE user_id=%s",(uid,),1);uname=me[0]if me and me[0]else"";uemail=me[1]if me and len(me)>1 and me[1]else"";refs=q("SELECT COUNT(*)FROM users WHERE ref_by=%s",(uid,),1)[0]
 logs=q("SELECT COUNT(*)FROM log_stock WHERE buyer_id=%s AND status='sold'",(uid,),1)[0];nums=q("SELECT COUNT(*)FROM number_orders WHERE user_id=%s",(uid,),1)[0];boosts=q("SELECT COUNT(*)FROM boost_orders WHERE user_id=%s",(uid,),1)[0]
 link=f"https://t.me/dLeoShopBot?start={uid}";v=q("SELECT status,role FROM vendors WHERE user_id=%s",(uid,),1);rl="admin"if is_admin(uid,uname)else("vendor"if v and v[0]=="approved"else"pending"if v and v[0]=="pending"else"user");dash={"admin":"Admin Dashboard 🛡️","vendor":"Vendor Dashboard 🏪","pending":"Vendor Application Pending ⏳"}.get(rl,"Become a Vendor 🏪")
 h=f"<h1>Profile</h1><div class=card><span class=tag>@{esc(uname)}</span><h3>User ID: {uid}</h3><div class=row><span class=muted>Balance</span><b>₦{b:,}</b></div><div class=row><span class=muted>Total Spent</span><b>₦{s:,}</b></div></div><div class=grid style='margin-top:12px'><a class=card href='/my-logs'><span class=tag>Logs</span><h3>{logs} Orders</h3></a><a class=card href='/my-numbers'><span class=tag>Numbers</span><h3>{nums} Orders</h3></a><a class=card href='/my-boosts'><span class=tag>Boost</span><h3>{boosts} Orders</h3></a><a class=card href='/wallet'><span class=tag>Wallet</span><h3>₦{b:,}</h3></a></div><div class=card style='margin-top:12px'><h3>Refer & Earn</h3><p class=muted>Referrals: {refs}. Earn ₦100 when referral first funds.</p><input readonly value='{link}' onclick='this.select()'><button class=btn onclick=\"navigator.clipboard.writeText('{link}');this.innerText='Copied ✅'\">Copy Referral Link</button></div><div class=card style='margin-top:12px'><h3>Email Login</h3><p class=muted>{'Current email: '+esc(uemail) if uemail else 'Add email and password so you can log in without Telegram.'}</p><form method=post action='/set-email'><label>Email</label><input type=email name=email required value='{esc(uemail)}'><label>Password</label><input type=password name=password required minlength=6><button class=btn>Save Email & Password</button></form></div><a class=btn href='/dashboard'>{dash}</a><a class='btn btn2' href='/logout'>Log Out 🚪</a><div class=card style='margin-top:12px'><h3>Support</h3><form method=post action='/support'><textarea name=message required rows=4 placeholder='Write your message...'></textarea><button class=btn>Send Support Message</button></form></div>"
 return page(uid,"Profile","profile",h)
@web.route("/logout")
def web_logout():
 resp=make_response(redirect("/"));resp.delete_cookie("dleo_uid");return resp
@web.route("/dashboard")
def web_dashboard():
 uid=web_uid()
 if not uid:return login_page()
 me=q("SELECT username FROM users WHERE user_id=%s",(uid,),1);uname=me[0]if me and me[0]else"";v=q("SELECT status,role FROM vendors WHERE user_id=%s",(uid,),1);rl="admin"if is_admin(uid,uname)else("vendor"if v and v[0]=="approved"else"pending"if v and v[0]=="pending"else"user")
 if rl=="user":
  h="<h1>Become a Vendor 🏪</h1><p class=sub>Sell logs and earn 80% after 24hrs.</p><div class=card><form method=post action='/become-vendor'><label>Full Name</label><input name=full_name required><label>WhatsApp Number</label><input name=whatsapp_number required><label>Calling Number</label><input name=calling_number required><label>Bank Name</label><input name=bank_name required><label>Account Number</label><input name=account_number required inputmode=numeric><label>Account Name</label><input name=account_name required><button class=btn>Apply ✅</button></form></div>"
 elif rl=="pending":h="<h1>Vendor Application ⏳</h1><div class=card>Your application dey pending approval.<a class=btn href='/profile'>Back to Profile</a></div>"
 else:
  title={"admin":"Admin Dashboard 🛡️","vendor":"Vendor Dashboard 🏪"}[rl];pct={"admin":100,"vendor":80}[rl];titles=q("SELECT COUNT(*)FROM log_products WHERE vendor_id=%s",(uid,),1)[0];stock=q("SELECT COUNT(*)FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE p.vendor_id=%s AND s.status='available'",(uid,),1)[0];sales=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s",(uid,),1);pend=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status!='paid'",(uid,),1);extra="";btns="<div class=grid style='margin-top:12px'><a class=card href='/dashboard/add-log'><h3>Add Log Stock 🪵</h3></a><a class=card href='/dashboard/my-logs'><h3>My Logs 📋</h3></a><a class=card href='/dashboard/my-categories'><h3>My Categories 🗂️</h3></a><a class=card href='/dashboard/my-stats'><h3>My Stats 📊</h3></a><a class=card href='/dashboard/sales'><h3>Sales History 🧾</h3></a><a class=card href='/dashboard/edit-details'><h3>Edit Details 🏦</h3></a></div>"
  if rl=="admin":btns+="<h2>Admin Controls</h2><div class=grid><a class=card href='/dashboard/users'><h3>Manage Users 👥</h3></a><a class=card href='/dashboard/admins'><h3>Manage Admins 🛡️</h3></a><a class=card href='/dashboard/vendors'><h3>Manage Vendors 🏪</h3></a><a class=card href='/dashboard/payouts'><h3>Pending Payouts 💸</h3></a><a class=card href='/dashboard/bulk-price'><h3>Bulk Price 📝</h3></a><a class=card href='/dashboard/bulk-balance'><h3>Bulk Balance 💰</h3></a><a class=card href='/dashboard/rates'><h3>Set Rates 💲</h3></a><a class=card href='/dashboard/sujan'><h3>Sujan Logs API 🔌</h3></a><a class=card href='/dashboard/stats'><h3>Stats 📊</h3></a><a class=card href='/dashboard/admin-sales'><h3>Admin Sales History 🧾</h3></a><a class=card href='/dashboard/categories'><h3>Manage Categories 🗂️</h3></a><a class=card href='/dashboard/broadcast'><h3>Broadcast 📢</h3></a></div>"
  if rl=="admin":
   users=q("SELECT COUNT(*)FROM users",(),1)[0];apps=q("SELECT COUNT(*)FROM vendors WHERE status='pending'",(),1)[0];allpend=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE status!='paid'",(),1);extra=f"<div class=row><span class=muted>Total Users</span><b>{users}</b></div><div class=row><span class=muted>Pending Vendor Applications</span><b>{apps}</b></div><div class=row><span class=muted>All Pending Payouts</span><b>{allpend[0]} (₦{allpend[1]:,})</b></div>"
  h=f"<h1>{title}</h1><p class=sub>Your earning rate: {pct}%</p><div class=card><div class=row><span class=muted>My Log Titles</span><b>{titles}</b></div><div class=row><span class=muted>Available Backend</span><b>{stock}</b></div><div class=row><span class=muted>Sales</span><b>{sales[0]}</b></div><div class=row><span class=muted>Total Earnings</span><b>₦{sales[1]:,}</b></div><div class=row><span class=muted>My Pending Payouts</span><b>{pend[0]} (₦{pend[1]:,})</b></div>{extra}</div>{btns}<a class='btn btn2' href='/profile'>Back to Profile</a>"
 return page(uid,"Dashboard","dashboard",h)
@web.route("/become-vendor",methods=["POST"])
def web_become_vendor():
 uid=web_uid()
 if not uid:return redirect("/")
 f=request.form;vals=[f.get(k,"").strip()for k in("full_name","whatsapp_number","calling_number","bank_name","account_number","account_name")];me=q("SELECT username FROM users WHERE user_id=%s",(uid,),1);uname=me[0]if me and me[0]else""
 if not all(vals):return page(uid,"Become a Vendor","profile","<div class=card>❌ Fill all fields.<a class=btn href='/dashboard'>Back</a></div>")
 q("INSERT INTO vendors(user_id,username,status,role,full_name,whatsapp_number,calling_number,bank_name,account_number,account_name)VALUES(%s,%s,'pending','vendor',%s,%s,%s,%s,%s,%s)ON CONFLICT(user_id)DO UPDATE SET username=EXCLUDED.username,status='pending',role='vendor',full_name=EXCLUDED.full_name,whatsapp_number=EXCLUDED.whatsapp_number,calling_number=EXCLUDED.calling_number,bank_name=EXCLUDED.bank_name,account_number=EXCLUDED.account_number,account_name=EXCLUDED.account_name",(uid,uname,*vals));CACHE.pop(f"role:{uid}",None);sup=super_id()
 if sup:send(sup,f"🏪 VENDOR APPLICATION (Website)\n@{uname} ({uid})\nName: {vals[0]}\nWhatsApp: {vals[1]}\nCalling: {vals[2]}\nBank: {vals[3]}\nAccount Number: {vals[4]}\nAccount Name: {vals[5]}")
 return page(uid,"Become a Vendor","profile","<div class=card>✅ Application submitted. Admin go review am.<a class=btn href='/profile'>Back to Profile</a></div>")
def tx(uid,amt,typ,note):
 try:q("INSERT INTO transactions(user_id,amount,type,note,created_at)VALUES(%s,%s,%s,%s,%s)",(uid,amt,typ,note,now()))
 except Exception as e:print("TX",repr(e),flush=True)
@web.route("/guest")
def web_guest():
 uid=web_uid()
 if uid:return redirect("/")
 uid=-secrets.randbelow(900000000)-100000000
 q("INSERT INTO users(user_id,username)VALUES(%s,%s)",(uid,"guest_"+str(abs(uid))[-6:]))
 return set_login(uid)
def support_init():
 q("CREATE TABLE IF NOT EXISTS support_tickets(id SERIAL PRIMARY KEY,user_id BIGINT,subject TEXT,status TEXT DEFAULT 'open',created_at TEXT)")
 q("CREATE TABLE IF NOT EXISTS support_messages(id SERIAL PRIMARY KEY,ticket_id INT,sender_id BIGINT,is_admin BOOLEAN DEFAULT FALSE,message TEXT,created_at TEXT)")
def web_role(uid):
 me=q("SELECT username FROM users WHERE user_id=%s",(uid,),1);uname=me[0]if me and me[0]else""
 if (uid>0 and uname.lower()==SUPER) or q("SELECT 1 FROM admins WHERE user_id=%s",(uid,),1):return"admin",uname
 v=q("SELECT status,role FROM vendors WHERE user_id=%s",(uid,),1)
 return((v[1]or"vendor")if v and v[0]=="approved"else"pending"if v and v[0]=="pending"else"user"),uname
@web.route("/support",methods=["GET","POST"])
def web_support():
 uid=web_uid()
 if not uid:return login_page()
 support_init();rl,uname=web_role(uid)
 if request.method=="POST":
  msg=request.form.get("message","").strip();subj=request.form.get("subject","Support").strip()or"Support"
  if msg:
   tid=q("INSERT INTO support_tickets(user_id,subject,status,created_at)VALUES(%s,%s,'open',%s)RETURNING id",(uid,subj,now()),1)[0]
   q("INSERT INTO support_messages(ticket_id,sender_id,is_admin,message,created_at)VALUES(%s,%s,FALSE,%s,%s)",(tid,uid,msg,now()))
   sup=super_id()
   if sup:send(sup,f"🎧 Website Support Ticket #{tid}\n@{uname} ({uid})\n{subj}\n\n{msg}\n\nReply on website: /support/{tid}")
   return redirect(f"/support/{tid}")
 rows=q("SELECT id,subject,status,created_at,user_id FROM support_tickets WHERE user_id=%s ORDER BY id DESC LIMIT 30",(uid,))or[]
 if rl=="admin":rows=q("SELECT id,subject,status,created_at,user_id FROM support_tickets ORDER BY id DESC LIMIT 50")or[]
 h="<h1>Support 🎧</h1><p class=sub>Create a ticket. Admin reply go show here.</p><div class=card><form method=post><label>Subject</label><input name=subject placeholder='Payment, number, log, boost...'><label>Message</label><textarea name=message required rows=4 placeholder='Write your message...'></textarea><button class=btn>Create Ticket</button></form></div><h2>My Tickets</h2>"
 if not rows:h+="<div class=card>No ticket yet.</div>"
 for tid,subj,status,created,owner in rows:h+=f"<a class=list href='/support/{tid}'><span class=tag>{esc(status)}</span><h3>#{tid} {esc(subj)}</h3><div class=muted>User {owner} • {esc(str(created or'')[:16])}</div></a>"
 return page(uid,"Support","support",h)
@web.route("/support/<int:tid>",methods=["GET","POST"])
def web_support_ticket(tid):
 uid=web_uid()
 if not uid:return login_page()
 support_init();rl,uname=web_role(uid);t=q("SELECT user_id,subject,status,created_at FROM support_tickets WHERE id=%s",(tid,),1)
 if not t or(t[0]!=uid and rl!="admin"):return page(uid,"Support","support","<div class=card>❌ Ticket not found.<a class=btn href='/support'>Back</a></div>")
 if request.method=="POST":
  msg=request.form.get("message","").strip()
  if msg:
   q("INSERT INTO support_messages(ticket_id,sender_id,is_admin,message,created_at)VALUES(%s,%s,%s,%s,%s)",(tid,uid,rl=="admin",msg,now()))
   if rl=="admin":send(t[0],f"🎧 Support Reply\nTicket #{tid}: {t[1]}\n\n{msg}\n\nOpen website Support to reply.")
   else:
    sup=super_id()
    if sup:send(sup,f"🎧 Support Ticket #{tid} Reply\n@{uname} ({uid})\n\n{msg}")
  return redirect(f"/support/{tid}")
 msgs=q("SELECT sender_id,is_admin,message,created_at FROM support_messages WHERE ticket_id=%s ORDER BY id",(tid,))or[]
 h=f"<h1>Ticket #{tid}</h1><p class=sub>{esc(t[1])} • {esc(t[2])}</p>"
 for sender,is_admin,msg,created in msgs:h+=f"<div class=card style='margin:10px 0'><span class=tag>{'Admin'if is_admin else'You'}</span><pre>{esc(msg)}</pre><div class=muted>{esc(str(created or'')[:16])}</div></div>"
 h+="<div class=card><form method=post><label>Reply</label><textarea name=message required rows=4></textarea><button class=btn>Send Reply</button></form></div><a class='btn btn2' href='/support'>Back to Support</a>"
 return page(uid,"Support","support",h)
def dash_guard(uid,admin=False):
 rl,uname=web_role(uid)
 if admin and rl!="admin":return None
 if rl not in("admin","vendor"):return None
 return rl,uname
@web.route("/dashboard/add-log",methods=["GET","POST"])
def dash_add_log():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid):return redirect("/dashboard")
 if request.method=="POST":
  cat=request.form.get("category","").strip();title=request.form.get("title","").strip();price=int(re.sub(r"[^0-9]","",request.form.get("price",""))or 0);desc=request.form.get("description","").strip();backs=[x.strip()for x in request.form.get("backends","").splitlines()if x.strip()]
  if not cat or not title or price<=0 or not backs:return page(uid,"Add Log","dashboard","<div class=card>❌ Fill category, title, price and backend.<a class=btn href='/dashboard/add-log'>Back</a></div>")
  pid=q("INSERT INTO log_products(category,title,price,vendor_id,status,description)VALUES(%s,%s,%s,%s,'active',%s)RETURNING id",(cat,title,price,uid,desc),1)[0]
  for line in backs:q("INSERT INTO log_stock(product_id,details)VALUES(%s,%s)",(pid,line))
  return page(uid,"Add Log","dashboard",f"<div class=card>✅ Log added.<br>{esc(cat)} | {esc(title)} | ₦{price:,}<br>Backend: {len(backs)}<a class=btn href='/dashboard/my-logs'>My Logs</a></div>")
 cats=q("SELECT name FROM log_categories ORDER BY name")or[]
 opts="".join(f"<option>{esc(c[0])}</option>"for c in cats)
 h=f"<h1>Add Log Stock 🪵</h1><div class=card><form method=post><label>Category</label><select name=category>{opts}</select><label>Title</label><input name=title required><label>Description</label><textarea name=description rows=4 placeholder='Write product details...'></textarea>Price Per Log</label><input name=price type=number required min=1><label> Logs, one per line</label><textarea name=backends required rows=8></textarea><button class=btn>Add Log</button></form></div>"
 return page(uid,"Add Log","dashboard",h)
@web.route("/dashboard/my-logs")
def dash_my_logs():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid):return redirect("/dashboard")
 rows=q("SELECT p.id,p.category,p.title,p.price,COALESCE(p.status,'active'),COUNT(s.id)FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available'WHERE p.vendor_id=%s GROUP BY p.id ORDER BY p.id DESC",(uid,))or[]
 h="<h1>My Logs 📋</h1><a class=btn href='/dashboard/add-log'>Add Log Stock 🪵</a>"
 if not rows:h+="<div class=card style='margin-top:12px'>No logs yet.</div>"
 for pid,cat,title,price,status,n in rows:h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(cat)} • {esc(status)}</span><h3>{esc(title)}</h3><div class=price>₦{price:,}</div><p class=muted>Backend available: {n}</p><form method=post action='/dashboard/my-logs/{pid}/toggle'><button class='btn btn2'>{'Pause'if status=='active'else'Resume'} Title</button></form><form method=post action='/dashboard/my-logs/{pid}/add'><label>Add Backend, one per line</label><textarea name=backends rows=3></textarea><button class=btn>Add Backend</button></form><form method=post action='/dashboard/my-logs/{pid}/delete' onsubmit=\"return confirm('Delete this title?')\"><button class='btn btn2'>Delete Title 🗑️</button></form></div>"
 return page(uid,"My Logs","dashboard",h)
@web.route("/dashboard/my-logs/<int:pid>/<action>",methods=["POST"])
def dash_my_log_action(pid,action):
 uid=web_uid()
 if not uid:return redirect("/")
 if action=="toggle":
  r=q("SELECT COALESCE(status,'active')FROM log_products WHERE id=%s AND vendor_id=%s",(pid,uid),1);ns="paused"if r and r[0]=="active"else"active";q("UPDATE log_products SET status=%s WHERE id=%s AND vendor_id=%s",(ns,pid,uid))
 elif action=="add":
  if q("SELECT 1 FROM log_products WHERE id=%s AND vendor_id=%s",(pid,uid),1):
   for line in[x.strip()for x in request.form.get("backends","").splitlines()if x.strip()]:q("INSERT INTO log_stock(product_id,details)VALUES(%s,%s)",(pid,line))
 elif action=="delete":
  q("DELETE FROM log_stock WHERE product_id=%s AND product_id IN(SELECT id FROM log_products WHERE vendor_id=%s)",(pid,uid));q("DELETE FROM log_products WHERE id=%s AND vendor_id=%s",(pid,uid))
 return redirect("/dashboard/my-logs")
@web.route("/dashboard/my-categories")
def dash_my_cats():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid):return redirect("/dashboard")
 rows=q("SELECT p.category,COALESCE(cs.status,'active'),COUNT(DISTINCT p.id)FROM log_products p LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category WHERE p.vendor_id=%s GROUP BY p.category,cs.status ORDER BY p.category",(uid,))or[]
 h="<h1>My Categories 🗂️</h1>"
 if not rows:h+="<div class=card>No categories yet.</div>"
 for cat,status,n in rows:h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(status)}</span><h3>{esc(cat)}</h3><p class=muted>Your titles: {n}</p><form method=post action='/dashboard/my-categories/toggle'><input type=hidden name=category value='{esc(cat)}'><button class='btn btn2'>{'Pause'if status=='active'else'Resume'} Category</button></form></div>"
 return page(uid,"My Categories","dashboard",h)
@web.route("/dashboard/my-categories/toggle",methods=["POST"])
def dash_my_cat_toggle():
 uid=web_uid();cat=request.form.get("category","")
 r=q("SELECT status FROM category_status WHERE owner_id=%s AND category=%s",(uid,cat),1);ns="paused"if(r[0]if r else"active")=="active"else"active"
 q("INSERT INTO category_status(owner_id,category,status)VALUES(%s,%s,%s)ON CONFLICT(owner_id,category)DO UPDATE SET status=EXCLUDED.status",(uid,cat,ns));return redirect("/dashboard/my-categories")
@web.route("/dashboard/my-stats")
def dash_my_stats():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid):return redirect("/dashboard")
 t=q("SELECT COUNT(*),COALESCE(SUM(sale_price),0),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s",(uid,),1);p=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status='paid'",(uid,),1);pend=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status!='paid'",(uid,),1)
 h=f"<h1>My Stats 📊</h1><div class=card><div class=row><span class=muted>Sales</span><b>{t[0]}</b></div><div class=row><span class=muted>Sale Amount</span><b>₦{t[1]:,}</b></div><div class=row><span class=muted>Earnings</span><b>₦{t[2]:,}</b></div><div class=row><span class=muted>Paid</span><b>{p[0]} (₦{p[1]:,})</b></div><div class=row><span class=muted>Pending</span><b>{pend[0]} (₦{pend[1]:,})</b></div></div>"
 return page(uid,"My Stats","dashboard",h)
@web.route("/dashboard/sales")
def dash_sales():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid):return redirect("/dashboard")
 rows=q("SELECT id,order_details,sale_price,percent,amount,status,created_at FROM payouts WHERE owner_id=%s ORDER BY id DESC LIMIT 30",(uid,))or[]
 h="<h1>Sales History 🧾</h1>"
 if not rows:h+="<div class=card>No sales yet.</div>"
 for pid,det,sale,pct,amt,status,created in rows:h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(status)}</span><pre>{esc(det)}</pre><p>Sale ₦{sale:,} • Earning ({pct}%) ₦{amt:,}</p><p class=muted>Payout {pid} • {esc(str(created or'')[:16])}</p></div>"
 return page(uid,"Sales","dashboard",h)
@web.route("/dashboard/edit-details",methods=["GET","POST"])
def dash_edit():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid):return redirect("/dashboard")
 if request.method=="POST":
  vals=[request.form.get(k,"").strip()for k in("full_name","whatsapp_number","calling_number","bank_name","account_number","account_name")]
  q("UPDATE vendors SET full_name=%s,whatsapp_number=%s,calling_number=%s,bank_name=%s,account_number=%s,account_name=%s WHERE user_id=%s",(*vals,uid));return redirect("/dashboard")
 r=q("SELECT full_name,whatsapp_number,calling_number,bank_name,account_number,account_name FROM vendors WHERE user_id=%s",(uid,),1)or("","","","","","")
 labels=["Full Name","WhatsApp Number","Calling Number","Bank Name","Account Number","Account Name"];keys=["full_name","whatsapp_number","calling_number","bank_name","account_number","account_name"]
 h="<h1>Edit Details 🏦</h1><div class=card><form method=post>"+"".join(f"<label>{labels[i]}</label><input name={keys[i]} value='{esc(r[i])}' required>"for i in range(6))+"<button class=btn>Save Details</button></form></div>"
 return page(uid,"Edit Details","dashboard",h)
@web.route("/dashboard/users")
def dash_users():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid,True):return redirect("/dashboard")
 s=request.args.get("q","").strip().lower();rows=q("SELECT user_id,username,balance,spent,COALESCE(banned,FALSE),COALESCE(restricted,FALSE)FROM users ORDER BY user_id DESC LIMIT 100")or[]
 if s:rows=[r for r in rows if s in str(r[0])or s in str(r[1]or"").lower()]
 h=f"<h1>Manage Users 👥</h1><form><input name=q value='{esc(s)}' placeholder='Search ID or username...'></form>"
 for user_id,uname,b,spent,banned,restricted in rows:h+=f"<div class=card style='margin:10px 0'><span class=tag>@{esc(uname)} • {user_id}</span><p>Balance ₦{(b or 0):,} • Spent ₦{(spent or 0):,}</p><p class=muted>Banned: {banned} • Restricted: {restricted}</p><form method=post action='/dashboard/users/{user_id}/balance'><input name=amount type=number placeholder='Amount, negative to remove'><button class=btn>Update Balance</button></form><form method=post action='/dashboard/users/{user_id}/ban'><button class='btn btn2'>Ban / Unban</button></form><form method=post action='/dashboard/users/{user_id}/restrict'><button class='btn btn2'>Restrict 24h / Unrestrict</button></form></div>"
 return page(uid,"Users","dashboard",h)
@web.route("/dashboard/users/<int:target>/<action>",methods=["POST"])
def dash_user_action(target,action):
 uid=web_uid()
 if not uid or not dash_guard(uid,True):return redirect("/dashboard")
 if action=="balance":
  amt=int(request.form.get("amount","0")or 0);credit(target,amt,"Admin balance");send(target,f"Wallet💰 Admin updated balance by ₦{amt:,}. New: ₦{bal(target)[0]:,}")
 elif action=="ban":q("UPDATE users SET banned=NOT COALESCE(banned,FALSE)WHERE user_id=%s",(target,));CACHE.pop(f"flags:{target}",None)
 elif action=="restrict":
  if flags(target)[1]:q("UPDATE users SET restricted=FALSE,restrict_until=NULL WHERE user_id=%s",(target,))
  else:q("UPDATE users SET restricted=TRUE,restrict_until=%s WHERE user_id=%s",((datetime.now(timezone.utc)+timedelta(hours=24)).isoformat(),target))
  CACHE.pop(f"flags:{target}",None)
 return redirect("/dashboard/users")
@web.route("/dashboard/admins",methods=["GET","POST"])
def dash_admins():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid,True):return redirect("/dashboard")
 if request.method=="POST":
  target=request.form.get("user_id","").strip()
  if target.isdigit():add_coadmin(int(target));send(int(target),"✅ You are now co-admin, 90% after 24hrs.")
  return redirect("/dashboard/admins")
 rows=q("SELECT user_id,username FROM admins ORDER BY user_id DESC")or[]
 h="<h1>Manage Admins 🛡️</h1><div class=card><form method=post><label>Co-Admin USER ID</label><input name=user_id required><button class=btn>Add Co-Admin</button></form></div>"
 for user_id,uname in rows:h+=f"<div class=card style='margin:10px 0'><h3>@{esc(uname)}</h3><p class=muted>{user_id}</p><form method=post action='/dashboard/admins/{user_id}/remove'><button class='btn btn2'>Remove Co-Admin</button></form></div>"
 return page(uid,"Admins","dashboard",h)
@web.route("/dashboard/admins/<int:target>/remove",methods=["POST"])
def dash_admin_remove(target):
 uid=web_uid()
 if uid and dash_guard(uid,True):q("DELETE FROM admins WHERE user_id=%s",(target,));q("UPDATE vendors SET role='vendor',status='approved'WHERE user_id=%s",(target,));CACHE.pop(f"role:{target}",None)
 return redirect("/dashboard/admins")
@web.route("/dashboard/vendors")
def dash_vendors():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid,True):return redirect("/dashboard")
 rows=q("SELECT user_id,username,status,full_name,whatsapp_number,bank_name,account_number,account_name FROM vendors WHERE COALESCE(role,'vendor')='vendor'ORDER BY user_id DESC LIMIT 100")or[]
 h="<h1>Manage Vendors 🏪</h1>"
 if not rows:h+="<div class=card>No vendors yet.</div>"
 for user_id,uname,status,name,wa,bank,accno,accname in rows:h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(status)}</span><h3>@{esc(uname)} ({user_id})</h3><p class=muted>{esc(name)} • {esc(wa)}<br>{esc(bank)} • {esc(accno)} • {esc(accname)}</p><form method=post action='/dashboard/vendors/{user_id}/approve'><button class=btn>Approve ✅</button></form><form method=post action='/dashboard/vendors/{user_id}/reject'><button class='btn btn2'>Reject ❌</button></form><form method=post action='/dashboard/vendors/{user_id}/remove'><button class='btn btn2'>Remove Vendor</button></form></div>"
 return page(uid,"Vendors","dashboard",h)
@web.route("/dashboard/vendors/<int:target>/<action>",methods=["POST"])
def dash_vendor_action(target,action):
 uid=web_uid()
 if not uid or not dash_guard(uid,True):return redirect("/dashboard")
 status={"approve":"approved","reject":"rejected","remove":"removed"}.get(action)
 if status:q("UPDATE vendors SET status=%s,role='vendor'WHERE user_id=%s",(status,target));CACHE.pop(f"role:{target}",None);send(target,f"🏪 Vendor status: {status}.")
 return redirect("/dashboard/vendors")
@web.route("/dashboard/payouts")
def dash_payouts():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid,True):return redirect("/dashboard")
 rows=q("SELECT id,owner_id,role,order_details,sale_price,percent,amount,status,bank_details FROM payouts WHERE status!='paid'ORDER BY id DESC LIMIT 50")or[]
 h="<h1>Pending Payouts 💸</h1>"
 if not rows:h+="<div class=card>No pending payout.</div>"
 for pid,owner,rl,det,sale,pct,amt,status,bank in rows:h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(status)}</span><h3>Payout {pid} • Owner {owner} ({esc(rl)})</h3><pre>{esc(det)}</pre><p>Sale ₦{sale:,} • Earning ({pct}%) ₦{amt:,}</p><pre>{esc(bank or'')}</pre><form method=post action='/dashboard/payouts/{pid}/paid'><button class=btn>Mark as Paid ✅</button></form></div>"
 return page(uid,"Payouts","dashboard",h)
@web.route("/dashboard/payouts/<int:pid>/paid",methods=["POST"])
def dash_payout_paid(pid):
 uid=web_uid()
 if uid and dash_guard(uid,True):
  r=q("SELECT owner_id,amount,status FROM payouts WHERE id=%s",(pid,),1)
  if r and r[2]!="paid":q("UPDATE payouts SET status='paid'WHERE id=%s",(pid,));send(r[0],f"✅ Payment Done\nPayout ID: {pid}\nAmount: ₦{r[1]:,}")
 return redirect("/dashboard/payouts")
@web.route("/dashboard/bulk-price",methods=["GET","POST"])
def dash_bulk_price():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid,True):return redirect("/dashboard")
 if request.method=="POST":
  text=request.form.get("text","").strip()
  if text=="0":q("DELETE FROM number_prices")
  else:
   for line in text.splitlines():
    p=[x.strip()for x in line.split("|")]
    if len(p)==4:
     country=ALIAS.get(p[0].lower(),p[0].lower().replace(" ",""));platform=ALIAS.get(p[1].lower(),p[1].lower())
     q("INSERT INTO number_prices(country,platform,server,price)VALUES(%s,%s,%s,%s)ON CONFLICT(country,platform,server)DO UPDATE SET price=EXCLUDED.price",(country,platform,p[2].lower(),int(re.sub(r"[^0-9]","",p[3])or 0)))
  CACHE.clear();return redirect("/dashboard")
 h="<h1>Bulk Price 📝</h1><div class=card><form method=post><label>One per line: Usa | WhatsApp | server 1 | 3400. Send 0 to clear all.</label><textarea name=text rows=8></textarea><button class=btn>Save Bulk Prices</button></form></div>"
 return page(uid,"Bulk Price","dashboard",h)
@web.route("/dashboard/bulk-balance",methods=["GET","POST"])
def dash_bulk_balance():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid,True):return redirect("/dashboard")
 if request.method=="POST":
  for line in request.form.get("text","").splitlines():
   p=[x.strip()for x in line.split("|")]
   if len(p)==2 and p[0].isdigit():credit(int(p[0]),int(p[1]),"Admin bulk");send(int(p[0]),f"Wallet💰 Balance updated by ₦{int(p[1]):,}. New: ₦{bal(int(p[0]))[0]:,}")
  return redirect("/dashboard")
 h="<h1>Bulk Balance 💰</h1><div class=card><form method=post><label>One per line: 123456789 | 5000</label><textarea name=text rows=8></textarea><button class=btn>Update Balances</button></form></div>"
 return page(uid,"Bulk Balance","dashboard",h)
@web.route("/dashboard/rates",methods=["GET","POST"])
def dash_rates():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid,True):return redirect("/dashboard")
 if request.method=="POST":
  for k in("FIVESIM_RATE","FIVESIM_PROFIT","GLOBERBOOST_RATE","GLOBERBOOST_PROFIT"):
   v=request.form.get(k,"").strip()
   if v:q("INSERT INTO settings(key,value)VALUES(%s,%s)ON CONFLICT(key)DO UPDATE SET value=EXCLUDED.value",(k,v))
  CACHE.clear();return redirect("/dashboard")
 h="<h1>Set Rates 💲</h1><div class=card><form method=post>"+"".join(f"<label>{k}</label><input name={k} value='{setting(k):g}'>"for k in("FIVESIM_RATE","FIVESIM_PROFIT","GLOBERBOOST_RATE","GLOBERBOOST_PROFIT"))+"<button class=btn>Save Rates</button></form></div>"
 return page(uid,"Rates","dashboard",h)
@web.route("/dashboard/sujan",methods=["GET","POST"])
def dash_sujan():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid,True):return redirect("/dashboard")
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
  return redirect("/dashboard/sujan")
 if not SUJK:return page(uid,"Sujan API","dashboard","<h1>Sujan Logs API 🔌</h1><div class=card>SUJAN_API_KEY is not set on Render. Add it under Environment, then redeploy.</div>")
 CACHE.pop("suj_bal",None);b=suj_balance();ps=suj_list();pc=suj_pcts();dp=setting("SUJAN_PCT_DEFAULT")
 cats=sorted(set(x["cat"]for x in ps),key=str.lower)
 h=f"<h1>Sujan Logs API 🔌</h1><div class=card><div class=row><span class=muted>Sujan wallet balance</span><b>{'₦'+format(b,',.2f') if b is not None else 'Could not read'}</b></div><div class=row><span class=muted>API products</span><b>{len(ps)}</b></div><div class=row><span class=muted>In stock</span><b>{sum(1 for x in ps if x['stock']!=0)}</b></div></div>"
 h+=f"<div class=card style='margin-top:12px'><form method=post><label>Default markup % (for categories without their own %)</label><input name=SUJAN_PCT_DEFAULT value='{dp:g}'><label>Currency rate (leave 1 if Sujan prices are in Naira)</label><input name=SUJAN_RATE value='{setting('SUJAN_RATE'):g}'><h3>Markup % per category</h3><p class=muted>Leave empty to use the default.</p>"
 for c in cats:
  ex=next(x for x in ps if x["cat"]==c);h+=f"<label>{esc(c)}</label><input name='pct:{esc(c)}' value='{pc[c.lower()]:g}' placeholder='{dp:g} (default)'>"if c.lower()in pc else f"<label>{esc(c)}</label><input name='pct:{esc(c)}' value='' placeholder='{dp:g} (default)'>"
  h+=f"<p class=muted>Example: {esc(ex['title'][:40])} costs ₦{ex['cost']:,.0f} → you sell ₦{ex['price']:,}</p>"
 h+="<button class=btn>Save Markups</button></form></div>"
 c1,d1=suj_raw("/balance");c2,d2=suj_raw("/products")
 h+=f"<div class=card style='margin-top:12px'><h3>API test (raw reply)</h3><p class=muted>Copy this and send it to whoever is fixing your code if prices or stock look wrong.</p><pre>/balance HTTP {c1}\n{esc(json.dumps(d1,ensure_ascii=False,indent=1)[:2000])}\n\n/products HTTP {c2}\n{esc(json.dumps(d2,ensure_ascii=False,indent=1)[:4000])}</pre></div>"
 last=q("SELECT id,status,api_title,api_response FROM log_stock WHERE source='sujan' ORDER BY id DESC LIMIT 5")or[]
 if last:
  h+="<div class=card style='margin-top:12px'><h3>Last API orders</h3>"+"".join(f"<p><b>#{i}</b> {esc(st)} • {esc(t)}</p><pre>{esc((r or '')[:1500])}</pre>"for i,st,t,r in last)+"</div>"
 return page(uid,"Sujan API","dashboard",h)
@web.route("/dashboard/stats")
def dash_stats():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid,True):return redirect("/dashboard")
 h=f"<h1>Stats 📊</h1><div class=card><div class=row><span class=muted>Users</span><b>{q('SELECT COUNT(*)FROM users',(),1)[0]}</b></div><div class=row><span class=muted>Numbers</span><b>{q('SELECT COUNT(*)FROM number_orders',(),1)[0]}</b></div><div class=row><span class=muted>Boost</span><b>{q('SELECT COUNT(*)FROM boost_orders',(),1)[0]}</b></div><div class=row><span class=muted>Log Stock</span><b>{q('SELECT COUNT(*)FROM log_stock WHERE status=%s',('available',),1)[0]}</b></div></div>"
 return page(uid,"Stats","dashboard",h)
@web.route("/dashboard/admin-sales")
def dash_admin_sales():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid,True):return redirect("/dashboard")
 rows=q("SELECT id,owner_id,role,order_details,sale_price,amount,status,created_at FROM payouts ORDER BY id DESC LIMIT 30")or[]
 h="<h1>Admin Sales History 🧾</h1>"
 if not rows:h+="<div class=card>No log payouts yet.</div>"
 for pid,owner,rl,det,sale,amt,status,created in rows:h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(status)}</span><h3>Payout {pid} • {owner} ({esc(rl)})</h3><pre>{esc(det)}</pre><p>Sale ₦{sale:,} • Earning ₦{amt:,}</p><p class=muted>{esc(str(created or'')[:16])}</p></div>"
 return page(uid,"Admin Sales","dashboard",h)
@web.route("/dashboard/categories",methods=["GET","POST"])
def dash_categories():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid,True):return redirect("/dashboard")
 if request.method=="POST":
  name=request.form.get("name","").strip()
  if name and not q("SELECT id FROM log_categories WHERE lower(name)=lower(%s)",(name,),1):q("INSERT INTO log_categories(name)VALUES(%s)",(name,))
  return redirect("/dashboard/categories")
 rows=q("SELECT c.id,c.name,COUNT(p.id)FROM log_categories c LEFT JOIN log_products p ON lower(p.category)=lower(c.name)GROUP BY c.id ORDER BY c.name")or[]
 h="<h1>Manage Categories 🗂️</h1><div class=card><form method=post><label>New Category</label><input name=name required><button class=btn>Add Category ➕</button></form></div>"
 for cid,name,n in rows:
  delete_btn='<form method=post action=/dashboard/categories/'+str(cid)+'/delete><button class="btn btn2">Remove Category 🗑️</button></form>'if not n else'<p class=muted>Remove titles first before deleting.</p>'
  h+=f"<div class=card style='margin:10px 0'><h3>{esc(name)} ({n})</h3>{delete_btn}</div>"
 return page(uid,"Categories","dashboard",h)
@web.route("/dashboard/categories/<int:cid>/delete",methods=["POST"])
def dash_category_delete(cid):
 uid=web_uid()
 if uid and dash_guard(uid,True):q("DELETE FROM log_categories WHERE id=%s AND NOT EXISTS(SELECT 1 FROM log_products p JOIN log_categories c ON lower(p.category)=lower(c.name)WHERE c.id=%s)",(cid,cid))
 return redirect("/dashboard/categories")
@web.route("/dashboard/broadcast",methods=["GET","POST"])
def dash_broadcast():
 uid=web_uid()
 if not uid:return login_page()
 if not dash_guard(uid,True):return redirect("/dashboard")
 if request.method=="POST":
  text=request.form.get("message","").strip();sent=0
  for(user_id,)in q("SELECT user_id FROM users WHERE user_id>0")or[]:
   send(user_id,text);sent+=1
  return page(uid,"Broadcast","dashboard",f"<div class=card>✅ Broadcast sent to {sent}.<a class=btn href='/dashboard'>Back</a></div>")
 h="<h1>Broadcast 📢</h1><div class=card><form method=post><label>Message</label><textarea name=message required rows=6></textarea><button class=btn>Send Broadcast</button></form></div>"
 return page(uid,"Broadcast","dashboard",h)
@web.route("/paystack/callback")
def pay_cb():
 ref=request.args.get("reference")or request.args.get("trxref")
 if ref:verify(ref)
 return"Payment received. Return to Telegram."
@web.route("/paystack/webhook",methods=["POST"])
def pay_hook():
 sig=request.headers.get("x-paystack-signature","");raw=request.get_data()
 if not PAY or not hmac.compare_digest(hmac.new(PAY.encode(),raw,hashlib.sha512).hexdigest(),sig):return"bad signature",401
 d=request.get_json(silent=True)or{}
 if d.get("event")=="charge.success":verify(d["data"]["reference"])
 return"ok"
def main():
 init();support_init()
 threading.Thread(target=lambda:web.run(host="0.0.0.0",port=int(os.getenv("PORT","10000"))),daemon=True).start()
 threading.Thread(target=low_loop,daemon=True).start();threading.Thread(target=payout_loop,daemon=True).start()
 threading.Thread(target=countries,daemon=True).start();threading.Thread(target=services,daemon=True).start();threading.Thread(target=suj_test_print,daemon=True).start()
 app=Application.builder().token(TOKEN).concurrent_updates(True).build()
 app.add_handler(CommandHandler("start",start));app.add_handler(CommandHandler("approve_vendor",approve_cmd));app.add_handler(CommandHandler("add_coadmin",coadmin_cmd))
 app.add_handler(CallbackQueryHandler(cb));app.add_handler(MessageHandler((filters.TEXT|filters.PHOTO|filters.VIDEO)&~filters.COMMAND,msg));app.add_error_handler(err)
 print("BOT STARTED",flush=True);app.run_polling(drop_pending_updates=True)
if __name__=="__main__":main()
