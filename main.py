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
WEB_SECRET=env("WEB_SECRET","SESSION_SECRET") or secrets.token_hex(32)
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
 cols={"users":"username TEXT,balance BIGINT DEFAULT 0,spent BIGINT DEFAULT 0,ref_by BIGINT,ref_paid BOOLEAN DEFAULT FALSE,banned BOOLEAN DEFAULT FALSE,restricted BOOLEAN DEFAULT FALSE,restrict_until TEXT,email TEXT,password_hash TEXT",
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
 v=f();_=[CACHE.__setitem__(k,(time.time(),v))]if v else[];return v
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
 return cached(f"price:{country}:{product}",f,900)
def num_opts(country,product):
 man=q("SELECT server,price FROM number_prices WHERE lower(country)=%s AND lower(platform)=%s ORDER BY price",(country,product))
 if man:return[(s,int(p))for s,p in man],[]
 seen=set();u=[]
 for c,op in prices(country,product):
  if c not in seen:u.append((c,op));seen.add(c)
 picks=u if len(u)<=3 else[u[0],u[len(u)//2],u[-1]]
 ps=[]
 for i,(c,op) in enumerate(picks):ps.append(max(sim_price(c),[500,900,1400][i],int(c*setting("FIVESIM_RATE"))+[300,500,700][i],ps[-1]+200 if ps else 0))
 return[(f"server {i+1}",ps[i])for i in range(len(picks))],[op for c,op in picks]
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
PLAT_ICON={
 "Instagram":"https://cdn.simpleicons.org/instagram",
 "TikTok":"https://cdn.simpleicons.org/tiktok/ffffff",
 "WhatsApp":"https://cdn.simpleicons.org/whatsapp",
 "Telegram":"https://cdn.simpleicons.org/telegram",
 "Facebook":"https://cdn.simpleicons.org/facebook",
 "YouTube":"https://cdn.simpleicons.org/youtube",
 "Twitter":"https://cdn.simpleicons.org/x/ffffff",
 "Spotify":"https://cdn.simpleicons.org/spotify",
 "Snapchat":"https://cdn.simpleicons.org/snapchat",
 "Discord":"https://cdn.simpleicons.org/discord",
}
SVC_ICON={
 "shopee":"https://cdn.simpleicons.org/shopee",
 "kick":"https://cdn.simpleicons.org/kick",
 "linkedin":"https://www.google.com/s2/favicons?domain=linkedin.com&sz=64",
 "coinmarketcap":"https://www.google.com/s2/favicons?domain=coinmarketcap.com&sz=64",
 "twitch":"https://cdn.simpleicons.org/twitch",
 "pinterest":"https://cdn.simpleicons.org/pinterest",
 "reddit":"https://cdn.simpleicons.org/reddit",
 "soundcloud":"https://cdn.simpleicons.org/soundcloud",
 "threads":"https://cdn.simpleicons.org/threads/ffffff",
 "google":"https://cdn.simpleicons.org/google",
 "trustpilot":"https://cdn.simpleicons.org/trustpilot",
 "quora":"https://cdn.simpleicons.org/quora",
 "medium":"https://cdn.simpleicons.org/medium/ffffff",
 "vimeo":"https://cdn.simpleicons.org/vimeo",
 "dailymotion":"https://cdn.simpleicons.org/dailymotion",
 "tumblr":"https://cdn.simpleicons.org/tumblr",
 "vk":"https://cdn.simpleicons.org/vk",
 "twitch.tv":"https://cdn.simpleicons.org/twitch",
 "onlyfans":"https://cdn.simpleicons.org/onlyfans",
 "patreon":"https://cdn.simpleicons.org/patreon",
 "github":"https://cdn.simpleicons.org/github/ffffff",
 "apple":"https://cdn.simpleicons.org/apple/ffffff",
 "amazon":"https://www.google.com/s2/favicons?domain=amazon.com&sz=64",
 "netflix":"https://cdn.simpleicons.org/netflix",
 "binance":"https://cdn.simpleicons.org/binance",
 "opensea":"https://cdn.simpleicons.org/opensea",
 "whatsapp":"https://cdn.simpleicons.org/whatsapp",
 "telegram":"https://cdn.simpleicons.org/telegram",
 "facebook":"https://cdn.simpleicons.org/facebook",
 "instagram":"https://cdn.simpleicons.org/instagram",
 "signal":"https://cdn.simpleicons.org/signal",
 "gmail":"https://cdn.simpleicons.org/gmail",
 "youtube":"https://cdn.simpleicons.org/youtube",
 "tiktok":"https://cdn.simpleicons.org/tiktok/ffffff",
 "twitter":"https://cdn.simpleicons.org/x/ffffff",
 "discord":"https://cdn.simpleicons.org/discord",
 "snapchat":"https://cdn.simpleicons.org/snapchat",
 "microsoft":"https://www.google.com/s2/favicons?domain=microsoft.com&sz=64",
 "paypal":"https://cdn.simpleicons.org/paypal",
 "uber":"https://cdn.simpleicons.org/uber/ffffff",
 "linkedin":"https://www.google.com/s2/favicons?domain=linkedin.com&sz=64",
 "spotify":"https://cdn.simpleicons.org/spotify",
 "likee":"https://www.google.com/s2/favicons?domain=likee.video&sz=64",
 "rumble":"https://cdn.simpleicons.org/rumble",
 "kwai":"https://www.google.com/s2/favicons?domain=kwai.com&sz=64",
 "bigo":"https://www.google.com/s2/favicons?domain=bigo.tv&sz=64",
 "viber":"https://cdn.simpleicons.org/viber",
 "skype":"https://cdn.simpleicons.org/skype",
}
def icon_box(url,letter,size=28):
 box=(f"display:inline-flex;align-items:center;justify-content:center;"
      f"width:{size}px;height:{size}px;min-width:{size}px;border-radius:50%;"
      f"background:#1c1c26;border:1px solid #2a2a35;overflow:hidden;flex:none;color:#ffd54a;font-weight:900")
 if url:
  return (f"<span style='{box}'>"
          f"<img src='{url}' width='{size-12}' height='{size-12}' "
          f"alt='' loading='lazy' onerror=\"this.outerHTML='{esc(letter)}'\">"
          f"</span>")
 return (f"<span style='{box};color:#ffd54a;font-weight:900;"
         f"font-size:{size//2}px'>{esc(letter)}</span>")
def plat_icon(p,size=28):
 return icon_box(PLAT_ICON.get(p),(p or "?")[:1].upper(),size)
def svc_icon(name,plat="",size=28):
 t=(name or "").lower()
 for k,url in SVC_ICON.items():
  if k in t:
   return icon_box(url,k[:1].upper(),size)
 if plat and plat!="Other":
  return plat_icon(plat,size)
 first=(name or "?").strip()[:1].upper()
 return icon_box(None,first,size)
def sim_price(cost):return int(math.ceil(float(cost)*setting("FIVESIM_RATE")*(1+setting("FIVESIM_MARKUP")/100)))  # 5sim: cost($) x rate + markup %
def bcoef():return setting("GLOBERBOOST_RATE")*(1+setting("GLOBERBOOST_MARKUP")/100)/1000  # GloberBoost: ₦ per unit for $1/1k rate
def bprice(rate,qty):
 c=float(rate)*qty*setting("GLOBERBOOST_RATE")/1000
 floor=150 if c<200 else 300
 profit=max(floor,c*setting("GLOBERBOOST_MARKUP")/100)
 return math.ceil(c+profit)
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
  r=requests.get(path if path.startswith("http") else f"{SUJ}{path}",headers=SUJH,timeout=20)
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
   st=_pick(p,"available_stock","stock_count","stock_quantity","inventory_count","available_quantity","quantity_available","remaining_stock","stock_available","units_available","available_units","inventory","remaining","units","stock","quantity","qty","available_count","in_stock_count","count","available","in_stock")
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
  x["price"]=int(math.ceil(max(p["cost"]*rate*(1+pct/100),p["cost"]*rate+400)/10)*10)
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
  urls=["https://api.sujanlogsmarketplace.com/reseller/v1/products/%s/stock"%quote(str(pid),safe=''),"https://api.sujanlogsmarketplace.com/api/v1/products/%s/stock"%quote(str(pid),safe='')]+[(f"{SUJ}/products/{quote(str(pid),safe='')}/{s}").rstrip("/") for s in("stock","previews","preview","options","inventory","accounts","stocks","items","logs","inventory-items","stock-options","available-stock","public-previews","")]
  def one(u):
   try:
    r=requests.get(u,headers=SUJH,timeout=8);print("SUJAN STOCK TRY",u,r.status_code,flush=True)
    d=r.json()if r.status_code==200 else{};o=suj_parse_stock(d);c=suj_stock_count(d)or 0;return o or[(f"next:{i}",f"#ITEM-{i}",f"Live Stock Account #{i}")for i in range(1,min(c,50)+1)]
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
 sel=list(dict.fromkeys(str(x).strip()[:80]for x in(sel or[])if str(x).strip()))[:50];qty=len(sel)if sel and all(x.startswith("next:")for x in sel)else qty;sel=[]if sel and all(x.startswith("next:")for x in sel)else sel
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
  if not det:
   q("UPDATE log_stock SET status='api_check',api_response=%s,external_id=%s WHERE id=%s",(raw,str(ext or""),oid))
   if sid:send(sid,f"⚠️ SUJAN ORDER NEEDS CHECK\nOrder ID: {ext or oid}\n{p['cat']} | {p['title']}\nBuyer: @{uname} ({uid}) paid ₦{price:,}\nSujan did not return clear log details. Check Sujan, then deliver or refund in admin.")
   return False,"⏳ Your order is being confirmed. If it fails, admin will refund you.",None,p,None
  q("UPDATE log_stock SET status='sold',details=%s,api_response=%s,external_id=%s WHERE id=%s",(det,raw,str(ext or""),oid))
  if sid:send(sid,f"🔌 API LOG SALE\nOrder ID: {ext or oid}\n{p['cat']} | {p['title']}\nBuyer: @{uname} ({uid})\nSold: ₦{price:,} • Cost: ₦{p['cost']*(setting('SUJAN_RATE')or 1):,.0f}\nProfit: ₦{price-p['cost']*(setting('SUJAN_RATE')or 1):,.0f}")
  return True,"✅ Log Purchased",det,p,str(ext or oid)
 finally:LOCKS.discard(key)
def catcb(c):
 s="logcat:"+str(c)
 return s if len(s.encode())<=64 else"logch:"+hashlib.md5(str(c).lower().encode()).hexdigest()[:12]
API_KEYS=[("BOT_TOKEN",TOKEN,"Telegram bot"),("DATABASE_URL",DB,"Database"),("PAYSTACK_SECRET_KEY",PAY,"Wallet funding (Paystack)"),("FIVESIM_API_KEY",SIMK,"Numbers (5sim)"),("GLOBERBOOST_API_KEY",GLOBEK,"Boost (GloberBoost)"),("SUJAN_API_KEY",SUJK,"Sujan API logs")]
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
   if amt<=0 or d["data"].get("currency")!="NGN":return False
   done=q("UPDATE payments SET status='success',amount=%s WHERE ref=%s AND status<>'success' RETURNING user_id",(amt,ref),1)
   if not done:return True
   credit(r[0],amt,"Paystack funding")
   notify_user(r[0],"💰 Wallet funded",f"Wallet received ₦{amt:,}. New balance ₦{bal(r[0])[0]:,}","/wallet")
   if amt>=100:ref_bonus(r[0])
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
  if not r or r[2]=="paid":await qq.message.reply_text("Already paid");return
  q("UPDATE payouts SET status='paid'WHERE id=%s",(pid,));await qq.edit_message_text(f"✅ Payout Paid\nPayout ID: {pid}\nAmount: ₦{r[1]:,}");send(r[0],f"✅ Payment Done\nPayout ID: {pid}\nAmount: ₦{r[1]:,}")
 elif d.startswith("payouts:"):
    if not is_super(u):
        await qq.message.reply_text("Only super admin")
        return
    page = int(d.split(":")[1])
    rows = q("SELECT p.id,p.owner_id,p.role,p.sale_price,p.percent,p.amount,p.status,p.due_at,p.order_details,p.created_at,v.full_name,COALESCE(v.username,uu.username),v.bank_name,v.account_number,v.account_name FROM payouts p LEFT JOIN vendors v ON v.user_id=p.owner_id LEFT JOIN users uu ON uu.user_id=p.owner_id WHERE p.status!='paid' ORDER BY p.due_at ASC,p.id")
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
  t=q("SELECT COUNT(*),COALESCE(SUM(sale_price),0),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s",(u.id,),1);p=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status='paid'",(u.id,),1);pend=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status!='paid'",(u.id,),1)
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
import traceback
@web.errorhandler(500)
def _err500(e):
 print("WEB CRASH",request.path,traceback.format_exc(),flush=True)
 return "<div style='font-family:sans-serif;padding:20px'><h2>Something went wrong 😭</h2><p>Try again, or go back.</p><a href='/'>Back to Shop</a></div>",500
def web_sig(uid,exp):return hmac.new(WEB_SECRET.encode(),f"{uid}.{exp}".encode(),hashlib.sha256).hexdigest()
def web_uid():
 c=request.cookies.get("dleo_uid","")
 try:
  uid,exp,sig=c.split(".",2);uid=int(uid);exp=int(exp)
  return uid if exp>time.time()and hmac.compare_digest(sig,web_sig(uid,exp)) else None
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
CSS="*{box-sizing:border-box}body{font-family:Inter,system-ui,sans-serif;background:#09090d;color:#fff;margin:0;padding:18px 16px 96px}a{color:inherit;text-decoration:none}.top{display:flex;justify-content:space-between;align-items:center;max-width:760px;margin:auto}.logo{font-size:21px;font-weight:900;letter-spacing:.5px}.logo b{color:#ffd54a}.bal{background:#17171f;border:1px solid #2a2a35;padding:9px 13px;border-radius:999px;font-weight:800;color:#ffd54a}.wrap{max-width:760px;margin:auto}h1{font-size:28px;margin:22px 0 6px}.sub{color:#a7a7b3;margin:0 0 18px}.hero{background:linear-gradient(135deg,#ffd54a,#ffd54a);color:#09090d;border-radius:22px;padding:20px;margin:16px 0}.hero small{font-weight:700;opacity:.75}.hero strong{display:block;font-size:34px;margin:4px 0}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.card{background:#14141b;border:1px solid #24242f;border-radius:18px;padding:16px}.card h3{margin:8px 0;font-size:16px;line-height:1.35}.muted{color:#a7a7b3;font-size:13px}.price{font-size:19px;font-weight:900;color:#ffd54a}.btn{display:block;width:100%;text-align:center;background:#ffd54a;color:#09090d;border:0;padding:13px;border-radius:13px;font-weight:900;font-size:15px;cursor:pointer;margin-top:12px}.btn2{background:#22222c;color:#fff}.chip{display:inline-block;padding:9px 14px;margin:0 6px 8px 0;background:#17171f;border:1px solid #2a2a35;border-radius:999px;font-weight:700}.chip.on{background:#ffd54a;color:#09090d;border-color:#ffd54a}input,select,textarea{width:100%;background:#14141b;color:#fff;border:1px solid #2a2a35;border-radius:14px;padding:14px;font-size:16px;margin:8px 0}label{font-weight:800;font-size:14px}.row{display:flex;justify-content:space-between;gap:12px;align-items:center}.list{display:block;background:#14141b;border:1px solid #24242f;border-radius:16px;padding:15px;margin:10px 0}.tag{font-size:11px;font-weight:900;letter-spacing:.6px;text-transform:uppercase;color:#ffd54a}.ok{color:#ffd54a}.bad{color:#ffffff}pre{white-space:pre-wrap;word-break:break-word;background:#0f0f14;border:1px solid #2a2a35;padding:14px;border-radius:14px}.nav{position:fixed;left:12px;right:12px;bottom:12px;max-width:760px;margin:auto;background:rgba(20,20,27,.96);border:1px solid #2a2a35;border-radius:22px;display:flex;padding:8px;z-index:9}.nav a{flex:1;text-align:center;color:#a7a7b3;font-size:11px;font-weight:800;padding:7px 2px;border-radius:15px}.nav span{display:block;font-size:20px;line-height:1.1}.nav a.on{background:#ffd54a;color:#09090d}@media(max-width:520px){.grid{grid-template-columns:1fr 1fr;gap:10px}.card{padding:13px}}"
CSS+=".grid{align-items:stretch}.grid>.card{display:flex;flex-direction:column;min-width:0;height:100%}.grid>.card h3{overflow-wrap:anywhere;word-break:break-word}.grid>.card>:last-child{margin-top:auto}.grid>.card>:nth-last-child(2){margin-bottom:12px}.btn,.chip,.sbtn,.nav a,.dbtn,.list,button{touch-action:manipulation;-webkit-user-select:none;user-select:none;transition:transform .08s,opacity .08s}.btn:active,.chip:active,.sbtn:active,.nav a:active,.dbtn:active,a.list:active,button:active{transform:scale(.97);opacity:.85}.btn.busy,.sbtn.busy{pointer-events:none;opacity:.75;position:relative}.btn.busy:after{content:'';display:inline-block;width:14px;height:14px;margin-left:8px;vertical-align:-2px;border:2px solid currentColor;border-right-color:transparent;border-radius:50%;animation:spin .6s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}#topbar{position:fixed;top:0;left:0;height:3px;width:0;background:#ffd54a;z-index:999;transition:width .25s}.pick{display:flex;gap:10px;align-items:flex-start;margin:8px 0;cursor:pointer;border-color:#24242f}.pick.on{border-color:#ffd54a;background:#14141b;box-shadow:0 0 0 1px #ffd54a inset}.pick input{width:22px;height:22px;flex:none;margin:2px 0 0;accent-color:#ffd54a}.pbody{flex:1;min-width:0}.prow{display:flex;justify-content:space-between;gap:8px;align-items:center}.pnext{background:#ffd54a;color:#09090d;font-size:11px;font-weight:900;border-radius:999px;padding:3px 8px;flex:none}.pav{color:#a7a7b3;font-size:12px;flex:none}.pdet{white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word;color:#d4d4dc;font-size:13px;line-height:1.55;margin-top:6px}.plink{color:#ffd54a;text-decoration:underline}.pbar{position:sticky;bottom:84px;background:#14141b;border:1px solid #2a2a35;border-radius:16px;padding:12px;margin-top:10px;z-index:5}body:has(.pbar) .fab{bottom:200px}.qrow{display:flex;gap:8px;align-items:center}.qrow input{text-align:center;margin:8px 0}.qb{width:56px;flex:none;margin:0}.rex{color:#d4d4dc;background:#09090d;border:1px solid #24242f;border-radius:14px;padding:12px;font-size:14px;margin:10px 0 0}"
FONT="<link rel=preconnect href='https://fonts.googleapis.com'><link href='https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800;900&display=swap' rel=stylesheet>"
FAST_JS="""<script>(function(){
var cache={},busy=false;
function sameLayout(d){return !!document.querySelector('.mnav')===!!d.querySelector('.mnav')}
function ok(u){
 if(u.origin!==location.origin)return false;
 if(u.search.indexOf('login=')>=0)return false;
 if(/^\\/(login|logout|static)(\\/|$)/.test(u.pathname))return false;
 if(/\\.(png|jpg|jpeg|gif|svg|ico|css|js|json|txt|pdf|zip)$/i.test(u.pathname))return false;
 return true;
}
function bar(on){var b=document.getElementById('topbar');if(!b){b=document.createElement('div');b.id='topbar';b.style.cssText='position:fixed;top:0;left:0;height:3px;background:#ffd54a;z-index:999;transition:width .25s;width:0';document.body.appendChild(b)}b.style.width=on?'75%':'0'}
function runScripts(root){
 root.querySelectorAll('script').forEach(function(s){
  var n=document.createElement('script');
  if(s.src)n.src=s.src;else n.textContent=s.textContent;
  s.replaceWith(n);
 });
}
function show(html,url,push){
 var d=new DOMParser().parseFromString(html,'text/html');
 var nm=d.querySelector('main.wrap'),om=document.querySelector('main.wrap');
 if(!nm||!om||!sameLayout(d)){location.href=url;return}
 om.innerHTML=nm.innerHTML;
 document.title=d.title;
 var nb=d.querySelector('.bal'),ob=document.querySelector('.bal');
 if(nb&&ob){ob.innerHTML=nb.innerHTML;ob.href=nb.href}
 var nn=d.querySelectorAll('.nav a'),on=document.querySelectorAll('.nav a');
 on.forEach(function(a,i){if(nn[i])a.className=nn[i].className});
 runScripts(om);
 if(push)history.pushState(null,'',url);
 window.scrollTo(0,0);
}
function load(url,push){
 if(busy)return;busy=true;bar(true);
 var c=cache[url];
 if(c&&Date.now()-c.t<15000){show(c.h,url,push);busy=false;bar(false);return}
 fetch(url,{credentials:'same-origin',headers:{'X-Requested-With':'fetch'}})
 .then(function(r){return r.text()})
 .then(function(h){cache[url]={h:h,t:Date.now()};show(h,url,push)})
 .catch(function(){location.href=url})
 .finally(function(){busy=false;bar(false)});
}
function pre(a){
 try{
  var u=new URL(a.href,location.href);
  if(!ok(u)||cache[u.href]||u.href===location.href)return;
  fetch(u.href,{credentials:'same-origin'}).then(function(r){return r.text()}).then(function(h){cache[u.href]={h:h,t:Date.now()}}).catch(function(){});
 }catch(e){}
}
document.addEventListener('touchstart',function(e){var a=e.target.closest&&e.target.closest('a[href]');if(a)pre(a)},{passive:true,capture:true});
document.addEventListener('mouseover',function(e){var a=e.target.closest&&e.target.closest('a[href]');if(a)pre(a)},{passive:true});
document.addEventListener('click',function(e){
 if(e.defaultPrevented||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
 var a=e.target.closest&&e.target.closest('a[href]');
 if(!a||a.target==='_blank'||a.hasAttribute('download'))return;
 var href=a.getAttribute('href');
 if(!href||href.charAt(0)==='#'||href.indexOf('javascript')===0)return;
 var u;try{u=new URL(a.href,location.href)}catch(x){return}
 if(!ok(u))return;
 if(u.href===location.href){e.preventDefault();window.scrollTo({top:0,behavior:'smooth'});return}
 e.preventDefault();
 load(u.href,true);
});
window.addEventListener('popstate',function(){load(location.href,false)});
document.addEventListener('submit',function(e){
 var f=e.target;if(e.defaultPrevented)return;
 if((f.getAttribute('method')||'get').toLowerCase()!=='get')return;
 var u=new URL(f.action||location.href,location.href);
 new FormData(f).forEach(function(v,k){u.searchParams.set(k,v)});
 if(!ok(u))return;
 e.preventDefault();load(u.href,true);
});
window.addEventListener('pageshow',function(){bar(false)});
var idle=window.requestIdleCallback||function(f){setTimeout(f,800)};
idle(function(){document.querySelectorAll('.nav a[href],.mnav a[href],.snav a[href],.chip[href],.acts a[href]').forEach(pre)});
})();</script>"""
LOGO="/static/icon.png.PNG"
CSS+="body{accent-color:#ffd54a;-webkit-tap-highlight-color:transparent}button,input,select,textarea{font-family:inherit}:focus{outline:none}:focus-visible{outline:2px solid #ffd54a;outline-offset:2px}input:focus,select:focus,textarea:focus{border-color:#ffd54a}a{color:inherit}summary{color:#a7a7b3}[hidden]{display:none!important}.ghost{background:transparent;color:#fff;border:1px solid #2a2a35}.chip{color:#fff;cursor:pointer;font-size:14px}.chip.on{color:#09090d}.cats{display:flex;flex-wrap:nowrap;gap:8px;overflow-x:auto;scrollbar-width:none;-webkit-overflow-scrolling:touch;padding:2px 0 10px;margin:4px 0 6px}.cats::-webkit-scrollbar{display:none}.cats .chip{flex:none;white-space:nowrap;margin:0}.back{margin:14px 0 4px}.dgrid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:12px 0}.dbtn{position:relative;display:flex;flex-direction:column;justify-content:center;gap:6px;min-height:104px;padding:16px 14px;background:#14141b;border:1px solid #24242f;border-radius:20px;color:#fff;text-decoration:none}.dbtn .de{font-size:30px;line-height:1}.dbtn b{font-size:15px;color:#fff}.dbtn small{color:#a7a7b3;font-size:12px}.dbtn:active{border-color:#ffd54a}.dbtn i{position:absolute;top:10px;right:10px;min-width:22px;height:22px;padding:0 6px;border-radius:11px;background:#ffd54a;color:#09090d;font-style:normal;font-size:12px;font-weight:900;display:flex;align-items:center;justify-content:center}.sec{font-size:13px;font-weight:900;letter-spacing:.6px;text-transform:uppercase;color:#a7a7b3;margin:20px 0 4px}.fab{position:fixed;right:16px;bottom:96px;z-index:10;width:58px;height:58px;display:flex;align-items:center;justify-content:center;background:#ffd54a;color:#09090d;border-radius:50%;font-size:26px;box-shadow:0 8px 24px rgba(0,0,0,.45);text-decoration:none}.fab i{position:absolute;top:-4px;right:-4px;min-width:22px;height:22px;padding:0 6px;border-radius:11px;background:#09090d;color:#ffd54a;border:2px solid #ffd54a;font-style:normal;font-size:11px;font-weight:900;display:flex;align-items:center;justify-content:center}"
# login card (popup)
CSS+=".lm{display:none;position:fixed;inset:0;z-index:100;align-items:center;justify-content:center;padding:16px}.lm.open{display:flex}.lmback{position:absolute;inset:0;background:rgba(0,0,0,.78)}.lmcard{position:relative;width:100%;max-width:420px;max-height:92vh;overflow:auto;background:#14141b;border:1px solid #2a2a35;border-radius:22px;padding:22px 18px 18px;color:#fff}.lmx{position:absolute;top:10px;right:10px;width:36px;height:36px;border-radius:50%;border:0;background:#22222c;color:#fff;font-size:22px;line-height:1;cursor:pointer}.lmlogo{display:block;width:64px;height:64px;border-radius:50%;object-fit:cover;margin:0 auto 6px;background:#ffd54a}.lmh{text-align:center;margin:4px 0 0;font-size:22px;color:#fff}.lmh b{color:#ffd54a}.lmsub{text-align:center;color:#a7a7b3;margin:4px 0 14px;font-size:14px}.lmerr{background:rgba(255,255,255,.12);color:#ffffff;border-radius:12px;padding:10px 12px;font-size:14px;margin-bottom:10px}.lmtabs{display:flex;gap:6px;background:#09090d;border:1px solid #24242f;border-radius:14px;padding:4px;margin-bottom:6px}.lmtabs button{flex:1;border:0;border-radius:11px;padding:10px;background:transparent;color:#a7a7b3;font-weight:800;font-size:14px;cursor:pointer}.lmtabs button.on{background:#ffd54a;color:#09090d}.lmor{display:flex;align-items:center;gap:10px;color:#6b6b78;font-size:12px;margin:14px 0 4px}.lmor:before,.lmor:after{content:'';flex:1;height:1px;background:#2a2a35}.lmtg{display:block;text-align:center;background:#22222c;color:#fff;border:1px solid #ffd54a;padding:13px;border-radius:13px;font-weight:900;margin-top:8px;text-decoration:none}.lmnote{color:#a7a7b3;font-size:12px;text-align:center;margin:10px 0 0}"
# WhatsApp-style support (logo colours only)
CSS+=".clist{margin-top:8px}.citem{display:flex;gap:12px;align-items:center;padding:12px 4px;border-bottom:1px solid #1c1c25;color:#fff;text-decoration:none}.cav{width:50px;height:50px;border-radius:50%;object-fit:cover;flex:none;background:#ffd54a}.cav2{display:flex;align-items:center;justify-content:center;background:#2a2a35;color:#fff;font-weight:900;font-size:20px}.cmid{flex:1;min-width:0}.crow{display:flex;justify-content:space-between;align-items:center;gap:8px}.crow b{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#fff}.crow time{color:#a7a7b3;font-size:12px;flex:none}.citem.unread time{color:#ffd54a;font-weight:800}.cprev{color:#a7a7b3;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}.cbadge{flex:none;min-width:22px;height:22px;border-radius:11px;background:#ffd54a;color:#09090d;font-style:normal;font-size:12px;font-weight:900;display:flex;align-items:center;justify-content:center;padding:0 6px}.cst{display:inline-block;font-size:10px;font-weight:900;text-transform:uppercase;letter-spacing:.5px;padding:2px 8px;border-radius:999px;margin:4px 4px 0 0;background:#22222c;color:#c9c9d3}.cst-open{background:rgba(255,213,74,.14);color:#ffd54a}.cst-closed{background:#22222c;color:#a7a7b3}"
CSS+=".chatbody{margin:0;background:#0b0b10}.chat{display:flex;flex-direction:column;height:100dvh;max-width:760px;margin:0 auto}.chead{display:flex;align-items:center;gap:10px;padding:10px 12px;background:#14141b;border-bottom:1px solid #23232e;flex:none}.cback{color:#fff;text-decoration:none;font-size:24px;padding:4px 8px}.chav{width:42px;height:42px;border-radius:50%;object-fit:cover;flex:none;background:#ffd54a}.chav2{display:flex;align-items:center;justify-content:center;background:#2a2a35;color:#fff;font-weight:900;font-size:18px}.cname{flex:1;min-width:0}.cname b{display:block;color:#fff;font-size:16px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.cname small{display:block;color:#a7a7b3;font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.cacts{display:flex;gap:6px}.cact{background:#22222c;color:#fff;border:0;border-radius:10px;padding:8px 10px;text-decoration:none;font-weight:800}.cmsgs{flex:1;overflow-y:auto;padding:14px 12px;display:flex;flex-direction:column;gap:8px}.cempty{color:#a7a7b3;text-align:center;margin:auto}.cday{text-align:center}.cday span{background:#22222c;color:#c9c9d3;font-size:11px;padding:4px 10px;border-radius:999px}.crow2{display:flex;gap:8px;align-items:flex-end}.crow2.mine{justify-content:flex-end}.bav{width:30px;height:30px;border-radius:50%;object-fit:cover;flex:none;background:#ffd54a}.bav2{display:flex;align-items:center;justify-content:center;background:#2a2a35;color:#fff;font-weight:900}.bub{max-width:78%;padding:9px 12px;border-radius:16px;color:#fff}.b-adm{background:#1e1e28;border-bottom-left-radius:4px}.b-usr{background:#ffd54a;color:#09090d;border-bottom-right-radius:4px}.bname{font-size:12px;font-weight:900;color:#ffd54a;margin-bottom:3px}.btxt{white-space:pre-wrap;word-break:break-word;font-size:15px;line-height:1.4}.bmeta{text-align:right;font-size:11px;opacity:.65;margin-top:4px}.tick.read{color:#1da1f2}.ccomp{display:flex;gap:8px;align-items:flex-end;padding:10px;background:#14141b;border-top:1px solid #23232e;flex:none}.ccomp textarea{flex:1;min-width:0;background:#22222c;border:0;border-radius:22px;color:#fff;padding:12px 16px;font-size:16px;resize:none;max-height:120px}.csend{width:46px;height:46px;border-radius:50%;border:0;background:#ffd54a;flex:none;display:flex;align-items:center;justify-content:center;cursor:pointer}"
CSS+=".pt{margin:14px 0 2px;font-size:28px}.pt+.sub{margin:0 0 12px;color:#a9aaad}.wbal{display:flex;justify-content:space-between;align-items:flex-end;gap:10px;background:linear-gradient(135deg,#1c1c1c,#0b0b0b);border:1px solid #ffb800;border-radius:16px;padding:14px 16px;margin:0 0 14px}.wbal small{display:block;color:#a9aaad;font-size:12px}.wbal strong{display:block;font-size:28px;color:#fff}.wbal .wsp{text-align:right}.wbal .wsp b{color:#fff;font-size:14px}.wh{font-size:16px;margin:14px 0 8px;color:#fff}.wchips{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin:0 0 8px}.wchips button{background:#121212;border:1px solid #2c2c2c;color:#fff;border-radius:10px;padding:9px 2px;font-weight:800;font-size:13px;cursor:pointer}.wchips button.on{background:#ffb800;border-color:#ffb800;color:#050505}.amtin{display:flex;align-items:center;gap:6px;background:#121212;border:1px solid #2c2c2c;border-radius:10px;padding:0 10px;margin:0 0 8px}.amtin span{color:#ffb800;font-weight:800}.amtin input{flex:1;min-width:0;background:none;border:0;color:#fff;padding:11px 2px;font-size:15px}.amtin em{color:#6b6c70;font-style:normal;font-size:12px}.wsc{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:14px 0 4px}.wsc a{display:flex;flex-direction:column;align-items:center;gap:6px;background:#121212;border:1px solid #262626;border-radius:14px;padding:12px 4px;font-size:12.5px;font-weight:700;color:#fff;text-decoration:none}"
LOGIN_MODAL="""<div id=loginmodal class=lm><div class=lmback onclick='closeLogin()'></div><div class=lmcard role=dialog aria-modal=true aria-label='Log in'><button type=button class=lmx onclick='closeLogin()' aria-label=Close>&times;</button><img class=lmlogo src='/static/icon.png.PNG' alt='DLEO PLUG'><h2 class=lmh>DLEO <b>PLUG</b></h2><p class=lmsub>Log in to continue. You'll come right back here.</p><p class=lmnote style='background:#17212b;border:1px solid #2b5278;border-radius:10px;padding:10px;text-align:center'>✈️ <b>Recommended:</b> Sign up or log in with Telegram for faster access and to keep the same account and wallet on the bot and website.</p><div class=lmerr id=lmerr hidden></div><div class=lmtabs><button type=button id=tab-login class=on onclick="lmTab('login')">Log In</button><button type=button id=tab-register onclick="lmTab('register')">Create Account</button></div><form id=lm-login method=post action='/email-login'><input type=hidden name=next class=lmnext value='/'><label>Email</label><input type=email name=email required autocomplete=email><label>Password</label><input type=password name=password required autocomplete=current-password><button class=btn>Log In</button></form><form id=lm-register method=post action='/register' hidden><input type=hidden name=next class=lmnext value='/'><label>Username</label><input name=username required autocomplete=username maxlength=32><label>Email</label><input type=email name=email required autocomplete=email><label>Password</label><input type=password name=password required minlength=6 autocomplete=new-password><button class=btn>Create Account</button></form><div class=lmor><span>or</span></div><a class=lmtg href='https://t.me/dLeoShopBot?start=weblogin' target=_blank rel=noopener onclick='lmTg()'>✈️ Continue with Telegram</a><p class=lmnote>The bot opens and sends you a 🌐 Open Website button. Tap it to log in with the same Telegram account and wallet.</p></div></div>"""
CSS+=".payc{background:#121212;border:1px solid #262626;border-radius:14px;padding:12px;margin:8px 0;font-size:13px}.payc h3{font-size:15px;margin:6px 0 1px}.payc .muted{font-size:12px}.payr{display:flex;justify-content:space-between;gap:12px;padding:6px 0;border-top:1px solid #1e1e1e}.payr span{color:#8b8c90;flex:none}.payr b{text-align:right;word-break:break-word;font-weight:700}.payc .sbtn{width:100%;margin-top:8px}.payc .btn{margin-top:8px;padding:11px}"
AUTH_JS="""<script>
var LM_NEXT='/';
var LM_ERR={bad:'Incorrect email or password.',invalid:'Enter a username, a valid email and a password of at least 6 characters.',taken:'That username is not available. Choose another one.',email:'An account with this email already exists. Please log in.',wait:'Too many tries. Wait 5 minutes and try again.'};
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
UNREAD_JS="<script>(function(){function u(){fetch('/support/unread',{credentials:'same-origin'}).then(function(r){return r.json()}).then(function(d){var b=document.getElementById('supbadge');if(!b)return;if(d.n>0){b.textContent=d.n>99?'99+':d.n;b.hidden=false}else{b.hidden=true}}).catch(function(){})}u();setInterval(u,8000)})()</script>"
def fab_html(uid,href="/support"):
 if not uid:return f"<a class=fab href='{href}' aria-label=Support>🎧</a>"
 return f"<a class=fab href='{href}' aria-label=Support>🎧<i id=supbadge hidden></i></a>"+UNREAD_JS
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
SEO="<meta name='msvalidate.01' content='83A777FAD099AED75BFC62BD008E0CEC'><link rel='canonical' href='https://dleoplug.com.ng/'><link rel='canonical' href='https://dleoplug.com.ng/'><meta property='og:site_name' content='dLeo Plug'><meta property='og:title' content='dLeo Plug'><meta property='og:url' content='https://dleoplug.com.ng/'><script type='application/ld+json'>{\"@context\":\"https://schema.org\",\"@type\":\"Organization\",\"name\":\"dLeo Plug\",\"url\":\"https://dleoplug.com.ng/\",\"logo\":\"https://dleoplug.com.ng/icon-192.png\",\"sameAs\":[\"https://t.me/dLeoShopBot\"]}</script>"
def page(uid,title,active,body):
 b,s=bal(uid)if uid else(0,0)
 nav="".join(f"<a class='{'on'if active==k else''}' href='{u}'><span>{i}</span>{t}</a>"for k,u,i,t in[("home","/","🏠","Home"),("numbers","/numbers","📞","Numbers"),("boost","/boost","🚀","Boost"),("wallet","/wallet","💰","Wallet"),("profile","/profile","👤","Profile")])
 css=CSS
 support=""if active=="support"else fab_html(uid)
 pill=f"<a class=bal href='/wallet'>₦{b:,}</a>"if uid else"<a class=bal href='/?login=1' onclick='openLogin();return false'>Log In</a>"
 modal=""if uid else LOGIN_MODAL+AUTH_JS
 n=inbox_unread(uid)if uid else 0
 bell=f"<span style='position:relative'><a class=bell href='/inbox' aria-label=Notifications>🔔{f'<i>{n if n<100 else chr(57)+chr(57)+chr(43)}</i>'if n else''}</a><div id=bellcard hidden style='position:absolute;right:0;top:48px;width:240px;z-index:99;background:#111;color:#fff;border:1px solid #ffb800;border-radius:14px;padding:14px;box-shadow:0 10px 30px rgba(0,0,0,.5)'><b>🔔 Turn on notifications</b><p style='color:#bbb;font-size:13px;margin:8px 0'>Make you no miss wallet funding, restock and support reply.</p><div style='display:flex;gap:8px'><button type=button class='sbtn y' onclick='enablePush(this);document.getElementById(\"bellcard\").hidden=true'>Turn On</button><button type=button class=sbtn onclick='localStorage.setItem(\"bellLater\",Date.now());document.getElementById(\"bellcard\").hidden=true'>Later</button></div></div></span><script>document.addEventListener('DOMContentLoaded',function(){{if(window.Notification&&Notification.permission==='default'&&Date.now()-(+localStorage.getItem('bellLater')||0)>259200000){{var c=document.getElementById('bellcard');if(c)c.hidden=false}}}})</script>"if uid else""
 return f"<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>{FONT}<link rel='manifest' href='/manifest.json'><link rel='apple-touch-icon' href='/static/icon.png.PNG'><meta name='mobile-web-app-capable' content='yes'><meta name='apple-mobile-web-app-capable' content='yes'><meta name='apple-mobile-web-app-title' content='DLEO PLUG'><meta name='apple-mobile-web-app-status-bar-style' content='black-translucent'><meta name='theme-color' content='#09090d'><meta name='description' content='Nigeria No.1 site for the cheapest logs, virtual numbers and boosting. Instant delivery. 24/7 Support. Sell as a vendor and earn 80% per sale.'><title>{title} | DLEO PLUG</title><style>{css}</style>{SEO}</head><body><div class=top><a class=logo href='/'>DLEO <b>PLUG</b></a><div style='display:flex;gap:8px;align-items:center'>{bell}{pill}</div></div><main class=wrap>{body}</main>{support}<nav class=nav>{nav}</nav>{modal}{ann_html()}{pwa_html()}{FAST_JS}</body></html>"
def pw_hash(p,salt=None):
 salt=salt or secrets.token_hex(16);return salt+"$"+hashlib.pbkdf2_hmac("sha256",p.encode(),bytes.fromhex(salt),200000).hex()
def set_login(uid,nxt="/"):
 exp=int(time.time())+2592000;resp=make_response(redirect(safe_next(nxt)));resp.set_cookie("dleo_uid",f"{uid}.{exp}.{web_sig(uid,exp)}",max_age=2592000,httponly=True,secure=True,samesite="Lax");resp.delete_cookie("dleo_next");return resp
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
 q("INSERT INTO users(user_id,username,email,password_hash,ref_by)VALUES(%s,%s,%s,%s,%s)",(uid,uname,email,pw_hash(p),refid))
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
 hero=f"<section class=hero><small>Wallet Balance</small><strong>₦{b:,}</strong><span>Total spent ₦{s:,}</span><a class=btn style='background:#09090d;color:#ffd54a' href='/wallet'>Add Funds</a></section>"if uid else"<section class=hero><small>Welcome to DLEO PLUG</small><strong style='font-size:26px'>Logs • Numbers • Boost</strong><span>Browse freely. Log in when you are ready to buy.</span><a class=btn style='background:#09090d;color:#ffd54a' href='/?login=1' onclick='openLogin();return false'>Log In / Create Account</a></section>"
 h=bc_banner()+INSTALL_BAR+hero+f"<h1>Buy Logs</h1><p class=sub>Instant delivery. Real stock, updated live.</p><input id=q placeholder='Search logs...' oninput=\"document.querySelectorAll('.item').forEach(e=>e.style.display=e.innerText.toLowerCase().includes(this.value.toLowerCase())?'':'none')\"><div class=cats><button type=button class='chip{' on'if not cat else''}' onclick=\"filterCat(this,'')\">All</button>"
 for c in cats:h+=f"<button type=button class='chip{' on'if c==cat else''}' data-cat='{esc(c)}' onclick='filterCat(this,this.dataset.cat)'>{esc(c)}</button>"
 h+="</div><div class=grid>"
 for link,c,t,pr,stk,ok in shown:
  btn=f"<a class=btn href='{link}'>View Details</a>"if ok else"<button class='btn btn2' disabled>Out of Stock</button>"
  h+=f"<article class='card item' data-cat='{esc(c)}' data-link='{link}' data-ok='{1 if ok else 0}' style='cursor:pointer'><span class=tag>{esc(c)}</span><h3>{esc(t)}</h3><div class=price>₦{pr:,}</div><div class=muted>Stock: {esc(stk if ok else 0)}</div>{btn}</article>"
 h+="</div>"if shown else"</div><div class=card>No logs available yet.</div>"
 h+="<script>function filterCat(btn,cat){document.querySelectorAll('.chip').forEach(e=>e.classList.remove('on'));btn.classList.add('on');try{btn.scrollIntoView({inline:'center',block:'nearest',behavior:'smooth'})}catch(x){};document.querySelectorAll('.item').forEach(e=>e.style.display=!cat||e.dataset.cat==cat?'':'none')}document.addEventListener('click',function(e){var card=e.target.closest('.item');if(card&&card.dataset.ok=='1'&&!e.target.closest('a'))location.href=card.dataset.link})</script>"
 h+="<section class=card style='margin-top:16px'><h2>What is dLeo Plug?</h2><p class=muted>dLeo Plug is Nigeria's online marketplace for cheap logs, virtual numbers and social media boosting, with instant delivery and 24/7 support. The official dLeo Plug website is dleoplug.com.ng. Users can fund their wallet by bank transfer, buy instantly, track orders, and sell as a vendor to earn 80% per sale.</p></section>"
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
@web.route("/sbuy/<pid>",methods=["POST"])
def web_sbuy(pid):
 uid=web_uid()
 if not uid:return need_login()
 if flags(uid)[0]:return page(uid,"Blocked","home","<div class=card>🚫 Your account is banned.</div>")
 me=q("SELECT username FROM users WHERE user_id=%s",(uid,),1);uname=me[0]if me and me[0]else""
 ok,m,det,x,oid=suj_buy(uid,pid,uname,request.form.getlist("sel"),True,request.form.get("qty","1"))
 if not ok:return page(uid,"Order","home",f"<div class=card>{esc(m)}<a class=btn href='/wallet'>Wallet</a><a class='btn btn2' href='/'>Back to Shop</a></div>")
 return page(uid,"Log Purchased","home",f"<div style='position:fixed;inset:0;z-index:50;background:rgba(0,0,0,.78);display:flex;align-items:center;justify-content:center;padding:16px'><div class=card style='width:100%;max-width:520px;max-height:88vh;overflow:auto'><div class=tag>✅ Purchased • Order {oid}</div><h1 style='font-size:24px'>{esc(x['cat'])}</h1><p class=muted>{esc(x['title'])}</p><p class=price>₦{x['price']:,}</p><label>Backend Details</label><textarea id=backend readonly rows=8>{esc(det)}</textarea><button class=btn onclick=\"navigator.clipboard.writeText(document.getElementById('backend').value);this.textContent='Copied ✅'\">📋 Copy All</button><a class='btn btn2' href='/my-logs'>My Logs</a><a class='btn btn2' href='/'>Close</a></div></div>")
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
 return page(uid,"Log Purchased","home",f"<div style='position:fixed;inset:0;z-index:50;background:rgba(0,0,0,.78);display:flex;align-items:center;justify-content:center;padding:16px'><div class=card style='width:100%;max-width:520px;max-height:88vh;overflow:auto'><div class=tag>✅ Purchased{(' • '+str(len(got))+' logs')if len(got)>1 else''}</div><h1 style='font-size:24px'>{html.escape(r[0])}</h1><p class=muted>{html.escape(r[1])}</p><p class=price>₦{r[2]*len(got):,}</p>{note}<label>Backend Details</label><textarea id=backend readonly rows=8>{html.escape(allx)}</textarea><button class=btn onclick=\"navigator.clipboard.writeText(document.getElementById('backend').value);this.textContent='Copied ✅'\">📋 Copy All</button><a class='btn btn2' href='/my-logs'>My Logs</a><a class='btn btn2' href='/'>Close</a></div></div>")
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
 elif q("UPDATE number_orders SET status='expired' WHERE id=%s AND status='active' RETURNING id",(oid,),1):credit(r[0],r[3],"Number refund");send(r[0],f"❌ Number expired. ₦{r[3]:,} refunded.")
@web.route("/numbers")
def web_numbers():
 uid=web_uid()
 fl={"usa":"🇺🇸","england":"🇬🇧","canada":"🇨🇦","australia":"🇦🇺","germany":"🇩🇪","france":"🇫🇷","netherlands":"🇳🇱","spain":"🇪🇸","italy":"🇮🇹","india":"🇮🇳","nigeria":"🇳🇬","brazil":"🇧🇷","indonesia":"🇮🇩","philippines":"🇵🇭","vietnam":"🇻🇳","russia":"🇷🇺","ukraine":"🇺🇦","poland":"🇵🇱","turkey":"🇹🇷","mexico":"🇲🇽","ghana":"🇬🇭","kenya":"🇰🇪","southafrica":"🇿🇦",
 "afghanistan":"🇦🇫","albania":"🇦🇱","algeria":"🇩🇿","angola":"🇦🇴","argentina":"🇦🇷","armenia":"🇦🇲","austria":"🇦🇹","azerbaijan":"🇦🇿","bahamas":"🇧🇸","bahrain":"🇧🇭","bangladesh":"🇧🇩","barbados":"🇧🇧","belarus":"🇧🇾","belgium":"🇧🇪","belize":"🇧🇿","benin":"🇧🇯","bhutan":"🇧🇹","bolivia":"🇧🇴","bosnia":"🇧🇦","botswana":"🇧🇼","bulgaria":"🇧🇬","burkinafaso":"🇧🇫","burundi":"🇧🇮","cambodia":"🇰🇭","cameroon":"🇨🇲","chad":"🇹🇩","chile":"🇨🇱","china":"🇨🇳","colombia":"🇨🇴","comoros":"🇰🇲","congo":"🇨🇬","costarica":"🇨🇷","croatia":"🇭🇷","cuba":"🇨🇺","cyprus":"🇨🇾","czechrepublic":"🇨🇿","denmark":"🇩🇰","djibouti":"🇩🇯","dominica":"🇩🇲","dominicanrepublic":"🇩🇴","ecuador":"🇪🇨","egypt":"🇪🇬","elsalvador":"🇸🇻","eritrea":"🇪🇷","estonia":"🇪🇪","ethiopia":"🇪🇹","fiji":"🇫🇯","finland":"🇫🇮","gabon":"🇬🇦","gambia":"🇬🇲","georgia":"🇬🇪","greece":"🇬🇷","grenada":"🇬🇩","guatemala":"🇬🇹","guinea":"🇬🇳","guyana":"🇬🇾","haiti":"🇭🇹","honduras":"🇭🇳","hongkong":"🇭🇰","hungary":"🇭🇺","iceland":"🇮🇸","iran":"🇮🇷","iraq":"🇮🇶","ireland":"🇮🇪","israel":"🇮🇱","ivorycoast":"🇨🇮","jamaica":"🇯🇲","japan":"🇯🇵","jordan":"🇯🇴","kazakhstan":"🇰🇿","kuwait":"🇰🇼","kyrgyzstan":"🇰🇬","laos":"🇱🇦","latvia":"🇱🇻","lebanon":"🇱🇧","lesotho":"🇱🇸","liberia":"🇱🇷","libya":"🇱🇾","lithuania":"🇱🇹","luxembourg":"🇱🇺","macau":"🇲🇴","madagascar":"🇲🇬","malawi":"🇲🇼","malaysia":"🇲🇾","maldives":"🇲🇻","mali":"🇲🇱","malta":"🇲🇹","mauritania":"🇲🇷","mauritius":"🇲🇺","moldova":"🇲🇩","mongolia":"🇲🇳","montenegro":"🇲🇪","morocco":"🇲🇦","mozambique":"🇲🇿","myanmar":"🇲🇲","namibia":"🇳🇦","nepal":"🇳🇵","newzealand":"🇳🇿","nicaragua":"🇳🇮","niger":"🇳🇪","northmacedonia":"🇲🇰","norway":"🇳🇴","oman":"🇴🇲","pakistan":"🇵🇰","palestine":"🇵🇸","panama":"🇵🇦","papuanewguinea":"🇵🇬","paraguay":"🇵🇾","peru":"🇵🇪","portugal":"🇵🇹","puertorico":"🇵🇷","qatar":"🇶🇦","romania":"🇷🇴","rwanda":"🇷🇼","saudiarabia":"🇸🇦","senegal":"🇸🇳","serbia":"🇷🇸","sierraleone":"🇸🇱","singapore":"🇸🇬","slovakia":"🇸🇰","slovenia":"🇸🇮","somalia":"🇸🇴","southkorea":"🇰🇷","srilanka":"🇱🇰","sudan":"🇸🇩","suriname":"🇸🇷","sweden":"🇸🇪","switzerland":"🇨🇭","syria":"🇸🇾","taiwan":"🇹🇼","tajikistan":"🇹🇯","tanzania":"🇹🇿","thailand":"🇹🇭","togo":"🇹🇬","trinidad":"🇹🇹","tunisia":"🇹🇳","turkmenistan":"🇹🇲","uganda":"🇺🇬","unitedarabemirates":"🇦🇪","uruguay":"🇺🇾","uzbekistan":"🇺🇿","venezuela":"🇻🇪","yemen":"🇾🇪","zambia":"🇿🇲","zimbabwe":"🇿🇼",
 "antiguaandbarbuda":"🇦🇬","bih":"🇧🇦","capeverde":"🇨🇻","easttimor":"🇹🇱","equatorialguinea":"🇬🇶","frenchguiana":"🇬🇫","guadeloupe":"🇬🇵","guineabissau":"🇬🇼","newcaledonia":"🇳🇨","macedonia":"🇲🇰","reunion":"🇷🇪","saintkittsandnevis":"🇰🇳","saintlucia":"🇱🇨","saintvincentandgrenadines":"🇻🇨","salvador":"🇸🇻","seychelles":"🇸🇨","solomonislands":"🇸🇧","swaziland":"🇸🇿","martinique":"🇲🇶","mayotte":"🇾🇹","saintmartin":"🇲🇫","faroeislands":"🇫🇴","gibraltar":"🇬🇮","isleofman":"🇮🇲","jersey":"🇯🇪","guernsey":"🇬🇬","andorra":"🇦🇩","liechtenstein":"🇱🇮","monaco":"🇲🇨","sanmarino":"🇸🇲","vatican":"🇻🇦","bermuda":"🇧🇲","caymanislands":"🇰🇾","aruba":"🇦🇼","curacao":"🇨🇼","guam":"🇬🇺","samoa":"🇼🇸","tonga":"🇹🇴","vanuatu":"🇻🇺","brunei":"🇧🇳","laos":"🇱🇦","korea":"🇰🇷","democraticrepublicofthecongo":"🇨🇩","centralafricanrepublic":"🇨🇫","southsudan":"🇸🇸","somaliland":"🇸🇴","tit":"🇹🇹","dominicana":"🇩🇴","czech":"🇨🇿","bhutane":"🇧🇹"}
 cs=[{"id":c,"name":{"england":"UK","bih":"Bosnia","easttimor":"East Timor","dominicana":"Dominican Rep.","czech":"Czech Rep.","bhutane":"Bhutan","tit":"Trinidad"}.get(c,label(c)),"flag":fl.get(c,"🌐")}for c in countries()]
 bal_txt=f"₦{bal(uid)[0]:,}"if uid else"Login to buy"
 h="""<style>
 .num-chips{display:flex;gap:8px;overflow-x:auto;padding:4px 2px 12px;scrollbar-width:none}
 .num-chips::-webkit-scrollbar{display:none}
 .num-chip{display:flex;align-items:center;gap:7px;flex:none;padding:8px 14px;border-radius:999px;background:#14141b;border:1px solid #2a2a35;color:#fff;font-weight:800;font-size:13px;cursor:pointer}
 .num-chip.on{background:#ffd54a;color:#09090d;border-color:#ffd54a}
 .num-wrap{position:relative}
 .num-svc{width:100%;display:flex;align-items:center;gap:10px;text-align:left;background:#0f0f14;border:1px solid #2a2a35;border-radius:14px;padding:12px;color:#fff;cursor:pointer}
 .num-svc b{flex:1;font-size:14px}
 .num-panel{position:absolute;left:0;right:0;top:calc(100% + 8px);z-index:30;background:#17171f;border:1px solid #333340;border-radius:16px;padding:10px;max-height:320px;overflow:auto}
 .num-item{width:100%;display:flex;align-items:center;gap:10px;text-align:left;background:none;border:0;border-bottom:1px solid #26262f;padding:10px 4px;color:#fff;cursor:pointer;font-weight:700}
 .num-srv{width:100%;display:flex;justify-content:space-between;align-items:center;background:#0f0f14;border:1px solid #2a2a35;border-radius:14px;padding:16px;margin:8px 0;color:#fff;cursor:pointer;font-size:15px}
 .num-srv b{text-transform:capitalize}
 .num-srv span{color:#ffd54a;font-weight:900}
 .num-pop{position:fixed;inset:0;z-index:99;background:rgba(0,0,0,.72);display:flex;align-items:center;justify-content:center;padding:18px}
 .num-pop[hidden]{display:none}
 .num-card{background:#17171f;border:1px solid #333340;border-radius:20px;padding:22px;width:100%;max-width:380px;text-align:center}
 </style>
 <h1>Buy Number</h1><p class=sub>Real numbers, live prices. Balance: """+bal_txt+"""</p>
 <input id=numQ placeholder='Search country...' oninput='numCountries()'>
 <div class=num-chips id=numChips style='margin-top:12px'></div>
 <div class=card>
 <p class=muted style='margin-top:0'>Platform</p>
 <div class=num-wrap>
 <button type=button class=num-svc onclick='numToggle()'>
 <span id=numIcon></span><b id=numName>Choose platform</b><span>⌄</span></button>
 <div class=num-panel id=numPanel hidden>
 <input id=numPQ placeholder='Search platform...' oninput='numPlatforms()'>
 <div id=numList></div></div></div>
 <p class=muted id=numHint style='margin-bottom:0'>Choose country and platform to see servers.</p>
 <div id=numServers></div>
 </div>
 <a class=list href='/my-numbers'><b>My Numbers</b><div class=muted>View codes and active orders</div></a>
 <div class=num-pop id=numPop hidden><div class=num-card>
 <div style='font-size:38px'>📞</div><h2>Confirm Purchase</h2>
 <p id=numPopTxt></p>
 <div class=row><span class=muted>Price</span><span class=price id=numPopPrice></span></div>
 <div class=row><span class=muted>Your balance</span><b>"""+bal_txt+"""</b></div>
 <form method=post action='/numbers/buy'>
 <input type=hidden name=country id=numFC>
 <input type=hidden name=product id=numFP>
 <input type=hidden name=idx id=numFI>
 <button class=btn style='width:100%;margin-top:14px'>Buy Now</button></form>
 <button class=btn style='width:100%;margin-top:10px;background:#1c1c26;color:#fff' onclick='numClose()'>Cancel</button>
 </div></div>
 <script>
 var NUMC="""+json.dumps(cs).replace("</","<\\/")+""";
 var numCountry='',numProduct='',numProds=[];
 function numMoney(n){return '₦'+Number(n).toLocaleString()}
 function numCountries(){
  var q=document.getElementById('numQ').value.toLowerCase(),h='';
  NUMC.forEach(function(c){
   if(q&&c.name.toLowerCase().indexOf(q)<0&&c.id.indexOf(q)<0)return;
   h+="<button type=button class='num-chip"+(c.id==numCountry?' on':'')+
    "' onclick=\\"numCountryPick('"+c.id+"')\\">"+c.flag+' '+c.name+'</button>';});
  document.getElementById('numChips').innerHTML=h||'<p class=muted>No country found.</p>';}
 function numCountryPick(c){
  numCountry=c;numProduct='';numCountries();
  document.getElementById('numName').textContent='Loading platforms...';
  document.getElementById('numIcon').innerHTML='';
  document.getElementById('numServers').innerHTML='';
  fetch('/numbers/products/'+c).then(function(r){return r.json()})
  .then(function(d){numProds=d;numPlatforms();
   if(d.length)numProductPick(d[0].id);});}
 function numToggle(){
  var p=document.getElementById('numPanel');p.hidden=!p.hidden;}
 function numPlatforms(){
  var q=document.getElementById('numPQ').value.toLowerCase(),h='';
  numProds.forEach(function(p){
   if(q&&p.name.toLowerCase().indexOf(q)<0&&p.id.indexOf(q)<0)return;
   h+="<button type=button class=num-item onclick=\\"numProductPick('"+p.id+"')\\">"+
    p.icon+'<span>'+p.name+'</span></button>';});
  document.getElementById('numList').innerHTML=h||'<p class=muted>No platform found.</p>';}
 function numProductPick(id){
  var p=numProds.find(function(x){return x.id==id});if(!p)return;
  numProduct=id;
  document.getElementById('numName').textContent=p.name;
  document.getElementById('numIcon').innerHTML=p.icon;
  document.getElementById('numPanel').hidden=true;
  document.getElementById('numHint').textContent='Loading servers...';
  document.getElementById('numServers').innerHTML='';
  fetch('/numbers/servers/'+numCountry+'/'+id)
  .then(function(r){return r.json()}).then(function(d){
   document.getElementById('numHint').textContent=
    d.length?'Tap a server to buy:':'Not available right now. Try another country or platform.';
   var h='';
   d.forEach(function(s){
    h+="<button type=button class=num-srv onclick='numConfirm("+s.idx+","+s.price+
     ",\\""+s.server+"\\")'><b>"+s.server+'</b><span>'+numMoney(s.price)+'</span></button>';});
   document.getElementById('numServers').innerHTML=h;});}
 function numConfirm(idx,price,server){
  var c=NUMC.find(function(x){return x.id==numCountry});
  var p=numProds.find(function(x){return x.id==numProduct});
  document.getElementById('numPopTxt').innerHTML=
   c.flag+' <b>'+c.name+'</b> • <b>'+p.name+'</b><br><span class=muted style=text-transform:capitalize>'+server+'</span>';
  document.getElementById('numPopPrice').textContent=numMoney(price);
  document.getElementById('numFC').value=numCountry;
  document.getElementById('numFP').value=numProduct;
  document.getElementById('numFI').value=idx;
  document.getElementById('numPop').hidden=false;}
 function numClose(){document.getElementById('numPop').hidden=true}
 numCountries();
 if(NUMC.length)numCountryPick(NUMC[0].id);
 </script>"""
 return page(uid,"Numbers","numbers",h)
@web.route("/numbers/products/<country>")
def web_number_products(country):
 ps=[{"id":p,"name":label(p),"icon":svc_icon(p,label(p))}for p in products(country)]
 return Response(json.dumps(ps),mimetype="application/json")
@web.route("/numbers/servers/<country>/<product>")
def web_number_servers(country,product):
 opts,ops=num_opts(country,product)
 ss=[{"idx":i,"server":s,"price":price}for i,(s,price)in enumerate(opts)]
 return Response(json.dumps(ss),mimetype="application/json")
@web.route("/numbers/buy",methods=["POST"])
def web_number_buy():
 uid=web_uid()
 if not uid:return need_login()
 banned,restricted=flags(uid)
 if banned:return page(uid,"Numbers","numbers","<div class=card>🚫 Account banned.</div>")
 if restricted:return page(uid,"Numbers","numbers",f"<div class=card>🚫 Restricted. Time left: {esc(restrict_left(uid))}</div>")
 key=f"num:{uid}"
 if key in LOCKS:return page(uid,"Numbers","numbers","<div class=card>⏳ Please wait, your last order is still processing.<a class=btn href='/my-numbers'>My Numbers</a></div>")
 LOCKS.add(key);threading.Timer(20,LOCKS.discard,args=(key,)).start()
 country,product=request.form.get("country",""),request.form.get("product","")
 try:idx=int(request.form.get("idx",0))
 except:idx=-1
 opts,ops=num_opts(country,product)
 if idx<0 or idx>=len(opts):return page(uid,"Numbers","numbers","<div class=card>❌ Server unavailable. <a href='/numbers'>Try again</a></div>")
 price=opts[idx][1]
 if bal(uid)[0]<price:return page(uid,"Numbers","numbers",f"<div class=card>❌ Insufficient balance.<br>Price ₦{price:,}<br>Balance ₦{bal(uid)[0]:,}<a class=btn href='/wallet'>Add Funds</a></div>")
 op=ops[idx]if idx<len(ops)else"any"
 if not ops:
  allops=prices(country,product);op=allops[min(idx,len(allops)-1)][1]if allops else"any"
 if not SIMK:warn_missing("FIVESIM_API_KEY");return page(uid,"Numbers","numbers","<div class=card>❌ Numbers are not available right now. Please try again later.<a class=btn href='/numbers'>Back to Numbers</a></div>")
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
 h=(f"<div class=card style='text-align:center;padding:28px 18px'>"
    f"<div style='font-size:44px'>📞</div><h2>Number Ready!</h2>"
    f"<p>{svc_icon(product,label(product),36)}</p>"
    f"<p><b>{'UK'if country=='england'else label(country)} {label(product)}</b></p>"
    f"<div class=price style='font-size:26px'>{esc(res['phone'])}</div>"
    f"<p class=muted>Copy this number, use am for {label(product)} verification.</p>"
    f"<div class=row><span class=muted>Paid</span><span class=price>₦{price:,}</span></div>"
    f"<div class=row><span class=muted>Balance left</span><b>₦{bal(uid)[0]:,}</b></div>"
    f"<div class=row><span class=muted>Time left</span><b>{left(created)}</b></div>"
    f"<p class=muted>⏳ Waiting for SMS code...</p>"
    f"<a class=btn href='/my-numbers'>Track Code</a>"
    f"<a class=btn href='/numbers' style='margin-top:10px;background:#1c1c26;color:#fff'>Buy Another</a></div>")
 return page(uid,"Numbers","numbers",h)
@web.route("/my-numbers")
def web_my_numbers():
 uid=web_uid()
 if not uid:return need_login()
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
 rows=[]
 chips=""
 for p in PLAT:
  chips+=(f"<button type=button class=bst-chip data-plat='{esc(p)}' "
          f"onclick=\"bstPlat('{esc(p)}')\">{plat_icon(p,24)}"
          f"<span>{esc(p)}</span></button>")
 data=json.dumps(rows).replace("</","<\\/")
 bal_txt=f"₦{bal(uid)[0]:,}" if uid else "Login to boost"
 h="""<style>
.bst-chips{display:flex;gap:8px;overflow-x:auto;padding:4px 2px 12px;scrollbar-width:none}
.bst-chips::-webkit-scrollbar{display:none}
.bst-chip{display:flex;align-items:center;gap:7px;flex:none;padding:7px 13px 7px 7px;
 border-radius:999px;background:#14141b;border:1px solid #2a2a35;color:#fff;
 font-weight:800;font-size:13px;cursor:pointer}
.bst-chip.on{background:#ffd54a;color:#09090d;border-color:#ffd54a}
.bst-wrap{position:relative}
.bst-svc{width:100%;display:flex;align-items:center;gap:10px;text-align:left;
 background:#0f0f14;border:1px solid #2a2a35;border-radius:14px;
 padding:12px;color:#fff;cursor:pointer}
.bst-svc b{flex:1;font-size:14px;line-height:1.35}
.bst-panel{position:absolute;left:0;right:0;top:calc(100% + 8px);z-index:30;
 background:#17171f;border:1px solid #333340;border-radius:16px;
 padding:10px;box-shadow:0 18px 50px rgba(0,0,0,.65)}
.bst-list{max-height:320px;overflow-y:auto;margin-top:8px;background:#17171f;-webkit-overflow-scrolling:touch}
.bst-row{width:100%;display:flex;align-items:center;gap:10px;text-align:left;
 background:#17171f;border:0;border-bottom:1px solid #24242f;color:#fff;
 padding:11px 4px;cursor:pointer}
.bst-row b{flex:1;font-size:13px;line-height:1.35;font-weight:700}
.bst-row small{display:block;color:#a7a7b3;margin-top:2px}
.bst-price{color:#ffd54a;font-weight:900;white-space:nowrap;font-size:13px}
.bst-total{display:flex;justify-content:space-between;align-items:center;
 background:#0f0f14;border:1px solid #2a2a35;border-radius:14px;
 padding:14px;margin:14px 0}
</style>
<h1>Boost Accounts</h1>
<p class=sub>Choose platform, pick service, boost instantly.</p>
<div class=row><a class=muted href='/my-boosts'>My Boost Orders</a>
<b class=price>__BAL__</b></div>
<div class=bst-chips id=bstChips>__CHIPS__</div>
<div class=card>
<label>Service</label>
<div class=bst-wrap>
<button type=button class=bst-svc id=bstSvcBtn onclick="bstToggle()">
<span id=bstSvcIcon></span><b id=bstSvcName>Select service</b>
<span class=bst-price id=bstSvcPrice></span><span>⌄</span>
</button>
<div class=bst-panel id=bstPanel hidden>
<input id=bstSearch placeholder="Search followers, likes, views..."
 oninput="bstRender()" autocomplete=off>
<div class=bst-list id=bstList></div>
</div>
</div>
<form method=post action='/boost/buy' onsubmit="return bstCheck()">
<input type=hidden name=sid id=bstSid>
<label>Quantity</label>
<input id=bstQty name=qty type=number required oninput="bstCalc()">
<p class=muted id=bstMinMax></p>
<label>Link / Username</label>
<input name=link required placeholder="Paste link or username">
<div class=bst-total><span class=muted>Total</span>
<span class=price id=bstTotal>₦0</span></div>
<button class=btn id=bstBtn>Boost Now</button>
</form>
</div>
<script>
window.onerror=function(m){alert('Boost error: '+m)};
var BST=__DATA__,bstPlatName='Instagram',bstSvc=null;
var BST_RATE=__RATE__,BST_MARKUP=__MARKUP__;
function bstMoney(n){return '₦'+Math.ceil(n).toLocaleString()}
function bstPrice(s,q){
 var c=s.rate*q*BST_RATE/1000;
 var floor=c<200?150:300;
 var profit=Math.max(floor,c*BST_MARKUP/100);
 return Math.ceil(c+profit);
}
function bstPlat(p){
 bstPlatName=p;
 document.querySelectorAll('.bst-chip').forEach(function(e){
  e.classList.toggle('on',e.dataset.plat==p);
 });
 document.getElementById('bstSvcName').textContent='Loading '+p+' services...';
 fetch('/boost/data/'+encodeURIComponent(p)).then(function(r){return r.json()}).then(function(d){
  BST=d;
  var first=BST[0];
  if(first)bstSelect(first.id);
  bstRender();
 }).catch(function(e){alert('Boost load error: '+e)});
}
function bstToggle(){
 var panel=document.getElementById('bstPanel');
 panel.hidden=!panel.hidden;
 if(!panel.hidden){
 bstRender();
 }
}
function bstRender(){
 var q=document.getElementById('bstSearch').value.toLowerCase();
 var rows=BST.filter(function(s){
  return s.plat==bstPlatName &&
   (!q||s.name.toLowerCase().includes(q)||
    s.cat.toLowerCase().includes(q));
 }).slice(0,80);
 document.getElementById('bstList').innerHTML=rows.length?rows.map(function(s){
   return '<button type=button class=bst-row data-id="'+s.id+'" onclick="bstSelect(this.dataset.id)">'+
    (s.icon?'<img src="'+s.icon+'" width=22 height=22 alt="">':'<b>'+s.plat[0]+'</b>')+'<b>'+s.name+'<small>Min '+s.min.toLocaleString()+
   ' • Max '+s.max.toLocaleString()+'</small></b>'+
   '<span class=bst-price>'+bstMoney(s.p1000)+' / 1k</span></button>';
 }).join(''):'<p class=muted style="padding:12px">No service found.</p>';
}
function bstSelect(id){
 bstSvc=BST.find(function(s){return s.id==id});
 if(!bstSvc)return;
 document.getElementById('bstSid').value=bstSvc.id;
 document.getElementById('bstSvcIcon').innerHTML=bstSvc.icon?'<img src="'+bstSvc.icon+'" width=22 height=22 alt="">':'<b>'+bstSvc.plat[0]+'</b>';
 document.getElementById('bstSvcName').textContent=bstSvc.name;
 document.getElementById('bstSvcPrice').textContent=
  'from '+bstMoney(bstPrice(bstSvc,bstSvc.min));
 var qty=document.getElementById('bstQty');
 qty.min=bstSvc.min;qty.max=bstSvc.max;
 if(!qty.value||qty.value<bstSvc.min)qty.value=bstSvc.min;
 document.getElementById('bstMinMax').textContent=
  'Min '+bstSvc.min.toLocaleString()+
  ' • Max '+bstSvc.max.toLocaleString();
 document.getElementById('bstPanel').hidden=true;
 bstCalc();
}
function bstCalc(){
 if(!bstSvc)return;
 var q=parseInt(document.getElementById('bstQty').value)||0;
 var total=bstPrice(bstSvc,q);
 document.getElementById('bstTotal').textContent=bstMoney(total);
 document.getElementById('bstBtn').textContent=
  'Boost Now • '+bstMoney(total);
}
function bstCheck(){
 if(!bstSvc){alert('Select service first');return false}
 return confirm('Place this boost order?');
}
document.addEventListener('click',function(e){
 var wrap=document.querySelector('.bst-wrap');
 if(wrap&&!wrap.contains(e.target)){
  document.getElementById('bstPanel').hidden=true;
 }
});
bstPlat('Instagram');
</script>"""
 h=h.replace("__CHIPS__",chips)
 h=h.replace("__DATA__",data)
 h=h.replace("__BAL__",bal_txt)
 h=h.replace("__RATE__",str(setting("GLOBERBOOST_RATE")))
 h=h.replace("__MARKUP__",str(setting("GLOBERBOOST_MARKUP")))
 return page(uid,"Boost","boost",h)
@web.route("/boost/data/<platform>")
def web_boost_data(platform):
 rows=[{"id":x["id"],"name":x["name"],"cat":x["cat"],"plat":platform,"icon":PLAT_ICON.get(platform,""),"rate":x["rate"],"min":x["min"],"max":x["max"],"p1000":bprice(x["rate"],1000)}for x in services()if plat_of(x)==platform]
 return Response(json.dumps(rows),mimetype="application/json")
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
 h=(f"<div class=card style='text-align:center;padding:28px 18px'>"
     f"<div style='font-size:44px'>✅</div><h2>Boost Placed!</h2>"
     f"<p>{svc_icon(x['name'],plat_of(x),36)}</p>"
     f"<p><b>{esc(x['name'])}</b></p>"
     f"<p class=muted>{esc(link)}</p>"
     f"<div class=row><span class=muted>Quantity</span><b>{qty:,}</b></div>"
     f"<div class=row><span class=muted>Paid</span>"
     f"<span class=price>₦{price:,}</span></div>"
     f"<div class=row><span class=muted>Balance left</span>"
     f"<b>₦{bal(uid)[0]:,}</b></div>"
     f"<p class=muted>Order {esc(oid_ext)} • Status updates automatically</p>"
     f"<a class=btn href='/my-boosts'>Track Order</a>"
     f"<a class=btn href='/boost' style='margin-top:10px;background:#1c1c26;color:#fff'>Boost Again</a></div>")
 return page(uid,"Boost","boost",h)
@web.route("/my-boosts")
def web_my_boosts():
 uid=web_uid()
 if not uid:return need_login()
 rows=q("SELECT external_id,title,link,qty,price,status,created_at FROM boost_orders WHERE user_id=%s ORDER BY id DESC LIMIT 30",(uid,))or[]
 h="<h1>My Boost</h1><p class=sub>Order status updates automatically.</p>"
 if not rows:h+="<div class=card>No boost orders yet.<a class=btn href='/boost'>Boost Account</a></div>"
 for ext,title,link,qty,price,status,created in rows:
  h+=f"<div class=card style='margin:10px 0'><span class=tag>{esc(status)}</span><h3>{esc(title)}</h3><p class=muted>{esc(link)}</p><div class=row><span>Qty {qty:,}</span><span class=price>₦{price:,}</span></div><p class=muted>Order {esc(ext)} • {esc(str(created)[:16])}</p></div>"
 return page(uid,"My Boost","boost",h)
@web.route("/wallet")
def web_wallet():
 uid=web_uid()
 if not uid:return need_login()
 b,s=bal(uid)
 chips="".join(f"<button type=button onclick=\"var i=this.form.amount;i.value={a};this.parentNode.querySelectorAll('button').forEach(function(x){{x.className=''}});this.className='on'\">₦{a:,}</button>"for a in(100,500,1000,5000))
 h=f"<h1 class=pt>Wallet</h1><p class=sub>Manage funds & transactions</p><section class=wbal><div><small>Wallet Balance</small><strong>₦{b:,}</strong></div><div class=wsp><small>Total spent</small><b>₦{s:,}</b></div></section><h3 class=wh>Add Money</h3><form method=post action='/wallet/fund' onsubmit=\"var b=this.querySelector('button.btn');b.disabled=true;b.innerText='Generating account…'\"> <div class=wchips>{chips}</div><div class=amtin><span>₦</span><input name=amount type=number min=100 inputmode=numeric required placeholder='Enter amount' oninput=\"this.form.querySelectorAll('.wchips button').forEach(function(x){{x.className=x.textContent.replace(/[^0-9]/g,'')==this.value?'on':''}},this)\"><em>Min ₦100</em></div><button class=btn>Get Account Number →</button></form><div class=wsc><a href='/my-numbers'>📞My Numbers</a><a href='/my-logs'>🪵My Logs</a><a href='/my-boosts'>🚀My Boost</a></div><h3 class=wh>Transaction History</h3>"
 h+=tx_html(uid)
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
 h=f"<h1>Fund ₦{amt:,}</h1><div class=card><span class=tag>Bank Transfer</span><h3>{esc(bank)}</h3><p class=muted>Account Number</p><div class=row><b id=facc class=price style='letter-spacing:1px'>{esc(d['account_number'])}</b><button type=button class='sbtn y' onclick=\"copyEl('facc',this)\">📋 Copy</button></div><p class=muted>Amount</p><div class=row><b id=famt class=price>{amt}</b><button type=button class='sbtn y' onclick=\"copyEl('famt',this)\">📋 Copy</button></div><p class=muted>Account Name</p><b>{esc(d.get('account_name'))}</b><p class=muted>Transfer the exact amount only. ⏳ This account expires at <b>{(datetime.now(WAT)+timedelta(minutes=30)).strftime('%I:%M %p')}</b>.</p><div class=list id=fst hidden></div><button type=button class=btn onclick='fchk(1)'>✅ I Have Paid — Complete</button><a class='btn ghost' href='/wallet/cancel/{esc(ref)}' onclick=\"return confirm('Cancel this funding?')\">❌ Cancel</a></div><script>function fchk(m){{fetch('/wallet/status/{esc(ref)}',{{credentials:'same-origin',cache:'no-store'}}).then(function(r){{return r.json()}}).then(function(d){{var e=document.getElementById('fst');if(d.status=='success'){{e.hidden=false;e.innerHTML='💰 Wallet funded ✅ New balance ₦'+(d.balance||0).toLocaleString();setTimeout(function(){{location.href='/wallet'}},2500)}}else if(d.status=='cancelled'){{e.hidden=false;e.textContent='❌ Canceled'}}else if(m){{e.hidden=false;e.textContent='⏳ Payment not received yet. If you don transfer, wait small make e enter.'}}}}).catch(function(){{}})}}setInterval(fchk,8000)</script>{COPY_JS}"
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
 dashbtn="<a class=btn href='/admin'>Admin Dashboard 🛡️</a>"if isadm else f"<a class=btn href='/vendor'>{dash}</a>"
 h=f"<div class=card style='display:flex;justify-content:space-between;align-items:center;gap:10px'><div><b style='font-size:18px'>@{esc(uname or 'user')}</b><div class=muted>ID {uid}{' • '+esc(uemail) if uemail else ''}</div></div><a href='/wallet' style='text-align:right;text-decoration:none;color:inherit'><small class=muted>💰 Balance</small><div><b>₦{b:,}</b></div></a></div><div style='display:grid;grid-template-columns:1fr 1fr 1fr 1fr;gap:8px;margin-top:12px;text-align:center'><a class=card style='padding:12px 2px;text-decoration:none;color:inherit' href='/my-logs'>🪵<div><b>{logs}</b></div><small class=muted>Logs</small></a><a class=card style='padding:12px 2px;text-decoration:none;color:inherit' href='/my-numbers'>📞<div><b>{nums}</b></div><small class=muted>Numbers</small></a><a class=card style='padding:12px 2px;text-decoration:none;color:inherit' href='/my-boosts'>🚀<div><b>{boosts}</b></div><small class=muted>Boosts</small></a><a class=card style='padding:12px 2px;text-decoration:none;color:inherit' href='/wallet'>💸<div><b>₦{s:,}</b></div><small class=muted>Spent</small></a></div><button type=button class='btn btn2 instonly' onclick='installApp()' style='margin-top:12px'>📲 Add to Home Screen</button><a class=list href='/refer' style='margin-top:12px'><b>🎁 Refer & Earn</b><div class=muted>{refs} referred • Earn ₦100 per first funding</div></a><details class=card style='margin-top:12px'><summary><b>🔐 Email Login</b><div class=muted>{'Current email: '+esc(uemail) if uemail else 'Add email and password so you can log in without Telegram.'}</div></summary><form method=post action='/set-email'><label>Email</label><input type=email name=email required value='{esc(uemail)}'><label>Password</label><input type=password name=password required minlength=6><button class=btn>Save Email & Password</button></form></details>{dashbtn}<a class='btn btn2' href='/logout'>Log Out 🚪</a>"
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
  pct=80;titles=q("SELECT COUNT(*)FROM log_products WHERE vendor_id=%s",(uid,),1)[0];stock=q("SELECT COUNT(*)FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE p.vendor_id=%s AND s.status='available'",(uid,),1)[0];tot=q("SELECT COALESCE(SUM(sale_price),0),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s",(uid,),1);pend=q("SELECT COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status!='paid'",(uid,),1)[0];paid=q("SELECT COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status='paid'",(uid,),1)[0]
  prows=q("SELECT id,order_details,sale_price,percent,amount,status,due_at FROM payouts WHERE owner_id=%s AND status!='paid' ORDER BY id DESC LIMIT 10",(uid,))or[]
  pendh="".join(f"<div style='display:grid;grid-template-columns:1fr auto;gap:12px;align-items:center;background:#0d1117;border:1px solid #242d3a;border-radius:16px;padding:14px;margin-top:12px'><span><b>{esc(str(det).splitlines()[0][:60] if det else 'Log Title')}</b><br><small class=muted>Sale: ₦{sale:,}</small><div>{pay_badge(status,due)}</div></span><b style='color:#f5c518;font-size:17px'>₦{amt:,}</b></div>"for pid,det,sale,pc,amt,status,due in prows)or"<p class=muted>No pending payout.</p>"
  lrows=q("SELECT p.id,p.category,p.title,p.price,COALESCE(p.status,'active'),COUNT(s.id),(SELECT COUNT(*)FROM log_stock WHERE product_id=p.id AND status='sold')FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available'WHERE p.vendor_id=%s GROUP BY p.id ORDER BY p.id DESC",(uid,))or[]
  logh="".join(f"<div class=card style='margin:10px 0;padding:14px'><b style='font-size:15px'>{esc(title)}</b> <span style='color:{'#2ecc71'if status=='active'else'#e74c3c'};font-size:12px'>● {esc(status.title())}</span><div style='display:flex;gap:6px;flex-wrap:wrap;margin-top:10px'><span class=tag>{esc(cat)}</span><span class=tag>₦{price:,}</span><span class=tag>Stock {n}</span><span class=tag>Sold {sold}</span></div><div style='display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-top:12px'><a class=sbtn style='text-align:center;padding:11px 0;margin:0;color:#f5c518' href='/dashboard/my-logs/{pid}/edit'>✏️ Edit</a><form method=post action='/dashboard/my-logs/{pid}/toggle' style='margin:0'><button class=sbtn style='width:100%;padding:11px 0;margin:0'>{'⏸ Pause'if status=='active'else'▶️ Resume'}</button></form><form method=post action='/dashboard/my-logs/{pid}/delete' style='margin:0' onsubmit=\"return confirm('Delete this title?')\"><button class=sbtn style='width:100%;padding:11px 0;margin:0;color:#ff6b5e'>🗑 Delete</button></form></div></div>"for pid,cat,title,price,status,n,sold in lrows)or"<div class=card>No logs yet.</div>"
  srows=q("SELECT id,order_details,sale_price,percent,amount,status,created_at,due_at FROM payouts WHERE owner_id=%s ORDER BY id DESC LIMIT 30",(uid,))or[]
  saleh="".join(f"<div style='display:grid;grid-template-columns:1fr auto;gap:12px;align-items:center;background:#0d1117;border:1px solid #242d3a;border-radius:16px;padding:14px;margin-top:12px'><span><b>{esc(str(det).splitlines()[0][:60] if det else 'Log Title')}</b><br><small class=muted>₦{sale:,}</small><div>{pay_badge(status,due)}</div></span><b style='color:#f5c518'>₦{amt:,}</b></div>"for pid,det,sale,pc,amt,status,created,due in srows)or"<div class=card>No sales yet.</div>"
  cats=q("SELECT name FROM log_categories ORDER BY name")or[];opts="".join(f"<option>{esc(c[0])}</option>"for c in cats)
  vr=q("SELECT full_name,whatsapp_number,calling_number,bank_name,account_number,account_name FROM vendors WHERE user_id=%s",(uid,),1)or("","","","","","")
  labels=["Full Name","WhatsApp Number","Calling Number","Bank Name","Account Number","Account Name"];keys=["full_name","whatsapp_number","calling_number","bank_name","account_number","account_name"]
  edith="".join(f"<label>{labels[i]}</label><input name={keys[i]} value='{esc(vr[i] or '')}' placeholder='Enter {labels[i].lower()}' required>"for i in range(6))
  vcss="<style>.vnav{display:grid;grid-template-columns:1.15fr 1fr .9fr 1.2fr;gap:4px;background:#10141b;border:1px solid #222933;padding:5px;border-radius:99px;margin:14px 0}.vnav button{margin:0;background:transparent;color:#9aa4b2;border:0;padding:11px 0;font-size:12px;white-space:nowrap;border-radius:99px;font-weight:bold}.vnav button.on{background:#f5c518;color:#000}.vhero{background:linear-gradient(135deg,#f5c518,#ffdf6b);color:#000;border-radius:20px;padding:16px}.vlab{font-size:11px;letter-spacing:1.5px;font-weight:bold;color:#6b5600}.vhero h1{margin:4px 0 14px;font-size:28px}.vrow{display:grid;grid-template-columns:1fr 1fr;gap:10px}.vbox{background:rgba(0,0,0,.1);border-radius:14px;padding:10px 12px}.vbox small{color:#6b5600;font-size:11px;font-weight:bold}.vbox b{display:block;font-size:16px;margin-top:3px}.vgrid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px}.vstat{background:#10141b;border:1px solid #222933;border-radius:16px;padding:12px 14px}.vstat h3{margin:3px 0 0;font-size:19px}.vicon{width:30px;height:30px;border-radius:9px;background:#1a212e;display:flex;align-items:center;justify-content:center;font-size:15px;margin-bottom:7px}.vsec{display:flex;align-items:center;gap:10px;margin:22px 0 4px}.vnum{width:28px;height:28px;border-radius:50%;background:#f5c518;color:#000;font-weight:bold;display:flex;align-items:center;justify-content:center;font-size:14px}.vcat{height:66px;font-size:18px;font-weight:bold;border:2px solid #f5c518!important;border-radius:16px;margin-top:10px}</style>"
  vjs="<script>function vtab(id,b){['v-home','v-logs','v-sales','v-settings','v-add'].forEach(function(x){document.getElementById(x).style.display=x==id?'block':'none'});document.querySelectorAll('.vnav button').forEach(function(x){x.classList.remove('on')});if(b)b.classList.add('on');window.scrollTo(0,0)}</script>"
  h=vcss+vjs+f"<a class='btn btn2 back' href='/profile'>← Back to Profile</a><h1 style='margin-bottom:2px'>Vendor Dashboard</h1><p class=sub>Welcome back 👋 · You earn {pct}%</p><div class=vnav><button class=on onclick=\"vtab('v-home',this)\">📊 Overview</button><button onclick=\"vtab('v-logs',this)\">🪵 My Logs</button><button onclick=\"vtab('v-sales',this)\">🧾 Sales</button><button onclick=\"vtab('v-settings',this)\">✏️ Edit Details</button></div>"
  h+=f"<div id=v-home><div class=vhero><span class=vlab>TOTAL SALES</span><h1>₦{tot[0]:,}</h1><div class=vrow><div class=vbox><small>Pending Payout · 80%</small><b>₦{pend:,}</b></div><div class=vbox><small>Total Payout</small><b>₦{paid:,}</b></div></div></div><div class=vgrid><div class=vstat><div class=vicon>🪵</div><small class=muted>My Logs</small><h3>{titles}</h3></div><div class=vstat><div class=vicon>📦</div><small class=muted>Stock Available</small><h3>{stock}</h3></div></div><div class=card style='margin-top:14px'><b>Pending Payout</b>{pendh}</div></div>"
  h+=f"<div id=v-logs style='display:none'><button class=btn onclick=\"vtab('v-add')\">➕ Add Log</button>{logh}</div>"
  h+=f"<div id=v-add style='display:none'><div class=card><b style='font-size:18px'>Add Log</b><form method=post action='/dashboard/add-log'><div class=vsec><span class=vnum>1</span><b>Category</b></div><select name=category class=vcat required>{opts}</select><div class=vsec><span class=vnum>2</span><b>Log Details</b></div><label>Title</label><input name=title required placeholder='Enter log title'><label>Description</label><textarea name=description rows=3 placeholder='Write product details...'></textarea><label>Price Per Log</label><input name=price type=number required min=1 placeholder='e.g. 5000'><div class=vsec><span class=vnum>3</span><b>Stock</b></div><p class=muted>One log per box, with its own preview.</p>"+STOCK_BOXES+"<button class=btn>Post Log</button></form><button class='btn btn2' onclick=\"vtab('v-logs')\">Cancel</button></div></div>"
  h+=f"<div id=v-sales style='display:none'><div class=card><b>Sales</b>{saleh}</div></div>"
  h+=f"<div id=v-settings style='display:none'><h2>Edit Details 🏦</h2><div class=card><p class=muted>Your current details dey inside these boxes. Change any one and save.</p><form method=post action='/dashboard/edit-details'>{edith}<button class=btn>Save Details</button></form></div></div>"+COUNT_JS 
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
 for c in("read_by_admin BOOLEAN","read_by_user BOOLEAN"):q(f"ALTER TABLE support_messages ADD COLUMN IF NOT EXISTS {c}")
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
def sup_add(tid,sender,is_admin,text):
 """Save one chat message. A user message re-opens a closed ticket."""
 mid=q("INSERT INTO support_messages(ticket_id,sender_id,is_admin,message,created_at,read_by_admin,read_by_user)VALUES(%s,%s,%s,%s,%s,%s,%s)RETURNING id",(tid,sender,bool(is_admin),text,now(),bool(is_admin),not is_admin),1)[0]
 q("UPDATE support_tickets SET updated_at=%s"+(""if is_admin else",status='open'")+" WHERE id=%s",(now(),tid))
 return mid
def sup_new(uid,subj,text,source="web"):
 tid=q("INSERT INTO support_tickets(user_id,subject,status,created_at,updated_at,source)VALUES(%s,%s,'open',%s,%s,%s)RETURNING id",(uid,subj,now(),now(),source),1)[0]
 sup_add(tid,uid,False,text);return tid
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
def sup_admin_reply(tid,uid,text,admin_id=0):
 """Admin reply (Telegram swipe-reply or dashboard). Saved in the website chat and sent to the user's Telegram."""
 support_init()
 if tid:
  t=q("SELECT user_id FROM support_tickets WHERE id=%s",(tid,),1)
  if t:
   uid=t[0];sup_add(tid,admin_id or super_id()or 0,True,text)
   q("UPDATE support_messages SET read_by_admin=TRUE WHERE ticket_id=%s AND is_admin=FALSE AND read_by_admin=FALSE",(tid,))
  else:tid=None
 try:push_user(uid,"🎧 Support reply",str(text)[:150],f"/support/{tid}"if tid else"/support")
 except Exception as e:print("SUPPORT PUSH",repr(e),flush=True)
 if uid and int(uid)>0:
  kb={"inline_keyboard":[[{"text":"Reply 🎧","callback_data":f"supt:{tid}"if tid else"support"}]]}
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
 rows=q("SELECT id,is_admin,message,created_at FROM support_messages WHERE ticket_id=%s AND id>%s ORDER BY id LIMIT 500",(tid,after))or[]
 # highest id of the viewer's own messages that the other side has read (NULL = old message = read)
 lr=q("SELECT COALESCE(MAX(id),0)FROM support_messages WHERE ticket_id=%s AND is_admin=%s AND COALESCE("+("read_by_user"if admin else"read_by_admin")+",TRUE)",(tid,bool(admin)),1)[0]
 st=q("SELECT status FROM support_tickets WHERE id=%s",(tid,),1)
 return{"msgs":[{"id":i,"me":bool(a)==bool(admin),"admin":bool(a),"text":m or"","at":c or""}for i,a,m,c in rows],"lastread":lr,"status":st[0]if st else""}
def sup_list(uid=None,admin=False,st=""):
 un="m.is_admin=FALSE AND m.read_by_admin=FALSE"if admin else"m.is_admin=TRUE AND m.read_by_user=FALSE"
 sql=("SELECT t.id,t.subject,t.status,t.user_id,u.username,l.message,l.created_at,l.is_admin,(SELECT COUNT(*)FROM support_messages m WHERE m.ticket_id=t.id AND "+un+"),COALESCE(t.source,'web'),t.created_at "
  "FROM support_tickets t LEFT JOIN users u ON u.user_id=t.user_id LEFT JOIN LATERAL(SELECT id,message,created_at,is_admin FROM support_messages WHERE ticket_id=t.id ORDER BY id DESC LIMIT 1)l ON TRUE")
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
CHAT_TPL="""<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1,interactive-widget=resizes-content'><meta name=robots content=noindex><meta name=theme-color content='#14141b'>__FONT__<title>Support | DLEO PLUG</title><style>__CSS__</style></head><body class=chatbody><div class=chat id=chat><header class=chead><a class=cback href='__BACK__' aria-label=Back>&#8592;</a>__AVATAR__<div class=cname><b>__NAME__</b><small>__SUB__</small></div>__ACTION__</header><div class=cmsgs id=msgs><div class=cempty id=empty>Loading messages...</div></div><form class=ccomp id=comp method=post action='__BASE__'><textarea id=box name=message rows=1 placeholder='Type a message' maxlength=4000 required></textarea><button class=csend id=sendbtn aria-label=Send><svg viewBox='0 0 24 24' width=22 height=22 aria-hidden=true><path fill='#09090d' d='M3 20.5v-6.2l9-2.3-9-2.3V3.5L22 12z'/></svg></button></form></div><script>
(function(){
var BASE='__BASE__',ADMIN=__ADMIN__,OTHER=__OTHER__,LOGO='/static/icon.png.PNG',last=0,lastRead=0,lastDay='',box=document.getElementById('box'),msgs=document.getElementById('msgs'),busy=false,loaded=false;
function dkey(d){return d.toDateString()}
function dlabel(d){var t=new Date(),y=new Date();y.setDate(t.getDate()-1);if(dkey(d)==dkey(t))return'Today';if(dkey(d)==dkey(y))return'Yesterday';return d.toLocaleDateString([],{day:'numeric',month:'short',year:'numeric'})}
function hm(d){return d.toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})}
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e}
function add(m){var d=new Date(m.at);if(isNaN(d))d=new Date();var k=dkey(d);if(k!=lastDay){lastDay=k;var s=el('div','cday');s.appendChild(el('span','',dlabel(d)));msgs.appendChild(s)}
var row=el('div','crow2 '+(m.me?'mine':'theirs'));
if(!m.me){var av;if(m.admin){av=el('img','bav');av.src=LOGO;av.alt=''}else{av=el('div','bav bav2',(OTHER||'?').charAt(0).toUpperCase())}row.appendChild(av)}
var b=el('div','bub '+(m.admin?'b-adm':'b-usr'));
if(!m.me)b.appendChild(el('div','bname',m.admin?'DLEO PLUG Support':'@'+OTHER));
b.appendChild(el('div','btxt',m.text));
var meta=el('div','bmeta');meta.appendChild(el('span','',hm(d)));
if(m.me){var tk=el('span','tick','✓✓');tk.setAttribute('data-id',m.id);if(m.id<=lastRead)tk.className+=' read';meta.appendChild(tk)}
b.appendChild(meta);row.appendChild(b);msgs.appendChild(row);if(m.id>last)last=m.id}
function ticks(){var t=msgs.querySelectorAll('.tick');for(var i=0;i<t.length;i++){if(+t[i].getAttribute('data-id')<=lastRead&&t[i].className.indexOf('read')<0)t[i].className+=' read'}}
function near(){return msgs.scrollHeight-msgs.scrollTop-msgs.clientHeight<140}
function down(){msgs.scrollTop=msgs.scrollHeight}
function poll(first){fetch(BASE+'/poll?after='+last+(document.hidden?'':'&seen=1'),{credentials:'same-origin',cache:'no-store'}).then(function(r){return r.json()}).then(function(d){var n=near(),mine=false;if(!loaded){loaded=true;var e=document.getElementById('empty');if(e)e.remove()}lastRead=d.lastread||lastRead;(d.msgs||[]).forEach(function(m){if(m.id>last){add(m);if(m.me)mine=true}});ticks();if(!msgs.children.length){var e2=el('div','cempty','No messages yet. Say hello 👋');e2.id='empty';msgs.appendChild(e2)}if(first===true||n||mine)down()}).catch(function(){})}
function grow(){box.style.height='auto';box.style.height=Math.min(box.scrollHeight,120)+'px'}
function send(){var t=box.value.trim();if(!t||busy)return;busy=true;var e=document.getElementById('empty');if(e)e.remove();var f=new FormData();f.append('message',t);box.value='';grow();fetch(BASE,{method:'POST',body:f,headers:{'X-Requested-With':'fetch'},credentials:'same-origin'}).then(function(r){if(!r.ok)throw 0;busy=false;poll(true)}).catch(function(){busy=false;box.value=t;grow();alert('Message not sent. Check your connection and try again.')})}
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
def chat_page(tid,subj,status,admin,other,back,base,action=""):
 if admin:
  av=f"<div class='chav chav2'>{esc((other or '?')[:1].upper())}</div>";name=esc(subj or"Support");sub=f"@{esc(other)} • Ticket #{tid} • {esc(status)}"
 else:
  av=f"<img class=chav src='{LOGO}' alt=''>";name="DLEO PLUG Support";sub=f"{esc(subj or 'Support')} • Ticket #{tid} • {esc(status)}"
 r=CHAT_TPL
 # fixed values first, user-provided values last
 for k,v in[("__FONT__",FONT),("__CSS__",CSS),("__BACK__",back),("__BASE__",base),("__ADMIN__","true"if admin else"false"),("__ACTION__",action),("__AVATAR__",av),("__OTHER__",json.dumps(str(other or"")).replace("</","<\\/")),("__SUB__",sub),("__NAME__",name)]:r=r.replace(k,v)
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
 try:return{"n":sup_unread(uid,web_is_admin(uid))}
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
  msg=request.form.get("message","").strip()[:4000]
  if msg:sup_add(tid,uid,False,msg);sup_notify(tid,uid,msg,f"🎧 Ticket #{tid} • New Reply (Website)",t[1])
  if request.headers.get("X-Requested-With")=="fetch":return{"ok":True}
  return redirect(f"/support/{tid}")
 sup_mark(tid,False)
 return chat_page(tid,t[1],t[2],False,"","/support",f"/support/{tid}")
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
 t=q("SELECT COUNT(*),COALESCE(SUM(sale_price),0),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s",(uid,),1);p=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status='paid'",(uid,),1);pend=q("SELECT COUNT(*),COALESCE(SUM(amount),0)FROM payouts WHERE owner_id=%s AND status!='paid'",(uid,),1)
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
 s=request.args.get("q","").strip().lower();rows=q("SELECT user_id,username,balance,spent,COALESCE(banned,FALSE),COALESCE(restricted,FALSE)FROM users ORDER BY user_id DESC LIMIT 100")or[]
 if s:rows=[r for r in rows if s in str(r[0])or s in str(r[1]or"").lower()]
 h=f"<h1>Manage Users 👥</h1><form><input name=q value='{esc(s)}' placeholder='Search ID or username...'></form>"
 for user_id,uname,b,spent,banned,restricted in rows:h+=f"<div class=card style='margin:10px 0'><span class=tag>@{esc(uname)} • {user_id}</span><p>Balance ₦{(b or 0):,} • Spent ₦{(spent or 0):,}</p><p class=muted>Banned: {banned} • Restricted: {restricted}</p><a class=btn href='/admin/support/start/{user_id}'>💬 Text User</a><form method=post action='/admin/users/{user_id}/balance'><input name=amount type=number placeholder='Amount, negative to remove'><button class=btn>Update Balance</button></form><form method=post action='/admin/users/{user_id}/ban'><button class='btn btn2'>Ban / Unban</button></form><form method=post action='/admin/users/{user_id}/restrict'><button class='btn btn2'>Restrict 24h / Unrestrict</button></form></div>"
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
 return redirect("/admin/users")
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
 if status=="paid":return"<b style='color:#ffd54a'>✅ Paid</b>"
 if status=="awaiting_bank":return"<b class=muted>Waiting for bank details</b>"
 return f"<b style='font-size:22px;color:#ffd54a;font-variant-numeric:tabular-nums;display:block;margin:6px 0' data-due='{due_ms(due)}' data-btn='{btn}'>{tleft_txt(due)}</b>"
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
 rows=q(sel+"WHERE p.status!='paid' ORDER BY p.due_at ASC,p.id LIMIT 80")or[]
 paid=q(sel+"WHERE p.status='paid' ORDER BY p.id DESC LIMIT 20")or[]
 h="<h1 class=pt>Pending Payouts 💸</h1><p class=sub>24 hours from sale. At zero, payout ready.</p>"
 if not rows:h+="<div class=card>No pending payout.</div>"
 for pid,owner,rl,det,sale,pct,amt,status,bank,due,cr,fn,un,bn,an,anm in rows:
  ready=status=="ready_to_pay"or(status=="countdown"and due_ms(due)<=time.time()*1000)
  bk=f"<div class=payr><span>Bank</span><b>{esc(bn or'-')}</b></div><div class=payr><span>Account No</span><b id=ac{pid}>{esc(an or'-')}</b></div><div class=payr><span>Account Name</span><b>{esc(anm or'-')}</b></div>"+(f"<button type=button class='sbtn y' onclick=\"copyEl('ac{pid}',this)\">📋 Copy Account Number</button>"if an else"<p class=muted>No bank details saved.</p>")
  h+=f"<div class=payc><span class=tag>Payout {pid} • {esc(rl or 'vendor')}</span><h3>{esc(fn or('@'+un if un else str(owner)))}</h3><p class=muted style='margin:0 0 6px'>@{esc(un or '-')} • ID {owner}</p>{pay_badge(status,due,'pb'+str(pid))}<div class=payr><span>Product</span><b>{esc(pay_product(det))}</b></div><div class=payr><span>Sale amount</span><b>₦{sale:,}</b></div><div class=payr><span>Vendor {pct}%</span><b style='color:#ffb800'>₦{amt:,}</b></div><div class=payr><span>Sale date</span><b>{esc(str(cr or'')[:16].replace('T',' '))} UTC</b></div>{bk}<form method=post action='/admin/payouts/{pid}/paid' id=pb{pid} style='{'' if ready else 'display:none'}' onsubmit=\"return confirm('Mark payout {pid} as paid?')\"><button class=btn>Mark as Paid ✅</button></form></div>"
 if paid:
  h+="<div class=sec>Paid History</div>"+"".join(f"<div class=list><b>{esc(fn or '@'+str(un or owner))}</b> • ₦{amt:,} • {esc(pay_product(det))}<div class=muted>Payout {pid} • ✅ Paid</div></div>"for pid,owner,rl,det,sale,pct,amt,status,bank,due,cr,fn,un,bn,an,anm in paid)
 return apage(uid,"Payouts","dashboard",h+COUNT_JS)
@web.route("/admin/payouts/<int:pid>/paid",methods=["POST"])
def dash_payout_paid(pid):
 uid=admin_uid()
 if uid and uid:
  r=q("SELECT owner_id,amount,status FROM payouts WHERE id=%s",(pid,),1)
  if r and r[2]!="paid":q("UPDATE payouts SET status='paid'WHERE id=%s",(pid,));send(r[0],f"✅ Payment Done\nPayout ID: {pid}\nAmount: ₦{r[1]:,}")
 return redirect("/admin/payouts")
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
 sb=suj_balance()
 h+=f"<div class=card style='margin-top:12px'><h3 style='margin-top:0'>🔌 Sujan Logs</h3><div class=row><span class=muted>Balance</span><b>{'🟢 ₦'+format(sb,',.2f')if sb is not None else'Could not read'}</b></div><form method=post action='/admin/sujan'><label>Default markup %</label><input name=SUJAN_PCT_DEFAULT value='{setting('SUJAN_PCT_DEFAULT'):g}' inputmode=decimal><label>Currency rate</label><input name=SUJAN_RATE value='{setting('SUJAN_RATE'):g}' inputmode=decimal><button class=btn>Save Sujan</button></form><a class=sbtn href='/admin/sujan'>Per-category markups + API test</a></div>"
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
 x=suj_get(pid);c,d=suj_raw(f"https://api.sujanlogsmarketplace.com/api/v1/products/{quote(pid,safe='')}/stock");CACHE.pop(f"suj_stock:{pid}",None)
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
@web.route("/admin/stats")
def dash_stats():
 uid=admin_uid()
 if not uid:return admin_denied()
 if not uid:return redirect("/admin")
 h=f"<h1>Stats 📊</h1><div class=card><div class=row><span class=muted>Users</span><b>{q('SELECT COUNT(*)FROM users',(),1)[0]}</b></div><div class=row><span class=muted>Numbers</span><b>{q('SELECT COUNT(*)FROM number_orders',(),1)[0]}</b></div><div class=row><span class=muted>Boost</span><b>{q('SELECT COUNT(*)FROM boost_orders',(),1)[0]}</b></div><div class=row><span class=muted>Log Stock</span><b>{q('SELECT COUNT(*)FROM log_stock WHERE status=%s',('available',),1)[0]}</b></div></div>"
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
ADMIN_CSS=".ahead{display:flex;justify-content:space-between;align-items:center;gap:12px;background:#0f0f14;border:1px solid #24242f;border-radius:18px;padding:12px 14px;max-width:760px;margin:auto}.abrand{display:flex;align-items:center;gap:12px;color:#fff;text-decoration:none}.abadge{width:46px;height:46px;border-radius:50%;object-fit:cover;background:#ffd54a;flex:none}.abrand b{display:block;font-size:19px;color:#fff}.abrand small{color:#a7a7b3}.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:12px 0}.stat{background:#14141b;border:1px solid #24242f;border-radius:16px;padding:12px 6px;text-align:center}.stat small{color:#a7a7b3;font-size:12px}.stat b{display:block;font-size:22px;margin-top:4px}.badge{display:inline-block;padding:4px 10px;border-radius:999px;font-size:11px;font-weight:900;text-transform:uppercase;letter-spacing:.4px;margin:6px 6px 0 0}.b-ok{background:rgba(255,213,74,.14);color:#ffd54a}.b-wait{background:rgba(255,213,74,.14);color:#ffd54a}.b-bad{background:rgba(255,255,255,.14);color:#ffffff}.b-info{background:rgba(167,167,179,.14);color:#d4d4dc}.sbtn{display:inline-block;padding:9px 14px;border-radius:11px;font-weight:800;font-size:13px;border:0;cursor:pointer;margin:8px 6px 0 0;background:#22222c;color:#fff;font-family:inherit;text-decoration:none}.sbtn.y{background:#ffd54a;color:#09090d}.sbtn.r{background:#2a2a35;color:#fff}.acts form{display:inline}.filters{display:grid;grid-template-columns:1fr 1fr;gap:8px}.awarn{border-color:#ffd54a;color:#ffd54a;margin:10px 0}.anote{border-color:#ffd54a;color:#ffd54a;margin:10px 0}.apis .row{padding:6px 0;border-bottom:1px solid #1c1c25}.apis .row:last-child{border:0}.bk{white-space:pre-wrap;word-break:break-word;background:#0f0f14;border:1px solid #2a2a35;padding:12px;border-radius:12px;margin:8px 0;font-family:ui-monospace,Menlo,monospace;font-size:13px;color:#fff}@media(max-width:520px){.stats{grid-template-columns:repeat(2,1fr)}}.mnav{display:flex;gap:6px;margin:12px 0 8px}.mnav a{flex:1;text-align:center;padding:10px 2px;border-radius:999px;background:#17171f;color:#d4d4dc;text-decoration:none;font-size:12px;font-weight:900;white-space:nowrap}.mnav a.on{background:#ffd54a;color:#09090d}.snav{display:flex;gap:6px;overflow-x:auto;padding-bottom:6px;margin-bottom:8px;scrollbar-width:none}.snav::-webkit-scrollbar{display:none}.snav a{flex:none;padding:8px 14px;border-radius:999px;background:#17171f;color:#d4d4dc;text-decoration:none;font-size:13px;font-weight:800}.snav a.on{background:#fff;color:#09090d}"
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
 path=request.path.rstrip("/");home=path=="/admin"
 b=bal(uid)[0]if uid else 0
 groups=[
  ("Dashboard","/admin",[("Overview","/admin"),("Payout History","/admin/admin-sales")]),
  ("Store","/admin/products",[("Products","/admin/products"),("Categories","/admin/categories"),("Add Log","/dashboard/add-log"),("My Logs","/dashboard/my-logs")]),
  ("All Orders","/admin/orders",[("All","/admin/orders"),("Logs","/admin/orders?type=logs"),("Numbers","/admin/orders?type=numbers"),("Boost","/admin/orders?type=boost")]),
  ("All Users","/admin/users",[("Users","/admin/users"),("Vendors","/admin/vendors"),("Payouts","/admin/payouts")]),
  ("Settings","/admin/rates",[("Rates","/admin/rates"),("Bulk Price","/admin/bulk-price"),("Bulk Balance","/admin/bulk-balance"),("Sujan","/admin/sujan"),("Export","/admin/export"),("Maintenance","/admin/maintenance"),("Announcement","/admin/announcement"),("Broadcast","/admin/broadcast")]),
 ]
 cur=groups[0]
 for g in groups:
  if any(path==u.split("?")[0] for _,u in g[2]):cur=g
 if path.startswith("/admin/products"):cur=groups[1]
 if path.startswith("/admin/orders"):cur=groups[2]
 if path.startswith(("/admin/users","/admin/vendors","/admin/payouts")):cur=groups[3]
 mnav="<div class=mnav>"+"".join(f"<a class='{'on'if g is cur else''}' href='{g[1]}'>{g[0]}</a>"for g in groups)+"</div>"
 full=request.full_path.rstrip("?")
 snav="<div class=snav>"+"".join(f"<a class='{'on'if full==u or path==u else''}' href='{u}'>{n}</a>"for n,u in cur[2])+"</div>"
 back="<a class='btn btn2' href='/profile'>⬅️ Back to Profile</a>"if home else ""
 saved="<div class='card anote'>✅ Saved. Changes are live now.</div>"if request.args.get("saved")else ""
 fab=""if path.startswith("/admin/support")else fab_html(uid,"/admin/support")
 return f"<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><meta name=robots content=noindex><meta name='theme-color' content='#09090d'>{FONT}<title>{esc(title)} | Admin</title><style>{CSS}{ADMIN_CSS}body{{padding-bottom:110px}}</style></head><body><div class=ahead><a class=abrand href='/admin'><img class=abadge src='{LOGO}' alt='DLEO PLUG'><div><b>dLeo Plug</b><small>Admin Dashboard</small></div></a><a class=bal href='/wallet'>₦{b:,}</a></div><main class=wrap>{mnav}{snav}{saved}{body}{back}</main>{fab}{COPY_JS}{FAST_JS}</body></html>"
def vpage(uid,title,body):
 """Vendor tool pages: inside Admin Dashboard layout for admin, Vendor Dashboard for vendors."""
 if web_is_admin(uid):return apage(uid,title,"dashboard",body)
 return page(uid,title,"dashboard","<a class='btn btn2 back' href='/vendor'>⬅️ Back to Vendor Dashboard</a>"+body+COPY_JS)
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
 h=f"<h1>Admin Dashboard 🛡️</h1><p class=sub>Everything for DLEO PLUG in one place. Changes save to the database and go live immediately.</p>{warn}<div class=stats><div class=stat><small>Users</small><b>{users:,}</b></div><div class=stat><small>Open chats</small><b class=price style='font-size:22px'>{open_t}</b></div><div class=stat><small>Needs check</small><b class=bad>{chk}</b></div><div class=stat><small>Payouts ready</small><b class=ok>{ready}</b></div></div>"
 h+=push_warn_html()+api_status_html()
 return apage(uid,"Admin Dashboard","home",h)
@web.route("/admin/support")
def admin_support():
 uid=admin_uid()
 if not uid:return admin_denied()
 support_init();st=request.args.get("st","open")
 if st not in("open","closed","all"):st="open"
 rows=sup_list(None,True,""if st=="all"else st)
 chips="<div class=cats>"+"".join(f"<a class='chip{' on'if st==k else''}' href='/admin/support?st={k}'>{t}</a>"for k,t in[("open","Open"),("closed","Closed"),("all","All")])+"</div>"
 h=f"<h1>Support 🎧</h1><p class=sub>All chats from the website and Telegram. Replies sync both ways.</p>{chips}<div class=card style='margin:12px 0'><form method=post action='/admin/support/start'><input name=target placeholder='Enter User ID or username' required><button class=btn>💬 Text User First</button></form></div>"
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
  msg=request.form.get("message","").strip()[:4000]
  if msg:sup_admin_reply(tid,t[0],msg,uid)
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
  h+=f"<div class=card style='margin:8px 0;padding:10px 12px'><div style='display:flex;justify-content:space-between;gap:10px;align-items:center'><b style='white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:14px'>{esc(c)} • {esc(t)}</b><b class=price style='font-size:14px;flex:none'>₦{(pr or 0):,}</b></div><p class=muted style='margin:4px 0 0;font-size:12px;text-transform:uppercase'>Stock {n} • {esc(stt)} • by {esc(who)}</p>{extra}<div class=acts style='margin-top:6px'><a class=sbtn style='padding:7px 11px;margin-top:4px' href='/admin/products/{pid}/edit'>✏️ Edit</a><form method=post action='/admin/products/{pid}/delete' onsubmit=\"return confirm('Remove this log and its unsold logs? Sold logs stay in buyers\\' history.')\"><button class='sbtn r' style='padding:7px 11px;margin-top:4px'>🗑 Delete</button></form><form method=post action='/admin/products/{pid}/toggle'><button class='sbtn y' style='padding:7px 11px;margin-top:4px'>{'⏸️ Pause'if stt=='active'else'▶️ Resume'}</button></form></div></div>"
 if len(shown)>200:h+="<p class=muted>Showing first 200 store logs. Use search to find others.</p>"
 for x in ashown[:200]:
  rate=setting("SUJAN_RATE")or 1
  h+=f"<div class=card style='margin:8px 0;padding:10px 12px'><div style='display:flex;justify-content:space-between;gap:10px;align-items:center'><b style='white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:14px'>[Sujan API • {esc(x['cat'])}] | {esc(x['title'])}</b><b class=price style='font-size:14px;flex:none'>₦{x['price']:,}</b></div><p class=muted style='margin:4px 0 0;font-size:12px;text-transform:uppercase'>Stock {esc(sstock(x))if x['stock']!=0 else 0} • {'Active'if x['stock']!=0 else'Out of stock'} • Cost ₦{x['cost']*rate:,.0f} • Markup {x['pct']:g}%</p><div class=acts style='margin-top:6px'><a class=sbtn style='padding:7px 11px;margin-top:4px' href='/admin/sujan'>🔌 Markup</a><a class=sbtn style='padding:7px 11px;margin-top:4px' href='/admin/orders?src=sujan'>🛍️ Orders</a></div></div>"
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
  if not cat or not title or price<=0:return redirect(f"/admin/products/{pid}/edit")
  q("UPDATE log_products SET category=%s,title=%s,description=%s,price=%s WHERE id=%s",(cat,title,desc,price,pid))
  for k,v in request.form.items():
   if k.startswith("details_") and v.strip():
    sid_=k.split("_",1)[1]
    if sid_.isdigit():q("UPDATE log_stock SET details=%s,preview=%s WHERE id=%s AND product_id=%s AND status IN('available','paused')",(v.strip(),request.form.get(f"preview_{sid_}","").strip(),int(sid_),pid))
  backs=[(l.strip(),p.strip()) for l,p in zip(request.form.getlist("new_log"),request.form.getlist("new_preview")) if l.strip()]
  if backs:stock_insert(pid,backs)
  return redirect("/admin/products?saved=1")
 opts="".join(f"<option{' selected'if c==r[0] else''}>{esc(c)}</option>"for c in _cats())
 rows=q("SELECT id,details,preview FROM log_stock WHERE product_id=%s AND status IN('available','paused') ORDER BY id",(pid,))or[]
 boxes="".join(f"<div style='border:1px solid #333;border-radius:14px;padding:14px;margin:14px 0'><label><span style='color:#f5c518'>STOCK {i}</span> Log * required (buyer sees it only after payment)</label><textarea name=details_{sid_} rows=3 placeholder='email|password|2fa...'>{esc(det)}</textarea><label>Preview Details (optional, buyer sees this before buying)</label><textarea name=preview_{sid_} rows=2 placeholder='e.g. profile link: || Page link: || or other preview details'>{esc(pv)}</textarea></div>"for i,(sid_,det,pv) in enumerate(rows,1))
 h=f"<h1>Edit Log ✏️</h1><div class=card><form method=post><label>Category</label><select name=category required>{opts}</select><label>Title</label><input name=title required value='{esc(r[1])}'><label>Description</label><textarea name=description rows=4>{esc(r[2])}</textarea><label>Price (₦)</label><input name=price type=number min=1 required value='{esc(r[3])}'>{boxes}<div id=moreboxes></div><button type=button class='btn btn2' onclick='addMore()'>+ Add More Stock</button><button class=btn>Save</button></form><a class='btn btn2' href='/admin/products'>Cancel</a></div><script>function addMore(){{var d=document.createElement('div');d.innerHTML=\"<label>New Backend</label><textarea name=new_log rows=3></textarea><label>Preview Details</label><textarea name=new_preview rows=2></textarea>\";document.getElementById('moreboxes').appendChild(d)}}</script>"
 return apage(uid,"Edit Product","products",h)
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
 h=f"<h1>Backend 🔑</h1><div class=card><span class=tag>{esc(r[0])}</span><h3>{esc(r[1])}</h3><p class=muted>₦{(r[2] or 0):,} • Title {esc(r[3])}</p><span class='badge b-ok'>Available {av}</span><span class='badge b-wait'>Paused {pa}</span><span class='badge b-info'>Sold {so}</span><div class=acts><a class=sbtn href='{edit_url}'>✏️ Edit Log</a><a class=sbtn href='{back_url}'>⬅️ Back to Logs</a></div></div>"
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
 typ=request.args.get("type","all")
 src=request.args.get("src","");w=" AND COALESCE(s.source,'')='sujan'"if src=="sujan"else(" AND COALESCE(s.source,'')<>'sujan'"if src=="store"else"")
 cards=[]
 if typ in("all","logs"):
  rows=q("SELECT s.id,COALESCE(p.category,s.api_category),COALESCE(p.title,s.api_title),COALESCE(s.sold_price,p.price),s.status,s.sold_at,s.buyer_id,u.username,COALESCE(s.source,''),s.details,s.api_cost,COALESCE(NULLIF(s.external_id,''),s.id::text)FROM log_stock s LEFT JOIN log_products p ON p.id=s.product_id LEFT JOIN users u ON u.user_id=s.buyer_id WHERE s.status NOT IN('available','paused')"+w+" ORDER BY(s.status='api_check')DESC,s.id DESC LIMIT 50")or[]
  for oid,c,ti,pr,stt,at,buyer,un,src_,det,cost,shown_id in rows:
   costs=f" • Cost ₦{(cost or 0)*(setting('SUJAN_RATE')or 1):,.0f}"if src_=="sujan"and cost else""
   x=f"<div class=card style='margin:10px 0'><span class=tag>🪵 Log • {'Sujan API'if src_=='sujan'else'Store'} • Order {esc(shown_id)if stt!='api_check'else'Pending'}</span><h3>{esc(' | '.join(v for v in(c,ti)if v))}</h3><p class=muted>@{esc(un or'-')} ({buyer}) • ₦{(pr or 0):,}{costs} • {esc(str(at or'')[:16])}</p>{_badge(stt)}"
   if stt in("api_check","processing"):x+=f"<p class=muted>Sujan did not answer. Check your Sujan order history, then deliver or refund.</p><form method=post action='/admin/orders/{oid}/deliver'><textarea name=details rows=3 required placeholder='Paste the log details from Sujan'></textarea><button class='sbtn y'>Deliver</button></form><form method=post action='/admin/orders/{oid}/refund' onsubmit=\"return confirm('Refund this buyer?')\"><button class='sbtn r'>Refund</button></form>"
   elif det:x+=f"<details><summary class=muted style='margin-top:8px;cursor:pointer'>Show backend / delivery</summary><div class=bk id=od{oid}>{esc(det)}</div><button type=button class=sbtn onclick=\"copyEl('od{oid}',this)\">📋 Copy</button></details>"
   cards.append((str(at or""),x+"</div>"))
 if typ in("all","numbers"):
  rows=q("SELECT n.id,n.number_title,n.phone,n.price,n.status,n.external_id,n.code,n.created_at,n.user_id,u.username FROM number_orders n LEFT JOIN users u ON u.user_id=n.user_id ORDER BY n.id DESC LIMIT 50")or[]
  for oid,ti,phone,pr,stt,ext,code,at,buyer,un in rows:
   det=f"Number: {phone or'-'}\nCode/OTP: {code or'Not yet'}\nExternal ID: {ext or'-'}"
   x=f"<div class=card style='margin:10px 0'><span class=tag>📞 Number • Order {oid}</span><h3>{esc(ti or'Number')}</h3><p class=muted>@{esc(un or'-')} ({buyer}) • ₦{(pr or 0):,} • {esc(str(at or'')[:16])}</p>{_badge(stt)}<details><summary class=muted style='margin-top:8px;cursor:pointer'>Show delivery</summary><div class=bk id=no{oid}>{esc(det)}</div><button type=button class=sbtn onclick=\"copyEl('no{oid}',this)\">📋 Copy</button></details></div>"
   cards.append((str(at or""),x))
 if typ in("all","boost"):
  rows=q("SELECT b.id,b.title,b.link,b.price,b.qty,b.status,b.external_id,b.created_at,b.user_id,u.username FROM boost_orders b LEFT JOIN users u ON u.user_id=b.user_id ORDER BY b.id DESC LIMIT 50")or[]
  for oid,ti,link,pr,qty,stt,ext,at,buyer,un in rows:
   det=f"Link: {link or'-'}\nQuantity: {qty or 0:,}\nExternal ID: {ext or'-'}"
   x=f"<div class=card style='margin:10px 0'><span class=tag>🚀 Boost • Order {oid}</span><h3>{esc(ti or'Boost')}</h3><p class=muted>@{esc(un or'-')} ({buyer}) • ₦{(pr or 0):,} • Qty {qty or 0:,} • {esc(str(at or'')[:16])}</p>{_badge(stt)}<details><summary class=muted style='margin-top:8px;cursor:pointer'>Show delivery</summary><div class=bk id=bo{oid}>{esc(det)}</div><button type=button class=sbtn onclick=\"copyEl('bo{oid}',this)\">📋 Copy</button></details></div>"
   cards.append((str(at or""),x))
 cards.sort(key=lambda z:z[0],reverse=True)
 chips="<div class=cats>"+"".join(f"<a class='chip{' on'if src==k else''}' href='/admin/orders?type=logs{('&src='+k)if k else''}'>{lab}</a>"for k,lab in[("","All Logs"),("store","Store"),("sujan","Sujan API")])+"</div>"if typ=="logs"else""
 h=f"<h1>All Orders 🛍️</h1><p class=sub>Logs + Numbers + Boost, with delivery / backend details</p>{chips}"
 h+="".join(x for _,x in cards[:100])if cards else"<div class=card>No orders yet.</div>"
 return apage(uid,"All Orders","orders",h)
@web.route("/admin/orders/<int:oid>/deliver",methods=["POST"])
def admin_order_deliver(oid):
 if not admin_ok():return admin_denied()
 d=request.form.get("details","").strip()
 r=q("UPDATE log_stock SET status='sold',details=%s WHERE id=%s AND status IN('api_check','processing')RETURNING buyer_id,api_title,COALESCE(NULLIF(external_id,''),id::text)",(d,oid),1)if d else None
 if r:send(r[0],f"✅ Your log order {r[2]} is ready.\n{r[1] or''}\n\n{d}")
 return redirect("/admin/orders")
@web.route("/admin/orders/<int:oid>/refund",methods=["POST"])
def admin_order_refund(oid):
 if not admin_ok():return admin_denied()
 r=q("UPDATE log_stock SET status='api_refunded' WHERE id=%s AND status IN('api_check','processing')RETURNING buyer_id,sold_price,COALESCE(NULLIF(external_id,''),id::text)",(oid,),1)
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
 "ALTER TABLE payments ADD COLUMN IF NOT EXISTS reminders INT DEFAULT 0"]:
  try:q(s)
  except Exception as e:print("INIT2",s[:60],repr(e),flush=True)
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
   payload=json.dumps({"title":str(title)[:80],"body":str(body)[:220],"url":clean_link(url)or"/","icon":LOGO})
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
  notify_user(r[0],"🎁 Referral bonus",f"🎁 ₦100 referral bonus credited!\n@{un} funded their wallet for the first time.\nNew balance ₦{bal(r[0])[0]:,}","/refer")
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
  ts=_ts(at);out.append({"icon":icon,"title":str(title or"")[:80],"ts":ts,"date":fmt_ts(ts),"amt":int(amt or 0),"amt_txt":("+₦"if(amt or 0)>0 and status not in("Canceled","Pending")else"-₦"if(amt or 0)<0 else"₦")+format(abs(int(amt or 0)),","),"status":status,"kind":kind,"id":id_,"extra":extra or{},"cb":cb})
 for ref,a,st,at in q("SELECT ref,amount,status,created_at FROM payments WHERE user_id=%s ORDER BY created_at DESC NULLS LAST LIMIT %s",(uid,limit))or[]:
  s=PAY_ST.get(str(st),str(st or"Pending").title())
  add("💰","Wallet funding",at,a,s,"pay",ref,{"ref":ref,"pending":st=="pending"},f"payv:{ref}"if st=="pending"else None)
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
  cl="muted"if x["status"]in("Canceled","Pending")else"ok"if x["amt"]>0 else"bad"if x["amt"]<0 else"muted"
  h+=f"<details class=txr><summary><span class=txi>{x['icon']}</span><div class=txm><b>{esc(x['title'])}</b><small>{esc(x['date'])}</small></div><div class=txa><b class={cl}>{esc(x['amt_txt'])}</b><small>{esc(x['status'])}</small></div></summary><div class=txd>{d}</div></details>"
 return h+COPY_JS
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
 return f"<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>{FONT}<link rel=manifest href='/manifest.json'><meta name=theme-color content='#09090d'><title>Maintenance | DLEO PLUG</title><style>{CSS}</style></head><body><main class=wrap style='text-align:center;padding-top:40px'><img src='{LOGO}' alt='DLEO PLUG' style='width:84px;height:84px;border-radius:50%;object-fit:cover;background:#ffd54a'><h1>DLEO <span style='color:#ffd54a'>PLUG</span></h1><div class=card style='text-align:center'><div style='font-size:44px'>🛠️</div><h3>Under maintenance</h3><p style='line-height:1.7'>{t}</p><p class=muted>Buying and wallet funding are paused for now. Your balance is safe.</p><a class=btn href='/'>🔄 Try again</a></div><details style='margin-top:18px'><summary class=muted style='cursor:pointer'>Admin login</summary><div class=card style='text-align:left;margin-top:8px'><form method=post action='/email-login'><input type=hidden name=next value='/admin'><label>Email</label><input type=email name=email required><label>Password</label><input type=password name=password required><button class=btn>Log In</button></form><a class='btn btn2' href='{BOTLINK}?start=weblogin'>✈️ Continue with Telegram</a></div></details></main></body></html>"
@web.before_request
def _csrf():
 if request.method!="POST":return None
 if "webhook" in request.path:return None
 if request.path in("/email-login","/register"):
  ip=(request.headers.get("X-Forwarded-For")or request.remote_addr or"").split(",")[0].strip()
  em=request.form.get("email","").strip().lower()if request.path=="/email-login"else""
  for k in([f"rl:{request.path}:{ip}"]+([f"rl:email:{em}"]if em else[])):
   n,t=CACHE.get(k,(0,0))
   if time.time()-t>300:n,t=0,time.time()
   n+=1;CACHE[k]=(n,t)
   if n>5:return login_back("wait","register"if request.path=="/register"else"login")
 o=request.headers.get("Origin")or request.headers.get("Referer")or""
 if o and urlparse(o).netloc not in("dleoplug.com.ng","www.dleoplug.com.ng"):return"Bad origin",403
 return None
@web.before_request
def _gate():
 try:
  r=request.args.get("ref","")
  if r and re.fullmatch(r"-?\d{1,19}",r):g.setref=r
  if not maint_on():return None
  p=request.path
  if p.startswith(("/static","/admin","/paystack","/ann/","/push/"))or p in("/manifest.json","/sw.js","/login","/email-login","/logout","/favicon.ico","/support/unread"):return None
  if web_is_admin(web_uid()):return None
  return maint_page(),503
 except Exception as e:print("GATE",repr(e),flush=True);return None
@web.after_request
def _after(resp):
 try:
  r=getattr(g,"setref",None)
  if r and not request.cookies.get("dleo_ref")and str(web_uid()or"")!=r:resp.set_cookie("dleo_ref",r,max_age=30*86400,httponly=True,secure=True,samesite="Lax")
 except Exception:pass
 resp.headers["X-Frame-Options"]="DENY"
 resp.headers["X-Content-Type-Options"]="nosniff"
 resp.headers["Referrer-Policy"]="strict-origin-when-cross-origin"
 resp.headers["Strict-Transport-Security"]="max-age=31536000"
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
CSS+=(".bell{position:relative;display:inline-flex;align-items:center;justify-content:center;width:40px;height:40px;border-radius:50%;background:#17171f;border:1px solid #2a2a35;font-size:18px;text-decoration:none}.bell i{position:absolute;top:-4px;right:-4px;min-width:20px;height:20px;padding:0 5px;border-radius:10px;background:#ffd54a;color:#09090d;font-style:normal;font-size:11px;font-weight:900;display:flex;align-items:center;justify-content:center}"
".txr{background:#14141b;border:1px solid #24242f;border-radius:16px;margin:8px 0;overflow:hidden}.txr summary{display:flex;align-items:center;gap:10px;padding:12px 14px;cursor:pointer;list-style:none;color:#fff}.txr summary::-webkit-details-marker{display:none}.txr[open]{border-color:#ffd54a}.txi{width:40px;height:40px;border-radius:50%;background:#22222c;display:flex;align-items:center;justify-content:center;font-size:19px;flex:none}.txm{flex:1;min-width:0}.txm b{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:14px}.txm small,.txa small{display:block;color:#a7a7b3;font-size:12px}.txa{text-align:right;flex:none}.txa b{display:block;font-size:14px}.txd{padding:4px 14px 14px;border-top:1px solid #1c1c25}"
".sbtn{display:inline-block;padding:9px 14px;border-radius:11px;font-weight:800;font-size:13px;border:0;cursor:pointer;margin:8px 6px 0 0;background:#22222c;color:#fff;font-family:inherit;text-decoration:none}.sbtn.y{background:#ffd54a;color:#09090d}"
".annp{position:fixed;inset:0;z-index:120;display:flex;align-items:center;justify-content:center;padding:16px}.annback{position:absolute;inset:0;background:rgba(0,0,0,.8)}.anncard{position:relative;width:100%;max-width:420px;max-height:90vh;overflow:auto;background:#14141b;border:1px solid #ffd54a;border-radius:22px;padding:22px 18px 18px;color:#fff;text-align:center}.annimg{display:block;width:100%;max-height:260px;object-fit:cover;border-radius:14px;margin:6px 0 10px;background:#09090d}.anncard h2{margin:6px 0;font-size:21px;color:#ffd54a}.anntxt{color:#fff;white-space:pre-wrap;line-height:1.55;font-size:15px}.annx{position:absolute;top:10px;right:10px;width:34px;height:34px;border-radius:50%;border:0;background:#22222c;color:#fff;font-size:20px;cursor:pointer}"
".instbar{display:flex;align-items:center;gap:8px;background:#14141b;border:1px solid #ffd54a;border-radius:16px;padding:10px 12px;margin:12px 0}.instbar span{flex:1;font-size:14px;font-weight:700}.instbar button{border:0;border-radius:10px;padding:8px 12px;font-weight:900;cursor:pointer;background:#ffd54a;color:#09090d;font-family:inherit}.instbar button.x{background:#22222c;color:#fff}.ihelp{white-space:pre-line;text-align:left;line-height:1.8;font-size:15px}.bcban{border-color:#ffd54a;margin-top:12px}")
MANIFEST=json.dumps({"name":"dLeo Plug","short_name":"dLeo Plug","description":"Logs • Numbers • Boost","id":"/","start_url":"/?source=app","scope":"/","display":"standalone","orientation":"portrait","background_color":"#09090d","theme_color":"#09090d","icons":[{"src":LOGO,"sizes":"192x192","type":"image/png","purpose":"any"},{"src":LOGO,"sizes":"512x512","type":"image/png","purpose":"any"},{"src":LOGO,"sizes":"512x512","type":"image/png","purpose":"maskable"}]})
SW_JS="""self.addEventListener('install',function(e){self.skipWaiting()});
self.addEventListener('activate',function(e){e.waitUntil(self.clients.claim())});
self.addEventListener('fetch',function(e){if(e.request.mode!=='navigate')return;e.respondWith(fetch(e.request).catch(function(){return new Response('<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><body style="background:#09090d;color:#fff;font-family:sans-serif;text-align:center;padding:48px 20px"><h2>DLEO <span style="color:#ffd54a">PLUG</span></h2><p style="color:#a7a7b3">You are offline. Check your connection and try again.</p></body>',{headers:{'Content-Type':'text/html; charset=utf-8'}})}))});
self.addEventListener('push',function(e){var d={};try{d=e.data.json()}catch(x){d={title:'DLEO PLUG',body:e.data?e.data.text():''}}e.waitUntil(self.registration.showNotification(d.title||'DLEO PLUG',{body:d.body||'',icon:d.icon||'/static/icon.png.PNG',badge:'/static/icon.png.PNG',data:{url:d.url||'/'}}))});
self.addEventListener('notificationclick',function(e){e.notification.close();var u=new URL((e.notification.data&&e.notification.data.url)||'/',self.location.origin).href;e.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(function(cs){for(var i=0;i<cs.length;i++){var c=cs[i];if(c.url.indexOf(self.location.origin)===0&&'focus' in c){return c.focus().then(function(w){return w&&w.navigate?w.navigate(u):null}).catch(function(){return clients.openWindow(u)})}}return clients.openWindow(u)}))});
"""
web.add_url_rule("/robots.txt",endpoint="robots_txt",view_func=lambda:("User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /wallet\nSitemap: https://dleoplug.com.ng/sitemap.xml\n",200,{"Content-Type":"text/plain"}))
def sitemap_xml2():
 urls=["/","/numbers","/boost","/become-vendor"]+[f"/numbers/{c}" for c in PIN_C]+[f"/boost/{p.lower()}" for p in PLAT]
 try:urls+=[f"/product/{r[0]}" for r in(q("SELECT id FROM log_products WHERE COALESCE(status,'active')='active'")or[])]
 except:pass
 x="\n".join(f"<url><loc>{SITE}{u}</loc></url>" for u in urls)
 return ("<?xml version='1.0' encoding='UTF-8'?>\n<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>\n"+x+"\n</urlset>",200,{"Content-Type":"application/xml"})
web.add_url_rule("/sitemap.xml",endpoint="sitemap_xml",view_func=sitemap_xml2)
web.add_url_rule("/favicon.ico",endpoint="favicon",view_func=lambda:redirect(LOGO))
web.add_url_rule("/manifest.json",endpoint="web_manifest2",view_func=lambda:(MANIFEST,200,{"Content-Type":"application/manifest+json","Cache-Control":"no-cache"}))
web.add_url_rule("/sw.js",endpoint="web_sw",view_func=lambda:(SW_JS,200,{"Content-Type":"application/javascript","Service-Worker-Allowed":"/","Cache-Control":"no-cache"}))
PWA_HTML="""<div id=insthelp class=lm><div class=lmback onclick="document.getElementById('insthelp').classList.remove('open')"></div><div class=lmcard><button type=button class=lmx onclick="document.getElementById('insthelp').classList.remove('open')">&times;</button><img class=lmlogo src='/static/icon.png.PNG' alt=''><h2 class=lmh>Install DLEO <b>PLUG</b></h2><div class=ihelp id=ihtext></div><button type=button class=btn onclick="document.getElementById('insthelp').classList.remove('open')">OK</button></div></div><script>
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
  new="<span class=tag>New</span> "if i>seen else""
  h+=f"<div class=card style='margin:10px 0{';border-color:#ffd54a'if i>seen else''}'>{new}<h3>{esc(t)}</h3><p style='white-space:pre-wrap;margin:0'>{esc(b)}</p><p class=muted>{esc(fmt_ts(_ts(at)))}</p>{f'<a class=btn href={chr(39)}{esc(l)}{chr(39)}>Open</a>'if l else''}</div>"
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
 h+=f"<div class=card style='margin-top:12px{';border-color:#ffd54a'if request.args.get('off')else''}'><h3 style='margin-top:0'>We are back 📢</h3><p class=muted>Optional: tell everybody the shop is open again (website + Telegram + phone notifications).</p><form method=post action='/admin/maintenance/back' onsubmit=\"this.querySelector('button').disabled=true\"><input type=hidden name=nonce value='{secrets.token_hex(8)}'><button class='btn btn2'>Send “We are back” broadcast</button></form></div>"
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
 h+=f"<div class=sec>Live preview</div><div style='position:relative;background:#09090d;border:1px dashed #2a2a35;border-radius:18px;padding:18px'><div id=apv></div></div><script>(function(){{var CUR='{esc(a['img_url'])}';function v(i){{return document.getElementById(i).value}}var fileUrl='';document.getElementById('af').addEventListener('change',function(){{var f=this.files[0];fileUrl=f?URL.createObjectURL(f):'';r()}});function r(){{var c=document.createElement('div');c.className='anncard';var x=document.createElement('button');x.type='button';x.className='annx';x.innerHTML='&times;';c.appendChild(x);var im=fileUrl||v('ai')||CUR;if(im){{var g=document.createElement('img');g.className='annimg';g.src=im;c.appendChild(g)}}var h=document.createElement('h2');h.textContent=v('at');c.appendChild(h);var t=document.createElement('div');t.className='anntxt';t.textContent=v('ax');c.appendChild(t);if(v('ab')){{var b=document.createElement('a');b.className='btn';b.textContent=v('ab');b.href='javascript:void(0)';c.appendChild(b)}}var p=document.getElementById('apv');p.innerHTML='';p.appendChild(c)}}['at','ax','ai','ab','al'].forEach(function(i){{document.getElementById(i).addEventListener('input',r)}});r()}})()</script>"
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
def main():
 if not DB:print("WARNING: env DATABASE_URL is MISSING - the bot and website cannot load data.",flush=True)
 try:init();support_init();init2()
 except Exception as e:print("DB INIT FAILED",repr(e),flush=True)
 threading.Thread(target=lambda:web.run(host="0.0.0.0",port=int(os.getenv("PORT","10000"))),daemon=True).start()
 threading.Thread(target=low_loop,daemon=True).start();threading.Thread(target=payout_loop,daemon=True).start();threading.Thread(target=pay_loop,daemon=True).start();threading.Thread(target=monitor_loop,daemon=True).start()
 threading.Thread(target=countries,daemon=True).start();threading.Thread(target=services,daemon=True).start();threading.Thread(target=suj_test_print,daemon=True).start()
 if not TOKEN:
  print("WARNING: env BOT_TOKEN is MISSING - Telegram bot is off, website keeps running.",flush=True)
  while True:time.sleep(3600)
 app=Application.builder().token(TOKEN).concurrent_updates(True).build()
 app.add_handler(CommandHandler("start",start));app.add_handler(CommandHandler("approve_vendor",approve_cmd))
 app.add_handler(CallbackQueryHandler(cb));app.add_handler(MessageHandler((filters.TEXT|filters.PHOTO|filters.VIDEO)&~filters.COMMAND,msg));app.add_error_handler(err)
 print("BOT STARTED",flush=True);app.run_polling(drop_pending_updates=True)
if __name__=="__main__":main()
