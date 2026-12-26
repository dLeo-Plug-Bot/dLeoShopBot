import os, psycopg, logging, requests, uuid, time, math, re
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
def run_web(): app_web.run(host="0.0.0.0", port=int(os.getenv("PORT","10000")))
def get_env(*names):
    for n in names:
        v=os.getenv(n,"").strip()
        if v: return v
    return ""
BOT_TOKEN=get_env("BOT_TOKEN","TELEGRAM_BOT_TOKEN")
PAYSTACK_SECRET=get_env("PAYSTACK_SECRET_KEY","PAYSTACK_SECRET")
SUPER_ADMIN=get_env("SUPER_ADMIN_USERNAME","SUPER_ADMIN").replace("@","").lower().strip() or "hardesoy3"

DATABASE_URL=get_env("DATABASE_URL")

FIVESIM_API_URL=get_env("FIVESIM_API_URL","NUMBERS_API_URL")
FIVESIM_API_KEY=get_env("FIVESIM_API_KEY","NUMBERS_API_KEY")
GLOBERBOOST_API_URL=get_env("GLOBERBOOST_API_URL","BOOST_API_URL")
GLOBERBOOST_API_KEY=get_env("GLOBERBOOST_API_KEY","BOOST_API_KEY")
BOT_USERNAME=get_env("BOT_USERNAME") or "TheLeoPlug"
DEFAULTS={"FIVESIM_RATE":1600,"FIVESIM_PROFIT":1000,"GLOBERBOOST_RATE":1500,"GLOBERBOOST_PROFIT":1000}
TOP_BOOST=["TikTok","Instagram","Facebook","X"]
TOP_SIM=["WhatsApp","Telegram","Signal","Facebook","TikTok","Instagram"]
COUNTRY_ALIASES={"uk":"united kingdom","england":"united kingdom","gb":"united kingdom","usa":"united states","us":"united states","america":"united states"}
def match_country(q,code,name):
    q=str(q).lower().strip(); n=str(name).lower(); c=str(code).lower()
    if q in n or q in c: return True
    if COUNTRY_ALIASES.get(q,q) in n: return True
    if q=="uk" and "kingdom" in n: return True
    if q=="usa" and "states" in n: return True
    return False
def display_country(name):
    n=str(name).lower().strip()
    if "united states" in n or n in ("usa","us"): return "USA"
    if "united kingdom" in n or n in ("england","uk","gb"): return "UK"
    return name
def resolve_country_strict(q, countries):
    ql=str(q).strip().lower()
    alias={"usa":"united states","us":"united states","america":"united states","uk":"united kingdom","england":"united kingdom","gb":"united kingdom"}
    want=alias.get(ql, ql)
    for c,n in countries:
        if str(c).strip().lower()==ql: return c,n
    for c,n in countries:
        if str(n).strip().lower()==want or str(n).strip().lower()==ql: return c,n
    for c,n in countries:
        if display_country(n).lower()==ql: return c,n
    for c,n in countries:
        if str(n).lower().startswith(want) and len(want)>3: return c,n
    return None, None
def extract_code(raw):
    if raw is None: return ""
    m=re.findall(r"\d{3,8}",str(raw)); return m[0] if m else ""
def _translate(s):
    s=s.replace("INTEGER PRIMARY KEY AUTOINCREMENT","BIGSERIAL PRIMARY KEY")

    s=s.replace("INTEGER","BIGINT")

    s=s.replace("INSERT OR REPLACE INTO settings (key,value) VALUES (?,?)","INSERT INTO settings (key,value) VALUES (%s,%s) ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value")
    s=s.replace("INSERT OR REPLACE INTO number_prices (country_code,country_name,product_code,product_name,price) VALUES (?,?,?,?,?)","INSERT INTO number_prices (country_code,country_name,product_code,product_name,price) VALUES (%s,%s,%s,%s,%s) ON CONFLICT (country_code,product_code) DO UPDATE SET country_name=EXCLUDED.country_name,product_name=EXCLUDED.product_name,price=EXCLUDED.price")

    s=s.replace("INSERT OR REPLACE INTO settings (key,value) VALUES ('ADMIN_CHAT_IDS',?)","INSERT INTO settings (key,value) VALUES ('ADMIN_CHAT_IDS',%s) ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value")
    s=s.replace("INSERT OR REPLACE INTO admins (username,added_by) VALUES (?,?)","INSERT INTO admins (username,added_by) VALUES (%s,%s) ON CONFLICT (username) DO UPDATE SET added_by=EXCLUDED.added_by")

    s=s.replace("INSERT OR REPLACE INTO","INSERT INTO")
    s=s.replace("ORDER BY rowid","ORDER BY id")
    return s.replace("?","%s")
class _Conn:
    def __init__(self): self.c=psycopg.connect(DATABASE_URL,autocommit=False)
    def execute(self,sql,params=()): return self.c.execute(_translate(sql),params)
    def cursor(self): return _Cur(self)
    def commit(self): self.c.commit()
    def close(self): self.c.close()
class _Cur:
    def __init__(self,conn): self.conn=conn; self.r=None
    def execute(self,sql,params=()): self.r=self.conn.execute(sql,params); return self
    def fetchone(self): return self.r.fetchone()
    def fetchall(self): return self.r.fetchall()
def db():
    
    conn=_Conn()
    conn.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 0, spent INTEGER DEFAULT 0, ref_by INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS admins (username TEXT PRIMARY KEY, added_by TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS log_products (id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT, title TEXT, description TEXT, price INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS log_stock (id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER, profile_link TEXT, backend_details TEXT, status TEXT DEFAULT 'available', buyer_id INTEGER, sold_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS payments (ref TEXT PRIMARY KEY, user_id INTEGER, amount INTEGER, status TEXT DEFAULT 'pending')")
    conn.execute("CREATE TABLE IF NOT EXISTS transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER, type TEXT, note TEXT, created_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS number_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, number_title TEXT, phone TEXT, price INTEGER, status TEXT DEFAULT 'active', expires_at INTEGER, external_id TEXT, created_at TEXT, notified_code INTEGER DEFAULT 0)")
    conn.execute("CREATE TABLE IF NOT EXISTS boost_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, link TEXT, price INTEGER, qty INTEGER DEFAULT 1000, status TEXT DEFAULT 'processing', external_id TEXT, created_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS number_prices (id INTEGER PRIMARY KEY AUTOINCREMENT, country_code TEXT, country_name TEXT, product_code TEXT, product_name TEXT, price INTEGER, UNIQUE(country_code, product_code))")
    conn.commit(); return conn
def get_manual(country,prod):
    conn=db(); r=conn.execute("SELECT price FROM number_prices WHERE country_code=? AND product_code=?",(str(country),str(prod))).fetchone(); conn.close()
    return int(r[0]) if r else None
def set_manual(country,cname,prod,pname,price):
    conn=db(); conn.execute("INSERT OR REPLACE INTO number_prices (country_code,country_name,product_code,product_name,price) VALUES (?,?,?,?,?)",(str(country),str(cname),str(prod),str(pname),int(price))); conn.commit(); conn.close()
def delete_manual(country,prod):
    conn=db(); conn.execute("DELETE FROM number_prices WHERE country_code=? AND product_code=?",(str(country),str(prod))); conn.commit(); conn.close()
def get_setting(k):
    alias={"NUMBER_RATE":"FIVESIM_RATE","NUMBER_PROFIT":"FIVESIM_PROFIT","BOOST_RATE":"GLOBERBOOST_RATE","BOOST_PROFIT":"GLOBERBOOST_PROFIT"}
    k=alias.get(k,k)
    conn=db(); r=conn.execute("SELECT value FROM settings WHERE key=?",(k,)).fetchone(); conn.close()
    if r:
        try: return float(r[0])
        except: pass
    return DEFAULTS.get(k,0)
def set_setting(k,v):
    alias={"NUMBER_RATE":"FIVESIM_RATE","NUMBER_PROFIT":"FIVESIM_PROFIT","BOOST_RATE":"GLOBERBOOST_RATE","BOOST_PROFIT":"GLOBERBOOST_PROFIT"}
    k=alias.get(k,k)
    conn=db(); conn.execute("INSERT OR REPLACE INTO settings (key,value) VALUES (?,?)",(k,str(v))); conn.commit(); conn.close()
def calc_number_price(p): return int(math.ceil(float(p)*get_setting("FIVESIM_RATE")+get_setting("FIVESIM_PROFIT")))
def calc_boost(rate,qty): return int(math.ceil(float(rate)*float(qty)/1000.0*get_setting("GLOBERBOOST_RATE")+get_setting("GLOBERBOOST_PROFIT")))
def is_super(u): return bool(u) and u.lower()==SUPER_ADMIN
def is_admin(u):
    if not u: return False
    if is_super(u): return True
    conn=db(); r=conn.execute("SELECT 1 FROM admins WHERE username=?",(u.lower(),)).fetchone(); conn.close(); return bool(r)
def get_user(uid,ref_by=None):
    conn=db(); cur=conn.cursor(); cur.execute("SELECT 1 FROM users WHERE user_id=?",(uid,))
    if not cur.fetchone():
        cur.execute("INSERT INTO users (user_id,ref_by) VALUES (?,?)",(uid,ref_by)); conn.commit()
        if ref_by and ref_by!=uid:
            cur.execute("UPDATE users SET balance=balance+50 WHERE user_id=?",(ref_by,)); conn.commit(); add_tx(ref_by,50,"funding","Referral bonus - N50")
    conn.close()
def get_balance(uid):
    conn=db(); r=conn.execute("SELECT balance,spent FROM users WHERE user_id=?",(uid,)).fetchone(); conn.close(); return (r[0],r[1]) if r else (0,0)
def add_tx(uid,amt,typ,note):
    conn=db(); conn.execute("INSERT INTO transactions (user_id,amount,type,note,created_at) VALUES (?,?,?,?,?)",(uid,amt,typ,note,datetime.now().strftime("%Y-%m-%d %H:%M"))); conn.commit(); conn.close()
def save_admin(uid,username):
    if not username or not is_admin(username): return
    conn=db(); r=conn.execute("SELECT value FROM settings WHERE key='ADMIN_CHAT_IDS'").fetchone(); ids=r[0].split(",") if r and r[0] else []
    if str(uid) not in ids: ids.append(str(uid)); conn.execute("INSERT OR REPLACE INTO settings (key,value) VALUES ('ADMIN_CHAT_IDS',?)",(",".join(ids),)); conn.commit()
    conn.close()
async def notify_admins(bot,text):
    conn=db(); r=conn.execute("SELECT value FROM settings WHERE key='ADMIN_CHAT_IDS'").fetchone(); ids=r[0].split(",") if r and r[0] else []; conn.close()
    for cid in ids:
        try:
            if cid.strip(): await bot.send_message(chat_id=int(cid.strip()),text=text,reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Admin Panel ⚙️",callback_data="admin")],[InlineKeyboardButton("Home 🏠",callback_data="home")]]))
        except: pass
def now_ts(): return int(time.time())
def norm(s): return str(s).lower().strip()
def order_top(items,top,get_name):
    out=[]; used=set()
    for t in top:
        for it in items:
            if norm(get_name(it))==norm(t) or norm(t) in norm(get_name(it)):
                if id(it) not in used: out.append(it); used.add(id(it)); break
    return out+[it for it in items if id(it) not in used]
def sim_base():
    b=(FIVESIM_API_URL or "").strip().rstrip("/")
    if b.endswith("/guest"): b=b[:-6]
    if b.endswith("/v1/guest"): b=b[:-8]+"/v1"
    if b in ("https://5sim.net","http://5sim.net"): b+="/v1"
    return b
def sim_headers(): return {"Authorization":"Bearer "+FIVESIM_API_KEY,"Accept":"application/json"}
def get_number_status(ext):
    if not ext or str(ext).startswith("manual_"): return "ACTIVE"
    try:
        r=requests.get(sim_base()+"/user/check/"+str(ext),headers=sim_headers(),timeout=12); return str(r.json().get("status","ACTIVE")).upper()
    except: return "ACTIVE"
def get_sms_code(ext):
    if not ext or str(ext).startswith("manual_"): return ""
    for url in [sim_base()+"/user/check/"+str(ext), sim_base()+"/user/sms/"+str(ext)]:
        try:
            r=requests.get(url,headers=sim_headers(),timeout=12); d=r.json(); lst=d.get("sms") or d.get("sms_codes") or []
            if isinstance(lst,list) and lst:
                f=lst[0]; c=extract_code(f.get("code") or f.get("text") or "") if isinstance(f,dict) else extract_code(f)
                if c: return c
            c=extract_code(d.get("code"))
            if c: return c
        except: pass
    return ""
def cancel_strict(ext):
    if not ext or str(ext).startswith("manual_"): return False,"No real order ID"
    try:
        r=requests.get(sim_base()+"/user/cancel/"+str(ext),headers=sim_headers(),timeout=15); txt=(r.text or "").strip()
        try: d=r.json()
        except: d={}
        st=str(d.get("status","")).upper() if isinstance(d,dict) else ""
        if r.status_code==200 and st in ("CANCELED","CANCELLED"): return True,"cancelled"
        if "code" in txt.lower() or "sms" in txt.lower(): return False,"Code don enter already - cannot cancel."
        if "wait" in txt.lower(): return False,"Wait small, try again in 2 mins."
        return False,"Cannot cancel now. "+txt[:120]
    except: return False,"Network error, try again."
def parse_countries(d):
    out=[]
    if isinstance(d,dict):
        for k,v in d.items():
            if isinstance(v,dict): out.append((str(v.get("code",k)),str(v.get("name",v.get("title",k)))))
            elif isinstance(v,str): out.append((str(k),v))
    elif isinstance(d,list):
        for x in d:
            if isinstance(x,dict): out.append((str(x.get("code",x.get("id"))),str(x.get("name",x.get("title")))))
            elif isinstance(x,str): out.append((x,x))
    return out
def parse_platforms_live(d):
    out=[]
    if isinstance(d,dict):
        for k,v in d.items():
            if isinstance(v,dict):
                name=str(v.get("name",v.get("Name",v.get("title",k)))); raw=v.get("price",v.get("Price",v.get("cost",0))); price=None
                if isinstance(raw,dict):
                    if "any" in raw:
                        try: price=float(raw["any"])
                        except: pass
                    if price is None and raw:
                        try: price=float(min([float(x) for x in raw.values()]))
                        except: pass
                elif isinstance(raw,(int,float)): price=float(raw)
                elif isinstance(raw,str):
                    try: price=float(raw)
                    except: price=None
                if price is None: price=0.5
                out.append((str(k),name,float(price)))
            elif isinstance(v,(int,float)): out.append((str(k),str(k),float(v)))
    elif isinstance(d,list):
        for x in d:
            if isinstance(x,dict):
                raw=x.get("price",x.get("Price",0.5))
                try: price=float(raw) if not isinstance(raw,dict) else float(list(raw.values())[0])
                except: price=0.5
                out.append((str(x.get("code",x.get("id"))),str(x.get("name",x.get("Name",x.get("title")))),price))
    return out
def fetch_countries():
    for url in [sim_base()+"/guest/countries",sim_base()+"/user/countries"]:
        try:
            r=requests.get(url,headers=sim_headers(),timeout=12)
            if r.status_code!=200: continue
            out=parse_countries(r.json()); u=[]; seen=set()
            for c,n in out:
                if c not in seen: u.append((c,n)); seen.add(c)
            if u: return u
        except: pass
    return []
def fetch_platforms_live(country):
    for url in [sim_base()+"/guest/products/"+str(country)+"/any",sim_base()+"/guest/products/"+str(country)]:
        try:
            r=requests.get(url,headers=sim_headers(),timeout=12)
            if r.status_code!=200: continue
            out=parse_platforms_live(r.json())
            if out: return out
        except: pass
    return []
def effective_number_price(country,prod,live_prov_price):
    m=get_manual(country,prod)
    if m is not None: return int(m), "manual"
    return calc_number_price(live_prov_price), "auto"
def parse_exp(exp):
    try:
        if exp is None: return 15
        if isinstance(exp,(int,float)): return int(exp) if 0<int(exp)<1000 else 15
        if isinstance(exp,str) and exp.strip():
            try: return int(float(exp.strip()))
            except: pass
        return 15
    except: return 15
def buy_number(country,prod):
    prod=str(prod).lower().strip()
    try:
        r=requests.get(sim_base()+"/user/buy/activation/"+str(country)+"/any/"+prod,headers=sim_headers(),timeout=15); d=r.json(); phone=d.get("phone") or d.get("number")
        if phone: return True,phone,str(d.get("id") or d.get("order_id")),parse_exp(d.get("expires",d.get("expire",15))),""
        return False,None,None,0,"Out of stock"
    except: return False,None,None,0,"No number available - try again"
def get_boost_status(ext):
    if not ext or str(ext).startswith("manual_"): return "In Progress"
    try:
        r=requests.post(GLOBERBOOST_API_URL,data={"key":GLOBERBOOST_API_KEY,"action":"status","order":ext},timeout=12); return str(r.json().get("status","In Progress"))
    except: return "In Progress"
def fetch_boost_services():
    try:
        r=requests.post(GLOBERBOOST_API_URL,data={"key":GLOBERBOOST_API_KEY,"action":"services"},timeout=15); d=r.json(); out=[]
        if isinstance(d,list):
            for x in d: out.append((str(x.get("service",x.get("id"))),str(x.get("name",x.get("title"))),float(x.get("rate",x.get("price",1000))),int(x.get("min",10)),int(x.get("max",10000))))
            return out
        if isinstance(d,dict) and d.get("services"):
            for x in d["services"]: out.append((str(x.get("service")),str(x.get("name")),float(x.get("rate",1000)),int(x.get("min",10)),int(x.get("max",10000))))
            return out
    except: pass
    return []
def buy_boost_real(sid,link,qty):
    try:
        r=requests.post(GLOBERBOOST_API_URL,data={"key":GLOBERBOOST_API_KEY,"action":"add","service":sid,"link":link,"quantity":qty},timeout=15); d=r.json()
        if d.get("order"): return True,str(d["order"]),""
        return False,None,"Cannot place boost now. "+str(d)[:120]
    except: return False,None,"Network error"
def main_menu(user):
    kb=[[InlineKeyboardButton("BUY LOGS 🪵 - LIVE",callback_data="cat_logs")],[InlineKeyboardButton("BUY NUMBERS 📞 - LIVE",callback_data="buy_numbers")],[InlineKeyboardButton("BOOST 🚀 - LIVE",callback_data="boost")],[InlineKeyboardButton("Wallet 💰",callback_data="wallet"),InlineKeyboardButton("Profile 👤",callback_data="profile")],[InlineKeyboardButton("Referral 🎁",callback_data="referral"),InlineKeyboardButton("Help 🛠️",callback_data="help")]]
    if getattr(user,"username",None) and is_admin(user.username): kb.append([InlineKeyboardButton("Admin Panel ⚙️",callback_data="admin")])
    kb.append([InlineKeyboardButton("Home 🏠",callback_data="home")]); return InlineKeyboardMarkup(kb)
def back_home(): return InlineKeyboardMarkup([[InlineKeyboardButton("Back ⬅️",callback_data="home")],[InlineKeyboardButton("Home 🏠",callback_data="home")]])
def wallet_kb(): return InlineKeyboardMarkup([[InlineKeyboardButton("Add Funds 💰",callback_data="add_funds")],[InlineKeyboardButton("History 📜",callback_data="history")],[InlineKeyboardButton("My Numbers 📞",callback_data="my_numbers")],[InlineKeyboardButton("My Boost 🚀",callback_data="my_boosts")],[InlineKeyboardButton("Back ⬅️",callback_data="home")]])
def create_payment(uid,amt):
    ref="dleo_"+str(uid)+"_"+uuid.uuid4().hex[:8]
    try:
        r=requests.post("https://api.paystack.co/transaction/initialize",headers={"Authorization":"Bearer "+PAYSTACK_SECRET,"Content-Type":"application/json"},json={"email":"user"+str(uid)+"@dleoplug.com","amount":int(amt)*100,"reference":ref,"callback_url":"https://t.me/"+BOT_USERNAME},timeout=15); d=r.json()
        if d.get("status"):
            conn=db(); conn.execute("INSERT INTO payments (ref,user_id,amount) VALUES (?,?,?)",(ref,uid,int(amt))); conn.commit(); conn.close(); return ref,d["data"]["authorization_url"]
    except: pass
    return None,None
def verify_payment(ref):
    try:
        r=requests.get("https://api.paystack.co/transaction/verify/"+ref,headers={"Authorization":"Bearer "+PAYSTACK_SECRET},timeout=15); d=r.json(); return bool(d.get("status") and d["data"]["status"]=="success")
    except: return False
async def check_expired(uid):
    conn=db(); rows=conn.execute("SELECT id,price,external_id,expires_at FROM number_orders WHERE user_id=? AND status='active'",(uid,)).fetchall()
    for oid,price,ext,exp in rows:
        code=get_sms_code(ext) if ext else ""
        if code and len(code)>=3: continue
        live=get_number_status(ext) if ext else "ACTIVE"
        if live in ("EXPIRED","CANCELED","CANCELLED") or now_ts()>=(exp or 0):
            conn.execute("UPDATE number_orders SET status='expired' WHERE id=?",(oid,)); conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(price,uid)); conn.commit(); add_tx(uid,price,"refund","Refund - Number expired")
    conn.close()
def notification_worker(bot):
    import asyncio
    while True:
        try:
            time.sleep(180); loop=asyncio.new_event_loop(); asyncio.set_event_loop(loop)
            conn=db(); rows=conn.execute("SELECT id,user_id,title,link,qty,status,external_id FROM boost_orders WHERE status='processing'").fetchall(); conn.close()
            for oid,uid,title,link,qty,old,ext in rows:
                live=get_boost_status(ext)
                if live and live.lower()!=old.lower():
                    conn2=db(); conn2.execute("UPDATE boost_orders SET status=? WHERE id=?",(live,oid)); conn2.commit(); conn2.close()
                    if "complete" in live.lower(): msg="Boost Completed ✅\n\nService: "+title+"\nQty: "+str(qty)+"\nLink: "+link
                    elif "partial" in live.lower(): msg="Boost Partial ⚠️\n\nService: "+title+"\nQty: "+str(qty)
                    elif "cancel" in live.lower(): msg="Boost Cancelled ❌\n\nService: "+title
                    else: msg=""
                    if msg:
                        try: loop.run_until_complete(bot.send_message(chat_id=uid,text=msg,reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("My Boost 🚀",callback_data="my_boosts")],[InlineKeyboardButton("Home 🏠",callback_data="home")]])))
                        except: pass
            conn=db(); nrows=conn.execute("SELECT id,user_id,number_title,phone,price,external_id,notified_code FROM number_orders WHERE status='active'").fetchall(); conn.close()
            for oid,uid,title,phone,price,ext,ncode in nrows:
                code=get_sms_code(ext)
                if code and len(str(code).strip())>=3 and not ncode:
                    conn2=db(); conn2.execute("UPDATE number_orders SET notified_code=1 WHERE id=?",(oid,)); conn2.commit(); conn2.close()
                    try: loop.run_until_complete(bot.send_message(chat_id=uid,text="Order completed! 👍\n\nService: "+title+"\nNumber: "+phone+"\nCode: "+str(code).strip(),reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("My Numbers 📞",callback_data="my_numbers")],[InlineKeyboardButton("Home 🏠",callback_data="home")]])))
                    except: pass
                live=get_number_status(ext)
                if live in ("EXPIRED","CANCELED","CANCELLED"):
                    conn2=db(); conn2.execute("UPDATE number_orders SET status='expired' WHERE id=?",(oid,)); conn2.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(price,uid)); conn2.commit(); conn2.close(); add_tx(uid,price,"refund","Refund - Number expired")
                    try: loop.run_until_complete(bot.send_message(chat_id=uid,text="Number Expired ⏰\n\nService: "+title+"\nNumber: "+phone+"\n\nN"+format(price,",")+" refunded ✅",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Wallet 💰",callback_data="wallet")],[InlineKeyboardButton("Home 🏠",callback_data="home")]])))
                    except: pass
            loop.close()
        except Exception as e: logger.error(str(e)); time.sleep(60)
async def error_handler(update,context):
    logger.error(str(context.error))
    try:
        if update and update.effective_message: await update.effective_message.reply_text("Small error, try again. Tap Home 🏠",reply_markup=back_home())
    except: pass
async def start(update,context):
    user=update.effective_user; context.user_data["awaiting"]=None; ref_by=None
    if context.args:
        try: ref_by=int(context.args[0].replace("ref_",""))
        except: pass
    get_user(user.id,ref_by); save_admin(user.id,user.username); await check_expired(user.id); bal,spent=get_balance(user.id)
    text="Welcome to DLEO PLUG! - LIVE STOCK 🟢\n\nID: #"+str(user.id)+"\nBalance: N"+format(bal,",")+"\nSpent: N"+format(spent,",")+"\n\nChoose:"
    if update.message: await update.message.reply_text(text,reply_markup=main_menu(user))
    else:
        q=update.callback_query
        try: await q.edit_message_text(text,reply_markup=main_menu(user))
        except: await q.message.reply_text(text,reply_markup=main_menu(user))
async def show_wallet(update,context):
    q=update.callback_query; await q.answer(); bal,spent=get_balance(q.from_user.id); await q.edit_message_text("Wallet 💰\n\nBalance: N"+format(bal,",")+"\nSpent: N"+format(spent,","),reply_markup=wallet_kb())
async def show_history(update,context):
    q=update.callback_query; await q.answer(); conn=db(); rows=conn.execute("SELECT amount,type,note,created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 10",(q.from_user.id,)).fetchall(); conn.close(); text="History 📜\n\n"
    conn=db(); nrows=conn.execute("SELECT number_title,phone,price,status,external_id,created_at FROM number_orders WHERE user_id=? ORDER BY id DESC LIMIT 10",(q.from_user.id,)).fetchall(); conn.close()
    if nrows:
        text+="📞 NUMBERS:\n"
        for title,phone,price,st,ext,dt in nrows:
            code=""
            if st=="active":
                code=get_sms_code(ext); code=f" | Code: {code}" if code else " | Code: waiting..."
            if st in ("cancelled","expired"): code=""
            text+=f"{title}\n{phone} | N{price:,} | {st}{code} | {dt}\n\n"
    conn=db(); brows=conn.execute("SELECT title,link,price,qty,status,created_at FROM boost_orders WHERE user_id=? ORDER BY id DESC LIMIT 10",(q.from_user.id,)).fetchall(); conn.close()
    if brows:
        text+="🚀 BOOSTS:\n"
        for t,l,p,qt,s,dt in brows: text+=f"{t}\nQty: {qt} | N{p:,} | {s} | {dt}\nLink: {l}\n\n"
    if rows:
        text+="💰 TRANSACTIONS:\n"
        for amt,typ,note,dt in rows: text+=("+" if amt>=0 else "")+"N"+format(amt,",")+" - "+note+" ("+dt+")\n"
    if not rows and not nrows and not brows: text+="No history yet."
    kb=InlineKeyboardMarkup([[InlineKeyboardButton("My Numbers 📞",callback_data="my_numbers")],[InlineKeyboardButton("My Boost 🚀",callback_data="my_boosts")],[InlineKeyboardButton("Wallet 💰",callback_data="wallet")],[InlineKeyboardButton("Home 🏠",callback_data="home")]])
    await q.edit_message_text(text[:4000],reply_markup=kb)
async def show_profile(update,context):
    q=update.callback_query; await q.answer(); bal,spent=get_balance(q.from_user.id); await q.edit_message_text("Profile 👤\n\nID: #"+str(q.from_user.id)+"\n@"+str(q.from_user.username or "N/A")+"\nBalance: N"+format(bal,",")+"\nSpent: N"+format(spent,","),reply_markup=back_home())
async def show_referral(update,context):
    q=update.callback_query; await q.answer(); bot_user=(await context.bot.get_me()).username; await q.edit_message_text("Referral 🎁 - Earn N50 per person:\n\nhttps://t.me/"+bot_user+"?start=ref_"+str(q.from_user.id),reply_markup=back_home())
async def show_help(update,context):
    q=update.callback_query; await q.answer(); await q.edit_message_text("Help 🛠️\n\n1. Add Funds (Paystack)\n2. Buy LOGS / NUMBERS / BOOST\n3. Instant delivery - LIVE STOCK",reply_markup=back_home())
async def show_category(update,context):
    q=update.callback_query; await q.answer(); conn=db(); cats=[r[0] for r in conn.execute("SELECT DISTINCT category FROM log_products ORDER BY category").fetchall()]; conn.close()
    if not cats: await q.edit_message_text("BUY LOGS 🪵 - LIVE STOCK 🟢\n\nNo logs in stock now.",reply_markup=back_home()); return
    kb=[[InlineKeyboardButton(c+" 🪵",callback_data="log_cat_"+c)] for c in cats]; kb.append([InlineKeyboardButton("Search 🔍",callback_data="search_logs")]); kb.append([InlineKeyboardButton("Back ⬅️",callback_data="home")]); await q.edit_message_text("BUY LOGS 🪵 - LIVE STOCK 🟢\n\nChoose Category:",reply_markup=InlineKeyboardMarkup(kb))
async def show_log_products(update,context,cat):
    q=update.callback_query; context.user_data["log_cat"]=cat; conn=db(); rows=conn.execute("SELECT id,title,description,price FROM log_products WHERE category=? ORDER BY id DESC",(cat,)).fetchall(); conn.close(); kb=[]
    for pid,title,desc,price in rows:
        conn2=db(); cnt=conn2.execute("SELECT COUNT(*) FROM log_stock WHERE product_id=? AND status='available'",(pid,)).fetchone()[0]; conn2.close(); kb.append([InlineKeyboardButton(title+" - N"+format(price,",")+" ("+str(cnt)+" left)",callback_data="log_prod_"+str(pid))])
    kb.append([InlineKeyboardButton("Back ⬅️",callback_data="cat_logs")]); await q.edit_message_text("BUY LOGS 🪵 - LIVE\n\nCategory: "+cat+"\n\nChoose Product:",reply_markup=InlineKeyboardMarkup(kb))
async def show_log_preview(update,context,pid):
    q=update.callback_query; conn=db(); row=conn.execute("SELECT category,title,description,price FROM log_products WHERE id=?",(pid,)).fetchone(); conn.close()
    if not row: await q.edit_message_text("Not found.",reply_markup=back_home()); return
    cat,title,desc,price=row; context.user_data["log_product_id"]=pid; conn=db(); nxt=conn.execute("SELECT id,profile_link,backend_details FROM log_stock WHERE product_id=? AND status='available' ORDER BY id ASC LIMIT 1",(pid,)).fetchone(); conn.close()
    if not nxt: await q.edit_message_text("Don finish.",reply_markup=back_home()); return
    sid,plink,backend=nxt; conn=db(); cnt=conn.execute("SELECT COUNT(*) FROM log_stock WHERE product_id=? AND status='available'",(pid,)).fetchone()[0]; conn.close(); bal,_=get_balance(q.from_user.id)
    kb=[[InlineKeyboardButton("BUY NOW - N"+format(price,","),callback_data="log_buynow_"+str(pid))],[InlineKeyboardButton("Back ⬅️",callback_data="cat_logs")]]
    await q.edit_message_text("BUY LOGS 🪵 - LIVE STOCK 🟢\n\n"+title+"\n"+desc+"\nPrice: N"+format(price,",")+" | "+str(cnt)+" left\nBalance: N"+format(bal,",")+"\n\nPreview:\n"+(plink or "No preview"),reply_markup=InlineKeyboardMarkup(kb))
async def buy_log_now(update,context,pid):
    q=update.callback_query; await q.answer(); conn=db(); row=conn.execute("SELECT category,title,description,price FROM log_products WHERE id=?",(pid,)).fetchone(); conn.close()
    if not row: await q.edit_message_text("Not found.",reply_markup=back_home()); return
    cat,title,desc,price=row; bal,_=get_balance(q.from_user.id)
    if bal<price: await q.edit_message_text("Money no reach.\nNeed N"+format(price,",")+" for "+title+".\nBalance: N"+format(bal,","),reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Add Funds 💰",callback_data="add_funds")],[InlineKeyboardButton("Back ⬅️",callback_data="cat_logs")]])); return
    conn=db(); nxt=conn.execute("SELECT id,profile_link,backend_details FROM log_stock WHERE product_id=? AND status='available' ORDER BY id ASC LIMIT 1",(pid,)).fetchone(); conn.close()
    if not nxt: await q.edit_message_text("Don finish just now.",reply_markup=back_home()); return
    sid,plink,backend=nxt; conn=db(); conn.execute("UPDATE users SET balance=balance-?, spent=spent+? WHERE user_id=?",(price,price,q.from_user.id)); conn.execute("UPDATE log_stock SET status='sold',buyer_id=?,sold_at=? WHERE id=?",(q.from_user.id,datetime.now().strftime("%Y-%m-%d %H:%M"),sid)); conn.commit(); conn.close(); add_tx(q.from_user.id,-price,"purchase","Bought "+title)
    try: await notify_admins(context.bot,"🛒 NEW LOG ORDER\n\nBuyer ID: "+str(q.from_user.id)+"\nProduct: "+title+"\nPrice: N"+format(price,","))
    except: pass
    await q.edit_message_text("Success ✅\n\n"+title+"\nN"+format(price,",")+"\n\nYour Log (Backend - Keep Safe):\n"+backend,reply_markup=back_home())
async def show_buy_numbers(update,context):
    q=update.callback_query; await q.answer(); await check_expired(q.from_user.id); countries=fetch_countries()
    if not countries: await q.edit_message_text("No countries now.",reply_markup=back_home()); return
    def tk(x):
        n=norm(x[1])
        if "united states" in n or n in ("usa","us"): return 0
        if "united kingdom" in n or n in ("uk","england","gb"): return 1
        if "canada" in n: return 2
        if "germany" in n: return 3
        if "australia" in n: return 4
        return 99
    countries=sorted(countries,key=tk); context.user_data["sim_countries"]=countries; await show_countries_page(update,context,0,"")
async def show_countries_page(update,context,page,query):
    q=update.callback_query; countries=context.user_data.get("sim_countries",[]); filtered=[(c,n) for c,n in countries if match_country(query,c,n)] if query else countries; per=8; chunk=filtered[page*per:(page+1)*per]
    kb=[[InlineKeyboardButton(display_country(n),callback_data="num_country_"+str(c))] for c,n in chunk]; nav=[]
    if page>0: nav.append(InlineKeyboardButton("Prev",callback_data="country_page_"+str(page-1)))
    if (page+1)*per<len(filtered): nav.append(InlineKeyboardButton("Next",callback_data="country_page_"+str(page+1)))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("Search 🔍",callback_data="search_country")]); kb.append([InlineKeyboardButton("My Numbers 📞",callback_data="my_numbers")]); kb.append([InlineKeyboardButton("Back ⬅️",callback_data="home")])
    await q.edit_message_text("BUY NUMBERS 📞 - LIVE 🟢\n\nChoose Country:",reply_markup=InlineKeyboardMarkup(kb))
async def show_sim_platforms(update,context,country):
    q=update.callback_query; prods=fetch_platforms_live(country)
    if not prods: await q.edit_message_text("No platforms for this country. Try USA or UK.",reply_markup=back_home()); return
    prods=order_top(prods,TOP_SIM,lambda x: x[1]); context.user_data["sim_prods"]=prods; context.user_data["sim_country"]=country; await show_platforms_page(update,context,0,"")
async def show_platforms_page(update,context,page,query):
    q=update.callback_query; prods=context.user_data.get("sim_prods",[]); country=context.user_data.get("sim_country","0"); countries=dict(context.user_data.get("sim_countries",[])); cname=countries.get(country,country); filtered=[(c,n,p) for c,n,p in prods if norm(query) in norm(n)] if query else prods; per=8; chunk=filtered[page*per:(page+1)*per]; kb=[]
    for code,name,prov in chunk:
        sell,src=effective_number_price(country,code,prov)
        tag=" ✏️" if src=="manual" else ""
        kb.append([InlineKeyboardButton(f"{name} - ₦{sell:,}{tag}",callback_data="num_prod_"+str(code))])
    nav=[]
    if page>0: nav.append(InlineKeyboardButton("Prev",callback_data="sim_prod_page_"+str(page-1)))
    if (page+1)*per<len(filtered): nav.append(InlineKeyboardButton("Next",callback_data="sim_prod_page_"+str(page+1)))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("Search 🔍",callback_data="search_sim_platform")]); kb.append([InlineKeyboardButton("Back ⬅️",callback_data="buy_numbers")])
    await q.edit_message_text("BUY NUMBERS 📞 - LIVE 🟢\n\nCountry: "+display_country(cname)+"\n\nChoose Platform:",reply_markup=InlineKeyboardMarkup(kb))
async def buy_sim_number(update,context):
    q=update.callback_query; await q.answer(); prod=q.data.replace("num_prod_",""); country=context.user_data.get("sim_country","0"); prods=context.user_data.get("sim_prods",[]); name=prod; prov=0.5
    for c,n,p in prods:
        if c==prod: name=n; prov=p; break
    fresh=fetch_platforms_live(country)
    for c,n,p in fresh:
        if c==prod: prov=p; name=n; break
    sell,src=effective_number_price(country,prod,prov); bal,_=get_balance(q.from_user.id)
    if bal<sell: await q.edit_message_text("Need N"+format(sell,",")+" for "+name+".\nBalance: N"+format(bal,","),reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Add Funds 💰",callback_data="add_funds")],[InlineKeyboardButton("Back ⬅️",callback_data="home")]])); return
    ok,phone,ext,exp,err=buy_number(country,prod)
    if not ok: await q.edit_message_text("Failed: "+err+"\n\nNo money deducted.",reply_markup=back_home()); return
    cname=display_country(dict(context.user_data.get("sim_countries",[])).get(country,country)); conn=db(); conn.execute("UPDATE users SET balance=balance-?, spent=spent+? WHERE user_id=?",(sell,sell,q.from_user.id)); expires=now_ts()+(exp*60); conn.execute("INSERT INTO number_orders (user_id,number_title,phone,price,status,expires_at,external_id,created_at) VALUES (?,?,?,?,'active',?,?,?)",(q.from_user.id,name+" ("+cname+")",phone,sell,expires,ext,datetime.now().strftime("%Y-%m-%d %H:%M"))); conn.commit(); conn.close(); add_tx(q.from_user.id,-sell,"purchase","Bought "+name)
    try: await notify_admins(context.bot,"📞 NEW NUMBER ORDER\n\nBuyer ID: "+str(q.from_user.id)+"\nService: "+name+"\nNumber: "+phone+"\nSell: N"+format(sell,",")+" ("+src+")\nCountry: "+str(country)+"\nOrder ID: "+str(ext))
    except: pass
    conn2=db(); last=conn2.execute("SELECT id FROM number_orders WHERE user_id=? ORDER BY id DESC LIMIT 1",(q.from_user.id,)).fetchone(); conn2.close(); lid=last[0] if last else ""
    kb=[[InlineKeyboardButton("Check Code ✅",callback_data="my_numbers")],[InlineKeyboardButton("Cancel ❌",callback_data="cancel_one_"+str(lid))],[InlineKeyboardButton("Home 🏠",callback_data="home")]]
    try: await q.edit_message_text("Purchase successful! ✅\n\nService: "+name+" ("+cname+")\nNumber: `"+phone+"`\nCode: _waiting "+str(exp)+"mins..._\n\nPrice: N"+format(sell,","),reply_markup=InlineKeyboardMarkup(kb),parse_mode="Markdown")
    except: await q.edit_message_text("Purchase successful! ✅\n\nService: "+name+" ("+cname+")\nNumber: "+phone+"\nPrice: N"+format(sell,","),reply_markup=InlineKeyboardMarkup(kb))
async def show_my_numbers(update,context):
    q=update.callback_query; await q.answer(); await check_expired(q.from_user.id); conn=db(); rows=conn.execute("SELECT id,number_title,phone,price,status,expires_at,external_id FROM number_orders WHERE user_id=? ORDER BY id DESC LIMIT 5",(q.from_user.id,)).fetchall(); conn.close()
    if not rows: await q.edit_message_text("No number yet.",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Order New 📞",callback_data="buy_numbers")],[InlineKeyboardButton("Back ⬅️",callback_data="home")]])); return
    text="My Numbers 📞 - LIVE\n\n"; kb=[]
    for oid,title,phone,price,st,exp,ext in rows:
        mins=max(0,(exp-now_ts())//60)
        if st=="active":
            code=get_sms_code(ext)
            if code and len(str(code).strip())>=3: text+="Order completed! 👍\n\nService: "+title+"\nNumber: `"+phone+"`\nCode: `"+str(code).strip()+"`\n\n"
            else: text+="Purchase successful! ✅\n\nService: "+title+"\nNumber: `"+phone+"`\nCode: _waiting "+str(mins)+"mins..._\n\n"; kb.append([InlineKeyboardButton("Cancel "+phone+" ❌",callback_data="cancel_one_"+str(oid))])
        elif st=="expired": text+=title+"\n"+phone+"\nExpired - N"+format(price,",")+" refunded ✅\n\n"
        elif st=="cancelled": text+=title+"\n"+phone+"\nCancelled - Refunded\n\n"
    kb.append([InlineKeyboardButton("Refresh 🔄",callback_data="my_numbers")]); kb.append([InlineKeyboardButton("Order New 📞",callback_data="buy_numbers")]); kb.append([InlineKeyboardButton("Back ⬅️",callback_data="home")])
    try: await q.edit_message_text(text,reply_markup=InlineKeyboardMarkup(kb),parse_mode="Markdown")
    except: await q.edit_message_text(text.replace("`","").replace("_",""),reply_markup=InlineKeyboardMarkup(kb))
async def cancel_number_cb(update,context):
    q=update.callback_query; await q.answer(); oid=q.data.replace("cancel_one_","") if q.data.startswith("cancel_one_") else None; conn=db(); row=None
    if oid: row=conn.execute("SELECT price,external_id,status,phone,number_title FROM number_orders WHERE id=? AND user_id=?",(oid,q.from_user.id)).fetchone()
    if not row or row[2]!="active": conn.close(); await q.edit_message_text("No active number.",reply_markup=back_home()); return
    price,ext,_,phone,title=row; conn.close(); code=get_sms_code(ext)
    if code and len(str(code).strip())>=3: await q.edit_message_text("Code don enter already.\n\n"+title+"\nNumber: "+phone+"\nCode: "+str(code).strip(),reply_markup=back_home()); return
    ok,reason=cancel_strict(ext)
    if not ok: await q.edit_message_text("Cannot Cancel ❌\n\n"+reason,reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Try Again ❌",callback_data="cancel_one_"+str(oid))],[InlineKeyboardButton("My Numbers 📞",callback_data="my_numbers")],[InlineKeyboardButton("Home 🏠",callback_data="home")]])); return
    conn=db(); conn.execute("UPDATE number_orders SET status='cancelled' WHERE id=?",(oid,)); conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(price,q.from_user.id)); conn.commit(); conn.close(); add_tx(q.from_user.id,price,"refund","Refund - Number cancelled"); bal,_=get_balance(q.from_user.id); await q.edit_message_text("Cancelled ✅\n\n"+title+"\n"+phone+"\nN"+format(price,",")+" refunded.\nBalance: N"+format(bal,","),reply_markup=back_home())
async def admin_num_start(update,context):
    q=update.callback_query; await q.answer(); countries=fetch_countries()
    if not countries: await q.edit_message_text("No countries now.",reply_markup=back_home()); return
    def tk(x):
        n=norm(x[1])
        if "united states" in n or n in ("usa","us"): return 0
        if "united kingdom" in n or n in ("uk","england","gb"): return 1
        if "canada" in n: return 2
        if "germany" in n: return 3
        if "australia" in n: return 4
        return 99
    countries=sorted(countries,key=tk); context.user_data["admin_num_countries"]=countries
    await admin_num_countries_page(update,context,0,"")
async def admin_num_countries_page(update,context,page,query):
    q=update.callback_query; countries=context.user_data.get("admin_num_countries",[])
    filtered=[(c,n) for c,n in countries if match_country(query,c,n)] if query else countries
    per=8; chunk=filtered[page*per:(page+1)*per]
    kb=[[InlineKeyboardButton(display_country(n),callback_data="admin_num_country_"+str(c))] for c,n in chunk]
    nav=[]
    if page>0: nav.append(InlineKeyboardButton("Prev",callback_data="admin_num_country_page_"+str(page-1)))
    if (page+1)*per<len(filtered): nav.append(InlineKeyboardButton("Next",callback_data="admin_num_country_page_"+str(page+1)))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("Bulk Manual Price 📝 - Set Many At Once",callback_data="admin_num_bulk")])
    kb.append([InlineKeyboardButton("Search Country 🔍",callback_data="admin_num_search_country")])
    kb.append([InlineKeyboardButton("View All Manual Prices 📋",callback_data="admin_num_view")])
    kb.append([InlineKeyboardButton("Back ⬅️",callback_data="admin")])
    await q.edit_message_text("Set Number Price Manual 💲\n\nStep 1: Select Country\nIf you no set, bot go use AUTO (5sim x Rate + Profit).",reply_markup=InlineKeyboardMarkup(kb))
async def admin_num_country(update,context,cc):
    q=update.callback_query; countries=context.user_data.get("admin_num_countries",[]) or fetch_countries(); cname=cc
    for c,n in countries:
        if str(c)==str(cc): cname=n; break
    context.user_data["admin_num_country"]=cc; context.user_data["admin_num_country_name"]=cname; context.user_data["admin_num_countries"]=countries; prods=fetch_platforms_live(cc)
    if not prods: await q.edit_message_text("No platforms.",reply_markup=back_home()); return
    prods=order_top(prods,TOP_SIM,lambda x: x[1]); context.user_data["admin_num_prods"]=prods; kb=[]
    for code,name,prov in prods[:12]:
        m=get_manual(cc,code); auto=calc_number_price(prov)
        label=f"{name} - MANUAL ₦{m:,}" if m is not None else f"{name} - AUTO ₦{auto:,}"
        kb.append([InlineKeyboardButton(label,callback_data="admin_num_prod_"+str(code))])
    kb.append([InlineKeyboardButton("Back ⬅️",callback_data="admin_num_price")]); await q.edit_message_text(f"Set Number Price Manual 💲\n\nStep 2: Select Platform\nCountry: {display_country(cname)}\n\nTap to set manual (override auto) or clear to go back to auto.",reply_markup=InlineKeyboardMarkup(kb))
async def admin_num_prod(update,context,pc):
    q=update.callback_query; await q.answer(); prods=context.user_data.get("admin_num_prods",[]); pname=pc; prov=0.5
    for c,n,p in prods:
        if str(c)==str(pc): pname=n; prov=p; break
    country=context.user_data.get("admin_num_country",""); cname=context.user_data.get("admin_num_country_name",country); context.user_data["admin_num_prod"]=pc; context.user_data["admin_num_prod_name"]=pname; context.user_data["admin_num_prov"]=prov; context.user_data["awaiting"]="admin_num_price_amount"; m=get_manual(country,pc); auto=calc_number_price(prov); cur=f"Manual now: ₦{m:,}" if m is not None else "Manual: Not set (using AUTO)"; await q.edit_message_text(f"Set Number Price Manual 💲\n\nCountry: {display_country(cname)}\nPlatform: {pname}\nAUTO price: ₦{auto:,}\n{cur}\n\nType new manual amount to override auto.\nExample: 3500\n\nOr type 0 to CLEAR manual and go back to AUTO.",reply_markup=back_home())
async def admin_num_view(update,context):
    q=update.callback_query; await q.answer(); conn=db(); rows=conn.execute("SELECT country_name,product_name,price FROM number_prices ORDER BY country_name,product_name").fetchall(); conn.close()
    if not rows: await q.edit_message_text("No manual prices set yet.\nAll numbers dey use AUTO (5sim x Rate + Profit) now.",reply_markup=back_home()); return
    text="Manual Number Prices 📋 (these override AUTO)\n\n"
    for cn,pn,pr in rows: text+=f"{display_country(cn)} - {pn} - ₦{pr:,}\n"
    await q.edit_message_text(text[:4000],reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Set / Change 💲",callback_data="admin_num_price")],[InlineKeyboardButton("Back ⬅️",callback_data="admin")]]))
def get_boost_plats(services):
    plats=[]
    for sid,name,rate,mn,mx in services:
        low=norm(name); f=""
        if "tiktok" in low: f="TikTok"
        elif "instagram" in low: f="Instagram"
        elif "facebook" in low: f="Facebook"
        elif "twitter" in low or low.startswith("x "): f="X"
        elif "youtube" in low: f="YouTube"
        elif "telegram" in low: f="Telegram"
        else: f="Other"
        if f not in plats: plats.append(f)
    return plats
async def show_boost(update,context):
    q=update.callback_query; await q.answer(); services=fetch_boost_services()
    if not services: await q.edit_message_text("Boost no dey now.",reply_markup=back_home()); return
    context.user_data["boost_services"]=services; plats=get_boost_plats(services); ordered=[t for t in TOP_BOOST if t in plats]+[p for p in plats if p not in TOP_BOOST]; context.user_data["boost_platforms"]=ordered; await show_boost_plats(update,context,0,"")
async def show_boost_plats(update,context,page,query):
    q=update.callback_query; plats=context.user_data.get("boost_platforms",[]); filtered=[p for p in plats if norm(query) in norm(p)] if query else plats; per=8; chunk=filtered[page*per:(page+1)*per]; kb=[[InlineKeyboardButton(p,callback_data="boost_platform_"+p)] for p in chunk]; nav=[]
    if page>0: nav.append(InlineKeyboardButton("Prev",callback_data="boost_plat_page_"+str(page-1)))
    if (page+1)*per<len(filtered): nav.append(InlineKeyboardButton("Next",callback_data="boost_plat_page_"+str(page+1)))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("Search 🔍",callback_data="search_boost_platform")]); kb.append([InlineKeyboardButton("My Boost 🚀",callback_data="my_boosts")]); kb.append([InlineKeyboardButton("Back ⬅️",callback_data="home")]); await q.edit_message_text("BOOST 🚀 - LIVE 🟢\n\nChoose platform:",reply_markup=InlineKeyboardMarkup(kb))
async def show_boost_services_for(update,context,plat):
    q=update.callback_query; services=context.user_data.get("boost_services",[]); context.user_data["boost_current_platform"]=plat; low=norm(plat); filt=[]
    for sid,name,rate,mn,mx in services:
        nl=norm(name); match=False
        if plat=="X":
            if "twitter" in nl or " x " in nl: match=True
        elif low in nl: match=True
        elif plat=="Other": match=True
        if match: filt.append((sid,name,rate,mn,mx))
    if not filt and plat!="Other": filt=services
    context.user_data["boost_filtered"]=filt; await show_boost_services_page(update,context,0,"")
async def show_boost_services_page(update,context,page,query):
    q=update.callback_query; services=context.user_data.get("boost_filtered",[]); plat=context.user_data.get("boost_current_platform",""); filtered=[(s,n,r,mn,mx) for s,n,r,mn,mx in services if norm(query) in norm(n)] if query else services; per=8; chunk=filtered[page*per:(page+1)*per]; kb=[]
    for sid,name,rate,mn,mx in chunk: kb.append([InlineKeyboardButton(name+" - N"+format(calc_boost(rate,1000),",")+" / 1k",callback_data="buyboost_"+str(sid))])
    nav=[]
    if page>0: nav.append(InlineKeyboardButton("Prev",callback_data="boost_service_page_"+str(page-1)))
    if (page+1)*per<len(filtered): nav.append(InlineKeyboardButton("Next",callback_data="boost_service_page_"+str(page+1)))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton("Search 🔍",callback_data="search_boost_service")]); kb.append([InlineKeyboardButton("Back ⬅️",callback_data="boost")]); await q.edit_message_text("BOOST 🚀 - LIVE 🟢\n\n"+plat+" - per 1k:",reply_markup=InlineKeyboardMarkup(kb))
async def buy_boost_cb(update,context):
    q=update.callback_query; await q.answer(); sid=q.data.replace("buyboost_",""); services=context.user_data.get("boost_services",[]); name="Boost"; rate=1000; mn=10; mx=10000
    for s,n,r,a,b in services:
        if str(s)==sid: name=n; rate=r; mn=a; mx=b
    context.user_data["boost_title"]=name; context.user_data["boost_service_id"]=sid; context.user_data["boost_rate"]=rate; context.user_data["boost_min"]=mn; context.user_data["boost_max"]=mx; context.user_data["awaiting"]="boost_quantity"
    await q.edit_message_text(name+" - LIVE 🟢\n\nN"+format(calc_boost(rate,1000),",")+" / 1k\nMin: "+str(mn)+" | Max: "+str(mx)+"\n\nHow many?\nExample: 5000",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back ⬅️",callback_data="boost")],[InlineKeyboardButton("Home 🏠",callback_data="home")]]))
async def show_my_boosts(update,context):
    q=update.callback_query; await q.answer(); conn=db(); rows=conn.execute("SELECT title,link,price,qty,status,external_id FROM boost_orders WHERE user_id=? ORDER BY id DESC LIMIT 5",(q.from_user.id,)).fetchall(); conn.close()
    if not rows: await q.edit_message_text("No boost yet.",reply_markup=back_home()); return
    text="My Boost 🚀 - LIVE\n\n"
    for t,l,p,qt,s,ext in rows: text+=t+"\n"+str(qt)+" | "+l+"\nN"+format(p,",")+" - "+get_boost_status(ext)+"\n\n"
    await q.edit_message_text(text,reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Refresh 🔄",callback_data="my_boosts")],[InlineKeyboardButton("Order New 🚀",callback_data="boost")],[InlineKeyboardButton("Back ⬅️",callback_data="home")]]))
async def check_pay_cb(update,context):
    q=update.callback_query; await q.answer(); ref=context.user_data.get("pay_ref")
    if not ref:
        conn=db(); row=conn.execute("SELECT ref FROM payments WHERE user_id=? AND status='pending' ORDER BY rowid DESC LIMIT 1",(q.from_user.id,)).fetchone(); conn.close()
        if row: ref=row[0]
    if not ref: await q.edit_message_text("No pending payment.",reply_markup=back_home()); return
    if verify_payment(ref):
        conn=db(); row=conn.execute("SELECT amount,status FROM payments WHERE ref=?",(ref,)).fetchone()
        if row and row[1]=="pending":
            conn.execute("UPDATE payments SET status='success' WHERE ref=?",(ref,)); conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(row[0],q.from_user.id)); conn.commit(); bal,_=get_balance(q.from_user.id); await q.edit_message_text("Payment Confirmed! ✅\n\nN"+format(row[0],",")+" added.\nBalance: N"+format(bal,","),reply_markup=wallet_kb()); add_tx(q.from_user.id,row[0],"funding","Funding via Paystack")
            try: await notify_admins(context.bot,"💰 NEW FUNDING\n\nBuyer ID: "+str(q.from_user.id)+"\nAmount: N"+format(row[0],","))
            except: pass
        else: await q.edit_message_text("Already confirmed.",reply_markup=back_home())
        conn.close()
    else: await q.edit_message_text("Not confirmed yet. Wait, tap Check Again.",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Check Again 🔄",callback_data="check_pay")],[InlineKeyboardButton("Back ⬅️",callback_data="home")]]))
async def show_admin(update,context):
    q=update.callback_query
    if not is_admin(q.from_user.username): await q.answer("Not authorized",show_alert=True); return
    await q.answer(); kb=[[InlineKeyboardButton("Set Number Price Manual 💲 (Override Auto)",callback_data="admin_num_price")],[InlineKeyboardButton("Add Log 🪵",callback_data="admin_add_log_fast")],[InlineKeyboardButton("View Logs 📦",callback_data="admin_view_logs")],[InlineKeyboardButton("All Orders 📊",callback_data="admin_overview")],[InlineKeyboardButton("View All Users 👥",callback_data="view_all_users")],[InlineKeyboardButton("Bulk Balance 💰",callback_data="bulk_balance")],[InlineKeyboardButton("Set Price - Auto Rates 💲",callback_data="admin_pricing")],[InlineKeyboardButton("Manage Users 👥",callback_data="manage_users")]]
    if is_super(q.from_user.username): kb.append([InlineKeyboardButton("Manage Admins ⚙️",callback_data="manage_admins")])
    kb.append([InlineKeyboardButton("Back ⬅️",callback_data="home")]); await q.edit_message_text("Admin Panel ⚙️\n\nNumbers: AUTO (5sim x Rate + Profit) unless you set MANUAL override\nBoost: AUTO - x "+str(get_setting("GLOBERBOOST_RATE"))+" + N"+format(int(get_setting("GLOBERBOOST_PROFIT")),","),reply_markup=InlineKeyboardMarkup(kb))
async def show_pricing(update,context):
    q=update.callback_query; await q.answer(); kb=[[InlineKeyboardButton("Numbers Rate: "+str(get_setting("FIVESIM_RATE")),callback_data="set_fivesim_rate")],[InlineKeyboardButton("Numbers Profit: N"+format(int(get_setting("FIVESIM_PROFIT")),","),callback_data="set_fivesim_profit")],[InlineKeyboardButton("Boost Rate: "+str(get_setting("GLOBERBOOST_RATE")),callback_data="set_globerboost_rate")],[InlineKeyboardButton("Boost Profit: N"+format(int(get_setting("GLOBERBOOST_PROFIT")),","),callback_data="set_globerboost_profit")],[InlineKeyboardButton("Set Number Manual Override 💲",callback_data="admin_num_price")],[InlineKeyboardButton("Back ⬅️",callback_data="admin")]]
    await q.edit_message_text("Set Price 💲 - Auto Rates\n\nNumbers AUTO: x "+str(get_setting("FIVESIM_RATE"))+" + N"+format(int(get_setting("FIVESIM_PROFIT")),",")+"\nBoost AUTO: x "+str(get_setting("GLOBERBOOST_RATE"))+" + N"+format(int(get_setting("GLOBERBOOST_PROFIT")),",")+"\n\nManual override for numbers dey for Set Number Price Manual.",reply_markup=InlineKeyboardMarkup(kb))
async def manage_admins(update,context):
    q=update.callback_query
    if not is_super(q.from_user.username): await q.answer("Only Super Admin",show_alert=True); return
    await q.answer(); conn=db(); rows=conn.execute("SELECT username FROM admins").fetchall(); conn.close(); text="Manage Admins ⚙️\n\nSuper: @hardesoy3\n\nOthers:\n"
    for r in rows: text+="@"+r[0]+"\n"
    if not rows: text+="None"
    await q.edit_message_text(text,reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Add Admin ➕",callback_data="add_admin")],[InlineKeyboardButton("Remove Admin ➖",callback_data="remove_admin")],[InlineKeyboardButton("Back ⬅️",callback_data="admin")]]))
async def manage_users(update,context):
    q=update.callback_query
    if not is_admin(q.from_user.username): await q.answer("Not authorized",show_alert=True); return
    await q.answer(); await q.edit_message_text("Manage Users 👥",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("View All Users 👥",callback_data="view_all_users")],[InlineKeyboardButton("Bulk Balance 💰",callback_data="bulk_balance")],[InlineKeyboardButton("Add Balance ➕",callback_data="add_balance")],[InlineKeyboardButton("Subtract Balance ➖",callback_data="remove_balance")],[InlineKeyboardButton("Edit Balance ✏️",callback_data="edit_balance")],[InlineKeyboardButton("Check Balance 🔍",callback_data="check_balance")],[InlineKeyboardButton("Back ⬅️",callback_data="admin")]]))
async def admin_view_logs(update,context):
    q=update.callback_query; await q.answer(); conn=db(); rows=conn.execute("SELECT id,category,title,price FROM log_products ORDER BY id DESC").fetchall(); conn.close()
    if not rows: await q.edit_message_text("No logs yet.",reply_markup=back_home()); return
    text="Logs Stock 📦:\n\n"
    for pid,cat,title,price in rows:
        conn2=db(); cnt=conn2.execute("SELECT COUNT(*) FROM log_stock WHERE product_id=? AND status='available'",(pid,)).fetchone()[0]; conn2.close(); text+="["+cat+"] "+title+" - N"+format(price,",")+" | "+str(cnt)+" left\n"
    await q.edit_message_text(text,reply_markup=back_home())
async def show_admin_overview(update,context):
    q=update.callback_query; await q.answer(); conn=db(); tu=conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]; ts=conn.execute("SELECT COALESCE(SUM(spent),0) FROM users").fetchone()[0]; tb=conn.execute("SELECT COALESCE(SUM(balance),0) FROM users").fetchone()[0]; lg=conn.execute("SELECT COUNT(*) FROM log_stock WHERE status='sold'").fetchone()[0]; nm=conn.execute("SELECT COUNT(*) FROM number_orders").fetchone()[0]; bs=conn.execute("SELECT COUNT(*) FROM boost_orders").fetchone()[0]; conn.close()
    await q.edit_message_text(f"📊 OVERVIEW\n\nUsers: {tu}\nBalance in wallets: N{tb:,}\nSpent: N{ts:,}\n\nLogs Sold: {lg}\nNumbers: {nm}\nBoosts: {bs}",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("All Numbers 📞",callback_data="overview_numbers")],[InlineKeyboardButton("All Boosts 🚀",callback_data="overview_boosts")],[InlineKeyboardButton("Back ⬅️",callback_data="admin")]]))
async def show_overview_detail(update,context,kind):
    q=update.callback_query; await q.answer(); conn=db(); text=""
    if kind=="numbers":
        rows=conn.execute("SELECT user_id,number_title,phone,price,status,created_at,external_id FROM number_orders ORDER BY id DESC LIMIT 15").fetchall(); text="📞 Numbers (Last 15)\n\n"
        for uid,title,phone,price,st,dt,ext in rows: text+=f"ID: {uid} | {title} | {phone} | N{price:,} | {st} | {dt}\n\n"
    elif kind=="boosts":
        rows=conn.execute("SELECT user_id,title,link,price,qty,status,created_at FROM boost_orders ORDER BY id DESC LIMIT 15").fetchall(); text="🚀 Boosts (Last 15)\n\n"
        for uid,title,link,price,qt,st,dt in rows: text+=f"ID: {uid} | {title} | Qty: {qt} | N{price:,} | {st}\nLink: {link}\n\n"
    conn.close()
    if not text: text="No orders."
    await q.edit_message_text(text[:4000],reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back ⬅️",callback_data="admin")]]))
async def on_callback(update,context):
    q=update.callback_query; data=q.data
    if data=="home": await start(update,context)
    elif data=="wallet": await show_wallet(update,context)
    elif data=="history": await show_history(update,context)
    elif data=="profile": await show_profile(update,context)
    elif data=="referral": await show_referral(update,context)
    elif data=="help": await show_help(update,context)
    elif data=="cat_logs": await show_category(update,context)
    elif data.startswith("log_cat_"): await show_log_products(update,context,data.replace("log_cat_",""))
    elif data.startswith("log_prod_"): await show_log_preview(update,context,data.replace("log_prod_",""))
    elif data.startswith("log_buynow_"): await buy_log_now(update,context,data.replace("log_buynow_",""))
    elif data=="search_logs": context.user_data["awaiting"]="search_logs"; await q.answer(); await q.edit_message_text("Type to search logs.",reply_markup=back_home())
    elif data=="buy_numbers": await show_buy_numbers(update,context)
    elif data.startswith("country_page_"): await show_countries_page(update,context,int(data.replace("country_page_","")),"")
    elif data=="search_country": context.user_data["awaiting"]="search_country"; await q.answer(); await q.edit_message_text("Type country. Example: USA",reply_markup=back_home())
    elif data.startswith("num_country_"): await show_sim_platforms(update,context,data.replace("num_country_",""))
    elif data.startswith("sim_prod_page_"): await show_platforms_page(update,context,int(data.replace("sim_prod_page_","")),"")
    elif data=="search_sim_platform": context.user_data["awaiting"]="search_sim_platform"; await q.answer(); await q.edit_message_text("Type platform. Example: WhatsApp",reply_markup=back_home())
    elif data.startswith("num_prod_"): await buy_sim_number(update,context)
    elif data=="my_numbers": await show_my_numbers(update,context)
    elif data.startswith("cancel_one_"): await cancel_number_cb(update,context)
    elif data=="admin_num_price": await admin_num_start(update,context)
    elif data.startswith("admin_num_country_page_"): await admin_num_countries_page(update,context,int(data.replace("admin_num_country_page_","")),"")
    elif data=="admin_num_search_country": context.user_data["awaiting"]="admin_num_search_country"; await q.answer(); await q.edit_message_text("Type country to set price.\nExample: USA",reply_markup=back_home())
    elif data=="admin_num_bulk": context.user_data["awaiting"]="admin_num_bulk_manual"; await q.answer(); await q.edit_message_text("Bulk Manual Price 📝\n\nSend like this (one per line):\nUSA | WhatsApp | 3500\nUSA | Telegram | 2100\nUK | Telegram | 1900\n\nType 0 to clear one: USA | WhatsApp | 0",reply_markup=back_home())
    elif data.startswith("admin_num_country_"): await admin_num_country(update,context,data.replace("admin_num_country_",""))
    elif data.startswith("admin_num_prod_"): await admin_num_prod(update,context,data.replace("admin_num_prod_",""))
    elif data=="admin_num_view": await admin_num_view(update,context)
    elif data=="boost": await show_boost(update,context)
    elif data.startswith("boost_plat_page_"): await show_boost_plats(update,context,int(data.replace("boost_plat_page_","")),"")
    elif data=="search_boost_platform": context.user_data["awaiting"]="search_boost_platform"; await q.answer(); await q.edit_message_text("Type platform. Example: TikTok",reply_markup=back_home())
    elif data.startswith("boost_platform_"): await show_boost_services_for(update,context,data.replace("boost_platform_",""))
    elif data.startswith("boost_service_page_"): await show_boost_services_page(update,context,int(data.replace("boost_service_page_","")),"")
    elif data=="search_boost_service": context.user_data["awaiting"]="search_boost_service"; await q.answer(); await q.edit_message_text("Type service. Example: Followers",reply_markup=back_home())
    elif data.startswith("buyboost_"): await buy_boost_cb(update,context)
    elif data=="my_boosts": await show_my_boosts(update,context)
    elif data=="add_funds": context.user_data["awaiting"]="add_funds"; await q.answer(); await q.edit_message_text("How much you wan fund?\nExample: 5000\nMin: 500",reply_markup=back_home())
    elif data=="check_pay": await check_pay_cb(update,context)
    elif data=="admin": await show_admin(update,context)
    elif data=="admin_overview": await show_admin_overview(update,context)
    elif data.startswith("overview_"): await show_overview_detail(update,context,data.replace("overview_",""))
    elif data=="view_all_users":
        await q.answer(); conn=db(); total=conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]; rows=conn.execute("SELECT user_id,balance,spent FROM users ORDER BY balance DESC LIMIT 20").fetchall(); conn.close(); text=f"All Users ({total})\n\n"
        for uid,bal,sp in rows: text+=f"ID: {uid} | Bal: N{bal:,} | Spent: N{sp:,}\n"
        await q.edit_message_text(text,reply_markup=back_home())
    elif data=="admin_pricing": await show_pricing(update,context)
    elif data=="manage_admins": await manage_admins(update,context)
    elif data=="manage_users": await manage_users(update,context)
    elif data=="admin_view_logs": await admin_view_logs(update,context)
    elif data=="bulk_balance": context.user_data["awaiting"]="bulk_balance"; await q.answer(); await q.edit_message_text("Bulk Balance - send:\nID amount\nExample:\n123456 5000",reply_markup=back_home())
    elif data=="bulk_price": context.user_data["awaiting"]="bulk_price"; await q.answer(); await q.edit_message_text("Send: Numbers Rate, Numbers Profit, Boost Rate, Boost Profit\nExample: 1600 1000 1500 1000",reply_markup=back_home())
    elif data.startswith("set_"): context.user_data["awaiting"]=data; await q.answer(); await q.edit_message_text("Send new value for "+data,reply_markup=back_home())
    elif data=="admin_add_log_fast": context.user_data["awaiting"]="admin_add_log_fast"; await q.answer(); await q.edit_message_text("Add Log Bulk 🪵\n\nSend like this:\nCategory: Facebook\nTitle: Facebook with page\nPrice: 100\nPreview: www.facebook.com/user | mail: a@gmail.com . Password: 1234@56 . 2fa.live: xxxx\nPreview: www.facebook.com/user2 | mail: b@gmail.com . Password: 1234@56 . 2fa.live: yyyy\n\nFirst part before | = Preview (buyer see before pay)\nSecond part after | = Backend (buyer see ONLY after pay)",reply_markup=back_home())
    elif data=="add_admin": context.user_data["awaiting"]="add_admin"; await q.answer(); await q.edit_message_text("Send admin username without @",reply_markup=back_home())
    elif data=="remove_admin": context.user_data["awaiting"]="remove_admin"; await q.answer(); await q.edit_message_text("Send admin username to remove",reply_markup=back_home())
    elif data=="add_balance": context.user_data["awaiting"]="add_balance"; await q.answer(); await q.edit_message_text("Send: UserID Amount",reply_markup=back_home())
    elif data=="remove_balance": context.user_data["awaiting"]="remove_balance"; await q.answer(); await q.edit_message_text("Send: UserID Amount",reply_markup=back_home())
    elif data=="edit_balance": context.user_data["awaiting"]="edit_balance"; await q.answer(); await q.edit_message_text("Send: UserID NewBalance",reply_markup=back_home())
    elif data=="check_balance": context.user_data["awaiting"]="check_balance"; await q.answer(); await q.edit_message_text("Send UserID",reply_markup=back_home())
async def on_message(update,context):
    msg=update.message
    if not msg or not msg.text: return
    text=msg.text.strip(); user=update.effective_user; get_user(user.id); awaiting=context.user_data.get("awaiting")
    if not awaiting: await msg.reply_text("Tap button below 👇",reply_markup=main_menu(user)); return
    if awaiting=="admin_num_bulk_manual":
        lines=[l.strip() for l in text.strip().split("\n") if l.strip()]; countries=fetch_countries(); plat_cache={}; saved=[]; failed=[]
        for line in lines:
            try:
                parts=[x.strip() for x in line.split("|")]
                if len(parts)!=3: failed.append(line+" -> format no correct, use Country | Platform | Price"); continue
                c_q,p_q,price_s=parts; price=int(price_s.replace(",","").replace("N",""))
                c_code,c_name=resolve_country_strict(c_q,countries)
                if not c_code: failed.append(line+" -> country no find"); continue
                if c_code not in plat_cache: plat_cache[c_code]=fetch_platforms_live(c_code)
                p_code=None; p_name=None
                for pc,pn,prov in plat_cache[c_code]:
                    if norm(p_q)==norm(pn): p_code=pc; p_name=pn; break
                if not p_code:
                    for pc,pn,prov in plat_cache[c_code]:
                        if norm(p_q) in norm(pn): p_code=pc; p_name=pn; break
                if not p_code: failed.append(line+" -> platform no find for "+display_country(c_name)); continue
                if price==0: delete_manual(c_code,p_code); saved.append(f"{display_country(c_name)} - {p_name} -> cleared to AUTO")
                else: set_manual(c_code,c_name,p_code,p_name,price); saved.append(f"{display_country(c_name)} - {p_name} = ₦{price:,}")
            except Exception as e: failed.append(line+" -> "+str(e)[:80])
        context.user_data["awaiting"]=None; msg_txt="Bulk Manual Done ✅\n\n"
        if saved: msg_txt+="Saved:\n"+"\n".join(saved)+"\n\n"
        if failed: msg_txt+="Failed:\n"+"\n".join(failed)+"\n\n"
        msg_txt+="Buyer go see MANUAL price now (override AUTO)."
        await msg.reply_text(msg_txt[:4000],reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("View Manual Prices 📋",callback_data="admin_num_view")],[InlineKeyboardButton("Bulk Again 📝",callback_data="admin_num_bulk")],[InlineKeyboardButton("Admin ⚙️",callback_data="admin")]]))
        return
    if awaiting=="admin_num_price_amount":
        try:
            price=int(text.replace(",","").replace("N",""))
            country=context.user_data.get("admin_num_country",""); cname=context.user_data.get("admin_num_country_name",country); prod=context.user_data.get("admin_num_prod",""); pname=context.user_data.get("admin_num_prod_name",prod)
            if price==0:
                delete_manual(country,prod); context.user_data["awaiting"]=None; await msg.reply_text(f"✅ Cleared manual for {display_country(cname)} - {pname}.\n\nE go use AUTO (5sim x Rate + Profit) now.",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Set Another 💲",callback_data="admin_num_price")],[InlineKeyboardButton("Admin ⚙️",callback_data="admin")]]))
            else:
                set_manual(country,cname,prod,pname,price); context.user_data["awaiting"]=None; await msg.reply_text(f"✅ Saved!\n\n{display_country(cname)} - {pname} = ₦{price:,} (MANUAL)\n\nThis go override AUTO. Buyer go see this price now.",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Set Another 💲",callback_data="admin_num_price")],[InlineKeyboardButton("View Manual Prices 📋",callback_data="admin_num_view")],[InlineKeyboardButton("Admin ⚙️",callback_data="admin")]]))
        except: await msg.reply_text("Send number only. Example: 3500 (or 0 to clear)",reply_markup=back_home())
        return
    if awaiting=="admin_num_search_country":
        context.user_data["awaiting"]=None; countries=context.user_data.get("admin_num_countries",[]); filt=[(c,n) for c,n in countries if text.lower() in n.lower() or match_country(text,c,n)]
        if not filt: await msg.reply_text("No country match '"+text+"'",reply_markup=back_home()); return
        kb=[[InlineKeyboardButton(display_country(n),callback_data="admin_num_country_"+str(c))] for c,n in filt[:8]]; kb.append([InlineKeyboardButton("Back ⬅️",callback_data="admin_num_price")]); await msg.reply_text(f"Results for '{text}':",reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="search_country":
        context.user_data["awaiting"]=None; countries=context.user_data.get("sim_countries",[]); filt=[(c,n) for c,n in countries if text.lower() in n.lower() or match_country(text,c,n)]
        if not filt: await msg.reply_text("No country match '"+text+"'",reply_markup=back_home()); return
        kb=[[InlineKeyboardButton(display_country(n),callback_data="num_country_"+str(c))] for c,n in filt[:8]]; kb.append([InlineKeyboardButton("Back ⬅️",callback_data="buy_numbers")]); await msg.reply_text(f"Results for '{text}':",reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="search_sim_platform":
        context.user_data["awaiting"]=None; prods=context.user_data.get("sim_prods",[]); country=context.user_data.get("sim_country",""); filt=[(c,n,p) for c,n,p in prods if text.lower() in n.lower()]
        if not filt: await msg.reply_text("No platform match.",reply_markup=back_home()); return
        kb=[]
        for c,n,p in filt[:8]:
            sell,src=effective_number_price(country,c,p); kb.append([InlineKeyboardButton(f"{n} - ₦{sell:,}",callback_data="num_prod_"+str(c))])
        kb.append([InlineKeyboardButton("Back ⬅️",callback_data="buy_numbers")]); await msg.reply_text(f"Results for '{text}':",reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="search_logs":
        context.user_data["awaiting"]=None; conn=db(); rows=conn.execute("SELECT id,title,price FROM log_products WHERE title LIKE ? OR category LIKE ? ORDER BY id DESC LIMIT 8",("%"+text+"%","%"+text+"%")).fetchall(); conn.close()
        if not rows: await msg.reply_text("No log match.",reply_markup=back_home()); return
        kb=[[InlineKeyboardButton(f"{t} - N{p:,}",callback_data="log_prod_"+str(pid))] for pid,t,p in rows]; kb.append([InlineKeyboardButton("Back ⬅️",callback_data="cat_logs")]); await msg.reply_text(f"Results for '{text}':",reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="search_boost_platform":
        context.user_data["awaiting"]=None; plats=context.user_data.get("boost_platforms",[]); filt=[p for p in plats if text.lower() in p.lower()]
        if not filt: await msg.reply_text("No platform match.",reply_markup=back_home()); return
        kb=[[InlineKeyboardButton(p,callback_data="boost_platform_"+p)] for p in filt[:8]]; kb.append([InlineKeyboardButton("Back ⬅️",callback_data="boost")]); await msg.reply_text(f"Results for '{text}':",reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="search_boost_service":
        context.user_data["awaiting"]=None; services=context.user_data.get("boost_filtered",[]) or context.user_data.get("boost_services",[]); filt=[(s,n,r,mn,mx) for s,n,r,mn,mx in services if text.lower() in n.lower()]
        if not filt: await msg.reply_text("No service match.",reply_markup=back_home()); return
        kb=[]
        for sid,name,rate,mn,mx in filt[:8]: kb.append([InlineKeyboardButton(f"{name} - N{calc_boost(rate,1000):,} / 1k",callback_data="buyboost_"+str(sid))])
        kb.append([InlineKeyboardButton("Back ⬅️",callback_data="boost")]); await msg.reply_text(f"Results for '{text}':",reply_markup=InlineKeyboardMarkup(kb)); return
    if awaiting=="add_funds":
        try:
            amt=int(text.replace(",","").replace("N",""))
            if amt<500: await msg.reply_text("Min na N500.",reply_markup=back_home()); return
            ref,url=create_payment(user.id,amt)
            if not url: await msg.reply_text("Payment error.",reply_markup=back_home()); return
            context.user_data["pay_ref"]=ref; context.user_data["awaiting"]=None; await msg.reply_text(f"Pay N{amt:,} here 👇\n\n{url}",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Pay Now 💰",url=url)],[InlineKeyboardButton("I Don Pay - Check ✅",callback_data="check_pay")],[InlineKeyboardButton("Back ⬅️",callback_data="home")]]))
        except: await msg.reply_text("Send number only. Example: 5000",reply_markup=back_home())
        return
    if awaiting in ("set_fivesim_rate","set_fivesim_profit","set_globerboost_rate","set_globerboost_profit"):
        try:
            val=float(text.replace(",","").replace("N","")); mp={"set_fivesim_rate":"FIVESIM_RATE","set_fivesim_profit":"FIVESIM_PROFIT","set_globerboost_rate":"GLOBERBOOST_RATE","set_globerboost_profit":"GLOBERBOOST_PROFIT"}; set_setting(mp[awaiting],val); context.user_data["awaiting"]=None; await msg.reply_text(f"✅ Saved! {mp[awaiting]} = {val}\nAUTO price go update now (except where you set MANUAL).",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Admin ⚙️",callback_data="admin")],[InlineKeyboardButton("Home 🏠",callback_data="home")]]))
        except: await msg.reply_text("Send number only.",reply_markup=back_home())
        return
    if awaiting=="bulk_price":
        try:
            p=text.replace(","," ").split(); set_setting("FIVESIM_RATE",float(p[0])); set_setting("FIVESIM_PROFIT",float(p[1])); set_setting("GLOBERBOOST_RATE",float(p[2])); set_setting("GLOBERBOOST_PROFIT",float(p[3])); context.user_data["awaiting"]=None; await msg.reply_text(f"✅ Bulk saved!\nNumbers AUTO: x{p[0]} + N{p[1]}\nBoost AUTO: x{p[2]} + N{p[3]}",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Admin ⚙️",callback_data="admin")]]))
        except: await msg.reply_text("Send: 1600 1000 1500 1000",reply_markup=back_home())
        return
    if awaiting=="boost_quantity":
        try:
            qty=int(text.replace(",","")); mn=context.user_data.get("boost_min",10); mx=context.user_data.get("boost_max",10000)
            if qty<mn or qty>mx: await msg.reply_text(f"Min {mn} Max {mx}",reply_markup=back_home()); return
            context.user_data["boost_qty"]=qty; context.user_data["awaiting"]="boost_link"; await msg.reply_text("Send your link now.",reply_markup=back_home())
        except: await msg.reply_text("Send number only.",reply_markup=back_home())
        return
    if awaiting=="boost_link":
        link=text; qty=context.user_data.get("boost_qty",1000); rate=context.user_data.get("boost_rate",1000); title=context.user_data.get("boost_title","Boost"); sid=context.user_data.get("boost_service_id")
        try:
            for s,n,r,mn,mx in fetch_boost_services():
                if str(s)==str(sid): rate=r; title=n; break
        except: pass
        price=calc_boost(rate,qty); bal,_=get_balance(user.id)
        if bal<price: await msg.reply_text(f"Money no reach. Need N{price:,} Balance: N{bal:,}",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Add Funds 💰",callback_data="add_funds")]])); context.user_data["awaiting"]=None; return
        ok,ext,err=buy_boost_real(sid,link,qty)
        if not ok: await msg.reply_text("Failed: "+str(err)+"\nNo money deducted.",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Try Again 🚀",callback_data="boost")]])); context.user_data["awaiting"]=None; return
        conn=db(); conn.execute("UPDATE users SET balance=balance-?, spent=spent+? WHERE user_id=?",(price,price,user.id)); conn.execute("INSERT INTO boost_orders (user_id,title,link,price,qty,status,external_id,created_at) VALUES (?,?,?,?,?,'processing',?,?)",(user.id,title,link,price,qty,ext,datetime.now().strftime("%Y-%m-%d %H:%M"))); conn.commit(); conn.close(); add_tx(user.id,-price,"purchase","Bought "+title); context.user_data["awaiting"]=None; await msg.reply_text(f"Boost Ordered ✅\n\n{title}\nQty: {qty}\nLink: {link}\nPrice: N{price:,}\nOrder ID: {ext}",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("My Boost 🚀",callback_data="my_boosts")],[InlineKeyboardButton("Home 🏠",callback_data="home")]])); return
    if awaiting=="add_balance":
        try:
            u,a=text.replace(","," ").split(); uid=int(u); amt=int(a); conn=db(); conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(amt,uid)); conn.commit(); conn.close(); add_tx(uid,amt,"funding","Admin add"); context.user_data["awaiting"]=None; await msg.reply_text(f"✅ Added N{amt:,} to {uid}",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Home 🏠",callback_data="home")]]))
        except: await msg.reply_text("Send: UserID Amount",reply_markup=back_home())
        return
    if awaiting=="remove_balance":
        try:
            u,a=text.replace(","," ").split(); uid=int(u); amt=int(a); conn=db(); conn.execute("UPDATE users SET balance=balance-? WHERE user_id=?",(amt,uid)); conn.commit(); conn.close(); context.user_data["awaiting"]=None; await msg.reply_text(f"✅ Removed N{amt:,} from {uid}",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Home 🏠",callback_data="home")]]))
        except: await msg.reply_text("Send: UserID Amount",reply_markup=back_home())
        return
    if awaiting=="edit_balance":
        try:
            u,a=text.replace(","," ").split(); uid=int(u); amt=int(a); conn=db(); conn.execute("UPDATE users SET balance=? WHERE user_id=?",(amt,uid)); conn.commit(); conn.close(); context.user_data["awaiting"]=None; await msg.reply_text(f"✅ Balance for {uid} set to N{amt:,}",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Home 🏠",callback_data="home")]]))
        except: await msg.reply_text("Send: UserID NewBalance",reply_markup=back_home())
        return
    if awaiting=="check_balance":
        try:
            uid=int(text.strip()); bal,sp=get_balance(uid); context.user_data["awaiting"]=None; await msg.reply_text(f"User {uid}\nBalance: N{bal:,}\nSpent: N{sp:,}",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Home 🏠",callback_data="home")]]))
        except: await msg.reply_text("Send UserID only",reply_markup=back_home())
        return
    if awaiting=="bulk_balance":
        try:
            done=0
            for line in text.strip().split("\n"):
                p=line.replace(","," ").split()
                if len(p)!=2: continue
                conn=db(); conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(int(p[1]),int(p[0]))); conn.commit(); conn.close(); done+=1
            context.user_data["awaiting"]=None; await msg.reply_text(f"✅ Bulk done for {done} users.",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Home 🏠",callback_data="home")]]))
        except: await msg.reply_text("Send:\n123456 5000",reply_markup=back_home())
        return
    if awaiting=="add_admin":
        try:
            uname=text.replace("@","").lower().strip(); conn=db(); conn.execute("INSERT OR REPLACE INTO admins (username,added_by) VALUES (?,?)",(uname,user.username or "")); conn.commit(); conn.close(); context.user_data["awaiting"]=None; await msg.reply_text(f"✅ @{uname} don become admin.",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Home 🏠",callback_data="home")]]))
        except: await msg.reply_text("Send username",reply_markup=back_home())
        return
    if awaiting=="remove_admin":
        try:
            uname=text.replace("@","").lower().strip(); conn=db(); conn.execute("DELETE FROM admins WHERE username=?",(uname,)); conn.commit(); conn.close(); context.user_data["awaiting"]=None; await msg.reply_text(f"✅ @{uname} removed.",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Home 🏠",callback_data="home")]]))
        except: await msg.reply_text("Send username",reply_markup=back_home())
        return
    if awaiting=="admin_add_log_fast":
        try:
            lines=[l.strip() for l in text.strip().split("\n") if l.strip()]
            cat=""; title=""; price=0; previews=[]
            for line in lines:
                low=line.lower()
                if low.startswith("category:"): cat=line.split(":",1)[1].strip()
                elif low.startswith("title:"): title=line.split(":",1)[1].strip()
                elif low.startswith("price:"): price=int(line.split(":",1)[1].strip().replace(",","").replace("N",""))
                elif low.startswith("preview:"): previews.append(line.split(":",1)[1].strip())
                elif "|" in line and cat and title: previews.append(line)
            # OLD FORMAT fallback: Category | Title | Price | Desc + profile | backend
            if not previews and len(lines)>=2 and "|" in lines[0]:
                parts=[x.strip() for x in lines[0].split("|")]
                if len(parts)>=3:
                    cat=parts[0]; title=parts[1]; price=int(parts[2].replace(",","").replace("N",""))
                    for extra in lines[1:]:
                        if extra.strip(): previews.append(extra.strip())
            if not cat or not title or not price or not previews: raise ValueError("missing")
            conn=db(); cur=conn.cursor()
            row=cur.execute("SELECT id FROM log_products WHERE category=? AND title=?",(cat,title)).fetchone()
            if row: pid=row[0]; cur.execute("UPDATE log_products SET price=?, description=? WHERE id=?",(price,f"{title} - {cat}",pid))
            else: cur.execute("INSERT INTO log_products (category,title,description,price) VALUES (?,?,?,?)",(cat,title,f"{title} - {cat}",price)); pid=cur.execute("SELECT id FROM log_products WHERE category=? AND title=? ORDER BY id DESC",(cat,title)).fetchone()[0]
            added=0
            for pv in previews:
                if "|" in pv: profile,backend=[x.strip() for x in pv.split("|",1)]
                else: profile=pv; backend=pv
                cur.execute("INSERT INTO log_stock (product_id,profile_link,backend_details,status) VALUES (?,?,?,'available')",(pid,profile,backend)); added+=1
            conn.commit(); cnt=conn.execute("SELECT COUNT(*) FROM log_stock WHERE product_id=? AND status='available'",(pid,)).fetchone()[0]; conn.close(); context.user_data["awaiting"]=None
            await msg.reply_text(f"✅ Log Added!\n\nCategory: {cat}\nTitle: {title}\nPrice: ₦{price:,}\nAdded: {added} stocks\nTotal left now: {cnt}\n\nPreview = before pay\nBackend = ONLY after pay ✅",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("View Logs 📦",callback_data="admin_view_logs")],[InlineKeyboardButton("Add Another 🪵",callback_data="admin_add_log_fast")],[InlineKeyboardButton("Home 🏠",callback_data="home")]]))
        except: await msg.reply_text("Format error. Send like:\nCategory: Facebook\nTitle: Facebook with page\nPrice: 100\nPreview: www.facebook.com/user | mail: a@gmail.com . Password: 1234@56 . 2fa.live: xxxx\nPreview: www.facebook.com/user2 | mail: b@gmail.com . Password: 1234@56 . 2fa.live: yyyy",reply_markup=back_home())
        return
    context.user_data["awaiting"]=None; await msg.reply_text("Tap button below 👇",reply_markup=main_menu(user))
def main():
    Thread(target=run_web,daemon=True).start()
    if not BOT_TOKEN: print("ERROR: BOT_TOKEN missing!"); return
    app=Application.builder().token(BOT_TOKEN).concurrent_updates(True).build()
    app.add_handler(CommandHandler("start",start)); app.add_handler(CallbackQueryHandler(on_callback)); app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,on_message)); app.add_error_handler(error_handler)
    print("Bot starting..."); Thread(target=notification_worker,args=(app.bot,),daemon=True).start(); app.run_polling(drop_pending_updates=True,poll_interval=1.0,timeout=10)
if __name__=="__main__": main()
