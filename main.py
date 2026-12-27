import os,re,math,uuid,time,asyncio,threading,requests,psycopg,hmac,hashlib
from datetime import datetime,timezone,timedelta
from flask import Flask,request
from telegram import InlineKeyboardButton as B,InlineKeyboardMarkup as M
from telegram.ext import Application,CommandHandler,CallbackQueryHandler,MessageHandler,filters
def env(*n,d=""):
 for x in n:
  if os.getenv(x,"").strip():return os.getenv(x).strip()
 return d
TOKEN=env("BOT_TOKEN","TELEGRAM_BOT_TOKEN");DB_URL=env("DATABASE_URL");PAYSTACK=env("PAYSTACK_SECRET_KEY","PAYSTACK_SECRET");SUPER=env("SUPER_ADMIN_USERNAME","SUPER_ADMIN",d="hardesoy3").replace("@","").lower()
SIM_URL=env("FIVESIM_API_URL",d="https://5sim.net/v1").rstrip("/")
if not SIM_URL.endswith("/v1"):SIM_URL+="/v1"
SIM_KEY=env("FIVESIM_API_KEY");GLOBE_URL=env("GLOBERBOOST_API_URL",d="https://globerboost.com/api/v2");GLOBE_KEY=env("GLOBERBOOST_API_KEY")
MIN_FUND=100;CACHE={};BOOST_CACHE={};SET_CACHE={};LOCKS=set();SIM_H={"Authorization":f"Bearer {SIM_KEY}","Accept":"application/json"}
POP_C=["usa","england","canada","australia","germany","france","netherlands","spain","italy","india","nigeria","brazil","indonesia","philippines","vietnam","russia","ukraine","poland","turkey","mexico","ghana","kenya","south africa"]
POP_P=["whatsapp","telegram","facebook","instagram","google","signal","gmail","youtube","tiktok","twitter","discord","snapchat","microsoft","apple","amazon","netflix","paypal","binance","uber","linkedin","spotify"]
PLATFORMS=["Instagram","TikTok","WhatsApp","Telegram","Facebook","YouTube","Twitter","Spotify","Snapchat","Discord","Other"]
def q(sql,a=(),one=False):
 with psycopg.connect(DB_URL,autocommit=True,connect_timeout=10) as c:
  with c.cursor() as cur:
   cur.execute(sql,a)
   if cur.description:
    r=cur.fetchall();return r[0] if one and r else (None if one else r)
def init():
 for s in ["CREATE TABLE IF NOT EXISTS users(user_id BIGINT PRIMARY KEY,username TEXT,balance BIGINT DEFAULT 0,spent BIGINT DEFAULT 0,ref_by BIGINT,ref_paid BOOLEAN DEFAULT FALSE)","ALTER TABLE users ADD COLUMN IF NOT EXISTS ref_paid BOOLEAN DEFAULT FALSE","CREATE TABLE IF NOT EXISTS admins(username TEXT PRIMARY KEY,added_by TEXT)","CREATE TABLE IF NOT EXISTS vendors(username TEXT PRIMARY KEY,user_id BIGINT)","CREATE TABLE IF NOT EXISTS vendor_apps(id SERIAL PRIMARY KEY,user_id BIGINT,username TEXT,name TEXT,email TEXT,whatsapp TEXT,calling TEXT,bank TEXT,account_number TEXT,status TEXT DEFAULT 'pending',created_at TEXT)","CREATE TABLE IF NOT EXISTS bans(user_id BIGINT PRIMARY KEY,until TIMESTAMP,reason TEXT)","CREATE TABLE IF NOT EXISTS log_products(id SERIAL PRIMARY KEY,category TEXT,title TEXT,description TEXT,price BIGINT,paused BOOLEAN DEFAULT FALSE,owner_id BIGINT)","ALTER TABLE log_products ADD COLUMN IF NOT EXISTS owner_id BIGINT","ALTER TABLE log_products ADD COLUMN IF NOT EXISTS paused BOOLEAN DEFAULT FALSE","CREATE TABLE IF NOT EXISTS log_stock(id SERIAL PRIMARY KEY,product_id INT,profile_link TEXT,backend_details TEXT,status TEXT DEFAULT 'available',buyer_id BIGINT,sold_at TEXT,price BIGINT DEFAULT 0,owner_id BIGINT)","ALTER TABLE log_stock ADD COLUMN IF NOT EXISTS owner_id BIGINT","ALTER TABLE log_stock ADD COLUMN IF NOT EXISTS price BIGINT DEFAULT 0","CREATE TABLE IF NOT EXISTS vendor_sales(id SERIAL PRIMARY KEY,vendor_id BIGINT,buyer_id BIGINT,stock_id INT,price BIGINT,earning BIGINT,commission BIGINT,status TEXT DEFAULT 'pending',bank TEXT,payout_time TIMESTAMP DEFAULT NOW()+INTERVAL '24 hours')","CREATE TABLE IF NOT EXISTS admin_sales(id SERIAL PRIMARY KEY,admin_id BIGINT,buyer_id BIGINT,stock_id INT,price BIGINT,earning BIGINT,commission BIGINT,status TEXT DEFAULT 'pending',bank TEXT,payout_time TIMESTAMP DEFAULT NOW()+INTERVAL '24 hours')","CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT)","CREATE TABLE IF NOT EXISTS payments(ref TEXT PRIMARY KEY,user_id BIGINT,amount BIGINT,status TEXT DEFAULT 'pending')","CREATE TABLE IF NOT EXISTS transactions(id SERIAL PRIMARY KEY,user_id BIGINT,amount BIGINT,type TEXT,note TEXT,created_at TEXT)","CREATE TABLE IF NOT EXISTS number_orders(id SERIAL PRIMARY KEY,user_id BIGINT,number_title TEXT,phone TEXT,price BIGINT,status TEXT DEFAULT 'active',external_id TEXT,created_at TEXT,code TEXT,country TEXT,service TEXT)","CREATE TABLE IF NOT EXISTS boost_orders(id SERIAL PRIMARY KEY,user_id BIGINT,title TEXT,link TEXT,price BIGINT,qty BIGINT,status TEXT DEFAULT 'processing',external_id TEXT,created_at TEXT,platform TEXT,remains BIGINT,refunded BOOLEAN DEFAULT FALSE)","CREATE TABLE IF NOT EXISTS support_active(user_id BIGINT PRIMARY KEY,order_ref TEXT)","CREATE TABLE IF NOT EXISTS number_prices(country_code TEXT,product_code TEXT,price BIGINT,PRIMARY KEY(country_code,product_code))"]:q(s)
 for fn in (payout_loop,preload_boost,daily_loop,lowbal_loop):threading.Thread(target=fn,daemon=True).start()
def now():return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
def ensure(u,ref=None):q("INSERT INTO users(user_id,username,ref_by) VALUES(%s,%s,%s) ON CONFLICT(user_id) DO UPDATE SET username=EXCLUDED.username",(u.id,u.username,ref))
def bal(uid):
 q("INSERT INTO users(user_id) VALUES(%s) ON CONFLICT DO NOTHING",(uid,));r=q("SELECT balance,spent FROM users WHERE user_id=%s",(uid,),1);return r[0],r[1]
def tx(uid,amt,typ,note):q("INSERT INTO transactions(user_id,amount,type,note,created_at) VALUES(%s,%s,%s,%s,%s)",(uid,amt,typ,note,now()))
def debit(uid,amt,note):
 if bal(uid)[0]<amt:return False
 q("UPDATE users SET balance=balance-%s,spent=spent+%s WHERE user_id=%s",(amt,amt,uid));tx(uid,-amt,"purchase",note);return True
def credit(uid,amt,note):bal(uid);q("UPDATE users SET balance=balance+%s WHERE user_id=%s",(amt,uid));tx(uid,amt,"credit",note)
def setting(k,d=0):
 if k in SET_CACHE:return SET_CACHE[k]
 r=q("SELECT value FROM settings WHERE key=%s",(k,),1)
 try:v=float(r[0]) if r else d
 except:v=d
 SET_CACHE[k]=v;return v
def is_super(u):return bool(u and u.username and u.username.lower()==SUPER)
def is_admin(u):return is_super(u) or bool(u and u.username and q("SELECT 1 FROM admins WHERE lower(username)=%s",(u.username.lower(),),1))
def is_vendor(u):
 if not u:return False
 r=q("SELECT 1 FROM vendors WHERE user_id=%s OR lower(username)=%s",(u.id,(u.username or "").lower()),1)
 if r:q("UPDATE vendors SET user_id=%s,username=%s WHERE user_id=%s OR lower(username)=%s",(u.id,u.username,u.id,(u.username or "").lower()))
 return bool(r)
def banned(uid):
 r=q("SELECT until,reason FROM bans WHERE user_id=%s AND until>NOW()",(uid,),1);return r
def back(cb="home"):return M([[B("Back ⬅️",callback_data=cb),B("Home 🏠",callback_data="home")]])
def home_btn():return back("home")
def send_tg(uid,text,markup=None):
 try:
  p={"chat_id":uid,"text":text}
  if markup:p["reply_markup"]={"inline_keyboard":[[{"text":b.text,"callback_data":b.callback_data} for b in row] for row in markup.inline_keyboard]}
  requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",json=p,timeout=15)
 except:pass
def super_id():
 r=q("SELECT value FROM settings WHERE key='SUPER_ID'",(),1);return int(r[0]) if r else None
async def notify(ctx,text,markup=None):
 sid=super_id()
 if sid:
  try:await ctx.bot.send_message(sid,text,reply_markup=markup)
  except:pass
def payout_loop():
 while True:
  try:
   for sid,vid,earn in q("SELECT id,vendor_id,earning FROM vendor_sales WHERE status='pending' AND payout_time<=NOW()") or []:
    q("UPDATE vendor_sales SET status='awaiting_bank' WHERE id=%s",(sid,));send_tg(vid,f"⏰ Vendor 24hrs complete Sale #{sid}\nYour 80%: ₦{earn:,}\nSend:\nBANK: BankName AccountNumber AccountName");send_tg(super_id(),f"⏰ Vendor Sale #{sid} countdown finish, vendor don dey asked for account.")
   for sid,aid,earn in q("SELECT id,admin_id,earning FROM admin_sales WHERE status='pending' AND payout_time<=NOW()") or []:
    q("UPDATE admin_sales SET status='awaiting_bank' WHERE id=%s",(sid,));send_tg(aid,f"⏰ CO-Admin 24hrs complete Sale #{sid}\nYour 90%: ₦{earn:,}\nSend:\nBANK: BankName AccountNumber AccountName");send_tg(super_id(),f"⏰ CO-Admin Sale #{sid} countdown finish, admin don dey asked for account.")
  except Exception as e:print("PAYOUT",repr(e),flush=True)
  time.sleep(60)
def daily_loop():
 while True:
  try:
   n=datetime.now(timezone.utc)
   if n.hour==23 and n.minute<5:
    logs=q("SELECT COALESCE(SUM(price),0),COUNT(*) FROM log_stock WHERE sold_at LIKE %s",(n.strftime("%Y-%m-%d")+"%",),1);nums=q("SELECT COALESCE(SUM(price),0),COUNT(*) FROM number_orders WHERE created_at LIKE %s",(n.strftime("%Y-%m-%d")+"%",),1);bst=q("SELECT COALESCE(SUM(price),0),COUNT(*) FROM boost_orders WHERE created_at LIKE %s",(n.strftime("%Y-%m-%d")+"%",),1)
    if super_id():send_tg(super_id(),f"📊 DAILY REPORT {n.date()}\nLogs: {logs[1]} ₦{logs[0]:,}\nNumbers: {nums[1]} ₦{nums[0]:,}\nBoost: {bst[1]} ₦{bst[0]:,}\nTotal: ₦{logs[0]+nums[0]+bst[0]:,}")
    time.sleep(3600)
  except Exception as e:print("DAILY",repr(e),flush=True)
  time.sleep(300)
def lowbal_loop():
 while True:
  time.sleep(3600)
  try:
   if not super_id():continue
   r=requests.get(f"{SIM_URL}/user/profile",headers=SIM_H,timeout=15)
   if r.status_code==200 and float(r.json().get("balance",0))<5:send_tg(super_id(),f"⚠️ 5sim balance low: {r.json().get('balance')}")
   g=globe("balance")
   if isinstance(g,dict) and float(g.get("balance",0))<5:send_tg(super_id(),f"⚠️ GloberBoost balance low: {g.get('balance')}")
  except Exception as e:print("LOWBAL",repr(e),flush=True)
def verify_pay(ref):
 try:
  row=q("SELECT user_id,amount,status FROM payments WHERE ref=%s",(ref,),1)
  if not row or row[2]=="cancelled":return False
  if row[2]=="success":return True
  r=requests.get(f"https://api.paystack.co/transaction/verify/{ref}",headers={"Authorization":f"Bearer {PAYSTACK}"},timeout=15);d=r.json();print("PAYSTACK VERIFY",r.status_code,r.text[:250],flush=True)
  if d.get("status") and d["data"]["status"]=="success":
   amt=d["data"]["amount"]//100;first=not q("SELECT 1 FROM payments WHERE user_id=%s AND status='success'",(row[0],),1);q("UPDATE payments SET status='success',amount=%s WHERE ref=%s AND status='pending'",(amt,ref));credit(row[0],amt,"Funding via Paystack Transfer");send_tg(row[0],f"✅ Payment confirmed. ₦{amt:,} added. Balance: ₦{bal(row[0])[0]:,}")
   if first:
    u=q("SELECT ref_by,ref_paid FROM users WHERE user_id=%s",(row[0],),1)
    if u and u[0] and not u[1]:credit(u[0],100,"Referral first fund");q("UPDATE users SET ref_paid=TRUE WHERE user_id=%s",(row[0],));send_tg(u[0],"🎁 ₦100 referral bonus credited.")
   return True
 except Exception as e:print("PAY ERROR",repr(e),flush=True)
 return False
web=Flask(__name__)
@web.route("/")
def hp():return "DLEO PLUG Bot is running"
@web.route("/paystack/callback")
def pcb():
 ref=request.args.get("reference") or request.args.get("trxref")
 if ref:verify_pay(ref)
 return "Payment received. Return to Telegram."
@web.route("/paystack/webhook",methods=["POST"])
def pwh():
 sig=request.headers.get("x-paystack-signature","");calc=hmac.new(PAYSTACK.encode(),request.get_data(),hashlib.sha512).hexdigest()
 if sig!=calc:return "bad signature",400
 ev=request.get_json(silent=True) or {};data=ev.get("data",{})
 if ev.get("event")=="charge.success" and data.get("reference"):verify_pay(data["reference"])
 return "ok",200
def run_web():web.run(host="0.0.0.0",port=int(os.getenv("PORT","10000")))
def cached(k,fn,ttl=1800):
 if k in CACHE and time.time()-CACHE[k][0]<ttl:return CACHE[k][1]
 v=fn();CACHE[k]=(time.time(),v);return v
def pop_sort(items,pop):
 def rank(x):
  for i,p in enumerate(pop):
   if p==x[0].lower() or p in x[1].lower():return i
  return 999
 return sorted(items,key=lambda x:(rank(x),x[1]))
def sim_countries():return cached("countries",lambda:pop_sort([(k,("UK" if k=="england" else v.get("text_en",k.title()))) for k,v in requests.get(f"{SIM_URL}/guest/countries",timeout=15).json().items()],POP_C),3600)
def sim_products(c):return cached("prod_"+c,lambda:pop_sort([(k,k.title()) for k in requests.get(f"{SIM_URL}/guest/products/{c}/any",timeout=15).json().keys()],POP_P),600)
def sim_servers(c,p):
 manual=q("SELECT price FROM number_prices WHERE country_code=%s AND product_code=%s",(c,p),1);r=requests.get(f"{SIM_URL}/guest/prices",params={"country":c,"product":p},timeout=15);data=r.json()[c][p];ops=sorted([(float(v["cost"]),k) for k,v in data.items() if v.get("count",0)>0]);uniq=[];seen=set()
 for cost,op in ops:
  if cost not in seen:uniq.append((cost,op));seen.add(cost)
 picks=uniq if len(uniq)<=3 else [uniq[0],uniq[len(uniq)//2],uniq[-1]]
 return [(op,int(manual[0]) if manual else math.ceil(cost*setting("FIVESIM_RATE",1500)+setting("FIVESIM_PROFIT",500))) for cost,op in picks]
def globe(action,**kw):
 r=requests.post(GLOBE_URL,data={"key":GLOBE_KEY,"action":action,**kw},timeout=20);print("GLOBERBOOST",action,r.status_code,r.text[:200],flush=True);return r.json()
def boost_services():
 def f():
  d=globe("services");return [{"id":str(s.get("service",s.get("id"))),"name":str(s.get("name","")),"cat":str(s.get("category","")),"rate":float(s.get("rate",0)),"min":int(s.get("min",10)),"max":int(s.get("max",100000))} for s in d] if isinstance(d,list) else []
 return cached("boost_services",f,1800)
def platform_of(s):
 t=(s["name"]+" "+s["cat"]).lower()
 for p in PLATFORMS[:-1]:
  if p.lower() in t:return p
 return "Other"
def preload_boost():
 try:
  svcs=boost_services()
  for p in PLATFORMS:BOOST_CACHE[p]=[s for s in svcs if platform_of(s)==p]
  print("BOOST PRELOADED",len(svcs),flush=True)
 except Exception as e:print("BOOST PRELOAD",repr(e),flush=True)
def boost_price(rate,qty):return max(50,math.ceil(float(rate)/1000*qty*setting("GLOBERBOOST_RATE",1500)+setting("GLOBERBOOST_PROFIT",500)/1000*qty))
async def poll_number(ctx,oid):
 sent=set()
 for _ in range(120):
  await asyncio.sleep(10);row=q("SELECT user_id,number_title,phone,price,status,external_id FROM number_orders WHERE id=%s",(oid,),1)
  if not row or row[4] in ("cancelled","completed"):return
  try:
   d=(await asyncio.to_thread(lambda:requests.get(f"{SIM_URL}/user/check/{row[5]}",headers=SIM_H,timeout=15))).json()
   for m in d.get("sms") or []:
    code=str(m.get("code") or m.get("text") or "")
    if code and code not in sent:
     sent.add(code);q("UPDATE number_orders SET code=%s WHERE id=%s",(", ".join(sent),oid));await ctx.bot.send_message(row[0],f"✅ Code {len(sent)}\n{row[1]}\nNumber: {row[2]}\nCode: {code}\nStill watching...",reply_markup=M([[B("My Numbers 📞",callback_data="my_numbers")],[B("Home 🏠",callback_data="home")]]))
   if str(d.get("status","")).upper() in ("FINISHED","CANCELED","TIMEOUT","BANNED"):break
  except Exception as e:print("POLL NUM",repr(e),flush=True)
 row=q("SELECT user_id,price,status,external_id FROM number_orders WHERE id=%s",(oid,),1)
 if row and row[2]=="active":
  if sent:
   q("UPDATE number_orders SET status='completed' WHERE id=%s",(oid,))
   try:await asyncio.to_thread(lambda:requests.get(f"{SIM_URL}/user/finish/{row[3]}",headers=SIM_H,timeout=15))
   except:pass
   await ctx.bot.send_message(row[0],f"✅ Completed. Codes: {len(sent)}",reply_markup=home_btn())
  else:
   try:await asyncio.to_thread(lambda:requests.get(f"{SIM_URL}/user/cancel/{row[3]}",headers=SIM_H,timeout=15))
   except:pass
   q("UPDATE number_orders SET status='cancelled' WHERE id=%s",(oid,));credit(row[0],row[1],"Number refund");await ctx.bot.send_message(row[0],f"❌ No code. ₦{row[1]:,} refunded.",reply_markup=home_btn())
async def poll_boost(ctx,oid):
 for _ in range(120):
  await asyncio.sleep(60);row=q("SELECT user_id,title,price,qty,status,external_id,refunded FROM boost_orders WHERE id=%s",(oid,),1)
  if not row or row[4] in ("completed","cancelled","partial"):return
  try:
   res=await asyncio.to_thread(globe,"status",order=row[5]);st=str(res.get("status","")).lower();remains=int(float(res.get("remains",0) or 0));q("UPDATE boost_orders SET status=%s,remains=%s WHERE id=%s",(st,remains,oid))
   if st=="completed":await ctx.bot.send_message(row[0],f"✅ Boost Completed\n{row[1]} x{row[3]:,}");return
   if st in ("canceled","cancelled","partial") and not row[6]:
    refund=row[2] if st!="partial" else int(row[2]*remains/max(row[3],1))
    if refund:credit(row[0],refund,"Boost refund")
    q("UPDATE boost_orders SET refunded=TRUE WHERE id=%s",(oid,));await ctx.bot.send_message(row[0],f"⚠️ Boost {st}. Refund ₦{refund:,}");return
  except Exception as e:print("POLL BOOST",repr(e),flush=True)
def home_kb(user):
 kb=[[B("BUY LOGS 🪵",callback_data="cat_logs")],[B("BUY NUMBERS 📞",callback_data="buy_numbers")],[B("BOOST ACCOUNTS 🚀",callback_data="boost")],[B("Wallet 💰",callback_data="wallet"),B("Profile 👤",callback_data="profile")],[B("Referral 🎁",callback_data="referral"),B("Support 🎧",callback_data="support")]]
 if not is_admin(user):
  kb.append([B("Vendor Panel 🏪",callback_data="vendor")] if is_vendor(user) else [B("Apply for Vendor 🏪",callback_data="apply_vendor")])
 if is_admin(user):kb.append([B("Admin Panel ⚙️",callback_data="admin")])
 return M(kb)
async def start(update,ctx):
 u=update.effective_user;ref=None
 if is_super(u):q("INSERT INTO settings(key,value) VALUES('SUPER_ID',%s) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value",(str(u.id),))
 if update.message and ctx.args and ctx.args[0].startswith("ref_"):
  try:ref=int(ctx.args[0][4:])
  except:pass
 existed=q("SELECT 1 FROM users WHERE user_id=%s",(u.id,),1);ensure(u,ref if ref and ref!=u.id and not existed else None)
 ban=banned(u.id) if not is_super(u) else None
 if ban:
  txt=f"⛔ Restricted until {ban[0]}\nReason: {ban[1] or ''}"
  if update.message:await update.message.reply_text(txt)
  else:await update.callback_query.edit_message_text(txt)
  return
 b,sp=bal(u.id);txt=f"Welcome to DLEO PLUG SHOP!😊❤️\n\nID: #{u.id}\nBalance: ₦{b:,}\nSpent: ₦{sp:,}"
 if update.message:await update.message.reply_text(txt,reply_markup=home_kb(u))
 else:await update.callback_query.edit_message_text(txt,reply_markup=home_kb(u))
def page_items(items,page,prefix,per=10,back_cb="home"):
 pages=max(1,math.ceil(len(items)/per));page=max(0,min(page,pages-1));kb=[[B(label[:60],callback_data=f"{prefix}{i}")] for i,label in items[page*per:(page+1)*per]];nav=[];key=prefix.replace(":","")
 if page>0:nav.append(B("⬅️ Prev",callback_data=f"pg:{key}:{page-1}"))
 if page<pages-1:nav.append(B("Next ➡️",callback_data=f"pg:{key}:{page+1}"))
 if nav:kb.append(nav)
 kb.append([B("Back ⬅️",callback_data=back_cb),B("Home 🏠",callback_data="home")]);return kb,page,pages
async def show_countries(qq,ctx,page=0):
 if "countries" not in ctx.user_data:ctx.user_data["countries"]=await asyncio.to_thread(sim_countries)
 items=[(i,n) for i,(c,n) in enumerate(ctx.user_data["countries"])];kb,page,pages=page_items(items,page,"country:");kb.insert(0,[B("Search Country 🔍",callback_data="search_country")]);await qq.edit_message_text(f"🌍 Select Country ({page+1}/{pages})",reply_markup=M(kb))
async def show_products(qq,ctx,page=0):
 if "products" not in ctx.user_data:ctx.user_data["products"]=await asyncio.to_thread(sim_products,ctx.user_data["country_code"])
 items=[(i,n) for i,(c,n) in enumerate(ctx.user_data["products"])];kb,page,pages=page_items(items,page,"product:",10,"buy_numbers");kb.insert(0,[B("Search Service 🔍",callback_data="search_product")]);await qq.edit_message_text(f"📞 {ctx.user_data['country_name']} Service ({page+1}/{pages})",reply_markup=M(kb))
async def show_boost_services(qq,ctx,page=0):
 try:
  plat=ctx.user_data["platform"]
  if plat not in BOOST_CACHE:
   await qq.edit_message_text("⏳ Loading boost services...",reply_markup=home_btn());await asyncio.wait_for(asyncio.to_thread(preload_boost),timeout=20)
  svcs=BOOST_CACHE.get(plat,[]);ctx.user_data["bsvcs"]=svcs;pages=max(1,math.ceil(len(svcs)/8));page=max(0,min(page,pages-1));chunk=svcs[page*8:(page+1)*8]
  kb=[[B(f"{s['name'][:45]} - ₦{boost_price(s['rate'],1000):,}/1k",callback_data=f"bsvc:{page*8+i}")] for i,s in enumerate(chunk)];kb.insert(0,[B("Search Boost 🔍",callback_data="search_boost")]);nav=[]
  if page>0:nav.append(B("⬅️ Prev",callback_data=f"pg:bsvc:{page-1}"))
  if page<pages-1:nav.append(B("Next ➡️",callback_data=f"pg:bsvc:{page+1}"))
  if nav:kb.append(nav)
  kb.append([B("Back ⬅️",callback_data="boost"),B("Home 🏠",callback_data="home")]);await qq.edit_message_text(f"🚀 {plat} ({page+1}/{pages})" if svcs else "No service.",reply_markup=M(kb))
 except Exception as e:
  print("BOOST LOAD",repr(e),flush=True);await qq.edit_message_text("❌ Boost slow. Try again.",reply_markup=M([[B("Try Again 🔄",callback_data="boost")],[B("Back ⬅️",callback_data="home"),B("Home 🏠",callback_data="home")]]))
async def show_own_logs(qq,ctx,uid,back_cb):
 cats=q("SELECT category,COUNT(DISTINCT p.id),COUNT(s.id) FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available' WHERE p.owner_id=%s GROUP BY category ORDER BY category",(uid,));ctx.user_data["own_cats"]=[c[0] for c in cats]
 kb=[[B(f"{c} ({n} products, {s} backend)",callback_data=f"owncat:{i}")] for i,(c,n,s) in enumerate(cats)]+[[B("Back ⬅️",callback_data=back_cb),B("Home 🏠",callback_data="home")]]
 await qq.edit_message_text("📦 MY LOGS / BACKEND\nChoose category:" if cats else "No log yet.",reply_markup=M(kb))
async def on_callback(update,ctx):
 qq=update.callback_query;d=qq.data;u=update.effective_user;ensure(u)
 if is_super(u):q("INSERT INTO settings(key,value) VALUES('SUPER_ID',%s) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value",(str(u.id),))
 if banned(u.id) and not is_super(u):await qq.answer("⛔ Restricted",show_alert=True);return
 maint=q("SELECT value FROM settings WHERE key='MAINTENANCE'",(),1)
 if maint and maint[0]=="on" and not is_admin(u) and d!="home":await qq.answer("🛠 Maintenance",show_alert=True);return
 try:
  if d=="home":await qq.answer();await start(update,ctx)
  elif d.startswith("pg:"):
   _,key,page=d.split(":");await qq.answer()
   if key=="country":await show_countries(qq,ctx,int(page))
   elif key=="product":await show_products(qq,ctx,int(page))
   elif key=="bsvc":await show_boost_services(qq,ctx,int(page))
  elif d=="apply_vendor":
   if is_admin(u):await qq.answer("Admin no need vendor",show_alert=True);return
   ctx.user_data["awaiting"]="vendor_apply";await qq.answer();await qq.edit_message_text("🏪 VENDOR APPLICATION\n\n⚠️ Shop collect 20% on EVERYTHING you sell.\nYou collect 80% after 24hrs countdown.\nExample: ₦10,000 sale = you ₦8,000, shop ₦2,000.\n\nSend:\nNAME: Full Name\nEMAIL: you@email.com\nWHATSAPP NUMBER: 080...\nCALLING NUMBER: 080...\nBANK NAME: Opay\nACCOUNT NUMBER: 0123456789\nACCOUNT NAME: Your Name\nWHAT YOU SELL: Facebook logs",reply_markup=back("home"))
  elif d.startswith(("approve_vendor:","reject_vendor:")) and is_super(u):
   aid=int(d.split(":")[1]);app=q("SELECT user_id,username,name FROM vendor_apps WHERE id=%s AND status='pending'",(aid,),1);await qq.answer()
   if app and d.startswith("approve"):
    q("UPDATE vendor_apps SET status='approved' WHERE id=%s",(aid,));q("INSERT INTO vendors(username,user_id) VALUES(%s,%s) ON CONFLICT(username) DO UPDATE SET user_id=EXCLUDED.user_id",((app[1] or str(app[0])).lower(),app[0]));send_tg(app[0],"🎉 Vendor approved! 80% you, 20% shop. Press /start.");await qq.edit_message_text(f"✅ Vendor approved {app[2]}",reply_markup=back("manage_vendors"))
   elif app:q("UPDATE vendor_apps SET status='rejected' WHERE id=%s",(aid,));send_tg(app[0],"❌ Vendor application rejected.");await qq.edit_message_text(f"❌ Rejected {app[2]}",reply_markup=back("manage_vendors"))
  elif d.startswith(("paid_vendor:","paid_admin:")) and is_super(u):
   table="vendor_sales" if "vendor" in d else "admin_sales";col="vendor_id" if "vendor" in d else "admin_id";sid=int(d.split(":")[1]);row=q(f"SELECT {col},earning FROM {table} WHERE id=%s",(sid,),1);await qq.answer()
   if row:q(f"UPDATE {table} SET status='paid' WHERE id=%s",(sid,));send_tg(row[0],f"✅ Payout marked PAID Sale #{sid} ₦{row[1]:,}");await qq.edit_message_text(f"✅ Marked paid #{sid}",reply_markup=back("admin"))
  elif d=="manage_vendors" and is_super(u):
   await qq.answer();await qq.edit_message_text("🏪 MANAGE VENDORS",reply_markup=M([[B("Remove a Vendor",callback_data="remove_vendor")],[B("Vendor Application",callback_data="vendor_apps")],[B("Vendor Sales",callback_data="vendor_sales_all")],[B("Vendor Logs",callback_data="vendor_logs_all")],[B("Back ⬅️",callback_data="admin"),B("Home 🏠",callback_data="home")]]))
  elif d=="manage_admins" and is_super(u):
   await qq.answer();await qq.edit_message_text("⚙️ MANAGE ADMINS",reply_markup=M([[B("Add Admin",callback_data="add_admin"),B("Remove Admin",callback_data="remove_admin")],[B("View Admins",callback_data="view_admins")],[B("Admin Sales",callback_data="admin_sales_all")],[B("Admin Logs",callback_data="admin_logs_all")],[B("Back ⬅️",callback_data="admin"),B("Home 🏠",callback_data="home")]]))
  elif d=="vendor_apps" and is_super(u):
   rows=q("SELECT id,user_id,username,name,email,whatsapp,calling,bank,account_number FROM vendor_apps WHERE status='pending' ORDER BY id DESC LIMIT 1");await qq.answer()
   if not rows:await qq.edit_message_text("No pending application.",reply_markup=back("manage_vendors"));return
   r=rows[0];await qq.edit_message_text(f"🏪 Application #{r[0]}\n{r[3]} @{r[2]} {r[1]}\n{r[4]}\nWhatsApp {r[5]} Calling {r[6]}\n{r[7]} {r[8]}",reply_markup=M([[B("✅ Approve",callback_data=f"approve_vendor:{r[0]}"),B("❌ Reject",callback_data=f"reject_vendor:{r[0]}")],[B("Back ⬅️",callback_data="manage_vendors"),B("Home 🏠",callback_data="home")]]))
  elif d=="vendor_sales_all" and is_super(u):
   rows=q("SELECT id,vendor_id,price,earning,commission,status,payout_time FROM vendor_sales ORDER BY id DESC LIMIT 20");await qq.answer();await qq.edit_message_text("Vendor Sales\n\n"+"\n".join([f"#{i} vendor{vid} ₦{p:,} 80%₦{e:,} 20%₦{c:,} {s} {t}" for i,vid,p,e,c,s,t in rows] or ["No sales"]),reply_markup=back("manage_vendors"))
  elif d=="admin_sales_all" and is_super(u):
   rows=q("SELECT id,admin_id,price,earning,commission,status,payout_time FROM admin_sales ORDER BY id DESC LIMIT 20");await qq.answer();await qq.edit_message_text("Admin Sales (90/10)\n\n"+"\n".join([f"#{i} admin{aid} ₦{p:,} 90%₦{e:,} 10%₦{c:,} {s} {t}" for i,aid,p,e,c,s,t in rows] or ["No sales"]),reply_markup=back("manage_admins"))
  elif d in ("vendor_logs_all","admin_logs_all") and is_super(u):
   if d=="vendor_logs_all":rows=q("SELECT p.category,p.title,p.price,p.owner_id,COUNT(s.id) FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available' WHERE p.owner_id IN (SELECT user_id FROM vendors) GROUP BY p.category,p.title,p.price,p.owner_id LIMIT 30");bc="manage_vendors"
   else:rows=q("SELECT p.category,p.title,p.price,p.owner_id,COUNT(s.id) FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available' WHERE p.owner_id IN (SELECT user_id FROM users WHERE lower(username) IN (SELECT lower(username) FROM admins)) GROUP BY p.category,p.title,p.price,p.owner_id LIMIT 30");bc="manage_admins"
   await qq.answer();await qq.edit_message_text("\n".join([f"{c} | {t} ₦{p:,} owner{oid} backend:{n}" for c,t,p,oid,n in rows] or ["No logs"]),reply_markup=back(bc))
  elif d=="view_admins" and is_super(u):
   rows=q("SELECT username FROM admins");await qq.answer();await qq.edit_message_text("Admins:\n"+"\n".join([f"@{r[0]}" for r in rows] or ["No CO-admin"]),reply_markup=back("manage_admins"))
  elif d.startswith("owncat:"):
   cat=ctx.user_data["own_cats"][int(d.split(":")[1])];ctx.user_data["own_cat"]=cat;rows=q("SELECT p.id,p.title,p.price,p.paused,COUNT(s.id) FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available' WHERE p.owner_id=%s AND p.category=%s GROUP BY p.id,p.title,p.price,p.paused",(u.id,cat));await qq.answer()
   kb=[[B(f"{t} ₦{p:,} backend:{n}{' PAUSED' if pa else ''}",callback_data=f"ownprod:{pid}")] for pid,t,p,pa,n in rows]
   kb+=[[B("⏸ Pause Category",callback_data="pausecat"),B("▶️ Resume Category",callback_data="resumecat")],[B("🗑 Delete My Category",callback_data="delcat")],[B("Back ⬅️",callback_data="own_logs"),B("Home 🏠",callback_data="home")]]
   await qq.edit_message_text(f"📦 {cat} (only your own)",reply_markup=M(kb))
  elif d in ("pausecat","resumecat","delcat"):
   cat=ctx.user_data["own_cat"];await qq.answer()
   if d=="delcat":
    q("DELETE FROM log_stock WHERE owner_id=%s AND product_id IN (SELECT id FROM log_products WHERE owner_id=%s AND category=%s) AND status='available'",(u.id,u.id,cat));q("DELETE FROM log_products WHERE owner_id=%s AND category=%s",(u.id,cat));await qq.edit_message_text(f"✅ Your {cat} category deleted. Other people own untouched.",reply_markup=home_btn())
   else:q("UPDATE log_products SET paused=%s WHERE owner_id=%s AND category=%s",(d=="pausecat",u.id,cat));await qq.edit_message_text("✅ Category updated, only your own.",reply_markup=home_btn())
  elif d.startswith("ownprod:"):
   pid=int(d.split(":")[1]);ctx.user_data["own_pid"]=pid;r=q("SELECT category,title,price,paused FROM log_products WHERE id=%s AND owner_id=%s",(pid,u.id),1);rows=q("SELECT id,profile_link,backend_details,status FROM log_stock WHERE product_id=%s AND owner_id=%s ORDER BY id DESC LIMIT 10",(pid,u.id));await qq.answer()
   if not r:await qq.edit_message_text("No be your product.",reply_markup=home_btn());return
   kb=[[B("➕ Add Backend",callback_data="add_backend"),B("➖ Remove Backend",callback_data="remove_backend")],[B("⏸/▶️ Pause/Resume",callback_data=f"own_pause:{pid}"),B("🗑 Delete Product",callback_data=f"own_delprod:{pid}")],[B("Back ⬅️",callback_data="own_logs"),B("Home 🏠",callback_data="home")]]
   await qq.edit_message_text((f"{r[0]} | {r[1]} ₦{r[2]:,}{' PAUSED' if r[3] else ''}\n\n"+"\n\n".join([f"#{i} {s}\n{pr}\nBackend: {be}" for i,pr,be,s in rows] or ["No backend"]))[:3900],reply_markup=M(kb))
  elif d=="add_backend":ctx.user_data["awaiting"]="add_backend";await qq.answer();await qq.edit_message_text("Send one or many lines:\nPreview | Backend\nPreview | Backend",reply_markup=back("own_logs"))
  elif d=="remove_backend":
   pid=ctx.user_data["own_pid"];rows=q("SELECT id,profile_link FROM log_stock WHERE product_id=%s AND owner_id=%s AND status='available' LIMIT 15",(pid,u.id));await qq.answer();await qq.edit_message_text("Press backend to remove:",reply_markup=M([[B(f"🗑 #{i} {pr[:35]}",callback_data=f"delstock:{i}")] for i,pr in rows]+[[B("Back ⬅️",callback_data=f"ownprod:{pid}"),B("Home 🏠",callback_data="home")]]))
  elif d.startswith("delstock:"):q("DELETE FROM log_stock WHERE id=%s AND owner_id=%s AND status='available'",(int(d.split(":")[1]),u.id));await qq.answer("Removed",show_alert=True)
  elif d.startswith("own_pause:"):q("UPDATE log_products SET paused=NOT COALESCE(paused,FALSE) WHERE id=%s AND owner_id=%s",(int(d.split(":")[1]),u.id));await qq.answer("Done",show_alert=True)
  elif d.startswith("own_delprod:"):
   pid=int(d.split(":")[1]);q("DELETE FROM log_stock WHERE product_id=%s AND owner_id=%s AND status='available'",(pid,u.id));q("DELETE FROM log_products WHERE id=%s AND owner_id=%s",(pid,u.id));await qq.answer();await qq.edit_message_text("✅ Your product deleted.",reply_markup=home_btn())
  elif d=="own_logs":
   await qq.answer();await show_own_logs(qq,ctx,u.id,"vendor" if is_vendor(u) and not is_admin(u) else "admin")
  elif d in ("search_country","search_product","search_boost","search_logs","manage_users","message_user","reply_support","manual_price","bulk_price","bulk_balance","remove_admin","add_admin","remove_vendor","ban_user"):
   if not d.startswith("search_") and not is_admin(u):await qq.answer("⛔",show_alert=True);return
   ctx.user_data["awaiting"]=d;await qq.answer();await qq.edit_message_text({"manage_users":"add USERID AMOUNT\nremove USERID AMOUNT\nedit USERID AMOUNT\ncheck USERID","message_user":"USERID | message","reply_support":"USERID | reply","manual_price":"england | whatsapp | 3500","bulk_price":"england | whatsapp | 3500","bulk_balance":"USERID AMOUNT","ban_user":"ban USERID 24h reason\nban USERID 7d reason\nban USERID permanent reason\nunban USERID"}.get(d,"Send username / search:"),reply_markup=back("admin" if not d.startswith("search_") else "home"))
  elif d=="wallet":
   b,sp=bal(u.id);await qq.answer();await qq.edit_message_text(f"💰 Wallet\nBalance: ₦{b:,}\nSpent: ₦{sp:,}",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")],[B("History 🧾",callback_data="history")],[B("My Logs 🪵",callback_data="my_logs"),B("My Numbers 📞",callback_data="my_numbers")],[B("My Boost 🚀",callback_data="my_boosts")],[B("Back ⬅️",callback_data="home"),B("Home 🏠",callback_data="home")]]))
  elif d=="add_funds":ctx.user_data["awaiting"]="add_funds";await qq.answer();await qq.edit_message_text(f"How much? Minimum ₦{MIN_FUND}",reply_markup=back("wallet"))
  elif d.startswith("check_pay:"):
   ref=d.split(":",1)[1];await qq.answer();ok=await asyncio.to_thread(verify_pay,ref);await qq.edit_message_text("✅ Payment confirmed." if ok else "⏳ Not confirmed yet.",reply_markup=M([[B("✅ Confirm Payment",callback_data=d)],[B("❌ Cancel Payment",callback_data=f"cancel_pay:{ref}")],[B("Back ⬅️",callback_data="wallet"),B("Home 🏠",callback_data="home")]]))
  elif d.startswith("cancel_pay:"):
   ref=d.split(":",1)[1];q("UPDATE payments SET status='cancelled' WHERE ref=%s AND user_id=%s AND status='pending'",(ref,u.id));await qq.answer();await qq.edit_message_text("❌ Payment cancelled.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")],[B("Back ⬅️",callback_data="wallet"),B("Home 🏠",callback_data="home")]]))
  elif d=="history":
   rows=q("SELECT amount,note,created_at FROM transactions WHERE user_id=%s ORDER BY id DESC LIMIT 20",(u.id,));await qq.answer();await qq.edit_message_text("🧾 History\n\n"+"\n".join([f"{'🟢 +' if a>=0 else '🔴 -'}₦{abs(a):,} {n} {dt}" for a,n,dt in rows] or ["No history"]),reply_markup=back("wallet"))
  elif d=="profile":b,sp=bal(u.id);await qq.answer();await qq.edit_message_text(f"👤 Profile\nID: {u.id}\n@{u.username}\nBalance: ₦{b:,}\nSpent: ₦{sp:,}",reply_markup=home_btn())
  elif d=="referral":me=await ctx.bot.get_me();await qq.answer();await qq.edit_message_text(f"🎁 Earn ₦100 when referral first funds.\nhttps://t.me/{me.username}?start=ref_{u.id}",reply_markup=home_btn())
  elif d=="support":ctx.user_data["awaiting"]="support";await qq.answer();await qq.edit_message_text("🎧 Send issue / Order ID:",reply_markup=back("home"))
  elif d=="cat_logs":
   cats=q("SELECT category,COUNT(*) FROM log_products p JOIN log_stock s ON s.product_id=p.id WHERE s.status='available' AND COALESCE(p.paused,FALSE)=FALSE GROUP BY category ORDER BY category");ctx.user_data["cats"]=[c[0] for c in cats];await qq.answer();await qq.edit_message_text("🪵 BUY LOGS",reply_markup=M([[B("Search Logs 🔍",callback_data="search_logs")]]+[[B(f"{c} ({n})",callback_data=f"logcat:{i}")] for i,(c,n) in enumerate(cats)]+[[B("Back ⬅️",callback_data="home"),B("Home 🏠",callback_data="home")]]))
  elif d.startswith("logcat:"):
   cat=ctx.user_data["cats"][int(d.split(":")[1])];rows=q("SELECT p.id,p.title,p.price,COUNT(s.id) FROM log_products p JOIN log_stock s ON s.product_id=p.id AND s.status='available' WHERE p.category=%s AND COALESCE(p.paused,FALSE)=FALSE GROUP BY p.id,p.title,p.price ORDER BY p.price",(cat,));await qq.answer();await qq.edit_message_text(f"🪵 {cat}",reply_markup=M([[B(f"{t} - ₦{p:,} ({n})",callback_data=f"logprod:{pid}")] for pid,t,p,n in rows]+[[B("Back ⬅️",callback_data="cat_logs"),B("Home 🏠",callback_data="home")]]))
  elif d.startswith("logprod:"):
   pid=int(d.split(":")[1]);r=q("SELECT title,description,price FROM log_products WHERE id=%s AND COALESCE(paused,FALSE)=FALSE",(pid,),1);nxt=q("SELECT profile_link FROM log_stock WHERE product_id=%s AND status='available' ORDER BY id LIMIT 1",(pid,),1);await qq.answer()
   if not r or not nxt:await qq.edit_message_text("Out of stock.",reply_markup=back("cat_logs"));return
   await qq.edit_message_text(f"🪵 {r[0]}\n{r[1]}\nPrice ₦{r[2]:,}\nBalance ₦{bal(u.id)[0]:,}\n\nPreview:\n{nxt[0]}",reply_markup=M([[B(f"BUY NOW - ₦{r[2]:,}",callback_data=f"logbuy:{pid}")],[B("Back ⬅️",callback_data="cat_logs"),B("Home 🏠",callback_data="home")]]))
  elif d.startswith("logbuy:"):
   if u.id in LOCKS:await qq.answer("Processing",show_alert=True);return
   LOCKS.add(u.id)
   try:
    pid=int(d.split(":")[1]);r=q("SELECT title,price FROM log_products WHERE id=%s AND COALESCE(paused,FALSE)=FALSE",(pid,),1);stock=q("SELECT id,profile_link,backend_details,owner_id FROM log_stock WHERE product_id=%s AND status='available' ORDER BY id LIMIT 1",(pid,),1);await qq.answer()
    if not r or not stock:await qq.edit_message_text("Out of stock.",reply_markup=back("cat_logs"));return
    if not debit(u.id,r[1],f"Log - {r[0]}"):await qq.edit_message_text("Insufficient balance.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")],[B("Back ⬅️",callback_data="cat_logs"),B("Home 🏠",callback_data="home")]]));return
    q("UPDATE log_stock SET status='sold',buyer_id=%s,sold_at=%s,price=%s WHERE id=%s AND status='available'",(u.id,now(),r[1],stock[0]));await qq.edit_message_text(f"✅ Purchase Completed\nOrder #{stock[0]}\n{r[0]} ₦{r[1]:,}\nBalance ₦{bal(u.id)[0]:,}\n\nProfile:\n{stock[1]}\n\nBackend:\n{stock[2]}"[:4000],reply_markup=M([[B("My Logs 🪵",callback_data="my_logs")],[B("Back ⬅️",callback_data="cat_logs"),B("Home 🏠",callback_data="home")]]))
    owner=stock[3]
    if owner and owner!=super_id():
     owner_user=q("SELECT username FROM users WHERE user_id=%s",(owner,),1);oun=(owner_user[0] or "").lower() if owner_user else ""
     if q("SELECT 1 FROM admins WHERE lower(username)=%s",(oun,),1):
      earn=r[1]*90//100;comm=r[1]-earn;sid=q("INSERT INTO admin_sales(admin_id,buyer_id,stock_id,price,earning,commission) VALUES(%s,%s,%s,%s,%s,%s) RETURNING id",(owner,u.id,stock[0],r[1],earn,comm),1)[0];msg=f"⚙️ CO-ADMIN SALE #{sid}\n{r[0]}\nPrice ₦{r[1]:,}\nSUPA 10% ₦{comm:,}\nCO-Admin 90% ₦{earn:,}\n⏳ 24hrs countdown";send_tg(owner,msg);await notify(ctx,msg+f"\nAdmin {owner} Buyer {u.id}")
     elif q("SELECT 1 FROM vendors WHERE user_id=%s",(owner,),1):
      earn=r[1]*80//100;comm=r[1]-earn;sid=q("INSERT INTO vendor_sales(vendor_id,buyer_id,stock_id,price,earning,commission) VALUES(%s,%s,%s,%s,%s,%s) RETURNING id",(owner,u.id,stock[0],r[1],earn,comm),1)[0];msg=f"🏪 VENDOR SALE #{sid}\n{r[0]}\nPrice ₦{r[1]:,}\nShop 20% ₦{comm:,}\nVendor 80% ₦{earn:,}\n⏳ 24hrs countdown";send_tg(owner,msg);await notify(ctx,msg+f"\nVendor {owner} Buyer {u.id}")
     else:await notify(ctx,f"🪵 LOG SALE {r[0]} ₦{r[1]:,} Buyer {u.id} Owner {owner}")
    else:await notify(ctx,f"🪵 LOG SALE {r[0]} ₦{r[1]:,} Buyer {u.id}")
   finally:LOCKS.discard(u.id)
  elif d=="my_logs":
   rows=q("SELECT s.id,p.title,s.profile_link,s.backend_details FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE s.buyer_id=%s ORDER BY s.id DESC LIMIT 10",(u.id,));await qq.answer();await qq.edit_message_text(("My Logs\n\n"+"\n\n".join([f"#{i} {t}\n{pr}\n{be}" for i,t,pr,be in rows] or ["No logs"]))[:3900],reply_markup=back("wallet"))
  elif d=="buy_numbers":ctx.user_data.pop("countries",None);await qq.answer();await qq.edit_message_text("⏳ Loading countries...",reply_markup=home_btn());await show_countries(qq,ctx)
  elif d.startswith("country:"):
   c,n=ctx.user_data["countries"][int(d.split(":")[1])];ctx.user_data.update(country_code=c,country_name=n);ctx.user_data.pop("products",None);await qq.answer();await qq.edit_message_text("⏳ Loading services...",reply_markup=home_btn());await show_products(qq,ctx)
  elif d.startswith("product:"):
   p,n=ctx.user_data["products"][int(d.split(":")[1])];ctx.user_data.update(product_code=p,product_name=n);await qq.answer();await qq.edit_message_text("⏳ Loading servers...",reply_markup=home_btn());servers=await asyncio.to_thread(sim_servers,ctx.user_data["country_code"],p);ctx.user_data["servers"]=servers;await qq.edit_message_text(f"📞 {ctx.user_data['country_name']} {n}\nPress server to buy direct:",reply_markup=M([[B(f"Server {i+1} - ₦{price:,}",callback_data=f"server:{i}")] for i,(op,price) in enumerate(servers)]+[[B("Back ⬅️",callback_data="buy_numbers"),B("Home 🏠",callback_data="home")]]))
  elif d.startswith("server:"):
   if u.id in LOCKS:await qq.answer("Processing",show_alert=True);return
   LOCKS.add(u.id)
   try:
    op,price=ctx.user_data["servers"][int(d.split(":")[1])];await qq.answer();await qq.edit_message_text("⏳ Buying number...",reply_markup=home_btn())
    if bal(u.id)[0]<price:await qq.edit_message_text("Insufficient balance.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")],[B("Back ⬅️",callback_data="buy_numbers"),B("Home 🏠",callback_data="home")]]));return
    prof=await asyncio.to_thread(lambda:requests.get(f"{SIM_URL}/user/profile",headers=SIM_H,timeout=15))
    if prof.status_code!=200 or float(prof.json().get("balance",0))<=0:await qq.edit_message_text("❌ 5sim unavailable.",reply_markup=home_btn());return
    r=await asyncio.to_thread(lambda:requests.get(f"{SIM_URL}/user/buy/activation/{ctx.user_data['country_code']}/{op}/{ctx.user_data['product_code']}",headers=SIM_H,timeout=20))
    if r.status_code!=200:await qq.edit_message_text(f"❌ 5sim: {r.text[:180]}",reply_markup=back("buy_numbers"));return
    o=r.json();debit(u.id,price,"Number purchase");title=f"{ctx.user_data['country_name']} - {ctx.user_data['product_name']}";oid=q("INSERT INTO number_orders(user_id,number_title,phone,price,external_id,created_at,country,service) VALUES(%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",(u.id,title,o["phone"],price,str(o["id"]),now(),ctx.user_data["country_code"],ctx.user_data["product_code"]),1)[0]
    await qq.edit_message_text(f"✅ Number Purchased\nOrder #{oid}\n{title}\nNumber: {o['phone']}\n₦{price:,}\nWaiting code...",reply_markup=M([[B("❌ Cancel Order",callback_data=f"cancelnum:{oid}")],[B("My Numbers 📞",callback_data="my_numbers")],[B("Back ⬅️",callback_data="buy_numbers"),B("Home 🏠",callback_data="home")]]));asyncio.create_task(poll_number(ctx,oid));await notify(ctx,f"📞 NUMBER SALE {title} ₦{price:,} Buyer {u.id}")
   finally:LOCKS.discard(u.id)
  elif d.startswith("cancelnum:"):
   oid=int(d.split(":")[1]);row=q("SELECT price,external_id,status,code FROM number_orders WHERE id=%s AND user_id=%s",(oid,u.id),1);await qq.answer()
   if row and (row[3] or row[2]=="completed"):
    await qq.answer("Code don enter, no cancel.",show_alert=True);return
   if row and row[2]=="active":await asyncio.to_thread(lambda:requests.get(f"{SIM_URL}/user/cancel/{row[1]}",headers=SIM_H,timeout=15));q("UPDATE number_orders SET status='cancelled' WHERE id=%s",(oid,));credit(u.id,row[0],"Number cancel refund");await qq.edit_message_text(f"❌ Cancelled ₦{row[0]:,} refunded.",reply_markup=home_btn())
  elif d=="my_numbers":
   rows=q("SELECT id,number_title,phone,price,status,code FROM number_orders WHERE user_id=%s ORDER BY id DESC LIMIT 15",(u.id,));await qq.answer();await qq.edit_message_text("My Numbers\n\n"+"\n".join([f"#{i} {t} {ph} ₦{p:,} {s} {c or ''}" for i,t,ph,p,s,c in rows] or ["No numbers"]),reply_markup=back("wallet"))
  elif d=="boost":await qq.answer();await qq.edit_message_text("🚀 BOOST\nChoose platform:",reply_markup=M([[B("Search Boost 🔍",callback_data="search_boost")]]+[[B(p,callback_data=f"bplat:{i}")] for i,p in enumerate(PLATFORMS)]+[[B("Back ⬅️",callback_data="home"),B("Home 🏠",callback_data="home")]]))
  elif d.startswith("bplat:"):ctx.user_data["platform"]=PLATFORMS[int(d.split(":")[1])];await qq.answer();await show_boost_services(qq,ctx)
  elif d.startswith("bsvc:"):
   s=ctx.user_data["bsvcs"][int(d.split(":")[1])];ctx.user_data["bsvc"]=s;ctx.user_data["awaiting"]="boost_qty";await qq.answer();await qq.edit_message_text(f"🚀 {s['name']}\n₦{boost_price(s['rate'],1000):,}/1k\nMin {s['min']:,} Max {s['max']:,}\nSend quantity:",reply_markup=back("boost"))
  elif d=="boost_confirm":
   if u.id in LOCKS:await qq.answer("Processing",show_alert=True);return
   LOCKS.add(u.id)
   try:
    s=ctx.user_data["bsvc"];qty=ctx.user_data["bqty"];link=ctx.user_data["blink"];price=boost_price(s["rate"],qty);await qq.answer()
    if bal(u.id)[0]<price:await qq.edit_message_text("Insufficient balance.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")],[B("Back ⬅️",callback_data="boost"),B("Home 🏠",callback_data="home")]]));return
    balres=await asyncio.to_thread(globe,"balance")
    if not isinstance(balres,dict) or float(balres.get("balance",0))<=0:await qq.edit_message_text("❌ GloberBoost unavailable.",reply_markup=home_btn());return
    await qq.edit_message_text("⏳ Placing boost...",reply_markup=home_btn());res=await asyncio.to_thread(globe,"add",service=s["id"],link=link,quantity=qty)
    if not isinstance(res,dict) or "order" not in res:await qq.edit_message_text(f"❌ GloberBoost: {str(res)[:200]}",reply_markup=back("boost"));return
    debit(u.id,price,f"Boost {s['name']}");oid=q("INSERT INTO boost_orders(user_id,title,link,price,qty,external_id,created_at,platform) VALUES(%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",(u.id,s["name"],link,price,qty,str(res["order"]),now(),ctx.user_data.get("platform","")),1)[0]
    await qq.edit_message_text(f"✅ Boost Order\nAPI ID: {res['order']}\n{s['name']}\n{link}\nQty {qty:,}\n₦{price:,}",reply_markup=M([[B("My Boost 🚀",callback_data="my_boosts")],[B("Back ⬅️",callback_data="boost"),B("Home 🏠",callback_data="home")]]));asyncio.create_task(poll_boost(ctx,oid));await notify(ctx,f"🚀 BOOST SALE {s['name']} x{qty} ₦{price:,} Buyer {u.id}")
   finally:LOCKS.discard(u.id)
  elif d=="my_boosts":
   rows=q("SELECT id,title,qty,price,status,external_id FROM boost_orders WHERE user_id=%s ORDER BY id DESC LIMIT 15",(u.id,));await qq.answer();await qq.edit_message_text("My Boost\n\n"+"\n".join([f"#{i} {t[:40]} x{qty:,} ₦{p:,} {s} API:{e}" for i,t,qty,p,s,e in rows] or ["No boost"]),reply_markup=back("wallet"))
  elif d=="vendor" or d.startswith("v_"):
   if is_admin(u) or not is_vendor(u):await qq.answer("⛔ No access",show_alert=True);return
   await qq.answer()
   if d=="vendor":
    s=q("SELECT COUNT(*),COALESCE(SUM(earning),0),COALESCE(SUM(CASE WHEN status IN ('pending','awaiting_bank','bank_sent') THEN earning ELSE 0 END),0),COALESCE(SUM(CASE WHEN status='paid' THEN earning ELSE 0 END),0),MIN(CASE WHEN status='pending' THEN payout_time END) FROM vendor_sales WHERE vendor_id=%s",(u.id,),1)
    await qq.edit_message_text(f"🏪 VENDOR PANEL\nSales {s[0]}\nTotal 80% ₦{s[1]:,}\nPending ₦{s[2]:,}\nPaid ₦{s[3]:,}\nNext payout: {s[4] or '-'}",reply_markup=M([[B("Add Log ➕",callback_data="v_add"),B("My Logs / Backend 📦",callback_data="own_logs")],[B("Sales History 🧾",callback_data="v_history"),B("Vendor Balance 💰",callback_data="v_balance")],[B("Back ⬅️",callback_data="home"),B("Home 🏠",callback_data="home")]]))
   elif d=="v_balance":
    s=q("SELECT COUNT(*),COALESCE(SUM(earning),0),COALESCE(SUM(CASE WHEN status IN ('pending','awaiting_bank','bank_sent') THEN earning ELSE 0 END),0),COALESCE(SUM(CASE WHEN status='paid' THEN earning ELSE 0 END),0),MIN(CASE WHEN status='pending' THEN payout_time END) FROM vendor_sales WHERE vendor_id=%s",(u.id,),1);await qq.edit_message_text(f"💰 VENDOR BALANCE\nSales {s[0]}\nTotal 80% ₦{s[1]:,}\nPending ₦{s[2]:,}\nPaid ₦{s[3]:,}\nNext payout {s[4] or '-'}",reply_markup=back("vendor"))
   elif d=="v_add":ctx.user_data["awaiting"]="vendor_add_log";await qq.edit_message_text("Bulk format:\nFacebook | Facebook with page | 1000\nPreview | Backend\nPreview | Backend",reply_markup=back("vendor"))
   elif d=="v_history":
    rows=q("SELECT id,price,earning,commission,status,payout_time FROM vendor_sales WHERE vendor_id=%s ORDER BY id DESC LIMIT 20",(u.id,));await qq.edit_message_text("🧾 Sales\n\n"+"\n".join([f"#{i} ₦{p:,} 80%₦{e:,} 20%₦{c:,} {s} {t}" for i,p,e,c,s,t in rows] or ["No sales"]),reply_markup=back("vendor"))
  elif d=="admin":
   if not is_admin(u):await qq.answer("⛔",show_alert=True);return
   kb=[[B("Add Log 🪵",callback_data="admin_add_log"),B("My Logs / Backend 📦",callback_data="own_logs")],[B("Stats 📊",callback_data="admin_stats"),B("View Users 👥",callback_data="admin_users")],[B("Manage Users 👥",callback_data="manage_users"),B("Message User ✉️",callback_data="message_user")],[B("Reply Support 🎧",callback_data="reply_support"),B("Ban / Restrict ⛔",callback_data="ban_user")]]
   if is_super(u):kb+=[[B("Manage Vendors 🏪",callback_data="manage_vendors")],[B("Manage Admins ⚙️",callback_data="manage_admins")],[B("Manual Price 💲",callback_data="manual_price"),B("Bulk Price 💲",callback_data="bulk_price")],[B("Bulk Balance 💰",callback_data="bulk_balance"),B("Set Rates 💲",callback_data="admin_rates")],[B("Broadcast 📢",callback_data="broadcast"),B("Maintenance 🛠",callback_data="maintenance")]]
   kb.append([B("Back ⬅️",callback_data="home"),B("Home 🏠",callback_data="home")]);await qq.answer();await qq.edit_message_text("⚙️ Admin Panel",reply_markup=M(kb))
  elif d in ("admin_add_log","broadcast","admin_rates"):
   if not is_admin(u):await qq.answer("⛔",show_alert=True);return
   ctx.user_data["awaiting"]=d;await qq.answer();await qq.edit_message_text({"admin_add_log":"Bulk format:\nFacebook | Facebook with page | 1000\nPreview | Backend\nPreview | Backend","admin_rates":"FIVESIM_RATE 1500\nFIVESIM_PROFIT 500\nGLOBERBOOST_RATE 1500\nGLOBERBOOST_PROFIT 500"}.get(d,"Send message:"),reply_markup=back("admin"))
  elif d=="admin_stats" and is_admin(u):
   users=q("SELECT COUNT(*) FROM users",(),1)[0];sales=q("SELECT COALESCE(SUM(-amount),0) FROM transactions WHERE type='purchase'",(),1)[0];await qq.answer();await qq.edit_message_text(f"📊 Users {users}\nSales ₦{sales:,}",reply_markup=back("admin"))
  elif d=="admin_users" and is_admin(u):
   rows=q("SELECT user_id,username,balance,spent FROM users ORDER BY user_id DESC LIMIT 20");await qq.answer();await qq.edit_message_text("Users\n"+"\n".join([f"{i} @{un} ₦{b:,} spent ₦{s:,}" for i,un,b,s in rows]),reply_markup=back("admin"))
  elif d=="maintenance" and is_super(u):
   cur=q("SELECT value FROM settings WHERE key='MAINTENANCE'",(),1);new="off" if cur and cur[0]=="on" else "on";q("INSERT INTO settings(key,value) VALUES('MAINTENANCE',%s) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value",(new,));await qq.answer(f"Maintenance {new}",show_alert=True)
 except Exception as e:print("CB ERROR",d,repr(e),flush=True);await qq.answer(f"Error: {e}",show_alert=True)
def parse_bulk_log(t):
 lines=[x.strip() for x in t.splitlines() if x.strip()]
 if lines and lines[0].count("|")>=2 and not re.search(r"Category:",lines[0],re.I):
  cat,title,price=[x.strip() for x in lines[0].split("|",2)];price=int(re.sub(r"\D","",price));items=[]
  for line in lines[1:]:
   if "|" in line:
    pr,be=[x.strip() for x in line.split("|",1)];items.append((pr,be))
  return cat,title,price,items
 cat=re.search(r"Category:\s*(.+)",t,re.I).group(1).strip();title=re.search(r"Title:\s*(.+)",t,re.I).group(1).strip();price=int(re.search(r"Price:\s*(\d+)",t,re.I).group(1));items=[]
 for pv in re.findall(r"Preview:\s*(.+)",t,re.I):
  pr,be=[x.strip() for x in pv.split("|",1)] if "|" in pv else (pv,pv);items.append((pr,be))
 return cat,title,price,items
async def on_text(update,ctx):
 u=update.effective_user;msg=update.message;t=(msg.text or "").strip();state=ctx.user_data.get("awaiting");ensure(u)
 if banned(u.id) and not is_super(u):await msg.reply_text("⛔ Restricted.");return
 try:
  if t.upper().startswith("BANK:"):
   s=q("SELECT id,earning FROM vendor_sales WHERE vendor_id=%s AND status='awaiting_bank' ORDER BY id LIMIT 1",(u.id,),1)
   if s:
    q("UPDATE vendor_sales SET bank=%s,status='bank_sent' WHERE id=%s",(t,s[0]));send_tg(super_id(),f"🏦 VENDOR PAYOUT #{s[0]}\nVendor {u.id} @{u.username}\nPay 80% ₦{s[1]:,}\n{t}",M([[B("✅ Mark as Paid",callback_data=f"paid_vendor:{s[0]}")]]));await msg.reply_text("✅ Bank sent to SUPA.",reply_markup=home_btn());return
   s=q("SELECT id,earning FROM admin_sales WHERE admin_id=%s AND status='awaiting_bank' ORDER BY id LIMIT 1",(u.id,),1)
   if s:
    q("UPDATE admin_sales SET bank=%s,status='bank_sent' WHERE id=%s",(t,s[0]));send_tg(super_id(),f"🏦 CO-ADMIN PAYOUT #{s[0]}\nAdmin {u.id} @{u.username}\nPay 90% ₦{s[1]:,}\n{t}",M([[B("✅ Mark as Paid",callback_data=f"paid_admin:{s[0]}")]]));await msg.reply_text("✅ Bank sent to SUPA.",reply_markup=home_btn());return
  if state=="vendor_apply":
   def f(label):
    m=re.search(label+r":\s*(.+)",t,re.I);return m.group(1).strip() if m else ""
   name,email,wa,call,bank,acct=f("NAME"),f("EMAIL"),f("WHATSAPP NUMBER"),f("CALLING NUMBER"),f("BANK NAME"),f("ACCOUNT NUMBER")
   if not all([name,email,wa,call,bank,acct]):await msg.reply_text("❌ Fill NAME, EMAIL, WHATSAPP NUMBER, CALLING NUMBER, BANK NAME, ACCOUNT NUMBER",reply_markup=back("home"));return
   ctx.user_data["awaiting"]=None;aid=q("INSERT INTO vendor_apps(user_id,username,name,email,whatsapp,calling,bank,account_number,created_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",(u.id,u.username,name,email,wa,call,bank,acct,now()),1)[0]
   await notify(ctx,f"🏪 VENDOR APPLICATION #{aid} (20% shop)\n{name} @{u.username} {u.id}\n{email}\nWhatsApp {wa} Calling {call}\n{bank} {acct}\n{t}",M([[B("✅ Approve",callback_data=f"approve_vendor:{aid}"),B("❌ Reject",callback_data=f"reject_vendor:{aid}")]]));await msg.reply_text("✅ Application sent.",reply_markup=home_btn());return
  if state=="add_backend":
   pid=ctx.user_data["own_pid"];ctx.user_data["awaiting"]=None;added=0
   for line in t.splitlines():
    if "|" in line:
     pr,be=[x.strip() for x in line.split("|",1)];q("INSERT INTO log_stock(product_id,profile_link,backend_details,owner_id) VALUES(%s,%s,%s,%s)",(pid,pr,be,u.id));added+=1
   await msg.reply_text(f"✅ Added {added} backend to your product.",reply_markup=home_btn());return
  if state=="search_country":
   ctx.user_data["awaiting"]=None;allc=await asyncio.to_thread(sim_countries);ctx.user_data["countries"]=[x for x in allc if t.lower() in x[1].lower() or t.lower() in x[0].lower()];items=[(i,n) for i,(c,n) in enumerate(ctx.user_data["countries"])];kb,page,pages=page_items(items,0,"country:");await msg.reply_text("Search result:",reply_markup=M(kb));return
  if state=="search_product":
   ctx.user_data["awaiting"]=None;allp=await asyncio.to_thread(sim_products,ctx.user_data["country_code"]);ctx.user_data["products"]=[x for x in allp if t.lower() in x[1].lower()];items=[(i,n) for i,(c,n) in enumerate(ctx.user_data["products"])];kb,page,pages=page_items(items,0,"product:",10,"buy_numbers");await msg.reply_text("Search result:",reply_markup=M(kb));return
  if state=="search_boost":
   ctx.user_data["awaiting"]=None;await msg.reply_text("⏳ Searching...",reply_markup=home_btn());svcs=[s for s in await asyncio.to_thread(boost_services) if t.lower() in (s["name"]+" "+s["cat"]).lower()];ctx.user_data["bsvcs"]=svcs;ctx.user_data["platform"]="Search";chunk=svcs[:8];kb=[[B(f"{s['name'][:45]} - ₦{boost_price(s['rate'],1000):,}/1k",callback_data=f"bsvc:{i}")] for i,s in enumerate(chunk)]+[[B("Back ⬅️",callback_data="boost"),B("Home 🏠",callback_data="home")]];await msg.reply_text("Search result:",reply_markup=M(kb));return
  if state=="search_logs":
   ctx.user_data["awaiting"]=None;rows=q("SELECT p.id,p.title,p.price,COUNT(s.id) FROM log_products p JOIN log_stock s ON s.product_id=p.id AND s.status='available' WHERE (lower(p.title) LIKE %s OR lower(p.category) LIKE %s) AND COALESCE(p.paused,FALSE)=FALSE GROUP BY p.id,p.title,p.price",(f"%{t.lower()}%",f"%{t.lower()}%"));await msg.reply_text("Search Logs:",reply_markup=M([[B(f"{title} - ₦{price:,} ({n})",callback_data=f"logprod:{pid}")] for pid,title,price,n in rows]+[[B("Back ⬅️",callback_data="cat_logs"),B("Home 🏠",callback_data="home")]]));return
  if state=="add_funds":
   if not t.replace(",","").isdigit() or int(t.replace(",",""))<MIN_FUND:await msg.reply_text(f"Minimum ₦{MIN_FUND}",reply_markup=back("wallet"));return
   amt=int(t.replace(",",""));ctx.user_data["awaiting"]=None;ref=f"dleo_{u.id}_{uuid.uuid4().hex[:8]}";q("INSERT INTO payments(ref,user_id,amount) VALUES(%s,%s,%s)",(ref,u.id,amt));r=await asyncio.to_thread(lambda:requests.post("https://api.paystack.co/charge",headers={"Authorization":f"Bearer {PAYSTACK}"},json={"email":f"user{u.id}@dleoplug.com","amount":amt*100,"reference":ref,"bank_transfer":{"account_expires_at":None}},timeout=20));d=r.json();print("PAYSTACK CHARGE",r.status_code,r.text[:400],flush=True);data=d.get("data",{}) if isinstance(d,dict) else {};inner=data.get("data",data) if isinstance(data,dict) else {};acct=inner.get("account_number") or data.get("account_number");bank=inner.get("bank",data.get("bank",{}));bank_name=bank.get("name") if isinstance(bank,dict) else bank
   if acct:await msg.reply_text(f"🏦 Transfer ₦{amt:,} to:\nBank: {bank_name}\nAccount: `{acct}`\nName: {inner.get('account_name',data.get('account_name',''))}",parse_mode="Markdown",reply_markup=M([[B("✅ Confirm Payment",callback_data=f"check_pay:{ref}")],[B("❌ Cancel Payment",callback_data=f"cancel_pay:{ref}")],[B("Back ⬅️",callback_data="wallet"),B("Home 🏠",callback_data="home")]]))
   else:q("UPDATE payments SET status='cancelled' WHERE ref=%s",(ref,));await msg.reply_text(f"❌ Paystack: {d.get('message','unknown')}",reply_markup=back("wallet"))
   return
  if state in ("admin_add_log","vendor_add_log"):
   if state=="vendor_add_log" and (is_admin(u) or not is_vendor(u)):return
   if state=="admin_add_log" and not is_admin(u):return
   cat,title,price,items=parse_bulk_log(t);owner=u.id;row=q("SELECT id FROM log_products WHERE category=%s AND title=%s AND owner_id=%s",(cat,title,owner),1)
   if row:pid=row[0];q("UPDATE log_products SET price=%s WHERE id=%s",(price,pid))
   else:pid=q("INSERT INTO log_products(category,title,description,price,owner_id) VALUES(%s,%s,%s,%s,%s) RETURNING id",(cat,title,f"{title} - {cat}",price,owner),1)[0]
   for pr,be in items:q("INSERT INTO log_stock(product_id,profile_link,backend_details,owner_id) VALUES(%s,%s,%s,%s)",(pid,pr,be,owner))
   ctx.user_data["awaiting"]=None;await msg.reply_text(f"✅ Added {cat} | {title} | ₦{price:,} x{len(items)} backend",reply_markup=home_btn());return
  if state=="boost_qty":
   s=ctx.user_data["bsvc"];qty=int(t.replace(",",""))
   if qty<s["min"] or qty>s["max"]:await msg.reply_text(f"Quantity {s['min']:,}-{s['max']:,}",reply_markup=back("boost"));return
   ctx.user_data["bqty"]=qty;ctx.user_data["awaiting"]="boost_link";await msg.reply_text(f"Price ₦{boost_price(s['rate'],qty):,}\nSend link:",reply_markup=back("boost"));return
  if state=="boost_link":
   ctx.user_data["blink"]=t;ctx.user_data["awaiting"]=None;s=ctx.user_data["bsvc"];qty=ctx.user_data["bqty"];await msg.reply_text(f"Confirm Boost\n{s['name']}\n{t}\nQty {qty:,}\n₦{boost_price(s['rate'],qty):,}",reply_markup=M([[B("✅ Confirm Order",callback_data="boost_confirm")],[B("Back ⬅️",callback_data="boost"),B("Home 🏠",callback_data="home")]]));return
  if state=="ban_user" and is_admin(u):
   ctx.user_data["awaiting"]=None;p=t.split()
   if p[0].lower()=="unban":q("DELETE FROM bans WHERE user_id=%s",(int(p[1]),));await msg.reply_text("✅ Unbanned",reply_markup=back("admin"));return
   uid=int(p[1]);dur=p[2].lower();reason=" ".join(p[3:])
   until=datetime.now(timezone.utc)+timedelta(days=3650) if dur=="permanent" else datetime.now(timezone.utc)+timedelta(hours=int(dur[:-1])) if dur.endswith("h") else datetime.now(timezone.utc)+timedelta(days=int(dur[:-1]))
   q("INSERT INTO bans(user_id,until,reason) VALUES(%s,%s,%s) ON CONFLICT(user_id) DO UPDATE SET until=EXCLUDED.until,reason=EXCLUDED.reason",(uid,until,reason));send_tg(uid,f"⛔ Restricted until {until}\n{reason}");await msg.reply_text(f"✅ Restricted {uid} until {until}",reply_markup=back("admin"));return
  if state=="manage_users" and is_admin(u):
   ctx.user_data["awaiting"]=None;p=t.split();action=p[0].lower();uid=int(p[1])
   if action=="check":await msg.reply_text(f"User {uid}\nBalance ₦{bal(uid)[0]:,}\nSpent ₦{bal(uid)[1]:,}",reply_markup=back("admin"));return
   amt=int(p[2].replace(",",""))
   if action=="add":credit(uid,amt,"Admin credit")
   elif action=="remove":q("UPDATE users SET balance=GREATEST(balance-%s,0) WHERE user_id=%s",(amt,uid));tx(uid,-amt,"admin","Admin deduction")
   elif action=="edit":old=bal(uid)[0];q("UPDATE users SET balance=%s WHERE user_id=%s",(amt,uid));tx(uid,amt-old,"admin","Admin edit")
   await msg.reply_text(f"✅ User {uid} ₦{bal(uid)[0]:,}",reply_markup=back("admin"));return
  if state in ("message_user","reply_support") and is_admin(u):
   ctx.user_data["awaiting"]=None;uid,txt=[x.strip() for x in t.split("|",1)];send_tg(int(uid),("🎧 Support Reply:\n" if state=="reply_support" else "✉️ Admin Message:\n")+txt);await msg.reply_text("✅ Sent",reply_markup=back("admin"));return
  if state in ("manual_price","bulk_price") and is_super(u):
   ctx.user_data["awaiting"]=None;done=0
   for line in t.splitlines():
    c,p,price=[x.strip().lower() for x in line.split("|")];price=int(price.replace(",",""))
    if price==0:q("DELETE FROM number_prices WHERE country_code=%s AND product_code=%s",(c,p))
    else:q("INSERT INTO number_prices VALUES(%s,%s,%s) ON CONFLICT(country_code,product_code) DO UPDATE SET price=EXCLUDED.price",(c,p,price))
    done+=1
   await msg.reply_text(f"✅ Updated {done}",reply_markup=back("admin"));return
  if state=="bulk_balance" and is_super(u):
   ctx.user_data["awaiting"]=None;done=0
   for line in t.splitlines():
    uid,amt=line.replace(","," ").split();credit(int(uid),int(amt),"Bulk balance");done+=1
   await msg.reply_text(f"✅ Bulk {done}",reply_markup=back("admin"));return
  if state in ("remove_vendor","add_admin","remove_admin") and is_super(u):
   ctx.user_data["awaiting"]=None;name=t.replace("@","").strip().lower()
   if state=="remove_vendor":q("DELETE FROM vendors WHERE lower(username)=%s OR user_id=%s",(name,int(name) if name.isdigit() else 0))
   elif state=="add_admin":q("INSERT INTO admins(username,added_by) VALUES(%s,%s) ON CONFLICT DO NOTHING",(name,u.username))
   else:q("DELETE FROM admins WHERE lower(username)=%s",(name,))
   await msg.reply_text("✅ Done",reply_markup=back("admin"));return
  if state=="broadcast" and is_super(u):
   ctx.user_data["awaiting"]=None
   for (uid,) in q("SELECT user_id FROM users") or []:send_tg(uid,f"📢 {t}")
   await msg.reply_text("✅ Broadcast sent",reply_markup=back("admin"));return
  if state=="admin_rates" and is_super(u):
   k,v=t.split();q("INSERT INTO settings(key,value) VALUES(%s,%s) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value",(k.upper(),v));SET_CACHE.pop(k.upper(),None);ctx.user_data["awaiting"]=None;await msg.reply_text("✅ Rate saved",reply_markup=back("admin"));return
  if state=="support":
   ctx.user_data["awaiting"]=None;await notify(ctx,f"🎧 Support {u.id} @{u.username}:\n{t}\nReply: Admin > Reply Support > {u.id} | reply");await msg.reply_text("✅ Sent to support",reply_markup=home_btn());return
  await start(update,ctx)
 except Exception as e:print("TEXT ERROR",state,repr(e),flush=True);await msg.reply_text(f"❌ Error: {e}",reply_markup=home_btn())
def main():
 init();threading.Thread(target=run_web,daemon=True).start();print("Bot starting...",flush=True);app=Application.builder().token(TOKEN).concurrent_updates(True).build();app.add_handler(CommandHandler("start",start));app.add_handler(CallbackQueryHandler(on_callback));app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,on_text));app.run_polling()
if __name__=="__main__":main()
