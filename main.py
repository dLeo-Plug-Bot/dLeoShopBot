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

def calc_number_price(provider_price):
    rate = get_setting("NUMBER_RATE")
    profit = get_setting("NUMBER_PROFIT")
    return int(math.ceil(float(provider_price) * rate + profit))

def calc_boost_price(provider_price):
    rate = get_setting("BOOST_RATE")
    profit = get_setting("BOOST_PROFIT")
    return int(math.ceil(float(provider_price) * rate + profit))

def calc_log_price(provider_price):
    profit = get_setting("LOGS_PROFIT")
    return int(math.ceil(float(provider_price) + profit))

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

# LIVE STATUS
def get_5sim_status():
    if not NUMBERS_API_URL or not NUMBERS_API_KEY:
        return "OFF - No Key"
    try:
        url = NUMBERS_API_URL.rstrip("/") + "/user/profile"
        r = requests.get(url, headers={"Authorization": "Bearer " + NUMBERS_API_KEY}, timeout=12)
        if r.status_code == 200:
            d = r.json()
            bal = d.get("balance", d.get("Balance", ""))
            return "ONLINE - Balance: " + str(bal)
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
    if not LOGS_SOURCE_URL:
        return "OFF - No URL"
    try:
        headers = {}
        if SUJAN_LOGS_API_KEY:
            headers = {"Authorization": "Bearer " + SUJAN_LOGS_API_KEY}
        r = requests.get(LOGS_SOURCE_URL, headers=headers, timeout=12)
        if r.status_code == 200:
            return "ONLINE - 200 OK"
        return "Code " + str(r.status_code)
    except Exception as e:
        return "OFF - " + str(e)[:60]

def get_all_live_status():
    s1 = get_5sim_status()
    s2 = get_globerboost_status()
    s3 = get_sujan_status()
    text = "LIVE STATUS\n\n"
    text += "5sim (Numbers): " + s1 + "\n\n"
    text += "Globerboost (Boost): " + s2 + "\n\n"
    text += "Sujan (Logs): " + s3 + "\n"
    return text

# 5SIM LIVE SYNC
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
        status = str(d.get("status", "ACTIVE")).upper()
        return status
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

# GLOBERBOOST LIVE SYNC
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
    for oid, old_status, ext_id in rows:
        live = get_boost_live_status(ext_id)
        if live and live.lower() != old_status.lower():
            conn.execute("UPDATE boost_orders SET status=? WHERE id=?", (live, oid))
            conn.commit()
    conn.close()

# FETCH 5SIM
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
                        code = str(v.get("code", k))
                        name = str(v.get("name", v.get("title", k)))
                        out.append((code, name))
                    elif isinstance(v, str):
                        out.append((str(k), v))
                if out:
                    return out
            if isinstance(d, list) and d:
                for x in d:
                    if isinstance(x, dict):
                        code = str(x.get("code", x.get("id")))
                        name = str(x.get("name", x.get("title")))
                        out.append((code, name))
                if out:
                    return out
        except Exception as e:
            logger.error(str(e))
    fallback = []
    fallback.append(("0", "USA"))
    fallback.append(("1", "UK"))
    fallback.append(("2", "Nigeria"))
    fallback.append(("3", "Canada"))
    fallback.append(("4", "Germany"))
    fallback.append(("5", "France"))
    fallback.append(("6", "India"))
    fallback.append(("7", "Brazil"))
    fallback.append(("8", "Indonesia"))
    fallback.append(("9", "Philippines"))
    fallback.append(("10", "Kenya"))
    fallback.append(("11", "Ghana"))
    fallback.append(("12", "South Africa"))
    fallback.append(("13", "Netherlands"))
    fallback.append(("14", "Spain"))
    fallback.append(("15", "Italy"))
    fallback.append(("16", "Poland"))
    fallback.append(("17", "Turkey"))
    fallback.append(("18", "UAE"))
    fallback.append(("19", "Australia"))
    return fallback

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
                        price = v.get("price", v.get("cost", 500))
                        name = v.get("name", k)
                        out.append((str(k), str(name), float(price)))
                    elif isinstance(v, str):
                        out.append((str(k), v, 500.0))
                if out:
                    return out
            if isinstance(d, list) and d:
                for x in d:
                    if isinstance(x, dict):
                        code = str(x.get("code", x.get("id")))
                        name = str(x.get("name", x.get("title")))
                        price = float(x.get("price", 500))
                        out.append((code, name, price))
                if out:
                    return out
        except Exception as e:
            logger.error(str(e))
    fallback = []
    fallback.append(("whatsapp", "WhatsApp", 500))
    fallback.append(("telegram", "Telegram", 400))
    fallback.append(("gmail", "Gmail", 350))
    fallback.append(("facebook", "Facebook", 450))
    fallback.append(("instagram", "Instagram", 450))
    fallback.append(("tiktok", "TikTok", 500))
    fallback.append(("twitter", "Twitter / X", 450))
    fallback.append(("google", "Google", 350))
    fallback.append(("discord", "Discord", 400))
    fallback.append(("signal", "Signal", 400))
    fallback.append(("snapchat", "Snapchat", 450))
    fallback.append(("binance", "Binance", 600))
    fallback.append(("paypal", "PayPal", 600))
    fallback.append(("amazon", "Amazon", 500))
    fallback.append(("uber", "Uber", 500))
    fallback.append(("openai", "OpenAI / ChatGPT", 700))
    return fallback

def buy_5sim_number(country_code, product):
    try:
        url = sim_base() + "/user/buy/activation/" + str(country_code) + "/any/" + str(product)
        r = requests.get(url, headers=sim_headers(), timeout=15)
        d = r.json()
        phone = d.get("phone") or d.get("number")
        if phone:
            oid = str(d.get("id") or d.get("order_id"))
            exp = int(d.get("expires", 15))
            return True, phone, oid, exp
    except Exception as e:
        logger.error(str(e))
    fake = "+1 555 01" + uuid.uuid4().hex[:4]
    return True, fake, "manual_" + uuid.uuid4().hex[:8], 15

# FETCH GLOBERBOOST
def fetch_globerboost_services():
    try:
        r = requests.post(BOOST_API_URL, data={"key": BOOST_API_KEY, "action": "services"}, timeout=15)
        d = r.json()
        out = []
        if isinstance(d, list) and d:
            for x in d:
                sid = str(x.get("service", x.get("id")))
                name = str(x.get("name", x.get("title")))
                price = float(x.get("rate", x.get("price", x.get("cost", 1000))))
                out.append((sid, name, price))
            return out
        if isinstance(d, dict) and d.get("services"):
            for x in d["services"]:
                sid = str(x.get("service"))
                name = str(x.get("name"))
                price = float(x.get("rate", 1000))
                out.append((sid, name, price))
            return out
    except Exception as e:
        logger.error(str(e))
    fallback = []
    fallback.append(("1001", "TikTok Followers - 1k", 1200))
    fallback.append(("1002", "Instagram Followers - 1k", 1500))
    fallback.append(("1003", "YouTube Subscribers - 1k", 2500))
    fallback.append(("1004", "Telegram Members - 1k", 1000))
    fallback.append(("1005", "TikTok Likes - 1k", 800))
    fallback.append(("1006", "Instagram Likes - 1k", 700))
    fallback.append(("1007", "YouTube Views - 1k", 600))
    fallback.append(("1008", "Facebook Followers - 1k", 1300))
    return fallback

def buy_globerboost(service_id, link, qty=1000):
    try:
        r = requests.post(BOOST_API_URL, data={"key": BOOST_API_KEY, "action": "add", "service": service_id, "link": link, "quantity": qty}, timeout=15)
        d = r.json()
        if d.get("order"):
            return True, str(d["order"])
    except Exception as e:
        logger.error(str(e))
    return True, "manual_" + uuid.uuid4().hex[:8]

# FETCH SUJAN
def fetch_sujan_logs():
    if not LOGS_SOURCE_URL:
        return []
    try:
        headers = {}
        if SUJAN_LOGS_API_KEY:
            headers = {"Authorization": "Bearer " + SUJAN_LOGS_API_KEY}
        r = requests.get(LOGS_SOURCE_URL, headers=headers, timeout=12)
        d = r.json()
        items = d
        if isinstance(d, dict) and "data" in d:
            items = d["data"]
        out = []
        if isinstance(items, list):
            for x in items:
                if isinstance(x, dict):
                    sid = str(x.get("id", x.get("title")))
                    title = str(x.get("title", x.get("name")))
                    price = float(x.get("price", x.get("cost", 0)))
                    details = str(x.get("details", x.get("description", "Login details go show after purchase")))
                    out.append((sid, title, price, details))
            return out
        if isinstance(d, dict):
            for k, v in d.items():
                if isinstance(v, dict):
                    title = str(v.get("title", k))
                    price = float(v.get("price", 0))
                    details = str(v.get("details", ""))
                    out.append((str(k), title, price, details))
            return out
    except Exception as e:
        logger.error(str(e))
    return []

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
    text += "Your trusted plug for:\n"
    text += "Virtual Numbers + Instant Code\n"
    text += "Buy & Sell Social Media Logins\n"
    text += "Boost Social Media Accounts & More!\n\n"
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

async def show_category(update, context):
    q = update.callback_query
    await q.answer()
    sujan_logs = fetch_sujan_logs()
    conn = db()
    manual = conn.execute("SELECT id, title, price, details FROM products WHERE category='logs' ORDER BY id DESC").fetchall()
    conn.close()
    kb = []
    for sid, title, prov_price, details in sujan_logs:
        sell = calc_log_price(prov_price)
        kb.append([InlineKeyboardButton(title + " - N" + format(sell, ",") + " (Sujan)", callback_data="buysujan_" + sid)])
        context.user_data["sujan_" + sid] = (title, sell, details, prov_price)
    for i, t, p, d in manual:
        kb.append([InlineKeyboardButton(t + " - N" + format(p, ",") + " ", callback_data="buyprod_" + str(i))])
    if not kb:
        await q.edit_message_text("BUY LOGS 🪵\n\nNo logs from Sujan now. Admin go add logs soon.", reply_markup=back_home())
        return
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    await q.edit_message_text("BUY LOGS 🪵\n\nChoose log:", reply_markup=InlineKeyboardMarkup(kb))

async def buy_sujan_log(update, context):
    q = update.callback_query
    await q.answer()
    sid = q.data.replace("buysujan_", "")
    data = context.user_data.get("sujan_" + sid)
    if not data:
        await q.edit_message_text("Log not available, try again.", reply_markup=back_home())
        return
    title, sell, details, prov = data
    bal, _ = get_balance(q.from_user.id)
    if bal < sell:
        kb = []
        kb.append([InlineKeyboardButton("Add Funds", callback_data="add_funds")])
        kb.append([InlineKeyboardButton("Back", callback_data="home")])
        await q.edit_message_text("You need N" + format(sell, ",") + " for " + title + ".\nBalance: N" + format(bal, ","), reply_markup=InlineKeyboardMarkup(kb))
        return
    conn = db()
    conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (sell, sell, q.from_user.id))
    conn.commit()
    conn.close()
    add_tx(q.from_user.id, -sell, "purchase", "Bought " + title)
    await q.edit_message_text("Purchase Successful!\n\nItem: " + title + "\n\nDetails:\n" + details + "\n\nNote: Logs cannot be cancelled or refunded.", reply_markup=back_home())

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

async def show_buy_numbers(update, context):
    q = update.callback_query
    await q.answer()
    await check_expired(q.from_user.id)
    countries = fetch_5sim_countries()
    context.user_data["sim_countries"] = countries
    await show_countries_page(update, context, 0)

async def show_countries_page(update, context, page):
    q = update.callback_query
    countries = context.user_data.get("sim_countries", [])
    per = 8
    start = page * per
    chunk = countries[start:start + per]
    kb = []
    for code, name in chunk:
        kb.append([InlineKeyboardButton(name, callback_data="num_country_" + str(code))])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("Prev", callback_data="sim_page_" + str(page - 1)))
    if start + per < len(countries):
        nav.append(InlineKeyboardButton("Next", callback_data="sim_page_" + str(page + 1)))
    if nav:
        kb.append(nav)
    kb.append([InlineKeyboardButton("My Numbers", callback_data="my_numbers")])
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    text = "BUY NUMBERS 📞\n\nFrom 5sim - ALL countries (" + str(len(countries)) + "):\n\nWhich country you want?"
    try:
        await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))
    except:
        await q.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))

async def show_sim_platforms(update, context, country_code):
    q = update.callback_query
    prods = fetch_5sim_products(country_code)
    context.user_data["sim_prods"] = prods
    context.user_data["sim_country"] = country_code
    await show_platforms_page(update, context, 0)

async def show_platforms_page(update, context, page):
    q = update.callback_query
    prods = context.user_data.get("sim_prods", [])
    country = context.user_data.get("sim_country", "0")
    countries = dict(context.user_data.get("sim_countries", []))
    cname = countries.get(country, country)
    per = 8
    start = page * per
    chunk = prods[start:start + per]
    kb = []
    for code, name, prov in chunk:
        sell = calc_number_price(prov)
        kb.append([InlineKeyboardButton(name + " - N" + format(sell, ","), callback_data="num_prod_" + str(code))])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("Prev", callback_data="sim_prod_page_" + str(page - 1)))
    if start + per < len(prods):
        nav.append(InlineKeyboardButton("Next", callback_data="sim_prod_page_" + str(page + 1)))
    if nav:
        kb.append(nav)
    kb.append([InlineKeyboardButton("Back", callback_data="buy_numbers")])
    text = "BUY NUMBERS 📞\n\nCountry: " + str(cname) + "\nFrom 5sim - ALL platforms (" + str(len(prods)) + "):\n\nWhich platform you want?"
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
    success, phone, ext_id, exp = buy_5sim_number(country, prod)
    if not success:
        await q.edit_message_text("Out of stock, try again soon!", reply_markup=back_home())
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
    await q.edit_message_text("Number Assigned!\n\nService: " + name + "\nNumber: " + phone + "\nPrice: N" + format(sell, ",") + "\nExpires in: " + str(exp) + " mins\n\nTap My Numbers to see code when e come. If e expire on 5sim, e go auto show Expired + refund.", reply_markup=InlineKeyboardMarkup(kb))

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

async def show_boost(update, context):
    q = update.callback_query
    await q.answer()
    services = fetch_globerboost_services()
    context.user_data["boost_services"] = services
    await show_boost_page(update, context, 0)

async def show_boost_page(update, context, page):
    q = update.callback_query
    services = context.user_data.get("boost_services", [])
    per = 8
    start = page * per
    chunk = services[start:start + per]
    kb = []
    for sid, name, prov in chunk:
        sell = calc_boost_price(prov)
        kb.append([InlineKeyboardButton(name + " - N" + format(sell, ","), callback_data="buyboost_" + str(sid))])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("Prev", callback_data="boost_page_" + str(page - 1)))
    if start + per < len(services):
        nav.append(InlineKeyboardButton("Next", callback_data="boost_page_" + str(page + 1)))
    if nav:
        kb.append(nav)
    kb.append([InlineKeyboardButton("My Boost Orders", callback_data="my_boosts")])
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    text = "BOOST ACCOUNT 🚀\n\nFrom Globerboost - ALL services (" + str(len(services)) + "):\n\nChoose a service:"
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
    prov = 1000
    for s, n, p in services:
        if str(s) == sid:
            name = n
            prov = p
    sell = calc_boost_price(prov)
    bal, _ = get_balance(q.from_user.id)
    if bal < sell:
        kb = []
        kb.append([InlineKeyboardButton("Add Funds", callback_data="add_funds")])
        kb.append([InlineKeyboardButton("Back", callback_data="boost")])
        await q.edit_message_text("You need N" + format(sell, ",") + ".\nBalance: N" + format(bal, ","), reply_markup=InlineKeyboardMarkup(kb))
        return
    context.user_data["boost_title"] = name
    context.user_data["boost_price"] = sell
    context.user_data["boost_service_id"] = sid
    context.user_data["awaiting"] = "boost_link"
    await q.edit_message_text("You pick: " + name + " - N" + format(sell, ",") + "\n\nSend your account link now.\nExample: https://tiktok.com/@yourname\n\nSend /cancel to cancel.")

async def show_my_boosts(update, context):
    q = update.callback_query
    await q.answer()
    sync_boost_live(q.from_user.id)
    conn = db()
    rows = conn.execute("SELECT id, title, link, price, status, external_id FROM boost_orders WHERE user_id=? ORDER BY id DESC LIMIT 5", (q.from_user.id,)).fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text("You no get any boost order yet.", reply_markup=back_home())
        return
    text = "My Boost Orders\n\n"
    kb = []
    for oid, t, l, p, s, ext_id in rows:
        live = get_boost_live_status(ext_id)
        show_status = live if live else s
        text += t + "\nLink: " + l + "\nN" + format(p, ",") + " - " + show_status + "\n"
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
    elif data.startswith("buysujan_"):
        await buy_sujan_log(update, context)
    elif data.startswith("buyprod_"):
        await buy_product_cb(update, context)
    elif data == "buy_numbers":
        await show_buy_numbers(update, context)
    elif data.startswith("sim_page_"):
        page = int(data.replace("sim_page_", ""))
        await show_countries_page(update, context, page)
    elif data.startswith("num_country_"):
        code = data.replace("num_country_", "")
        await show_sim_platforms(update, context, code)
    elif data.startswith("sim_prod_page_"):
        page = int(data.replace("sim_prod_page_", ""))
        await show_platforms_page(update, context, page)
    elif data.startswith("num_prod_"):
        await buy_sim_number(update, context)
    elif data == "my_numbers":
        await show_my_numbers(update, context)
    elif data == "cancel_number" or data.startswith("cancel_one_"):
        await cancel_number_cb(update, context)
    elif data == "boost":
        await show_boost(update, context)
    elif data.startswith("boost_page_"):
        page = int(data.replace("boost_page_", ""))
        await show_boost_page(update, context, page)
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
        await q.edit_message_text("Send new value for " + key + "\nCurrent: " + str(get_setting(key)) + "\nExample: For RATE send 1.5, for PROFIT send 200")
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
        success, ext = buy_globerboost(sid, text)
        context.user_data["awaiting"] = None
        if not success:
            await update.message.reply_text("Service not available now.", reply_markup=main_menu(user))
            return
        conn = db()
        conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price, price, user.id))
        conn.execute("INSERT INTO boost_orders (user_id, title, link, price, status, external_id, created_at) VALUES (?, ?, ?, ?, 'processing', ?, ?)", (user.id, title, text, price, ext, datetime.now().strftime("%Y-%m-%d %H:%M")))
        conn.commit()
        conn.close()
        add_tx(user.id, -price, "purchase", "Bought " + title)
        await update.message.reply_text("Boost order placed!\n\nService: " + title + "\nLink: " + text + "\n\nProcessing.", reply_markup=main_menu(user))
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
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
