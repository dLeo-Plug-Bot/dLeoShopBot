import os, sqlite3, logging, requests, uuid, time, math, re
from datetime import datetime, timezone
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
BOT_TOKEN = get_env("BOT_TOKEN", "TELEGRAM_BOT_TOKEN")
PAYSTACK_SECRET = get_env("PAYSTACK_SECRET_KEY", "PAYSTACK_SECRET")
SUPER_ADMIN = get_env("SUPER_ADMIN_USERNAME", "SUPER_ADMIN").replace("@","").lower().strip() or "hardesoy3"
DB = "shop.db"
FIVESIM_API_URL = get_env("FIVESIM_API_URL", "NUMBERS_API_URL")
FIVESIM_API_KEY = get_env("FIVESIM_API_KEY", "NUMBERS_API_KEY")
GLOBERBOOST_API_URL = get_env("GLOBERBOOST_API_URL", "BOOST_API_URL")
GLOBERBOOST_API_KEY = get_env("GLOBERBOOST_API_KEY", "BOOST_API_KEY")
BOT_USERNAME = get_env("BOT_USERNAME") or "TheLeoPlug"
def env_float_multi(names, default):
    for n in names:
        v = os.getenv(n, "").strip()
        if v:
            try: return float(v)
            except: pass
    return default
DEFAULT_RATES = {}
DEFAULT_RATES["FIVESIM_RATE"] = env_float_multi(["FIVESIM_RATE","NUMBER_RATE","NUMBERS_RATE"], 1600)
DEFAULT_RATES["FIVESIM_PROFIT"] = env_float_multi(["FIVESIM_PROFIT","NUMBER_PROFIT","NUMBERS_PROFIT"], 1000)
DEFAULT_RATES["GLOBERBOOST_RATE"] = env_float_multi(["GLOBERBOOST_RATE","BOOST_RATE"], 1500)
DEFAULT_RATES["GLOBERBOOST_PROFIT"] = env_float_multi(["GLOBERBOOST_PROFIT","BOOST_PROFIT"], 1000)
DEFAULT_RATES["NUMBER_RATE"] = DEFAULT_RATES["FIVESIM_RATE"]
DEFAULT_RATES["NUMBER_PROFIT"] = DEFAULT_RATES["FIVESIM_PROFIT"]
DEFAULT_RATES["BOOST_RATE"] = DEFAULT_RATES["GLOBERBOOST_RATE"]
DEFAULT_RATES["BOOST_PROFIT"] = DEFAULT_RATES["GLOBERBOOST_PROFIT"]
TOP_BOOST_PLATFORMS = ["TikTok","Instagram","Facebook","X"]
TOP_SIM_PLATFORMS = ["WhatsApp","Telegram","Signal","Facebook","TikTok","Instagram"]
COUNTRY_ALIASES = {"uk":"united kingdom","england":"united kingdom","gb":"united kingdom","usa":"united states","us":"united states","america":"united states","uae":"united arab emirates","korea":"south korea","russia":"russian"}
def match_country(query, code, name):
    q=str(query).lower().strip(); n=str(name).lower(); c=str(code).lower()
    if q in n or q in c: return True
    alias=COUNTRY_ALIASES.get(q,q)
    if alias in n: return True
    if q=="uk" and "kingdom" in n: return True
    if q=="usa" and "states" in n: return True
    return False
def display_country(name):
    n=str(name).lower().strip()
    if "united states" in n or n=="usa" or n=="us": return "USA"
    if "united kingdom" in n or n=="england" or n=="uk" or n=="gb": return "UK"
    return name
def display_platform(name):
    return str(name)
def extract_code(raw):
    if raw is None: return ""
    s=str(raw).strip()
    if not s: return ""
    m=re.findall(r"\d{3,8}", s)
    if m: return m[0]
    return ""
def db():
    conn = sqlite3.connect(DB, check_same_thread=False)
    conn.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 0, spent INTEGER DEFAULT 0, ref_by INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS admins (username TEXT PRIMARY KEY, added_by TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS log_products (id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT, title TEXT, description TEXT, price INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS log_stock (id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER, profile_link TEXT, backend_details TEXT, status TEXT DEFAULT 'available', buyer_id INTEGER, sold_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS payments (ref TEXT PRIMARY KEY, user_id INTEGER, amount INTEGER, status TEXT DEFAULT 'pending')")
    conn.execute("CREATE TABLE IF NOT EXISTS transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER, type TEXT, note TEXT, created_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS number_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, number_title TEXT, phone TEXT, price INTEGER, status TEXT DEFAULT 'active', expires_at INTEGER, external_id TEXT, created_at TEXT, notified_code INTEGER DEFAULT 0, notified_expired INTEGER DEFAULT 0)")
    conn.execute("CREATE TABLE IF NOT EXISTS boost_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, link TEXT, price INTEGER, qty INTEGER DEFAULT 1000, status TEXT DEFAULT 'processing', external_id TEXT, created_at TEXT, notified INTEGER DEFAULT 0)")
    conn.commit(); return conn
def get_setting(key):
    alias={"NUMBER_RATE":"FIVESIM_RATE","NUMBER_PROFIT":"FIVESIM_PROFIT","BOOST_RATE":"GLOBERBOOST_RATE","BOOST_PROFIT":"GLOBERBOOST_PROFIT"}
    key=alias.get(key,key)
    conn=db(); row=conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone(); conn.close()
    if row:
        try: return float(row[0])
        except: pass
    return DEFAULT_RATES.get(key,0)
def set_setting(key,val):
    alias={"NUMBER_RATE":"FIVESIM_RATE","NUMBER_PROFIT":"FIVESIM_PROFIT","BOOST_RATE":"GLOBERBOOST_RATE","BOOST_PROFIT":"GLOBERBOOST_PROFIT"}
    key=alias.get(key,key)
    conn=db(); conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key,str(val))); conn.commit(); conn.close()
def calc_number_price(p): return int(math.ceil(float(p)*get_setting("FIVESIM_RATE")+get_setting("FIVESIM_PROFIT")))
def calc_boost_price_for_qty(rate_per_1000,qty):
    base=float(rate_per_1000)*float(qty)/1000.0
    return int(math.ceil(base*get_setting("GLOBERBOOST_RATE")+get_setting("GLOBERBOOST_PROFIT")))
def is_super_admin(u): return bool(u) and u.lower()==SUPER_ADMIN
def is_admin(u):
    if not u: return False
    if is_super_admin(u): return True
    conn=db(); row=conn.execute("SELECT 1 FROM admins WHERE username=?", (u.lower(),)).fetchone(); conn.close(); return bool(row)
def get_user(uid, ref_by=None):
    conn=db(); cur=conn.cursor(); cur.execute("SELECT 1 FROM users WHERE user_id=?", (uid,))
    if not cur.fetchone():
        cur.execute("INSERT INTO users (user_id, ref_by) VALUES (?, ?)", (uid, ref_by)); conn.commit()
        if ref_by and ref_by!=uid:
            cur.execute("UPDATE users SET balance = balance + 50 WHERE user_id=?", (ref_by,)); conn.commit(); add_tx(ref_by,50,"funding","Referral bonus - N50")
    conn.close()
def get_balance(uid):
    conn=db(); row=conn.execute("SELECT balance, spent FROM users WHERE user_id=?", (uid,)).fetchone(); conn.close()
    return (row[0],row[1]) if row else (0,0)
def add_tx(uid,amt,typ,note):
    conn=db(); conn.execute("INSERT INTO transactions (user_id, amount, type, note, created_at) VALUES (?, ?, ?, ?, ?)", (uid,amt,typ,note,datetime.now().strftime("%Y-%m-%d %H:%M"))); conn.commit(); conn.close()
def save_admin_chat_id(user_id, username):
    if not username: return
    if not is_admin(username): return
    conn=db(); row=conn.execute("SELECT value FROM settings WHERE key='ADMIN_CHAT_IDS'").fetchone()
    ids=row[0].split(",") if row and row[0] else []
    if str(user_id) not in ids:
        ids.append(str(user_id)); conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('ADMIN_CHAT_IDS', ?)", (",".join(ids),)); conn.commit()
    conn.close()
async def notify_all_admins(bot, text):
    conn=db()
    try: row=conn.execute("SELECT value FROM settings WHERE key='ADMIN_CHAT_IDS'").fetchone(); ids=row[0].split(",") if row and row[0] else []
    except: ids=[]
    conn.close()
    for cid in ids:
        try:
            if cid.strip(): await bot.send_message(chat_id=int(cid.strip()), text=text)
        except: pass
def now_ts(): return int(time.time())
def norm(s): return str(s).lower().strip()
def order_top(items, top_list, get_name):
    top=[]; used=set()
    for t in top_list:
        for it in items:
            if norm(get_name(it))==norm(t) or norm(t) in norm(get_name(it)):
                if id(it) not in used: top.append(it); used.add(id(it)); break
    rest=[it for it in items if id(it) not in used]
    return top+rest
def get_log_categories():
    conn=db(); rows=conn.execute("SELECT DISTINCT category FROM log_products ORDER BY category").fetchall(); conn.close()
    return [r[0] for r in rows]
def get_log_products_by_cat(cat):
    conn=db(); rows=conn.execute("SELECT id, title, description, price FROM log_products WHERE category=? ORDER BY id DESC", (cat,)).fetchall(); conn.close()
    out=[]
    for pid,title,desc,price in rows:
        conn2=db(); cnt=conn2.execute("SELECT COUNT(*) FROM log_stock WHERE product_id=? AND status='available'", (pid,)).fetchone()[0]; conn2.close()
        out.append((pid,title,desc,price,cnt))
    return out
def get_next_stock(product_id):
    conn=db(); row=conn.execute("SELECT id, profile_link, backend_details FROM log_stock WHERE product_id=? AND status='available' ORDER BY id ASC LIMIT 1", (product_id,)).fetchone(); conn.close()
    return row
def sim_base():
    base=(FIVESIM_API_URL or "").strip().rstrip("/")
    if base.endswith("/guest"): base=base[:-6]
    if base.endswith("/v1/guest"): base=base[:-8]+"/v1"
    if base=="https://5sim.net" or base=="http://5sim.net": base=base+"/v1"
    return base
def sim_headers(): return {"Authorization":"Bearer "+FIVESIM_API_KEY,"Accept":"application/json"}
def get_numbers_status():
    if not FIVESIM_API_URL or not FIVESIM_API_KEY: return "OFF - Set FIVESIM_API_URL / KEY"
    try:
        r=requests.get(sim_base()+"/user/profile", headers=sim_headers(), timeout=12)
        if r.status_code==200:
            d=r.json(); return "ONLINE - Balance: "+str(d.get("balance", d.get("Balance","")))+" | Base: "+sim_base()
        return "Code "+str(r.status_code)+" | Base: "+sim_base()
    except Exception as e: return "OFF - "+str(e)[:100]+" | Base: "+sim_base()
def get_boost_status():
    if not GLOBERBOOST_API_URL or not GLOBERBOOST_API_KEY: return "OFF - Set GLOBERBOOST_API_URL / KEY"
    try:
        r=requests.post(GLOBERBOOST_API_URL, data={"key":GLOBERBOOST_API_KEY,"action":"balance"}, timeout=12)
        d=r.json()
        if "balance" in d: return "ONLINE - Balance: "+str(d["balance"])
        return "ONLINE"
    except Exception as e: return "OFF - "+str(e)[:60]
def get_all_status():
    conn=db(); c=conn.execute("SELECT COUNT(*) FROM log_stock WHERE status='available'").fetchone()[0]; conn.close()
    return "LIVE STOCK STATUS\n\nNumbers (5sim): "+get_numbers_status()+"\n\nBoost (Globerboost): "+get_boost_status()+"\n\nLogs: "+str(c)+" logs available\n"
def get_number_status(ext_id):
    if not ext_id or ext_id.startswith("manual_"): return "ACTIVE"
    try:
        r=requests.get(sim_base()+"/user/check/"+str(ext_id), headers=sim_headers(), timeout=10)
        return str(r.json().get("status","ACTIVE")).upper()
    except: return "ACTIVE"
def get_sms_code(ext_id):
    if not ext_id or ext_id.startswith("manual_"): return ""
    try:
        r=requests.get(sim_base()+"/user/check/"+str(ext_id), headers=sim_headers(), timeout=10)
        d=r.json()
        sms_list=d.get("sms") or d.get("sms_codes") or []
        if isinstance(sms_list, list) and len(sms_list)>0:
            first=sms_list[0]
            if isinstance(first, dict):
                c=extract_code(first.get("code") or first.get("text") or "")
                if c: return c
            elif isinstance(first, str):
                c=extract_code(first)
                if c: return c
        c=extract_code(d.get("code"))
        if c: return c
    except: pass
    try:
        r=requests.get(sim_base()+"/user/sms/"+str(ext_id), headers=sim_headers(), timeout=10)
        d=r.json()
        if isinstance(d,list) and len(d)>0:
            first=d[0]
            if isinstance(first,dict):
                c=extract_code(first.get("code") or first.get("text") or "")
                if c: return c
            elif isinstance(first,str):
                c=extract_code(first)
                if c: return c
        if isinstance(d,dict):
            sms_list=d.get("sms") or []
            if isinstance(sms_list, list) and len(sms_list)>0:
                first=sms_list[0]
                if isinstance(first,dict):
                    c=extract_code(first.get("code") or first.get("text") or "")
                    if c: return c
            c=extract_code(d.get("code"))
            if c: return c
    except: pass
    return ""
def cancel_number_strict(ext_id):
    if not ext_id or ext_id.startswith("manual_"): return True,"manual"
    code=get_sms_code(ext_id)
    if code and len(code)>=3:
        return False,"Code don enter already - cannot cancel.\n\nYour Code: "+str(code)
    try:
        r=requests.get(sim_base()+"/user/cancel/"+str(ext_id), headers=sim_headers(), timeout=10)
        if r.status_code==200: return True,"cancelled for 5sim"
        return False,"5sim no gree cancel - "+r.text[:80]
    except Exception as e: return False,"Error - "+str(e)[:60]
def parse_countries_data(d):
    out=[]
    if isinstance(d,dict):
        for k,v in d.items():
            if isinstance(v,dict): out.append((str(v.get("code",k)), str(v.get("name", v.get("title",k)))))
            elif isinstance(v,str): out.append((str(k),v))
    elif isinstance(d,list):
        for x in d:
            if isinstance(x,dict): out.append((str(x.get("code", x.get("id"))), str(x.get("name", x.get("title")))))
            elif isinstance(x,str): out.append((x,x))
    return out
def parse_platforms_data(d):
    out=[]
    if isinstance(d,dict):
        for k,v in d.items():
            if isinstance(v,dict):
                name=str(v.get("name", v.get("title", k))); price=v.get("price", v.get("cost", v.get("Price", 500)))
                try: price=float(price)
                except: price=500.0
                out.append((str(k), name, price))
            elif isinstance(v,str): out.append((str(k),v,500.0))
            elif isinstance(v,(int,float)): out.append((str(k),str(k),float(v)))
    elif isinstance(d,list):
        for x in d:
            if isinstance(x,dict): out.append((str(x.get("code", x.get("id"))), str(x.get("name", x.get("title"))), float(x.get("price",500))))
    return out
def fetch_countries():
    urls=[sim_base()+"/guest/countries", sim_base()+"/user/countries", "https://5sim.net/v1/guest/countries"]
    for url in urls:
        try:
            r=requests.get(url, headers=sim_headers(), timeout=12)
            if r.status_code!=200: continue
            out=parse_countries_data(r.json()); uniq=[]; seen=set()
            for code,name in out:
                if code not in seen: uniq.append((code,name)); seen.add(code)
            if uniq: return uniq
        except Exception as e: logger.error("countries "+url+" "+str(e))
    return []
def fetch_platforms(country_code):
    urls=[sim_base()+"/guest/products/"+str(country_code), sim_base()+"/guest/products/"+str(country_code)+"/any", sim_base()+"/user/products/"+str(country_code), "https://5sim.net/v1/guest/products/"+str(country_code)]
    for url in urls:
        try:
            r=requests.get(url, headers=sim_headers(), timeout=12)
            if r.status_code!=200: continue
            out=parse_platforms_data(r.json())
            if out: return out
        except Exception as e: logger.error("platforms "+url+" "+str(e))
    return []
def parse_expires_to_mins(exp_raw):
    try:
        if exp_raw is None: return 15
        if isinstance(exp_raw, (int, float)):
            if exp_raw > 1000000000: return max(1, int((int(exp_raw) - int(time.time())) // 60)) if exp_raw > int(time.time()) else 15
            if exp_raw > 1000: return 15
            return int(exp_raw) if int(exp_raw) > 0 else 15
        if isinstance(exp_raw, str):
            s=exp_raw.strip()
            if not s: return 15
            try:
                f=float(s)
                if f > 1000000000: return 15
                return int(f) if int(f) > 0 else 15
            except: pass
            try:
                clean=s.replace("Z","+00:00")
                if "." in clean:
                    main, rest = clean.split(".", 1)
                    digits=""
                    for ch in rest:
                        if ch.isdigit(): digits+=ch
                        else: break
                    clean = main + "." + digits[:6] + "+00:00"
                dt=datetime.fromisoformat(clean)
                now_dt=datetime.now(timezone.utc) if dt.tzinfo else datetime.now()
                diff=(dt - now_dt).total_seconds() if dt.tzinfo else (dt - datetime.now()).total_seconds()
                return max(1, int(diff//60)) if diff>0 else 15
            except: return 15
        return 15
    except: return 15
def buy_number(country_code, product):
    prod=str(product).lower().strip()
    urls=[sim_base()+"/user/buy/activation/"+str(country_code)+"/any/"+prod, sim_base()+"/user/buy/activation/"+str(country_code)+"/any/"+str(product)]
    last_err=""
    for url in urls:
        try:
            r=requests.get(url, headers=sim_headers(), timeout=15)
            txt=(r.text or "").strip()
            if not txt:
                last_err="5sim return empty - try again, or this product don finish for this country"
                continue
            try: d=r.json()
            except: last_err="5sim reply (not JSON): "+txt[:150]; continue
            phone=d.get("phone") or d.get("number")
            if phone:
                exp_mins=parse_expires_to_mins(d.get("expires", d.get("expire", 15)))
                return True, phone, str(d.get("id") or d.get("order_id")), exp_mins, ""
            last_err=str(d.get("message", d.get("error", d)))[:150]
            if "balance" in last_err.lower() or "no " in last_err.lower() or "out" in last_err.lower(): break
        except Exception as e: last_err=str(e)
    return False,None,None,0,last_err or "Out of stock"
def get_boost_order_status(ext_id):
    if not ext_id or ext_id.startswith("manual_"): return "In Progress"
    try:
        r=requests.post(GLOBERBOOST_API_URL, data={"key":GLOBERBOOST_API_KEY,"action":"status","order":ext_id}, timeout=10)
        return str(r.json().get("status","In Progress"))
    except: return "In Progress"
def cancel_boost_strict(ext_id):
    live=get_boost_order_status(ext_id)
    if live.lower() in ("completed","complete","done"): return False,"Boost already completed - cannot cancel"
    try:
        r=requests.post(GLOBERBOOST_API_URL, data={"key":GLOBERBOOST_API_KEY,"action":"cancel","order":ext_id}, timeout=10)
        d=r.json()
        if d.get("cancel") or d.get("status")=="cancelled": return True,"cancelled"
        return False,"This boost cannot be cancelled"
    except Exception as e: return False,"Error - "+str(e)[:60]
def sync_boost(user_id):
    conn=db(); rows=conn.execute("SELECT id, status, external_id FROM boost_orders WHERE user_id=? AND status='processing'", (user_id,)).fetchall()
    for oid,old,ext_id in rows:
        live=get_boost_order_status(ext_id)
        if live and live.lower()!=old.lower():
            conn.execute("UPDATE boost_orders SET status=? WHERE id=?", (live,oid)); conn.commit()
    conn.close()
def fetch_boost_services():
    try:
        r=requests.post(GLOBERBOOST_API_URL, data={"key":GLOBERBOOST_API_KEY,"action":"services"}, timeout=15)
        d=r.json(); out=[]
        if isinstance(d,list) and d:
            for x in d:
                sid=str(x.get("service", x.get("id"))); name=str(x.get("name", x.get("title"))); rate=float(x.get("rate", x.get("price", x.get("cost",1000))))
                try: min_q=int(x.get("min", x.get("min_quantity",10)))
                except: min_q=10
                try: max_q=int(x.get("max", x.get("max_quantity",10000)))
                except: max_q=10000
                out.append((sid,name,rate,min_q,max_q))
            return out
        if isinstance(d,dict) and d.get("services"):
            for x in d["services"]: out.append((str(x.get("service")), str(x.get("name")), float(x.get("rate",1000)), int(x.get("min",10)), int(x.get("max",10000))))
            return out
    except Exception as e: logger.error(str(e))
    return []
def buy_boost_real(service_id, link, qty):
    try:
        r=requests.post(GLOBERBOOST_API_URL, data={"key":GLOBERBOOST_API_KEY,"action":"add","service":service_id,"link":link,"quantity":qty}, timeout=15)
        d=r.json(); logger.info("ADD: "+str(d))
        if d.get("order"): return True, str(d["order"]), ""
        return False,None,str(d.get("error",d))
    except Exception as e: return False,None,str(e)
def main_menu(user):
    kb=[[InlineKeyboardButton("BUY LOGS 🪵 - LIVE", callback_data="cat_logs")],[InlineKeyboardButton("BUY NUMBERS 📞 - LIVE", callback_data="buy_numbers")],[InlineKeyboardButton("BOOST 🚀 - LIVE", callback_data="boost")],[InlineKeyboardButton("Wallet 💰", callback_data="wallet"), InlineKeyboardButton("Profile 👤", callback_data="profile")],[InlineKeyboardButton("Referral 🎁", callback_data="referral"), InlineKeyboardButton("Help 🛠️", callback_data="help")]]
    if getattr(user,"username",None) and is_admin(user.username): kb.append([InlineKeyboardButton("Admin Panel ⚙️", callback_data="admin")])
    kb.append([InlineKeyboardButton("Home 🏠", callback_data="home")])
    return InlineKeyboardMarkup(kb)
def back_home(): return InlineKeyboardMarkup([[InlineKeyboardButton("Back ⬅️", callback_data="home")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
def create_payment(uid, amt):
    ref="dleo_"+str(uid)+"_"+uuid.uuid4().hex[:8]
    try:
        r=requests.post("https://api.paystack.co/transaction/initialize", headers={"Authorization":"Bearer "+PAYSTACK_SECRET,"Content-Type":"application/json"}, json={"email":"user"+str(uid)+"@dleoplug.com","amount":int(amt)*100,"reference":ref,"callback_url":"https://t.me/"+BOT_USERNAME}, timeout=15)
        d=r.json()
        if d.get("status"):
            conn=db(); conn.execute("INSERT INTO payments (ref, user_id, amount) VALUES (?, ?, ?)", (ref,uid,int(amt))); conn.commit(); conn.close()
            return ref,d["data"]["authorization_url"]
    except Exception as e: logger.error(str(e))
    return None,None
def verify_payment(ref):
    try:
        r=requests.get("https://api.paystack.co/transaction/verify/"+ref, headers={"Authorization":"Bearer "+PAYSTACK_SECRET}, timeout=15)
        d=r.json(); return bool(d.get("status") and d["data"]["status"]=="success")
    except: return False
async def check_expired(user_id):
    conn=db(); rows=conn.execute("SELECT id, price, external_id, expires_at FROM number_orders WHERE user_id=? AND status='active'", (user_id,)).fetchall()
    did=False
    for oid,price,ext_id,exp in rows:
        code=get_sms_code(ext_id) if ext_id else ""
        if code and len(code)>=3: continue
        live=get_number_status(ext_id) if ext_id else "ACTIVE"
        if live in ("EXPIRED","CANCELED","CANCELLED","TIMEOUT") or now_ts()>=(exp or 0):
            conn.execute("UPDATE number_orders SET status='expired' WHERE id=?", (oid,))
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price,user_id)); conn.commit()
            add_tx(user_id,price,"refund","Refund - Number expired for 5sim"); did=True
    conn.close(); return did
def notification_worker(bot):
    import asyncio
    while True:
        try:
            time.sleep(180)
            loop=asyncio.new_event_loop(); asyncio.set_event_loop(loop)
            conn=db(); brows=conn.execute("SELECT id, user_id, title, link, qty, status, external_id FROM boost_orders WHERE status='processing'").fetchall(); conn.close()
            for oid,uid,title,link,qty,old_status,ext_id in brows:
                live=get_boost_order_status(ext_id)
                if live and live.lower()!=old_status.lower():
                    conn2=db(); conn2.execute("UPDATE boost_orders SET status=? WHERE id=?", (live,oid)); conn2.commit(); conn2.close()
                    msg=""
                    if live.lower() in ("completed","complete","done"): msg="Boost Completed ✅ - LIVE\n\nService: "+title+"\nQty: "+str(qty)+"\nLink: "+link
                    elif "partial" in live.lower(): msg="Boost Partial ⚠️ - LIVE\n\nService: "+title+"\nQty: "+str(qty)+"\nLink: "+link
                    elif "cancel" in live.lower(): msg="Boost Cancelled ❌\n\nService: "+title+"\n\nRefund go show for wallet."
                    if msg:
                        try: loop.run_until_complete(bot.send_message(chat_id=uid, text=msg))
                        except Exception as e: logger.error(str(e))
            conn=db(); nrows=conn.execute("SELECT id, user_id, number_title, phone, price, status, external_id, notified_code FROM number_orders WHERE status='active'").fetchall(); conn.close()
            for oid,uid,title,phone,price,status,ext_id,ncode in nrows:
                code=get_sms_code(ext_id)
                if code and len(str(code).strip())>=3 and not ncode:
                    conn2=db(); conn2.execute("UPDATE number_orders SET notified_code=1 WHERE id=?", (oid,)); conn2.commit(); conn2.close()
                    try: loop.run_until_complete(bot.send_message(chat_id=uid, text="Order completed! 👍\n\nService: "+title+"\nNumber: `"+phone+"`\nCode: `"+str(code).strip()+"`", parse_mode="Markdown"))
                    except:
                        try: loop.run_until_complete(bot.send_message(chat_id=uid, text="Order completed! 👍\n\nService: "+title+"\nNumber: "+phone+"\nCode: "+str(code).strip()))
                        except Exception as e: logger.error(str(e))
                live=get_number_status(ext_id)
                if live in ("EXPIRED","CANCELED","CANCELLED","TIMEOUT"):
                    conn2=db(); conn2.execute("UPDATE number_orders SET status='expired' WHERE id=?", (oid,)); conn2.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price,uid)); conn2.commit(); conn2.close()
                    add_tx(uid, price, "refund", "Refund - Number expired")
                    try: loop.run_until_complete(bot.send_message(chat_id=uid, text="Number Expired ⏰\n\nService: "+title+"\nNumber: "+phone+"\n\nE don expire, no code come.\nN"+format(price,",")+" don refund to your wallet ✅"))
                    except Exception as e: logger.error(str(e))
            loop.close()
        except Exception as e: logger.error("Worker "+str(e)); time.sleep(60)
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user=update.effective_user; context.user_data["awaiting"]=None
    ref_by=None
    if context.args:
        try: ref_by=int(context.args[0].replace("ref_",""))
        except: pass
    get_user(user.id, ref_by); save_admin_chat_id(user.id, user.username); await check_expired(user.id); sync_boost(user.id)
    bal,spent=get_balance(user.id)
    text="Welcome to DLEO PLUG! - LIVE STOCK 🟢\n\nID: #"+str(user.id)+"\nBalance: N"+format(bal,",")+"\nSpent: N"+format(spent,",")+"\n\nChoose:"
    if update.message: await update.message.reply_text(text, reply_markup=main_menu(user))
    else:
        q=update.callback_query
        try: await q.edit_message_text(text, reply_markup=main_menu(user))
        except: await q.message.reply_text(text, reply_markup=main_menu(user))
async def show_wallet(update, context):
    q=update.callback_query; await q.answer(); bal,spent=get_balance(q.from_user.id)
    kb=[[InlineKeyboardButton("Add Funds 💰", callback_data="add_funds")],[InlineKeyboardButton("History 📜", callback_data="history")],[InlineKeyboardButton("My Numbers 📞", callback_data="my_numbers")],[InlineKeyboardButton("My Boost 🚀", callback_data="my_boosts")],[InlineKeyboardButton("Back ⬅️", callback_data="home")]]
    await q.edit_message_text("Wallet 💰\n\nBalance: N"+format(bal,",")+"\nSpent: N"+format(spent,","), reply_markup=InlineKeyboardMarkup(kb))
async def show_history(update, context):
    q=update.callback_query; await q.answer()
    conn=db(); rows=conn.execute("SELECT amount, type, note, created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 20", (q.from_user.id,)).fetchall(); conn.close()
    if not rows: await q.edit_message_text("No history yet.", reply_markup=back_home()); return
    lines=[]
    for amt,typ,note,dt in rows:
        sign="+" if amt>=0 else ""
        lines.append(sign+"N"+format(amt,",")+" - "+note+" ("+dt+")")
    await q.edit_message_text("History 📜\n\n"+"\n".join(lines), reply_markup=back_home())
async def show_profile(update, context):
    q=update.callback_query; await q.answer(); bal,spent=get_balance(q.from_user.id)
    await q.edit_message_text("Profile 👤\n\nID: #"+str(q.from_user.id)+"\n@"+str(q.from_user.username or "N/A")+"\nBalance: N"+format(bal,",")+"\nSpent: N"+format(spent,","), reply_markup=back_home())
async def show_referral(update, context):
    q=update.callback_query; await q.answer(); bot_user=(await context.bot.get_me()).username
    await q.edit_message_text("Referral 🎁 - Earn N50 per person:\n\nhttps://t.me/"+bot_user+"?start=ref_"+str(q.from_user.id), reply_markup=back_home())
async def show_help(update, context):
    q=update.callback_query; await q.answer()
    await q.edit_message_text("Help 🛠️\n\n1. Add Funds (Paystack)\n2. Buy LOGS / NUMBERS / BOOST\n3. Instant delivery - LIVE STOCK", reply_markup=back_home())
async def show_status(update, context):
    q=update.callback_query; await q.answer()
    kb=[[InlineKeyboardButton("Refresh 🔄", callback_data="live_status")],[InlineKeyboardButton("Back ⬅️", callback_data="admin")]]
    await q.edit_message_text(get_all_status(), reply_markup=InlineKeyboardMarkup(kb))
async def show_category(update, context):
    q=update.callback_query; await q.answer()
    cats=get_log_categories()
    if not cats:
        await q.edit_message_text("BUY LOGS 🪵 - LIVE STOCK 🟢\n\nNo logs in stock now.", reply_markup=back_home()); return
    kb=[[InlineKeyboardButton(c+" 🪵", callback_data="log_cat_"+c)] for c in cats]
    kb.append([InlineKeyboardButton("Search 🔍", callback_data="search_logs")]); kb.append([InlineKeyboardButton("Back ⬅️", callback_data="home")])
    await q.edit_message_text("BUY LOGS 🪵 - LIVE STOCK 🟢\n\nChoose Category:", reply_markup=InlineKeyboardMarkup(kb))
async def show_log_products(update, context, cat):
    q=update.callback_query; context.user_data["log_cat"]=cat
    prods=get_log_products_by_cat(cat)
    kb=[]
    for pid,title,desc,price,cnt in prods:
        kb.append([InlineKeyboardButton(title+" - N"+format(price,",")+" ("+str(cnt)+" left)", callback_data="log_prod_"+str(pid))])
    kb.append([InlineKeyboardButton("Back ⬅️", callback_data="cat_logs")])
    await q.edit_message_text("BUY LOGS 🪵 - LIVE\n\nCategory: "+cat+"\n\nChoose Product:", reply_markup=InlineKeyboardMarkup(kb))
async def show_log_preview(update, context, pid):
    q=update.callback_query
    conn=db(); row=conn.execute("SELECT category, title, description, price FROM log_products WHERE id=?", (pid,)).fetchone(); conn.close()
    if not row: await q.edit_message_text("Not found.", reply_markup=back_home()); return
    cat,title,desc,price=row; context.user_data["log_product_id"]=pid
    nxt=get_next_stock(pid)
    if not nxt:
        await q.edit_message_text("This product don finish.", reply_markup=back_home()); return
    stock_id,profile_link,backend=nxt
    conn=db(); cnt=conn.execute("SELECT COUNT(*) FROM log_stock WHERE product_id=? AND status='available'", (pid,)).fetchone()[0]; conn.close()
    bal,_=get_balance(q.from_user.id)
    kb=[[InlineKeyboardButton("BUY NOW - N"+format(price,","), callback_data="log_buynow_"+str(pid))],[InlineKeyboardButton("Back ⬅️", callback_data="cat_logs")]]
    preview=profile_link if profile_link else "No preview"
    await q.edit_message_text("BUY LOGS 🪵 - LIVE STOCK 🟢\n\n"+title+"\n"+desc+"\nPrice: N"+format(price,",")+" | "+str(cnt)+" left\nBalance: N"+format(bal,",")+"\n\nPreview:\n"+preview+"\n\nTap BUY NOW.", reply_markup=InlineKeyboardMarkup(kb))
async def buy_log_now(update, context, pid):
    q=update.callback_query; await q.answer()
    conn=db(); row=conn.execute("SELECT category, title, description, price FROM log_products WHERE id=?", (pid,)).fetchone(); conn.close()
    if not row: await q.edit_message_text("Not found.", reply_markup=back_home()); return
    cat,title,desc,price=row
    bal,_=get_balance(q.from_user.id)
    if bal<price:
        kb=[[InlineKeyboardButton("Add Funds - Paystack 💰", callback_data="add_funds")],[InlineKeyboardButton("Back ⬅️", callback_data="cat_logs")]]
        await q.edit_message_text("Money no reach.\n\nNeed N"+format(price,",")+" for "+title+".\nBalance: N"+format(bal,",")+"\n\nTap Add Funds.", reply_markup=InlineKeyboardMarkup(kb)); return
    nxt=get_next_stock(pid)
    if not nxt:
        await q.edit_message_text("Don finish just now.", reply_markup=back_home()); return
    stock_id,profile_link,backend=nxt
    conn=db(); conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price,price,q.from_user.id))
    conn.execute("UPDATE log_stock SET status='sold', buyer_id=?, sold_at=? WHERE id=?", (q.from_user.id, datetime.now().strftime("%Y-%m-%d %H:%M"), stock_id)); conn.commit(); conn.close()
    add_tx(q.from_user.id, -price, "purchase", "Bought "+title)
    try: await notify_all_admins(context.bot, "🛒 NEW LOG ORDER\n\nBuyer ID: "+str(q.from_user.id)+"\n@"+str(q.from_user.username or "N/A")+"\n\nProduct: "+title+"\nPrice: N"+format(price,",")+"\nCategory: "+cat+"\nLog: "+str(backend)[:200])
    except: pass
    await q.edit_message_text("Success ✅ - LIVE STOCK 🟢\n\n"+title+"\nN"+format(price,",")+"\n\nYour Log:\n"+backend, reply_markup=back_home())
async def show_buy_numbers(update, context):
    q=update.callback_query; await q.answer(); await check_expired(q.from_user.id)
    countries=fetch_countries()
    if not countries:
        await q.edit_message_text("BUY NUMBERS 📞 - LIVE 🟢\n\nNo countries now. Try again later.\n\nDebug: "+get_numbers_status(), reply_markup=back_home()); return
    def top_key(x):
        n=norm(x[1])
        if "united states" in n or n=="usa" or n=="us": return 0
        if "united kingdom" in n or n=="uk" or "england" in n or n=="gb": return 1
        if "canada" in n: return 2
        if "germany" in n: return 3
        if "australia" in n: return 4
        return 99
    countries=sorted(countries, key=top_key); context.user_data["sim_countries"]=countries
    await show_countries_page(update, context, 0, "")
async def show_countries_page(update, context, page, query):
    q=update.callback_query; countries=context.user_data.get("sim_countries",[])
    filtered=[(c,n) for c,n in countries if match_country(query, c, n)] if query else countries
    per=8; start=page*per; chunk=filtered[start:start+per]
    kb=[[InlineKeyboardButton(display_country(name), callback_data="num_country_"+str(code))] for code,name in chunk]
    nav=[]
    if page>0: nav.append(InlineKeyboardButton("Prev", callback_data="country_page_"+str(page-1)))
    if start+per<len(filtered): nav.append(InlineKeyboardButton("Next", callback_data="country_page_"+str(page+1)))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("Search 🔍", callback_data="search_country")]); kb.append([InlineKeyboardButton("My Numbers 📞", callback_data="my_numbers")]); kb.append([InlineKeyboardButton("Back ⬅️", callback_data="home")])
    text="BUY NUMBERS 📞 - LIVE 🟢\n\nCountries ("+str(len(filtered))+") - USA first:"
    if query: text="BUY NUMBERS - LIVE\n\nSearch: "+query+" ("+str(len(filtered))+" found)"
    try: await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except: await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_sim_platforms(update, context, country_code):
    q=update.callback_query; prods=fetch_platforms(country_code)
    if not prods:
        await q.edit_message_text("No platforms for this country.\n\nThis country fit don finish for 5sim now, or your 5sim balance low.\n\nTry USA or UK.\n\nDebug: "+get_numbers_status(), reply_markup=back_home()); return
    prods=order_top(prods, TOP_SIM_PLATFORMS, lambda x: x[1]); context.user_data["sim_prods"]=prods; context.user_data["sim_country"]=country_code
    await show_platforms_page(update, context, 0, "")
async def show_platforms_page(update, context, page, query):
    q=update.callback_query; prods=context.user_data.get("sim_prods",[]); country=context.user_data.get("sim_country","0")
    countries=dict(context.user_data.get("sim_countries",[])); cname=countries.get(country,country)
    filtered=[(c,n,p) for c,n,p in prods if norm(query) in norm(n)] if query else prods
    per=8; start=page*per; chunk=filtered[start:start+per]
    kb=[]
    for code,name,prov in chunk:
        sell=calc_number_price(prov); kb.append([InlineKeyboardButton(display_platform(name)+" - N"+format(sell,","), callback_data="num_prod_"+str(code))])
    nav=[]
    if page>0: nav.append(InlineKeyboardButton("Prev", callback_data="sim_prod_page_"+str(page-1)))
    if start+per<len(filtered): nav.append(InlineKeyboardButton("Next", callback_data="sim_prod_page_"+str(page+1)))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("Search 🔍", callback_data="search_sim_platform")]); kb.append([InlineKeyboardButton("Back ⬅️", callback_data="buy_numbers")])
    text="BUY NUMBERS 📞 - LIVE 🟢\n\nCountry: "+display_country(cname)+" ("+str(len(filtered))+"):"
    if query: text="BUY NUMBERS - LIVE\n\n"+display_country(cname)+"\nSearch: "+query
    try: await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except: await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def buy_sim_number(update, context):
    q=update.callback_query; await q.answer(); prod=q.data.replace("num_prod_",""); country=context.user_data.get("sim_country","0")
    prods=context.user_data.get("sim_prods",[]); name=prod; prov=500
    for c,n,p in prods:
        if c==prod: name=n; prov=p
    sell=calc_number_price(prov); bal,_=get_balance(q.from_user.id)
    if bal<sell:
        kb=[[InlineKeyboardButton("Add Funds - Paystack 💰", callback_data="add_funds")],[InlineKeyboardButton("Back ⬅️", callback_data="buy_numbers")]]
        await q.edit_message_text("Need N"+format(sell,",")+" for "+name+".\nBalance: N"+format(bal,","), reply_markup=InlineKeyboardMarkup(kb)); return
    success,phone,ext_id,exp,err=buy_number(country, prod)
    if not success:
        await q.edit_message_text("Failed: "+err+"\n\nNo money deducted.\n\nDebug: "+get_numbers_status(), reply_markup=back_home()); return
    countries_dict=dict(context.user_data.get("sim_countries",[])); cname_show=display_country(countries_dict.get(country, country))
    conn=db(); conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (sell,sell,q.from_user.id))
    expires=now_ts()+(exp*60)
    conn.execute("INSERT INTO number_orders (user_id, number_title, phone, price, status, expires_at, external_id, created_at) VALUES (?, ?, ?, ?, 'active', ?, ?, ?)", (q.from_user.id, name+" ("+cname_show+")", phone, sell, expires, ext_id, datetime.now().strftime("%Y-%m-%d %H:%M"))); conn.commit(); conn.close()
    add_tx(q.from_user.id, -sell, "purchase", "Bought "+name)
    try: await notify_all_admins(context.bot, "📞 NEW NUMBER ORDER\n\nBuyer ID: "+str(q.from_user.id)+"\n@"+str(q.from_user.username or "N/A")+"\n\nService: "+name+"\nNumber: "+phone+"\nPrice: N"+format(sell,",")+"\nCountry: "+str(country)+"\nOrder ID: "+str(ext_id))
    except: pass
    conn2=db(); last=conn2.execute("SELECT id FROM number_orders WHERE user_id=? ORDER BY id DESC LIMIT 1", (q.from_user.id,)).fetchone(); conn2.close()
    last_id=last[0] if last else ""
    kb=[[InlineKeyboardButton("Check Code ✅", callback_data="my_numbers")],[InlineKeyboardButton("Cancel This Number ❌", callback_data="cancel_one_"+str(last_id))],[InlineKeyboardButton("Home 🏠", callback_data="home")]]
    msg="Purchase successful! ✅\n\nService: "+display_platform(name)+" ("+cname_show+")\nNumber: `"+phone+"`\nCode: _waiting "+str(exp)+"mins..._\n\nPrice: N"+format(sell,",")
    try: await q.edit_message_text(msg, reply_markup=InlineKeyboardMarkup(kb), parse_mode="Markdown")
    except: await q.edit_message_text("Purchase successful! ✅\n\nService: "+name+" ("+cname_show+")\nNumber: "+phone+"\nCode: waiting "+str(exp)+"mins...\nPrice: N"+format(sell,","), reply_markup=InlineKeyboardMarkup(kb))
async def show_my_numbers(update, context):
    q=update.callback_query; await q.answer(); await check_expired(q.from_user.id)
    conn=db(); rows=conn.execute("SELECT id, number_title, phone, price, status, expires_at, external_id FROM number_orders WHERE user_id=? ORDER BY id DESC LIMIT 5", (q.from_user.id,)).fetchall(); conn.close()
    if not rows:
        kb=[[InlineKeyboardButton("Order New 📞", callback_data="buy_numbers")],[InlineKeyboardButton("Back ⬅️", callback_data="home")]]
        await q.edit_message_text("No number yet.", reply_markup=InlineKeyboardMarkup(kb)); return
    text="My Numbers 📞 - LIVE\n\n"; kb=[]
    for oid,title,phone,price,status,exp,ext_id in rows:
        mins=max(0,(exp-now_ts())//60)
        if status=="active":
            code=get_sms_code(ext_id)
            if code and len(str(code).strip())>=3:
                text+="Order completed! 👍\n\nService: "+title+"\nNumber: `"+phone+"`\nCode: `"+str(code).strip()+"`\n\n"
            else:
                text+="Purchase successful! ✅\n\nService: "+title+"\nNumber: `"+phone+"`\nCode: _waiting "+str(mins)+"mins..._\n\n"
                kb.append([InlineKeyboardButton("Cancel "+phone+" ❌", callback_data="cancel_one_"+str(oid))])
        elif status=="expired": text+=title+"\n"+phone+"\nExpired - N"+format(price,",")+" refunded ✅\n\n"
        elif status=="cancelled": text+=title+"\n"+phone+"\nCancelled - Refunded\n\n"
    kb.append([InlineKeyboardButton("Refresh 🔄", callback_data="my_numbers")]); kb.append([InlineKeyboardButton("Order New 📞", callback_data="buy_numbers")]); kb.append([InlineKeyboardButton("Back ⬅️", callback_data="home")])
    try: await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="Markdown")
    except: await q.edit_message_text(text.replace("`","").replace("_",""), reply_markup=InlineKeyboardMarkup(kb))
async def cancel_number_cb(update, context):
    q=update.callback_query; await q.answer(); oid=None
    if q.data.startswith("cancel_one_"): oid=q.data.replace("cancel_one_","")
    conn=db(); row=None
    if oid: row=conn.execute("SELECT price, external_id, status, phone, number_title FROM number_orders WHERE id=? AND user_id=?", (oid,q.from_user.id)).fetchone()
    else:
        r2=conn.execute("SELECT id, price, external_id, status, phone, number_title FROM number_orders WHERE user_id=? AND status='active' ORDER BY id DESC LIMIT 1", (q.from_user.id,)).fetchone()
        if r2: oid=r2[0]; row=(r2[1],r2[2],r2[3],r2[4],r2[5])
    if not row or row[2]!="active": conn.close(); await q.edit_message_text("No active number.", reply_markup=back_home()); return
    price,ext_id,_,phone,title=row; conn.close()
    code=get_sms_code(ext_id)
    if code and len(code)>=3:
        try: await q.edit_message_text("Cannot Cancel ❌\n\nCode don enter already for 5sim.\n\n"+title+"\nNumber: `"+phone+"`\nCode: `"+code+"`", parse_mode="Markdown", reply_markup=back_home())
        except: await q.edit_message_text("Cannot Cancel ❌\n\nCode don enter already for 5sim.\n\n"+title+"\n"+phone+"\nCode: "+code, reply_markup=back_home())
        return
    ok,reason=cancel_number_strict(ext_id)
    if not ok: await q.edit_message_text("Cannot Cancel ❌\n\n"+reason, reply_markup=back_home()); return
    conn=db(); conn.execute("UPDATE number_orders SET status='cancelled' WHERE id=?", (oid,)); conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price,q.from_user.id)); conn.commit(); conn.close()
    add_tx(q.from_user.id, price, "refund", "Refund - Number cancelled for 5sim")
    bal,_=get_balance(q.from_user.id)
    await q.edit_message_text("Cancelled ✅ - Cancelled for 5sim\n\n"+title+"\n"+phone+"\nN"+format(price,",")+" refunded.\nBalance: N"+format(bal,","), reply_markup=back_home())
def get_boost_platforms(services):
    plats=[]
    for sid,name,rate,min_q,max_q in services:
        low=norm(name); found=""
        if "tiktok" in low: found="TikTok"
        elif "instagram" in low: found="Instagram"
        elif "facebook" in low: found="Facebook"
        elif "twitter" in low or low.startswith("x "): found="X"
        elif "youtube" in low: found="YouTube"
        elif "telegram" in low: found="Telegram"
        else: found="Other"
        if found not in plats: plats.append(found)
    return plats
async def show_boost(update, context):
    q=update.callback_query; await q.answer(); services=fetch_boost_services()
    if not services: await q.edit_message_text("Boost no dey now. Try again later.", reply_markup=back_home()); return
    context.user_data["boost_services"]=services; plats=get_boost_platforms(services)
    ordered=[]
    for t in TOP_BOOST_PLATFORMS:
        if t in plats: ordered.append(t)
    for p in plats:
        if p not in ordered: ordered.append(p)
    context.user_data["boost_platforms"]=ordered
    await show_boost_platforms_page(update, context, 0, "")
async def show_boost_platforms_page(update, context, page, query):
    q=update.callback_query; plats=context.user_data.get("boost_platforms",[])
    filtered=[p for p in plats if norm(query) in norm(p)] if query else plats
    per=8; start=page*per; chunk=filtered[start:start+per]
    kb=[[InlineKeyboardButton(display_platform(p), callback_data="boost_platform_"+p)] for p in chunk]
    nav=[]
    if page>0: nav.append(InlineKeyboardButton("Prev", callback_data="boost_plat_page_"+str(page-1)))
    if start+per<len(filtered): nav.append(InlineKeyboardButton("Next", callback_data="boost_plat_page_"+str(page+1)))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("Search 🔍", callback_data="search_boost_platform")]); kb.append([InlineKeyboardButton("My Boost 🚀", callback_data="my_boosts")]); kb.append([InlineKeyboardButton("Back ⬅️", callback_data="home")])
    text="BOOST 🚀 - LIVE 🟢\n\nChoose platform:"
    if query: text="BOOST - LIVE\n\nSearch: "+query
    try: await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except: await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_boost_services_for_platform(update, context, platform):
    q=update.callback_query; services=context.user_data.get("boost_services",[]); context.user_data["boost_current_platform"]=platform
    filtered=[]; low=norm(platform)
    for sid,name,rate,min_q,max_q in services:
        nlow=norm(name); match=False
        if platform=="X":
            if "twitter" in nlow or " x " in nlow or nlow.startswith("x "): match=True
        elif low in nlow: match=True
        elif platform=="Other": match=True
        if match: filtered.append((sid,name,rate,min_q,max_q))
    if not filtered and platform!="Other": filtered=services
    context.user_data["boost_filtered_services"]=filtered
    await show_boost_services_page(update, context, 0, "")
async def show_boost_services_page(update, context, page, query):
    q=update.callback_query; services=context.user_data.get("boost_filtered_services",[]); platform=context.user_data.get("boost_current_platform","")
    filtered=[(s,n,r,mn,mx) for s,n,r,mn,mx in services if norm(query) in norm(n)] if query else services
    per=8; start=page*per; chunk=filtered[start:start+per]
    kb=[]
    for sid,name,rate,min_q,max_q in chunk:
        sell_1k=calc_boost_price_for_qty(rate,1000); kb.append([InlineKeyboardButton(name+" - N"+format(sell_1k,",")+" / 1k", callback_data="buyboost_"+str(sid))])
    nav=[]
    if page>0: nav.append(InlineKeyboardButton("Prev", callback_data="boost_service_page_"+str(page-1)))
    if start+per<len(filtered): nav.append(InlineKeyboardButton("Next", callback_data="boost_service_page_"+str(page+1)))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("Search 🔍", callback_data="search_boost_service")]); kb.append([InlineKeyboardButton("Back ⬅️", callback_data="boost")])
    text="BOOST 🚀 - LIVE 🟢\n\n"+platform+" ("+str(len(filtered))+") - per 1k:"
    if query: text="BOOST - LIVE\n\n"+platform+"\nSearch: "+query
    try: await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except: await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def buy_boost_cb(update, context):
    q=update.callback_query; await q.answer(); sid=q.data.replace("buyboost_","")
    services=context.user_data.get("boost_services",[]); name="Boost"; rate=1000; min_q=10; max_q=10000
    for s,n,r,mn,mx in services:
        if str(s)==sid: name=n; rate=r; min_q=mn; max_q=mx
    context.user_data["boost_title"]=name; context.user_data["boost_service_id"]=sid; context.user_data["boost_rate"]=rate; context.user_data["boost_min"]=min_q; context.user_data["boost_max"]=max_q; context.user_data["awaiting"]="boost_quantity"
    sell_1k=calc_boost_price_for_qty(rate,1000)
    await q.edit_message_text(name+" - LIVE 🟢\n\nN"+format(sell_1k,",")+" / 1k\nMin: "+str(min_q)+" | Max: "+str(max_q)+"\n\nHow many?\nExample: 5000")
async def show_my_boosts(update, context):
    q=update.callback_query; await q.answer(); sync_boost(q.from_user.id)
    conn=db(); rows=conn.execute("SELECT id, title, link, price, qty, status, external_id FROM boost_orders WHERE user_id=? ORDER BY id DESC LIMIT 5", (q.from_user.id,)).fetchall(); conn.close()
    if not rows: await q.edit_message_text("No boost yet.", reply_markup=back_home()); return
    text="My Boost 🚀 - LIVE\n\n"; kb=[]
    for oid,t,l,p,qty,s,ext_id in rows:
        live=get_boost_order_status(ext_id); show_status=live if live else s
        text+=t+"\n"+str(qty)+" | "+l+"\nN"+format(p,",")+" - "+show_status+"\n\n"
        if show_status.lower() not in ("completed","complete","done","cancelled","canceled"):
            kb.append([InlineKeyboardButton("Cancel "+str(oid)+" ❌", callback_data="cancel_boost_"+str(oid))])
    kb.append([InlineKeyboardButton("Refresh 🔄", callback_data="my_boosts")]); kb.append([InlineKeyboardButton("Back ⬅️", callback_data="home")])
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def cancel_boost_cb(update, context):
    q=update.callback_query; await q.answer(); oid=q.data.replace("cancel_boost_","")
    conn=db(); row=conn.execute("SELECT price, external_id, status FROM boost_orders WHERE id=? AND user_id=?", (oid,q.from_user.id)).fetchone(); conn.close()
    if not row: await q.edit_message_text("Not found.", reply_markup=back_home()); return
    price,ext_id,status=row
    if status.lower() in ("completed","complete","done"): await q.edit_message_text("Already completed.", reply_markup=back_home()); return
    ok,reason=cancel_boost_strict(ext_id)
    if not ok: await q.edit_message_text("Cannot Cancel ❌\n\n"+reason, reply_markup=back_home()); return
    conn=db(); conn.execute("UPDATE boost_orders SET status='cancelled' WHERE id=?", (oid,)); conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price,q.from_user.id)); conn.commit(); conn.close()
    add_tx(q.from_user.id, price, "refund", "Refund - Boost cancelled")
    bal,_=get_balance(q.from_user.id)
    await q.edit_message_text("Cancelled ✅\nN"+format(price,",")+" refunded.\nBalance: N"+format(bal,","), reply_markup=back_home())
async def check_pay_cb(update, context):
    q=update.callback_query; await q.answer(); ref=context.user_data.get("pay_ref")
    if not ref:
        conn=db(); row=conn.execute("SELECT ref FROM payments WHERE user_id=? AND status='pending' ORDER BY rowid DESC LIMIT 1", (q.from_user.id,)).fetchone(); conn.close()
        if row: ref=row[0]
    if not ref: await q.edit_message_text("No pending payment.", reply_markup=back_home()); return
    if verify_payment(ref):
        conn=db(); row=conn.execute("SELECT amount, status FROM payments WHERE ref=?", (ref,)).fetchone()
        if row and row[1]=="pending":
            conn.execute("UPDATE payments SET status='success' WHERE ref=?", (ref,)); conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (row[0],q.from_user.id)); conn.commit()
            bal,_=get_balance(q.from_user.id); await q.edit_message_text("Payment Confirmed! ✅\n\nN"+format(row[0],",")+" added.\nBalance: N"+format(bal,","), reply_markup=back_home()); add_tx(q.from_user.id, row[0], "funding", "Funding via Paystack")
            try: await notify_all_admins(context.bot, "💰 NEW FUNDING\n\nBuyer ID: "+str(q.from_user.id)+"\n@"+str(q.from_user.username or "N/A")+"\nAmount: N"+format(row[0],",")+"\nVia: Paystack")
            except: pass
        else: await q.edit_message_text("Already confirmed.", reply_markup=back_home())
        conn.close()
    else:
        kb=[[InlineKeyboardButton("Check Again 🔄", callback_data="check_pay")],[InlineKeyboardButton("Back ⬅️", callback_data="home")]]
        await q.edit_message_text("Not confirmed yet. Wait, tap Check Again.", reply_markup=InlineKeyboardMarkup(kb))
async def show_all_users(update, context, page=0):
    q=update.callback_query; await q.answer()
    conn=db(); total=conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    rows=conn.execute("SELECT user_id, balance, spent FROM users ORDER BY balance DESC LIMIT 20 OFFSET ?", (page*20,)).fetchall(); conn.close()
    if not rows: await q.edit_message_text("No users yet.", reply_markup=back_home()); return
    text="All Users 👥 ("+str(total)+") - Page "+str(page+1)+"\n\n"
    for uid,bal,spent in rows:
        text+="ID: "+str(uid)+" | Bal: N"+format(bal,",")+" | Spent: N"+format(spent,",")+"\n"
    kb=[]
    nav=[]
    if page>0: nav.append(InlineKeyboardButton("Prev", callback_data="users_page_"+str(page-1)))
    if (page+1)*20<total: nav.append(InlineKeyboardButton("Next", callback_data="users_page_"+str(page+1)))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("Bulk Balance 💰", callback_data="bulk_balance")]); kb.append([InlineKeyboardButton("Back ⬅️", callback_data="admin")])
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_admin(update, context):
    q=update.callback_query
    if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
    await q.answer()
    kb=[[InlineKeyboardButton("Add Log (Fast - Batch) 🪵", callback_data="admin_add_log_fast")],[InlineKeyboardButton("View Logs Stock 📦", callback_data="admin_view_logs")],[InlineKeyboardButton("Edit Log Backend ✏️", callback_data="edit_log_backend")],[InlineKeyboardButton("All Orders Overview 📊", callback_data="admin_overview")],[InlineKeyboardButton("View All Users 👥", callback_data="view_all_users")],[InlineKeyboardButton("Bulk Balance (Fast) 💰", callback_data="bulk_balance")],[InlineKeyboardButton("Set Price - Change Anytime 💲", callback_data="admin_pricing")],[InlineKeyboardButton("LIVE Status 🟢", callback_data="live_status")],[InlineKeyboardButton("Manage Users 👥", callback_data="manage_users")]]
    if is_super_admin(q.from_user.username): kb.append([InlineKeyboardButton("Manage Admins ⚙️", callback_data="manage_admins")])
    kb.append([InlineKeyboardButton("Back ⬅️", callback_data="home")])
    text="Admin Panel ⚙️\n\nCurrent Price:\n5sim: x "+str(get_setting("FIVESIM_RATE"))+" + N"+format(int(get_setting("FIVESIM_PROFIT")),",")+"\nGloberboost: x "+str(get_setting("GLOBERBOOST_RATE"))+" + N"+format(int(get_setting("GLOBERBOOST_PROFIT")),",")
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_pricing(update, context):
    q=update.callback_query; await q.answer()
    kb=[[InlineKeyboardButton("Change All Prices (Bulk - 1 Message) 💲", callback_data="bulk_price")],[InlineKeyboardButton("FIVESIM Rate: "+str(get_setting("FIVESIM_RATE")), callback_data="set_fivesim_rate")],[InlineKeyboardButton("FIVESIM Profit: N"+format(int(get_setting("FIVESIM_PROFIT")),","), callback_data="set_fivesim_profit")],[InlineKeyboardButton("GLOBERBOOST Rate: "+str(get_setting("GLOBERBOOST_RATE")), callback_data="set_globerboost_rate")],[InlineKeyboardButton("GLOBERBOOST Profit: N"+format(int(get_setting("GLOBERBOOST_PROFIT")),","), callback_data="set_globerboost_profit")],[InlineKeyboardButton("Back ⬅️", callback_data="admin")]]
    await q.edit_message_text("Set Price 💲 - Change Anytime ✅\n\nCurrent:\n5sim: x "+str(get_setting("FIVESIM_RATE"))+" + N"+format(int(get_setting("FIVESIM_PROFIT")),",")+"\nGloberboost: x "+str(get_setting("GLOBERBOOST_RATE"))+" + N"+format(int(get_setting("GLOBERBOOST_PROFIT")),",")+"\n\nFormula:\n5sim: Provider x RATE + PROFIT = Sell\nGloberboost: Provider per 1k x RATE + PROFIT = Sell per 1k", reply_markup=InlineKeyboardMarkup(kb))
async def manage_admins(update, context):
    q=update.callback_query
    if not is_super_admin(q.from_user.username): await q.answer("Only Super Admin", show_alert=True); return
    await q.answer(); conn=db(); rows=conn.execute("SELECT username FROM admins").fetchall(); conn.close()
    text="Manage Admins ⚙️\n\nSuper: @hardesoy3\n\nOthers:\n"
    for r in rows: text+="@"+r[0]+"\n"
    if not rows: text+="None"
    kb=[[InlineKeyboardButton("Add Admin ➕", callback_data="add_admin")],[InlineKeyboardButton("Remove Admin ➖", callback_data="remove_admin")],[InlineKeyboardButton("Back ⬅️", callback_data="admin")]]
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def manage_users(update, context):
    q=update.callback_query
    if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
    await q.answer()
    kb=[[InlineKeyboardButton("View All Users 👥", callback_data="view_all_users")],[InlineKeyboardButton("Bulk Balance (Fast) 💰", callback_data="bulk_balance")],[InlineKeyboardButton("Add Balance (1 User) ➕", callback_data="add_balance")],[InlineKeyboardButton("Subtract Balance (1 User) ➖", callback_data="remove_balance")],[InlineKeyboardButton("Edit Balance (1 User) ✏️", callback_data="edit_balance")],[InlineKeyboardButton("Check Balance (1 User) 🔍", callback_data="check_balance")],[InlineKeyboardButton("Back ⬅️", callback_data="admin")]]
    await q.edit_message_text("Manage Users 👥 - Fast", reply_markup=InlineKeyboardMarkup(kb))
async def admin_view_logs(update, context):
    q=update.callback_query; await q.answer(); conn=db(); rows=conn.execute("SELECT id, category, title, price FROM log_products ORDER BY id DESC").fetchall(); conn.close()
    if not rows: await q.edit_message_text("No logs yet.", reply_markup=back_home()); return
    text="Your Logs Stock 📦:\n\n"
    for pid,cat,title,price in rows:
        conn2=db(); cnt=conn2.execute("SELECT COUNT(*) FROM log_stock WHERE product_id=? AND status='available'", (pid,)).fetchone()[0]; conn2.close()
        text+="["+cat+"] "+title+" - N"+format(price,",")+" | "+str(cnt)+" left\n"
    await q.edit_message_text(text, reply_markup=back_home())
async def show_admin_overview(update, context):
    q=update.callback_query; await q.answer()
    conn=db(); total_users=conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]; total_spent=conn.execute("SELECT COALESCE(SUM(spent),0) FROM users").fetchone()[0]; total_bal=conn.execute("SELECT COALESCE(SUM(balance),0) FROM users").fetchone()[0]; logs=conn.execute("SELECT COUNT(*) FROM log_stock WHERE status='sold'").fetchone()[0]; nums=conn.execute("SELECT COUNT(*) FROM number_orders").fetchone()[0]; boosts=conn.execute("SELECT COUNT(*) FROM boost_orders").fetchone()[0]; conn.close()
    text="📊 ADMIN OVERVIEW - All Orders History\n\n👥 Total Users: "+str(total_users)+"\n💰 Total Balance in Wallets: N"+format(total_bal,",")+"\n💸 Total Spent by Users: N"+format(total_spent,",")+"\n\n🪵 Logs Sold: "+str(logs)+"\n📞 Numbers Ordered: "+str(nums)+"\n🚀 Boosts Ordered: "+str(boosts)
    kb=[[InlineKeyboardButton("All Logs Orders 🪵", callback_data="overview_logs")],[InlineKeyboardButton("All Numbers Orders 📞", callback_data="overview_numbers")],[InlineKeyboardButton("All Boost Orders 🚀", callback_data="overview_boosts")],[InlineKeyboardButton("All Funding / Transactions 💰", callback_data="overview_tx")],[InlineKeyboardButton("Back ⬅️", callback_data="admin")]]
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_overview_detail(update, context, kind):
    q=update.callback_query; await q.answer(); conn=db(); text=""
    if kind=="logs":
        rows=conn.execute("SELECT s.buyer_id, p.title, p.price, s.sold_at, s.backend_details FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE s.status='sold' ORDER BY s.id DESC LIMIT 15").fetchall()
        text="🪵 All Logs Orders (Last 15)\n\n"
        for buyer,title,price,sold,backend in rows: text+="Buyer ID: "+str(buyer)+" | "+title+" | N"+format(price,",")+" | "+str(sold)+"\nBackend: "+str(backend)[:80]+"\n\n"
    elif kind=="numbers":
        rows=conn.execute("SELECT user_id, number_title, phone, price, status, created_at FROM number_orders ORDER BY id DESC LIMIT 15").fetchall()
        text="📞 All Numbers Orders (Last 15)\n\n"
        for uid,title,phone,price,status,dt in rows: text+="Buyer ID: "+str(uid)+" | "+title+" | "+phone+" | N"+format(price,",")+" | "+status+" | "+str(dt)+"\n\n"
    elif kind=="boosts":
        rows=conn.execute("SELECT user_id, title, link, price, qty, status, created_at FROM boost_orders ORDER BY id DESC LIMIT 15").fetchall()
        text="🚀 All Boost Orders (Last 15)\n\n"
        for uid,title,link,price,qty,status,dt in rows: text+="Buyer ID: "+str(uid)+" | "+title+" | Qty: "+str(qty)+" | N"+format(price,",")+" | "+status+"\nLink: "+link+"\nDate: "+str(dt)+"\n\n"
    elif kind=="tx":
        rows=conn.execute("SELECT user_id, amount, type, note, created_at FROM transactions ORDER BY id DESC LIMIT 20").fetchall()
        text="💰 All Transactions (Last 20)\n\n"
        for uid,amt,typ,note,dt in rows: text+="ID: "+str(uid)+" | "+("+" if amt>=0 else "")+"N"+format(amt,",")+" | "+note+" | "+str(dt)+"\n"
    conn.close()
    if "Buyer ID" not in text and "ID:" not in text: text="No orders yet for this type."
    kb=[[InlineKeyboardButton("Back to Overview ⬅️", callback_data="admin_overview")],[InlineKeyboardButton("Back ⬅️", callback_data="admin")]]
    await q.edit_message_text(text[:4000], reply_markup=InlineKeyboardMarkup(kb))
async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; data=q.data
    if data=="home": await start(update, context)
    elif data=="wallet": await show_wallet(update, context)
    elif data=="history": await show_history(update, context)
    elif data=="profile": await show_profile(update, context)
    elif data=="referral": await show_referral(update, context)
    elif data=="help": await show_help(update, context)
    elif data=="live_status": await show_status(update, context)
    elif data=="cat_logs": await show_category(update, context)
    elif data.startswith("log_cat_"): await show_log_products(update, context, data.replace("log_cat_",""))
    elif data.startswith("log_prod_"): await show_log_preview(update, context, data.replace("log_prod_",""))
    elif data.startswith("log_buynow_"): await buy_log_now(update, context, data.replace("log_buynow_",""))
    elif data=="search_logs":
        context.user_data["awaiting"]="search_logs"; await q.answer(); await q.edit_message_text("Type to search logs.\nExample: facebook")
    elif data=="buy_numbers": await show_buy_numbers(update, context)
    elif data.startswith("country_page_"):
        page=int(data.replace("country_page_","")); await show_countries_page(update, context, page, "")
    elif data=="search_country":
        context.user_data["awaiting"]="search_country"; await q.answer(); await q.edit_message_text("Type country.\nExample: USA or UK")
    elif data.startswith("num_country_"): await show_sim_platforms(update, context, data.replace("num_country_",""))
    elif data.startswith("sim_prod_page_"):
        page=int(data.replace("sim_prod_page_","")); await show_platforms_page(update, context, page, "")
    elif data=="search_sim_platform":
        context.user_data["awaiting"]="search_sim_platform"; await q.answer(); await q.edit_message_text("Type platform.\nExample: WhatsApp")
    elif data.startswith("num_prod_"): await buy_sim_number(update, context)
    elif data=="my_numbers": await show_my_numbers(update, context)
    elif data=="cancel_number" or data.startswith("cancel_one_"): await cancel_number_cb(update, context)
    elif data=="boost": await show_boost(update, context)
    elif data.startswith("boost_plat_page_"):
        page=int(data.replace("boost_plat_page_","")); await show_boost_platforms_page(update, context, page, "")
    elif data=="search_boost_platform":
        context.user_data["awaiting"]="search_boost_platform"; await q.answer(); await q.edit_message_text("Type platform.\nExample: TikTok")
    elif data.startswith("boost_platform_"): await show_boost_services_for_platform(update, context, data.replace("boost_platform_",""))
    elif data.startswith("boost_service_page_"):
        page=int(data.replace("boost_service_page_","")); await show_boost_services_page(update, context, page, "")
    elif data=="search_boost_service":
        context.user_data["awaiting"]="search_boost_service"; await q.answer(); await q.edit_message_text("Type service.\nExample: followers")
    elif data.startswith("buyboost_"): await buy_boost_cb(update, context)
    elif data=="my_boosts": await show_my_boosts(update, context)
    elif data.startswith("cancel_boost_"): await cancel_boost_cb(update, context)
    elif data=="check_pay": await check_pay_cb(update, context)
    elif data=="admin": await show_admin(update, context)
    elif data=="admin_pricing": await show_pricing(update, context)
    elif data=="manage_admins": await manage_admins(update, context)
    elif data=="manage_users": await manage_users(update, context)
    elif data=="admin_view_logs": await admin_view_logs(update, context)
    elif data=="admin_overview": await show_admin_overview(update, context)
    elif data=="overview_logs": await show_overview_detail(update, context, "logs")
    elif data=="overview_numbers": await show_overview_detail(update, context, "numbers")
    elif data=="overview_boosts": await show_overview_detail(update, context, "boosts")
    elif data=="overview_tx": await show_overview_detail(update, context, "tx")
    elif data=="edit_log_backend":
        if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
        context.user_data["awaiting"]="edit_log_search"; await q.answer(); await q.edit_message_text("Edit Log Backend ✏️\n\nSend part of backend to find am.\nExample: a@gmail.com\nOr send Product Title.")
    elif data.startswith("edit_one_log_"):
        sid=data.replace("edit_one_log_",""); context.user_data["edit_log_id"]=sid; context.user_data["awaiting"]="edit_log_new_backend"; await q.answer()
        conn=db(); row=conn.execute("SELECT backend_details FROM log_stock WHERE id=?", (sid,)).fetchone(); conn.close()
        old=row[0] if row else ""
        await q.edit_message_text("Edit Log #"+str(sid)+"\n\nOld Backend:\n"+old+"\n\nSend NEW backend details now.")
    elif data=="view_all_users": await show_all_users(update, context, 0)
    elif data.startswith("users_page_"):
        page=int(data.replace("users_page_","")); await show_all_users(update, context, page)
    elif data=="bulk_balance":
        if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
        context.user_data["awaiting"]="bulk_balance"; await q.answer(); await q.edit_message_text("Bulk Balance 💰 - FAST\n\n7383783837 | +500 | Add fund\n9278872747 | 500 | New balance\n9582647737 | -500 | Subtract fund")
    elif data=="bulk_price":
        if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
        context.user_data["awaiting"]="bulk_price"; await q.answer(); await q.edit_message_text("Change All Prices 💲 - 1 Message ✅\n\nCurrent:\nFIVESIM_RATE | "+str(get_setting("FIVESIM_RATE"))+"\nFIVESIM_PROFIT | "+str(int(get_setting("FIVESIM_PROFIT")))+"\nGLOBERBOOST_RATE | "+str(get_setting("GLOBERBOOST_RATE"))+"\nGLOBERBOOST_PROFIT | "+str(int(get_setting("GLOBERBOOST_PROFIT")))+"\n\nSend like this:\n\nFIVESIM_RATE | 1600\nFIVESIM_PROFIT | 1000\nGLOBERBOOST_RATE | 1500\nGLOBERBOOST_PROFIT | 1000")
    elif data=="add_funds":
        context.user_data["awaiting"]="add_funds_amount"; await q.answer(); await q.edit_message_text("How much? 💰\nExample: 1000\nMin: N100", reply_markup=back_home())
    elif data=="admin_add_log_fast":
        if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
        context.user_data["awaiting"]="add_log_batch"; await q.answer(); await q.edit_message_text("Add Log 🪵 - BATCH\n\nFacebook | USA Facebook Log | 5000\nhttps://... | Email: xxx Pass: xxx")
    elif data in ("set_fivesim_rate","set_fivesim_profit","set_globerboost_rate","set_globerboost_profit","set_number_rate","set_number_profit","set_boost_rate","set_boost_profit"):
        mapping={"set_fivesim_rate":"FIVESIM_RATE","set_fivesim_profit":"FIVESIM_PROFIT","set_globerboost_rate":"GLOBERBOOST_RATE","set_globerboost_profit":"GLOBERBOOST_PROFIT","set_number_rate":"FIVESIM_RATE","set_number_profit":"FIVESIM_PROFIT","set_boost_rate":"GLOBERBOOST_RATE","set_boost_profit":"GLOBERBOOST_PROFIT"}
        key=mapping[data]; context.user_data["setting_key"]=key; context.user_data["awaiting"]="set_setting_value"; await q.answer(); await q.edit_message_text("Send new value for "+key+"\nCurrent: "+str(get_setting(key))+"\n\nExample: 1600 or 1000")
    elif data=="add_admin":
        if not is_super_admin(q.from_user.username): await q.answer("Only Super Admin", show_alert=True); return
        context.user_data["awaiting"]="add_admin"; await q.answer(); await q.edit_message_text("Send username.")
    elif data=="remove_admin":
        if not is_super_admin(q.from_user.username): await q.answer("Only Super Admin", show_alert=True); return
        context.user_data["awaiting"]="remove_admin"; await q.answer(); await q.edit_message_text("Send username to remove.")
    elif data=="add_balance":
        if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
        context.user_data["awaiting"]="add_bal_id"; await q.answer(); await q.edit_message_text("Send User ID.")
    elif data=="remove_balance":
        if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
        context.user_data["awaiting"]="remove_bal_id"; await q.answer(); await q.edit_message_text("Send User ID.")
    elif data=="edit_balance":
        if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
        context.user_data["awaiting"]="edit_bal_id"; await q.answer(); await q.edit_message_text("Send User ID.")
    elif data=="check_balance":
        if not is_admin(q.from_user.username): await q.answer("Not authorized", show_alert=True); return
        context.user_data["awaiting"]="check_bal_id"; await q.answer(); await q.edit_message_text("Send User ID.")
    else: await q.answer()
async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text: return
    text=update.message.text.strip(); user=update.effective_user; get_user(user.id)
    if text=="/cancel": context.user_data["awaiting"]=None; await update.message.reply_text("Cancelled.", reply_markup=main_menu(user)); return
    if text.startswith("/"): return
    awaiting=context.user_data.get("awaiting")
    if awaiting=="bulk_price":
        lines=[l.strip() for l in text.split("\n") if l.strip()]
        allowed={"FIVESIM_RATE","FIVESIM_PROFIT","GLOBERBOOST_RATE","GLOBERBOOST_PROFIT","NUMBER_RATE","NUMBER_PROFIT","BOOST_RATE","BOOST_PROFIT"}
        results=[]
        for ln in lines:
            parts=[p.strip() for p in ln.split("|")]
            if len(parts)!=2: continue
            key=parts[0].upper(); val_s=parts[1]
            if key not in allowed: continue
            try: val=float(val_s.replace(",",""))
            except: continue
            set_setting(key,val); results.append(key+" = "+str(val))
        context.user_data["awaiting"]=None
        if not results: await update.message.reply_text("No valid price. Send like: FIVESIM_PROFIT | 1000", reply_markup=main_menu(user)); return
        msg="Price Updated ✅\n\n"+"\n".join(results)+"\n\nCurrent:\n5sim: x "+str(get_setting("FIVESIM_RATE"))+" + N"+format(int(get_setting("FIVESIM_PROFIT")),",")+"\nGloberboost: x "+str(get_setting("GLOBERBOOST_RATE"))+" + N"+format(int(get_setting("GLOBERBOOST_PROFIT")),",")
        await update.message.reply_text(msg, reply_markup=main_menu(user)); return
    if awaiting=="bulk_balance":
        lines=[l.strip() for l in text.split("\n") if l.strip()]
        results=[]; errors=[]
        for ln in lines:
            parts=[p.strip() for p in ln.split("|")]
            if len(parts)<2: errors.append(ln+" - Wrong format"); continue
            uid_s=parts[0]; amt_s=parts[1]; reason=parts[2] if len(parts)>2 else "Bulk update"
            try: uid=int(uid_s)
            except: errors.append(ln+" - Bad ID"); continue
            amt_s_clean=amt_s.replace(",","").replace("N","").strip()
            try:
                if amt_s_clean.startswith("+"): amt=int(amt_s_clean[1:]); mode="add"
                elif amt_s_clean.startswith("-"): amt=int(amt_s_clean[1:]); mode="sub"
                else: amt=int(amt_s_clean); mode="set"
            except: errors.append(ln+" - Bad amount"); continue
            get_user(uid); old,_=get_balance(uid); conn=db()
            if mode=="add": conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amt,uid)); new_bal=old+amt; diff=amt
            elif mode=="sub": conn.execute("UPDATE users SET balance = MAX(balance - ?, 0) WHERE user_id=?", (amt,uid)); new_bal=max(old-amt,0); diff=-amt
            else: conn.execute("UPDATE users SET balance=? WHERE user_id=?", (amt,uid)); new_bal=amt; diff=amt-old
            conn.commit(); conn.close(); add_tx(uid, diff, "funding", "Bulk: "+reason)
            results.append(str(uid)+" | "+amt_s+" | "+reason+" => New: N"+format(new_bal,","))
        context.user_data["awaiting"]=None
        msg="Bulk Balance Done ✅\n\n"
        if results: msg+="\n".join(results)+"\n\n"
        if errors: msg+="Errors:\n"+"\n".join(errors)
        await update.message.reply_text(msg, reply_markup=main_menu(user)); return
    if awaiting=="add_log_batch":
        lines=[l.strip() for l in text.split("\n") if l.strip()]
        if len(lines)<2: await update.message.reply_text("Need at least 2 lines.", reply_markup=main_menu(user)); return
        first=[p.strip() for p in lines[0].split("|")]
        if len(first)!=3: await update.message.reply_text("Line 1 must be: Category | Title | Price", reply_markup=main_menu(user)); return
        cat, title, price_s = first
        try: price=int(price_s.replace(",","").replace("N","").strip())
        except: await update.message.reply_text("Price must be number.", reply_markup=main_menu(user)); return
        stocks=[]
        for ln in lines[1:]:
            parts=[p.strip() for p in ln.split("|")]
            if len(parts)<2: continue
            profile=parts[0]; backend="|".join(parts[1:]).strip()
            if profile.lower()=="skip": profile=""
            if not backend: continue
            stocks.append((profile, backend))
        if not stocks: await update.message.reply_text("No valid stock lines.", reply_markup=main_menu(user)); return
        conn=db(); row=conn.execute("SELECT id FROM log_products WHERE category=? AND title=? AND price=?", (cat,title,price)).fetchone()
        if row: pid=row[0]
        else:
            cur=conn.cursor(); cur.execute("INSERT INTO log_products (category, title, description, price) VALUES (?, ?, ?, ?)", (cat,title,title,price)); pid=cur.lastrowid; conn.commit()
        for profile, backend in stocks: conn.execute("INSERT INTO log_stock (product_id, profile_link, backend_details, status) VALUES (?, ?, ?, 'available')", (pid, profile, backend))
        conn.commit(); cnt=conn.execute("SELECT COUNT(*) FROM log_stock WHERE product_id=? AND status='available'", (pid,)).fetchone()[0]; conn.close()
        context.user_data["awaiting"]=None
        await update.message.reply_text("Added ✅ - BATCH\n\n"+cat+" | "+title+" | N"+format(price,",")+"\nAdded: "+str(len(stocks))+" logs\nTotal: "+str(cnt)+" left", reply_markup=main_menu(user)); return
    if awaiting=="edit_log_search":
        conn=db(); rows=conn.execute("SELECT s.id, p.title, s.backend_details, s.profile_link FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE s.backend_details LIKE ? OR p.title LIKE ? ORDER BY s.id DESC LIMIT 10", ("%"+text+"%","%"+text+"%")).fetchall(); conn.close()
        if not rows: await update.message.reply_text("No log found for: "+text, reply_markup=main_menu(user)); return
        context.user_data["awaiting"]=None
        kb=[]
        for sid,title,backend,profile in rows: kb.append([InlineKeyboardButton("#"+str(sid)+" | "+title+" | "+backend[:30], callback_data="edit_one_log_"+str(sid))])
        kb.append([InlineKeyboardButton("Back ⬅️", callback_data="admin")])
        await update.message.reply_text("Found "+str(len(rows))+" logs - Tap one to edit backend:", reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="edit_log_new_backend":
        sid=context.user_data.get("edit_log_id")
        conn=db(); conn.execute("UPDATE log_stock SET backend_details=? WHERE id=?", (text, sid)); conn.commit(); conn.close()
        context.user_data["awaiting"]=None
        await update.message.reply_text("Log #"+str(sid)+" backend don update ✅\n\nNew Backend:\n"+text, reply_markup=main_menu(user)); return
    if awaiting=="boost_quantity":
        try: qty=int(text.replace(",",""))
        except: await update.message.reply_text("Send number only. Example: 5000"); return
        min_q=context.user_data.get("boost_min",10); max_q=context.user_data.get("boost_max",10000)
        if qty<min_q or qty>max_q: await update.message.reply_text("Must be "+str(min_q)+" to "+str(max_q)+"."); return
        rate=context.user_data.get("boost_rate",1000); total=calc_boost_price_for_qty(rate,qty)
        context.user_data["boost_qty"]=qty; context.user_data["boost_price"]=total; bal,_=get_balance(user.id)
        if bal<total:
            context.user_data["awaiting"]=None; await update.message.reply_text("Need N"+format(total,",")+".\nBalance: N"+format(bal,","), reply_markup=main_menu(user)); return
        context.user_data["awaiting"]="boost_link"
        await update.message.reply_text("Qty: "+str(qty)+"\nTotal: N"+format(total,",")+"\n\nSend your link.", reply_markup=main_menu(user)); return
    if awaiting=="search_logs":
        context.user_data["awaiting"]=None
        conn=db(); rows=conn.execute("SELECT id, category, title, description, price FROM log_products WHERE title LIKE ? OR category LIKE ? OR description LIKE ?", ("%"+text+"%","%"+text+"%","%"+text+"%")).fetchall(); conn.close()
        if not rows: await update.message.reply_text("No logs for: "+text, reply_markup=main_menu(user)); return
        kb=[]
        for pid,cat,title,desc,price in rows[:8]:
            conn2=db(); cnt=conn2.execute("SELECT COUNT(*) FROM log_stock WHERE product_id=? AND status='available'", (pid,)).fetchone()[0]; conn2.close()
            kb.append([InlineKeyboardButton(title+" - N"+format(price,",")+" ("+str(cnt)+" left)", callback_data="log_prod_"+str(pid))])
        kb.append([InlineKeyboardButton("Back ⬅️", callback_data="cat_logs")])
        await update.message.reply_text("Search: "+text, reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="search_country":
        context.user_data["awaiting"]=None; countries=context.user_data.get("sim_countries",[])
        filtered=[(c,n) for c,n in countries if match_country(text, c, n)]
        if not filtered: await update.message.reply_text("No country: "+text+" - Total: "+str(len(countries))+"\nTry USA, UK, Canada, or tap Next.", reply_markup=main_menu(user)); return
        kb=[[InlineKeyboardButton(display_country(name), callback_data="num_country_"+str(code))] for code,name in filtered[:8]]; kb.append([InlineKeyboardButton("Back ⬅️", callback_data="buy_numbers")])
        await update.message.reply_text("Search: "+text+" ("+str(len(filtered))+" found)", reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="search_sim_platform":
        context.user_data["awaiting"]=None; prods=context.user_data.get("sim_prods",[])
        filtered=[(c,n,p) for c,n,p in prods if norm(text) in norm(n)]
        if not filtered: await update.message.reply_text("No platform: "+text, reply_markup=main_menu(user)); return
        kb=[]
        for code,name,prov in filtered[:8]:
            sell=calc_number_price(prov); kb.append([InlineKeyboardButton(display_platform(name)+" - N"+format(sell,","), callback_data="num_prod_"+str(code))])
        kb.append([InlineKeyboardButton("Back ⬅️", callback_data="buy_numbers")])
        await update.message.reply_text("Search: "+text, reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="search_boost_platform":
        context.user_data["awaiting"]=None; plats=context.user_data.get("boost_platforms",[])
        filtered=[p for p in plats if norm(text) in norm(p)]
        if not filtered: await update.message.reply_text("No platform: "+text, reply_markup=main_menu(user)); return
        kb=[[InlineKeyboardButton(display_platform(p), callback_data="boost_platform_"+p)] for p in filtered[:8]]; kb.append([InlineKeyboardButton("Back ⬅️", callback_data="boost")])
        await update.message.reply_text("Search: "+text, reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="search_boost_service":
        context.user_data["awaiting"]=None; services=context.user_data.get("boost_filtered_services",[])
        filtered=[(s,n,r,mn,mx) for s,n,r,mn,mx in services if norm(text) in norm(n)]
        if not filtered: await update.message.reply_text("No service: "+text, reply_markup=main_menu(user)); return
        kb=[]
        for sid,name,rate,mn,mx in filtered[:8]:
            sell_1k=calc_boost_price_for_qty(rate,1000); kb.append([InlineKeyboardButton(name+" - N"+format(sell_1k,",")+" / 1k", callback_data="buyboost_"+str(sid))])
        kb.append([InlineKeyboardButton("Back ⬅️", callback_data="boost")])
        await update.message.reply_text("Search: "+text, reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="add_funds_amount":
        try: amount=int(text)
        except: await update.message.reply_text("Send number. Example: 1000"); return
        if amount<100: await update.message.reply_text("Min N100."); return
        ref,url=create_payment(user.id, amount)
        if not url: await update.message.reply_text("Payment link failed."); context.user_data["awaiting"]=None; return
        context.user_data["pay_ref"]=ref; context.user_data["awaiting"]=None
        kb=[[InlineKeyboardButton("Pay Now 💳", url=url)],[InlineKeyboardButton("I Have Paid ✅", callback_data="check_pay")],[InlineKeyboardButton("Back ⬅️", callback_data="home")]]
        await update.message.reply_text("Add N"+format(amount,",")+", tap Pay Now, then tap I Have Paid.", reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="boost_link":
        if not text.startswith("http"): await update.message.reply_text("Send valid link https://"); return
        title=context.user_data.get("boost_title"); price=context.user_data.get("boost_price"); sid=context.user_data.get("boost_service_id",""); qty=context.user_data.get("boost_qty",1000)
        bal,_=get_balance(user.id)
        if bal<price: context.user_data["awaiting"]=None; await update.message.reply_text("Need N"+format(price,",")+".\nBalance: N"+format(bal,","), reply_markup=main_menu(user)); return
        success,ext,err=buy_boost_real(sid, text, qty); context.user_data["awaiting"]=None
        if not success: await update.message.reply_text("Failed: "+err+"\n\nNo money deducted.", reply_markup=main_menu(user)); return
        conn=db(); conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price,price,user.id))
        conn.execute("INSERT INTO boost_orders (user_id, title, link, price, qty, status, external_id, created_at) VALUES (?, ?, ?, ?, ?, 'processing', ?, ?)", (user.id,title,text,price,qty,ext,datetime.now().strftime("%Y-%m-%d %H:%M"))); conn.commit(); conn.close()
        add_tx(user.id, -price, "purchase", "Bought "+title+" x"+str(qty))
        try: await notify_all_admins(context.bot, "🚀 NEW BOOST ORDER\n\nBuyer ID: "+str(user.id)+"\n@"+str(user.username or "N/A")+"\n\nService: "+title+"\nQty: "+str(qty)+"\nLink: "+text+"\nPrice: N"+format(price,",")+"\nOrder ID: "+str(ext))
        except: pass
        await update.message.reply_text("Boost Placed ✅ - LIVE 🟢\n\n"+title+"\nQty: "+str(qty)+"\nLink: "+text+"\nN"+format(price,",")+"\nOrder: "+str(ext), reply_markup=main_menu(user)); return
    if awaiting=="set_setting_value":
        try: val=float(text)
        except: await update.message.reply_text("Send number."); return
        key=context.user_data["setting_key"]; set_setting(key,val); context.user_data["awaiting"]=None
        await update.message.reply_text(key+" set to "+str(val)+" ✅\n\n5sim: x "+str(get_setting("FIVESIM_RATE"))+" + N"+format(int(get_setting("FIVESIM_PROFIT")),",")+"\nGloberboost: x "+str(get_setting("GLOBERBOOST_RATE"))+" + N"+format(int(get_setting("GLOBERBOOST_PROFIT")),","), reply_markup=main_menu(user)); return
    if awaiting=="add_admin":
        username=text.replace("@","").strip().lower()
        if is_super_admin(username): await update.message.reply_text("Already Super."); context.user_data["awaiting"]=None; return
        conn=db(); conn.execute("INSERT OR IGNORE INTO admins (username, added_by) VALUES (?, ?)", (username,SUPER_ADMIN)); conn.commit(); conn.close(); context.user_data["awaiting"]=None
        await update.message.reply_text("@"+username+" don become admin.", reply_markup=main_menu(user)); return
    if awaiting=="remove_admin":
        username=text.replace("@","").strip().lower()
        if is_super_admin(username): await update.message.reply_text("Cannot remove Super."); context.user_data["awaiting"]=None; return
        conn=db(); conn.execute("DELETE FROM admins WHERE username=?", (username,)); conn.commit(); conn.close(); context.user_data["awaiting"]=None
        await update.message.reply_text("@"+username+" don comot.", reply_markup=main_menu(user)); return
    if awaiting=="add_bal_id":
        try: uid=int(text)
        except: await update.message.reply_text("Send ID."); return
        context.user_data["target_id"]=uid; get_user(uid); bal,_=get_balance(uid); context.user_data["awaiting"]="add_bal_amount"
        await update.message.reply_text("User "+str(uid)+"\nBalance: N"+format(bal,",")+"\nHow much to ADD?"); return
    if awaiting=="add_bal_amount":
        try: amount=int(text)
        except: await update.message.reply_text("Send number."); return
        context.user_data["bal_amount"]=amount; context.user_data["awaiting"]="add_bal_reason"; await update.message.reply_text("Reason?"); return
    if awaiting=="add_bal_reason":
        uid=context.user_data["target_id"]; amount=context.user_data["bal_amount"]
        conn=db(); conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount,uid)); conn.commit(); conn.close()
        add_tx(uid, amount, "funding", "Admin: "+text); bal,_=get_balance(uid); context.user_data["awaiting"]=None
        await update.message.reply_text("Added N"+format(amount,",")+" to "+str(uid)+"\nNew: N"+format(bal,","), reply_markup=main_menu(user)); return
    if awaiting=="remove_bal_id":
        try: uid=int(text)
        except: await update.message.reply_text("Send ID."); return
        context.user_data["target_id"]=uid; get_user(uid); bal,_=get_balance(uid); context.user_data["awaiting"]="remove_bal_amount"
        await update.message.reply_text("User "+str(uid)+"\nBalance: N"+format(bal,",")+"\nHow much to SUBTRACT?"); return
    if awaiting=="remove_bal_amount":
        try: amount=int(text)
        except: await update.message.reply_text("Send number."); return
        context.user_data["bal_amount"]=amount; context.user_data["awaiting"]="remove_bal_reason"; await update.message.reply_text("Reason?"); return
    if awaiting=="remove_bal_reason":
        uid=context.user_data["target_id"]; amount=context.user_data["bal_amount"]
        conn=db(); conn.execute("UPDATE users SET balance = MAX(balance - ?, 0) WHERE user_id=?", (amount,uid)); conn.commit(); conn.close()
        add_tx(uid, -amount, "admin_adjust", "Admin: "+text); bal,_=get_balance(uid); context.user_data["awaiting"]=None
        await update.message.reply_text("Subtracted N"+format(amount,",")+" from "+str(uid)+"\nNew: N"+format(bal,","), reply_markup=main_menu(user)); return
    if awaiting=="edit_bal_id":
        try: uid=int(text)
        except: await update.message.reply_text("Send ID."); return
        context.user_data["target_id"]=uid; get_user(uid); bal,_=get_balance(uid); context.user_data["awaiting"]="edit_bal_amount"
        await update.message.reply_text("User "+str(uid)+"\nBalance: N"+format(bal,",")+"\nNew balance?"); return
    if awaiting=="edit_bal_amount":
        try: new_bal=int(text)
        except: await update.message.reply_text("Send number."); return
        context.user_data["bal_amount"]=new_bal; context.user_data["awaiting"]="edit_bal_reason"; await update.message.reply_text("Reason?"); return
    if awaiting=="edit_bal_reason":
        uid=context.user_data["target_id"]; new_bal=context.user_data["bal_amount"]; old,_=get_balance(uid)
        conn=db(); conn.execute("UPDATE users SET balance=? WHERE user_id=?", (new_bal,uid)); conn.commit(); conn.close()
        add_tx(uid, new_bal-old, "funding", "Admin: "+text); context.user_data["awaiting"]=None
        await update.message.reply_text("Balance for "+str(uid)+" set to N"+format(new_bal,","), reply_markup=main_menu(user)); return
    if awaiting=="check_bal_id":
        try: uid=int(text)
        except: await update.message.reply_text("Send ID."); return
        bal,spent=get_balance(uid); context.user_data["awaiting"]=None
        await update.message.reply_text("User: "+str(uid)+"\nBalance: N"+format(bal,",")+"\nSpent: N"+format(spent,","), reply_markup=main_menu(user)); return
    await update.message.reply_text("Tap a button.", reply_markup=main_menu(user))
async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.username): await update.message.reply_text("Not authorized"); return
    await update.message.reply_text(get_all_status())
async def cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["awaiting"]=None; await update.message.reply_text("Cancelled.", reply_markup=main_menu(update.effective_user))
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE): logger.error("Error: "+str(context.error))
def main():
    if not BOT_TOKEN: print("ERROR: BOT_TOKEN not set"); return
    db()
    app=Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("status", status_cmd))
    app.add_handler(CommandHandler("cancel", cancel_cmd))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    app.add_error_handler(error_handler)
    print("Bot starting...")
    Thread(target=run_web, daemon=True).start()
    Thread(target=notification_worker, args=(app.bot,), daemon=True).start()
    app.run_polling(drop_pending_updates=True)
if __name__=="__main__": main()
