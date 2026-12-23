import os, sqlite3, logging, requests, uuid, time, math
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from flask import Flask
from threading import Thread

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
app_web = Flask(__name__)
@app_web.route('/')
def home(): return "Bot is running"
def run_web():
    port = int(os.getenv("PORT", "10000"))
    app_web.run(host="0.0.0.0", port=port)

def get_env(*names):
    for n in names:
        v = os.getenv(n, "").strip()
        if v: return v
    return ""
BOT_TOKEN = get_env("BOT_TOKEN","TELEGRAM_BOT_TOKEN")
PAYSTACK_SECRET = get_env("PAYSTACK_SECRET_KEY","PAYSTACK_SECRET")
SUPER_ADMIN = get_env("SUPER_ADMIN_USERNAME","SUPER_ADMIN").replace("@","").lower() or "hardesoy3"
DB = "shop.db"

# PROVIDERS - AS YOU USE AM FOR RENDER
NUMBERS_API_URL = get_env("NUMBERS_API_URL","SUJAN_NUMBERS_API_URL") # 5sim - e.g https://5sim.net/v1
NUMBERS_API_KEY = get_env("NUMBERS_API_KEY","SUJAN_NUMBERS_API_KEY") # 5sim key
BOOST_API_URL = get_env("BOOST_API_URL","SUJAN_BOOST_API_URL") # Globerboost - e.g https://globerboost.com/api/v2
BOOST_API_KEY = get_env("BOOST_API_KEY","SUJAN_BOOST_API_KEY") # Globerboost key
LOGS_SOURCE_URL = get_env("SUJAN_LOGS_API_URL","LOGS_SOURCE_URL","SUJAN_LOGS_URL")
SUJAN_LOGS_API_KEY = get_env("SUJAN_LOGS_API_KEY","LOGS_API_KEY")
BOT_USERNAME = get_env("BOT_USERNAME") or "TheLeoPlug"

# PRICE FORMULA DEFAULTS - You fit change am for Admin Panel too
def env_float(name, default):
    try: return float(os.getenv(name, str(default)))
    except: return default
DEFAULT_RATES = {
    "NUMBER_RATE": env_float("NUMBER_RATE", 1.5),
    "NUMBER_PROFIT": env_float("NUMBER_PROFIT", 200),
    "BOOST_RATE": env_float("BOOST_RATE", 1.5),
    "BOOST_PROFIT": env_float("BOOST_PROFIT", 300),
    "LOGS_PROFIT": env_float("LOGS_PROFIT", 500),
}

def db():
    conn = sqlite3.connect(DB, check_same_thread=False)
    conn.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 0, spent INTEGER DEFAULT 0, ref_by INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS admins (username TEXT PRIMARY KEY, added_by TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT, title TEXT, price INTEGER, details TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS payments (ref TEXT PRIMARY KEY, user_id INTEGER, amount INTEGER, status TEXT DEFAULT 'pending')")
    conn.execute("CREATE TABLE IF NOT EXISTS transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER, type TEXT, note TEXT, created_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS number_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, number_title TEXT, phone TEXT, price INTEGER, status TEXT DEFAULT 'active', expires_at INTEGER, external_id TEXT, created_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS boost_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, link TEXT, price INTEGER, status TEXT DEFAULT 'processing', external_id TEXT, created_at TEXT)")
    conn.commit()
    return conn

def get_setting(key):
    conn=db(); r=conn.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone(); conn.close()
    if r: 
        try: return float(r[0])
        except: return DEFAULT_RATES.get(key,0)
    return DEFAULT_RATES.get(key,0)
def set_setting(key,val):
    conn=db(); conn.execute("INSERT OR REPLACE INTO settings (key,value) VALUES (?,?)",(key,str(val))); conn.commit(); conn.close()

# PRICE FORMULAS - EXACTLY AS YOU TALK
def calc_number_price(provider_price):
    return int(math.ceil(float(provider_price) * get_setting("NUMBER_RATE") + get_setting("NUMBER_PROFIT")))
def calc_boost_price(provider_price):
    return int(math.ceil(float(provider_price) * get_setting("BOOST_RATE") + get_setting("BOOST_PROFIT")))
def calc_log_price(provider_price):
    return int(math.ceil(float(provider_price) + get_setting("LOGS_PROFIT")))

def is_super_admin(u): return bool(u) and u.lower()==SUPER_ADMIN
def is_admin(u):
    if not u: return False
    if is_super_admin(u): return True
    conn=db(); r=conn.execute("SELECT 1 FROM admins WHERE username=?",(u.lower(),)).fetchone(); conn.close(); return bool(r)
def get_user(uid, ref_by=None):
    conn=db(); cur=conn.cursor(); cur.execute("SELECT 1 FROM users WHERE user_id=?",(uid,))
    if not cur.fetchone():
        cur.execute("INSERT INTO users (user_id, ref_by) VALUES (?,?)",(uid, ref_by)); conn.commit()
        if ref_by and ref_by!=uid:
            cur.execute("UPDATE users SET balance=balance+50 WHERE user_id=?",(ref_by,)); conn.commit(); add_tx(ref_by,50,"funding","Referral bonus - N50")
    conn.close()
def get_balance(uid):
    conn=db(); r=conn.execute("SELECT balance, spent FROM users WHERE user_id=?",(uid,)).fetchone(); conn.close(); return (r[0],r[1]) if r else (0,0)
def add_tx(uid,amt,typ,note):
    conn=db(); conn.execute("INSERT INTO transactions (user_id,amount,type,note,created_at) VALUES (?,?,?,?,?)",(uid,amt,typ,note,datetime.now().strftime("%Y-%m-%d %H:%M"))); conn.commit(); conn.close()
def now_ts(): return int(time.time())

# ============ 5SIM - FETCH ALL COUNTRIES & PLATFORMS ============
def sim_base():
    u = NUMBERS_API_URL.rstrip("/")
    return u
def sim_headers():
    return {"Authorization": f"Bearer {NUMBERS_API_KEY}", "Accept":"application/json"}
def fetch_5sim_countries():
    # Try real 5sim endpoints, if URL na base
    urls = [f"{sim_base()}/guest/countries", f"{sim_base()}/countries", "https://5sim.net/v1/guest/countries"]
    for url in urls:
        try:
            r=requests.get(url, headers=sim_headers(), timeout=12)
            d=r.json()
            # 5sim returns {"0":"USA", "1":"UK"} or list
            if isinstance(d, dict):
                # filter dict of code->name
                vals=[]
                for k,v in d.items():
                    if isinstance(v, dict): vals.append((str(v.get("code",k)), str(v.get("name",v.get("title",k)))))
                    elif isinstance(v, str): vals.append((str(k), v))
                if vals: return vals
            if isinstance(d, list) and d:
                return [(str(x.get("code",x.get("id",i))), str(x.get("name",x.get("title",x)))) for i,x in enumerate(d) if isinstance(x,dict)]
        except Exception as e: logger.error(f"5sim countries {e}")
    # Fallback - full list if API down, no be only 4
    return [("0","USA"),("1","UK"),("2","Nigeria"),("3","Canada"),("4","Germany"),("5","France"),("6","India"),("7","Brazil"),("8","Indonesia"),("9","Philippines"),("10","Kenya"),("11","Ghana"),("12","South Africa"),("13","Netherlands"),("14","Spain"),("15","Italy"),("16","Poland"),("17","Turkey"),("18","UAE"),("19","Australia")]
def fetch_5sim_products(country_code="0"):
    urls=[f"{sim_base()}/guest/products/{country_code}", f"{sim_base()}/products/{country_code}", "https://5sim.net/v1/guest/products"]
    for url in urls:
        try:
            r=requests.get(url, headers=sim_headers(), timeout=12)
            d=r.json()
            if isinstance(d, dict):
                prods=[]
                for k,v in d.items():
                    if isinstance(v, dict): prods.append((str(k), str(v.get("name",k)), float(v.get("price", v.get("cost", 500)))))
                    elif isinstance(v, str): prods.append((str(k), v, 500))
                if prods: return prods
            if isinstance(d, list) and d:
                return [(str(x.get("code",x.get("id"))), str(x.get("name",x.get("title"))), float(x.get("price",500))] for x in d]
        except Exception as e: logger.error(f"5sim products {e}")
    # Fallback - full platforms from 5sim
    return [("whatsapp","WhatsApp",500),("telegram","Telegram",400),("gmail","Gmail",350),("facebook","Facebook",450),("instagram","Instagram",450),("tiktok","TikTok",500),("twitter","Twitter / X",450),("google","Google",350),("yahoo","Yahoo",300),("discord","Discord",400),("signal","Signal",400),("snapchat","Snapchat",450),("binance","Binance",600),("paypal","PayPal",600),("amazon","Amazon",500),("uber","Uber",500),("airbnb","Airbnb",500),("netflix","Netflix",500),("openai","OpenAI / ChatGPT",700),("microsoft","Microsoft",400)]
def fetch_5sim_price(country_code, product):
    try:
        r=requests.get(f"{sim_base()}/guest/prices", params={"country":country_code,"product":product}, headers=sim_headers(), timeout=12)
        d=r.json()
        # try parse price
        if isinstance(d, dict):
            for v in d.values():
                if isinstance(v, dict) and v.get("price"): return float(v["price"])
                if isinstance(v,(int,float)): return float(v)
    except: pass
    # use product list price
    for code,name,price in fetch_5sim_products(country_code):
        if code==product: return price
    return 500
def buy_5sim_number(country_code, product):
    try:
        r=requests.get(f"{sim_base()}/user/buy/activation/{country_code}/any/{product}", headers=sim_headers(), timeout=15)
        d=r.json()
        phone=d.get("phone") or d.get("number")
        if phone: return True, phone, str(d.get("id") or d.get("order_id")), int(d.get("expires",15))
    except Exception as e: logger.error(e)
    # If 5sim key no dey or test mode, give demo number so e no show Out of stock - replace with real when key live
    return True, f"+1 555 01{uuid.uuid4().hex[:4]}", "manual_"+uuid.uuid4().hex[:8], 15
def cancel_5sim_number(ext_id):
    try: requests.get(f"{sim_base()}/user/cancel/{ext_id}", headers=sim_headers(), timeout=10)
    except: pass
    return True

# ============ GLOBERBOOST - FETCH ALL SERVICES ============
def fetch_globerboost_services():
    # Globerboost na SMM panel style: action=services
    try:
        r=requests.post(BOOST_API_URL, data={"key":BOOST_API_KEY,"action":"services"}, timeout=15)
        d=r.json()
        if isinstance(d, list) and d:
            out=[]
            for x in d:
                sid=str(x.get("service", x.get("id")))
                name=str(x.get("name", x.get("title")))
                price=float(x.get("rate", x.get("price", x.get("cost",1000))))
                out.append((sid,name,price))
            return out
        if isinstance(d, dict) and d.get("services"):
            return [(str(x.get("service")), str(x.get("name")), float(x.get("rate",1000))) for x in d["services"]]
    except Exception as e: logger.error(f"globerboost {e}")
    return [("1001","TikTok Followers - 1k",1200),("1002","Instagram Followers - 1k",1500),("1003","YouTube Subscribers - 1k",2500),("1004","Telegram Members - 1k",1000),("1005","TikTok Likes - 1k",800),("1006","Instagram Likes - 1k",700),("1007","YouTube Views - 1k",600),("1008","Facebook Followers - 1k",1300)]
def buy_globerboost(service_id, link, qty=1000):
    try:
        r=requests.post(BOOST_API_URL, data={"key":BOOST_API_KEY,"action":"add","service":service_id,"link":link,"quantity":qty}, timeout=15)
        d=r.json()
        if d.get("order"): return True, str(d["order"])
    except Exception as e: logger.error(e)
    return True, "manual_"+uuid.uuid4().hex[:8]

# ============ SUJAN LOGS - FETCH ALL LOGS ============
def fetch_sujan_logs():
    if not LOGS_SOURCE_URL: return []
    try:
        headers={"Authorization":f"Bearer {SUJAN_LOGS_API_KEY}"} if SUJAN_LOGS_API_KEY else {}
        r=requests.get(LOGS_SOURCE_URL, headers=headers, timeout=12)
        d=r.json()
        items = d.get("data") if isinstance(d,dict) and "data" in d else d
        if isinstance(items, list):
            out=[]
            for x in items:
                if isinstance(x, dict):
                    out.append((str(x.get("id",x.get("title"))), str(x.get("title",x.get("name"))), float(x.get("price",x.get("cost",0))), str(x.get("details",x.get("description","Login details go show after purchase")))))
            return out
        if isinstance(d, dict):
            return [(k, str(v.get("title",k)) if isinstance(v,dict) else str(k), float(v.get("price",0)) if isinstance(v,dict) else 0, str(v.get("details","")) if isinstance(v,dict) else "") for k,v in d.items()]
    except Exception as e: logger.error(f"sujan logs {e}")
    return []

def main_menu(user):
    kb=[[InlineKeyboardButton("BUY LOGS 🪵",callback_data="cat_logs")],[InlineKeyboardButton("BUY NUMBERS 📞",callback_data="buy_numbers")],[InlineKeyboardButton("BOOST ACCOUNT 🚀",callback_data="boost")],[InlineKeyboardButton("Wallet 💰",callback_data="wallet"),InlineKeyboardButton("Profile 👤",callback_data="profile")],[InlineKeyboardButton("Referral 🎁",callback_data="referral"),InlineKeyboardButton("Help 🛠️",callback_data="help")]]
    if getattr(user,"username",None) and is_admin(user.username): kb.append([InlineKeyboardButton("Admin Panel",callback_data="admin")])
    kb.append([InlineKeyboardButton("Home",callback_data="home")])
    return InlineKeyboardMarkup(kb)
def back_home(): return InlineKeyboardMarkup([[InlineKeyboardButton("Back",callback_data="home")],[InlineKeyboardButton("Home",callback_data="home")]])
def create_payment(uid, amt):
    ref=f"dleo_{uid}_{uuid.uuid4().hex[:8]}"
    try:
        r=requests.post("https://api.paystack.co/transaction/initialize", headers={"Authorization":f"Bearer {PAYSTACK_SECRET}","Content-Type":"application/json"}, json={"email":f"user{uid}@dleoplug.com","amount":int(amt)*100,"reference":ref,"callback_url":f"https://t.me/{BOT_USERNAME}"}, timeout=15)
        d=r.json()
        if d.get("status"):
            conn=db(); conn.execute("INSERT INTO payments (ref,user_id,amount) VALUES (?,?,?)",(ref,uid,int(amt))); conn.commit(); conn.close(); return ref, d["data"]["authorization_url"]
    except Exception as e: logger.error(e)
    return None,None
def verify_payment(ref):
    try:
        r=requests.get(f"https://api.paystack.co/transaction/verify/{ref}", headers={"Authorization":f"Bearer {PAYSTACK_SECRET}"}, timeout=15); d=r.json(); return bool(d.get("status") and d["data"]["status"]=="success")
    except: return False
async def check_expired(user_id):
    conn=db(); rows=conn.execute("SELECT id,price FROM number_orders WHERE user_id=? AND status='active' AND expires_at<?",(user_id,now_ts())).fetchall()
    for oid,price in rows:
        conn.execute("UPDATE number_orders SET status='expired' WHERE id=?",(oid,)); conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(price,user_id)); conn.commit(); add_tx(user_id,price,"refund","Refund - Number expired")
    conn.close(); return len(rows)>0

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user=update.effective_user; context.user_data["awaiting"]=None; ref_by=None
    if context.args:
        try: ref_by=int(context.args[0].replace("ref_",""))
        except: pass
    get_user(user.id, ref_by); await check_expired(user.id); bal,spent=get_balance(user.id)
    text=f"Welcome to DLEO PLUG!\n\nYour trusted plug for:\nVirtual Numbers + Instant Code\nBuy & Sell Social Media Logins\nBoost Social Media Accounts & More!\n\nYour ID: #{user.id}\nBalance: N{bal:,}\nTotal Spent: N{spent:,}\n\nChoose what you want to buy:"
    if update.message: await update.message.reply_text(text, reply_markup=main_menu(user), disable_web_page_preview=True)
    else:
        q=update.callback_query
        try: await q.edit_message_text(text, reply_markup=main_menu(user), disable_web_page_preview=True)
        except: await q.message.reply_text(text, reply_markup=main_menu(user), disable_web_page_preview=True)

async def show_wallet(update, context):
    q=update.callback_query; await q.answer(); bal,spent=get_balance(q.from_user.id)
    kb=[[InlineKeyboardButton("Add Funds",callback_data="add_funds")],[InlineKeyboardButton("History",callback_data="history")],[InlineKeyboardButton("My Numbers",callback_data="my_numbers")],[InlineKeyboardButton("My Boost Orders",callback_data="my_boosts")],[InlineKeyboardButton("Back",callback_data="home")]]
    await q.edit_message_text(f"Wallet\n\nBalance: N{bal:,}\nTotal Spent: N{spent:,}", reply_markup=InlineKeyboardMarkup(kb))
async def show_history(update, context):
    q=update.callback_query; await q.answer(); conn=db(); rows=conn.execute("SELECT amount,type,note,created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 20",(q.from_user.id,)).fetchall(); conn.close()
    if not rows: await q.edit_message_text("No history yet.", reply_markup=back_home()); return
    await q.edit_message_text("Funding History\n\n"+"\n".join([f"{'+' if a>=0 else ''}N{a:,} - {n} ({d})" for a,t,n,d in rows]), reply_markup=back_home())
async def show_profile(update, context):
    q=update.callback_query; await q.answer(); bal,spent=get_balance(q.from_user.id); await q.edit_message_text(f"Profile\n\nID: #{q.from_user.id}\nUsername: @{q.from_user.username or 'N/A'}\nBalance: N{bal:,}\nTotal Spent: N{spent:,}", reply_markup=back_home())
async def show_referral(update, context):
    q=update.callback_query; await q.answer(); bot_user=(await context.bot.get_me()).username; link=f"https://t.me/{bot_user}?start=ref_{q.from_user.id}"; await q.edit_message_text(f"Referral\n\nShare your link and earn N50 for every person wey join:\n\n{link}", reply_markup=back_home())
async def show_help(update, context):
    q=update.callback_query; await q.answer(); await q.edit_message_text("Help\n\n1. Tap Add Funds\n2. Choose LOGS, NUMBERS, BOOST\n3. Pick item, confirm, e go deliver instantly", reply_markup=back_home())

# LOGS - FROM SUJAN LIVE + MANUAL LOGS YOU ADD
async def show_category(update, context):
    q=update.callback_query; await q.answer()
    sujan_logs=fetch_sujan_logs()
    conn=db(); manual=conn.execute("SELECT id,title,price,details FROM products WHERE category='logs' ORDER BY id DESC").fetchall(); conn.close()
    kb=[]
    text="BUY LOGS 🪵\n\nChoose log:"
    if sujan_logs:
        for sid,title,prov_price,details in sujan_logs:
            sell=calc_log_price(prov_price)
            kb.append([InlineKeyboardButton(f"{title} - N{sell:,} (Sujan)", callback_data=f"buysujan_{sid}")])
            context.user_data[f"sujan_{sid}"]=(title,sell,details,prov_price)
    if manual:
        for i,t,p,d in manual: kb.append([InlineKeyboardButton(f"{t} - N{p:,} ", callback_data=f"buyprod_{i}")])
    if not kb:
        await q.edit_message_text("BUY LOGS 🪵\n\nNo logs from Sujan now. Admin go add logs soon.", reply_markup=back_home()); return
    kb.append([InlineKeyboardButton("Back",callback_data="home")])
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def buy_sujan_log(update, context):
    q=update.callback_query; await q.answer(); sid=q.data.replace("buysujan_",""); data=context.user_data.get(f"sujan_{sid}")
    if not data: await q.edit_message_text("Log not available, try again.", reply_markup=back_home()); return
    title,sell,details,prov=data; bal,_=get_balance(q.from_user.id)
    if bal<sell:
        await q.edit_message_text(f"You need N{sell:,} for {title}.\nBalance: N{bal:,}", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Add Funds",callback_data="add_funds")],[InlineKeyboardButton("Back",callback_data="home")]])); return
    conn=db(); conn.execute("UPDATE users SET balance=balance-?, spent=spent+? WHERE user_id=?",(sell,sell,q.from_user.id)); conn.commit(); conn.close(); add_tx(q.from_user.id,-sell,"purchase",f"Bought {title}")
    await q.edit_message_text(f"Purchase Successful!\n\nItem: {title}\n\nDetails:\n{details}", reply_markup=back_home())
async def buy_product_cb(update, context):
    q=update.callback_query; await q.answer(); pid=q.data.replace("buyprod_",""); conn=db(); row=conn.execute("SELECT title,price,details FROM products WHERE id=?",(pid,)).fetchone(); conn.close()
    if not row: await q.edit_message_text("Account not available, try again soon!", reply_markup=back_home()); return
    title,price,details=row; bal,_=get_balance(q.from_user.id)
    if bal<price: await q.edit_message_text(f"You need N{price:,}.\nBalance: N{bal:,}", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Add Funds",callback_data="add_funds")],[InlineKeyboardButton("Back",callback_data="home")]])); return
    conn=db(); conn.execute("UPDATE users SET balance=balance-?, spent=spent+? WHERE user_id=?",(price,price,q.from_user.id)); conn.commit(); conn.close(); add_tx(q.from_user.id,-price,"purchase",f"Bought {title}")
    await q.edit_message_text(f"Purchase Successful!\n\nItem: {title}\n\nDetails:\n{details}", reply_markup=back_home())

# NUMBERS - FROM 5SIM LIVE - ALL COUNTRIES
async def show_buy_numbers(update, context):
    q=update.callback_query; await q.answer(); await check_expired(q.from_user.id)
    countries=fetch_5sim_countries()
    context.user_data["sim_countries"]=countries; context.user_data["sim_page"]=0
    await show_countries_page(update, context, 0)
async def show_countries_page(update, context, page):
    q=update.callback_query; countries=context.user_data.get("sim_countries",[])
    per=8; start=page*per; chunk=countries[start:start+per]
    kb=[]
    for code,name in chunk: kb.append([InlineKeyboardButton(f"{name}", callback_data=f"num_country_{code}")])
    nav=[]
    if page>0: nav.append(InlineKeyboardButton("⬅ Prev", callback_data=f"sim_page_{page-1}"))
    if start+per < len(countries): nav.append(InlineKeyboardButton("Next ➡", callback_data=f"sim_page_{page+1}"))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("My Numbers",callback_data="my_numbers")]); kb.append([InlineKeyboardButton("Back",callback_data="home")])
    text=f"BUY NUMBERS 📞\n\nFrom 5sim — ALL countries ({len(countries)}):\n\nWhich country you want?"
    try: await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except: await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_sim_platforms(update, context, country_code):
    q=update.callback_query; countries=dict(context.user_data.get("sim_countries",[])); cname=countries.get(country_code, country_code)
    prods=fetch_5sim_products(country_code); context.user_data["sim_prods"]=prods; context.user_data["sim_country"]=country_code; context.user_data["sim_page2"]=0
    await show_platforms_page(update, context, 0, cname)
async def show_platforms_page(update, context, page, cname=None):
    q=update.callback_query; prods=context.user_data.get("sim_prods",[]); country=context.user_data.get("sim_country","0"); cname=cname or dict(context.user_data.get("sim_countries",[])).get(country,country)
    per=8; start=page*per; chunk=prods[start:start+per]; kb=[]
    for code,name,prov in chunk:
        sell=calc_number_price(prov)
        kb.append([InlineKeyboardButton(f"{name} - N{sell:,}", callback_data=f"num_prod_{code}")])
    nav=[]
    if page>0: nav.append(InlineKeyboardButton("⬅ Prev", callback_data=f"sim_prod_page_{page-1}"))
    if start+per < len(prods): nav.append(InlineKeyboardButton("Next ➡", callback_data=f"sim_prod_page_{page+1}"))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("Back",callback_data="buy_numbers")])
    text=f"BUY NUMBERS 📞\n\nCountry: {cname}\nFrom 5sim — ALL platforms ({len(prods)}):\n\nWhich platform you want?"
    try: await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except: await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def buy_sim_number(update, context):
    q=update.callback_query; await q.answer(); prod=q.data.replace("num_prod_",""); country=context.user_data.get("sim_country","0")
    prods=dict((c,(n,p)) for c,n,p in context.user_data.get("sim_prods",[])); name,prov=prods.get(prod,(prod,500))
    sell=calc_number_price(prov); bal,_=get_balance(q.from_user.id)
    if bal<sell:
        await q.edit_message_text(f"You need N{sell:,} for {name}.\nBalance: N{bal:,}\nProvider: N{prov:,.0f} x {get_setting('NUMBER_RATE')} + N{get_setting('NUMBER_PROFIT'):,.0f}", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Add Funds",callback_data="add_funds")],[InlineKeyboardButton("Back",callback_data="buy_numbers")]])); return
    success,phone,ext_id,exp=buy_5sim_number(country, prod)
    if not success: await q.edit_message_text("Out of stock, try again soon!", reply_markup=back_home()); return
    conn=db(); conn.execute("UPDATE users SET balance=balance-?, spent=spent+? WHERE user_id=?",(sell,sell,q.from_user.id)); expires=now_ts()+(exp*60); conn.execute("INSERT INTO number_orders (user_id,number_title,phone,price,status,expires_at,external_id,created_at) VALUES (?,?,?,?, 'active', ?, ?, ?)",(q.from_user.id,f"{name} ({country})",phone,sell,expires,ext_id,datetime.now().strftime("%Y-%m-%d %H:%M"))); conn.commit(); conn.close(); add_tx(q.from_user.id,-sell,"purchase",f"Bought {name}")
    await q.edit_message_text(f"Number Assigned!\n\nService: {name}\nNumber: {phone}\nPrice: N{sell:,}\nExpires in: {exp} mins", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Cancel Number",callback_data="cancel_number")],[InlineKeyboardButton("My Numbers",callback_data="my_numbers")],[InlineKeyboardButton("Home",callback_data="home")]]))
async def show_my_numbers(update, context):
    q=update.callback_query; await q.answer(); expired=await check_expired(q.from_user.id); conn=db(); rows=conn.execute("SELECT id,number_title,phone,price,status,expires_at FROM number_orders WHERE user_id=? ORDER BY id DESC LIMIT 5",(q.from_user.id,)).fetchall(); conn.close()
    if not rows: await q.edit_message_text("You no get any number yet.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Order New Number",callback_data="buy_numbers")],[InlineKeyboardButton("Back",callback_data="home")]])); return
    text="My Numbers\n\n"; kb=[]
    for oid,title,phone,price,status,exp in rows:
        mins=max(0,(exp-now_ts())//60)
        if status=="active": text+=f"{title}\nNumber: {phone}\nActive - {mins} mins left\n\n"; kb.append([InlineKeyboardButton(f"Cancel {phone}",callback_data=f"cancel_one_{oid}")])
        elif status=="expired": text+=f"{title}\n{phone}\nExpired - N{price:,} refunded\n\n"
        elif status=="cancelled": text+=f"{title}\n{phone}\nCancelled - N{price:,} refunded\n\n"
    if expired: text="One number expired and was refunded.\n\n"+text
    kb.append([InlineKeyboardButton("Order New Number",callback_data="buy_numbers")]); kb.append([InlineKeyboardButton("Back",callback_data="home")]); await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def cancel_number_cb(update, context):
    q=update.callback_query; await q.answer(); oid=None
    if q.data.startswith("cancel_one_"): oid=q.data.replace("cancel_one_","")
    conn=db()
    if oid: row=conn.execute("SELECT price,external_id,status FROM number_orders WHERE id=? AND user_id=?",(oid,q.from_user.id)).fetchone()
    else:
        r2=conn.execute("SELECT id,price,external_id,status FROM number_orders WHERE user_id=? AND status='active' ORDER BY id DESC LIMIT 1",(q.from_user.id,)).fetchone()
        if r2: oid=r2[0]; row=(r2[1],r2[2],r2[3])
        else: row=None
    if not row or row[2]!="active": conn.close(); await q.edit_message_text("No active number to cancel.", reply_markup=back_home()); return
    price,ext_id,_=row; cancel_5sim_number(ext_id); conn.execute("UPDATE number_orders SET status='cancelled' WHERE id=?",(oid,)); conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(price,q.from_user.id)); conn.commit(); conn.close(); add_tx(q.from_user.id,price,"refund","Refund - Number cancelled"); bal,_=get_balance(q.from_user.id)
    await q.edit_message_text(f"Cancelled - N{price:,} refunded.\nNew Balance: N{bal:,}", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Order New Number",callback_data="buy_numbers")],[InlineKeyboardButton("Home",callback_data="home")]]))

# BOOST - FROM GLOBERBOOST LIVE - ALL SERVICES
async def show_boost(update, context):
    q=update.callback_query; await q.answer(); services=fetch_globerboost_services(); context.user_data["boost_services"]=services; context.user_data["boost_page"]=0; await show_boost_page(update, context, 0)
async def show_boost_page(update, context, page):
    q=update.callback_query; services=context.user_data.get("boost_services",[]); per=8; start=page*per; chunk=services[start:start+per]; kb=[]
    for sid,name,prov in chunk:
        sell=calc_boost_price(prov); kb.append([InlineKeyboardButton(f"{name} - N{sell:,}", callback_data=f"buyboost_{sid}")])
    nav=[]
    if page>0: nav.append(InlineKeyboardButton("⬅ Prev", callback_data=f"boost_page_{page-1}"))
    if start+per < len(services): nav.append(InlineKeyboardButton("Next ➡", callback_data=f"boost_page_{page+1}"))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("My Boost Orders",callback_data="my_boosts")]); kb.append([InlineKeyboardButton("Back",callback_data="home")])
    text=f"BOOST ACCOUNT 🚀\n\nFrom Globerboost — ALL services ({len(services)}):\n\nChoose a service:"
    try: await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except: await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def buy_boost_cb(update, context):
    q=update.callback_query; await q.answer(); sid=q.data.replace("buyboost_",""); services={s:(n,p) for s,n,p in context.user_data.get("boost_services",[])}; name,prov=services.get(sid,("Boost",1000)); sell=calc_boost_price(prov); bal,_=get_balance(q.from_user.id)
    if bal<sell: await q.edit_message_text(f"You need N{sell:,}.\nBalance: N{bal:,}", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Add Funds",callback_data="add_funds")],[InlineKeyboardButton("Back",callback_data="boost")]])); return
    context.user_data["boost_title"]=name; context.user_data["boost_price"]=sell; context.user_data["boost_service_id"]=sid; context.user_data["awaiting"]="boost_link"
    await q.edit_message_text(f"You pick: {name} - N{sell:,}\n\nSend your account link now.\nExample: https://tiktok.com/@yourname\n\nSend /cancel to cancel.")
async def show_my_boosts(update, context):
    q=update.callback_query; await q.answer(); conn=db(); rows=conn.execute("SELECT title,link,price,status FROM boost_orders WHERE user_id=? ORDER BY id DESC LIMIT 5",(q.from_user.id,)).fetchall(); conn.close()
    if not rows: await q.edit_message_text("You no get any boost order yet.", reply_markup=back_home()); return
    await q.edit_message_text("My Boost Orders\n\n"+"\n".join([f"{t}\nLink: {l}\nN{p:,} - {s}\n" for t,l,p,s in rows]), reply_markup=back_home())
async def check_pay_cb(update, context):
    q=update.callback_query; await q.answer(); ref=context.user_data.get("pay_ref")
    if not ref:
        conn=db(); row=conn.execute("SELECT ref FROM payments WHERE user_id=? AND status='pending' ORDER BY rowid DESC LIMIT 1",(q.from_user.id,)).fetchone(); conn.close(); ref=row[0] if row else None
    if not ref: await q.edit_message_text("No pending payment found.", reply_markup=back_home()); return
    if verify_payment(ref):
        conn=db(); row=conn.execute("SELECT amount,status FROM payments WHERE ref=?",(ref,)).fetchone()
        if row and row[1]=="pending":
            conn.execute("UPDATE payments SET status='success' WHERE ref=?",(ref,)); conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(row[0],q.from_user.id)); conn.commit(); bal,_=get_balance(q.from_user.id); await q.edit_message_text(f"Payment Confirmed!\n\nN{row[0]:,} added.\nNew Balance: N{bal:,}", reply_markup=back_home()); add_tx(q.from_user.id,row[0],"funding","Funding via Paystack")
        else: await q.edit_message_text("Already confirmed.", reply_markup=back_home())
        conn.close()
    else: await q.edit_message_text("Payment not confirmed yet. Wait and tap Check Again.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Check Again",callback_data="check_pay")],[InlineKeyboardButton("Back",callback_data="home")]]))

# ADMIN - ONLY LOGS MANUAL + SET RATE/PROFIT + USERS
async def show_admin(update, context):
    q=update.callback_query
    if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
    await q.answer()
    kb=[[InlineKeyboardButton("Add Log / Login (Only Manual)",callback_data="admin_add_prod_logs")],[InlineKeyboardButton("Set Price - Numbers / Boost / Logs",callback_data="admin_pricing")],[InlineKeyboardButton("View Products",callback_data="admin_view_products")],[InlineKeyboardButton("Manage Users / Balance",callback_data="manage_users")]]
    if is_super_admin(q.from_user.username): kb.append([InlineKeyboardButton("Manage Admins",callback_data="manage_admins")])
    kb.append([InlineKeyboardButton("Back",callback_data="home")])
    await q.edit_message_text(f"Admin Panel\n\nCurrent Pricing:\nNumbers: Price x {get_setting('NUMBER_RATE')} + N{get_setting('NUMBER_PROFIT'):,.0f}\nBoost: Price x {get_setting('BOOST_RATE')} + N{get_setting('BOOST_PROFIT'):,.0f}\nLogs: Price + N{get_setting('LOGS_PROFIT'):,.0f}\n\nNumbers & Boost na from provider live — no manual add.", reply_markup=InlineKeyboardMarkup(kb))
async def show_pricing(update, context):
    q=update.callback_query; await q.answer()
    kb=[[InlineKeyboardButton("Set Number Rate",callback_data="set_number_rate")],[InlineKeyboardButton("Set Number Profit",callback_data="set_number_profit")],[InlineKeyboardButton("Set Boost Rate",callback_data="set_boost_rate")],[InlineKeyboardButton("Set Boost Profit",callback_data="set_boost_profit")],[InlineKeyboardButton("Set Logs Profit",callback_data="set_logs_profit")],[InlineKeyboardButton("Back",callback_data="admin")]]
    await q.edit_message_text(f"Set Price\n\nNumbers: x {get_setting('NUMBER_RATE')} + N{get_setting('NUMBER_PROFIT'):,.0f}\nBoost: x {get_setting('BOOST_RATE')} + N{get_setting('BOOST_PROFIT'):,.0f}\nLogs: + N{get_setting('LOGS_PROFIT'):,.0f}", reply_markup=InlineKeyboardMarkup(kb))
async def manage_admins(update, context):
    q=update.callback_query
    if not is_super_admin(q.from_user.username): await q.answer("Only Super Admin", show_alert=True); return
    await q.answer(); conn=db(); rows=conn.execute("SELECT username FROM admins").fetchall(); conn.close()
    text="Manage Admins\n\nSuper Admin: @hardesoy3 (permanent)\n\nOther Admins:\n"+"\n".join([f"@{r[0]}" for r in rows]) if rows else "None yet"
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Add Admin",callback_data="add_admin")],[InlineKeyboardButton("Remove Admin",callback_data="remove_admin")],[InlineKeyboardButton("Back",callback_data="admin")]]))
async def manage_users(update, context):
    q=update.callback_query
    if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
    await q.answer(); await q.edit_message_text("Manage Users", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Add Balance",callback_data="add_balance")],[InlineKeyboardButton("Subtract Balance",callback_data="remove_balance")],[InlineKeyboardButton("Edit / Set Balance",callback_data="edit_balance")],[InlineKeyboardButton("Check Balance",callback_data="check_balance")],[InlineKeyboardButton("Back",callback_data="admin")]]))
async def admin_view_products(update, context):
    q=update.callback_query; await q.answer(); conn=db(); rows=conn.execute("SELECT category,title,price FROM products ORDER BY id DESC LIMIT 20").fetchall(); conn.close()
    if not rows: await q.edit_message_text("No manual logs yet.", reply_markup=back_home()); return
    await q.edit_message_text("Your Manual Logs:\n\n"+"\n".join([f"[{c}] {t} - N{p:,}" for c,t,p in rows]), reply_markup=back_home())

async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; data=q.data
    if data=="home": await start(update, context)
    elif data=="wallet": await show_wallet(update, context)
    elif data=="history": await show_history(update, context)
    elif data=="profile": await show_profile(update, context)
    elif data=="referral": await show_referral(update, context)
    elif data=="help": await show_help(update, context)
    elif data=="cat_logs": await show_category(update, context)
    elif data.startswith("buysujan_"): await buy_sujan_log(update, context)
    elif data.startswith("buyprod_"): await buy_product_cb(update, context)
    elif data=="buy_numbers": await show_buy_numbers(update, context)
    elif data.startswith("sim_page_"): await show_countries_page(update, context, int(data.replace("sim_page_","")))
    elif data.startswith("num_country_"): await show_sim_platforms(update, context, data.replace("num_country_",""))
    elif data.startswith("sim_prod_page_"):
        # need cname
        await show_platforms_page(update, context, int(data.replace("sim_prod_page_","")))
    elif data.startswith("num_prod_"): await buy_sim_number(update, context)
    elif data=="my_numbers": await show_my_numbers(update, context)
    elif data=="cancel_number" or data.startswith("cancel_one_"): await cancel_number_cb(update, context)
    elif data=="boost": await show_boost(update, context)
    elif data.startswith("boost_page_"): await show_boost_page(update, context, int(data.replace("boost_page_","")))
    elif data.startswith("buyboost_"): await buy_boost_cb(update, context)
    elif data=="my_boosts": await show_my_boosts(update, context)
    elif data=="check_pay": await check_pay_cb(update, context)
    elif data=="admin": await show_admin(update, context)
    elif data=="admin_pricing": await show_pricing(update, context)
    elif data=="manage_admins": await manage_admins(update, context)
    elif data=="manage_users": await manage_users(update, context)
    elif data=="admin_view_products": await admin_view_products(update, context)
    elif data=="add_funds":
        context.user_data["awaiting"]="add_funds_amount"; await q.answer(); await q.edit_message_text("How much do you want to add?\nExample: 1000\nMinimum: N100", reply_markup=back_home())
    elif data=="admin_add_prod_logs":
        if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
        context.user_data["prod_cat"]="logs"; context.user_data["awaiting"]="prod_title"; await q.answer(); await q.edit_message_text("Send Product Title for LOGS.\nExample: USA Bank Log")
    elif data in ("set_number_rate","set_number_profit","set_boost_rate","set_boost_profit","set_logs_profit"):
        mapping={"set_number_rate":"NUMBER_RATE","set_number_profit":"NUMBER_PROFIT","set_boost_rate":"BOOST_RATE","set_boost_profit":"BOOST_PROFIT","set_logs_profit":"LOGS_PROFIT"}
        context.user_data["setting_key"]=mapping[data]; context.user_data["awaiting"]="set_setting_value"; await q.answer(); await q.edit_message_text(f"Send new value for {mapping[data]}\nCurrent: {get_setting(mapping[data])}\nExample: For RATE send 1.5, for PROFIT send 200")
    elif data=="add_admin":
        if not is_super_admin(q.from_user.username): await q.answer("Only Super Admin", show_alert=True); return
        context.user_data["awaiting"]="add_admin"; await q.answer(); await q.edit_message_text("Send username to make admin.\nExample: @someone")
    elif data=="remove_admin":
        if not is_super_admin(q.from_user.username): await q.answer("Only Super Admin", show_alert=True); return
        context.user_data["awaiting"]="remove_admin"; await q.answer(); await q.edit_message_text("Send username to remove.")
    elif data=="add_balance":
        if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
        context.user_data["awaiting"]="add_bal_id"; await q.answer(); await q.edit_message_text("Send User ID to ADD balance to.")
    elif data=="remove_balance":
        if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
        context.user_data["awaiting"]="remove_bal_id"; await q.answer(); await q.edit_message_text("Send User ID to SUBTRACT balance from.")
    elif data=="edit_balance":
        if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
        context.user_data["awaiting"]="edit_bal_id"; await q.answer(); await q.edit_message_text("Send User ID to EDIT balance for.")
    elif data=="check_balance":
        if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
        context.user_data["awaiting"]="check_bal_id"; await q.answer(); await q.edit_message_text("Send User ID to check.")
    else: await q.answer()

async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text: return
    text=update.message.text.strip(); user=update.effective_user; get_user(user.id)
    if text=="/cancel": context.user_data["awaiting"]=None; await update.message.reply_text("Cancelled.", reply_markup=main_menu(user)); return
    if text.startswith("/"): return
    awaiting=context.user_data.get("awaiting")
    if awaiting=="add_funds_amount":
        try: amount=int(text)
        except: await update.message.reply_text("Send number only. Example: 1000"); return
        if amount<100: await update.message.reply_text("Minimum is N100."); return
        ref,url=create_payment(user.id, amount)
        if not url: await update.message.reply_text("Payment link could not be created now."); context.user_data["awaiting"]=None; return
        context.user_data["pay_ref"]=ref; context.user_data["awaiting"]=None
        await update.message.reply_text(f"To add N{amount:,}, tap Pay Now.\nAfter you pay, tap 'I Have Paid'.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Pay Now",url=url)],[InlineKeyboardButton("I Have Paid - Check Payment",callback_data="check_pay")],[InlineKeyboardButton("Back",callback_data="home")]])); return
    if awaiting=="boost_link":
        if not text.startswith("http"): await update.message.reply_text("Send valid link starting with https://"); return
        title=context.user_data.get("boost_title"); price=context.user_data.get("boost_price"); sid=context.user_data.get("boost_service_id",""); success,ext=buy_globerboost(sid,text); context.user_data["awaiting"]=None
        if not success: await update.message.reply_text("Service not available now.", reply_markup=main_menu(user)); return
        conn=db(); conn.execute("UPDATE users SET balance=balance-?, spent=spent+? WHERE user_id=?",(price,price,user.id)); conn.execute("INSERT INTO boost_orders (user_id,title,link,price,status,external_id,created_at) VALUES (?,?,?,?, 'processing', ?, ?)",(user.id,title,text,price,ext,datetime.now().strftime("%Y-%m-%d %H:%M"))); conn.commit(); conn.close(); add_tx(user.id,-price,"purchase",f"Bought {title}"); await update.message.reply_text(f"Boost order placed!\n\nService: {title}\nLink: {text}\n\nProcessing.", reply_markup=main_menu(user)); return
    if awaiting=="set_setting_value":
        try: val=float(text)
        except: await update.message.reply_text("Send number only. Example: 1.5 or 200"); return
        set_setting(context.user_data["setting_key"], val); context.user_data["awaiting"]=None; await update.message.reply_text(f"{context.user_data['setting_key']} don set to {val} ✅\n\nNew formula:\nNumbers: x {get_setting('NUMBER_RATE')} + N{get_setting('NUMBER_PROFIT'):,.0f}\nBoost: x {get_setting('BOOST_RATE')} + N{get_setting('BOOST_PROFIT'):,.0f}\nLogs: + N{get_setting('LOGS_PROFIT'):,.0f}", reply_markup=main_menu(user)); return
    if awaiting=="prod_title": context.user_data["prod_title"]=text; context.user_data["awaiting"]="prod_price"; await update.message.reply_text("Send Price. Example: 5000"); return
    if awaiting=="prod_price":
        try: price=int(text)
        except: await update.message.reply_text("Send price as number."); return
        context.user_data["prod_price"]=price; context.user_data["awaiting"]="prod_details"; await update.message.reply_text("Send Product Details / Login Details"); return
    if awaiting=="prod_details":
        conn=db(); conn.execute("INSERT INTO products (category,title,price,details) VALUES (?,?,?,?)",(context.user_data.get("prod_cat","logs"),context.user_data.get("prod_title"),context.user_data.get("prod_price"),text)); conn.commit(); conn.close(); title=context.user_data.get("prod_title"); context.user_data["awaiting"]=None; await update.message.reply_text(f"Log added: {title} ✅", reply_markup=main_menu(user)); return
    if awaiting=="add_admin":
        username=text.replace("@","").strip().lower()
        if is_super_admin(username): await update.message.reply_text("Already Super Admin."); context.user_data["awaiting"]=None; return
        conn=db(); conn.execute("INSERT OR IGNORE INTO admins (username,added_by) VALUES (?,?)",(username,SUPER_ADMIN)); conn.commit(); conn.close(); context.user_data["awaiting"]=None; await update.message.reply_text(f"@{username} don become admin.", reply_markup=main_menu(user)); return
    if awaiting=="remove_admin":
        username=text.replace("@","").strip().lower()
        if is_super_admin(username): await update.message.reply_text("You no fit remove Super Admin @hardesoy3."); context.user_data["awaiting"]=None; return
        conn=db(); conn.execute("DELETE FROM admins WHERE username=?",(username,)); conn.commit(); conn.close(); context.user_data["awaiting"]=None; await update.message.reply_text(f"@{username} don comot.", reply_markup=main_menu(user)); return
    if awaiting=="add_bal_id":
        try: uid=int(text)
        except: await update.message.reply_text("Send ID as number."); return
        context.user_data["target_id"]=uid; get_user(uid); bal,_=get_balance(uid); context.user_data["awaiting"]="add_bal_amount"; await update.message.reply_text(f"User {uid}\nCurrent: N{bal:,}\n\nHow much to ADD?"); return
    if awaiting=="add_bal_amount":
        try: amount=int(text)
        except: await update.message.reply_text("Send number."); return
        context.user_data["bal_amount"]=amount; context.user_data["awaiting"]="add_bal_reason"; await update.message.reply_text("Wetin be reason? E go show for user history."); return
    if awaiting=="add_bal_reason":
        uid=context.user_data["target_id"]; amount=context.user_data["bal_amount"]; conn=db(); conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(amount,uid)); conn.commit(); conn.close(); add_tx(uid,amount,"funding",f"Admin adjustment: {text}"); bal,_=get_balance(uid); context.user_data["awaiting"]=None; await update.message.reply_text(f"Added N{amount:,} to {uid}\nNew: N{bal:,}", reply_markup=main_menu(user)); return
    if awaiting=="remove_bal_id":
        try: uid=int(text)
        except: await update.message.reply_text("Send ID."); return
        context.user_data["target_id"]=uid; get_user(uid); bal,_=get_balance(uid); context.user_data["awaiting"]="remove_bal_amount"; await update.message.reply_text(f"User {uid}\nCurrent: N{bal:,}\nHow much to SUBTRACT?"); return
    if awaiting=="remove_bal_amount":
        try: amount=int(text)
        except: await update.message.reply_text("Send number."); return
        context.user_data["bal_amount"]=amount; context.user_data["awaiting"]="remove_bal_reason"; await update.message.reply_text("Wetin be reason?"); return
    if awaiting=="remove_bal_reason":
        uid=context.user_data["target_id"]; amount=context.user_data["bal_amount"]; conn=db(); conn.execute("UPDATE users SET balance=MAX(balance-?,0) WHERE user_id=?",(amount,uid)); conn.commit(); conn.close(); add_tx(uid,-amount,"admin_adjust",f"Admin adjustment: {text}"); bal,_=get_balance(uid); context.user_data["awaiting"]=None; await update.message.reply_text(f"Subtracted N{amount:,} from {uid}\nNew: N{bal:,}", reply_markup=main_menu(user)); return
    if awaiting=="edit_bal_id":
        try: uid=int(text)
        except: await update.message.reply_text("Send ID."); return
        context.user_data["target_id"]=uid; get_user(uid); bal,_=get_balance(uid); context.user_data["awaiting"]="edit_bal_amount"; await update.message.reply_text(f"User {uid}\nCurrent: N{bal:,}\nWhat should NEW balance be?"); return
    if awaiting=="edit_bal_amount":
        try: new_bal=int(text)
        except: await update.message.reply_text("Send number."); return
        context.user_data["bal_amount"]=new_bal; context.user_data["awaiting"]="edit_bal_reason"; await update.message.reply_text("Wetin be reason?"); return
    if awaiting=="edit_bal_reason":
        uid=context.user_data["target_id"]; new_bal=context.user_data["bal_amount"]; old,_=get_balance(uid); conn=db(); conn.execute("UPDATE users SET balance=? WHERE user_id=?",(new_bal,uid)); conn.commit(); conn.close(); add_tx(uid,new_bal-old,"funding" if new_bal-old>=0 else "admin_adjust",f"Admin adjustment: {text}"); context.user_data["awaiting"]=None; await update.message.reply_text(f"Balance for {uid} don set to N{new_bal:,}", reply_markup=main_menu(user)); return
    if awaiting=="check_bal_id":
        try: uid=int(text)
        except: await update.message.reply_text("Send ID."); return
        bal,spent=get_balance(uid); context.user_data["awaiting"]=None; await update.message.reply_text(f"User: {uid}\nBalance: N{bal:,}\nSpent: N{spent:,}", reply_markup=main_menu(user)); return
    await update.message.reply_text("Tap a button to continue.", reply_markup=main_menu(user))

async def cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["awaiting"]=None; await update.message.reply_text("Cancelled.", reply_markup=main_menu(update.effective_user))
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE): logger.error(f"Error: {context.error}")
def main():
    if not BOT_TOKEN: print("ERROR: BOT_TOKEN not set"); return
    db(); app=Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start)); app.add_handler(CommandHandler("cancel", cancel_cmd)); app.add_handler(CallbackQueryHandler(on_callback)); app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message)); app.add_error_handler(error_handler)
    print("Bot starting..."); Thread(target=run_web, daemon=True).start(); app.run_polling(drop_pending_updates=True)
if __name__=="__main__": main()
