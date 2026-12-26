import os,re,math,uuid,time,asyncio,threading,requests,psycopg,hmac,hashlib
from datetime import datetime,timezone,timedelta
from flask import Flask,request
from telegram import Update,InlineKeyboardButton as B,InlineKeyboardMarkup as M
from telegram.ext import Application,CommandHandler,CallbackQueryHandler,MessageHandler,ContextTypes,filters

def env(*n,d=""):
    for x in n:
        if os.getenv(x,"").strip(): return os.getenv(x).strip()
    return d
TOKEN=env("BOT_TOKEN","TELEGRAM_BOT_TOKEN"); DB_URL=env("DATABASE_URL")
PAYSTACK=env("PAYSTACK_SECRET_KEY","PAYSTACK_SECRET")
SUPER=env("SUPER_ADMIN_USERNAME","SUPER_ADMIN",d="hardesoy3").replace("@","").lower()
SIM_URL=env("FIVESIM_API_URL",d="https://5sim.net/v1").rstrip("/")
if not SIM_URL.endswith("/v1"): SIM_URL+="/v1"
SIM_KEY=env("FIVESIM_API_KEY"); GLOBE_URL=env("GLOBERBOOST_API_URL"); GLOBE_KEY=env("GLOBERBOOST_API_KEY")
MIN_FUND=100; CACHE={}; SIM_H={"Authorization":f"Bearer {SIM_KEY}","Accept":"application/json"}
BAD=["fuck you","stupid admin","useless admin","idiot","bastard","thief","scammer admin"]

def q(sql,a=(),one=False):
    with psycopg.connect(DB_URL,autocommit=True) as c:
        with c.cursor() as cur:
            cur.execute(sql,a)
            if cur.description:
                r=cur.fetchall(); return r[0] if one and r else (None if one else r)
def init():
    for s in [
    "CREATE TABLE IF NOT EXISTS users(user_id BIGINT PRIMARY KEY,username TEXT,balance BIGINT DEFAULT 0,spent BIGINT DEFAULT 0,ref_by BIGINT,blocked BOOLEAN DEFAULT FALSE,restricted_until BIGINT DEFAULT 0,created_at BIGINT DEFAULT 0)",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS username TEXT",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS blocked BOOLEAN DEFAULT FALSE",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS restricted_until BIGINT DEFAULT 0",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS created_at BIGINT DEFAULT 0",
    "CREATE TABLE IF NOT EXISTS admins(username TEXT PRIMARY KEY,added_by TEXT)",
    "CREATE TABLE IF NOT EXISTS log_products(id SERIAL PRIMARY KEY,category TEXT,title TEXT,description TEXT,price BIGINT)",
    "CREATE TABLE IF NOT EXISTS log_stock(id SERIAL PRIMARY KEY,product_id INT,profile_link TEXT,backend_details TEXT,status TEXT DEFAULT 'available',buyer_id BIGINT,sold_at TEXT,price BIGINT DEFAULT 0)",
    "ALTER TABLE log_stock ADD COLUMN IF NOT EXISTS price BIGINT DEFAULT 0",
    "CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT)",
    "CREATE TABLE IF NOT EXISTS payments(ref TEXT PRIMARY KEY,user_id BIGINT,amount BIGINT,status TEXT DEFAULT 'pending')",
    "CREATE TABLE IF NOT EXISTS transactions(id SERIAL PRIMARY KEY,user_id BIGINT,amount BIGINT,type TEXT,note TEXT,created_at TEXT)",
    "CREATE TABLE IF NOT EXISTS number_orders(id SERIAL PRIMARY KEY,user_id BIGINT,number_title TEXT,phone TEXT,price BIGINT,status TEXT DEFAULT 'active',expires_at BIGINT,external_id TEXT,created_at TEXT,code TEXT,country TEXT,service TEXT,sms_count INT DEFAULT 0,msg_id BIGINT,chat_id BIGINT)",
    "ALTER TABLE number_orders ADD COLUMN IF NOT EXISTS code TEXT",
    "ALTER TABLE number_orders ADD COLUMN IF NOT EXISTS country TEXT",
    "ALTER TABLE number_orders ADD COLUMN IF NOT EXISTS service TEXT",
    "ALTER TABLE number_orders ADD COLUMN IF NOT EXISTS sms_count INT DEFAULT 0",
    "ALTER TABLE number_orders ADD COLUMN IF NOT EXISTS msg_id BIGINT",
    "ALTER TABLE number_orders ADD COLUMN IF NOT EXISTS chat_id BIGINT",
    "ALTER TABLE number_orders ADD COLUMN IF NOT EXISTS expires_at BIGINT",
    "CREATE TABLE IF NOT EXISTS boost_orders(id SERIAL PRIMARY KEY,user_id BIGINT,title TEXT,link TEXT,price BIGINT,qty BIGINT,status TEXT DEFAULT 'processing',external_id TEXT,created_at TEXT,platform TEXT,remains BIGINT,refunded BOOLEAN DEFAULT FALSE)",
    "ALTER TABLE boost_orders ADD COLUMN IF NOT EXISTS platform TEXT",
    "ALTER TABLE boost_orders ADD COLUMN IF NOT EXISTS remains BIGINT",
    "ALTER TABLE boost_orders ADD COLUMN IF NOT EXISTS refunded BOOLEAN DEFAULT FALSE",
    "CREATE TABLE IF NOT EXISTS number_prices(country_code TEXT,product_code TEXT,country_name TEXT,product_name TEXT,price BIGINT,PRIMARY KEY(country_code,product_code))",
    "CREATE TABLE IF NOT EXISTS audit(id SERIAL PRIMARY KEY,actor TEXT,action TEXT,created_at TEXT)",
    "CREATE TABLE IF NOT EXISTS events(id SERIAL PRIMARY KEY,user_id BIGINT,kind TEXT,created_at BIGINT)",
    "CREATE TABLE IF NOT EXISTS alerts(user_id BIGINT,kind TEXT,created_at BIGINT)"]:
        q(s)
def now(): return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
def ensure(u,ref=None):
    q("INSERT INTO users(user_id,username,ref_by,created_at) VALUES(%s,%s,%s,%s) ON CONFLICT(user_id) DO UPDATE SET username=EXCLUDED.username",(u.id,u.username,ref,int(time.time())))
def bal(uid):
    q("INSERT INTO users(user_id) VALUES(%s) ON CONFLICT DO NOTHING",(uid,))
    r=q("SELECT balance,spent FROM users WHERE user_id=%s",(uid,),1); return r[0],r[1]
def tx(uid,amt,typ,note): q("INSERT INTO transactions(user_id,amount,type,note,created_at) VALUES(%s,%s,%s,%s,%s)",(uid,amt,typ,note,now()))
def debit(uid,amt,note):
    if bal(uid)[0]<amt: return False
    q("UPDATE users SET balance=balance-%s,spent=spent+%s WHERE user_id=%s",(amt,amt,uid)); tx(uid,-amt,"purchase",note); return True
def credit(uid,amt,note):
    bal(uid); q("UPDATE users SET balance=balance+%s WHERE user_id=%s",(amt,uid)); tx(uid,amt,"credit",note)
def setting(k):
    r=q("SELECT value FROM settings WHERE key=%s",(k,),1)
    if r:
        try: return float(r[0])
        except: pass
    v=env(k)
    if v:
        try: return float(v)
        except: pass
    return {"FIVESIM_RATE":1600,"FIVESIM_PROFIT":900,"GLOBERBOOST_RATE":1500,"GLOBERBOOST_PROFIT":1000}.get(k,0)
def is_super(u): return bool(u and u.username and u.username.lower()==SUPER)
def is_admin(u): return is_super(u) or bool(u and u.username and q("SELECT 1 FROM admins WHERE lower(username)=%s",(u.username.lower(),),1))
def audit(u,action): q("INSERT INTO audit(actor,action,created_at) VALUES(%s,%s,%s)",(getattr(u,"username",None) or str(getattr(u,"id","system")),action,now()))
def restricted(u):
    if is_super(u): return None
    r=q("SELECT blocked,restricted_until FROM users WHERE user_id=%s",(u.id,),1)
    if r and r[0]: return "🚫 You have been blocked from this bot."
    if r and (r[1] or 0)>time.time(): return f"⏳ You are restricted. Try again in {math.ceil(((r[1]-time.time())/60))} minute(s)."
    return None
async def notify(bot,text,main_only=False):
    rows=q("SELECT user_id FROM users WHERE lower(username)=%s",(SUPER,)) if main_only else q("SELECT user_id FROM users WHERE lower(username)=%s OR lower(username) IN (SELECT lower(username) FROM admins)",(SUPER,))
    for (uid,) in rows:
        try: await bot.send_message(uid,text)
        except: pass
async def detect(bot,u,kind,detail):
    t=int(time.time()); q("INSERT INTO events(user_id,kind,created_at) VALUES(%s,%s,%s)",(u.id,kind,t))
    recent=q("SELECT 1 FROM alerts WHERE user_id=%s AND kind=%s AND created_at>%s",(u.id,kind,t-3600),1)
    if recent or is_admin(u): return
    q("INSERT INTO alerts VALUES(%s,%s,%s)",(u.id,kind,t))
    kb=M([[B("🚫 Block",callback_data=f"blockuser:{u.id}")],[B("Restrict 10m",callback_data=f"restrict:{u.id}:600"),B("Restrict 1h",callback_data=f"restrict:{u.id}:3600")],[B("Restrict 1d",callback_data=f"restrict:{u.id}:86400"),B("Restrict 7d",callback_data=f"restrict:{u.id}:604800")],[B("Ignore",callback_data="ignorealert")]])
    for (uid,) in q("SELECT user_id FROM users WHERE lower(username)=%s",(SUPER,)):
        try: await bot.send_message(uid,f"🔎 Bot Detection Notice\n\nUsername: @{u.username or 'N/A'}\nUser ID: {u.id}\nDetected: {detail}",reply_markup=kb)
        except: pass
async def spam_check(bot,u):
    t=int(time.time()); q("INSERT INTO events(user_id,kind,created_at) VALUES(%s,'msg',%s)",(u.id,t))
    c=q("SELECT COUNT(*) FROM events WHERE user_id=%s AND kind='msg' AND created_at>%s",(u.id,t-60),1)[0]
    if c>=15: await detect(bot,u,"spam",f"Spam messages: {c} messages within 1 minute")

def verify_pay(ref):
    try:
        r=requests.get(f"https://api.paystack.co/transaction/verify/{ref}",headers={"Authorization":f"Bearer {PAYSTACK}"},timeout=15)
        d=r.json(); print("PAYSTACK",ref,r.status_code,r.text[:200],flush=True)
        if d.get("status") and d["data"]["status"]=="success":
            row=q("SELECT user_id,amount,status FROM payments WHERE ref=%s",(ref,),1)
            if row and row[2]=="pending":
                amt=d["data"]["amount"]//100
                q("UPDATE payments SET status='success',amount=%s WHERE ref=%s",(amt,ref)); credit(row[0],amt,"Funding via Paystack Transfer")
                requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",json={"chat_id":row[0],"text":f"✅ Payment confirmed. ₦{amt:,} added. Balance: ₦{bal(row[0])[0]:,}"},timeout=15)
                return True
            return bool(row and row[2]=="success")
    except Exception as e: print("PAY ERROR",repr(e),flush=True)
    return False
web=Flask(__name__)
@web.route("/")
def hp(): return "DLEO PLUG Bot is running"
@web.route("/paystack/callback")
def pcb():
    ref=request.args.get("reference") or request.args.get("trxref")
    if ref: verify_pay(ref)
    return "Payment received. Please return to Telegram."
@web.route("/paystack/webhook",methods=["POST"])
def pwh():
    sig=request.headers.get("x-paystack-signature","")
    calc=hmac.new(PAYSTACK.encode(),request.get_data(),hashlib.sha512).hexdigest()
    if sig!=calc: return "bad signature",400
    ev=request.get_json(silent=True) or {}; data=ev.get("data",{})
    if ev.get("event")=="charge.success" and data.get("reference"): verify_pay(data["reference"])
    if ev.get("event")=="bank.transfer.rejected" and data.get("reference"):
        row=q("SELECT user_id FROM payments WHERE ref=%s",(data["reference"],),1)
        if row: requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",json={"chat_id":row[0],"text":"❌ Transfer rejected. Please send the exact amount to a new account number. Paystack will refund the wrong amount."},timeout=15)
    return "ok",200
def run_web(): web.run(host="0.0.0.0",port=int(os.getenv("PORT","10000")))

def cached(key,fn,ttl=120):
    if key in CACHE and time.time()-CACHE[key][0]<ttl: return CACHE[key][1]
    v=fn(); CACHE[key]=(time.time(),v); return v
def sim_countries():
    return cached("countries",lambda: sorted([(k,v.get("text_en",k.title())) for k,v in requests.get(f"{SIM_URL}/guest/countries",timeout=20).json().items()],key=lambda x:x[1]),3600)
def sim_products(country):
    return cached("prod_"+country,lambda: sorted([(k,k.title()) for k in requests.get(f"{SIM_URL}/guest/products/{country}/any",timeout=20).json().keys()]),600)
def sim_price(country,product):
    manual=q("SELECT price FROM number_prices WHERE country_code=%s AND product_code=%s",(country,product),1)
    r=requests.get(f"{SIM_URL}/guest/prices",params={"country":country,"product":product},timeout=20)
    data=r.json()[country][product]; ops=[(float(v["cost"]),k) for k,v in data.items() if v.get("count",0)>0]
    if not ops: return None
    cost,operator=max(ops)
    return operator,int(manual[0]) if manual else math.ceil(cost*setting("FIVESIM_RATE")+setting("FIVESIM_PROFIT"))
def globe(action,**kw):
    r=requests.post(GLOBE_URL,data={"key":GLOBE_KEY,"action":action,**kw},timeout=25)
    print("GLOBERBOOST",action,r.status_code,r.text[:250],flush=True); return r.json()
def boost_services():
    def f():
        d=globe("services"); out=[]
        if isinstance(d,list):
            for s in d: out.append({"id":str(s.get("service",s.get("id"))),"name":str(s.get("name","")),"cat":str(s.get("category","")),"rate":float(s.get("rate",0)),"min":int(s.get("min",10)),"max":int(s.get("max",100000))})
        return out
    return cached("boost_services",f,300)
def boost_price(rate,qty): return max(50,math.ceil(float(rate)/1000*qty*setting("GLOBERBOOST_RATE")+setting("GLOBERBOOST_PROFIT")/1000*qty))
PLATFORMS=["Facebook","Instagram","TikTok","Twitter","YouTube","Telegram","WhatsApp","Spotify","Snapchat","Discord"]
def platform_of(s):
    t=(s["name"]+" "+s["cat"]).lower()
    for p in PLATFORMS:
        if p.lower() in t or (p=="Twitter" and " x " in " "+t+" "): return p
    return "Other"

def num_text(title,phone,price,exp,count):
    left=max(0,int((exp or 0)-time.time())); mm,ss=divmod(left,60)
    return f"✅ Number Purchased\n\n{title}\nNumber: `{phone}`\nPrice: ₦{price:,}\nCodes received: {count}\nExpires in: {mm:02d}:{ss:02d}\nStatus: {'Waiting for more codes' if count else 'Waiting for code'}"
def num_kb(oid,count):
    kb=[]
    if count: kb.append([B("✅ Finish Number",callback_data=f"finishnum:{oid}")])
    else: kb.append([B("❌ Cancel Order",callback_data=f"cancelnum:{oid}")])
    kb.append([B("My Numbers 📞",callback_data="my_numbers")]); return M(kb)
async def poll_number(bot,oid):
    last_edit=0
    while True:
        row=q("SELECT user_id,number_title,phone,price,status,external_id,expires_at,sms_count,msg_id,chat_id,code FROM number_orders WHERE id=%s",(oid,),1)
        if not row or row[4]!="active": return
        uid,title,phone,price,_,ext,exp,count,msg_id,chat_id,oldcode=row; count=count or 0
        try:
            d=requests.get(f"{SIM_URL}/user/check/{ext}",headers=SIM_H,timeout=20).json(); sms=d.get("sms") or []
            if len(sms)>count:
                codes=[str(x.get("code") or x.get("text") or "") for x in sms]
                for i in range(count,len(sms)):
                    await bot.send_message(uid,f"📩 New Code #{i+1}\n\n{title}\nNumber: {phone}\nCode: `{codes[i]}`\n\nBot still dey wait for more codes till number expire or you tap Finish.",parse_mode="Markdown",reply_markup=num_kb(oid,i+1))
                count=len(sms); q("UPDATE number_orders SET sms_count=%s,code=%s WHERE id=%s",(count,", ".join(codes),oid))
            st=str(d.get("status","")).upper()
            if st in ("CANCELED","TIMEOUT","BANNED","FINISHED") or (exp and time.time()>=exp):
                if count:
                    q("UPDATE number_orders SET status='completed' WHERE id=%s",(oid,))
                    await bot.send_message(uid,f"✅ Completed\n\n{title}\nNumber: {phone}\nTotal codes: {count}\nStatus: Completed")
                else:
                    try: requests.get(f"{SIM_URL}/user/cancel/{ext}",headers=SIM_H,timeout=20)
                    except: pass
                    credit(uid,price,"Number refund - no code received"); q("UPDATE number_orders SET status='expired' WHERE id=%s",(oid,))
                    await bot.send_message(uid,f"❌ Expired. No code was received for {phone}. ₦{price:,} has been refunded.")
                return
            if msg_id and chat_id and time.time()-last_edit>=30:
                last_edit=time.time()
                try: await bot.edit_message_text(num_text(title,phone,price,exp,count),chat_id=chat_id,message_id=msg_id,parse_mode="Markdown",reply_markup=num_kb(oid,count))
                except: pass
        except Exception as e: print("NUMBER POLL",repr(e),flush=True)
        await asyncio.sleep(10)
async def check_boost(bot,oid):
    row=q("SELECT user_id,title,link,price,qty,status,external_id,refunded FROM boost_orders WHERE id=%s",(oid,),1)
    if not row or row[7] or row[5]=="completed": return
    uid,title,link,price,qty,_,ext,_=row
    try: d=globe("status",order=ext)
    except: return
    st=str(d.get("status","")).lower(); remains=int(float(d.get("remains",0) or 0))
    if st=="completed":
        q("UPDATE boost_orders SET status='completed',remains=0 WHERE id=%s",(oid,))
        await bot.send_message(uid,f"🧾 Boost Receipt\n\nOrder ID: {ext}\nService: {title}\nLink: {link}\nQuantity: {qty:,}\nPrice: ₦{price:,}\nStatus: Completed")
    elif st in ("partial","canceled","cancelled"):
        refund=math.ceil(price*remains/qty) if remains else price; credit(uid,refund,f"Boost {st} refund")
        q("UPDATE boost_orders SET status=%s,remains=%s,refunded=TRUE WHERE id=%s",(st,remains,oid))
        await bot.send_message(uid,f"🧾 Boost Receipt\n\nOrder ID: {ext}\nService: {title}\nLink: {link}\nQuantity Ordered: {qty:,}\nQuantity Delivered: {qty-remains:,}\nQuantity Remaining: {remains:,}\nAmount Paid: ₦{price:,}\nAmount Refunded: ₦{refund:,}\nStatus: {st.title()}\nNew Balance: ₦{bal(uid)[0]:,}")
async def poll_boost(bot,oid):
    for _ in range(2880):
        await asyncio.sleep(60); r=q("SELECT status,refunded FROM boost_orders WHERE id=%s",(oid,),1)
        if not r or r[1] or r[0] in ("completed","partial","canceled","cancelled"): return
        await check_boost(bot,oid)
async def notices(bot):
    while True:
        await asyncio.sleep(21600)
        try:
            msgs=[]
            try:
                d=requests.get(f"{SIM_URL}/user/profile",headers=SIM_H,timeout=20).json()
                if float(d.get("balance",999))<20: msgs.append(f"ℹ️ Notice: 5sim balance is {d.get('balance')}")
            except: pass
            try:
                d=globe("balance")
                if float(d.get("balance",999))<20: msgs.append(f"ℹ️ Notice: Globerboost balance is {d.get('balance')}")
            except: pass
            for pid,title in q("SELECT id,title FROM log_products"):
                c=q("SELECT COUNT(*) FROM log_stock WHERE product_id=%s AND status='available'",(pid,),1)[0]
                if c<=2: msgs.append(f"ℹ️ Notice: {title} log stock is {c} left")
            if msgs: await notify(bot,"\n".join(msgs))
        except Exception as e: print("NOTICE",repr(e),flush=True)
async def recover(app):
    for (oid,) in q("SELECT id FROM number_orders WHERE status='active'"): asyncio.create_task(poll_number(app.bot,oid))
    for (oid,) in q("SELECT id FROM boost_orders WHERE status NOT IN ('completed','partial','canceled','cancelled') AND COALESCE(refunded,FALSE)=FALSE"): asyncio.create_task(poll_boost(app.bot,oid))
    asyncio.create_task(notices(app.bot))

def home_kb(user):
    kb=[[B("BUY LOGS 🪵 - LIVE",callback_data="cat_logs")],[B("BUY NUMBERS 📞 - LIVE",callback_data="buy_numbers")],[B("BOOST 🚀 - LIVE",callback_data="boost")],[B("Wallet 💰",callback_data="wallet"),B("Profile 👤",callback_data="profile")],[B("Referral 🎁",callback_data="referral"),B("Help 🛠️",callback_data="help")]]
    if is_admin(user): kb.append([B("Admin Panel ⚙️",callback_data="admin")])
    kb.append([B("Home 🏠",callback_data="home")]); return M(kb)
def back(cb="home"): return M([[B("Back ⬅️",callback_data=cb)],[B("Home 🏠",callback_data="home")]])
def wallet_kb(): return M([[B("Add Funds 💰",callback_data="add_funds")],[B("Fund History 🧾",callback_data="fund_history")],[B("My Logs 🪵",callback_data="my_logs")],[B("My Numbers 📞",callback_data="my_numbers")],[B("My Boost 🚀",callback_data="my_boosts")],[B("Back ⬅️",callback_data="home")]])
async def start(update,ctx):
    u=update.effective_user; ref=None
    if update.message and ctx.args and ctx.args[0].startswith("ref_"):
        try: ref=int(ctx.args[0][4:])
        except: pass
    existed=q("SELECT 1 FROM users WHERE user_id=%s",(u.id,),1); ensure(u,ref if ref!=u.id else None)
    if ref and not existed and ref!=u.id:
        credit(ref,50,"Referral bonus")
        c=q("SELECT COUNT(*) FROM users WHERE ref_by=%s AND created_at>%s",(ref,int(time.time())-3600),1)[0]
        if c>=10:
            ru=q("SELECT username FROM users WHERE user_id=%s",(ref,),1)
            class RU: pass
            x=RU(); x.id=ref; x.username=ru[0] if ru else None
            await detect(ctx.bot,x,"referral",f"Possible referral abuse: {c} referrals within 1 hour")
        try: await ctx.bot.send_message(ref,"🎁 You earned ₦50 referral bonus.")
        except: pass
    b,sp=bal(u.id); txt=f"Welcome to DLEO PLUG! - LIVE STOCK 🟢\n\nID: #{u.id}\nBalance: ₦{b:,}\nSpent: ₦{sp:,}"
    if update.message: await update.message.reply_text(txt,reply_markup=home_kb(u))
    else: await update.callback_query.edit_message_text(txt,reply_markup=home_kb(u))
def page_kb(items,page,prefix,per=8,extra=None):
    pages=max(1,math.ceil(len(items)/per)); page=max(0,min(page,pages-1)); kb=[[B(label[:60],callback_data=f"{prefix}{i}")] for i,label in items[page*per:(page+1)*per]]
    nav=[]
    if page>0: nav.append(B("⬅️ Prev",callback_data=f"page:{prefix}:{page-1}"))
    if page<pages-1: nav.append(B("Next ➡️",callback_data=f"page:{prefix}:{page+1}"))
    if nav: kb.append(nav)
    if extra: kb+=extra
    kb.append([B("Back ⬅️",callback_data="home")]); return M(kb),page,pages
async def show_countries(qq,ctx,page=0,search="",admin_price=False):
    ctx.user_data["admin_price"]=admin_price
    items=[x for x in sim_countries() if search.lower() in x[1].lower()]; ctx.user_data["countries"]=items
    kb,page,pages=page_kb([(i,n) for i,(c,n) in enumerate(items)],page,"country:",8,[[B("Search Country 🔍",callback_data="search_country")]])
    await qq.edit_message_text(f"📞 Select Country (Page {page+1}/{pages})",reply_markup=kb)
async def show_products(qq,ctx,page=0,search=""):
    items=[x for x in sim_products(ctx.user_data["country_code"]) if search.lower() in x[1].lower()]; ctx.user_data["products"]=items
    kb,page,pages=page_kb([(i,n) for i,(c,n) in enumerate(items)],page,"product:",8,[[B("Search Service 🔍",callback_data="search_product")]])
    await qq.edit_message_text(f"📞 {ctx.user_data['country_name']} - Select Service (Page {page+1}/{pages})",reply_markup=kb)
async def show_boost_platforms(qq,ctx,page=0,search=""):
    plats=sorted(set(platform_of(s) for s in boost_services())); plats=[p for p in plats if search.lower() in p.lower()]; ctx.user_data["platforms"]=plats
    kb,page,pages=page_kb(list(enumerate(plats)),page,"bplat:",8,[[B("Search Platform 🔍",callback_data="search_bplat")]])
    await qq.edit_message_text(f"🚀 Select Platform (Page {page+1}/{pages})",reply_markup=kb)
async def show_boost_services(qq,ctx,page=0,search=""):
    plat=ctx.user_data["platform"]; svcs=[s for s in boost_services() if platform_of(s)==plat and search.lower() in (s["name"]+" "+s["cat"]).lower()]
    ctx.user_data["bsvcs"]=svcs; items=[(i,f"{s['name']} | ₦{boost_price(s['rate'],1000):,}/1k | Min {s['min']} Max {s['max']}") for i,s in enumerate(svcs)]
    kb,page,pages=page_kb(items,page,"bsvc:",6,[[B("Search 🔍",callback_data="search_bsvc")]])
    await qq.edit_message_text(f"🚀 {plat}\nSelect Service (Page {page+1}/{pages})",reply_markup=kb)

async def on_callback(update,ctx):
    qq=update.callback_query; u=qq.from_user; d=qq.data; ensure(u)
    try:
        await spam_check(ctx.bot,u); r=restricted(u)
        if r and not is_admin(u): await qq.answer(r,show_alert=True); return
        if d=="home": await qq.answer(); await start(update,ctx)
        elif d=="ignorealert": await qq.answer("Ignored")
        elif d.startswith("blockuser:") or d.startswith("restrict:"):
            if not is_super(u): await qq.answer("Only MAIN SUPA-ADMIN",show_alert=True); return
            p=d.split(":"); uid=int(p[1])
            if d.startswith("blockuser:"): q("UPDATE users SET blocked=TRUE WHERE user_id=%s",(uid,)); audit(u,f"Blocked user {uid}"); await qq.edit_message_text(f"🚫 User {uid} blocked.")
            else: q("UPDATE users SET restricted_until=%s WHERE user_id=%s",(int(time.time())+int(p[2]),uid)); audit(u,f"Restricted user {uid} for {p[2]}s"); await qq.edit_message_text(f"⏳ User {uid} restricted.")
            try: await ctx.bot.send_message(uid,restricted(type("X",(),{"id":uid,"username":None})()) or "You have been restricted.")
            except: pass
        elif d=="wallet":
            await qq.answer(); b,sp=bal(u.id); await qq.edit_message_text(f"Wallet 💰\n\nBalance: ₦{b:,}\nSpent: ₦{sp:,}",reply_markup=wallet_kb())
        elif d=="profile":
            await qq.answer(); b,sp=bal(u.id); await qq.edit_message_text(f"Profile 👤\n\nID: #{u.id}\n@{u.username or 'N/A'}\nBalance: ₦{b:,}\nSpent: ₦{sp:,}",reply_markup=back())
        elif d=="referral":
            await qq.answer(); me=(await ctx.bot.get_me()).username; await qq.edit_message_text(f"Referral 🎁 - Earn ₦50 per person:\n\nhttps://t.me/{me}?start=ref_{u.id}",reply_markup=back())
        elif d=="help":
            await qq.answer(); await qq.edit_message_text("Help 🛠️\n\n1. Add Funds (Paystack Transfer)\n2. Buy LOGS / NUMBERS / BOOST\n3. Instant delivery - LIVE STOCK",reply_markup=M([[B("Support 💬",callback_data="support")],[B("Back ⬅️",callback_data="home")]]))
        elif d=="support":
            await qq.answer(); ctx.user_data["awaiting"]="support"; await qq.edit_message_text("Send your support message or photo/screenshot 📸",reply_markup=back("help"))
        elif d=="add_funds":
            ctx.user_data["awaiting"]="add_funds"; await qq.answer(); await qq.edit_message_text(f"How much do you want to fund?\nExample: 1000\nMinimum: ₦{MIN_FUND}",reply_markup=back("wallet"))
        elif d.startswith("check_pay:"):
            await qq.answer(); ok=verify_pay(d.split(":")[1])
            await qq.edit_message_text("✅ Payment confirmed." if ok else "⏳ Payment not confirmed yet. If you don pay, wait small then verify again.",reply_markup=wallet_kb())
        elif d=="fund_history":
            await qq.answer(); rows=q("SELECT amount,type,note,created_at FROM transactions WHERE user_id=%s ORDER BY id DESC LIMIT 20",(u.id,))
            await qq.edit_message_text(("🧾 History\n\n"+"\n".join([f"{dt} | ₦{a:,} | {t} | {n}" for a,t,n,dt in rows]) or "No history.")[:4000],reply_markup=back("wallet"))
        elif d=="cat_logs":
            await qq.answer(); rows=q("SELECT DISTINCT category FROM log_products ORDER BY category"); ctx.user_data["logcats"]=[r[0] for r in rows]
            kb=[[B(c,callback_data=f"logcat:{i}")] for i,c in enumerate(ctx.user_data["logcats"])]+[[B("Search Logs 🔍",callback_data="search_logs")],[B("Back ⬅️",callback_data="home")]]
            await qq.edit_message_text("🪵 Select Log Category",reply_markup=M(kb))
        elif d=="search_logs":
            await qq.answer(); ctx.user_data["awaiting"]="search_logs"; await qq.edit_message_text("Type log name/category:",reply_markup=back("cat_logs"))
        elif d.startswith("logcat:"):
            await qq.answer(); cat=ctx.user_data["logcats"][int(d.split(":")[1])]; rows=q("SELECT id,title,price FROM log_products WHERE category=%s ORDER BY id DESC",(cat,)); kb=[]
            for pid,title,price in rows:
                c=q("SELECT COUNT(*) FROM log_stock WHERE product_id=%s AND status='available'",(pid,),1)[0]
                kb.append([B(f"{title} - ₦{price:,} ({c} left)",callback_data=f"logprod:{pid}")])
            kb.append([B("Back ⬅️",callback_data="cat_logs")]); await qq.edit_message_text(f"🪵 {cat}",reply_markup=M(kb))
        elif d.startswith("logprod:"):
            await qq.answer(); pid=int(d.split(":")[1]); r=q("SELECT category,title,price FROM log_products WHERE id=%s",(pid,),1)
            c=q("SELECT COUNT(*) FROM log_stock WHERE product_id=%s AND status='available'",(pid,),1)[0]
            await qq.edit_message_text(f"🪵 {r[1]}\nCategory: {r[0]}\nPrice: ₦{r[2]:,}\nStock: {c}\nBalance: ₦{bal(u.id)[0]:,}",reply_markup=M([[B(f"BUY LOG - ₦{r[2]:,}",callback_data=f"buylog:{pid}")],[B("Back ⬅️",callback_data="cat_logs")]]))
        elif d.startswith("buylog:"):
            await qq.answer(); pid=int(d.split(":")[1]); r=q("SELECT category,title,price FROM log_products WHERE id=%s",(pid,),1)
            s=q("SELECT id,profile_link,backend_details FROM log_stock WHERE product_id=%s AND status='available' ORDER BY id LIMIT 1",(pid,),1)
            if not s: await qq.edit_message_text("Out of stock.",reply_markup=back("cat_logs")); return
            if not debit(u.id,r[2],f"Log - {r[1]}"): await qq.edit_message_text("Insufficient balance.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")]])); return
            q("UPDATE log_stock SET status='sold',buyer_id=%s,sold_at=%s,price=%s WHERE id=%s",(u.id,now(),r[2],s[0]))
            await qq.edit_message_text(f"✅ Log Purchased\n\n{r[1]}\nPrice: ₦{r[2]:,}\n\nProfile Link:\n{s[1]}\n\nBackend Details:\n{s[2]}"[:4000],reply_markup=M([[B("My Logs 🪵",callback_data="my_logs")],[B("Home 🏠",callback_data="home")]]))
            await notify(ctx.bot,f"🪵 NEW LOG SALE\nBuyer: {u.id}\n{r[1]} - ₦{r[2]:,}")
            c=q("SELECT COUNT(*) FROM log_stock WHERE product_id=%s AND status='available'",(pid,),1)[0]
            if c<=2: await notify(ctx.bot,f"ℹ️ Notice: {r[1]} log stock is {c} left")
        elif d=="my_logs":
            await qq.answer(); rows=q("SELECT s.id,p.category,p.title,s.price,s.sold_at FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE s.buyer_id=%s ORDER BY s.id DESC LIMIT 15",(u.id,)); kb=[[B(f"{t} - ₦{(p or 0):,}",callback_data=f"mylog:{i}")] for i,c,t,p,dt in rows]+[[B("Back ⬅️",callback_data="wallet")]]
            await qq.edit_message_text("My Logs 🪵" if rows else "My Logs 🪵\n\nNo logs yet.",reply_markup=M(kb))
        elif d.startswith("mylog:"):
            await qq.answer(); r=q("SELECT s.id,p.category,p.title,p.description,s.price,s.profile_link,s.backend_details,s.sold_at FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE s.id=%s AND s.buyer_id=%s",(int(d.split(":")[1]),u.id),1)
            await qq.edit_message_text(f"🪵 Log Details\n\nOrder ID: #{r[0]}\nCategory: {r[1]}\nTitle: {r[2]}\nDescription: {r[3]}\nPrice: ₦{(r[4] or 0):,}\nDate: {r[7]}\nStatus: Completed\n\nProfile Link:\n{r[5]}\n\nBackend Details:\n{r[6]}"[:4000],reply_markup=M([[B("Back ⬅️",callback_data="my_logs")]]))
        elif d=="buy_numbers": await qq.answer(); ctx.user_data["csearch"]=""; await show_countries(qq,ctx)
        elif d=="search_country": await qq.answer(); ctx.user_data["awaiting"]="search_country"; await qq.edit_message_text("Type country name:",reply_markup=back("buy_numbers"))
        elif d=="search_product": await qq.answer(); ctx.user_data["awaiting"]="search_product"; await qq.edit_message_text("Type service name:",reply_markup=back("buy_numbers"))
        elif d.startswith("page:"):
            await qq.answer(); _,prefix,page=d.split(":"); page=int(page)
            if prefix=="country:": await show_countries(qq,ctx,page,ctx.user_data.get("csearch",""),ctx.user_data.get("admin_price",False))
            elif prefix=="product:": await show_products(qq,ctx,page,ctx.user_data.get("psearch",""))
            elif prefix=="bplat:": await show_boost_platforms(qq,ctx,page,ctx.user_data.get("bpsearch",""))
            elif prefix=="bsvc:": await show_boost_services(qq,ctx,page,ctx.user_data.get("bssearch",""))
        elif d.startswith("country:"):
            await qq.answer(); c,n=ctx.user_data["countries"][int(d.split(":")[1])]; ctx.user_data["country_code"]=c; ctx.user_data["country_name"]=n; ctx.user_data["psearch"]=""; await show_products(qq,ctx)
        elif d.startswith("product:"):
            await qq.answer(); code,name=ctx.user_data["products"][int(d.split(":")[1])]; ctx.user_data["product_code"]=code; ctx.user_data["product_name"]=name
            if ctx.user_data.get("admin_price"):
                if not is_super(u): await qq.edit_message_text("Only Super Admin can set prices."); return
                ctx.user_data["awaiting"]="manual_price"; await qq.edit_message_text(f"Set manual price for {ctx.user_data['country_name']} | {name}\nSend amount, or 0 to clear.",reply_markup=back("admin")); return
            p=sim_price(ctx.user_data["country_code"],code)
            if not p: await qq.edit_message_text("No numbers available.",reply_markup=back("buy_numbers")); return
            ctx.user_data["sim_operator"],ctx.user_data["sim_price"]=p
            await qq.edit_message_text(f"📞 {ctx.user_data['country_name']} - {name}\n\nPrice: ₦{p[1]:,}\nBalance: ₦{bal(u.id)[0]:,}",reply_markup=M([[B(f"BUY NUMBER - ₦{p[1]:,}",callback_data="buynumber")],[B("Back ⬅️",callback_data="buy_numbers")]]))
        elif d=="buynumber":
            await qq.answer(); price=ctx.user_data["sim_price"]; country=ctx.user_data["country_code"]; product=ctx.user_data["product_code"]
            if bal(u.id)[0]<price: await qq.edit_message_text("Insufficient balance.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")]])); return
            r=requests.get(f"{SIM_URL}/user/buy/activation/{country}/{ctx.user_data['sim_operator']}/{product}",headers=SIM_H,timeout=30)
            if r.status_code!=200: await qq.edit_message_text(f"Could not buy number. 5sim said: {r.text[:180]}"); return
            o=r.json(); debit(u.id,price,f"Number - {ctx.user_data['country_name']} {ctx.user_data['product_name']}"); title=f"{ctx.user_data['country_name']} - {ctx.user_data['product_name']}"
            exp=int(time.time())+900
            try: exp=int(datetime.fromisoformat(str(o.get("expires")).replace("Z","+00:00")).timestamp())
            except: pass
            oid=q("INSERT INTO number_orders(user_id,number_title,phone,price,status,external_id,created_at,country,service,expires_at,chat_id) VALUES(%s,%s,%s,%s,'active',%s,%s,%s,%s,%s,%s) RETURNING id",(u.id,title,o["phone"],price,str(o["id"]),now(),country,product,exp,qq.message.chat_id),1)[0]
            msg=await qq.edit_message_text(num_text(title,o["phone"],price,exp,0),parse_mode="Markdown",reply_markup=num_kb(oid,0))
            q("UPDATE number_orders SET msg_id=%s WHERE id=%s",(msg.message_id,oid))
            asyncio.create_task(poll_number(ctx.bot,oid)); await notify(ctx.bot,f"📞 NEW NUMBER SALE\nBuyer: {u.id}\n{title} - ₦{price:,}")
        elif d=="my_numbers":
            await qq.answer(); rows=q("SELECT id,number_title,phone,price,status,code,created_at,sms_count FROM number_orders WHERE user_id=%s ORDER BY id DESC LIMIT 15",(u.id,)); txt="My Numbers 📞\n\n"; kb=[]
            for oid,title,phone,price,st,code,dt,count in rows:
                txt+=f"#{oid} {title}\n{phone} | ₦{price:,} | {st.title()}\nCodes: {code or '-'}\n{dt}\n\n"
                if st=="active" and not count: kb.append([B(f"❌ Cancel {phone}",callback_data=f"cancelnum:{oid}")])
                if st=="active" and count: kb.append([B(f"✅ Finish {phone}",callback_data=f"finishnum:{oid}")])
            kb.append([B("Back ⬅️",callback_data="wallet")]); await qq.edit_message_text((txt if rows else txt+"No numbers yet.")[:4000],reply_markup=M(kb))
        elif d.startswith("finishnum:"):
            await qq.answer(); oid=int(d.split(":")[1]); r=q("SELECT phone,status,external_id,sms_count,code FROM number_orders WHERE id=%s AND user_id=%s",(oid,u.id),1)
            if not r or not r[3]: await qq.edit_message_text("You fit finish only after code don enter.",reply_markup=back("my_numbers")); return
            try: requests.get(f"{SIM_URL}/user/finish/{r[2]}",headers=SIM_H,timeout=20)
            except: pass
            q("UPDATE number_orders SET status='completed' WHERE id=%s",(oid,))
            await qq.edit_message_text(f"✅ Completed\n\nNumber: {r[0]}\nCodes: {r[4]}\nStatus: Completed",reply_markup=back("my_numbers"))
        elif d.startswith("cancelnum:"):
            await qq.answer(); oid=int(d.split(":")[1]); r=q("SELECT phone,price,status,external_id,code,sms_count FROM number_orders WHERE id=%s AND user_id=%s",(oid,u.id),1)
            if not r: await qq.edit_message_text("Order not found."); return
            phone,price,st,ext,code,count=r
            if count or code: await qq.edit_message_text(f"Code don enter, you no fit cancel again.\n\nNumber: {phone}\nCodes: {code}",reply_markup=num_kb(oid,count or 1)); return
            if st!="active": await qq.edit_message_text(f"This order is already {st}."); return
            data=requests.get(f"{SIM_URL}/user/check/{ext}",headers=SIM_H,timeout=20).json(); sms=data.get("sms") or []
            if sms:
                codes=[str(x.get("code") or x.get("text")) for x in sms]; q("UPDATE number_orders SET sms_count=%s,code=%s WHERE id=%s",(len(codes),", ".join(codes),oid))
                await qq.edit_message_text(f"Code don enter, cancel no possible again.\n\nNumber: {phone}\nCodes: {', '.join(codes)}",reply_markup=num_kb(oid,len(codes))); return
            try: requests.get(f"{SIM_URL}/user/cancel/{ext}",headers=SIM_H,timeout=20)
            except: pass
            credit(u.id,price,"Number refund - cancelled before code"); q("UPDATE number_orders SET status='cancelled' WHERE id=%s",(oid,))
            await qq.edit_message_text(f"❌ Cancelled. ₦{price:,} refunded. Balance: ₦{bal(u.id)[0]:,}",reply_markup=back("my_numbers"))
        elif d=="boost": await qq.answer(); ctx.user_data["bpsearch"]=""; await show_boost_platforms(qq,ctx)
        elif d=="search_bplat": ctx.user_data["awaiting"]="search_bplat"; await qq.answer(); await qq.edit_message_text("Type platform. Example: TikTok",reply_markup=back("boost"))
        elif d=="search_bsvc": ctx.user_data["awaiting"]="search_bsvc"; await qq.answer(); await qq.edit_message_text("Type service. Example: Followers",reply_markup=back("boost"))
        elif d.startswith("bplat:"):
            await qq.answer(); ctx.user_data["platform"]=ctx.user_data["platforms"][int(d.split(":")[1])]; ctx.user_data["bssearch"]=""; await show_boost_services(qq,ctx)
        elif d.startswith("bsvc:"):
            await qq.answer(); s=ctx.user_data["bsvcs"][int(d.split(":")[1])]; ctx.user_data["bsvc"]=s; ctx.user_data["awaiting"]="boost_qty"
            await qq.edit_message_text(f"🚀 {s['name']}\n\nPrice: ₦{boost_price(s['rate'],1000):,} per 1,000\nMinimum Quantity: {s['min']:,}\nMaximum Quantity: {s['max']:,}\n\nSend quantity:",reply_markup=back("boost"))
        elif d=="boost_confirm":
            await qq.answer(); s=ctx.user_data["bsvc"]; qty=ctx.user_data["bqty"]; link=ctx.user_data["blink"]; price=boost_price(s["rate"],qty)
            if bal(u.id)[0]<price: await qq.edit_message_text("Insufficient balance.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")]])); return
            res=globe("add",service=s["id"],link=link,quantity=qty)
            if "order" not in res: await qq.edit_message_text(f"Order failed: {str(res)[:200]}"); return
            debit(u.id,price,f"Boost - {s['name']}")
            oid=q("INSERT INTO boost_orders(user_id,title,link,price,qty,status,external_id,created_at,platform) VALUES(%s,%s,%s,%s,%s,'processing',%s,%s,%s) RETURNING id",(u.id,s["name"],link,price,qty,str(res["order"]),now(),ctx.user_data["platform"]),1)[0]
            await qq.edit_message_text(f"🧾 Boost Order Receipt\n\nOrder ID: {res['order']}\nPlatform: {ctx.user_data['platform']}\nService: {s['name']}\nLink: {link}\nQuantity: {qty:,}\nPrice: ₦{price:,}\nStatus: Processing\nNew Balance: ₦{bal(u.id)[0]:,}",reply_markup=M([[B("My Boost 🚀",callback_data="my_boosts")],[B("Home 🏠",callback_data="home")]]))
            asyncio.create_task(poll_boost(ctx.bot,oid)); await notify(ctx.bot,f"🚀 NEW BOOST SALE\nBuyer: {u.id}\n{s['name']} x{qty} - ₦{price:,}")
        elif d=="my_boosts":
            await qq.answer(); rows=q("SELECT external_id,title,link,price,qty,status FROM boost_orders WHERE user_id=%s ORDER BY id DESC LIMIT 15",(u.id,))
            txt="My Boost 🚀\n\n"+"\n\n".join([f"#{e} {t}\n{l}\nQty {qty:,} | ₦{p:,} | {s.title()}" for e,t,l,p,qty,s in rows])
            await qq.edit_message_text((txt if rows else txt+"No boosts yet.")[:4000],reply_markup=back("wallet"))
        elif d=="admin":
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); kb=[[B("Add Log 🪵",callback_data="admin_add_log")],[B("View Logs 📦",callback_data="admin_view_logs")],[B("All Orders 📊",callback_data="admin_overview")],[B("View All Users 👥",callback_data="view_users")],[B("Manage Users 👥",callback_data="manage_users")]]
            if is_super(u): kb+=[[B("Set Number Price Manual 💲",callback_data="admin_num_price")],[B("Set Price - Auto Rates 💲",callback_data="admin_pricing")],[B("Broadcast 📣",callback_data="broadcast")],[B("Audit History 🧾",callback_data="audit")],[B("Manage Admins ⚙️",callback_data="manage_admins")]]
            kb.append([B("Back ⬅️",callback_data="home")]); await qq.edit_message_text("Admin Panel ⚙️",reply_markup=M(kb))
        elif d=="broadcast":
            if not is_super(u): await qq.answer("Only MAIN SUPA-ADMIN",show_alert=True); return
            await qq.answer(); ctx.user_data["awaiting"]="broadcast"; await qq.edit_message_text("Send broadcast message:",reply_markup=back("admin"))
        elif d=="audit":
            if not is_super(u): await qq.answer("Only MAIN SUPA-ADMIN",show_alert=True); return
            await qq.answer(); rows=q("SELECT actor,action,created_at FROM audit ORDER BY id DESC LIMIT 30")
            await qq.edit_message_text(("🧾 Audit History\n\n"+"\n".join([f"{dt} | @{a} | {x}" for a,x,dt in rows]) or "No audit yet.")[:4000],reply_markup=back("admin"))
        elif d=="admin_add_log":
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            ctx.user_data["awaiting"]="add_log"; await qq.answer(); await qq.edit_message_text("Send like this:\n\nCategory: Facebook\nTitle: Facebook with page\nPrice: 5000\nPreview: www.facebook.com/user | mail: a@gmail.com Password: 1234\nPreview: www.facebook.com/user2 | mail: b@gmail.com Password: 5678",reply_markup=back("admin"))
        elif d=="admin_view_logs":
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); rows=q("SELECT id,category,title,price FROM log_products ORDER BY id DESC")
            txt="Logs Stock 📦\n\n"+"\n".join([f"[{c}] {t} - ₦{p:,} | {q('SELECT COUNT(*) FROM log_stock WHERE product_id=%s AND status=%s',(i,'available'),1)[0]} left" for i,c,t,p in rows] or ["No logs yet."])
            await qq.edit_message_text(txt[:4000],reply_markup=back("admin"))
        elif d=="admin_overview":
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); tu=q("SELECT COUNT(*) FROM users",(),1)[0]; tb=q("SELECT COALESCE(SUM(balance),0) FROM users",(),1)[0]; ts=q("SELECT COALESCE(SUM(spent),0) FROM users",(),1)[0]
            lg=q("SELECT COUNT(*) FROM log_stock WHERE status='sold'",(),1)[0]; nm=q("SELECT COUNT(*) FROM number_orders",(),1)[0]; bs=q("SELECT COUNT(*) FROM boost_orders",(),1)[0]
            await qq.edit_message_text(f"📊 OVERVIEW\n\nUsers: {tu}\nWallet Balance: ₦{tb:,}\nSpent: ₦{ts:,}\nLogs Sold: {lg}\nNumbers: {nm}\nBoosts: {bs}",reply_markup=M([[B("All Numbers 📞",callback_data="overview_numbers")],[B("All Boosts 🚀",callback_data="overview_boosts")],[B("Back ⬅️",callback_data="admin")]]))
        elif d in ("overview_numbers","overview_boosts"):
            await qq.answer()
            if d=="overview_numbers":
                rows=q("SELECT user_id,number_title,phone,price,status,created_at FROM number_orders ORDER BY id DESC LIMIT 15"); txt="📞 Numbers\n\n"+"\n".join([f"{a} | {b} | {c} | ₦{p:,} | {s} | {dt}" for a,b,c,p,s,dt in rows])
            else:
                rows=q("SELECT user_id,title,link,price,qty,status FROM boost_orders ORDER BY id DESC LIMIT 15"); txt="🚀 Boosts\n\n"+"\n".join([f"{a} | {b} | Qty {qty} | ₦{p:,} | {s}\n{l}" for a,b,l,p,qty,s in rows])
            await qq.edit_message_text((txt or "No orders.")[:4000],reply_markup=back("admin"))
        elif d=="view_users":
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); total=q("SELECT COUNT(*) FROM users",(),1)[0]; rows=q("SELECT user_id,username,balance,spent FROM users ORDER BY balance DESC LIMIT 20")
            await qq.edit_message_text(f"All Users ({total})\n\n"+"\n".join([f"ID: {a} @{b or '-'} | Bal: ₦{c:,} | Spent: ₦{e:,}" for a,b,c,e in rows]),reply_markup=back("admin"))
        elif d=="manage_users":
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); kb=[[B("View All Users 👥",callback_data="view_users")],[B("Check Balance 🔍",callback_data="check_balance")]]
            if is_super(u): kb+=[[B("Add Balance ➕",callback_data="add_balance")],[B("Subtract Balance ➖",callback_data="remove_balance")],[B("Edit Balance ✏️",callback_data="edit_balance")],[B("Bulk Balance 💰",callback_data="bulk_balance")],[B("Unblock User 🔓",callback_data="unblock_user")]]
            kb.append([B("Back ⬅️",callback_data="admin")]); await qq.edit_message_text("Manage Users 👥",reply_markup=M(kb))
        elif d in ("add_balance","remove_balance","edit_balance","check_balance","bulk_balance","unblock_user"):
            if d!="check_balance" and not is_super(u): await qq.answer("Only Super Admin",show_alert=True); return
            ctx.user_data["awaiting"]=d; await qq.answer(); await qq.edit_message_text("Send one per line:\n123456 1000" if d=="bulk_balance" else ("Send user ID:" if d in ("check_balance","unblock_user") else "Send: user_id amount"),reply_markup=back("admin"))
        elif d=="admin_pricing":
            if not is_super(u): await qq.answer("Only Super Admin",show_alert=True); return
            await qq.answer(); kb=[[B(f"Numbers Rate: {setting('FIVESIM_RATE'):g}",callback_data="set:FIVESIM_RATE")],[B(f"Numbers Profit: ₦{setting('FIVESIM_PROFIT'):,.0f}",callback_data="set:FIVESIM_PROFIT")],[B(f"Boost Rate: {setting('GLOBERBOOST_RATE'):g}",callback_data="set:GLOBERBOOST_RATE")],[B(f"Boost Profit: ₦{setting('GLOBERBOOST_PROFIT'):,.0f}",callback_data="set:GLOBERBOOST_PROFIT")],[B("Back ⬅️",callback_data="admin")]]
            await qq.edit_message_text("Set Price 💲 - Auto Rates",reply_markup=M(kb))
        elif d.startswith("set:"):
            if not is_super(u): await qq.answer("Only Super Admin",show_alert=True); return
            ctx.user_data["awaiting"]=d; await qq.answer(); await qq.edit_message_text(f"Send new value for {d[4:]}:",reply_markup=back("admin"))
        elif d=="admin_num_price":
            if not is_super(u): await qq.answer("Only Super Admin",show_alert=True); return
            await qq.answer(); await qq.edit_message_text("Manual Number Price 💲",reply_markup=M([[B("Set One",callback_data="admin_num_one")],[B("Bulk Manual Price 📝",callback_data="admin_num_bulk")],[B("View Manual Prices",callback_data="admin_num_view")],[B("Back ⬅️",callback_data="admin")]]))
        elif d=="admin_num_one": await qq.answer(); ctx.user_data["csearch"]=""; await show_countries(qq,ctx,0,"",True)
        elif d=="admin_num_bulk":
            ctx.user_data["awaiting"]="admin_num_bulk"; await qq.answer(); await qq.edit_message_text("Send one per line:\nUSA | WhatsApp | 3500\nUK | Telegram | 1900\nType 0 to clear.",reply_markup=back("admin"))
        elif d=="admin_num_view":
            await qq.answer(); rows=q("SELECT country_name,product_name,price FROM number_prices ORDER BY country_name")
            await qq.edit_message_text("Manual Prices\n\n"+"\n".join([f"{a} | {b} | ₦{c:,}" for a,b,c in rows] or ["None"]),reply_markup=back("admin"))
        elif d=="manage_admins":
            if not is_super(u): await qq.answer("Only Super Admin",show_alert=True); return
            await qq.answer(); rows=q("SELECT username FROM admins")
            await qq.edit_message_text(f"Manage Admins ⚙️\n\nSuper: @{SUPER}\n\nOthers:\n"+"\n".join(["@"+r[0] for r in rows] or ["None"]),reply_markup=M([[B("Add Admin ➕",callback_data="add_admin")],[B("Remove Admin ➖",callback_data="remove_admin")],[B("Back ⬅️",callback_data="admin")]]))
        elif d in ("add_admin","remove_admin"):
            if not is_super(u): await qq.answer("Only Super Admin",show_alert=True); return
            ctx.user_data["awaiting"]=d; await qq.answer(); await qq.edit_message_text("Send username without @:",reply_markup=back("admin"))
    except Exception as e:
        print("CALLBACK ERROR",d,repr(e),flush=True)
        try: await qq.message.reply_text(f"❌ Error: {e}")
        except: pass

async def on_photo(update,ctx):
    u=update.effective_user; msg=update.message; ensure(u); await spam_check(ctx.bot,u)
    if restricted(u) and not is_admin(u): await msg.reply_text(restricted(u)); return
    if ctx.user_data.get("awaiting")=="support":
        ctx.user_data["awaiting"]=None; cap=msg.caption or ""
        if any(x in cap.lower() for x in BAD): await detect(ctx.bot,u,"harass","Insult/harassment in support photo caption")
        for (uid,) in q("SELECT user_id FROM users WHERE lower(username)=%s OR lower(username) IN (SELECT lower(username) FROM admins)",(SUPER,)):
            try: await ctx.bot.send_photo(uid,msg.photo[-1].file_id,caption=f"💬 Support Photo\n@{u.username or 'N/A'} | ID: {u.id}\n{cap}\n\nReply: /reply {u.id} your message")
            except: pass
        await msg.reply_text("✅ Support photo sent.")
async def reply_cmd(update,ctx):
    u=update.effective_user
    if not is_admin(u): return
    try:
        uid=int(ctx.args[0]); txt=" ".join(ctx.args[1:]); await ctx.bot.send_message(uid,f"💬 Support Reply:\n\n{txt}"); await update.message.reply_text("✅ Sent.")
    except Exception as e: await update.message.reply_text(f"Use: /reply user_id message\n{e}")

async def on_text(update,ctx):
    u=update.effective_user; msg=update.message; t=msg.text.strip(); ensure(u); state=ctx.user_data.get("awaiting")
    try:
        await spam_check(ctx.bot,u)
        if restricted(u) and not is_admin(u): await msg.reply_text(restricted(u)); return
        if state=="support":
            ctx.user_data["awaiting"]=None
            if any(x in t.lower() for x in BAD): await detect(ctx.bot,u,"harass","Insult/harassment in support message")
            await notify(ctx.bot,f"💬 Support\n@{u.username or 'N/A'} | ID: {u.id}\n\n{t}\n\nReply: /reply {u.id} your message")
            await msg.reply_text("✅ Support message sent.")
        elif state=="broadcast" and is_super(u):
            ctx.user_data["awaiting"]=None; sent=0
            for (uid,) in q("SELECT user_id FROM users WHERE COALESCE(blocked,FALSE)=FALSE"):
                try: await ctx.bot.send_message(uid,t); sent+=1
                except: pass
                await asyncio.sleep(0.05)
            audit(u,f"Broadcast sent to {sent} users"); await msg.reply_text(f"✅ Broadcast sent to {sent} users.")
        elif state=="add_funds":
            if not t.isdigit() or int(t)<MIN_FUND: await msg.reply_text(f"Please send a valid amount. Minimum is ₦{MIN_FUND}."); return
            amt=int(t); ctx.user_data["awaiting"]=None; ref=f"dleo_{u.id}_{uuid.uuid4().hex[:8]}"
            q("INSERT INTO payments(ref,user_id,amount) VALUES(%s,%s,%s)",(ref,u.id,amt))
            r=requests.post("https://api.paystack.co/charge",headers={"Authorization":f"Bearer {PAYSTACK}"},json={"email":f"user{u.id}@dleoplug.com","amount":amt*100,"reference":ref,"bank_transfer":{"account_expires_at":None}},timeout=25)
            d=r.json(); data=d.get("data",{}) if isinstance(d,dict) else {}; acct=data.get("account_number"); bank=data.get("bank",{}); bank_name=bank.get("name") if isinstance(bank,dict) else bank
            if acct:
                await msg.reply_text(f"🏦 Transfer ₦{amt:,} to:\n\nBank: {bank_name}\nAccount Number: `{acct}`\nAccount Name: {data.get('account_name','')}\nAmount: ₦{amt:,}\n\nSend the exact amount. After payment, tap Verify Payment.",parse_mode="Markdown",reply_markup=M([[B("✅ I Have Paid - Verify Payment",callback_data=f"check_pay:{ref}")],[B("Wallet 💰",callback_data="wallet")]]))
            else:
                base=os.getenv("RENDER_EXTERNAL_URL","").rstrip("/"); payload={"email":f"user{u.id}@dleoplug.com","amount":amt*100,"reference":ref}
                if base: payload["callback_url"]=base+"/paystack/callback"
                r2=requests.post("https://api.paystack.co/transaction/initialize",headers={"Authorization":f"Bearer {PAYSTACK}"},json=payload,timeout=20); d2=r2.json()
                if d2.get("status"): await msg.reply_text(f"Transfer account could not be created: {d.get('message','unknown error')}\n\nUse payment link below instead.",reply_markup=M([[B("💳 Pay Now",url=d2["data"]["authorization_url"])],[B("✅ I Have Paid - Verify Payment",callback_data=f"check_pay:{ref}")]]))
                else: await msg.reply_text(f"❌ Could not create payment: {d.get('message') or d2.get('message')}")
        elif state=="search_logs":
            ctx.user_data["awaiting"]=None; rows=q("SELECT id,title,price FROM log_products WHERE lower(title) LIKE %s OR lower(category) LIKE %s ORDER BY id DESC",(f"%{t.lower()}%",f"%{t.lower()}%")); kb=[]
            for pid,title,price in rows: kb.append([B(f"{title} - ₦{price:,}",callback_data=f"logprod:{pid}")])
            kb.append([B("Back ⬅️",callback_data="cat_logs")]); await msg.reply_text("Search Results 🔍" if rows else "No log found.",reply_markup=M(kb))
        elif state=="search_country":
            ctx.user_data["awaiting"]=None; ctx.user_data["csearch"]=t
            class Q:
                async def edit_message_text(self,text,reply_markup=None): await msg.reply_text(text,reply_markup=reply_markup)
            await show_countries(Q(),ctx,0,t,ctx.user_data.get("admin_price",False))
        elif state=="search_product":
            ctx.user_data["awaiting"]=None; ctx.user_data["psearch"]=t
            class Q:
                async def edit_message_text(self,text,reply_markup=None): await msg.reply_text(text,reply_markup=reply_markup)
            await show_products(Q(),ctx,0,t)
        elif state=="search_bplat":
            ctx.user_data["awaiting"]=None; ctx.user_data["bpsearch"]=t
            class Q:
                async def edit_message_text(self,text,reply_markup=None): await msg.reply_text(text,reply_markup=reply_markup)
            await show_boost_platforms(Q(),ctx,0,t)
        elif state=="search_bsvc":
            ctx.user_data["awaiting"]=None; ctx.user_data["bssearch"]=t
            class Q:
                async def edit_message_text(self,text,reply_markup=None): await msg.reply_text(text,reply_markup=reply_markup)
            await show_boost_services(Q(),ctx,0,t)
        elif state=="boost_qty":
            s=ctx.user_data["bsvc"]; qty=int(t)
            if qty<s["min"] or qty>s["max"]: await msg.reply_text(f"Quantity must be {s['min']:,} - {s['max']:,}"); return
            ctx.user_data["bqty"]=qty; ctx.user_data["awaiting"]="boost_link"; await msg.reply_text("Send link/username:")
        elif state=="boost_link":
            ctx.user_data["blink"]=t; ctx.user_data["awaiting"]=None; s=ctx.user_data["bsvc"]; qty=ctx.user_data["bqty"]; price=boost_price(s["rate"],qty)
            await msg.reply_text(f"🚀 Confirm Boost\n\n{s['name']}\nLink: {t}\nQuantity: {qty:,}\nPrice: ₦{price:,}\nBalance: ₦{bal(u.id)[0]:,}",reply_markup=M([[B("✅ Confirm",callback_data="boost_confirm")],[B("Back ⬅️",callback_data="boost")]]))
        elif state=="add_log" and is_admin(u):
            ctx.user_data["awaiting"]=None; cat=title=""; price=0; previews=[]
            for line in t.splitlines():
                if line.lower().startswith("category:"): cat=line.split(":",1)[1].strip()
                elif line.lower().startswith("title:"): title=line.split(":",1)[1].strip()
                elif line.lower().startswith("price:"): price=int(re.sub(r"\D","",line))
                elif line.lower().startswith("preview:"): previews.append(line.split(":",1)[1].strip())
            r=q("SELECT id FROM log_products WHERE category=%s AND title=%s",(cat,title),1)
            if r: pid=r[0]; q("UPDATE log_products SET price=%s WHERE id=%s",(price,pid))
            else: pid=q("INSERT INTO log_products(category,title,description,price) VALUES(%s,%s,%s,%s) RETURNING id",(cat,title,f"{title} - {cat}",price),1)[0]
            for pv in previews:
                profile,backend=[x.strip() for x in pv.split("|",1)] if "|" in pv else (pv,pv); q("INSERT INTO log_stock(product_id,profile_link,backend_details) VALUES(%s,%s,%s)",(pid,profile,backend))
            cnt=q("SELECT COUNT(*) FROM log_stock WHERE product_id=%s AND status='available'",(pid,),1)[0]; audit(u,f"Added {len(previews)} logs: {title}")
            await msg.reply_text(f"✅ Log Added!\n\nCategory: {cat}\nTitle: {title}\nPrice: ₦{price:,}\nAdded: {len(previews)}\nTotal Left: {cnt}",reply_markup=M([[B("View Logs 📦",callback_data="admin_view_logs")],[B("Add Another 🪵",callback_data="admin_add_log")]]))
        elif state in ("add_balance","remove_balance","edit_balance") and is_super(u):
            uid,amt=map(int,t.split()); ctx.user_data["awaiting"]=None
            if state=="add_balance": credit(uid,amt,"Admin credit")
            elif state=="remove_balance": q("UPDATE users SET balance=GREATEST(balance-%s,0) WHERE user_id=%s",(amt,uid)); tx(uid,-amt,"admin","Admin deduction")
            else: old=bal(uid)[0]; q("UPDATE users SET balance=%s WHERE user_id=%s",(amt,uid)); tx(uid,amt-old,"admin","Admin balance edit")
            audit(u,f"{state} user {uid} amount {amt}"); await msg.reply_text(f"✅ Done. User {uid} balance: ₦{bal(uid)[0]:,}")
            try: await ctx.bot.send_message(uid,f"Your wallet balance is now ₦{bal(uid)[0]:,}.")
            except: pass
        elif state=="bulk_balance" and is_super(u):
            ctx.user_data["awaiting"]=None; done=0
            for line in t.splitlines():
                p=line.replace(":"," ").split()
                if len(p)==2 and p[0].isdigit() and p[1].isdigit(): credit(int(p[0]),int(p[1]),"Bulk balance"); done+=1
            audit(u,f"Bulk balance for {done} users"); await msg.reply_text(f"✅ Bulk balance done for {done} users.")
        elif state=="unblock_user" and is_super(u):
            ctx.user_data["awaiting"]=None; uid=int(t); q("UPDATE users SET blocked=FALSE,restricted_until=0 WHERE user_id=%s",(uid,)); audit(u,f"Unblocked user {uid}"); await msg.reply_text(f"✅ User {uid} unblocked.")
        elif state=="check_balance" and is_admin(u):
            ctx.user_data["awaiting"]=None; uid=int(t); b,sp=bal(uid); await msg.reply_text(f"User {uid}\nBalance: ₦{b:,}\nSpent: ₦{sp:,}")
        elif state and state.startswith("set:") and is_super(u):
            q("INSERT INTO settings(key,value) VALUES(%s,%s) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value",(state[4:],t)); ctx.user_data["awaiting"]=None; audit(u,f"Set {state[4:]} to {t}"); await msg.reply_text(f"✅ {state[4:]} set to {t}",reply_markup=back("admin"))
        elif state=="manual_price" and is_super(u):
            ctx.user_data["awaiting"]=None; price=int(t)
            if price==0: q("DELETE FROM number_prices WHERE country_code=%s AND product_code=%s",(ctx.user_data["country_code"],ctx.user_data["product_code"]))
            else: q("INSERT INTO number_prices VALUES(%s,%s,%s,%s,%s) ON CONFLICT(country_code,product_code) DO UPDATE SET price=EXCLUDED.price",(ctx.user_data["country_code"],ctx.user_data["product_code"],ctx.user_data["country_name"],ctx.user_data["product_name"],price))
            audit(u,f"Manual number price {ctx.user_data['country_name']} {ctx.user_data['product_name']} = {price}"); await msg.reply_text("✅ Manual price updated.",reply_markup=back("admin"))
        elif state=="admin_num_bulk" and is_super(u):
            ctx.user_data["awaiting"]=None; done=0
            for line in t.splitlines():
                p=[x.strip() for x in line.split("|")]
                if len(p)!=3: continue
                cm=[x for x in sim_countries() if p[0].lower() in x[1].lower() or p[0].lower()==x[0].lower()]
                if not cm: continue
                pm=[x for x in sim_products(cm[0][0]) if p[1].lower() in x[1].lower()]
                if not pm: continue
                if int(p[2])==0: q("DELETE FROM number_prices WHERE country_code=%s AND product_code=%s",(cm[0][0],pm[0][0]))
                else: q("INSERT INTO number_prices VALUES(%s,%s,%s,%s,%s) ON CONFLICT(country_code,product_code) DO UPDATE SET price=EXCLUDED.price",(cm[0][0],pm[0][0],cm[0][1],pm[0][1],int(p[2])))
                done+=1
            audit(u,f"Bulk manual prices updated {done}"); await msg.reply_text(f"✅ Updated {done} manual prices.",reply_markup=back("admin"))
        elif state in ("add_admin","remove_admin") and is_super(u):
            ctx.user_data["awaiting"]=None; name=t.replace("@","").lower()
            if state=="add_admin": q("INSERT INTO admins(username,added_by) VALUES(%s,%s) ON CONFLICT DO NOTHING",(name,u.username))
            else: q("DELETE FROM admins WHERE lower(username)=%s",(name,))
            audit(u,f"{state} @{name}"); await msg.reply_text("✅ Done.",reply_markup=back("admin"))
        else: ctx.user_data["awaiting"]=None; await start(update,ctx)
    except Exception as e:
        print("TEXT ERROR",state,repr(e),flush=True); await msg.reply_text(f"❌ Error: {e}\nPlease check the format and try again.")

def main():
    init(); threading.Thread(target=run_web,daemon=True).start(); print("Bot starting...",flush=True)
    app=Application.builder().token(TOKEN).post_init(recover).build()
    app.add_handler(CommandHandler("start",start)); app.add_handler(CommandHandler("reply",reply_cmd)); app.add_handler(CallbackQueryHandler(on_callback)); app.add_handler(MessageHandler(filters.PHOTO,on_photo)); app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,on_text)); app.run_polling()
if __name__=="__main__": main()
