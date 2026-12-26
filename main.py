import os,re,math,uuid,time,asyncio,threading,requests,psycopg,hmac,hashlib
from datetime import datetime,timezone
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
POP_COUNTRIES=["usa","uk","england","canada","australia","germany","france","netherlands","spain","italy","india","nigeria","south africa","brazil","indonesia","philippines","vietnam","russia","ukraine","poland","turkey","mexico","argentina","colombia","kenya","ghana","pakistan","bangladesh","malaysia","singapore","japan","south korea","china","sweden","norway","denmark","finland","ireland","portugal","belgium","switzerland","austria","new zealand","uae","saudi arabia","egypt","morocco","algeria","cameroon","ivory coast","senegal"]
POP_PRODUCTS=["whatsapp","telegram","facebook","instagram","google","gmail","youtube","tiktok","twitter","discord","snapchat","microsoft","apple","amazon","netflix","paypal","coinbase","binance","uber","airbnb","linkedin","spotify","twitch","reddit","pinterest","signal","viber","wechat","line","kakaotalk","yahoo","outlook","steam","epicgames","roblox","tinder","bumble","hinge","cashapp","venmo","zelle","chime"]
POP_PLATFORMS=["Instagram","TikTok","Facebook","YouTube","Twitter","Telegram","WhatsApp","Spotify","Snapchat","Discord"]
COUNTRY_NAMES={"england":"UK","usa":"USA"}

def q(sql,a=(),one=False):
    with psycopg.connect(DB_URL,autocommit=True,connect_timeout=10) as c:
        with c.cursor() as cur:
            cur.execute(sql,a)
            if cur.description:
                r=cur.fetchall(); return r[0] if one and r else (None if one else r)
def init():
    for s in [
    "CREATE TABLE IF NOT EXISTS users(user_id BIGINT PRIMARY KEY,username TEXT,balance BIGINT DEFAULT 0,spent BIGINT DEFAULT 0,ref_by BIGINT)",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS username TEXT",
    "CREATE TABLE IF NOT EXISTS admins(username TEXT PRIMARY KEY,added_by TEXT)",
    "CREATE TABLE IF NOT EXISTS log_products(id SERIAL PRIMARY KEY,category TEXT,title TEXT,description TEXT,price BIGINT,paused BOOLEAN DEFAULT FALSE)",
    "ALTER TABLE log_products ADD COLUMN IF NOT EXISTS paused BOOLEAN DEFAULT FALSE",
    "CREATE TABLE IF NOT EXISTS log_stock(id SERIAL PRIMARY KEY,product_id INT,profile_link TEXT,backend_details TEXT,status TEXT DEFAULT 'available',buyer_id BIGINT,sold_at TEXT,price BIGINT DEFAULT 0)",
    "ALTER TABLE log_stock ADD COLUMN IF NOT EXISTS price BIGINT DEFAULT 0",
    "CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT)",
    "CREATE TABLE IF NOT EXISTS payments(ref TEXT PRIMARY KEY,user_id BIGINT,amount BIGINT,status TEXT DEFAULT 'pending')",
    "CREATE TABLE IF NOT EXISTS transactions(id SERIAL PRIMARY KEY,user_id BIGINT,amount BIGINT,type TEXT,note TEXT,created_at TEXT)",
    "CREATE TABLE IF NOT EXISTS number_orders(id SERIAL PRIMARY KEY,user_id BIGINT,number_title TEXT,phone TEXT,price BIGINT,status TEXT DEFAULT 'active',expires_at BIGINT,external_id TEXT,created_at TEXT,code TEXT,country TEXT,service TEXT)",
    "ALTER TABLE number_orders ADD COLUMN IF NOT EXISTS code TEXT",
    "ALTER TABLE number_orders ADD COLUMN IF NOT EXISTS country TEXT",
    "ALTER TABLE number_orders ADD COLUMN IF NOT EXISTS service TEXT",
    "CREATE TABLE IF NOT EXISTS boost_orders(id SERIAL PRIMARY KEY,user_id BIGINT,title TEXT,link TEXT,price BIGINT,qty BIGINT,status TEXT DEFAULT 'processing',external_id TEXT,created_at TEXT,platform TEXT,remains BIGINT,refunded BOOLEAN DEFAULT FALSE)",
    "ALTER TABLE boost_orders ADD COLUMN IF NOT EXISTS platform TEXT",
    "ALTER TABLE boost_orders ADD COLUMN IF NOT EXISTS remains BIGINT",
    "ALTER TABLE boost_orders ADD COLUMN IF NOT EXISTS refunded BOOLEAN DEFAULT FALSE",
    "CREATE TABLE IF NOT EXISTS support_active(user_id BIGINT PRIMARY KEY,order_ref TEXT)",
    "ALTER TABLE support_active ADD COLUMN IF NOT EXISTS order_ref TEXT",
    "CREATE TABLE IF NOT EXISTS support_map(admin_msg_id BIGINT PRIMARY KEY,user_id BIGINT)",
    "ALTER TABLE support_map ADD COLUMN IF NOT EXISTS user_id BIGINT",
    "CREATE TABLE IF NOT EXISTS number_prices(country_code TEXT,product_code TEXT,country_name TEXT,product_name TEXT,price BIGINT,PRIMARY KEY(country_code,product_code))"]:
        q(s)
def now(): return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
def ensure(u,ref=None): q("INSERT INTO users(user_id,username,ref_by) VALUES(%s,%s,%s) ON CONFLICT(user_id) DO UPDATE SET username=EXCLUDED.username",(u.id,u.username,ref))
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
        try: return float(str(r[0]).replace(",",""))
        except: pass
    v=env(k)
    if v:
        try: return float(v.replace(",",""))
        except: pass
    return {"FIVESIM_RATE":1600,"FIVESIM_PROFIT":1000,"GLOBERBOOST_RATE":1500,"GLOBERBOOST_PROFIT":1000}.get(k,0)
def is_super(u): return bool(u and u.username and u.username.lower()==SUPER)
def is_admin(u): return is_super(u) or bool(u and u.username and q("SELECT 1 FROM admins WHERE lower(username)=%s",(u.username.lower(),),1))
def back(cb="home"): return M([[B("Back ⬅️",callback_data=cb)]])
def home_btn(): return M([[B("Home 🏠",callback_data="home")]])
def cat_paused(cat):
    r=q("SELECT BOOL_AND(COALESCE(paused,FALSE)) FROM log_products WHERE category=%s",(cat,),1); return bool(r and r[0])
async def notify(ctx,text):
    for (uid,) in q("SELECT user_id FROM users WHERE lower(username)=%s OR lower(username) IN (SELECT lower(username) FROM admins)",(SUPER,)):
        try: await ctx.bot.send_message(uid,text,reply_markup=M([[B("Admin Panel ⚙️",callback_data="admin")],[B("Home 🏠",callback_data="home")]]))
        except: pass
def verify_pay(ref):
    try:
        r=requests.get(f"https://api.paystack.co/transaction/verify/{ref}",headers={"Authorization":f"Bearer {PAYSTACK}"},timeout=15)
        d=r.json(); print("PAYSTACK",ref,r.status_code,r.text[:200],flush=True)
        if d.get("status") and d["data"]["status"]=="success":
            row=q("SELECT user_id,amount,status FROM payments WHERE ref=%s",(ref,),1)
            if row and row[2]=="pending":
                amt=d["data"]["amount"]//100
                q("UPDATE payments SET status='success',amount=%s WHERE ref=%s",(amt,ref)); credit(row[0],amt,"Funding via Paystack Transfer")
                requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",json={"chat_id":row[0],"text":f"✅ Payment confirmed. ₦{amt:,} added. Balance: ₦{bal(row[0])[0]:,}","reply_markup":{"inline_keyboard":[[{"text":"Wallet 💰","callback_data":"wallet"}],[{"text":"Home 🏠","callback_data":"home"}]]}},timeout=15)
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
    print("PAYSTACK WEBHOOK",ev.get("event"),data.get("reference"),flush=True)
    if ev.get("event")=="charge.success" and data.get("reference"): verify_pay(data["reference"])
    if ev.get("event")=="bank.transfer.rejected" and data.get("reference"):
        row=q("SELECT user_id FROM payments WHERE ref=%s",(data["reference"],),1)
        if row: requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",json={"chat_id":row[0],"text":"❌ Transfer rejected. Please send the exact amount to a new account number. Paystack will refund the wrong amount.","reply_markup":{"inline_keyboard":[[{"text":"Add Funds 💰","callback_data":"add_funds"}],[{"text":"Wallet 💰","callback_data":"wallet"}]]}},timeout=15)
    return "ok",200
def run_web(): web.run(host="0.0.0.0",port=int(os.getenv("PORT","10000")))
def cached(key,fn,ttl=120):
    if key in CACHE and time.time()-CACHE[key][0]<ttl: return CACHE[key][1]
    v=fn(); CACHE[key]=(time.time(),v); return v
def pop_sort(items,pop):
    def rank(x):
        code,name=x[0].lower(),x[1].lower()
        for i,p in enumerate(pop):
            if p==code or p in name: return i
        return 999
    return sorted(items,key=lambda x:(rank(x),x[1]))
def sim_countries():
    def f():
        d=requests.get(f"{SIM_URL}/guest/countries",timeout=15).json(); out=[]
        for k,v in d.items(): out.append((k,COUNTRY_NAMES.get(k.lower(),v.get("text_en",k.title()))))
        return pop_sort(out,POP_COUNTRIES)
    return cached("countries",f,3600)
def sim_products(country):
    return cached("prod_"+country,lambda: pop_sort([(k,k.title()) for k in requests.get(f"{SIM_URL}/guest/products/{country}/any",timeout=15).json().keys()],POP_PRODUCTS),600)
def sim_servers(country,product):
    manual=q("SELECT price FROM number_prices WHERE country_code=%s AND product_code=%s",(country,product),1)
    r=requests.get(f"{SIM_URL}/guest/prices",params={"country":country,"product":product},timeout=15)
    print("5SIM PRICE",country,product,r.status_code,r.text[:250],flush=True)
    data=r.json()[country][product]; ops=sorted([(float(v["cost"]),k) for k,v in data.items() if v.get("count",0)>0])
    uniq=[]; seen=set()
    for cost,op in ops:
        if cost not in seen: uniq.append((cost,op)); seen.add(cost)
    if not uniq: return []
    picks=uniq if len(uniq)<=3 else [uniq[0],uniq[len(uniq)//2],uniq[-1]]
    return [(op,int(manual[0]) if manual else math.ceil(cost*setting("FIVESIM_RATE")+setting("FIVESIM_PROFIT"))) for cost,op in picks]
def globe(action,**kw):
    r=requests.post(GLOBE_URL,data={"key":GLOBE_KEY,"action":action,**kw},timeout=15)
    print("GLOBERBOOST",action,r.status_code,r.text[:250],flush=True); return r.json()
def boost_services():
    def f():
        d=globe("services"); out=[]
        if isinstance(d,list):
            for s in d: out.append({"id":str(s.get("service",s.get("id"))),"name":str(s.get("name","")),"cat":str(s.get("category","")),"rate":float(s.get("rate",0)),"min":int(s.get("min",10)),"max":int(s.get("max",100000))})
        return out
    return cached("boost_services",f,300)
def boost_price(rate,qty): return max(50,math.ceil(float(rate)/1000*qty*setting("GLOBERBOOST_RATE")+setting("GLOBERBOOST_PROFIT")/1000*qty))
PLATFORMS=POP_PLATFORMS
def platform_of(s):
    t=(s["name"]+" "+s["cat"]).lower()
    for p in PLATFORMS:
        if p.lower() in t or (p=="Twitter" and " x " in " "+t+" "): return p
    return "Other"
async def poll_number(ctx,oid):
    for _ in range(90):
        await asyncio.sleep(10)
        row=q("SELECT user_id,number_title,phone,price,status,external_id FROM number_orders WHERE id=%s",(oid,),1)
        if not row or row[4]!="active": return
        uid,title,phone,price,_,ext=row
        try:
            d=(await asyncio.to_thread(lambda: requests.get(f"{SIM_URL}/user/check/{ext}",headers=SIM_H,timeout=15))).json(); sms=d.get("sms") or []
            if sms:
                code=sms[0].get("code") or sms[0].get("text")
                q("UPDATE number_orders SET status='completed',code=%s WHERE id=%s",(str(code),oid))
                await ctx.bot.send_message(uid,f"✅ Order Completed\n\n{title}\nNumber: {phone}\nCode: `{code}`\nPrice: ₦{price:,}",parse_mode="Markdown",reply_markup=M([[B("My Numbers 📞",callback_data="my_numbers")],[B("BUY NUMBERS 📞",callback_data="buy_numbers")],[B("Home 🏠",callback_data="home")]])); return
            if str(d.get("status","")).upper() in ("CANCELED","TIMEOUT","BANNED"): break
        except Exception as e: print("NUMBER POLL",repr(e),flush=True)
    row=q("SELECT user_id,phone,price,status,external_id FROM number_orders WHERE id=%s",(oid,),1)
    if row and row[3]=="active":
        try: await asyncio.to_thread(lambda: requests.get(f"{SIM_URL}/user/cancel/{row[4]}",headers=SIM_H,timeout=15))
        except: pass
        credit(row[0],row[2],"Number refund - no code received"); q("UPDATE number_orders SET status='expired' WHERE id=%s",(oid,))
        await ctx.bot.send_message(row[0],f"❌ No code was received for {row[1]}. ₦{row[2]:,} has been refunded.",reply_markup=M([[B("My Numbers 📞",callback_data="my_numbers")],[B("Wallet 💰",callback_data="wallet")],[B("Home 🏠",callback_data="home")]]))
async def check_boost(ctx,oid):
    row=q("SELECT user_id,title,link,price,qty,status,external_id,refunded FROM boost_orders WHERE id=%s",(oid,),1)
    if not row or row[7] or row[5]=="completed": return
    uid,title,link,price,qty,_,ext,_=row
    try: d=await asyncio.to_thread(globe,"status",order=ext)
    except: return
    st=str(d.get("status","")).lower(); remains=int(float(d.get("remains",0) or 0)); kb=M([[B("My Boost 🚀",callback_data="my_boosts")],[B("BOOST ACCOUNTS 🚀",callback_data="boost")],[B("Home 🏠",callback_data="home")]])
    if st=="completed":
        q("UPDATE boost_orders SET status='completed',remains=0 WHERE id=%s",(oid,))
        await ctx.bot.send_message(uid,f"🧾 Boost Receipt\n\nOrder ID: {ext}\nService: {title}\nLink: {link}\nQuantity: {qty:,}\nPrice: ₦{price:,}\nStatus: Completed",reply_markup=kb)
    elif st in ("partial","canceled","cancelled"):
        refund=math.ceil(price*remains/qty) if remains else price; credit(uid,refund,f"Boost {st} refund")
        q("UPDATE boost_orders SET status=%s,remains=%s,refunded=TRUE WHERE id=%s",(st,remains,oid))
        await ctx.bot.send_message(uid,f"🧾 Boost Receipt\n\nOrder ID: {ext}\nService: {title}\nLink: {link}\nQuantity Ordered: {qty:,}\nQuantity Delivered: {qty-remains:,}\nQuantity Remaining: {remains:,}\nAmount Paid: ₦{price:,}\nAmount Refunded: ₦{refund:,}\nStatus: {st.title()}\nNew Balance: ₦{bal(uid)[0]:,}",reply_markup=kb)
async def poll_boost(ctx,oid):
    for _ in range(288):
        await asyncio.sleep(60); r=q("SELECT status,refunded FROM boost_orders WHERE id=%s",(oid,),1)
        if not r or r[1] or r[0]=="completed": return
        await check_boost(ctx,oid)
def home_kb(user):
    kb=[[B("BUY LOGS 🪵",callback_data="cat_logs")],[B("BUY NUMBERS 📞",callback_data="buy_numbers")],[B("BOOST ACCOUNTS 🚀",callback_data="boost")],[B("Wallet 💰",callback_data="wallet"),B("Profile 👤",callback_data="profile")],[B("Referral 🎁",callback_data="referral"),B("Support 🎧",callback_data="support")]]
    if is_admin(user): kb.append([B("Admin Panel ⚙️",callback_data="admin")])
    return M(kb)
def wallet_kb(): return M([[B("Add Funds 💰",callback_data="add_funds")],[B("Fund History 🧾",callback_data="fund_history")],[B("My Logs 🪵",callback_data="my_logs")],[B("My Numbers 📞",callback_data="my_numbers")],[B("My Boost 🚀",callback_data="my_boosts")],[B("Back ⬅️",callback_data="home")]])
async def start(update,ctx):
    u=update.effective_user; ref=None
    if update.message and ctx.args and ctx.args[0].startswith("ref_"):
        try: ref=int(ctx.args[0][4:])
        except: pass
    existed=q("SELECT 1 FROM users WHERE user_id=%s",(u.id,),1); ensure(u,ref if ref!=u.id else None)
    if ref and not existed and ref!=u.id:
        credit(ref,50,"Referral bonus")
        try: await ctx.bot.send_message(ref,"🎁 You earned ₦50 referral bonus.",reply_markup=M([[B("Wallet 💰",callback_data="wallet")],[B("Home 🏠",callback_data="home")]]))
        except: pass
    b,sp=bal(u.id); txt=f"Welcome to DLEO PLUG SHOP!😊❤️\n\nID: #{u.id}\nBalance: ₦{b:,}\nSpent: ₦{sp:,}"
    if update.message: await update.message.reply_text(txt,reply_markup=home_kb(u))
    else: await update.callback_query.edit_message_text(txt,reply_markup=home_kb(u))
def page_kb(items,page,prefix,per=8,extra=None,back_cb="home"):
    pages=max(1,math.ceil(len(items)/per)); page=max(0,min(page,pages-1)); kb=[[B(label[:60],callback_data=f"{prefix}{i}")] for i,label in items[page*per:(page+1)*per]]
    nav=[]
    if page>0: nav.append(B("⬅️ Previous",callback_data=f"page:{prefix}:{page-1}"))
    if page<pages-1: nav.append(B("Next ➡️",callback_data=f"page:{prefix}:{page+1}"))
    if nav: kb.append(nav)
    if extra: kb+=extra
    kb.append([B("Back ⬅️",callback_data=back_cb)]); return kb,page,pages
async def show_countries(qq,ctx,page=0,search="",admin=False):
    ctx.user_data["countries"]=await asyncio.to_thread(sim_countries); ctx.user_data["admin_price"]=admin
    items=[(i,n) for i,(c,n) in enumerate(ctx.user_data["countries"]) if search.lower() in n.lower() or search.lower() in c.lower() or (search.lower()=="uk" and c.lower()=="england")]
    kb,page,pages=page_kb(items,page,"country:",8,[[B("Search 🔍",callback_data="search_country")]],"admin" if admin else "home")
    await qq.edit_message_text(f"🌍 Select Country (Page {page+1}/{pages})",reply_markup=M(kb))
async def show_products(qq,ctx,page=0,search=""):
    prods=await asyncio.to_thread(sim_products,ctx.user_data["country_code"]); ctx.user_data["products"]=prods
    items=[(i,n) for i,(c,n) in enumerate(prods) if search.lower() in n.lower()]
    kb,page,pages=page_kb(items,page,"product:",8,[[B("Search 🔍",callback_data="search_product")]],"buy_numbers")
    await qq.edit_message_text(f"📞 {ctx.user_data['country_name']}\nSelect Platform (Page {page+1}/{pages})",reply_markup=M(kb))
async def show_boost_platforms(qq,ctx,page=0,search=""):
    await qq.edit_message_text("⏳ Loading boost platforms...",reply_markup=back("home"))
    services=await asyncio.to_thread(boost_services); found=set(platform_of(s) for s in services); plats=[p for p in POP_PLATFORMS if p in found]+(["Other"] if "Other" in found else []); ctx.user_data["platforms"]=plats
    items=[(i,p) for i,p in enumerate(plats) if search.lower() in p.lower()]
    kb,page,pages=page_kb(items,page,"bplat:",8,[[B("Search 🔍",callback_data="search_bplat")]],"home")
    await qq.edit_message_text(f"🚀 Boost Accounts\nSelect Platform (Page {page+1}/{pages})",reply_markup=M(kb))
async def show_boost_services(qq,ctx,page=0,search=""):
    plat=ctx.user_data["platform"]; svcs=[s for s in await asyncio.to_thread(boost_services) if platform_of(s)==plat and search.lower() in (s["name"]+" "+s["cat"]).lower()]
    ctx.user_data["bsvcs"]=svcs; items=[(i,f"{s['name']} | ₦{boost_price(s['rate'],1000):,}/1k | Min {s['min']} Max {s['max']}") for i,s in enumerate(svcs)]
    kb,page,pages=page_kb(items,page,"bsvc:",6,[[B("Search 🔍",callback_data="search_bsvc")]],"boost")
    await qq.edit_message_text(f"🚀 {plat}\nSelect Service (Page {page+1}/{pages})",reply_markup=M(kb))
async def show_manage_cat(qq,ctx,idx):
    cats=[c[0] for c in q("SELECT DISTINCT category FROM log_products ORDER BY category")]; ctx.user_data["admin_cats"]=cats
    if idx>=len(cats): await qq.edit_message_text("Category not found.",reply_markup=back("admin_view_logs")); return
    cat=cats[idx]; paused=cat_paused(cat); status="Paused ⏸" if paused else "Live 🟢"
    prods=q("SELECT id,title,price FROM log_products WHERE category=%s ORDER BY id",(cat,))
    rows=q("SELECT s.id,p.title,s.profile_link,s.status FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE p.category=%s AND s.status!='sold' ORDER BY s.id",(cat,))
    txt=f"Manage Logs 🪵\n\nCategory: {cat}\nStatus: {status}\n\nProducts:\n"+"\n".join([f"{t} - ₦{p:,}" for _,t,p in prods])+"\n\nLogs:\n"+"\n".join([f"#{i} [{st}] {t} | {str(link)[:45]}" for i,t,link,st in rows] or ["No logs."])
    kb=[]
    kb.append([B("Resume Category ▶️",callback_data=f"cat_resume:{idx}")] if paused else [B("Pause Category ⏸",callback_data=f"cat_pause:{idx}")])
    kb+=[[B("Add Logs ➕",callback_data=f"cat_add:{idx}")],[B("Remove Logs 🗑",callback_data=f"cat_remove:{idx}")],[B("Back ⬅️",callback_data="admin_view_logs")]]
    await qq.edit_message_text(txt[:4000],reply_markup=M(kb))
async def on_callback(update,ctx):
    qq=update.callback_query; u=qq.from_user; d=qq.data; ensure(u)
    try:
        if d=="home": await qq.answer(); await start(update,ctx)
        elif d=="wallet":
            await qq.answer(); b,sp=bal(u.id); await qq.edit_message_text(f"Wallet 💰\n\nBalance: ₦{b:,}\nSpent: ₦{sp:,}",reply_markup=wallet_kb())
        elif d=="profile":
            await qq.answer(); b,sp=bal(u.id); await qq.edit_message_text(f"Profile 👤\n\nID: #{u.id}\n@{u.username or 'N/A'}\nBalance: ₦{b:,}\nSpent: ₦{sp:,}",reply_markup=back("home"))
        elif d=="referral":
            await qq.answer(); me=(await ctx.bot.get_me()).username; await qq.edit_message_text(f"Referral 🎁 - Earn ₦50 per person:\n\nhttps://t.me/{me}?start=ref_{u.id}",reply_markup=back("home"))
        elif d=="support":
            await qq.answer(); refs=[]
            for oid,title,price,st in q("SELECT id,number_title,price,status FROM number_orders WHERE user_id=%s ORDER BY id DESC LIMIT 3",(u.id,)): refs.append(f"Number #{oid} - {title} - ₦{price:,} - {st}")
            for oid,title,price,st in q("SELECT id,title,price,status FROM boost_orders WHERE user_id=%s ORDER BY id DESC LIMIT 3",(u.id,)): refs.append(f"Boost #{oid} - {title} - ₦{price:,} - {st}")
            for oid,title,price in q("SELECT s.id,p.title,s.price FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE s.buyer_id=%s ORDER BY s.id DESC LIMIT 3",(u.id,)): refs.append(f"Log #{oid} - {title} - ₦{(price or 0):,}")
            ctx.user_data["support_refs"]=refs; kb=[[B(r[:60],callback_data=f"supord:{i}")] for i,r in enumerate(refs)]+[[B("General Issue 💬",callback_data="sup_general")],[B("Enter Order ID ⌨️",callback_data="sup_enter")],[B("Back ⬅️",callback_data="home")]]
            await qq.edit_message_text("Support 🎧\n\nSelect the order with an issue, or choose General Issue:",reply_markup=M(kb))
        elif d=="sup_general":
            await qq.answer(); q("INSERT INTO support_active(user_id,order_ref) VALUES(%s,%s) ON CONFLICT(user_id) DO UPDATE SET order_ref=EXCLUDED.order_ref",(u.id,"General Issue")); ctx.user_data["awaiting"]="support_text"
            await qq.edit_message_text("Support 🎧\nGeneral Issue\n\nPlease describe the issue:",reply_markup=back("support"))
        elif d=="sup_enter":
            await qq.answer(); ctx.user_data["awaiting"]="support_id"; await qq.edit_message_text("Enter your Order ID:",reply_markup=back("support"))
        elif d.startswith("supord:"):
            await qq.answer(); ref=ctx.user_data["support_refs"][int(d.split(":")[1])]
            q("INSERT INTO support_active(user_id,order_ref) VALUES(%s,%s) ON CONFLICT(user_id) DO UPDATE SET order_ref=EXCLUDED.order_ref",(u.id,ref)); ctx.user_data["awaiting"]="support_text"
            await qq.edit_message_text(f"Support 🎧\n{ref}\n\nPlease describe the issue:",reply_markup=back("support"))
        elif d=="end_support":
            await qq.answer(); q("DELETE FROM support_active WHERE user_id=%s",(u.id,)); ctx.user_data["awaiting"]=None
            await qq.edit_message_text("✅ Support chat ended. You can start a new complaint anytime.",reply_markup=M([[B("Support 🎧",callback_data="support")],[B("Home 🏠",callback_data="home")]]))
        elif d=="add_funds":
            ctx.user_data["awaiting"]="add_funds"; await qq.answer(); await qq.edit_message_text(f"How much do you want to fund?\nExample: 1000\nMinimum: ₦{MIN_FUND}",reply_markup=back("wallet"))
        elif d.startswith("check_pay:"):
            await qq.answer(); ok=await asyncio.to_thread(verify_pay,d.split(":")[1])
            await qq.edit_message_text("✅ Payment confirmed." if ok else "Payment not confirmed yet. Please wait and check again.",reply_markup=M([[B("✅ I Have Paid - Verify Payment",callback_data=d)],[B("Back ⬅️",callback_data="wallet")]]))
        elif d=="fund_history":
            await qq.answer(); rows=q("SELECT amount,note,created_at FROM transactions WHERE user_id=%s ORDER BY id DESC LIMIT 20",(u.id,))
            txt="Fund History 🧾\n\n"+"\n".join([f"{'🟢 +' if a>=0 else '🔴 -'}₦{abs(a):,} - {n}\n{dte}" for a,n,dte in rows] or ["No transactions yet."])
            await qq.edit_message_text(txt[:4000],reply_markup=back("wallet"))
        elif d=="my_logs":
            await qq.answer(); rows=q("SELECT s.id,p.category,p.title FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE s.buyer_id=%s ORDER BY s.id DESC LIMIT 20",(u.id,))
            kb=[[B(f"#{i} {cat} - {title}",callback_data=f"mylog:{i}")] for i,cat,title in rows]+[[B("Back ⬅️",callback_data="wallet")]]
            await qq.edit_message_text("My Logs 🪵\n\nSelect a log to view full details." if rows else "My Logs 🪵\n\nNo logs purchased yet.",reply_markup=M(kb))
        elif d.startswith("mylog:"):
            await qq.answer(); r=q("SELECT s.id,p.category,p.title,p.description,s.price,s.profile_link,s.backend_details,s.sold_at FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE s.id=%s AND s.buyer_id=%s",(int(d.split(':')[1]),u.id),1)
            if not r: await qq.edit_message_text("Log not found.",reply_markup=back("my_logs")); return
            await qq.edit_message_text(f"🪵 Log Details\n\nOrder ID: #{r[0]}\nCategory: {r[1]}\nTitle: {r[2]}\nDescription: {r[3]}\nPrice: ₦{(r[4] or 0):,}\nDate: {r[7]}\nStatus: Completed\n\nProfile Link:\n{r[5]}\n\nBackend Details:\n{r[6]}"[:4000],reply_markup=back("my_logs"))
        elif d=="my_numbers":
            await qq.answer(); rows=q("SELECT id,number_title,phone,price,status,code,created_at FROM number_orders WHERE user_id=%s ORDER BY id DESC LIMIT 15",(u.id,))
            txt="My Numbers 📞\n\n"; kb=[]
            for oid,title,phone,price,st,code,dt in rows:
                txt+=f"#{oid} {title}\n{phone} | ₦{price:,} | {st.title()}\nCode: {code or '-'}\n{dt}\n\n"
                if st=="active" and not code: kb.append([B(f"❌ Cancel {phone}",callback_data=f"cancelnum:{oid}")])
            kb.append([B("Back ⬅️",callback_data="wallet")]); await qq.edit_message_text((txt if rows else txt+"No numbers yet.")[:4000],reply_markup=M(kb))
        elif d.startswith("cancelnum:"):
            await qq.answer(); oid=int(d.split(":")[1]); r=q("SELECT phone,price,status,external_id,code FROM number_orders WHERE id=%s AND user_id=%s",(oid,u.id),1); kb=M([[B("My Numbers 📞",callback_data="my_numbers")],[B("Home 🏠",callback_data="home")]])
            if not r: await qq.edit_message_text("Order not found.",reply_markup=kb); return
            phone,price,st,ext,code=r
            if st=="completed" or code: await qq.edit_message_text(f"✅ Order Completed\n\nNumber: {phone}\nCode: `{code}`",parse_mode="Markdown",reply_markup=kb); return
            if st!="active": await qq.edit_message_text(f"This order is already {st}.",reply_markup=kb); return
            data=(await asyncio.to_thread(lambda: requests.get(f"{SIM_URL}/user/check/{ext}",headers=SIM_H,timeout=15))).json(); sms=data.get("sms") or []
            if sms:
                code=sms[0].get("code") or sms[0].get("text"); q("UPDATE number_orders SET status='completed',code=%s WHERE id=%s",(str(code),oid))
                await qq.edit_message_text(f"✅ Order Completed\n\nNumber: {phone}\nCode: `{code}`",parse_mode="Markdown",reply_markup=kb); return
            await asyncio.to_thread(lambda: requests.get(f"{SIM_URL}/user/cancel/{ext}",headers=SIM_H,timeout=15)); credit(u.id,price,"Number cancelled refund"); q("UPDATE number_orders SET status='cancelled' WHERE id=%s",(oid,))
            await qq.edit_message_text(f"❌ Order Cancelled\n\nNumber: {phone}\nRefund: ₦{price:,}\nBalance: ₦{bal(u.id)[0]:,}",reply_markup=kb)
        elif d=="my_boosts":
            await qq.answer(); rows=q("SELECT id FROM boost_orders WHERE user_id=%s AND status NOT IN ('completed','partial','canceled','cancelled') ORDER BY id DESC LIMIT 15",(u.id,))
            for (oid,) in rows: await check_boost(ctx,oid)
            rows=q("SELECT title,link,price,qty,status,external_id,platform,created_at FROM boost_orders WHERE user_id=%s ORDER BY id DESC LIMIT 15",(u.id,))
            txt="My Boost 🚀\n\n"+"\n".join([f"Order ID: {ext}\nPlatform: {plat or '-'}\nService: {t}\nLink: {l}\nQuantity: {qty:,}\nPrice: ₦{p:,}\nStatus: {st.title()}\n{dt}\n" for t,l,p,qty,st,ext,plat,dt in rows] or ["No boost orders yet."])
            await qq.edit_message_text(txt[:4000],reply_markup=back("wallet"))
        elif d=="cat_logs":
            await qq.answer(); cats=q("SELECT DISTINCT category FROM log_products ORDER BY category"); ctx.user_data["cats"]=[c[0] for c in cats]
            kb=[[B(f"{c[0]} 🪵{' (Paused)' if cat_paused(c[0]) else ''}",callback_data=f"logcat:{i}")] for i,c in enumerate(cats)]+[[B("Search 🔍",callback_data="search_logs")],[B("Back ⬅️",callback_data="home")]]
            await qq.edit_message_text("BUY LOGS 🪵\n\nChoose Category:" if cats else "No logs in stock now.",reply_markup=M(kb))
        elif d=="search_logs": ctx.user_data["awaiting"]="search_logs"; await qq.answer(); await qq.edit_message_text("Type to search logs.",reply_markup=back("cat_logs"))
        elif d.startswith("logcat:"):
            await qq.answer(); idx=int(d.split(":")[1]); ctx.user_data["logcat_idx"]=idx; cat=ctx.user_data["cats"][idx]
            if cat_paused(cat): await qq.edit_message_text(f"{cat} 🪵\n\nStatus: Paused ⏸\nThis category is not available now.",reply_markup=back("cat_logs")); return
            rows=q("SELECT id,title,price FROM log_products WHERE category=%s AND COALESCE(paused,FALSE)=FALSE ORDER BY id DESC",(cat,)); kb=[]
            for pid,title,price in rows:
                cnt=q("SELECT COUNT(*) FROM log_stock WHERE product_id=%s AND status='available'",(pid,),1)[0]; kb.append([B(f"{title} - ₦{price:,} ({cnt} left)",callback_data=f"logprod:{pid}")])
            kb.append([B("Back ⬅️",callback_data="cat_logs")]); await qq.edit_message_text("BUY LOGS 🪵\n\nChoose Product:" if rows else "No logs found.",reply_markup=M(kb))
        elif d.startswith("logprod:"):
            await qq.answer(); pid=int(d.split(":")[1]); r=q("SELECT title,description,price,category,paused FROM log_products WHERE id=%s",(pid,),1); bk=f"logcat:{ctx.user_data.get('logcat_idx',0)}" if ctx.user_data.get("cats") else "cat_logs"
            if not r or r[4] or cat_paused(r[3]): await qq.edit_message_text("This category is Paused ⏸",reply_markup=back("cat_logs")); return
            nxt=q("SELECT profile_link FROM log_stock WHERE product_id=%s AND status='available' ORDER BY id LIMIT 1",(pid,),1)
            if not nxt: await qq.edit_message_text("Out of stock.",reply_markup=back(bk)); return
            cnt=q("SELECT COUNT(*) FROM log_stock WHERE product_id=%s AND status='available'",(pid,),1)[0]
            await qq.edit_message_text(f"BUY LOGS 🪵\n\n{r[0]}\n{r[1]}\nPrice: ₦{r[2]:,} | {cnt} left\nBalance: ₦{bal(u.id)[0]:,}\n\nPreview:\n{nxt[0]}",reply_markup=M([[B(f"BUY NOW - ₦{r[2]:,}",callback_data=f"logbuy:{pid}")],[B("Back ⬅️",callback_data=bk)]]))
        elif d.startswith("logbuy:"):
            await qq.answer(); pid=int(d.split(":")[1]); r=q("SELECT title,price,category,paused FROM log_products WHERE id=%s",(pid,),1); bk=f"logprod:{pid}"
            if not r or r[3] or cat_paused(r[2]): await qq.edit_message_text("This category is Paused ⏸",reply_markup=back("cat_logs")); return
            stock=q("SELECT id,profile_link,backend_details FROM log_stock WHERE product_id=%s AND status='available' ORDER BY id LIMIT 1",(pid,),1)
            if not stock: await qq.edit_message_text("Out of stock.",reply_markup=back("cat_logs")); return
            if not debit(u.id,r[1],f"Log purchase - {r[0]}"): await qq.edit_message_text(f"Insufficient balance. Price: ₦{r[1]:,}",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")],[B("Back ⬅️",callback_data=bk)]])); return
            q("UPDATE log_stock SET status='sold',buyer_id=%s,sold_at=%s,price=%s WHERE id=%s AND status='available'",(u.id,now(),r[1],stock[0]))
            await qq.edit_message_text(f"✅ Purchase Completed\n\nOrder ID: #{stock[0]}\n{r[0]}\nPrice: ₦{r[1]:,}\n\nProfile Link:\n{stock[1]}\n\nBackend Details:\n{stock[2]}"[:4000],reply_markup=M([[B("My Logs 🪵",callback_data="my_logs")],[B("BUY LOGS 🪵",callback_data="cat_logs")],[B("Home 🏠",callback_data="home")]]))
            await notify(ctx,f"🪵 NEW LOG SALE\nBuyer: {u.id}\n{r[0]} - ₦{r[1]:,}")
        elif d=="buy_numbers": await qq.answer(); ctx.user_data["csearch"]=""; ctx.user_data["admin_price"]=False; await show_countries(qq,ctx)
        elif d=="search_country": ctx.user_data["awaiting"]="search_country"; await qq.answer(); await qq.edit_message_text("Type country. Example: UK",reply_markup=back("admin_num_one" if ctx.user_data.get("admin_price") else "buy_numbers"))
        elif d=="search_product": ctx.user_data["awaiting"]="search_product"; await qq.answer(); await qq.edit_message_text("Type platform. Example: WhatsApp",reply_markup=M([[B("Back ⬅️",callback_data="back_products")]]))
        elif d=="back_products": await qq.answer(); ctx.user_data["psearch"]=""; await show_products(qq,ctx)
        elif d=="back_bsvc": await qq.answer(); ctx.user_data["bssearch"]=""; await show_boost_services(qq,ctx)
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
                if not is_super(u): await qq.edit_message_text("Only Super Admin can set prices.",reply_markup=back("back_products")); return
                ctx.user_data["awaiting"]="manual_price"; await qq.edit_message_text(f"Set manual price for {ctx.user_data['country_name']} | {name}\nSend amount, or 0 to clear.",reply_markup=back("back_products")); return
            await qq.edit_message_text("⏳ Loading servers...",reply_markup=back("back_products"))
            servers=await asyncio.to_thread(sim_servers,ctx.user_data["country_code"],code)
            if not servers: await qq.edit_message_text("No numbers available.",reply_markup=back("back_products")); return
            ctx.user_data["sim_servers"]=servers
            kb=[[B(f"Server {i+1} - ₦{price:,}",callback_data=f"server:{i}")] for i,(op,price) in enumerate(servers)]+[[B("Back ⬅️",callback_data="back_products")]]
            await qq.edit_message_text(f"📞 {ctx.user_data['country_name']} - {name}\n\nChoose Server:\nBalance: ₦{bal(u.id)[0]:,}",reply_markup=M(kb))
        elif d.startswith("server:"):
            await qq.answer(); idx=int(d.split(":")[1]); ctx.user_data["server_idx"]=idx; op,price=ctx.user_data["sim_servers"][idx]; ctx.user_data["sim_operator"]=op; ctx.user_data["sim_price"]=price
            await qq.edit_message_text(f"📞 {ctx.user_data['country_name']} - {ctx.user_data['product_name']}\n\nPrice: ₦{price:,}\nBalance: ₦{bal(u.id)[0]:,}",reply_markup=M([[B(f"BUY NUMBER - ₦{price:,}",callback_data="buynumber")],[B("Back ⬅️",callback_data=f"product:{[x[0] for x in ctx.user_data['products']].index(ctx.user_data['product_code'])}")]]))
        elif d=="buynumber":
            await qq.answer(); price=ctx.user_data["sim_price"]; country=ctx.user_data["country_code"]; product=ctx.user_data["product_code"]; bk=f"server:{ctx.user_data.get('server_idx',0)}"
            if bal(u.id)[0]<price: await qq.edit_message_text("Insufficient balance.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")],[B("Back ⬅️",callback_data=bk)]])); return
            r=await asyncio.to_thread(lambda: requests.get(f"{SIM_URL}/user/buy/activation/{country}/{ctx.user_data['sim_operator']}/{product}",headers=SIM_H,timeout=20))
            print("5SIM BUY",r.status_code,r.text[:250],flush=True)
            if r.status_code!=200: await qq.edit_message_text(f"Could not buy number. 5sim said: {r.text[:180]}",reply_markup=back(bk)); return
            o=r.json(); debit(u.id,price,f"Number - {ctx.user_data['country_name']} {ctx.user_data['product_name']}"); title=f"{ctx.user_data['country_name']} - {ctx.user_data['product_name']}"
            oid=q("INSERT INTO number_orders(user_id,number_title,phone,price,status,external_id,created_at,country,service) VALUES(%s,%s,%s,%s,'active',%s,%s,%s,%s) RETURNING id",(u.id,title,o["phone"],price,str(o["id"]),now(),country,product),1)[0]
            await qq.edit_message_text(f"✅ Number Purchased\n\nOrder ID: #{oid}\n{title}\nNumber: `{o['phone']}`\nPrice: ₦{price:,}\nStatus: Waiting for code",parse_mode="Markdown",reply_markup=M([[B("❌ Cancel Order",callback_data=f"cancelnum:{oid}")],[B("My Numbers 📞",callback_data="my_numbers")],[B("Home 🏠",callback_data="home")]]))
            asyncio.create_task(poll_number(ctx,oid)); await notify(ctx,f"📞 NEW NUMBER SALE\nBuyer: {u.id}\n{title} - ₦{price:,}")
        elif d=="boost": await qq.answer(); ctx.user_data["bpsearch"]=""; await show_boost_platforms(qq,ctx)
        elif d=="search_bplat": ctx.user_data["awaiting"]="search_bplat"; await qq.answer(); await qq.edit_message_text("Type platform. Example: TikTok",reply_markup=back("boost"))
        elif d=="search_bsvc": ctx.user_data["awaiting"]="search_bsvc"; await qq.answer(); await qq.edit_message_text("Type service. Example: Followers",reply_markup=M([[B("Back ⬅️",callback_data="back_bsvc")]]))
        elif d.startswith("bplat:"):
            await qq.answer(); ctx.user_data["platform"]=ctx.user_data["platforms"][int(d.split(":")[1])]; ctx.user_data["bssearch"]=""; await show_boost_services(qq,ctx)
        elif d.startswith("bsvc:"):
            await qq.answer(); idx=int(d.split(":")[1]); ctx.user_data["bsvc_idx"]=idx; s=ctx.user_data["bsvcs"][idx]; ctx.user_data["bsvc"]=s; ctx.user_data["awaiting"]="boost_qty"
            await qq.edit_message_text(f"🚀 {s['name']}\n\nPrice: ₦{boost_price(s['rate'],1000):,} per 1,000\nMinimum Quantity: {s['min']:,}\nMaximum Quantity: {s['max']:,}\n\nSend quantity:",reply_markup=M([[B("Back ⬅️",callback_data="back_bsvc")]]))
        elif d=="boost_confirm":
            await qq.answer(); s=ctx.user_data["bsvc"]; qty=ctx.user_data["bqty"]; link=ctx.user_data["blink"]; price=boost_price(s["rate"],qty); bk=f"bsvc:{ctx.user_data.get('bsvc_idx',0)}"
            if bal(u.id)[0]<price: await qq.edit_message_text("Insufficient balance.",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")],[B("Back ⬅️",callback_data=bk)]])); return
            await qq.edit_message_text("⏳ Processing boost order...",reply_markup=back("back_bsvc"))
            res=await asyncio.to_thread(globe,"add",service=s["id"],link=link,quantity=qty)
            if "order" not in res: await qq.edit_message_text(f"Order failed: {str(res)[:200]}",reply_markup=back(bk)); return
            debit(u.id,price,f"Boost - {s['name']}")
            oid=q("INSERT INTO boost_orders(user_id,title,link,price,qty,status,external_id,created_at,platform) VALUES(%s,%s,%s,%s,%s,'processing',%s,%s,%s) RETURNING id",(u.id,s["name"],link,price,qty,str(res["order"]),now(),ctx.user_data["platform"]),1)[0]
            await qq.edit_message_text(f"🧾 Boost Order Receipt\n\nOrder ID: {res['order']}\nPlatform: {ctx.user_data['platform']}\nService: {s['name']}\nLink: {link}\nQuantity: {qty:,}\nPrice: ₦{price:,}\nStatus: Processing\nNew Balance: ₦{bal(u.id)[0]:,}",reply_markup=M([[B("My Boost 🚀",callback_data="my_boosts")],[B("BOOST ACCOUNTS 🚀",callback_data="boost")],[B("Home 🏠",callback_data="home")]]))
            asyncio.create_task(poll_boost(ctx,oid)); await notify(ctx,f"🚀 NEW BOOST SALE\nBuyer: {u.id}\n{s['name']} x{qty} - ₦{price:,}")
        elif d=="admin":
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); kb=[[B("Add Log 🪵",callback_data="admin_add_log")],[B("Manage Logs 🪵",callback_data="admin_view_logs")],[B("Stats 📊",callback_data="admin_overview")],[B("View All Users 👥",callback_data="view_users")],[B("Manage Users 👥",callback_data="manage_users")],[B("Message User ✉️",callback_data="message_user")]]
            if is_super(u): kb+=[[B("Set Number Price Manual 💲",callback_data="admin_num_price")],[B("Set Price - Auto Rates 💲",callback_data="admin_pricing")],[B("Bulk Balance 💰",callback_data="bulk_balance")],[B("Manage Admins ⚙️",callback_data="manage_admins")]]
            kb.append([B("Back ⬅️",callback_data="home")]); await qq.edit_message_text(f"Admin Panel ⚙️\n\nNumbers: 5sim x {setting('FIVESIM_RATE'):g} + ₦{setting('FIVESIM_PROFIT'):,.0f}",reply_markup=M(kb))
        elif d=="message_user":
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            ctx.user_data["awaiting"]="message_user"; await qq.answer(); await qq.edit_message_text("Send like this:\n123456789 | Your message here",reply_markup=back("admin"))
        elif d=="admin_add_log":
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            ctx.user_data["awaiting"]="add_log"; await qq.answer(); await qq.edit_message_text("Send like this:\n\nCategory: Facebook\nTitle: Facebook with page\nPrice: 5000\nPreview: www.facebook.com/user | mail: a@gmail.com Password: 1234\nPreview: www.facebook.com/user2 | mail: b@gmail.com Password: 5678",reply_markup=back("admin"))
        elif d=="admin_view_logs":
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); cats=[c[0] for c in q("SELECT DISTINCT category FROM log_products ORDER BY category")]; ctx.user_data["admin_cats"]=cats
            kb=[[B(f"{cat} 🪵 - {'Paused ⏸' if cat_paused(cat) else 'Live 🟢'}",callback_data=f"manage_cat:{i}")] for i,cat in enumerate(cats)]+[[B("Back ⬅️",callback_data="admin")]]
            await qq.edit_message_text("Manage Logs 🪵\n\nChoose Category:" if cats else "No logs yet.",reply_markup=M(kb))
        elif d.startswith("manage_cat:"):
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); await show_manage_cat(qq,ctx,int(d.split(":")[1]))
        elif d.startswith("cat_pause:") or d.startswith("cat_resume:"):
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); idx=int(d.split(":")[1]); cat=ctx.user_data["admin_cats"][idx]
            q("UPDATE log_products SET paused=%s WHERE category=%s",(d.startswith("cat_pause:"),cat)); await show_manage_cat(qq,ctx,idx)
        elif d.startswith("cat_add:"):
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); idx=int(d.split(":")[1]); cat=ctx.user_data["admin_cats"][idx]; prods=q("SELECT id,title,price FROM log_products WHERE category=%s ORDER BY id",(cat,))
            if len(prods)==1:
                ctx.user_data["awaiting"]=f"cat_add_logs:{prods[0][0]}:{idx}"
                await qq.edit_message_text(f"Add Logs ➕\nCategory: {cat}\nProduct: {prods[0][1]}\n\nSend 1 or more, one per line:\nPreview: www.facebook.com/user | mail: a@gmail.com Password: 1234\nPreview: www.facebook.com/user2 | mail: b@gmail.com Password: 5678",reply_markup=back(f"manage_cat:{idx}"))
            else:
                kb=[[B(f"{t} - ₦{p:,}",callback_data=f"cat_addprod:{pid}:{idx}")] for pid,t,p in prods]+[[B("Back ⬅️",callback_data=f"manage_cat:{idx}")]]
                await qq.edit_message_text(f"Add Logs ➕\nCategory: {cat}\n\nChoose Product:",reply_markup=M(kb))
        elif d.startswith("cat_addprod:"):
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); _,pid,idx=d.split(":"); r=q("SELECT category,title FROM log_products WHERE id=%s",(int(pid),),1); ctx.user_data["awaiting"]=f"cat_add_logs:{pid}:{idx}"
            await qq.edit_message_text(f"Add Logs ➕\nCategory: {r[0]}\nProduct: {r[1]}\n\nSend 1 or more, one per line:\nPreview: www.facebook.com/user | mail: a@gmail.com Password: 1234\nPreview: www.facebook.com/user2 | mail: b@gmail.com Password: 5678",reply_markup=back(f"cat_add:{idx}"))
        elif d.startswith("cat_remove:"):
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); idx=int(d.split(":")[1]); ctx.user_data["awaiting"]=f"cat_remove_logs:{idx}"
            await qq.edit_message_text("Remove Logs 🗑\n\nSend log ID(s) to remove:\n1\nor\n1,2,3",reply_markup=back(f"manage_cat:{idx}"))
        elif d=="admin_overview":
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); tu=q("SELECT COUNT(*) FROM users",(),1)[0]; tb=q("SELECT COALESCE(SUM(balance),0) FROM users",(),1)[0]; ts=q("SELECT COALESCE(SUM(spent),0) FROM users",(),1)[0]
            lg=q("SELECT COUNT(*) FROM log_stock WHERE status='sold'",(),1)[0]; nm=q("SELECT COUNT(*) FROM number_orders",(),1)[0]; bs=q("SELECT COUNT(*) FROM boost_orders",(),1)[0]
            await qq.edit_message_text(f"📊 Stats\n\nUsers: {tu}\nWallet Balance: ₦{tb:,}\nSpent: ₦{ts:,}\nLogs Sold: {lg}\nNumbers: {nm}\nBoosts: {bs}",reply_markup=M([[B("All Numbers 📞",callback_data="overview_numbers")],[B("All Boosts 🚀",callback_data="overview_boosts")],[B("Back ⬅️",callback_data="admin")]]))
        elif d in ("overview_numbers","overview_boosts"):
            await qq.answer()
            if d=="overview_numbers":
                rows=q("SELECT user_id,number_title,phone,price,status,created_at FROM number_orders ORDER BY id DESC LIMIT 15"); txt="📞 Numbers\n\n"+"\n".join([f"{a} | {b} | {c} | ₦{p:,} | {s} | {dt}" for a,b,c,p,s,dt in rows])
            else:
                rows=q("SELECT user_id,title,link,price,qty,status FROM boost_orders ORDER BY id DESC LIMIT 15"); txt="🚀 Boosts\n\n"+"\n".join([f"{a} | {b} | Qty {qty} | ₦{p:,} | {s}\n{l}" for a,b,l,p,qty,s in rows])
            await qq.edit_message_text((txt or "No orders.")[:4000],reply_markup=back("admin_overview"))
        elif d=="view_users":
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); total=q("SELECT COUNT(*) FROM users",(),1)[0]; rows=q("SELECT user_id,username,balance,spent FROM users ORDER BY balance DESC LIMIT 20")
            await qq.edit_message_text(f"All Users ({total})\n\n"+"\n".join([f"ID: {a} @{b or '-'} | Bal: ₦{c:,} | Spent: ₦{e:,}" for a,b,c,e in rows]),reply_markup=back("admin"))
        elif d=="manage_users":
            if not is_admin(u): await qq.answer("Not authorized",show_alert=True); return
            await qq.answer(); kb=[[B("View All Users 👥",callback_data="view_users")],[B("Check Balance 🔍",callback_data="check_balance")]]
            if is_super(u): kb+=[[B("Add Balance ➕",callback_data="add_balance")],[B("Subtract Balance ➖",callback_data="remove_balance")],[B("Edit Balance ✏️",callback_data="edit_balance")],[B("Bulk Balance 💰",callback_data="bulk_balance")]]
            kb.append([B("Back ⬅️",callback_data="admin")]); await qq.edit_message_text("Manage Users 👥",reply_markup=M(kb))
        elif d in ("add_balance","remove_balance","edit_balance","check_balance","bulk_balance"):
            if d!="check_balance" and not is_super(u): await qq.answer("Only Super Admin",show_alert=True); return
            ctx.user_data["awaiting"]=d; await qq.answer(); await qq.edit_message_text("Send one per line:\n123456 1000" if d=="bulk_balance" else ("Send user ID:" if d=="check_balance" else "Send: user_id amount"),reply_markup=back("manage_users" if d!="bulk_balance" else "admin"))
        elif d=="admin_pricing":
            if not is_super(u): await qq.answer("Only Super Admin",show_alert=True); return
            await qq.answer(); kb=[[B(f"Numbers Rate: {setting('FIVESIM_RATE'):g}",callback_data="set:FIVESIM_RATE")],[B(f"Numbers Profit: ₦{setting('FIVESIM_PROFIT'):,.0f}",callback_data="set:FIVESIM_PROFIT")],[B(f"Boost Rate: {setting('GLOBERBOOST_RATE'):g}",callback_data="set:GLOBERBOOST_RATE")],[B(f"Boost Profit: ₦{setting('GLOBERBOOST_PROFIT'):,.0f}",callback_data="set:GLOBERBOOST_PROFIT")],[B("Back ⬅️",callback_data="admin")]]
            await qq.edit_message_text("Set Price 💲 - Auto Rates",reply_markup=M(kb))
        elif d.startswith("set:"):
            if not is_super(u): await qq.answer("Only Super Admin",show_alert=True); return
            ctx.user_data["awaiting"]=d; await qq.answer(); await qq.edit_message_text(f"Send new value for {d[4:]}:",reply_markup=back("admin_pricing"))
        elif d=="admin_num_price":
            if not is_super(u): await qq.answer("Only Super Admin",show_alert=True); return
            await qq.answer(); await qq.edit_message_text("Manual Number Price 💲",reply_markup=M([[B("Set One",callback_data="admin_num_one")],[B("Bulk Manual Price 📝",callback_data="admin_num_bulk")],[B("View Manual Prices",callback_data="admin_num_view")],[B("Back ⬅️",callback_data="admin")]]))
        elif d=="admin_num_one": await qq.answer(); ctx.user_data["csearch"]=""; await show_countries(qq,ctx,0,"",True)
        elif d=="admin_num_bulk":
            ctx.user_data["awaiting"]="admin_num_bulk"; await qq.answer(); await qq.edit_message_text("Send one per line:\nUK | WhatsApp | 3500\nUSA | Telegram | 1900\nType 0 to clear.",reply_markup=back("admin_num_price"))
        elif d=="admin_num_view":
            await qq.answer(); rows=q("SELECT country_name,product_name,price FROM number_prices ORDER BY country_name")
            await qq.edit_message_text("Manual Prices\n\n"+"\n".join([f"{a} | {b} | ₦{c:,}" for a,b,c in rows] or ["None"]),reply_markup=back("admin_num_price"))
        elif d=="manage_admins":
            if not is_super(u): await qq.answer("Only Super Admin",show_alert=True); return
            await qq.answer(); rows=q("SELECT username FROM admins")
            await qq.edit_message_text(f"Manage Admins ⚙️\n\nSuper: @{SUPER}\n\nOthers:\n"+"\n".join(["@"+r[0] for r in rows] or ["None"]),reply_markup=M([[B("Add Admin ➕",callback_data="add_admin")],[B("Remove Admin ➖",callback_data="remove_admin")],[B("Back ⬅️",callback_data="admin")]]))
        elif d in ("add_admin","remove_admin"):
            if not is_super(u): await qq.answer("Only Super Admin",show_alert=True); return
            ctx.user_data["awaiting"]=d; await qq.answer(); await qq.edit_message_text("Send username without @:",reply_markup=back("manage_admins"))
    except Exception as e:
        print("CALLBACK ERROR",d,repr(e),flush=True)
        try: await qq.message.reply_text(f"❌ Error: {e}",reply_markup=home_btn())
        except: pass
async def forward_support(update,ctx):
    u=update.effective_user; t=update.message.text.strip(); row=q("SELECT order_ref FROM support_active WHERE user_id=%s",(u.id,),1); ref=row[0] if row else "Support"
    admins=q("SELECT user_id FROM users WHERE lower(username)=%s OR lower(username) IN (SELECT lower(username) FROM admins)",(SUPER,))
    for (aid,) in admins:
        try:
            m=await ctx.bot.send_message(aid,f"🎧 Support Message\nUser: @{u.username or '-'} ({u.id})\nOrder: {ref}\n\n{t}\n\nReply to this message to answer the buyer.",reply_markup=M([[B("Message User ✉️",callback_data="message_user")],[B("Admin Panel ⚙️",callback_data="admin")]]))
            q("INSERT INTO support_map(admin_msg_id,user_id) VALUES(%s,%s) ON CONFLICT(admin_msg_id) DO UPDATE SET user_id=EXCLUDED.user_id",(m.message_id,u.id))
        except Exception as e: print("SUPPORT",repr(e),flush=True)
    await update.message.reply_text("⏳ Please wait for our team response",reply_markup=M([[B("End Chat ❌",callback_data="end_support")],[B("Home 🏠",callback_data="home")]]))
async def on_text(update,ctx):
    u=update.effective_user; msg=update.message; t=msg.text.strip(); ensure(u); state=ctx.user_data.get("awaiting")
    try:
        if is_admin(u) and msg.reply_to_message:
            m=q("SELECT user_id FROM support_map WHERE admin_msg_id=%s",(msg.reply_to_message.message_id,),1)
            if m:
                q("INSERT INTO support_active(user_id,order_ref) VALUES(%s,'Support') ON CONFLICT(user_id) DO NOTHING",(m[0],))
                await ctx.bot.send_message(m[0],f"Support 🎧\n\n{t}",reply_markup=M([[B("End Chat ❌",callback_data="end_support")],[B("Home 🏠",callback_data="home")]])); await msg.reply_text("✅ Sent to buyer.",reply_markup=M([[B("Admin Panel ⚙️",callback_data="admin")],[B("Home 🏠",callback_data="home")]])); return
        if state=="message_user" and is_admin(u):
            uid,txt=[x.strip() for x in t.split("|",1)]; ctx.user_data["awaiting"]=None
            await ctx.bot.send_message(int(uid),txt,reply_markup=M([[B("Support 🎧",callback_data="support")],[B("Home 🏠",callback_data="home")]])); await msg.reply_text("✅ Message sent.",reply_markup=back("admin")); return
        if state=="support_id":
            if not t.isdigit(): await msg.reply_text("Order ID must be a number.",reply_markup=back("support")); return
            q("INSERT INTO support_active(user_id,order_ref) VALUES(%s,%s) ON CONFLICT(user_id) DO UPDATE SET order_ref=EXCLUDED.order_ref",(u.id,f"Order #{t}")); ctx.user_data["awaiting"]="support_text"; await msg.reply_text("Please describe the issue:",reply_markup=back("support")); return
        if state=="support_text":
            ctx.user_data["awaiting"]=None; await forward_support(update,ctx); return
        if state and state.startswith("cat_add_logs:") and is_admin(u):
            _,pid,idx=state.split(":"); previews=re.findall(r"Preview:\s*(.+)",t,re.I) or [x.strip() for x in t.splitlines() if x.strip()]
            for pv in previews:
                profile,backend=[x.strip() for x in pv.split("|",1)] if "|" in pv else (pv,pv); q("INSERT INTO log_stock(product_id,profile_link,backend_details) VALUES(%s,%s,%s)",(int(pid),profile,backend))
            ctx.user_data["awaiting"]=None; await msg.reply_text(f"✅ Added {len(previews)} log(s).",reply_markup=M([[B("Manage Logs 🪵",callback_data=f"manage_cat:{idx}")],[B("Add More ➕",callback_data=f"cat_add:{idx}")]])); return
        if state and state.startswith("cat_remove_logs:") and is_admin(u):
            idx=int(state.split(":")[1]); cat=ctx.user_data["admin_cats"][idx]; ids=[int(x) for x in t.replace(" ",",").split(",") if x.strip().isdigit()]; ctx.user_data["awaiting"]=None; done=0
            for i in ids:
                r=q("SELECT s.id FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE s.id=%s AND p.category=%s AND s.status!='sold'",(i,cat),1)
                if r: q("DELETE FROM log_stock WHERE id=%s",(i,)); done+=1
            await msg.reply_text(f"✅ Removed {done} log(s) from {cat}.",reply_markup=M([[B("Manage Logs 🪵",callback_data=f"manage_cat:{idx}")],[B("Remove More 🗑",callback_data=f"cat_remove:{idx}")]])); return
        if state=="add_funds":
            if not t.isdigit() or int(t)<MIN_FUND: await msg.reply_text(f"Please send a valid amount. Minimum is ₦{MIN_FUND}.",reply_markup=back("wallet")); return
            amt=int(t); ctx.user_data["awaiting"]=None; ref=f"dleo_{u.id}_{uuid.uuid4().hex[:8]}"
            q("INSERT INTO payments(ref,user_id,amount) VALUES(%s,%s,%s)",(ref,u.id,amt))
            r=await asyncio.to_thread(lambda: requests.post("https://api.paystack.co/charge",headers={"Authorization":f"Bearer {PAYSTACK}"},json={"email":f"user{u.id}@dleoplug.com","amount":amt*100,"reference":ref,"bank_transfer":{"account_expires_at":None}},timeout=20))
            d=r.json(); print("PAYSTACK CHARGE",r.status_code,r.text[:400],flush=True)
            data=d.get("data",{}) if isinstance(d,dict) else {}; acct=data.get("account_number"); bank=data.get("bank",{}); bank_name=bank.get("name") if isinstance(bank,dict) else bank
            if acct:
                await msg.reply_text(f"🏦 Transfer ₦{amt:,} to:\n\nBank: {bank_name}\nAccount Number: `{acct}`\nAccount Name: {data.get('account_name','')}\nAmount: ₦{amt:,}\n\nSend the exact amount. After payment, tap Verify Payment.",parse_mode="Markdown",reply_markup=M([[B("✅ I Have Paid - Verify Payment",callback_data=f"check_pay:{ref}")],[B("Back ⬅️",callback_data="wallet")]]))
            else:
                base=os.getenv("RENDER_EXTERNAL_URL","").rstrip("/"); payload={"email":f"user{u.id}@dleoplug.com","amount":amt*100,"reference":ref}
                if base: payload["callback_url"]=base+"/paystack/callback"
                r2=await asyncio.to_thread(lambda: requests.post("https://api.paystack.co/transaction/initialize",headers={"Authorization":f"Bearer {PAYSTACK}"},json=payload,timeout=20)); d2=r2.json()
                print("PAYSTACK FALLBACK",r2.status_code,r2.text[:250],flush=True)
                if d2.get("status"): await msg.reply_text(f"Transfer account could not be created: {d.get('message','unknown error')}\n\nUse payment link below instead.",reply_markup=M([[B("💳 Pay Now",url=d2["data"]["authorization_url"])],[B("✅ I Have Paid - Verify Payment",callback_data=f"check_pay:{ref}")],[B("Back ⬅️",callback_data="wallet")]]))
                else: await msg.reply_text(f"❌ Could not create payment: {d.get('message') or d2.get('message')}",reply_markup=M([[B("Add Funds 💰",callback_data="add_funds")],[B("Back ⬅️",callback_data="wallet")]]))
        elif state=="search_logs":
            ctx.user_data["awaiting"]=None; rows=q("SELECT p.id,p.title,p.price,p.category FROM log_products p WHERE (lower(p.title) LIKE %s OR lower(p.category) LIKE %s) AND COALESCE(p.paused,FALSE)=FALSE ORDER BY p.id DESC",(f"%{t.lower()}%",f"%{t.lower()}%")); kb=[]
            for pid,title,price,cat in rows:
                if cat_paused(cat): continue
                cnt=q("SELECT COUNT(*) FROM log_stock WHERE product_id=%s AND status='available'",(pid,),1)[0]; kb.append([B(f"{title} - ₦{price:,} ({cnt} left)",callback_data=f"logprod:{pid}")])
            kb.append([B("Back ⬅️",callback_data="cat_logs")]); await msg.reply_text("Search Results:" if kb[:-1] else "No logs found.",reply_markup=M(kb))
        elif state=="search_country":
            ctx.user_data["awaiting"]=None; ctx.user_data["csearch"]=t; ctx.user_data["countries"]=await asyncio.to_thread(sim_countries)
            items=[(i,n) for i,(c,n) in enumerate(ctx.user_data["countries"]) if t.lower() in n.lower() or t.lower() in c.lower() or (t.lower()=="uk" and c.lower()=="england")]; kb,_,_=page_kb(items,0,"country:",8,None,"admin" if ctx.user_data.get("admin_price") else "home")
            await msg.reply_text("Select Country:",reply_markup=M(kb))
        elif state=="search_product":
            ctx.user_data["awaiting"]=None; ctx.user_data["psearch"]=t
            if "products" not in ctx.user_data and ctx.user_data.get("country_code"): ctx.user_data["products"]=await asyncio.to_thread(sim_products,ctx.user_data["country_code"])
            items=[(i,n) for i,(c,n) in enumerate(ctx.user_data.get("products",[])) if t.lower() in n.lower()]
            kb,_,_=page_kb(items,0,"product:",8,None,"buy_numbers"); await msg.reply_text("Select Platform:",reply_markup=M(kb))
        elif state=="search_bplat":
            ctx.user_data["awaiting"]=None; ctx.user_data["bpsearch"]=t; items=[(i,p) for i,p in enumerate(ctx.user_data["platforms"]) if t.lower() in p.lower()]
            kb,_,_=page_kb(items,0,"bplat:",8,None,"home"); await msg.reply_text("Select Platform:",reply_markup=M(kb))
        elif state=="search_bsvc":
            ctx.user_data["awaiting"]=None; ctx.user_data["bssearch"]=t; plat=ctx.user_data["platform"]
            svcs=[s for s in await asyncio.to_thread(boost_services) if platform_of(s)==plat and t.lower() in (s["name"]+" "+s["cat"]).lower()]; ctx.user_data["bsvcs"]=svcs
            items=[(i,f"{s['name']} | ₦{boost_price(s['rate'],1000):,}/1k | Min {s['min']} Max {s['max']}") for i,s in enumerate(svcs)]; kb,_,_=page_kb(items,0,"bsvc:",6,None,"boost")
            await msg.reply_text("Select Service:",reply_markup=M(kb))
        elif state=="boost_qty":
            s=ctx.user_data["bsvc"]
            if not t.isdigit() or not (s["min"]<=int(t)<=s["max"]): await msg.reply_text(f"Invalid quantity. Minimum: {s['min']:,}, Maximum: {s['max']:,}. Send quantity again:",reply_markup=M([[B("Back ⬅️",callback_data="back_bsvc")]])); return
            ctx.user_data["bqty"]=int(t); ctx.user_data["awaiting"]="boost_link"; await msg.reply_text(f"Quantity: {int(t):,}\nPrice: ₦{boost_price(s['rate'],int(t)):,}\n\nNow send the link/username:",reply_markup=M([[B("Back ⬅️",callback_data=f"bsvc:{ctx.user_data.get('bsvc_idx',0)}")]]))
        elif state=="boost_link":
            ctx.user_data["blink"]=t; ctx.user_data["awaiting"]=None; s=ctx.user_data["bsvc"]; qty=ctx.user_data["bqty"]
            await msg.reply_text(f"Confirm Order:\n\nPlatform: {ctx.user_data['platform']}\nService: {s['name']}\nLink: {t}\nQuantity: {qty:,}\nPrice: ₦{boost_price(s['rate'],qty):,}\nBalance: ₦{bal(u.id)[0]:,}",reply_markup=M([[B("✅ Confirm Order",callback_data="boost_confirm")],[B("Back ⬅️",callback_data=f"bsvc:{ctx.user_data.get('bsvc_idx',0)}")]]))
        elif state=="add_log" and is_admin(u):
            cat=re.search(r"Category:\s*(.+)",t,re.I).group(1).strip(); title=re.search(r"Title:\s*(.+)",t,re.I).group(1).strip(); price=int(re.search(r"Price:\s*(\d+)",t,re.I).group(1)); previews=re.findall(r"Preview:\s*(.+)",t,re.I)
            if not previews: raise ValueError("no preview")
            row=q("SELECT id FROM log_products WHERE category=%s AND title=%s",(cat,title),1)
            if row: pid=row[0]; q("UPDATE log_products SET price=%s,description=%s WHERE id=%s",(price,f"{title} - {cat}",pid))
            else: pid=q("INSERT INTO log_products(category,title,description,price) VALUES(%s,%s,%s,%s) RETURNING id",(cat,title,f"{title} - {cat}",price),1)[0]
            for pv in previews:
                profile,backend=[x.strip() for x in pv.split("|",1)] if "|" in pv else (pv,pv); q("INSERT INTO log_stock(product_id,profile_link,backend_details) VALUES(%s,%s,%s)",(pid,profile,backend))
            ctx.user_data["awaiting"]=None; cnt=q("SELECT COUNT(*) FROM log_stock WHERE product_id=%s AND status='available'",(pid,),1)[0]
            await msg.reply_text(f"✅ Log Added!\n\nCategory: {cat}\nTitle: {title}\nPrice: ₦{price:,}\nAdded: {len(previews)}\nTotal Left: {cnt}",reply_markup=M([[B("Manage Logs 🪵",callback_data="admin_view_logs")],[B("Add Another 🪵",callback_data="admin_add_log")],[B("Back ⬅️",callback_data="admin")]]))
        elif state in ("add_balance","remove_balance","edit_balance") and is_super(u):
            uid,amt=map(int,t.replace(",","").split()); ctx.user_data["awaiting"]=None
            if state=="add_balance": credit(uid,amt,"Admin credit")
            elif state=="remove_balance": q("UPDATE users SET balance=GREATEST(balance-%s,0) WHERE user_id=%s",(amt,uid)); tx(uid,-amt,"admin","Admin deduction")
            else: old=bal(uid)[0]; q("UPDATE users SET balance=%s WHERE user_id=%s",(amt,uid)); tx(uid,amt-old,"admin","Admin balance edit")
            await msg.reply_text(f"✅ Done. User {uid} balance: ₦{bal(uid)[0]:,}",reply_markup=back("manage_users"))
            try: await ctx.bot.send_message(uid,f"Your wallet balance is now ₦{bal(uid)[0]:,}.",reply_markup=M([[B("Wallet 💰",callback_data="wallet")],[B("Home 🏠",callback_data="home")]]))
            except: pass
        elif state=="bulk_balance" and is_super(u):
            ctx.user_data["awaiting"]=None; done=0
            for line in t.splitlines():
                p=line.replace(":"," ").replace(",","").split()
                if len(p)==2 and p[0].isdigit() and p[1].isdigit(): credit(int(p[0]),int(p[1]),"Bulk balance"); done+=1
            await msg.reply_text(f"✅ Bulk balance done for {done} users.",reply_markup=back("admin"))
        elif state=="check_balance" and is_admin(u):
            ctx.user_data["awaiting"]=None; uid=int(t); b,sp=bal(uid); await msg.reply_text(f"User {uid}\nBalance: ₦{b:,}\nSpent: ₦{sp:,}",reply_markup=back("manage_users"))
        elif state and state.startswith("set:") and is_super(u):
            q("INSERT INTO settings(key,value) VALUES(%s,%s) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value",(state[4:],t.replace(",",""))); ctx.user_data["awaiting"]=None; await msg.reply_text(f"✅ {state[4:]} set to {t}",reply_markup=back("admin_pricing"))
        elif state=="manual_price" and is_super(u):
            ctx.user_data["awaiting"]=None; price=int(t.replace(",",""))
            if price==0: q("DELETE FROM number_prices WHERE country_code=%s AND product_code=%s",(ctx.user_data["country_code"],ctx.user_data["product_code"]))
            else: q("INSERT INTO number_prices VALUES(%s,%s,%s,%s,%s) ON CONFLICT(country_code,product_code) DO UPDATE SET price=EXCLUDED.price",(ctx.user_data["country_code"],ctx.user_data["product_code"],ctx.user_data["country_name"],ctx.user_data["product_name"],price))
            await msg.reply_text("✅ Manual price updated.",reply_markup=M([[B("Set Number Price Manual 💲",callback_data="admin_num_price")],[B("Back ⬅️",callback_data="admin")]]))
        elif state=="admin_num_bulk" and is_super(u):
            ctx.user_data["awaiting"]=None; done=0
            for line in t.splitlines():
                p=[x.strip() for x in line.split("|")]
                if len(p)!=3: continue
                cm=[x for x in await asyncio.to_thread(sim_countries) if p[0].lower() in x[1].lower() or p[0].lower()==x[0].lower() or (p[0].lower()=="uk" and x[0].lower()=="england")]
                if not cm: continue
                pm=[x for x in await asyncio.to_thread(sim_products,cm[0][0]) if p[1].lower() in x[1].lower()]
                if not pm: continue
                if int(p[2].replace(",",""))==0: q("DELETE FROM number_prices WHERE country_code=%s AND product_code=%s",(cm[0][0],pm[0][0]))
                else: q("INSERT INTO number_prices VALUES(%s,%s,%s,%s,%s) ON CONFLICT(country_code,product_code) DO UPDATE SET price=EXCLUDED.price",(cm[0][0],pm[0][0],cm[0][1],pm[0][1],int(p[2].replace(",",""))))
                done+=1
            await msg.reply_text(f"✅ Updated {done} manual prices.",reply_markup=back("admin_num_price"))
        elif state in ("add_admin","remove_admin") and is_super(u):
            ctx.user_data["awaiting"]=None; name=t.replace("@","").lower()
            if state=="add_admin": q("INSERT INTO admins(username,added_by) VALUES(%s,%s) ON CONFLICT DO NOTHING",(name,u.username))
            else: q("DELETE FROM admins WHERE lower(username)=%s",(name,))
            await msg.reply_text("✅ Done.",reply_markup=back("manage_admins"))
        elif q("SELECT 1 FROM support_active WHERE user_id=%s",(u.id,),1): await forward_support(update,ctx)
        else: ctx.user_data["awaiting"]=None; await start(update,ctx)
    except Exception as e:
        print("TEXT ERROR",state,repr(e),flush=True); await msg.reply_text(f"❌ Error: {e}\nPlease check the format and try again.",reply_markup=home_btn())
def main():
    init(); threading.Thread(target=run_web,daemon=True).start(); print("Bot starting...",flush=True)
    app=Application.builder().token(TOKEN).concurrent_updates(True).build()
    app.add_handler(CommandHandler("start",start)); app.add_handler(CallbackQueryHandler(on_callback)); app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,on_text)); app.run_polling()
if __name__=="__main__": main()
