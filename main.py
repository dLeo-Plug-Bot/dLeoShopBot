import os
import sqlite3
import logging
import requests
import uuid
import time
import math
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from flask import Flask
from threading import Thread

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
app_web = Flask(__name__)

@app_web.route('/')
def home():
    return "Bot is running"

def run_web():
    port = int(os.getenv("PORT", "10000"))
    app_web.run(host="0.0.0.0", port=port)

def get_env(*names):
    for n in names:
        v = os.getenv(n, "").strip()
        if v:
            return v
    return ""

BOT_TOKEN = get_env("BOT_TOKEN", "TELEGRAM_BOT_TOKEN")
PAYSTACK_SECRET = get_env("PAYSTACK_SECRET_KEY", "PAYSTACK_SECRET")
SUPER_ADMIN = get_env("SUPER_ADMIN_USERNAME", "SUPER_ADMIN")
SUPER_ADMIN = SUPER_ADMIN.replace("@", "").lower().strip()
if not SUPER_ADMIN:
    SUPER_ADMIN = "hardesoy3"
DB = "shop.db"
NUMBERS_API_URL = get_env("NUMBERS_API_URL", "SUJAN_NUMBERS_API_URL")
NUMBERS_API_KEY = get_env("NUMBERS_API_KEY", "SUJAN_NUMBERS_API_KEY")
BOOST_API_URL = get_env("BOOST_API_URL", "SUJAN_BOOST_API_URL")
BOOST_API_KEY = get_env("BOOST_API_KEY", "SUJAN_BOOST_API_KEY")
LOGS_SOURCE_URL = get_env("SUJAN_LOGS_API_URL", "LOGS_SOURCE_URL", "SUJAN_LOGS_URL")
SUJAN_LOGS_API_KEY = get_env("SUJAN_LOGS_API_KEY", "LOGS_API_KEY")
BOT_USERNAME = get_env("BOT_USERNAME") or "TheLeoPlug"

def env_float_multi(names, default):
    for n in names:
        v = os.getenv(n, "").strip()
        if v:
            try:
                return float(v)
            except:
                pass
    return default

DEFAULT_RATES = {}
DEFAULT_RATES["NUMBER_RATE"] = env_float_multi(["NUMBER_RATE", "NUMBERS_RATE"], 1.5)
DEFAULT_RATES["NUMBER_PROFIT"] = env_float_multi(["NUMBER_PROFIT", "NUMBERS_PROFIT"], 200)
DEFAULT_RATES["BOOST_RATE"] = env_float_multi(["BOOST_RATE"], 1.5)
DEFAULT_RATES["BOOST_PROFIT"] = env_float_multi(["BOOST_PROFIT"], 300)
DEFAULT_RATES["LOGS_PROFIT"] = env_float_multi(["LOGS_PROFIT", "SUJAN_LOGS_PROFIT", "SUJAN_PROFIT"], 500)

TOP_BOOST_PLATFORMS = ["TikTok", "Instagram", "Facebook", "X"]
TOP_COUNTRIES = ["USA", "UK", "Canada", "Germany", "Australia"]
TOP_SIM_PLATFORMS = ["WhatsApp", "Telegram", "Signal", "Facebook", "TikTok", "Instagram"]

def db():
    conn = sqlite3.connect(DB, check_same_thread=False)
    conn.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 0, spent INTEGER DEFAULT 0, ref_by INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS admins (username TEXT PRIMARY KEY, added_by TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT, title TEXT, price INTEGER, details TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS payments (ref TEXT PRIMARY KEY, user_id INTEGER, amount INTEGER, status TEXT DEFAULT 'pending')")
    conn.execute("CREATE TABLE IF NOT EXISTS transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER, type TEXT, note TEXT, created_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS number_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, number_title TEXT, phone TEXT, price INTEGER, status TEXT DEFAULT 'active', expires_at INTEGER, external_id TEXT, created_at TEXT, notified_code INTEGER DEFAULT 0, notified_expired INTEGER DEFAULT 0)")
    conn.execute("CREATE TABLE IF NOT EXISTS boost_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, link TEXT, price INTEGER, qty INTEGER DEFAULT 1000, status TEXT DEFAULT 'processing', external_id TEXT, created_at TEXT, notified INTEGER DEFAULT 0)")
    conn.execute("CREATE TABLE IF NOT EXISTS log_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, price INTEGER, details TEXT, created_at TEXT)")
    conn.commit()
    return conn

def get_setting(key):
    conn = db()
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    conn.close()
    if row:
        try:
            return float(row[0])
        except:
            pass
    return DEFAULT_RATES.get(key, 0)
def set_setting(key, val):
    conn = db()
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(val)))
    conn.commit()
    conn.close()
def calc_number_price(p):
    return int(math.ceil(float(p) * get_setting("NUMBER_RATE") + get_setting("NUMBER_PROFIT")))
def calc_boost_price_for_qty(rate_per_1000, qty):
    base = float(rate_per_1000) * float(qty) / 1000.0
    return int(math.ceil(base * get_setting("BOOST_RATE") + get_setting("BOOST_PROFIT")))
def calc_boost_price(p):
    return int(math.ceil(float(p) * get_setting("BOOST_RATE") + get_setting("BOOST_PROFIT")))
def calc_log_price(p):
    return int(math.ceil(float(p) + get_setting("LOGS_PROFIT")))
def is_super_admin(u):
    return bool(u) and u.lower() == SUPER_ADMIN
def is_admin(u):
    if not u:
        return False
    if is_super_admin(u):
        return True
    conn = db()
    row = conn.execute("SELECT 1 FROM admins WHERE username=?", (u.lower(),)).fetchone()
    conn.close()
    return bool(row)
def get_user(uid, ref_by=None):
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM users WHERE user_id=?", (uid,))
    if not cur.fetchone():
        cur.execute("INSERT INTO users (user_id, ref_by) VALUES (?, ?)", (uid, ref_by))
        conn.commit()
        if ref_by and ref_by != uid:
            cur.execute("UPDATE users SET balance = balance + 50 WHERE user_id=?", (ref_by,))
            conn.commit()
            add_tx(ref_by, 50, "funding", "Referral bonus - N50")
    conn.close()
def get_balance(uid):
    conn = db()
    row = conn.execute("SELECT balance, spent FROM users WHERE user_id=?", (uid,)).fetchone()
    conn.close()
    if row:
        return (row[0], row[1])
    return (0, 0)
def add_tx(uid, amt, typ, note):
    conn = db()
    conn.execute("INSERT INTO transactions (user_id, amount, type, note, created_at) VALUES (?, ?, ?, ?, ?)", (uid, amt, typ, note, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()
def now_ts():
    return int(time.time())
def norm(s):
    return str(s).lower().strip()
def order_top(items, top_list, get_name):
    top = []
    rest = []
    used = set()
    for t in top_list:
        for it in items:
            if norm(get_name(it)) == norm(t) or norm(t) in norm(get_name(it)):
                if id(it) not in used:
                    top.append(it)
                    used.add(id(it))
                    break
    for it in items:
        if id(it) not in used:
            rest.append(it)
    return top + rest

# SUJAN - TRY ALL BASES TO KILL 406
def sujan_headers():
    h = {}
    h["Accept"] = "application/json"
    h["Content-Type"] = "application/json"
    if SUJAN_LOGS_API_KEY:
        h["Authorization"] = "Bearer " + SUJAN_LOGS_API_KEY
    return h
def sujan_bases():
    bases = []
    bases.append("https://api.sujanlogsmarketplace.com/v1")
    bases.append("https://api.sujanlogsmarketplace.com/api/v1")
    bases.append("https://sujanlogsmarketplace.com/api/v1")
    if LOGS_SOURCE_URL:
        b = LOGS_SOURCE_URL.rstrip("/")
        if "dashboard" in b:
            b = "https://api.sujanlogsmarketplace.com/v1"
        if b.endswith("/api"):
            b = b + "/v1"
        if b not in bases:
            bases.append(b)
    return bases
def sujan_get(path):
    for base in sujan_bases():
        try:
            url = base + path
            r = requests.get(url, headers=sujan_headers(), timeout=12)
            logger.info("SUJAN TRY " + url + " -> " + str(r.status_code))
            if r.status_code == 200:
                return r
        except Exception as e:
            logger.error("SUJAN TRY FAIL " + str(e))
    return None
def sujan_price_to_naira(x):
    if x is None:
        return 0.0
    try:
        v = float(x)
    except:
        return 0.0
    if v >= 10000:
        return v / 100.0
    return v

def get_5sim_status():
    if not NUMBERS_API_URL or not NUMBERS_API_KEY:
        return "OFF - No Key"
    try:
        url = NUMBERS_API_URL.rstrip("/") + "/user/profile"
        r = requests.get(url, headers={"Authorization": "Bearer " + NUMBERS_API_KEY}, timeout=12)
        if r.status_code == 200:
            d = r.json()
            return "ONLINE - Balance: " + str(d.get("balance", d.get("Balance", "")))
        return "ONLINE - Code " + str(r.status_code)
    except Exception as e:
        return "OFF - " + str(e)[:60]
def get_globerboost_status():
    if not BOOST_API_URL or not BOOST_API_KEY:
        return "OFF - No Key"
    try:
        r = requests.post(BOOST_API_URL, data={"key": BOOST_API_KEY, "action": "balance"}, timeout=12)
        d = r.json()
        if "balance" in d:
            return "ONLINE - Balance: " + str(d["balance"])
        return "ONLINE"
    except Exception as e:
        return "OFF - " + str(e)[:60]
def get_sujan_status():
    if not LOGS_SOURCE_URL or not SUJAN_LOGS_API_KEY:
        return "OFF - No Key"
    r = sujan_get("/balance")
    if r is not None:
        try:
            d = r.json()
            bal = d.get("balance", "")
            if isinstance(d, dict) and "data" in d and isinstance(d["data"], dict):
                bal = d["data"].get("balance", bal)
            return "ONLINE - Balance: " + str(bal)
        except:
            return "ONLINE - 200 OK"
    # Try /products as fallback
    r2 = sujan_get("/products?page=1&per_page=1")
    if r2 is not None:
        return "ONLINE - 200 OK (/products)"
    return "Code 406 - Check key / URL - see Logs for SUJAN TRY"
def get_all_live_status():
    t = "LIVE STATUS\n\n"
    t += "5sim (Numbers): " + get_5sim_status() + "\n\n"
    t += "Globerboost (Boost): " + get_globerboost_status() + "\n\n"
    t += "Sujan (Logs): " + get_sujan_status() + "\n"
    return t

# 5SIM
def sim_base():
    return NUMBERS_API_URL.rstrip("/")
def sim_headers():
    return {"Authorization": "Bearer " + NUMBERS_API_KEY, "Accept": "application/json"}
def get_5sim_number_live_status(ext_id):
    if not ext_id or ext_id.startswith("manual_"):
        return "ACTIVE"
    try:
        url = sim_base() + "/user/check/" + str(ext_id)
        r = requests.get(url, headers=sim_headers(), timeout=10)
        d = r.json()
        return str(d.get("status", "ACTIVE")).upper()
    except:
        return "ACTIVE"
def get_5sim_sms_code(ext_id):
    if not ext_id or ext_id.startswith("manual_"):
        return ""
    try:
        url = sim_base() + "/user/sms/" + str(ext_id)
        r = requests.get(url, headers=sim_headers(), timeout=10)
        d = r.json()
        if isinstance(d, list) and len(d) > 0:
            first = d[0]
            if isinstance(first, dict):
                return str(first.get("code", first.get("text", "")))
            return str(first)
        if isinstance(d, dict) and d.get("sms"):
            return str(d["sms"])
        if isinstance(d, dict) and d.get("code"):
            return str(d["code"])
    except:
        pass
    return ""
def cancel_5sim_number_strict(ext_id):
    if not ext_id or ext_id.startswith("manual_"):
        return True, "manual"
    code = get_5sim_sms_code(ext_id)
    live = get_5sim_number_live_status(ext_id)
    if live in ("SMS_RECEIVED", "RECEIVED", "BANNED"):
        return False, "Code already received - cannot cancel"
    if code:
        return False, "Code already received - cannot cancel"
    try:
        url = sim_base() + "/user/cancel/" + str(ext_id)
        r = requests.get(url, headers=sim_headers(), timeout=10)
        if r.status_code == 200:
            return True, "cancelled on 5sim"
        return False, "Provider no cancel am"
    except Exception as e:
        return False, "Provider error - " + str(e)[:60]
def sync_number_live(user_id):
    conn = db()
    rows = conn.execute("SELECT id, price, external_id FROM number_orders WHERE user_id=? AND status='active'", (user_id,)).fetchall()
    changed = False
    for oid, price, ext_id in rows:
        live = get_5sim_number_live_status(ext_id)
        if live in ("EXPIRED", "CANCELED", "CANCELLED", "TIMEOUT"):
            conn.execute("UPDATE number_orders SET status='expired' WHERE id=?", (oid,))
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price, user_id))
            conn.commit()
            add_tx(user_id, price, "refund", "Refund - Number expired on 5sim (live sync)")
            changed = True
    conn.close()
    return changed

def get_boost_live_status(ext_id):
    if not ext_id or ext_id.startswith("manual_"):
        return "In Progress"
    try:
        r = requests.post(BOOST_API_URL, data={"key": BOOST_API_KEY, "action": "status", "order": ext_id}, timeout=10)
        d = r.json()
        return str(d.get("status", "In Progress"))
    except:
        return "In Progress"
def cancel_boost_strict(ext_id):
    live = get_boost_live_status(ext_id)
    if live.lower() in ("completed", "complete", "done"):
        return False, "Boost already completed - cannot cancel"
    try:
        r = requests.post(BOOST_API_URL, data={"key": BOOST_API_KEY, "action": "cancel", "order": ext_id}, timeout=10)
        d = r.json()
        if d.get("cancel") or d.get("status") == "cancelled":
            return True, "cancelled on provider"
        return False, "Provider say this boost cannot be cancelled"
    except Exception as e:
        return False, "Provider error - " + str(e)[:60]
def sync_boost_live(user_id):
    conn = db()
    rows = conn.execute("SELECT id, status, external_id FROM boost_orders WHERE user_id=? AND status='processing'", (user_id,)).fetchall()
    for oid, old, ext_id in rows:
        live = get_boost_live_status(ext_id)
        if live and live.lower() != old.lower():
            conn.execute("UPDATE boost_orders SET status=? WHERE id=?", (live, oid))
            conn.commit()
    conn.close()

def fetch_5sim_countries():
    urls = []
    urls.append(sim_base() + "/guest/countries")
    urls.append("https://5sim.net/v1/guest/countries")
    for url in urls:
        try:
            r = requests.get(url, headers=sim_headers(), timeout=12)
            d = r.json()
            out = []
            if isinstance(d, dict):
                for k, v in d.items():
                    if isinstance(v, dict):
                        out.append((str(v.get("code", k)), str(v.get("name", v.get("title", k)))))
                    elif isinstance(v, str):
                        out.append((str(k), v))
                if out:
                    return out
            if isinstance(d, list) and d:
                for x in d:
                    if isinstance(x, dict):
                        out.append((str(x.get("code", x.get("id"))), str(x.get("name", x.get("title")))))
                if out:
                    return out
        except Exception as e:
            logger.error(str(e))
    fb = []
    fb.append(("0", "USA"))
    fb.append(("1", "UK"))
    fb.append(("2", "Nigeria"))
    fb.append(("3", "Canada"))
    fb.append(("4", "Germany"))
    fb.append(("5", "Australia"))
    return fb
def fetch_5sim_products(country_code):
    urls = []
    urls.append(sim_base() + "/guest/products/" + str(country_code))
    urls.append("https://5sim.net/v1/guest/products")
    for url in urls:
        try:
            r = requests.get(url, headers=sim_headers(), timeout=12)
            d = r.json()
            out = []
            if isinstance(d, dict):
                for k, v in d.items():
                    if isinstance(v, dict):
                        out.append((str(k), str(v.get("name", k)), float(v.get("price", v.get("cost", 500)))))
                    elif isinstance(v, str):
                        out.append((str(k), v, 500.0))
                if out:
                    return out
            if isinstance(d, list) and d:
                for x in d:
                    if isinstance(x, dict):
                        out.append((str(x.get("code", x.get("id"))), str(x.get("name", x.get("title"))), float(x.get("price", 500))))
                if out:
                    return out
        except Exception as e:
            logger.error(str(e))
    fb = []
    fb.append(("whatsapp", "WhatsApp", 500))
    fb.append(("telegram", "Telegram", 400))
    fb.append(("signal", "Signal", 400))
    fb.append(("facebook", "Facebook", 450))
    fb.append(("tiktok", "TikTok", 500))
    fb.append(("instagram", "Instagram", 450))
    return fb
def buy_5sim_number(country_code, product):
    try:
        url = sim_base() + "/user/buy/activation/" + str(country_code) + "/any/" + str(product)
        r = requests.get(url, headers=sim_headers(), timeout=15)
        d = r.json()
        phone = d.get("phone") or d.get("number")
        if phone:
            return True, phone, str(d.get("id") or d.get("order_id")), int(d.get("expires", 15)), ""
    except Exception as e:
        logger.error(str(e))
        return False, None, None, 0, str(e)
    return False, None, None, 0, "Out of stock on 5sim"

# GLOBERBOOST - WITH MIN / MAX / REAL ORDER
def fetch_globerboost_services():
    try:
        r = requests.post(BOOST_API_URL, data={"key": BOOST_API_KEY, "action": "services"}, timeout=15)
        d = r.json()
        out = []
        if isinstance(d, list) and d:
            for x in d:
                sid = str(x.get("service", x.get("id")))
                name = str(x.get("name", x.get("title")))
                rate = float(x.get("rate", x.get("price", x.get("cost", 1000))))
                min_q = 10
                max_q = 10000
                try:
                    min_q = int(x.get("min", x.get("min_quantity", 10)))
                except:
                    pass
                try:
                    max_q = int(x.get("max", x.get("max_quantity", 10000)))
                except:
                    pass
                out.append((sid, name, rate, min_q, max_q))
            return out
        if isinstance(d, dict) and d.get("services"):
            for x in d["services"]:
                out.append((str(x.get("service")), str(x.get("name")), float(x.get("rate", 1000)), int(x.get("min", 10)), int(x.get("max", 10000))))
            return out
    except Exception as e:
        logger.error(str(e))
    return []
def buy_globerboost_real(service_id, link, qty):
    try:
        r = requests.post(BOOST_API_URL, data={"key": BOOST_API_KEY, "action": "add", "service": service_id, "link": link, "quantity": qty}, timeout=15)
        d = r.json()
        logger.info("GLOBERBOOST ADD: " + str(d))
        if d.get("order"):
            return True, str(d["order"]), ""
        err = str(d.get("error", d))
        return False, None, err
    except Exception as e:
        return False, None, str(e)

# SUJAN - SINGLE ORDER
def fetch_sujan_products():
    if not LOGS_SOURCE_URL:
        return []
    r = sujan_get("/products?page=1&per_page=100")
    if r is None:
        return []
    try:
        d = r.json()
        items = d
        if isinstance(d, dict):
            if "data" in d:
                items = d["data"]
                if isinstance(items, dict) and "products" in items:
                    items = items["products"]
            elif "products" in d:
                items = d["products"]
        out = []
        if isinstance(items, list):
            for x in items:
                if not isinstance(x, dict):
                    continue
                pid = str(x.get("id", x.get("product_id", "")))
                name = str(x.get("name", x.get("title", x.get("product_name", ""))))
                platform = str(x.get("platform", x.get("platform_name", "Other")))
                category = str(x.get("category", x.get("subcategory", x.get("type", platform))))
                desc = str(x.get("description", x.get("details", "")))
                raw = x.get("price_minor", x.get("price", x.get("unit_price", x.get("reseller_price", 0))))
                prov_price = sujan_price_to_naira(raw)
                stock = x.get("stock", x.get("available_stock", 0))
                if isinstance(stock, dict):
                    stock = stock.get("available", 0)
                try:
                    stock = int(stock or 0)
                except:
                    stock = 0
                out.append({"id": pid, "name": name, "platform": platform, "category": category, "desc": desc, "price": prov_price, "stock": stock})
        return out
    except Exception as e:
        logger.error(str(e))
        return []
def fetch_sujan_stock(product_id):
    r = sujan_get("/products/" + str(product_id) + "/stock")
    if r is None:
        return []
    try:
        d = r.json()
        data = d
        if isinstance(d, dict) and "data" in d:
            data = d["data"]
        options = []
        if isinstance(data, dict):
            options = data.get("options", data.get("accounts", data.get("stock", [])))
        elif isinstance(data, list):
            options = data
        out = []
        for o in options:
            if isinstance(o, dict):
                oid = str(o.get("id", o.get("inventory_item_id", o.get("account_id", ""))))
                pub = o.get("public_data", o.get("preview", o))
                if isinstance(pub, dict):
                    preview = ""
                    if pub.get("location"):
                        preview += str(pub.get("location")) + " | "
                    if pub.get("year"):
                        preview += "Year: " + str(pub.get("year")) + " | "
                    if pub.get("profile_url"):
                        preview += str(pub.get("profile_url"))
                    if not preview:
                        preview = str(pub)[:80]
                else:
                    preview = str(pub)[:100]
                out.append((oid, preview))
        return out
    except:
        return []
def buy_sujan_single_order(product_id, inventory_item_id):
    try:
        payload = {}
        try:
            payload["product_id"] = int(product_id)
        except:
            payload["product_id"] = product_id
        if inventory_item_id:
            try:
                payload["inventory_item_ids"] = [int(inventory_item_id)]
            except:
                payload["inventory_item_ids"] = [inventory_item_id]
        else:
            payload["quantity"] = 1
        success_base = None
        resp = None
        for base in sujan_bases():
            try:
                url = base + "/orders"
                r = requests.post(url, headers=sujan_headers(), json=payload, timeout=20)
                logger.info("SUJAN ORDER TRY " + url + " -> " + str(r.status_code) + " " + str(r.text)[:300])
                if r.status_code in (200, 201):
                    resp = r
                    success_base = base
                    break
                resp = r
            except Exception as e:
                logger.error(str(e))
        if resp is None:
            return False, None, "", "No response from Sujan"
        d = resp.json()
        if resp.status_code not in (200, 201):
            return False, None, "", str(d.get("message", d.get("error", "Order failed")))
        data = d
        if isinstance(d, dict) and "data" in d:
            data = d["data"]
        order_id = ""
        if isinstance(data, dict):
            order_id = str(data.get("id", data.get("order_id", "")))
        if not order_id:
            return False, None, "", "No order id from Sujan"
        try:
            r2 = requests.get(success_base + "/orders/" + str(order_id), headers=sujan_headers(), timeout=15)
            d2 = r2.json()
            dd = d2
            if isinstance(d2, dict) and "data" in d2:
                dd = d2["data"]
            cred = ""
            if isinstance(dd, dict):
                items = dd.get("items", dd.get("credentials", []))
                if isinstance(items, list) and len(items) > 0:
                    first = items[0]
                    if isinstance(first, dict):
                        cred = str(first.get("credential", first.get("credentials", first.get("login", ""))))
                        if not cred:
                            cred = str(first)
                if not cred and dd.get("credential"):
                    cred = str(dd.get("credential"))
                if not cred:
                    cred = "Check Orders - Order ID: " + str(order_id)
            else:
                cred = str(dd)[:500]
            return True, order_id, cred, ""
        except:
            return True, order_id, "Order placed. Order ID: " + str(order_id), ""
    except Exception as e:
        return False, None, "", str(e)[:100]

def main_menu(user):
    kb = []
    kb.append([InlineKeyboardButton("BUY LOGS 🪵", callback_data="cat_logs")])
    kb.append([InlineKeyboardButton("BUY NUMBERS 📞", callback_data="buy_numbers")])
    kb.append([InlineKeyboardButton("BOOST ACCOUNT 🚀", callback_data="boost")])
    kb.append([InlineKeyboardButton("Wallet 💰", callback_data="wallet"), InlineKeyboardButton("Profile 👤", callback_data="profile")])
    kb.append([InlineKeyboardButton("Referral 🎁", callback_data="referral"), InlineKeyboardButton("Help 🛠️", callback_data="help")])
    if getattr(user, "username", None) and is_admin(user.username):
        kb.append([InlineKeyboardButton("Admin Panel", callback_data="admin")])
    kb.append([InlineKeyboardButton("Home", callback_data="home")])
    return InlineKeyboardMarkup(kb)
def back_home():
    kb = []
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    kb.append([InlineKeyboardButton("Home", callback_data="home")])
    return InlineKeyboardMarkup(kb)
def create_payment(uid, amt):
    ref = "dleo_" + str(uid) + "_" + uuid.uuid4().hex[:8]
    try:
        r = requests.post("https://api.paystack.co/transaction/initialize", headers={"Authorization": "Bearer " + PAYSTACK_SECRET, "Content-Type": "application/json"}, json={"email": "user" + str(uid) + "@dleoplug.com", "amount": int(amt) * 100, "reference": ref, "callback_url": "https://t.me/" + BOT_USERNAME}, timeout=15)
        d = r.json()
        if d.get("status"):
            conn = db()
            conn.execute("INSERT INTO payments (ref, user_id, amount) VALUES (?, ?, ?)", (ref, uid, int(amt)))
            conn.commit()
            conn.close()
            return ref, d["data"]["authorization_url"]
    except Exception as e:
        logger.error(str(e))
    return None, None
def verify_payment(ref):
    try:
        r = requests.get("https://api.paystack.co/transaction/verify/" + ref, headers={"Authorization": "Bearer " + PAYSTACK_SECRET}, timeout=15)
        d = r.json()
        return bool(d.get("status") and d["data"]["status"] == "success")
    except:
        return False
async def check_expired(user_id):
    sync_number_live(user_id)
    conn = db()
    rows = conn.execute("SELECT id, price FROM number_orders WHERE user_id=? AND status='active' AND expires_at<?", (user_id, now_ts())).fetchall()
    for oid, price in rows:
        conn.execute("UPDATE number_orders SET status='expired' WHERE id=?", (oid,))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price, user_id))
        conn.commit()
        add_tx(user_id, price, "refund", "Refund - Number expired (time)")
    conn.close()
    return len(rows) > 0

# NOTIFICATION WORKER - BACKGROUND, EVERY 5 MINS
def notification_worker(bot):
    import asyncio
    while True:
        try:
            time.sleep(300)
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            # Check Boost
            conn = db()
            brows = conn.execute("SELECT id, user_id, title, link, qty, status, external_id, notified FROM boost_orders WHERE status='processing'").fetchall()
            conn.close()
            for oid, uid, title, link, qty, old_status, ext_id, notified in brows:
                live = get_boost_live_status(ext_id)
                if live and live.lower() != old_status.lower():
                    conn2 = db()
                    conn2.execute("UPDATE boost_orders SET status=? WHERE id=?", (live, oid))
                    conn2.commit()
                    conn2.close()
                    msg = ""
                    if live.lower() in ("completed", "complete", "done"):
                        msg = "Boost Completed ✅\n\nService: " + title + "\nQty: " + str(qty) + "\nLink: " + link + "\n\nYour order don deliver finish."
                    elif "partial" in live.lower():
                        msg = "Boost Partially Delivered ⚠️\n\nService: " + title + "\nQty: " + str(qty) + "\nLink: " + link + "\n\nE deliver part of am. Check My Boost Orders for details."
                    elif "cancel" in live.lower():
                        msg = "Boost Cancelled ❌\n\nService: " + title + "\n\nRefund go show for your wallet."
                    if msg:
                        try:
                            loop.run_until_complete(bot.send_message(chat_id=uid, text=msg))
                        except Exception as e:
                            logger.error("Notify boost fail " + str(e))
            # Check Numbers - code / expired
            conn = db()
            nrows = conn.execute("SELECT id, user_id, number_title, phone, price, status, external_id, notified_code, notified_expired FROM number_orders WHERE status='active'").fetchall()
            conn.close()
            for oid, uid, title, phone, price, status, ext_id, ncode, nexp in nrows:
                live = get_5sim_number_live_status(ext_id)
                code = get_5sim_sms_code(ext_id)
                if (live in ("SMS_RECEIVED", "RECEIVED") or code) and not ncode:
                    conn2 = db()
                    conn2.execute("UPDATE number_orders SET notified_code=1 WHERE id=?", (oid,))
                    conn2.commit()
                    conn2.close()
                    msg = "Your Code Don Come! ✅\n\nService: " + title + "\nNumber: " + phone + "\nCode: " + code
                    try:
                        loop.run_until_complete(bot.send_message(chat_id=uid, text=msg))
                    except Exception as e:
                        logger.error(str(e))
                if live in ("EXPIRED", "CANCELED", "CANCELLED", "TIMEOUT") and not nexp:
                    sync_number_live(uid)
                    msg = "Number Expired ⏰\n\nService: " + title + "\nNumber: " + phone + "\n\nN" + format(price, ",") + " don refund to your wallet."
                    try:
                        loop.run_until_complete(bot.send_message(chat_id=uid, text=msg))
                    except Exception as e:
                        logger.error(str(e))
            loop.close()
        except Exception as e:
            logger.error("Notification worker error " + str(e))
            time.sleep(60)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    context.user_data["awaiting"] = None
    ref_by = None
    if context.args:
        try:
            ref_by = int(context.args[0].replace("ref_", ""))
        except:
            pass
    get_user(user.id, ref_by)
    await check_expired(user.id)
    sync_boost_live(user.id)
    bal, spent = get_balance(user.id)
    text = "Welcome to DLEO PLUG!\n\n"
    text += "Your ID: #" + str(user.id) + "\n"
    text += "Balance: N" + format(bal, ",") + "\n"
    text += "Total Spent: N" + format(spent, ",") + "\n\n"
    text += "Choose what you want to buy:"
    if update.message:
        await update.message.reply_text(text, reply_markup=main_menu(user), disable_web_page_preview=True)
    else:
        q = update.callback_query
        try:
            await q.edit_message_text(text, reply_markup=main_menu(user), disable_web_page_preview=True)
        except:
            await q.message.reply_text(text, reply_markup=main_menu(user), disable_web_page_preview=True)
async def show_wallet(update, context):
    q = update.callback_query
    await q.answer()
    bal, spent = get_balance(q.from_user.id)
    kb = []
    kb.append([InlineKeyboardButton("Add Funds", callback_data="add_funds")])
    kb.append([InlineKeyboardButton("History", callback_data="history")])
    kb.append([InlineKeyboardButton("My Numbers", callback_data="my_numbers")])
    kb.append([InlineKeyboardButton("My Boost Orders", callback_data="my_boosts")])
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    text = "Wallet\n\nBalance: N" + format(bal, ",") + "\nTotal Spent: N" + format(spent, ",")
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_history(update, context):
    q = update.callback_query
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT amount, type, note, created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 20", (q.from_user.id,)).fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text("No history yet.", reply_markup=back_home())
        return
    lines = []
    for amt, typ, note, dt in rows:
        sign = "+"
        if amt < 0:
            sign = ""
        lines.append(sign + "N" + format(amt, ",") + " - " + note + " (" + dt + ")")
    await q.edit_message_text("Funding History\n\n" + "\n".join(lines), reply_markup=back_home())
async def show_profile(update, context):
    q = update.callback_query
    await q.answer()
    bal, spent = get_balance(q.from_user.id)
    text = "Profile\n\nID: #" + str(q.from_user.id) + "\nUsername: @" + str(q.from_user.username or "N/A") + "\nBalance: N" + format(bal, ",") + "\nTotal Spent: N" + format(spent, ",")
    await q.edit_message_text(text, reply_markup=back_home())
async def show_referral(update, context):
    q = update.callback_query
    await q.answer()
    bot_user = (await context.bot.get_me()).username
    link = "https://t.me/" + bot_user + "?start=ref_" + str(q.from_user.id)
    await q.edit_message_text("Referral\n\nShare your link and earn N50 for every person wey join:\n\n" + link, reply_markup=back_home())
async def show_help(update, context):
    q = update.callback_query
    await q.answer()
    await q.edit_message_text("Help\n\n1. Tap Add Funds\n2. Choose LOGS, NUMBERS, BOOST\n3. Pick item, confirm, e go deliver instantly", reply_markup=back_home())
async def show_live_status(update, context):
    q = update.callback_query
    await q.answer()
    text = get_all_live_status()
    kb = []
    kb.append([InlineKeyboardButton("Refresh Status", callback_data="live_status")])
    kb.append([InlineKeyboardButton("Back", callback_data="admin")])
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))

# LOGS - SINGLE ONLY
async def show_category(update, context):
    q = update.callback_query
    await q.answer()
    products = fetch_sujan_products()
    context.user_data["sujan_products"] = products
    plats = []
    for p in products:
        if p["platform"] not in plats:
            plats.append(p["platform"])
    conn = db()
    manual = conn.execute("SELECT id, title, price, details FROM products WHERE category='logs' ORDER BY id DESC").fetchall()
    conn.close()
    context.user_data["manual_logs"] = manual
    if manual and "Manual Logs" not in plats:
        plats.append("Manual Logs")
    if not plats:
        await q.edit_message_text("BUY LOGS 🪵\n\nNo logs from Sujan now. Check Live Status for Sujan error. Admin go add logs soon.", reply_markup=back_home())
        return
    context.user_data["sujan_platforms"] = plats
    await show_logs_platforms_page(update, context, 0, "")
async def show_logs_platforms_page(update, context, page, query):
    q = update.callback_query
    plats = context.user_data.get("sujan_platforms", [])
    if query:
        filtered = []
        for p in plats:
            if norm(query) in norm(p):
                filtered.append(p)
    else:
        filtered = plats
    per = 8
    start = page * per
    chunk = filtered[start:start + per]
    kb = []
    for p in chunk:
        kb.append([InlineKeyboardButton(p, callback_data="log_plat_" + p)])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("Prev", callback_data="log_plat_page_" + str(page - 1)))
    if start + per < len(filtered):
        nav.append(InlineKeyboardButton("Next", callback_data="log_plat_page_" + str(page + 1)))
    if nav:
        kb.append(nav)
    kb.append([InlineKeyboardButton("Search Logs 🔍", callback_data="search_logs")])
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    text = "BUY LOGS 🪵\n\nWhich platform you want? (Single order only)"
    if query:
        text = "BUY LOGS 🪵\n\nSearch: " + query
    try:
        await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except:
        await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_logs_types(update, context, platform):
    q = update.callback_query
    context.user_data["log_platform"] = platform
    if platform == "Manual Logs":
        manual = context.user_data.get("manual_logs", [])
        kb = []
        for i, t, p, d in manual:
            kb.append([InlineKeyboardButton(t + " - N" + format(p, ","), callback_data="buyprod_" + str(i))])
        kb.append([InlineKeyboardButton("Back", callback_data="cat_logs")])
        await q.edit_message_text("BUY LOGS 🪵\n\nManual Logs:", reply_markup=InlineKeyboardMarkup(kb))
        return
    products = context.user_data.get("sujan_products", [])
    cats = []
    for p in products:
        if p["platform"] == platform and p["category"] not in cats:
            cats.append(p["category"])
    kb = []
    for c in cats:
        kb.append([InlineKeyboardButton(c, callback_data="log_cat_" + c)])
    kb.append([InlineKeyboardButton("Search Logs 🔍", callback_data="search_logs")])
    kb.append([InlineKeyboardButton("Back", callback_data="cat_logs")])
    await q.edit_message_text("BUY LOGS 🪵\n\nPlatform: " + platform + "\n\nChoose Type:", reply_markup=InlineKeyboardMarkup(kb))
async def show_logs_products(update, context, category):
    q = update.callback_query
    context.user_data["log_category"] = category
    platform = context.user_data.get("log_platform", "")
    products = context.user_data.get("sujan_products", [])
    filtered = []
    for p in products:
        if p["platform"] == platform and p["category"] == category:
            filtered.append(p)
    kb = []
    for p in filtered[:10]:
        sell = calc_log_price(p["price"])
        stock_txt = str(p["stock"]) + " in stock" if p["stock"] else "In Stock"
        kb.append([InlineKeyboardButton(p["name"][:40] + " - N" + format(sell, ",") + " (" + stock_txt + ")", callback_data="log_prod_" + str(p["id"]))])
    kb.append([InlineKeyboardButton("Search Logs 🔍", callback_data="search_logs")])
    kb.append([InlineKeyboardButton("Back", callback_data="cat_logs")])
    text = "BUY LOGS 🪵\n\nPlatform: " + platform + "\nType: " + category + "\n\nChoose Product (Single order only):"
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_logs_stock(update, context, product_id):
    q = update.callback_query
    products = context.user_data.get("sujan_products", [])
    prod = None
    for p in products:
        if str(p["id"]) == str(product_id):
            prod = p
            break
    if not prod:
        await q.edit_message_text("Product not found.", reply_markup=back_home())
        return
    context.user_data["log_product_id"] = product_id
    context.user_data["log_product"] = prod
    sell = calc_log_price(prod["price"])
    stock_list = fetch_sujan_stock(product_id)
    kb = []
    if stock_list:
        for oid, preview in stock_list[:8]:
            kb.append([InlineKeyboardButton("Account #" + oid + " - " + preview[:30], callback_data="log_buy_" + str(oid))])
        kb.append([InlineKeyboardButton("Buy 1 - Auto Pick (N" + format(sell, ",") + ")", callback_data="log_buy_auto")])
    else:
        kb.append([InlineKeyboardButton("Buy 1 - N" + format(sell, ",") + " (Auto)", callback_data="log_buy_auto")])
    kb.append([InlineKeyboardButton("Back", callback_data="cat_logs")])
    text = "BUY LOGS 🪵\n\nProduct: " + prod["name"] + "\nPrice: N" + format(sell, ",") + "\nDesc: " + prod["desc"][:200] + "\n\nPick 1 account only - Single order, no bulk:"
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def buy_sujan_single(update, context, inventory_id):
    q = update.callback_query
    await q.answer()
    prod = context.user_data.get("log_product")
    if not prod:
        await q.edit_message_text("Product not found.", reply_markup=back_home())
        return
    sell = calc_log_price(prod["price"])
    bal, _ = get_balance(q.from_user.id)
    if bal < sell:
        kb = []
        kb.append([InlineKeyboardButton("Add Funds", callback_data="add_funds")])
        kb.append([InlineKeyboardButton("Back", callback_data="home")])
        await q.edit_message_text("You need N" + format(sell, ",") + " for " + prod["name"] + ".\nBalance: N" + format(bal, ","), reply_markup=InlineKeyboardMarkup(kb))
        return
    if inventory_id == "auto":
        success, order_id, cred, err = buy_sujan_single_order(prod["id"], None)
    else:
        success, order_id, cred, err = buy_sujan_single_order(prod["id"], inventory_id)
    if not success:
        await q.edit_message_text("Order failed on Sujan: " + err + "\n\nNo money deducted. Check Live Status for Sujan.", reply_markup=back_home())
        return
    conn = db()
    conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (sell, sell, q.from_user.id))
    conn.execute("INSERT INTO log_orders (user_id, title, price, details, created_at) VALUES (?, ?, ?, ?, ?)", (q.from_user.id, prod["name"], sell, cred, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()
    add_tx(q.from_user.id, -sell, "purchase", "Bought " + prod["name"] + " Order " + str(order_id))
    await q.edit_message_text("Purchase Successful! ✅\n\nItem: " + prod["name"] + "\nOrder: " + str(order_id) + "\nPrice: N" + format(sell, ",") + "\n\nCredentials:\n" + cred + "\n\nNote: Logs cannot be cancelled or refunded.", reply_markup=back_home())
async def buy_product_cb(update, context):
    q = update.callback_query
    await q.answer()
    pid = q.data.replace("buyprod_", "")
    conn = db()
    row = conn.execute("SELECT title, price, details FROM products WHERE id=?", (pid,)).fetchone()
    conn.close()
    if not row:
        await q.edit_message_text("Account not available, try again soon!", reply_markup=back_home())
        return
    title, price, details = row
    bal, _ = get_balance(q.from_user.id)
    if bal < price:
        kb = []
        kb.append([InlineKeyboardButton("Add Funds", callback_data="add_funds")])
        kb.append([InlineKeyboardButton("Back", callback_data="home")])
        await q.edit_message_text("You need N" + format(price, ",") + ".\nBalance: N" + format(bal, ","), reply_markup=InlineKeyboardMarkup(kb))
        return
    conn = db()
    conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price, price, q.from_user.id))
    conn.commit()
    conn.close()
    add_tx(q.from_user.id, -price, "purchase", "Bought " + title)
    await q.edit_message_text("Purchase Successful!\n\nItem: " + title + "\n\nDetails:\n" + details + "\n\nNote: Logs cannot be cancelled or refunded.", reply_markup=back_home())

# NUMBERS
async def show_buy_numbers(update, context):
    q = update.callback_query
    await q.answer()
    await check_expired(q.from_user.id)
    countries = fetch_5sim_countries()
    countries = order_top(countries, TOP_COUNTRIES, lambda x: x[1])
    context.user_data["sim_countries"] = countries
    await show_countries_page(update, context, 0, "")
async def show_countries_page(update, context, page, query):
    q = update.callback_query
    countries = context.user_data.get("sim_countries", [])
    if query:
        filtered = []
        for code, name in countries:
            if norm(query) in norm(name):
                filtered.append((code, name))
    else:
        filtered = countries
    per = 8
    start = page * per
    chunk = filtered[start:start + per]
    kb = []
    for code, name in chunk:
        kb.append([InlineKeyboardButton(name, callback_data="num_country_" + str(code))])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("Prev", callback_data="country_page_" + str(page - 1)))
    if start + per < len(filtered):
        nav.append(InlineKeyboardButton("Next", callback_data="country_page_" + str(page + 1)))
    if nav:
        kb.append(nav)
    kb.append([InlineKeyboardButton("Search Country 🔍", callback_data="search_country")])
    kb.append([InlineKeyboardButton("My Numbers", callback_data="my_numbers")])
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    text = "BUY NUMBERS 📞\n\nFrom 5sim - ALL countries (" + str(len(filtered)) + "):\n\nWhich country you want?"
    if query:
        text = "BUY NUMBERS 📞\n\nSearch: " + query
    try:
        await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except:
        await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_sim_platforms(update, context, country_code):
    q = update.callback_query
    prods = fetch_5sim_products(country_code)
    prods = order_top(prods, TOP_SIM_PLATFORMS, lambda x: x[1])
    context.user_data["sim_prods"] = prods
    context.user_data["sim_country"] = country_code
    await show_platforms_page(update, context, 0, "")
async def show_platforms_page(update, context, page, query):
    q = update.callback_query
    prods = context.user_data.get("sim_prods", [])
    country = context.user_data.get("sim_country", "0")
    countries = dict(context.user_data.get("sim_countries", []))
    cname = countries.get(country, country)
    if query:
        filtered = []
        for code, name, prov in prods:
            if norm(query) in norm(name):
                filtered.append((code, name, prov))
    else:
        filtered = prods
    per = 8
    start = page * per
    chunk = filtered[start:start + per]
    kb = []
    for code, name, prov in chunk:
        sell = calc_number_price(prov)
        kb.append([InlineKeyboardButton(name + " - N" + format(sell, ","), callback_data="num_prod_" + str(code))])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("Prev", callback_data="sim_prod_page_" + str(page - 1)))
    if start + per < len(filtered):
        nav.append(InlineKeyboardButton("Next", callback_data="sim_prod_page_" + str(page + 1)))
    if nav:
        kb.append(nav)
    kb.append([InlineKeyboardButton("Search Platform 🔍", callback_data="search_sim_platform")])
    kb.append([InlineKeyboardButton("Back", callback_data="buy_numbers")])
    text = "BUY NUMBERS 📞\n\nCountry: " + str(cname) + "\nFrom 5sim - ALL platforms (" + str(len(filtered)) + "):\n\nWhich platform you want?"
    if query:
        text = "BUY NUMBERS 📞\n\nCountry: " + str(cname) + "\nSearch: " + query
    try:
        await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except:
        await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def buy_sim_number(update, context):
    q = update.callback_query
    await q.answer()
    prod = q.data.replace("num_prod_", "")
    country = context.user_data.get("sim_country", "0")
    prods = context.user_data.get("sim_prods", [])
    name = prod
    prov = 500
    for c, n, p in prods:
        if c == prod:
            name = n
            prov = p
    sell = calc_number_price(prov)
    bal, _ = get_balance(q.from_user.id)
    if bal < sell:
        kb = []
        kb.append([InlineKeyboardButton("Add Funds", callback_data="add_funds")])
        kb.append([InlineKeyboardButton("Back", callback_data="buy_numbers")])
        await q.edit_message_text("You need N" + format(sell, ",") + " for " + name + ".\nBalance: N" + format(bal, ","), reply_markup=InlineKeyboardMarkup(kb))
        return
    success, phone, ext_id, exp, err = buy_5sim_number(country, prod)
    if not success:
        await q.edit_message_text("Order failed on 5sim: " + err + "\n\nNo money deducted. Try another country/platform.", reply_markup=back_home())
        return
    conn = db()
    conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (sell, sell, q.from_user.id))
    expires = now_ts() + (exp * 60)
    conn.execute("INSERT INTO number_orders (user_id, number_title, phone, price, status, expires_at, external_id, created_at) VALUES (?, ?, ?, ?, 'active', ?, ?, ?)", (q.from_user.id, name + " (" + str(country) + ")", phone, sell, expires, ext_id, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()
    add_tx(q.from_user.id, -sell, "purchase", "Bought " + name)
    kb = []
    kb.append([InlineKeyboardButton("Check Code / My Numbers", callback_data="my_numbers")])
    kb.append([InlineKeyboardButton("Home", callback_data="home")])
    await q.edit_message_text("Number Assigned!\n\nService: " + name + "\nNumber: " + phone + "\nPrice: N" + format(sell, ",") + "\nExpires in: " + str(exp) + " mins\n\nBot go DM you when code don come.", reply_markup=InlineKeyboardMarkup(kb))
async def show_my_numbers(update, context):
    q = update.callback_query
    await q.answer()
    await sync_number_live(q.from_user.id)
    await check_expired(q.from_user.id)
    conn = db()
    rows = conn.execute("SELECT id, number_title, phone, price, status, expires_at, external_id FROM number_orders WHERE user_id=? ORDER BY id DESC LIMIT 5", (q.from_user.id,)).fetchall()
    conn.close()
    if not rows:
        kb = []
        kb.append([InlineKeyboardButton("Order New Number", callback_data="buy_numbers")])
        kb.append([InlineKeyboardButton("Back", callback_data="home")])
        await q.edit_message_text("You no get any number yet.", reply_markup=InlineKeyboardMarkup(kb))
        return
    text = "My Numbers\n\n"
    kb = []
    for oid, title, phone, price, status, exp, ext_id in rows:
        mins = max(0, (exp - now_ts()) // 60)
        if status == "active":
            live = get_5sim_number_live_status(ext_id)
            code = get_5sim_sms_code(ext_id)
            if live in ("SMS_RECEIVED", "RECEIVED", "BANNED") or code:
                text += title + "\nNumber: " + phone + "\nStatus: Code Received - Cannot Cancel\nCode: " + code + "\n\n"
            else:
                text += title + "\nNumber: " + phone + "\nStatus: Active - " + str(mins) + " mins left - Waiting for code\n\n"
                kb.append([InlineKeyboardButton("Cancel " + phone, callback_data="cancel_one_" + str(oid))])
        elif status == "expired":
            text += title + "\n" + phone + "\nStatus: Expired on 5sim - N" + format(price, ",") + " refunded ✅\n\n"
        elif status == "cancelled":
            text += title + "\n" + phone + "\nStatus: Cancelled - N" + format(price, ",") + " refunded\n\n"
    kb.append([InlineKeyboardButton("Refresh - Check Code", callback_data="my_numbers")])
    kb.append([InlineKeyboardButton("Order New Number", callback_data="buy_numbers")])
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def cancel_number_cb(update, context):
    q = update.callback_query
    await q.answer()
    oid = None
    if q.data.startswith("cancel_one_"):
        oid = q.data.replace("cancel_one_", "")
    conn = db()
    row = None
    if oid:
        row = conn.execute("SELECT price, external_id, status FROM number_orders WHERE id=? AND user_id=?", (oid, q.from_user.id)).fetchone()
    else:
        r2 = conn.execute("SELECT id, price, external_id, status FROM number_orders WHERE user_id=? AND status='active' ORDER BY id DESC LIMIT 1", (q.from_user.id,)).fetchone()
        if r2:
            oid = r2[0]
            row = (r2[1], r2[2], r2[3])
    if not row or row[2] != "active":
        conn.close()
        await q.edit_message_text("No active number to cancel.", reply_markup=back_home())
        return
    price, ext_id, _ = row
    conn.close()
    ok, reason = cancel_5sim_number_strict(ext_id)
    if not ok:
        await q.edit_message_text("Cannot Cancel ❌\n\n" + reason + "\n\nNo refund - because provider no cancel am.", reply_markup=back_home())
        return
    conn = db()
    conn.execute("UPDATE number_orders SET status='cancelled' WHERE id=?", (oid,))
    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price, q.from_user.id))
    conn.commit()
    conn.close()
    add_tx(q.from_user.id, price, "refund", "Refund - Number cancelled on 5sim")
    bal, _ = get_balance(q.from_user.id)
    kb = []
    kb.append([InlineKeyboardButton("Order New Number", callback_data="buy_numbers")])
    kb.append([InlineKeyboardButton("Home", callback_data="home")])
    await q.edit_message_text("Cancelled on 5sim ✅\nN" + format(price, ",") + " refunded.\nNew Balance: N" + format(bal, ","), reply_markup=InlineKeyboardMarkup(kb))

# BOOST - WITH QUANTITY
def get_boost_platforms(services):
    plats = []
    for sid, name, rate, min_q, max_q in services:
        low = norm(name)
        found = ""
        if "tiktok" in low:
            found = "TikTok"
        elif "instagram" in low:
            found = "Instagram"
        elif "facebook" in low:
            found = "Facebook"
        elif "twitter" in low or low.startswith("x "):
            found = "X"
        elif "youtube" in low:
            found = "YouTube"
        elif "telegram" in low:
            found = "Telegram"
        else:
            found = "Other"
        if found not in plats:
            plats.append(found)
    return plats
async def show_boost(update, context):
    q = update.callback_query
    await q.answer()
    services = fetch_globerboost_services()
    if not services:
        await q.edit_message_text("Boost services no dey available now. Check Live Status for Globerboost.", reply_markup=back_home())
        return
    context.user_data["boost_services"] = services
    plats = get_boost_platforms(services)
    ordered = []
    for t in TOP_BOOST_PLATFORMS:
        if t in plats:
            ordered.append(t)
    for p in plats:
        if p not in ordered:
            ordered.append(p)
    context.user_data["boost_platforms"] = ordered
    await show_boost_platforms_page(update, context, 0, "")
async def show_boost_platforms_page(update, context, page, query):
    q = update.callback_query
    plats = context.user_data.get("boost_platforms", [])
    if query:
        filtered = []
        for p in plats:
            if norm(query) in norm(p):
                filtered.append(p)
    else:
        filtered = plats
    per = 8
    start = page * per
    chunk = filtered[start:start + per]
    kb = []
    for p in chunk:
        kb.append([InlineKeyboardButton(p, callback_data="boost_platform_" + p)])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("Prev", callback_data="boost_plat_page_" + str(page - 1)))
    if start + per < len(filtered):
        nav.append(InlineKeyboardButton("Next", callback_data="boost_plat_page_" + str(page + 1)))
    if nav:
        kb.append(nav)
    kb.append([InlineKeyboardButton("Search Platform 🔍", callback_data="search_boost_platform")])
    kb.append([InlineKeyboardButton("My Boost Orders", callback_data="my_boosts")])
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    text = "BOOST ACCOUNT 🚀\n\nWhich platform you want boost?"
    if query:
        text = "BOOST ACCOUNT 🚀\n\nSearch: " + query
    try:
        await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except:
        await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_boost_services_for_platform(update, context, platform):
    q = update.callback_query
    services = context.user_data.get("boost_services", [])
    context.user_data["boost_current_platform"] = platform
    filtered = []
    low = norm(platform)
    for sid, name, rate, min_q, max_q in services:
        nlow = norm(name)
        match = False
        if platform == "X":
            if "twitter" in nlow or " x " in nlow or nlow.startswith("x "):
                match = True
        elif low in nlow:
            match = True
        elif platform == "Other":
            match = True
        if match:
            filtered.append((sid, name, rate, min_q, max_q))
    if not filtered and platform != "Other":
        filtered = services
    context.user_data["boost_filtered_services"] = filtered
    await show_boost_services_page(update, context, 0, "")
async def show_boost_services_page(update, context, page, query):
    q = update.callback_query
    services = context.user_data.get("boost_filtered_services", [])
    platform = context.user_data.get("boost_current_platform", "")
    if query:
        filtered = []
        for sid, name, rate, min_q, max_q in services:
            if norm(query) in norm(name):
                filtered.append((sid, name, rate, min_q, max_q))
    else:
        filtered = services
    per = 8
    start = page * per
    chunk = filtered[start:start + per]
    kb = []
    for sid, name, rate, min_q, max_q in chunk:
        # Show price per 1k (provider rate) + sell price for 1k
        sell_1k = calc_boost_price_for_qty(rate, 1000)
        kb.append([InlineKeyboardButton(name + " - N" + format(sell_1k, ",") + " / 1k", callback_data="buyboost_" + str(sid))])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("Prev", callback_data="boost_service_page_" + str(page - 1)))
    if start + per < len(filtered):
        nav.append(InlineKeyboardButton("Next", callback_data="boost_service_page_" + str(page + 1)))
    if nav:
        kb.append(nav)
    kb.append([InlineKeyboardButton("Search Service 🔍", callback_data="search_boost_service")])
    kb.append([InlineKeyboardButton("Back", callback_data="boost")])
    text = "BOOST ACCOUNT 🚀\n\nPlatform: " + platform + " (" + str(len(filtered)) + " services)\n\nChoose a service (price na per 1k):"
    if query:
        text = "BOOST ACCOUNT 🚀\n\nPlatform: " + platform + "\nSearch: " + query
    try:
        await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except:
        await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def buy_boost_cb(update, context):
    q = update.callback_query
    await q.answer()
    sid = q.data.replace("buyboost_", "")
    services = context.user_data.get("boost_services", [])
    name = "Boost"
    rate = 1000
    min_q = 10
    max_q = 10000
    for s, n, r, mn, mx in services:
        if str(s) == sid:
            name = n
            rate = r
            min_q = mn
            max_q = mx
    context.user_data["boost_title"] = name
    context.user_data["boost_service_id"] = sid
    context.user_data["boost_rate"] = rate
    context.user_data["boost_min"] = min_q
    context.user_data["boost_max"] = max_q
    context.user_data["awaiting"] = "boost_quantity"
    sell_1k = calc_boost_price_for_qty(rate, 1000)
    await q.edit_message_text("You pick: " + name + "\n\nPrice per 1k: N" + format(sell_1k, ",") + "\nMin: " + str(min_q) + " | Max: " + str(max_q) + "\n\nHow many you want?\nExample: 5000\n\nSend /cancel to cancel.")
async def show_my_boosts(update, context):
    q = update.callback_query
    await q.answer()
    sync_boost_live(q.from_user.id)
    conn = db()
    rows = conn.execute("SELECT id, title, link, price, qty, status, external_id FROM boost_orders WHERE user_id=? ORDER BY id DESC LIMIT 5", (q.from_user.id,)).fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text("You no get any boost order yet.", reply_markup=back_home())
        return
    text = "My Boost Orders\n\n"
    kb = []
    for oid, t, l, p, qty, s, ext_id in rows:
        live = get_boost_live_status(ext_id)
        show_status = live if live else s
        text += t + "\nQty: " + str(qty) + " | Link: " + l + "\nN" + format(p, ",") + " - " + show_status + " (Order " + str(ext_id) + ")\n"
        if show_status.lower() in ("completed", "complete", "done"):
            text += "Completed - Cannot Cancel\n\n"
        elif show_status.lower() in ("cancelled", "canceled"):
            text += "Cancelled - Refunded\n\n"
        else:
            text += "Tap Cancel to try cancel (provider go decide)\n\n"
            kb.append([InlineKeyboardButton("Cancel Boost " + str(oid), callback_data="cancel_boost_" + str(oid))])
    kb.append([InlineKeyboardButton("Refresh", callback_data="my_boosts")])
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def cancel_boost_cb(update, context):
    q = update.callback_query
    await q.answer()
    oid = q.data.replace("cancel_boost_", "")
    conn = db()
    row = conn.execute("SELECT price, external_id, status FROM boost_orders WHERE id=? AND user_id=?", (oid, q.from_user.id)).fetchone()
    conn.close()
    if not row:
        await q.edit_message_text("Order not found.", reply_markup=back_home())
        return
    price, ext_id, status = row
    if status.lower() in ("completed", "complete", "done"):
        await q.edit_message_text("Cannot Cancel - Boost already completed.", reply_markup=back_home())
        return
    ok, reason = cancel_boost_strict(ext_id)
    if not ok:
        await q.edit_message_text("Cannot Cancel ❌\n\n" + reason + "\n\nNo refund - provider no cancel am.", reply_markup=back_home())
        return
    conn = db()
    conn.execute("UPDATE boost_orders SET status='cancelled' WHERE id=?", (oid,))
    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price, q.from_user.id))
    conn.commit()
    conn.close()
    add_tx(q.from_user.id, price, "refund", "Refund - Boost cancelled on provider")
    bal, _ = get_balance(q.from_user.id)
    await q.edit_message_text("Boost Cancelled on provider ✅\nN" + format(price, ",") + " refunded.\nNew Balance: N" + format(bal, ","), reply_markup=back_home())
async def check_pay_cb(update, context):
    q = update.callback_query
    await q.answer()
    ref = context.user_data.get("pay_ref")
    if not ref:
        conn = db()
        row = conn.execute("SELECT ref FROM payments WHERE user_id=? AND status='pending' ORDER BY rowid DESC LIMIT 1", (q.from_user.id,)).fetchone()
        conn.close()
        if row:
            ref = row[0]
    if not ref:
        await q.edit_message_text("No pending payment found.", reply_markup=back_home())
        return
    if verify_payment(ref):
        conn = db()
        row = conn.execute("SELECT amount, status FROM payments WHERE ref=?", (ref,)).fetchone()
        if row and row[1] == "pending":
            conn.execute("UPDATE payments SET status='success' WHERE ref=?", (ref,))
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (row[0], q.from_user.id))
            conn.commit()
            bal, _ = get_balance(q.from_user.id)
            await q.edit_message_text("Payment Confirmed!\n\nN" + format(row[0], ",") + " added.\nNew Balance: N" + format(bal, ","), reply_markup=back_home())
            add_tx(q.from_user.id, row[0], "funding", "Funding via Paystack")
        else:
            await q.edit_message_text("Already confirmed.", reply_markup=back_home())
        conn.close()
    else:
        kb = []
        kb.append([InlineKeyboardButton("Check Again", callback_data="check_pay")])
        kb.append([InlineKeyboardButton("Back", callback_data="home")])
        await q.edit_message_text("Payment not confirmed yet. Wait and tap Check Again.", reply_markup=InlineKeyboardMarkup(kb))
async def show_admin(update, context):
    q = update.callback_query
    if not is_admin(q.from_user.username):
        await q.answer("Not authorized", show_alert=True)
        return
    await q.answer()
    kb = []
    kb.append([InlineKeyboardButton("Add Log / Login (Only Manual)", callback_data="admin_add_prod_logs")])
    kb.append([InlineKeyboardButton("Set Price - Numbers / Boost / Logs", callback_data="admin_pricing")])
    kb.append([InlineKeyboardButton("Live Status - All Providers", callback_data="live_status")])
    kb.append([InlineKeyboardButton("View Products", callback_data="admin_view_products")])
    kb.append([InlineKeyboardButton("Manage Users / Balance", callback_data="manage_users")])
    if is_super_admin(q.from_user.username):
        kb.append([InlineKeyboardButton("Manage Admins", callback_data="manage_admins")])
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    text = "Admin Panel\n\n"
    text += "Current Pricing:\n"
    text += "Numbers: x " + str(get_setting("NUMBER_RATE")) + " + N" + format(int(get_setting("NUMBER_PROFIT")), ",") + "\n"
    text += "Boost: x " + str(get_setting("BOOST_RATE")) + " + N" + format(int(get_setting("BOOST_PROFIT")), ",") + "\n"
    text += "Logs: + N" + format(int(get_setting("LOGS_PROFIT")), ",") + "\n\n"
    text += "Numbers & Boost na from provider live - no manual add."
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def show_pricing(update, context):
    q = update.callback_query
    await q.answer()
    kb = []
    kb.append([InlineKeyboardButton("Set Number Rate", callback_data="set_number_rate")])
    kb.append([InlineKeyboardButton("Set Number Profit", callback_data="set_number_profit")])
    kb.append([InlineKeyboardButton("Set Boost Rate", callback_data="set_boost_rate")])
    kb.append([InlineKeyboardButton("Set Boost Profit", callback_data="set_boost_profit")])
    kb.append([InlineKeyboardButton("Set Logs Profit", callback_data="set_logs_profit")])
    kb.append([InlineKeyboardButton("Back", callback_data="admin")])
    text = "Set Price\n\n"
    text += "Numbers: x " + str(get_setting("NUMBER_RATE")) + " + N" + format(int(get_setting("NUMBER_PROFIT")), ",") + "\n"
    text += "Boost: x " + str(get_setting("BOOST_RATE")) + " + N" + format(int(get_setting("BOOST_PROFIT")), ",") + "\n"
    text += "Logs: + N" + format(int(get_setting("LOGS_PROFIT")), ",")
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def manage_admins(update, context):
    q = update.callback_query
    if not is_super_admin(q.from_user.username):
        await q.answer("Only Super Admin", show_alert=True)
        return
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT username FROM admins").fetchall()
    conn.close()
    text = "Manage Admins\n\nSuper Admin: @hardesoy3 (permanent)\n\nOther Admins:\n"
    if rows:
        for r in rows:
            text += "@" + r[0] + "\n"
    else:
        text += "None yet"
    kb = []
    kb.append([InlineKeyboardButton("Add Admin", callback_data="add_admin")])
    kb.append([InlineKeyboardButton("Remove Admin", callback_data="remove_admin")])
    kb.append([InlineKeyboardButton("Back", callback_data="admin")])
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
async def manage_users(update, context):
    q = update.callback_query
    if not is_admin(q.from_user.username):
        await q.answer("Not authorized", show_alert=True)
        return
    await q.answer()
    kb = []
    kb.append([InlineKeyboardButton("Add Balance", callback_data="add_balance")])
    kb.append([InlineKeyboardButton("Subtract Balance", callback_data="remove_balance")])
    kb.append([InlineKeyboardButton("Edit / Set Balance", callback_data="edit_balance")])
    kb.append([InlineKeyboardButton("Check Balance", callback_data="check_balance")])
    kb.append([InlineKeyboardButton("Back", callback_data="admin")])
    await q.edit_message_text("Manage Users", reply_markup=InlineKeyboardMarkup(kb))
async def admin_view_products(update, context):
    q = update.callback_query
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT category, title, price FROM products ORDER BY id DESC LIMIT 20").fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text("No manual logs yet.", reply_markup=back_home())
        return
    text = "Your Manual Logs:\n\n"
    for c, t, p in rows:
        text += "[" + c + "] " + t + " - N" + format(p, ",") + "\n"
    await q.edit_message_text(text, reply_markup=back_home())

async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    data = q.data
    if data == "home":
        await start(update, context)
    elif data == "wallet":
        await show_wallet(update, context)
    elif data == "history":
        await show_history(update, context)
    elif data == "profile":
        await show_profile(update, context)
    elif data == "referral":
        await show_referral(update, context)
    elif data == "help":
        await show_help(update, context)
    elif data == "live_status":
        await show_live_status(update, context)
    elif data == "cat_logs":
        await show_category(update, context)
    elif data.startswith("log_plat_page_"):
        page = int(data.replace("log_plat_page_", ""))
        query = context.user_data.get("logs_platform_query", "")
        await show_logs_platforms_page(update, context, page, query)
    elif data == "search_logs":
        context.user_data["awaiting"] = "search_logs"
        await q.answer()
        await q.edit_message_text("Type wetin you want search for logs.\nExample: facebook, tiktok, gmail")
    elif data.startswith("log_plat_"):
        plat = data.replace("log_plat_", "")
        await show_logs_types(update, context, plat)
    elif data.startswith("log_cat_"):
        cat = data.replace("log_cat_", "")
        await show_logs_products(update, context, cat)
    elif data.startswith("log_prod_"):
        pid = data.replace("log_prod_", "")
        await show_logs_stock(update, context, pid)
    elif data.startswith("log_buy_"):
        inv = data.replace("log_buy_", "")
        if inv == "auto":
            await buy_sujan_single(update, context, "auto")
        else:
            await buy_sujan_single(update, context, inv)
    elif data.startswith("buyprod_"):
        await buy_product_cb(update, context)
    elif data == "buy_numbers":
        await show_buy_numbers(update, context)
    elif data.startswith("country_page_"):
        page = int(data.replace("country_page_", ""))
        query = context.user_data.get("country_query", "")
        await show_countries_page(update, context, page, query)
    elif data == "search_country":
        context.user_data["awaiting"] = "search_country"
        await q.answer()
        await q.edit_message_text("Type country name to search.\nExample: USA, Nigeria")
    elif data.startswith("num_country_"):
        code = data.replace("num_country_", "")
        await show_sim_platforms(update, context, code)
    elif data.startswith("sim_prod_page_"):
        page = int(data.replace("sim_prod_page_", ""))
        query = context.user_data.get("sim_query", "")
        await show_platforms_page(update, context, page, query)
    elif data == "search_sim_platform":
        context.user_data["awaiting"] = "search_sim_platform"
        await q.answer()
        await q.edit_message_text("Type platform to search.\nExample: WhatsApp, Telegram")
    elif data.startswith("num_prod_"):
        await buy_sim_number(update, context)
    elif data == "my_numbers":
        await show_my_numbers(update, context)
    elif data == "cancel_number" or data.startswith("cancel_one_"):
        await cancel_number_cb(update, context)
    elif data == "boost":
        await show_boost(update, context)
    elif data.startswith("boost_plat_page_"):
        page = int(data.replace("boost_plat_page_", ""))
        query = context.user_data.get("boost_platform_query", "")
        await show_boost_platforms_page(update, context, page, query)
    elif data == "search_boost_platform":
        context.user_data["awaiting"] = "search_boost_platform"
        await q.answer()
        await q.edit_message_text("Type platform to search.\nExample: TikTok, Instagram")
    elif data.startswith("boost_platform_"):
        plat = data.replace("boost_platform_", "")
        await show_boost_services_for_platform(update, context, plat)
    elif data.startswith("boost_service_page_"):
        page = int(data.replace("boost_service_page_", ""))
        query = context.user_data.get("boost_service_query", "")
        await show_boost_services_page(update, context, page, query)
    elif data == "search_boost_service":
        context.user_data["awaiting"] = "search_boost_service"
        await q.answer()
        await q.edit_message_text("Type service to search.\nExample: followers, likes")
    elif data.startswith("buyboost_"):
        await buy_boost_cb(update, context)
    elif data == "my_boosts":
        await show_my_boosts(update, context)
    elif data.startswith("cancel_boost_"):
        await cancel_boost_cb(update, context)
    elif data == "check_pay":
        await check_pay_cb(update, context)
    elif data == "admin":
        await show_admin(update, context)
    elif data == "admin_pricing":
        await show_pricing(update, context)
    elif data == "manage_admins":
        await manage_admins(update, context)
    elif data == "manage_users":
        await manage_users(update, context)
    elif data == "admin_view_products":
        await admin_view_products(update, context)
    elif data == "add_funds":
        context.user_data["awaiting"] = "add_funds_amount"
        await q.answer()
        await q.edit_message_text("How much do you want to add?\nExample: 1000\nMinimum: N100", reply_markup=back_home())
    elif data == "admin_add_prod_logs":
        if not is_admin(q.from_user.username):
            await q.answer("Not authorized", show_alert=True)
            return
        context.user_data["prod_cat"] = "logs"
        context.user_data["awaiting"] = "prod_title"
        await q.answer()
        await q.edit_message_text("Send Product Title for LOGS.\nExample: USA Bank Log")
    elif data in ("set_number_rate", "set_number_profit", "set_boost_rate", "set_boost_profit", "set_logs_profit"):
        mapping = {}
        mapping["set_number_rate"] = "NUMBER_RATE"
        mapping["set_number_profit"] = "NUMBER_PROFIT"
        mapping["set_boost_rate"] = "BOOST_RATE"
        mapping["set_boost_profit"] = "BOOST_PROFIT"
        mapping["set_logs_profit"] = "LOGS_PROFIT"
        key = mapping[data]
        context.user_data["setting_key"] = key
        context.user_data["awaiting"] = "set_setting_value"
        await q.answer()
        await q.edit_message_text("Send new value for " + key + "\nCurrent: " + str(get_setting(key)))
    elif data == "add_admin":
        if not is_super_admin(q.from_user.username):
            await q.answer("Only Super Admin", show_alert=True)
            return
        context.user_data["awaiting"] = "add_admin"
        await q.answer()
        await q.edit_message_text("Send username to make admin.\nExample: @someone")
    elif data == "remove_admin":
        if not is_super_admin(q.from_user.username):
            await q.answer("Only Super Admin", show_alert=True)
            return
        context.user_data["awaiting"] = "remove_admin"
        await q.answer()
        await q.edit_message_text("Send username to remove.")
    elif data == "add_balance":
        if not is_admin(q.from_user.username):
            await q.answer("Not authorized", show_alert=True)
            return
        context.user_data["awaiting"] = "add_bal_id"
        await q.answer()
        await q.edit_message_text("Send User ID to ADD balance to.")
    elif data == "remove_balance":
        if not is_admin(q.from_user.username):
            await q.answer("Not authorized", show_alert=True)
            return
        context.user_data["awaiting"] = "remove_bal_id"
        await q.answer()
        await q.edit_message_text("Send User ID to SUBTRACT balance from.")
    elif data == "edit_balance":
        if not is_admin(q.from_user.username):
            await q.answer("Not authorized", show_alert=True)
            return
        context.user_data["awaiting"] = "edit_bal_id"
        await q.answer()
        await q.edit_message_text("Send User ID to EDIT balance for.")
    elif data == "check_balance":
        if not is_admin(q.from_user.username):
            await q.answer("Not authorized", show_alert=True)
            return
        context.user_data["awaiting"] = "check_bal_id"
        await q.answer()
        await q.edit_message_text("Send User ID to check.")
    else:
        await q.answer()

async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    text = update.message.text.strip()
    user = update.effective_user
    get_user(user.id)
    if text == "/cancel":
        context.user_data["awaiting"] = None
        await update.message.reply_text("Cancelled.", reply_markup=main_menu(user))
        return
    if text.startswith("/"):
        return
    awaiting = context.user_data.get("awaiting")
    if awaiting == "boost_quantity":
        try:
            qty = int(text.replace(",", ""))
        except:
            await update.message.reply_text("Send quantity as number only. Example: 5000")
            return
        min_q = context.user_data.get("boost_min", 10)
        max_q = context.user_data.get("boost_max", 10000)
        if qty < min_q or qty > max_q:
            await update.message.reply_text("Quantity must be between " + str(min_q) + " and " + str(max_q) + ".\nSend again.")
            return
        rate = context.user_data.get("boost_rate", 1000)
        total = calc_boost_price_for_qty(rate, qty)
        context.user_data["boost_qty"] = qty
        context.user_data["boost_price"] = total
        bal, _ = get_balance(user.id)
        if bal < total:
            context.user_data["awaiting"] = None
            await update.message.reply_text("You need N" + format(total, ",") + " for " + str(qty) + "x " + context.user_data.get("boost_title", "") + ".\nBalance: N" + format(bal, ",") + "\n\nAdd funds first.", reply_markup=main_menu(user))
            return
        context.user_data["awaiting"] = "boost_link"
        await update.message.reply_text("Quantity: " + str(qty) + "\nTotal Price: N" + format(total, ",") + "\n\nNow send your account link.\nExample: https://tiktok.com/@yourname\n\nSend /cancel to cancel.")
        return
    if awaiting == "search_logs":
        context.user_data["awaiting"] = None
        products = context.user_data.get("sujan_products", [])
        filtered = []
        for p in products:
            if norm(text) in norm(p["name"]) or norm(text) in norm(p["platform"]) or norm(text) in norm(p["category"]):
                filtered.append(p)
        if not filtered:
            await update.message.reply_text("No logs found for: " + text, reply_markup=main_menu(user))
            return
        kb = []
        for p in filtered[:8]:
            sell = calc_log_price(p["price"])
            kb.append([InlineKeyboardButton(p["name"][:40] + " - N" + format(sell, ","), callback_data="log_prod_" + str(p["id"]))])
        kb.append([InlineKeyboardButton("Back", callback_data="cat_logs")])
        await update.message.reply_text("Search Logs: " + text + " (" + str(len(filtered)) + " found)\n\nChoose product:", reply_markup=InlineKeyboardMarkup(kb))
        return
    if awaiting == "search_country":
        context.user_data["awaiting"] = None
        context.user_data["country_query"] = text
        countries = context.user_data.get("sim_countries", [])
        filtered = []
        for code, name in countries:
            if norm(text) in norm(name):
                filtered.append((code, name))
        if not filtered:
            await update.message.reply_text("No country found for: " + text, reply_markup=main_menu(user))
            return
        kb = []
        for code, name in filtered[:8]:
            kb.append([InlineKeyboardButton(name, callback_data="num_country_" + str(code))])
        kb.append([InlineKeyboardButton("Back", callback_data="buy_numbers")])
        await update.message.reply_text("Search Country: " + text + "\n\nChoose country:", reply_markup=InlineKeyboardMarkup(kb))
        return
    if awaiting == "search_sim_platform":
        context.user_data["awaiting"] = None
        context.user_data["sim_query"] = text
        prods = context.user_data.get("sim_prods", [])
        filtered = []
        for code, name, prov in prods:
            if norm(text) in norm(name):
                filtered.append((code, name, prov))
        if not filtered:
            await update.message.reply_text("No platform found for: " + text, reply_markup=main_menu(user))
            return
        kb = []
        for code, name, prov in filtered[:8]:
            sell = calc_number_price(prov)
            kb.append([InlineKeyboardButton(name + " - N" + format(sell, ","), callback_data="num_prod_" + str(code))])
        kb.append([InlineKeyboardButton("Back", callback_data="buy_numbers")])
        await update.message.reply_text("Search Platform: " + text + "\n\nChoose platform:", reply_markup=InlineKeyboardMarkup(kb))
        return
    if awaiting == "search_boost_platform":
        context.user_data["awaiting"] = None
        plats = context.user_data.get("boost_platforms", [])
        filtered = []
        for p in plats:
            if norm(text) in norm(p):
                filtered.append(p)
        if not filtered:
            await update.message.reply_text("No platform found for: " + text, reply_markup=main_menu(user))
            return
        kb = []
        for p in filtered[:8]:
            kb.append([InlineKeyboardButton(p, callback_data="boost_platform_" + p)])
        kb.append([InlineKeyboardButton("Back", callback_data="boost")])
        await update.message.reply_text("Search Platform: " + text + "\n\nChoose platform:", reply_markup=InlineKeyboardMarkup(kb))
        return
    if awaiting == "search_boost_service":
        context.user_data["awaiting"] = None
        services = context.user_data.get("boost_filtered_services", [])
        filtered = []
        for sid, name, rate, mn, mx in services:
            if norm(text) in norm(name):
                filtered.append((sid, name, rate, mn, mx))
        if not filtered:
            await update.message.reply_text("No service found for: " + text, reply_markup=main_menu(user))
            return
        kb = []
        for sid, name, rate, mn, mx in filtered[:8]:
            sell_1k = calc_boost_price_for_qty(rate, 1000)
            kb.append([InlineKeyboardButton(name + " - N" + format(sell_1k, ",") + " / 1k", callback_data="buyboost_" + str(sid))])
        kb.append([InlineKeyboardButton("Back", callback_data="boost")])
        await update.message.reply_text("Search Service: " + text + "\n\nChoose service:", reply_markup=InlineKeyboardMarkup(kb))
        return
    if awaiting == "add_funds_amount":
        try:
            amount = int(text)
        except:
            await update.message.reply_text("Send number only. Example: 1000")
            return
        if amount < 100:
            await update.message.reply_text("Minimum is N100.")
            return
        ref, url = create_payment(user.id, amount)
        if not url:
            await update.message.reply_text("Payment link could not be created now.")
            context.user_data["awaiting"] = None
            return
        context.user_data["pay_ref"] = ref
        context.user_data["awaiting"] = None
        kb = []
        kb.append([InlineKeyboardButton("Pay Now", url=url)])
        kb.append([InlineKeyboardButton("I Have Paid - Check Payment", callback_data="check_pay")])
        kb.append([InlineKeyboardButton("Back", callback_data="home")])
        await update.message.reply_text("To add N" + format(amount, ",") + ", tap Pay Now.\nAfter you pay, tap 'I Have Paid'.", reply_markup=InlineKeyboardMarkup(kb))
        return
    if awaiting == "boost_link":
        if not text.startswith("http"):
            await update.message.reply_text("Send valid link starting with https://")
            return
        title = context.user_data.get("boost_title")
        price = context.user_data.get("boost_price")
        sid = context.user_data.get("boost_service_id", "")
        qty = context.user_data.get("boost_qty", 1000)
        bal, _ = get_balance(user.id)
        if bal < price:
            context.user_data["awaiting"] = None
            await update.message.reply_text("You need N" + format(price, ",") + ".\nBalance: N" + format(bal, ","), reply_markup=main_menu(user))
            return
        success, ext, err = buy_globerboost_real(sid, text, qty)
        context.user_data["awaiting"] = None
        if not success:
            await update.message.reply_text("Order FAILED on provider: " + err + "\n\nNo money deducted. Check if link correct / quantity within Min-Max / service in stock.", reply_markup=main_menu(user))
            return
        conn = db()
        conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price, price, user.id))
        conn.execute("INSERT INTO boost_orders (user_id, title, link, price, qty, status, external_id, created_at) VALUES (?, ?, ?, ?, ?, 'processing', ?, ?)", (user.id, title, text, price, qty, ext, datetime.now().strftime("%Y-%m-%d %H:%M")))
        conn.commit()
        conn.close()
        add_tx(user.id, -price, "purchase", "Bought " + title + " x" + str(qty))
        await update.message.reply_text("Boost order placed! ✅\n\nService: " + title + "\nQty: " + str(qty) + "\nLink: " + text + "\nPrice: N" + format(price, ",") + "\nProvider Order ID: " + str(ext) + "\n\nStatus: Processing. Bot go DM you when e Complete / Partial.", reply_markup=main_menu(user))
        return
    if awaiting == "set_setting_value":
        try:
            val = float(text)
        except:
            await update.message.reply_text("Send number only. Example: 1.5 or 200")
            return
        key = context.user_data["setting_key"]
        set_setting(key, val)
        context.user_data["awaiting"] = None
        msg = key + " don set to " + str(val) + " ✅\n\n"
        msg += "Numbers: x " + str(get_setting("NUMBER_RATE")) + " + N" + format(int(get_setting("NUMBER_PROFIT")), ",") + "\n"
        msg += "Boost: x " + str(get_setting("BOOST_RATE")) + " + N" + format(int(get_setting("BOOST_PROFIT")), ",") + "\n"
        msg += "Logs: + N" + format(int(get_setting("LOGS_PROFIT")), ",")
        await update.message.reply_text(msg, reply_markup=main_menu(user))
        return
    if awaiting == "prod_title":
        context.user_data["prod_title"] = text
        context.user_data["awaiting"] = "prod_price"
        await update.message.reply_text("Send Price. Example: 5000")
        return
    if awaiting == "prod_price":
        try:
            price = int(text)
        except:
            await update.message.reply_text("Send price as number.")
            return
        context.user_data["prod_price"] = price
        context.user_data["awaiting"] = "prod_details"
        await update.message.reply_text("Send Product Details / Login Details")
        return
    if awaiting == "prod_details":
        conn = db()
        conn.execute("INSERT INTO products (category, title, price, details) VALUES (?, ?, ?, ?)", (context.user_data.get("prod_cat", "logs"), context.user_data.get("prod_title"), context.user_data.get("prod_price"), text))
        conn.commit()
        conn.close()
        title = context.user_data.get("prod_title")
        context.user_data["awaiting"] = None
        await update.message.reply_text("Log added: " + title + " ✅", reply_markup=main_menu(user))
        return
    if awaiting == "add_admin":
        username = text.replace("@", "").strip().lower()
        if is_super_admin(username):
            await update.message.reply_text("Already Super Admin.")
            context.user_data["awaiting"] = None
            return
        conn = db()
        conn.execute("INSERT OR IGNORE INTO admins (username, added_by) VALUES (?, ?)", (username, SUPER_ADMIN))
        conn.commit()
        conn.close()
        context.user_data["awaiting"] = None
        await update.message.reply_text("@" + username + " don become admin.", reply_markup=main_menu(user))
        return
    if awaiting == "remove_admin":
        username = text.replace("@", "").strip().lower()
        if is_super_admin(username):
            await update.message.reply_text("You no fit remove Super Admin @hardesoy3.")
            context.user_data["awaiting"] = None
            return
        conn = db()
        conn.execute("DELETE FROM admins WHERE username=?", (username,))
        conn.commit()
        conn.close()
        context.user_data["awaiting"] = None
        await update.message.reply_text("@" + username + " don comot.", reply_markup=main_menu(user))
        return
    if awaiting == "add_bal_id":
        try:
            uid = int(text)
        except:
            await update.message.reply_text("Send ID as number.")
            return
        context.user_data["target_id"] = uid
        get_user(uid)
        bal, _ = get_balance(uid)
        context.user_data["awaiting"] = "add_bal_amount"
        await update.message.reply_text("User " + str(uid) + "\nCurrent: N" + format(bal, ",") + "\n\nHow much to ADD?")
        return
    if awaiting == "add_bal_amount":
        try:
            amount = int(text)
        except:
            await update.message.reply_text("Send number.")
            return
        context.user_data["bal_amount"] = amount
        context.user_data["awaiting"] = "add_bal_reason"
        await update.message.reply_text("Wetin be reason? E go show for user history.")
        return
    if awaiting == "add_bal_reason":
        uid = context.user_data["target_id"]
        amount = context.user_data["bal_amount"]
        conn = db()
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, uid))
        conn.commit()
        conn.close()
        add_tx(uid, amount, "funding", "Admin adjustment: " + text)
        bal, _ = get_balance(uid)
        context.user_data["awaiting"] = None
        await update.message.reply_text("Added N" + format(amount, ",") + " to " + str(uid) + "\nNew: N" + format(bal, ","), reply_markup=main_menu(user))
        return
    if awaiting == "remove_bal_id":
        try:
            uid = int(text)
        except:
            await update.message.reply_text("Send ID.")
            return
        context.user_data["target_id"] = uid
        get_user(uid)
        bal, _ = get_balance(uid)
        context.user_data["awaiting"] = "remove_bal_amount"
        await update.message.reply_text("User " + str(uid) + "\nCurrent: N" + format(bal, ",") + "\nHow much to SUBTRACT?")
        return
    if awaiting == "remove_bal_amount":
        try:
            amount = int(text)
        except:
            await update.message.reply_text("Send number.")
            return
        context.user_data["bal_amount"] = amount
        context.user_data["awaiting"] = "remove_bal_reason"
        await update.message.reply_text("Wetin be reason?")
        return
    if awaiting == "remove_bal_reason":
        uid = context.user_data["target_id"]
        amount = context.user_data["bal_amount"]
        conn = db()
        conn.execute("UPDATE users SET balance = MAX(balance - ?, 0) WHERE user_id=?", (amount, uid))
        conn.commit()
        conn.close()
        add_tx(uid, -amount, "admin_adjust", "Admin adjustment: " + text)
        bal, _ = get_balance(uid)
        context.user_data["awaiting"] = None
        await update.message.reply_text("Subtracted N" + format(amount, ",") + " from " + str(uid) + "\nNew: N" + format(bal, ","), reply_markup=main_menu(user))
        return
    if awaiting == "edit_bal_id":
        try:
            uid = int(text)
        except:
            await update.message.reply_text("Send ID.")
            return
        context.user_data["target_id"] = uid
        get_user(uid)
        bal, _ = get_balance(uid)
        context.user_data["awaiting"] = "edit_bal_amount"
        await update.message.reply_text("User " + str(uid) + "\nCurrent: N" + format(bal, ",") + "\nWhat should NEW balance be?")
        return
    if awaiting == "edit_bal_amount":
        try:
            new_bal = int(text)
        except:
            await update.message.reply_text("Send number.")
            return
        context.user_data["bal_amount"] = new_bal
        context.user_data["awaiting"] = "edit_bal_reason"
        await update.message.reply_text("Wetin be reason?")
        return
    if awaiting == "edit_bal_reason":
        uid = context.user_data["target_id"]
        new_bal = context.user_data["bal_amount"]
        old, _ = get_balance(uid)
        conn = db()
        conn.execute("UPDATE users SET balance=? WHERE user_id=?", (new_bal, uid))
        conn.commit()
        conn.close()
        add_tx(uid, new_bal - old, "funding", "Admin adjustment: " + text)
        context.user_data["awaiting"] = None
        await update.message.reply_text("Balance for " + str(uid) + " don set to N" + format(new_bal, ","), reply_markup=main_menu(user))
        return
    if awaiting == "check_bal_id":
        try:
            uid = int(text)
        except:
            await update.message.reply_text("Send ID.")
            return
        bal, spent = get_balance(uid)
        context.user_data["awaiting"] = None
        await update.message.reply_text("User: " + str(uid) + "\nBalance: N" + format(bal, ",") + "\nSpent: N" + format(spent, ","), reply_markup=main_menu(user))
        return
    await update.message.reply_text("Tap a button to continue.", reply_markup=main_menu(user))

async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.username):
        await update.message.reply_text("Not authorized")
        return
    await update.message.reply_text(get_all_live_status())
async def cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["awaiting"] = None
    await update.message.reply_text("Cancelled.", reply_markup=main_menu(update.effective_user))
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.error("Error: " + str(context.error))
def main():
    if not BOT_TOKEN:
        print("ERROR: BOT_TOKEN not set")
        return
    db()
    app = Application.builder().token(BOT_TOKEN).build()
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
if __name__ == "__main__":
    main()
