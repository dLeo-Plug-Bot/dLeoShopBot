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
def display_platform(name): return str(name)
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
            if cid.strip(): await bot.send_message(chat_id=int(cid.strip()), text=text, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Admin Panel ⚙️", callback_data="admin")],[InlineKeyboardButton("Home 🏠", callback_data="home")]]))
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
    if not FIVESIM_API_URL or not FIVESIM_API_KEY: return "OFF"
    try:
        r=requests.get(sim_base()+"/user/profile", headers=sim_headers(), timeout=12)
        if r.status_code==200:
            d=r.json(); return "ONLINE - Balance: "+str(d.get("balance", d.get("Balance","")))
        return "Code "+str(r.status_code)
    except Exception as e: return "OFF"
def get_boost_status():
    if not GLOBERBOOST_API_URL or not GLOBERBOOST_API_KEY: return "OFF"
    try:
        r=requests.post(GLOBERBOOST_API_URL, data={"key":GLOBERBOOST_API_KEY,"action":"balance"}, timeout=12)
        d=r.json()
        if "balance" in d: return "ONLINE - Balance: "+str(d["balance"])
        return "ONLINE"
    except Exception as e: return "OFF"
def get_all_status():
    conn=db(); c=conn.execute("SELECT COUNT(*) FROM log_stock WHERE status='available'").fetchone()[0]; conn.close()
    return "LIVE STOCK STATUS\n\nNumbers: "+get_numbers_status()+"\n\nBoost: "+get_boost_status()+"\n\nLogs: "+str(c)+" logs available\n"
def get_number_status(ext_id):
    if not ext_id or str(ext_id).startswith("manual_"): return "ACTIVE"
    try:
        r=requests.get(sim_base()+"/user/check/"+str(ext_id), headers=sim_headers(), timeout=12)
        return str(r.json().get("status","ACTIVE")).upper()
    except: return "ACTIVE"
def get_sms_code(ext_id):
    if not ext_id or str(ext_id).startswith("manual_"): return ""
    try:
        r=requests.get(sim_base()+"/user/check/"+str(ext_id), headers=sim_headers(), timeout=12)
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
        r=requests.get(sim_base()+"/user/sms/"+str(ext_id), headers=sim_headers(), timeout=12)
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
    if not ext_id or str(ext_id).startswith("manual_"):
        return False, "No real order ID - cannot cancel from provider"
    try:
        r = requests.get(sim_base() + "/user/cancel/" + str(ext_id), headers=sim_headers(), timeout=15)
        txt = (r.text or "").strip()
        logger.info(f"REAL CANCEL {ext_id} -> {r.status_code} {txt[:300]}")
        try: d = r.json()
        except: d = {}
        status = str(d.get("status", "")).upper() if isinstance(d, dict) else ""
        if r.status_code == 200 and status in ("CANCELED", "CANCELLED"):
            return True, "cancelled"
        if r.status_code == 200 and "cancel" in txt.lower():
            live = get_number_status(ext_id)
            if live in ("CANCELED", "CANCELLED", "EXPIRED"):
                return True, "cancelled"
        if "code" in txt.lower() or "sms" in txt.lower():
            return False, "Code don enter already - cannot cancel. Check My Numbers for your code."
        if "wait" in txt.lower():
            return False, "You need to wait a little before you can cancel this number. Try again in 2 mins."
        if txt:
            return False, "Cannot cancel now. Real reply: " + txt[:150]
        return False, "Cannot cancel now. Provider no gree."
    except Exception as e:
        logger.error(f"REAL CANCEL ERROR {ext_id} {e}")
        return False, "Cannot cancel now - network error. Try again."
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
def parse_platforms_with_operators(d):
    out=[]
    if isinstance(d,dict):
        for k,v in d.items():
            if isinstance(v,dict):
                name=str(v.get("name", v.get("title", k)))
                raw_price=v.get("price", v.get("cost", v.get("Price", {})))
                ops={}
                if isinstance(raw_price, dict):
                    for op, pr in raw_price.items():
                        try: ops[str(op)]=float(pr)
                        except: pass
                elif isinstance(raw_price,(int,float)):
                    ops={"any":float(raw_price)}
                elif isinstance(raw_price,str):
                    try: ops={"any":float(raw_price)}
                    except: pass
                if not ops: ops={"any":500.0}
                out.append((str(k), name, ops))
            elif isinstance(v,str): out.append((str(k),v,{"any":500.0}))
            elif isinstance(v,(int,float)): out.append((str(k),str(k),{"any":float(v)}))
    elif isinstance(d,list):
        for x in d:
            if isinstance(x,dict):
                raw=x.get("price",500)
                ops={"any":float(raw)} if not isinstance(raw,dict) else {str(k):float(v) for k,v in raw.items()}
                out.append((str(x.get("code", x.get("id"))), str(x.get("name", x.get("title"))), ops))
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
            out=parse_platforms_with_operators(r.json())
            if out: return out
        except Exception as e: logger.error("platforms "+url+" "+str(e))
    return []
def fetch_operators_for_country(country_code):
    urls=[sim_base()+"/guest/operators", sim_base()+"/user/operators", sim_base()+"/guest/operators/"+str(country_code)]
    ops=[]
    for url in urls:
        try:
            r=requests.get(url, headers=sim_headers(), timeout=12)
            if r.status_code!=200: continue
            d=r.json()
            if isinstance(d, list):
                for x in d:
                    if isinstance(x, dict):
                        code=str(x.get("code", x.get("id", x.get("operator", ""))))
                        if code: ops.append(code)
                    elif isinstance(x, str): ops.append(x)
            elif isinstance(d, dict):
                for k,v in d.items():
                    if isinstance(v, list):
                        for x in v:
                            if isinstance(x, dict):
                                code=str(x.get("code", x.get("id", "")))
                                if code: ops.append(code)
                            else: ops.append(str(x))
                    else: ops.append(str(k))
            if ops: break
        except Exception as e: logger.error("operators "+url+" "+str(e)); continue
    seen=set(); uniq=[]
    for o in ops:
        if o not in seen: uniq.append(o); seen.add(o)
    if not uniq: uniq=["1","63","23","11","5","any"]
    return uniq
def fetch_servers_for_product(country_code, product_code):
    # LIVE: returns [(operator, provider_price, count_available)] sorted cheapest first
    # Try 1: /guest/products/{country} returns Price dict + Count dict per product
    try:
        r=requests.get(sim_base()+"/guest/products/"+str(country_code), headers=sim_headers(), timeout=12)
        if r.status_code==200:
            d=r.json()
            if isinstance(d, dict):
                for k,v in d.items():
                    if str(k).lower()==str(product_code).lower() and isinstance(v, dict):
                        price_dict=v.get("price", v.get("Price", {}))
                        count_dict=v.get("count", v.get("Count", v.get("counts", v.get("quantity", {}))))
                        if isinstance(price_dict, dict) and len(price_dict)>1:
                            servers=[]
                            for op, pr in price_dict.items():
                                try: p=float(pr)
                                except: continue
                                cnt=0
                                if isinstance(count_dict, dict):
                                    try: cnt=int(count_dict.get(str(op), count_dict.get(op, 0)))
                                    except: cnt=0
                                elif isinstance(count_dict,(int,float)): cnt=int(count_dict)
                                servers.append((str(op), p, cnt))
                            if servers:
                                servers=sorted(servers, key=lambda x: x[1])
                                print(f"REAL SERVERS {country_code} {product_code} -> {servers}")
                                return servers
    except Exception as e: logger.error("servers direct "+str(e))
    # Try 2: per-operator fetch
    operators=fetch_operators_for_country(country_code)
    servers=[]
    for op in operators:
        if str(op).lower()=="any": continue
        try:
            for url in [sim_base()+f"/guest/products/{country_code}/{op}", sim_base()+f"/user/products/{country_code}/{op}"]:
                try:
                    r=requests.get(url, headers=sim_headers(), timeout=10)
                    if r.status_code!=200: continue
                    d=r.json()
                    found_price=None; found_cnt=0
                    if isinstance(d, dict):
                        for k,v in d.items():
                            if str(k).lower()==str(product_code).lower():
                                if isinstance(v, dict):
                                    raw=v.get("price", v.get("cost", v.get("Price")))
                                    if isinstance(raw, dict):
                                        if str(op) in raw: found_price=float(raw[str(op)])
                                        elif len(raw)>0: found_price=float(list(raw.values())[0])
                                    elif raw is not None: found_price=float(raw)
                                    cnt_raw=v.get("count", v.get("Count", v.get("quantity", 0)))
                                    if isinstance(cnt_raw, dict):
                                        try: found_cnt=int(cnt_raw.get(str(op), 0))
                                        except: found_cnt=0
                                    elif isinstance(cnt_raw,(int,float)): found_cnt=int(cnt_raw)
                                elif isinstance(v,(int,float)): found_price=float(v)
                                break
                    if found_price is not None:
                        servers.append((str(op), float(found_price), int(found_cnt))); break
                except: continue
        except: continue
    servers=sorted(servers, key=lambda x: x[1])
    if not servers:
        prods=fetch_platforms(country_code)
        for code,name,ops in prods:
            if code==product_code:
                return [(op,pr,0) for op,pr in sorted(ops.items(), key=lambda x: x[1])]
    print(f"REAL SERVERS {country_code} {product_code} -> {servers}")
    return servers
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
def buy_number(country_code, product, operator):
    prod=str(product).lower().strip(); op=str(operator).strip()
    urls=[sim_base()+"/user/buy/activation/"+str(country_code)+"/"+op+"/"+prod, sim_base()+"/user/buy/activation/"+str(country_code)+"/"+op+"/"+str(product)]
    last_err=""
    for url in urls:
        try:
            r=requests.get(url, headers=sim_headers(), timeout=15)
            txt=(r.text or "").strip()
            if not txt:
                last_err="No number available for this server now - try another server"; continue
            try: d=r.json()
            except: last_err="No number available for this server now"; continue
            phone=d.get("phone") or d.get("number")
            if phone:
                exp_mins=parse_expires_to_mins(d.get("expires", d.get("expire", 15)))
                real_price=d.get("price") or d.get("cost")
                try: real_price=float(real_price)
                except: real_price=None
                return True, phone, str(d.get("id") or d.get("order_id")), exp_mins, "", real_price, str(d.get("operator",op))
            last_err="Out of stock for this server now"; break
        except Exception as e: last_err="No number available for this server now"
    return False,None,None,0,last_err or "Out of stock", None, ""
def get_boost_order_status(ext_id):
    if not ext_id or str(ext_id).startswith("manual_"): return "In Progress"
    try:
        r=requests.post(GLOBERBOOST_API_URL, data={"key":GLOBERBOOST_API_KEY,"action":"status","order":ext_id}, timeout=12)
        return str(r.json().get("status","In Progress"))
    except: return "In Progress"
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
        return False,None,"Cannot place this boost now - try again. Real reply: "+str(d)[:150]
    except Exception as e: return False,None,"Cannot place this boost now - network error"
def main_menu(user):
    kb=[[InlineKeyboardButton("BUY LOGS 🪵 - LIVE", callback_data="cat_logs")],[InlineKeyboardButton("BUY NUMBERS 📞 - LIVE", callback_data="buy_numbers")],[InlineKeyboardButton("BOOST 🚀 - LIVE", callback_data="boost")],[InlineKeyboardButton("Wallet 💰", callback_data="wallet"), InlineKeyboardButton("Profile 👤", callback_data="profile")],[InlineKeyboardButton("Referral 🎁", callback_data="referral"), InlineKeyboardButton("Help 🛠️", callback_data="help")]]
    if getattr(user,"username",None) and is_admin(user.username): kb.append([InlineKeyboardButton("Admin Panel ⚙️", callback_data="admin")])
    kb.append([InlineKeyboardButton("Home 🏠", callback_data="home")])
    return InlineKeyboardMarkup(kb)
def back_home(): return InlineKeyboardMarkup([[InlineKeyboardButton("Back ⬅️", callback_data="home")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
def wallet_kb(): return InlineKeyboardMarkup([[InlineKeyboardButton("Add Funds 💰", callback_data="add_funds")],[InlineKeyboardButton("History 📜", callback_data="history")],[InlineKeyboardButton("My Numbers 📞", callback_data="my_numbers")],[InlineKeyboardButton("My Boost 🚀", callback_data="my_boosts")],[InlineKeyboardButton("Back ⬅️", callback_data="home")]])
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
            add_tx(user_id,price,"refund","Refund - Number expired"); did=True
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
                    msg=""; kb=InlineKeyboardMarkup([[InlineKeyboardButton("My Boost 🚀", callback_data="my_boosts")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
                    if live.lower() in ("completed","complete","done"): msg="Boost Completed ✅\n\nService: "+title+"\nQty: "+str(qty)+"\nLink: "+link
                    elif "partial" in live.lower(): msg="Boost Partial ⚠️\n\nService: "+title+"\nQty: "+str(qty)+"\nLink: "+link
                    elif "cancel" in live.lower(): msg="Boost Cancelled ❌\n\nService: "+title+"\n\nRefund go show for wallet."
                    if msg:
                        try: loop.run_until_complete(bot.send_message(chat_id=uid, text=msg, reply_markup=kb))
                        except Exception as e: logger.error(str(e))
            conn=db(); nrows=conn.execute("SELECT id, user_id, number_title, phone, price, status, external_id, notified_code FROM number_orders WHERE status='active'").fetchall(); conn.close()
            for oid,uid,title,phone,price,status,ext_id,ncode in nrows:
                code=get_sms_code(ext_id)
                if code and len(str(code).strip())>=3 and not ncode:
                    conn2=db(); conn2.execute("UPDATE number_orders SET notified_code=1 WHERE id=?", (oid,)); conn2.commit(); conn2.close()
                    kb2=InlineKeyboardMarkup([[InlineKeyboardButton("My Numbers 📞", callback_data="my_numbers")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
                    try: loop.run_until_complete(bot.send_message(chat_id=uid, text="Order completed! 👍\n\nService: "+title+"\nNumber: `"+phone+"`\nCode: `"+str(code).strip()+"`", parse_mode="Markdown", reply_markup=kb2))
                    except:
                        try: loop.run_until_complete(bot.send_message(chat_id=uid, text="Order completed! 👍\n\nService: "+title+"\nNumber: "+phone+"\nCode: "+str(code).strip(), reply_markup=kb2))
                        except Exception as e: logger.error(str(e))
                live=get_number_status(ext_id)
                if live in ("EXPIRED","CANCELED","CANCELLED","TIMEOUT"):
                    conn2=db(); conn2.execute("UPDATE number_orders SET status='expired' WHERE id=?", (oid,)); conn2.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price,uid)); conn2.commit(); conn2.close()
                    add_tx(uid, price, "refund", "Refund - Number expired")
                    kb3=InlineKeyboardMarkup([[InlineKeyboardButton("Wallet 💰", callback_data="wallet")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
                    try: loop.run_until_complete(bot.send_message(chat_id=uid, text="Number Expired ⏰\n\nService: "+title+"\nNumber: "+phone+"\n\nE don expire, no code come.\nN"+format(price,",")+" don refund to your wallet ✅", reply_markup=kb3))
                    except Exception as e: logger.error(str(e))
            loop.close()
        except Exception as e: logger.error("Worker "+str(e)); time.sleep(60)
async def error_handler(update, context):
    logger.error(f"Error: {context.error}")
    try:
        if update and update.effective_message:
            await update.effective_message.reply_text("Small error, try again. Tap Home 🏠", reply_markup=back_home())
    except: pass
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
    await q.edit_message_text("Wallet 💰\n\nBalance: N"+format(bal,",")+"\nSpent: N"+format(spent,","), reply_markup=wallet_kb())
async def show_history(update, context):
    q=update.callback_query; await q.answer()
    conn=db(); rows=conn.execute("SELECT amount, type, note, created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 10", (q.from_user.id,)).fetchall(); conn.close()
    text="History 📜\n\n"
    conn=db(); nrows=conn.execute("SELECT number_title, phone, price, status, external_id, created_at FROM number_orders WHERE user_id=? ORDER BY id DESC LIMIT 10", (q.from_user.id,)).fetchall(); conn.close()
    if nrows:
        text+="📞 NUMBERS:\n"
        for title,phone,price,status,ext_id,dt in nrows:
            real_status=status; code=""
            if status=="active":
                code=get_sms_code(ext_id)
                if code and len(str(code).strip())>=3: real_status="completed - code received"
                else:
                    live=get_number_status(ext_id)
                    if live in ("EXPIRED","CANCELED","CANCELLED"): real_status=live.lower()
                    else: real_status="active - waiting code"
            code_text=f" | Code: {code}" if code else " | Code: waiting..."
            if status in ("cancelled","expired"): code_text=""
            text+=f"{title}\n{phone} | N{price:,} | {real_status}{code_text} | {dt}\n\n"
    conn=db(); brows=conn.execute("SELECT title, link, price, qty, status, external_id, created_at FROM boost_orders WHERE user_id=? ORDER BY id DESC LIMIT 10", (q.from_user.id,)).fetchall(); conn.close()
    if brows:
        text+="🚀 BOOSTS:\n"
        for title,link,price,qty,status,ext_id,dt in brows:
            live=get_boost_order_status(ext_id) if ext_id else status
            text+=f"{title}\nQty: {qty} | N{price:,} | {live} | {dt}\nLink: {link}\n\n"
    if rows:
        text+="💰 TRANSACTIONS:\n"
        for amt,typ,note,dt in rows:
            sign="+" if amt>=0 else ""
            text+=sign+"N"+format(amt,",")+" - "+note+" ("+dt+")\n"
    if not rows and not nrows and not brows: text+="No history yet."
    kb=InlineKeyboardMarkup([[InlineKeyboardButton("My Numbers 📞", callback_data="my_numbers")],[InlineKeyboardButton("My Boost 🚀", callback_data="my_boosts")],[InlineKeyboardButton("Wallet 💰", callback_data="wallet")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
    try: await q.edit_message_text(text[:4000], reply_markup=kb, parse_mode="Markdown")
    except: await q.edit_message_text(text[:4000].replace("`",""), reply_markup=kb)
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
    kb=InlineKeyboardMarkup([[InlineKeyboardButton("Refresh 🔄", callback_data="live_status")],[InlineKeyboardButton("Back ⬅️", callback_data="admin")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
    await q.edit_message_text(get_all_status(), reply_markup=kb)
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
    try: await notify_all_admins(context.bot, "🛒 NEW LOG ORDER\n\nBuyer ID: "+str(q.from_user.id)+"\n@"+str(q.from_user.username or "N/A")+"\n\nProduct: "+title+"\nPrice: N"+format(price,",")+"\nCategory: "+cat)
    except: pass
    await q.edit_message_text("Success ✅ - LIVE STOCK 🟢\n\n"+title+"\nN"+format(price,",")+"\n\nYour Log:\n"+backend, reply_markup=back_home())
async def show_buy_numbers(update, context):
    q=update.callback_query; await q.answer(); await check_expired(q.from_user.id)
    countries=fetch_countries()
    if not countries:
        await q.edit_message_text("BUY NUMBERS 📞 - LIVE 🟢\n\nNo countries now. Try again later.", reply_markup=back_home()); return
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
    text="BUY NUMBERS 📞 - LIVE 🟢\n\nChoose Country:"
    if query: text="BUY NUMBERS - LIVE\n\nSearch: "+query+" ("+str(len(filtered))+" found)"
    try: await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except: await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_sim_platforms(update, context, country_code):
    q=update.callback_query; prods=fetch_platforms(country_code)
    if not prods:
        await q.edit_message_text("No platforms for this country.\n\nThis country don finish for now.\n\nTry USA or UK.", reply_markup=back_home()); return
    prods=order_top(prods, TOP_SIM_PLATFORMS, lambda x: x[1]); context.user_data["sim_prods"]=prods; context.user_data["sim_country"]=country_code
    await show_platforms_page(update, context, 0, "")
async def show_platforms_page(update, context, page, query):
    q=update.callback_query; prods=context.user_data.get("sim_prods",[]); country=context.user_data.get("sim_country","0")
    countries=dict(context.user_data.get("sim_countries",[])); cname=countries.get(country,country)
    filtered=[(c,n,ops) for c,n,ops in prods if norm(query) in norm(n)] if query else prods
    per=8; start=page*per; chunk=filtered[start:start+per]
    kb=[]
    for code,name,ops in chunk:
        kb.append([InlineKeyboardButton(display_platform(name), callback_data="num_prod_"+str(code))])
    nav=[]
    if page>0: nav.append(InlineKeyboardButton("Prev", callback_data="sim_prod_page_"+str(page-1)))
    if start+per<len(filtered): nav.append(InlineKeyboardButton("Next", callback_data="sim_prod_page_"+str(page+1)))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("Search 🔍", callback_data="search_sim_platform")]); kb.append([InlineKeyboardButton("Back ⬅️", callback_data="buy_numbers")])
    text="BUY NUMBERS 📞 - LIVE 🟢\n\nCountry: "+display_country(cname)+"\n\nChoose Platform:"
    if query: text="BUY NUMBERS - LIVE\n\n"+display_country(cname)+"\nSearch: "+query
    try: await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except: await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_servers(update, context, product_code):
    q=update.callback_query; country=context.user_data.get("sim_country","0")
    prods=context.user_data.get("sim_prods",[]); name=product_code
    for c,n,ops in prods:
        if c==product_code: name=n; break
    context.user_data["sim_product"]=product_code; context.user_data["sim_product_name"]=name
    servers=fetch_servers_for_product(country, product_code)
    if not servers:
        await q.edit_message_text("No server for this platform now. Try another.", reply_markup=back_home()); return
    context.user_data["sim_servers"]=servers
    countries=dict(context.user_data.get("sim_countries",[])); cname=display_country(countries.get(country,country))
    kb=[]
    text=f"Select a server • {display_platform(name)}\n\nCountry: {cname}\n\n"
    for idx,(op,prov_price,cnt) in enumerate(servers):
        sell=calc_number_price(prov_price)
        cnt_text=f"{cnt:,} numbers available" if cnt>0 else "numbers available"
        text+=f"SERVER {idx+1}: ₦{sell:,} - {cnt_text}\n"
        # Button: SERVER N: ₦price - count, NO operator name
        btn_text=f"SERVER {idx+1}: ₦{sell:,} - {cnt:,} available" if cnt>0 else f"SERVER {idx+1}: ₦{sell:,}"
        kb.append([InlineKeyboardButton(btn_text, callback_data="num_server_"+str(op))])
    kb.append([InlineKeyboardButton("Back ⬅️", callback_data="num_country_"+str(country))]); kb.append([InlineKeyboardButton("Home 🏠", callback_data="home")])
    text+="\nTap one to buy that exact server."
    try: await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except: await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def buy_sim_number_server(update, context, operator):
    q=update.callback_query; await q.answer()
    prod=context.user_data.get("sim_product",""); country=context.user_data.get("sim_country","0"); name=context.user_data.get("sim_product_name",prod)
    servers=context.user_data.get("sim_servers",[]); prov=None; server_no=1
    for idx,(op,pr,cnt) in enumerate(servers):
        if str(op)==str(operator): prov=pr; server_no=idx+1; break
    if prov is None:
        servers2=fetch_servers_for_product(country, prod)
        for idx,(op,pr,cnt) in enumerate(servers2):
            if str(op)==str(operator): prov=pr; server_no=idx+1; context.user_data["sim_servers"]=servers2; break
    if prov is None:
        await q.edit_message_text("That server don finish. Choose another server.", reply_markup=back_home()); return
    fresh=fetch_servers_for_product(country, prod)
    for idx,(op,pr,cnt) in enumerate(fresh):
        if str(op)==str(operator): prov=pr; server_no=idx+1; break
    sell=calc_number_price(prov); bal,_=get_balance(q.from_user.id)
    if bal<sell:
        kb=[[InlineKeyboardButton("Add Funds - Paystack 💰", callback_data="add_funds")],[InlineKeyboardButton("Back ⬅️", callback_data="buy_numbers")]]
        await q.edit_message_text("Need N"+format(sell,",")+" for "+name+" SERVER "+str(server_no)+".\nBalance: N"+format(bal,","), reply_markup=InlineKeyboardMarkup(kb)); return
    success,phone,ext_id,exp,err,real_price,real_op=buy_number(country, prod, operator)
    if not success:
        await q.edit_message_text("Failed: "+err+"\n\nNo money deducted.", reply_markup=back_home()); return
    final_prov = real_price if real_price is not None else prov
    final_sell = calc_number_price(final_prov)
    if final_sell != sell:
        if bal < final_sell:
            cancel_number_strict(ext_id)
            await q.edit_message_text(f"Price change for this server. Need N{final_sell:,}. No money deducted.", reply_markup=back_home()); return
        sell = final_sell
    countries_dict=dict(context.user_data.get("sim_countries",[])); cname_show=display_country(countries_dict.get(country, country))
    conn=db(); conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (sell,sell,q.from_user.id))
    expires=now_ts()+(exp*60)
    title_to_save = name+" ("+cname_show+") - SERVER "+str(server_no)
    conn.execute("INSERT INTO number_orders (user_id, number_title, phone, price, status, expires_at, external_id, created_at) VALUES (?, ?, ?, ?, 'active', ?, ?, ?)", (q.from_user.id, title_to_save, phone, sell, expires, ext_id, datetime.now().strftime("%Y-%m-%d %H:%M"))); conn.commit(); conn.close()
    add_tx(q.from_user.id, -sell, "purchase", "Bought "+name+" SERVER "+str(server_no))
    try: await notify_all_admins(context.bot, "📞 NEW NUMBER ORDER\n\nBuyer ID: "+str(q.from_user.id)+"\n@"+str(q.from_user.username or "N/A")+"\n\nService: "+name+" SERVER "+str(server_no)+"\nNumber: "+phone+"\nSell Price: N"+format(sell,",")+"\nCountry: "+str(country)+"\nOrder ID: "+str(ext_id))
    except: pass
    conn2=db(); last=conn2.execute("SELECT id FROM number_orders WHERE user_id=? ORDER BY id DESC LIMIT 1", (q.from_user.id,)).fetchone(); conn2.close()
    last_id=last[0] if last else ""
    kb=[[InlineKeyboardButton("Check Code ✅", callback_data="my_numbers")],[InlineKeyboardButton("Cancel This Number ❌", callback_data="cancel_one_"+str(last_id))],[InlineKeyboardButton("Home 🏠", callback_data="home")]]
    msg="Purchase successful! ✅\n\nService: "+display_platform(name)+" ("+cname_show+") - SERVER "+str(server_no)+"\nNumber: `"+phone+"`\nCode: _waiting "+str(exp)+"mins..._\n\nPrice: N"+format(sell,",")
    try: await q.edit_message_text(msg, reply_markup=InlineKeyboardMarkup(kb), parse_mode="Markdown")
    except: await q.edit_message_text("Purchase successful! ✅\n\nService: "+name+" ("+cname_show+") - SERVER "+str(server_no)+"\nNumber: "+phone+"\nCode: waiting "+str(exp)+"mins...\nPrice: N"+format(sell,","), reply_markup=InlineKeyboardMarkup(kb))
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
    if code and len(str(code).strip())>=3:
        await q.edit_message_text("Code don enter already, cannot cancel.\n\n"+title+"\nNumber: "+phone+"\nCode: "+str(code).strip(), reply_markup=back_home())
        return
    ok,reason=cancel_number_strict(ext_id)
    if not ok:
        kb=InlineKeyboardMarkup([[InlineKeyboardButton("Try Again ❌", callback_data="cancel_one_"+str(oid))],[InlineKeyboardButton("My Numbers 📞", callback_data="my_numbers")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
        await q.edit_message_text("Cannot Cancel ❌\n\n"+reason+"\n\nYour number still active. Try again or wait for expiry for auto refund.", reply_markup=kb); return
    conn=db(); conn.execute("UPDATE number_orders SET status='cancelled' WHERE id=?", (oid,)); conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price,q.from_user.id)); conn.commit(); conn.close()
    add_tx(q.from_user.id, price, "refund", "Refund - Number cancelled")
    bal,_=get_balance(q.from_user.id)
    await q.edit_message_text("Cancelled ✅\n\n"+title+"\n"+phone+"\nN"+format(price,",")+" refunded.\nBalance: N"+format(bal,","), reply_markup=back_home())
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
    kb=InlineKeyboardMarkup([[InlineKeyboardButton("Back ⬅️", callback_data="boost")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
    await q.edit_message_text(name+" - LIVE 🟢\n\nN"+format(calc_boost_price_for_qty(rate,1000),",")+" / 1k\nMin: "+str(min_q)+" | Max: "+str(max_q)+"\n\nHow many?\nExample: 5000", reply_markup=kb)
async def show_my_boosts(update, context):
    q=update.callback_query; await q.answer(); sync_boost(q.from_user.id)
    conn=db(); rows=conn.execute("SELECT id, title, link, price, qty, status, external_id FROM boost_orders WHERE user_id=? ORDER BY id DESC LIMIT 5", (q.from_user.id,)).fetchall(); conn.close()
    if not rows: await q.edit_message_text("No boost yet.", reply_markup=back_home()); return
    text="My Boost 🚀 - LIVE\n\n"
    for oid,t,l,p,qty,s,ext_id in rows:
        live=get_boost_order_status(ext_id); show_status=live if live else s
        text+=t+"\n"+str(qty)+" | "+l+"\nN"+format(p,",")+" - "+show_status+"\n\n"
    kb=InlineKeyboardMarkup([[InlineKeyboardButton("Refresh 🔄", callback_data="my_boosts")],[InlineKeyboardButton("Order New 🚀", callback_data="boost")],[InlineKeyboardButton("Back ⬅️", callback_data="home")]])
    await q.edit_message_text(text, reply_markup=kb)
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
            bal,_=get_balance(q.from_user.id); await q.edit_message_text("Payment Confirmed! ✅\n\nN"+format(row[0],",")+" added.\nBalance: N"+format(bal,","), reply_markup=wallet_kb()); add_tx(q.from_user.id, row[0], "funding", "Funding via Paystack")
            try: await notify_all_admins(context.bot, "💰 NEW FUNDING\n\nBuyer ID: "+str(q.from_user.id)+"\n@"+str(q.from_user.username or "N/A")+"\nAmount: N"+format(row[0],",")+"\nVia: Paystack")
            except: pass
        else: await q.edit_message_text("Already confirmed.", reply_markup=back_home())
        conn.close()
    else:
        kb=InlineKeyboardMarkup([[InlineKeyboardButton("Check Again 🔄", callback_data="check_pay")],[InlineKeyboardButton("Back ⬅️", callback_data="home")]])
        await q.edit_message_text("Not confirmed yet. Wait, tap Check Again.", reply_markup=kb)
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
    text="Admin Panel ⚙️\n\nCurrent Price:\nNumbers: x "+str(get_setting("FIVESIM_RATE"))+" + N"+format(int(get_setting("FIVESIM_PROFIT")),",")+"\nBoost: x "+str(get_setting("GLOBERBOOST_RATE"))+" + N"+format(int(get_setting("GLOBERBOOST_PROFIT")),",")
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_pricing(update, context):
    q=update.callback_query; await q.answer()
    kb=[[InlineKeyboardButton("Change All Prices (Bulk - 1 Message) 💲", callback_data="bulk_price")],[InlineKeyboardButton("Numbers Rate: "+str(get_setting("FIVESIM_RATE")), callback_data="set_fivesim_rate")],[InlineKeyboardButton("Numbers Profit: N"+format(int(get_setting("FIVESIM_PROFIT")),","), callback_data="set_fivesim_profit")],[InlineKeyboardButton("Boost Rate: "+str(get_setting("GLOBERBOOST_RATE")), callback_data="set_globerboost_rate")],[InlineKeyboardButton("Boost Profit: N"+format(int(get_setting("GLOBERBOOST_PROFIT")),","), callback_data="set_globerboost_profit")],[InlineKeyboardButton("Back ⬅️", callback_data="admin")]]
    await q.edit_message_text("Set Price 💲 - Change Anytime ✅\n\nCurrent:\nNumbers: x "+str(get_setting("FIVESIM_RATE"))+" + N"+format(int(get_setting("FIVESIM_PROFIT")),",")+"\nBoost: x "+str(get_setting("GLOBERBOOST_RATE"))+" + N"+format(int(get_setting("GLOBERBOOST_PROFIT")),",")+"\n\nFormula:\nNumbers: Provider x RATE + PROFIT = Sell\nBoost: Provider per 1k x RATE + PROFIT = Sell per 1k", reply_markup=InlineKeyboardMarkup(kb))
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
        rows=conn.execute("SELECT user_id, number_title, phone, price, status, created_at, external_id FROM number_orders ORDER BY id DESC LIMIT 15").fetchall()
        text="📞 All Numbers Orders (Last 15)\n\n"
        for uid,title,phone,price,status,dt,ext_id in rows:
            code=get_sms_code(ext_id) if ext_id else ""
            code_txt=f" | Code: {code}" if code else ""
            text+="Buyer ID: "+str(uid)+" | "+title+" | "+phone+" | N"+format(price,",")+" | "+status+code_txt+" | "+str(dt)+"\n\n"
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
        context.user_data["awaiting"]="search_logs"; await q.answer(); await q.edit_message_text("Type to search logs.\nExample: facebook", reply_markup=back_home())
    elif data=="buy_numbers": await show_buy_numbers(update, context)
    elif data.startswith("country_page_"):
        page=int(data.replace("country_page_","")); await show_countries_page(update, context, page, "")
    elif data=="search_country":
        context.user_data["awaiting"]="search_country"; await q.answer(); await q.edit_message_text("Type country.\nExample: USA or UK", reply_markup=back_home())
    elif data.startswith("num_country_"): await show_sim_platforms(update, context, data.replace("num_country_",""))
    elif data.startswith("sim_prod_page_"):
        page=int(data.replace("sim_prod_page_","")); await show_platforms_page(update, context, page, "")
    elif data=="search_sim_platform":
        context.user_data["awaiting"]="search_sim_platform"; await q.answer(); await q.edit_message_text("Type platform.\nExample: WhatsApp", reply_markup=back_home())
    elif data.startswith("num_prod_"): await show_servers(update, context, data.replace("num_prod_",""))
    elif data.startswith("num_server_"): await buy_sim_number_server(update, context, data.replace("num_server_",""))
    elif data=="my_numbers": await show_my_numbers(update, context)
    elif data=="cancel_number" or data.startswith("cancel_one_"): await cancel_number_cb(update, context)
    elif data=="boost": await show_boost(update, context)
    elif data.startswith("boost_plat_page_"):
        page=int(data.replace("boost_plat_page_","")); await show_boost_platforms_page(update, context, page, "")
    elif data=="search_boost_platform":
        context.user_data["awaiting"]="search_boost_platform"; await q.answer(); await q.edit_message_text("Type platform.\nExample: TikTok", reply_markup=back_home())
    elif data.startswith("boost_platform_"): await show_boost_services_for_platform(update, context, data.replace("boost_platform_",""))
    elif data.startswith("boost_service_page_"):
        page=int(data.replace("boost_service_page_","")); await show_boost_services_page(update, context, page, "")
    elif data=="search_boost_service":
        context.user_data["awaiting"]="search_boost_service"; await q.answer(); await q.edit_message_text("Type service.\nExample: Followers", reply_markup=back_home())
    elif data.startswith("buyboost_"): await buy_boost_cb(update, context)
    elif data=="my_boosts": await show_my_boosts(update, context)
    elif data.startswith("cancel_boost_"):
        await q.answer("Boost cannot be cancelled once e don start.", show_alert=True)
    elif data=="add_funds":
        context.user_data["awaiting"]="add_funds"; await q.answer(); await q.edit_message_text("How much you wan fund?\nExample: 5000\nMin: 500", reply_markup=back_home())
    elif data=="check_pay": await check_pay_cb(update, context)
    elif data=="admin": await show_admin(update, context)
    elif data=="admin_overview": await show_admin_overview(update, context)
    elif data.startswith("overview_"): await show_overview_detail(update, context, data.replace("overview_",""))
    elif data=="view_all_users": await show_all_users(update, context, 0)
    elif data.startswith("users_page_"): await show_all_users(update, context, int(data.replace("users_page_","")))
    elif data=="admin_pricing": await show_pricing(update, context)
    elif data=="manage_admins": await manage_admins(update, context)
    elif data=="manage_users": await manage_users(update, context)
    elif data=="admin_view_logs": await admin_view_logs(update, context)
    elif data=="bulk_balance":
        context.user_data["awaiting"]="bulk_balance"; await q.answer(); await q.edit_message_text("Bulk Balance - send like this:\nID amount\nExample:\n123456 5000", reply_markup=back_home())
    elif data=="bulk_price":
        context.user_data["awaiting"]="bulk_price"; await q.answer(); await q.edit_message_text("Send all 4 like this:\nNumbers Rate, Numbers Profit, Boost Rate, Boost Profit\nExample:\n1600 1000 1500 1000", reply_markup=back_home())
    elif data.startswith("set_"):
        context.user_data["awaiting"]=data; await q.answer(); await q.edit_message_text("Send new value for "+data, reply_markup=back_home())
    elif data=="admin_add_log_fast":
        context.user_data["awaiting"]="admin_add_log_fast"; await q.answer(); await q.edit_message_text("Send logs like this:\nCategory | Title | Price | Description\nNext line: profile_link | backend", reply_markup=back_home())
    elif data=="edit_log_backend":
        context.user_data["awaiting"]="edit_log_backend"; await q.answer(); await q.edit_message_text("Send: ProductID | New Backend", reply_markup=back_home())
    elif data=="add_admin":
        context.user_data["awaiting"]="add_admin"; await q.answer(); await q.edit_message_text("Send admin username without @", reply_markup=back_home())
    elif data=="remove_admin":
        context.user_data["awaiting"]="remove_admin"; await q.answer(); await q.edit_message_text("Send admin username to remove", reply_markup=back_home())
    elif data=="add_balance":
        context.user_data["awaiting"]="add_balance"; await q.answer(); await q.edit_message_text("Send: UserID Amount\nExample: 123456 5000", reply_markup=back_home())
    elif data=="remove_balance":
        context.user_data["awaiting"]="remove_balance"; await q.answer(); await q.edit_message_text("Send: UserID Amount", reply_markup=back_home())
    elif data=="edit_balance":
        context.user_data["awaiting"]="edit_balance"; await q.answer(); await q.edit_message_text("Send: UserID NewBalance", reply_markup=back_home())
    elif data=="check_balance":
        context.user_data["awaiting"]="check_balance"; await q.answer(); await q.edit_message_text("Send UserID", reply_markup=back_home())
async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg=update.message
    if not msg or not msg.text: return
    text=msg.text.strip(); user=update.effective_user; get_user(user.id)
    awaiting=context.user_data.get("awaiting")
    if not awaiting:
        await msg.reply_text("Tap button below to continue 👇", reply_markup=main_menu(user)); return
    if awaiting=="search_boost_service":
        context.user_data["awaiting"]=None
        services=context.user_data.get("boost_filtered_services",[]) or context.user_data.get("boost_services",[])
        filtered=[(s,n,r,mn,mx) for s,n,r,mn,mx in services if text.lower() in n.lower()]
        if not filtered:
            await msg.reply_text("No service match '"+text+"'.\nTry: Followers, Likes, Views", reply_markup=back_home()); return
        kb=[]
        for sid,name,rate,mn,mx in filtered[:8]:
            sell=calc_boost_price_for_qty(rate,1000); kb.append([InlineKeyboardButton(f"{name} - N{sell:,} / 1k", callback_data="buyboost_"+str(sid))])
        kb.append([InlineKeyboardButton("Back ⬅️", callback_data="boost")]); kb.append([InlineKeyboardButton("Home 🏠", callback_data="home")])
        await msg.reply_text(f"Results for '{text}' - tap one:", reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="search_boost_platform":
        context.user_data["awaiting"]=None
        plats=context.user_data.get("boost_platforms",[])
        filtered=[p for p in plats if text.lower() in p.lower()]
        if not filtered: await msg.reply_text("No platform match '"+text+"'. Try: TikTok, Instagram", reply_markup=back_home()); return
        kb=[[InlineKeyboardButton(p, callback_data="boost_platform_"+p)] for p in filtered[:8]]
        kb.append([InlineKeyboardButton("Back ⬅️", callback_data="boost")]); kb.append([InlineKeyboardButton("Home 🏠", callback_data="home")])
        await msg.reply_text(f"Results for '{text}':", reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="search_country":
        context.user_data["awaiting"]=None
        countries=context.user_data.get("sim_countries",[])
        filtered=[(c,n) for c,n in countries if text.lower() in n.lower() or text.lower() in c.lower() or match_country(text,c,n)]
        if not filtered: await msg.reply_text("No country match '"+text+"'. Try: USA, UK", reply_markup=back_home()); return
        kb=[[InlineKeyboardButton(display_country(n), callback_data="num_country_"+str(c))] for c,n in filtered[:8]]
        kb.append([InlineKeyboardButton("Back ⬅️", callback_data="buy_numbers")]); kb.append([InlineKeyboardButton("Home 🏠", callback_data="home")])
        await msg.reply_text(f"Results for '{text}':", reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="search_sim_platform":
        context.user_data["awaiting"]=None
        prods=context.user_data.get("sim_prods",[])
        filtered=[(c,n,ops) for c,n,ops in prods if text.lower() in n.lower()]
        if not filtered: await msg.reply_text("No platform match '"+text+"'. Try: WhatsApp, Telegram", reply_markup=back_home()); return
        kb=[[InlineKeyboardButton(f"{n}", callback_data="num_prod_"+str(c))] for c,n,ops in filtered[:8]]
        kb.append([InlineKeyboardButton("Back ⬅️", callback_data="buy_numbers")]); kb.append([InlineKeyboardButton("Home 🏠", callback_data="home")])
        await msg.reply_text(f"Results for '{text}':", reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="search_logs":
        context.user_data["awaiting"]=None
        conn=db(); rows=conn.execute("SELECT id, title, price FROM log_products WHERE title LIKE ? OR category LIKE ? ORDER BY id DESC LIMIT 8", ("%"+text+"%","%"+text+"%")).fetchall(); conn.close()
        if not rows: await msg.reply_text("No log match '"+text+"'. Try: Facebook", reply_markup=back_home()); return
        kb=[[InlineKeyboardButton(f"{t} - N{p:,}", callback_data="log_prod_"+str(pid))] for pid,t,p in rows]
        kb.append([InlineKeyboardButton("Back ⬅️", callback_data="cat_logs")]); kb.append([InlineKeyboardButton("Home 🏠", callback_data="home")])
        await msg.reply_text(f"Results for '{text}':", reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="add_funds":
        try:
            amt=int(text.replace(",","").replace("N",""))
            if amt<500: await msg.reply_text("Min na N500. Send again.", reply_markup=back_home()); return
            ref,url=create_payment(user.id, amt)
            if not url: await msg.reply_text("Payment error, try again.", reply_markup=back_home()); return
            context.user_data["pay_ref"]=ref
            kb=[[InlineKeyboardButton("Pay Now 💰", url=url)],[InlineKeyboardButton("I Don Pay - Check ✅", callback_data="check_pay")],[InlineKeyboardButton("Back ⬅️", callback_data="home")]]
            await msg.reply_text(f"Pay N{amt:,} here 👇\n\n{url}", reply_markup=InlineKeyboardMarkup(kb))
            context.user_data["awaiting"]=None
        except: await msg.reply_text("Send number only. Example: 5000", reply_markup=back_home())
        return
    if awaiting in ("set_fivesim_rate","set_fivesim_profit","set_globerboost_rate","set_globerboost_profit"):
        try:
            val=float(text.replace(",","").replace("N",""))
            key_map={"set_fivesim_rate":"FIVESIM_RATE","set_fivesim_profit":"FIVESIM_PROFIT","set_globerboost_rate":"GLOBERBOOST_RATE","set_globerboost_profit":"GLOBERBOOST_PROFIT"}
            nice={"set_fivesim_rate":"Numbers Rate","set_fivesim_profit":"Numbers Profit","set_globerboost_rate":"Boost Rate","set_globerboost_profit":"Boost Profit"}
            set_setting(key_map[awaiting], val)
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("Set Price 💲", callback_data="admin_pricing")],[InlineKeyboardButton("Admin Panel ⚙️", callback_data="admin")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
            await msg.reply_text(f"✅ Saved! {nice[awaiting]} = {val}\n\nNew price go show for users now.", reply_markup=kb)
        except: await msg.reply_text("Send number only. Example: 1600", reply_markup=back_home())
        context.user_data["awaiting"]=None; return
    if awaiting=="bulk_price":
        try:
            parts=text.replace(","," ").split()
            if len(parts)!=4: await msg.reply_text("Send 4 numbers like this:\n1600 1000 1500 1000", reply_markup=back_home()); return
            set_setting("FIVESIM_RATE", float(parts[0])); set_setting("FIVESIM_PROFIT", float(parts[1])); set_setting("GLOBERBOOST_RATE", float(parts[2])); set_setting("GLOBERBOOST_PROFIT", float(parts[3]))
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("Admin Panel ⚙️", callback_data="admin")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
            await msg.reply_text(f"✅ Bulk price saved!\nNumbers: x{parts[0]} + N{parts[1]}\nBoost: x{parts[2]} + N{parts[3]}", reply_markup=kb)
        except: await msg.reply_text("Send 4 numbers. Example: 1600 1000 1500 1000", reply_markup=back_home())
        context.user_data["awaiting"]=None; return
    if awaiting=="boost_quantity":
        try:
            qty=int(text.replace(",","")); min_q=context.user_data.get("boost_min",10); max_q=context.user_data.get("boost_max",10000)
            if qty<min_q: await msg.reply_text(f"Min na {min_q}. Send again.", reply_markup=back_home()); return
            if qty>max_q: await msg.reply_text(f"Max na {max_q}. Send again.", reply_markup=back_home()); return
            context.user_data["boost_qty"]=qty; context.user_data["awaiting"]="boost_link"
            await msg.reply_text("Send your link now. Example: https://tiktok.com/@yourname", reply_markup=back_home())
        except: await msg.reply_text("Send number only. Example: 5000", reply_markup=back_home())
        return
    if awaiting=="boost_link":
        link=text; qty=context.user_data.get("boost_qty",1000); rate=context.user_data.get("boost_rate",1000); title=context.user_data.get("boost_title","Boost"); sid=context.user_data.get("boost_service_id")
        try:
            fresh_services=fetch_boost_services()
            for s,n,r,mn,mx in fresh_services:
                if str(s)==str(sid): rate=r; title=n; break
        except: pass
        price=calc_boost_price_for_qty(rate, qty); bal,_=get_balance(user.id)
        if bal<price:
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("Add Funds 💰", callback_data="add_funds")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
            await msg.reply_text(f"Money no reach. Need N{price:,} Balance: N{bal:,}", reply_markup=kb); context.user_data["awaiting"]=None; return
        ok,ext_id,err=buy_boost_real(sid, link, qty)
        if not ok:
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("Try Again 🚀", callback_data="boost")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
            await msg.reply_text("Failed: "+str(err)+"\nNo money deducted.", reply_markup=kb); context.user_data["awaiting"]=None; return
        conn=db(); conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price,price,user.id))
        conn.execute("INSERT INTO boost_orders (user_id, title, link, price, qty, status, external_id, created_at) VALUES (?, ?, ?, ?, ?, 'processing', ?, ?)", (user.id, title, link, price, qty, ext_id, datetime.now().strftime("%Y-%m-%d %H:%M"))); conn.commit(); conn.close()
        add_tx(user.id, -price, "purchase", "Bought "+title)
        kb=InlineKeyboardMarkup([[InlineKeyboardButton("My Boost 🚀", callback_data="my_boosts")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
        await msg.reply_text(f"Boost Ordered ✅\n\n{title}\nQty: {qty}\nLink: {link}\nPrice: N{price:,}\nOrder ID: {ext_id}\n\nYour boost don start. E dey process now.", reply_markup=kb)
        context.user_data["awaiting"]=None; return
    if awaiting=="add_balance":
        try:
            uid_s, amt_s=text.replace(","," ").split(); uid=int(uid_s); amt=int(amt_s)
            conn=db(); conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amt,uid)); conn.commit(); conn.close(); add_tx(uid, amt, "funding", "Admin add balance")
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("Manage Users 👥", callback_data="manage_users")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
            await msg.reply_text(f"✅ Added N{amt:,} to {uid}. New balance: N{get_balance(uid)[0]:,}", reply_markup=kb)
        except: await msg.reply_text("Send: UserID Amount\nExample: 123456 5000", reply_markup=back_home())
        context.user_data["awaiting"]=None; return
    if awaiting=="remove_balance":
        try:
            uid_s, amt_s=text.replace(","," ").split(); uid=int(uid_s); amt=int(amt_s)
            conn=db(); conn.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (amt,uid)); conn.commit(); conn.close()
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("Manage Users 👥", callback_data="manage_users")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
            await msg.reply_text(f"✅ Removed N{amt:,} from {uid}. New balance: N{get_balance(uid)[0]:,}", reply_markup=kb)
        except: await msg.reply_text("Send: UserID Amount", reply_markup=back_home())
        context.user_data["awaiting"]=None; return
    if awaiting=="edit_balance":
        try:
            uid_s, amt_s=text.replace(","," ").split(); uid=int(uid_s); amt=int(amt_s)
            conn=db(); conn.execute("UPDATE users SET balance = ? WHERE user_id=?", (amt,uid)); conn.commit(); conn.close()
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("Manage Users 👥", callback_data="manage_users")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
            await msg.reply_text(f"✅ Balance for {uid} set to N{amt:,}", reply_markup=kb)
        except: await msg.reply_text("Send: UserID NewBalance", reply_markup=back_home())
        context.user_data["awaiting"]=None; return
    if awaiting=="check_balance":
        try:
            uid=int(text.strip()); bal,spent=get_balance(uid)
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("Manage Users 👥", callback_data="manage_users")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
            await msg.reply_text(f"User {uid}\nBalance: N{bal:,}\nSpent: N{spent:,}", reply_markup=kb)
        except: await msg.reply_text("Send UserID only", reply_markup=back_home())
        context.user_data["awaiting"]=None; return
    if awaiting=="bulk_balance":
        try:
            lines=text.strip().split("\n"); done=0
            for line in lines:
                parts=line.replace(","," ").split()
                if len(parts)!=2: continue
                uid=int(parts[0]); amt=int(parts[1])
                conn=db(); conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amt,uid)); conn.commit(); conn.close(); done+=1
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("View All Users 👥", callback_data="view_all_users")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
            await msg.reply_text(f"✅ Bulk balance done for {done} users.", reply_markup=kb)
        except: await msg.reply_text("Send like:\n123456 5000\n123457 2000", reply_markup=back_home())
        context.user_data["awaiting"]=None; return
    if awaiting=="add_admin":
        try:
            uname=text.replace("@","").lower().strip()
            conn=db(); conn.execute("INSERT OR REPLACE INTO admins (username, added_by) VALUES (?, ?)", (uname, user.username or "")); conn.commit(); conn.close()
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("Manage Admins ⚙️", callback_data="manage_admins")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
            await msg.reply_text(f"✅ @{uname} don become admin.", reply_markup=kb)
        except: await msg.reply_text("Send username without @", reply_markup=back_home())
        context.user_data["awaiting"]=None; return
    if awaiting=="remove_admin":
        try:
            uname=text.replace("@","").lower().strip()
            conn=db(); conn.execute("DELETE FROM admins WHERE username=?", (uname,)); conn.commit(); conn.close()
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("Manage Admins ⚙️", callback_data="manage_admins")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
            await msg.reply_text(f"✅ @{uname} don remove from admin.", reply_markup=kb)
        except: await msg.reply_text("Send username", reply_markup=back_home())
        context.user_data["awaiting"]=None; return
    if awaiting=="admin_add_log_fast":
        try:
            lines=text.strip().split("\n")
            if len(lines)<2: await msg.reply_text("Send 2 lines:\nCategory | Title | Price | Description\nprofile_link | backend", reply_markup=back_home()); return
            cat,title,price_s,desc=[x.strip() for x in lines[0].split("|")]
            price=int(price_s.replace(",","").replace("N",""))
            profile,backend=[x.strip() for x in lines[1].split("|")]
            conn=db(); cur=conn.cursor(); cur.execute("INSERT INTO log_products (category, title, description, price) VALUES (?, ?, ?, ?)", (cat,title,desc,price)); pid=cur.lastrowid; conn.execute("INSERT INTO log_stock (product_id, profile_link, backend_details, status) VALUES (?, ?, ?, 'available')", (pid,profile,backend)); conn.commit(); conn.close()
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("View Logs 📦", callback_data="admin_view_logs")],[InlineKeyboardButton("Admin Panel ⚙️", callback_data="admin")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
            await msg.reply_text(f"✅ Log added!\n{title} - N{price:,}\nProduct ID: {pid}", reply_markup=kb)
        except Exception as e: await msg.reply_text("Format error. Send:\nCategory | Title | Price | Description\nprofile | backend", reply_markup=back_home())
        context.user_data["awaiting"]=None; return
    if awaiting=="edit_log_backend":
        try:
            pid_s, new_backend=text.split("|",1); pid=int(pid_s.strip())
            conn=db(); conn.execute("UPDATE log_stock SET backend_details=? WHERE product_id=? AND status='available'", (new_backend.strip(), pid)); conn.commit(); conn.close()
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("View Logs 📦", callback_data="admin_view_logs")],[InlineKeyboardButton("Home 🏠", callback_data="home")]])
            await msg.reply_text(f"✅ Backend updated for product {pid}", reply_markup=kb)
        except: await msg.reply_text("Send: ProductID | New Backend", reply_markup=back_home())
        context.user_data["awaiting"]=None; return
    context.user_data["awaiting"]=None
    await msg.reply_text("Tap button below 👇", reply_markup=main_menu(user))
def main():
    Thread(target=run_web, daemon=True).start()
    if not BOT_TOKEN:
        print("ERROR: BOT_TOKEN missing!"); return
    app = Application.builder().token(BOT_TOKEN).concurrent_updates(True).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    app.add_error_handler(error_handler)
    print("Bot starting...")
    Thread(target=notification_worker, args=(app.bot,), daemon=True).start()
    app.run_polling(drop_pending_updates=True, poll_interval=1.0, timeout=10)
if __name__=="__main__": main()
