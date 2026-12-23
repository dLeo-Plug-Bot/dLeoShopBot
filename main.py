import os
import sqlite3
import logging
import requests
import uuid
import time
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

# --- ALL API KEYS - FIXED TO READ ANY NAME YOU USE FOR RENDER ---
def get_env(*names):
    for n in names:
        v = os.getenv(n, "").strip()
        if v:
            return v
    return ""

BOT_TOKEN = get_env("BOT_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_TOKEN")
PAYSTACK_SECRET = get_env("PAYSTACK_SECRET_KEY", "PAYSTACK_SECRET", "PAYSTACK_KEY")
SUPER_ADMIN = get_env("SUPER_ADMIN_USERNAME", "SUPER_ADMIN", "ADMIN_USERNAME", "ADMIN").replace("@", "").lower().strip() or "hardesoy3"
DB = "shop.db"

BOOST_API_URL = get_env("BOOST_API_URL", "SUJAN_BOOST_API_URL", "BOOST_URL")
BOOST_API_KEY = get_env("BOOST_API_KEY", "SUJAN_BOOST_API_KEY", "BOOST_KEY")
NUMBERS_API_URL = get_env("NUMBERS_API_URL", "SUJAN_NUMBERS_API_URL", "NUMBERS_URL", "NUMBER_API_URL")
NUMBERS_API_KEY = get_env("NUMBERS_API_KEY", "SUJAN_NUMBERS_API_KEY", "NUMBERS_KEY", "NUMBER_API_KEY")
LOGS_SOURCE_URL = get_env("SUJAN_LOGS_API_URL", "LOGS_SOURCE_URL", "SUJAN_LOGS_URL", "LOGS_API_URL")
SUJAN_LOGS_API_KEY = get_env("SUJAN_LOGS_API_KEY", "LOGS_API_KEY", "SUJAN_API_KEY")

BOT_USERNAME = get_env("BOT_USERNAME", "TELEGRAM_BOT_USERNAME") or "TheLeoPlug"

def db():
    conn = sqlite3.connect(DB, check_same_thread=False)
    conn.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 0, spent INTEGER DEFAULT 0, ref_by INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS admins (username TEXT PRIMARY KEY, added_by TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT, title TEXT, price INTEGER, details TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS numbers (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, price INTEGER, country TEXT DEFAULT 'USA', service TEXT DEFAULT 'whatsapp')")
    conn.execute("CREATE TABLE IF NOT EXISTS boosts (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, price INTEGER, service_id TEXT DEFAULT '')")
    conn.execute("CREATE TABLE IF NOT EXISTS payments (ref TEXT PRIMARY KEY, user_id INTEGER, amount INTEGER, status TEXT DEFAULT 'pending')")
    conn.execute("CREATE TABLE IF NOT EXISTS transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER, type TEXT, note TEXT, created_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS number_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, number_title TEXT, phone TEXT, price INTEGER, status TEXT DEFAULT 'active', expires_at INTEGER, external_id TEXT, created_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS boost_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, link TEXT, price INTEGER, status TEXT DEFAULT 'processing', external_id TEXT, created_at TEXT)")
    conn.commit()
    return conn

def is_super_admin(username):
    return bool(username) and username.lower() == SUPER_ADMIN

def is_admin(username):
    if not username:
        return False
    if is_super_admin(username):
        return True
    conn = db()
    row = conn.execute("SELECT 1 FROM admins WHERE username=?", (username.lower(),)).fetchone()
    conn.close()
    return bool(row)

def get_user(user_id, ref_by=None):
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM users WHERE user_id=?", (user_id,))
    if not cur.fetchone():
        cur.execute("INSERT INTO users (user_id, ref_by) VALUES (?,?)", (user_id, ref_by))
        conn.commit()
        if ref_by and ref_by != user_id:
            cur.execute("UPDATE users SET balance = balance + 50 WHERE user_id=?", (ref_by,))
            conn.commit()
            add_tx(ref_by, 50, "funding", "Referral bonus - N50")
    conn.close()

def get_balance(user_id):
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT balance, spent FROM users WHERE user_id=?", (user_id,))
    r = cur.fetchone()
    conn.close()
    return (r[0], r[1]) if r else (0, 0)

def add_tx(user_id, amount, tx_type, note):
    conn = db()
    conn.execute("INSERT INTO transactions (user_id, amount, type, note, created_at) VALUES (?,?,?,?,?)", (user_id, amount, tx_type, note, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()

def now_ts():
    return int(time.time())

def external_boost_order(service_id, link):
    if not BOOST_API_URL or not BOOST_API_KEY:
        return True, "manual_" + uuid.uuid4().hex[:8]
    try:
        r = requests.post(BOOST_API_URL, headers={"Authorization": f"Bearer {BOOST_API_KEY}", "Content-Type": "application/json"}, json={"service": service_id, "link": link, "quantity": 1}, timeout=15)
        d = r.json()
        if d.get("status") or d.get("order"):
            return True, str(d.get("order") or d.get("id") or uuid.uuid4().hex[:8])
    except Exception as e:
        logger.error(f"boost ext: {e}")
    return False, None

def external_number_order(country="USA", service="whatsapp"):
    if not NUMBERS_API_URL or not NUMBERS_API_KEY:
        fake = f"+1 555 01{uuid.uuid4().hex[:4]}"
        return True, fake, "manual_" + uuid.uuid4().hex[:8], 15
    try:
        r = requests.get(NUMBERS_API_URL, params={"country": country, "service": service, "apikey": NUMBERS_API_KEY}, timeout=15)
        d = r.json()
        phone = d.get("phone") or d.get("number")
        if phone:
            return True, phone, str(d.get("id") or d.get("order_id") or uuid.uuid4().hex[:8]), int(d.get("expires_in", 15))
    except Exception as e:
        logger.error(f"number ext: {e}")
    return False, None, None, 0

def external_number_cancel(external_id):
    if not NUMBERS_API_URL or not NUMBERS_API_KEY or not external_id:
        return True
    try:
        requests.post(NUMBERS_API_URL + "/cancel", headers={"Authorization": f"Bearer {NUMBERS_API_KEY}"}, json={"id": external_id}, timeout=10)
    except:
        pass
    return True

def external_log_available():
    if not LOGS_SOURCE_URL:
        return True
    try:
        headers = {}
        if SUJAN_LOGS_API_KEY:
            headers = {"Authorization": f"Bearer {SUJAN_LOGS_API_KEY}"}
        r = requests.get(LOGS_SOURCE_URL, headers=headers, timeout=10)
        return r.status_code == 200
    except:
        return True

def main_menu(user):
    kb = [
        [InlineKeyboardButton("BUY LOGS 🪵", callback_data="cat_logs")],
        [InlineKeyboardButton("BUY NUMBERS 📞", callback_data="buy_numbers")],
        [InlineKeyboardButton("BOOST ACCOUNT 🚀", callback_data="boost")],
        [InlineKeyboardButton("Wallet 💰", callback_data="wallet"), InlineKeyboardButton("Profile 👤", callback_data="profile")],
        [InlineKeyboardButton("Referral 🎁", callback_data="referral"), InlineKeyboardButton("Help 🛠️", callback_data="help")],
    ]
    username = getattr(user, "username", None)
    if username and is_admin(username):
        kb.append([InlineKeyboardButton("Admin Panel", callback_data="admin")])
    kb.append([InlineKeyboardButton("Home", callback_data="home")])
    return InlineKeyboardMarkup(kb)

def back_home():
    return InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="home")], [InlineKeyboardButton("Home", callback_data="home")]])

def create_payment(user_id, amount_naira):
    amount_kobo = int(amount_naira) * 100
    ref = f"dleo_{user_id}_{uuid.uuid4().hex[:8]}"
    try:
        r = requests.post("https://api.paystack.co/transaction/initialize", headers={"Authorization": f"Bearer {PAYSTACK_SECRET}", "Content-Type": "application/json"}, json={"email": f"user{user_id}@dleoplug.com", "amount": amount_kobo, "reference": ref, "callback_url": f"https://t.me/{BOT_USERNAME}"}, timeout=15)
        data = r.json()
        if data.get("status"):
            conn = db()
            conn.execute("INSERT INTO payments (ref, user_id, amount) VALUES (?,?,?)", (ref, user_id, int(amount_naira)))
            conn.commit()
            conn.close()
            return ref, data["data"]["authorization_url"]
    except Exception as e:
        logger.error(e)
    return None, None

def verify_payment(ref):
    try:
        r = requests.get(f"https://api.paystack.co/transaction/verify/{ref}", headers={"Authorization": f"Bearer {PAYSTACK_SECRET}"}, timeout=15)
        data = r.json()
        return bool(data.get("status") and data["data"]["status"] == "success")
    except:
        return False

async def check_expired_numbers(user_id):
    conn = db()
    rows = conn.execute("SELECT id, price FROM number_orders WHERE user_id=? AND status='active' AND expires_at<?", (user_id, now_ts())).fetchall()
    for oid, price in rows:
        conn.execute("UPDATE number_orders SET status='expired' WHERE id=?", (oid,))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price, user_id))
        conn.commit()
        add_tx(user_id, price, "refund", "Refund - Number expired")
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
    await check_expired_numbers(user.id)
    bal, spent = get_balance(user.id)
    text = f"Welcome to DLEO PLUG!\n\nYour trusted plug for:\nVirtual Numbers + Instant Code\nBuy & Sell Social Media Logins\nBoost Social Media Accounts & More!\n\nYour ID: #{user.id}\nBalance: N{bal:,}\nTotal Spent: N{spent:,}\n\nChoose what you want to buy:"
    if update.message:
        await update.message.reply_text(text, reply_markup=main_menu(user), disable_web_page_preview=True)
    else:
        q = update.callback_query
        try:
            await q.edit_message_text(text, reply_markup=main_menu(user), disable_web_page_preview=True)
        except:
            await q.message.reply_text(text, reply_markup=main_menu(user), disable_web_page_preview=True)

async def home_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)

async def show_wallet(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    bal, spent = get_balance(q.from_user.id)
    text = f"Wallet\n\nBalance: N{bal:,}\nTotal Spent: N{spent:,}"
    kb = [[InlineKeyboardButton("Add Funds", callback_data="add_funds")], [InlineKeyboardButton("History", callback_data="history")], [InlineKeyboardButton("My Numbers", callback_data="my_numbers")], [InlineKeyboardButton("My Boost Orders", callback_data="my_boosts")], [InlineKeyboardButton("Back", callback_data="home")]]
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))

async def show_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
        sign = "+" if amt >= 0 else ""
        lines.append(f"{sign}N{amt:,} - {note} ({dt})")
    await q.edit_message_text("Funding History\n\n" + "\n".join(lines), reply_markup=back_home())

async def show_profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    bal, spent = get_balance(q.from_user.id)
    text = f"Profile\n\nID: #{q.from_user.id}\nUsername: @{q.from_user.username or 'N/A'}\nBalance: N{bal:,}\nTotal Spent: N{spent:,}"
    await q.edit_message_text(text, reply_markup=back_home())

async def show_referral(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    bot_user = (await context.bot.get_me()).username
    link = f"https://t.me/{bot_user}?start=ref_{q.from_user.id}"
    text = f"Referral\n\nShare your link and earn N50 for every person wey join:\n\n{link}"
    await q.edit_message_text(text, reply_markup=back_home())

async def show_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    text = "Help\n\n1. Tap Add Funds to add money\n2. Choose LOGS, NUMBERS, BOOST\n3. Pick item, confirm, e go deliver instantly"
    await q.edit_message_text(text, reply_markup=back_home())

async def show_category(update: Update, context: ContextTypes.DEFAULT_TYPE, category=None):
    q = update.callback_query
    await q.answer()
    if category is None:
        category = q.data.replace("cat_", "")
    titles = {"logs": "BUY LOGS 🪵"}
    title = titles.get(category, category.upper())
    conn = db()
    rows = conn.execute("SELECT id, title, price FROM products WHERE category=? ORDER BY id DESC", (category,)).fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text(f"{title}\n\nNo items added yet for {title}.\n\nTell us wetin you want — e.g. 'USA Bank Log' and Admin go add am.\n\nOr tap Home to try Numbers / Boost.", reply_markup=back_home())
        return
    kb = [[InlineKeyboardButton(f"{t} - N{p:,}", callback_data=f"buyprod_{i}")] for i, t, p in rows]
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    await q.edit_message_text(f"{title}\n\nChoose item:", reply_markup=InlineKeyboardMarkup(kb))

async def buy_product_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    pid = q.data.replace("buyprod_", "")
    conn = db()
    row = conn.execute("SELECT category, title, price, details FROM products WHERE id=?", (pid,)).fetchone()
    conn.close()
    if not row:
        await q.edit_message_text("Account not available, try again soon!", reply_markup=back_home())
        return
    category, title, price, details = row
    if not external_log_available():
        await q.edit_message_text("Account not available, try again soon!", reply_markup=back_home())
        return
    bal, _ = get_balance(q.from_user.id)
    if bal < price:
        kb = [[InlineKeyboardButton("Add Funds", callback_data="add_funds")], [InlineKeyboardButton("Back", callback_data="home")]]
        await q.edit_message_text(f"You need N{price:,} for {title}.\nYour balance: N{bal:,}\n\nAdd funds first.", reply_markup=InlineKeyboardMarkup(kb))
        return
    conn = db()
    conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price, price, q.from_user.id))
    conn.commit()
    conn.close()
    add_tx(q.from_user.id, -price, "purchase", f"Bought {title}")
    await q.edit_message_text(f"Purchase Successful!\n\nItem: {title}\n\nDetails:\n{details}\n\nThank you for shopping with DLEO PLUG", reply_markup=back_home())

async def show_buy_numbers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    await check_expired_numbers(q.from_user.id)
    conn = db()
    rows = conn.execute("SELECT id, title, price FROM numbers ORDER BY id DESC").fetchall()
    conn.close()
    if rows:
        kb = [[InlineKeyboardButton(f"{t} - N{p:,}", callback_data=f"buynum_{i}")] for i, t, p in rows]
        kb.append([InlineKeyboardButton("My Numbers", callback_data="my_numbers")])
        kb.append([InlineKeyboardButton("Back", callback_data="home")])
        await q.edit_message_text("BUY NUMBERS 📞\n\nChoose a number:", reply_markup=InlineKeyboardMarkup(kb))
        return
    kb = [
        [InlineKeyboardButton("USA 🇺🇸", callback_data="num_country_USA")],
        [InlineKeyboardButton("UK 🇬🇧", callback_data="num_country_UK")],
        [InlineKeyboardButton("Nigeria 🇳🇬", callback_data="num_country_Nigeria")],
        [InlineKeyboardButton("Canada 🇨🇦", callback_data="num_country_Canada")],
        [InlineKeyboardButton("Back", callback_data="home")]
    ]
    await q.edit_message_text("BUY NUMBERS 📞\n\nWhich country number you want?", reply_markup=InlineKeyboardMarkup(kb))

async def buy_num_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    num_id = q.data.replace("buynum_", "")
    conn = db()
    row = conn.execute("SELECT title, price, country, service FROM numbers WHERE id=?", (num_id,)).fetchone()
    conn.close()
    if not row:
        await q.edit_message_text("Out of stock, try again soon!", reply_markup=back_home())
        return
    title, price, country, service = row
    bal, _ = get_balance(q.from_user.id)
    if bal < price:
        kb = [[InlineKeyboardButton("Add Funds", callback_data="add_funds")], [InlineKeyboardButton("Back", callback_data="buy_numbers")]]
        await q.edit_message_text(f"You need N{price:,}.\nBalance: N{bal:,}", reply_markup=InlineKeyboardMarkup(kb))
        return
    success, phone, ext_id, exp_min = external_number_order(country, service)
    if not success:
        await q.edit_message_text("Out of stock, try again soon!", reply_markup=back_home())
        return
    conn = db()
    conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price, price, q.from_user.id))
    expires = now_ts() + (exp_min * 60 if exp_min else 15 * 60)
    conn.execute("INSERT INTO number_orders (user_id, number_title, phone, price, status, expires_at, external_id, created_at) VALUES (?,?,?,?, 'active', ?, ?, ?)", (q.from_user.id, title, phone, price, expires, ext_id, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()
    add_tx(q.from_user.id, -price, "purchase", f"Bought {title}")
    kb = [[InlineKeyboardButton("Cancel Number", callback_data="cancel_number")], [InlineKeyboardButton("My Numbers", callback_data="my_numbers")], [InlineKeyboardButton("Home", callback_data="home")]]
    await q.edit_message_text(f"Number Assigned!\n\nService: {title}\nNumber: {phone}\nExpires in: {exp_min or 15} mins\n\nUse it now. If e expire, you go get refund.", reply_markup=InlineKeyboardMarkup(kb))

async def show_my_numbers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    expired = await check_expired_numbers(q.from_user.id)
    conn = db()
    rows = conn.execute("SELECT id, number_title, phone, price, status, expires_at FROM number_orders WHERE user_id=? ORDER BY id DESC LIMIT 5", (q.from_user.id,)).fetchall()
    conn.close()
    if not rows:
        kb = [[InlineKeyboardButton("Order New Number", callback_data="buy_numbers")], [InlineKeyboardButton("Back", callback_data="home")]]
        await q.edit_message_text("You no get any number yet.", reply_markup=InlineKeyboardMarkup(kb))
        return
    text = "My Numbers\n\n"
    kb = []
    for oid, title, phone, price, status, exp in rows:
        mins_left = max(0, (exp - now_ts()) // 60)
        if status == "active":
            text += f"{title}\nNumber: {phone}\nStatus: Active - Expires in {mins_left} mins\n\n"
            kb.append([InlineKeyboardButton(f"Cancel {phone}", callback_data=f"cancel_one_{oid}")])
        elif status == "expired":
            text += f"{title}\nNumber: {phone}\nStatus: Expired - N{price:,} refunded\n\n"
        elif status == "cancelled":
            text += f"{title}\nNumber: {phone}\nStatus: Cancelled - N{price:,} refunded\n\n"
    if expired:
        text = "One of your numbers expired and was refunded.\n\n" + text
    kb.append([InlineKeyboardButton("Order New Number", callback_data="buy_numbers")])
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))

async def cancel_number_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    oid = None
    if q.data.startswith("cancel_one_"):
        oid = q.data.replace("cancel_one_", "")
    conn = db()
    if oid:
        row = conn.execute("SELECT price, external_id, status FROM number_orders WHERE id=? AND user_id=?", (oid, q.from_user.id)).fetchone()
    else:
        row2 = conn.execute("SELECT id, price, external_id, status FROM number_orders WHERE user_id=? AND status='active' ORDER BY id DESC LIMIT 1", (q.from_user.id,)).fetchone()
        if row2:
            oid = row2[0]
            row = (row2[1], row2[2], row2[3])
        else:
            row = None
    if not row or row[2] != "active":
        conn.close()
        await q.edit_message_text("No active number to cancel.", reply_markup=back_home())
        return
    price, ext_id, _ = row
    external_number_cancel(ext_id)
    conn.execute("UPDATE number_orders SET status='cancelled' WHERE id=?", (oid,))
    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price, q.from_user.id))
    conn.commit()
    conn.close()
    add_tx(q.from_user.id, price, "refund", "Refund - Number cancelled")
    bal, _ = get_balance(q.from_user.id)
    kb = [[InlineKeyboardButton("Order New Number", callback_data="buy_numbers")], [InlineKeyboardButton("Home", callback_data="home")]]
    await q.edit_message_text(f"Cancelled - N{price:,} refunded to your balance.\nNew Balance: N{bal:,}", reply_markup=InlineKeyboardMarkup(kb))

async def show_boost(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT id, title, price FROM boosts ORDER BY id DESC").fetchall()
    conn.close()
    if rows:
        kb = [[InlineKeyboardButton(f"{t} - N{p:,}", callback_data=f"buyboost_{i}")] for i, t, p in rows]
        kb.append([InlineKeyboardButton("My Boost Orders", callback_data="my_boosts")])
        kb.append([InlineKeyboardButton("Back", callback_data="home")])
        await q.edit_message_text("BOOST ACCOUNT 🚀\n\nChoose a service:", reply_markup=InlineKeyboardMarkup(kb))
        return
    kb = [
        [InlineKeyboardButton("TikTok", callback_data="boost_platform_TikTok")],
        [InlineKeyboardButton("Instagram", callback_data="boost_platform_Instagram")],
        [InlineKeyboardButton("YouTube", callback_data="boost_platform_YouTube")],
        [InlineKeyboardButton("Telegram", callback_data="boost_platform_Telegram")],
        [InlineKeyboardButton("Back", callback_data="home")]
    ]
    await q.edit_message_text("BOOST ACCOUNT 🚀\n\nWhich platform you want boost?", reply_markup=InlineKeyboardMarkup(kb))

async def buy_boost_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    bid = q.data.replace("buyboost_", "")
    conn = db()
    row = conn.execute("SELECT title, price, service_id FROM boosts WHERE id=?", (bid,)).fetchone()
    conn.close()
    if not row:
        await q.edit_message_text("Service is not available now, try again soon!", reply_markup=back_home())
        return
    title, price, service_id = row
    bal, _ = get_balance(q.from_user.id)
    if bal < price:
        kb = [[InlineKeyboardButton("Add Funds", callback_data="add_funds")], [InlineKeyboardButton("Back", callback_data="boost")]]
        await q.edit_message_text(f"You need N{price:,}.\nBalance: N{bal:,}", reply_markup=InlineKeyboardMarkup(kb))
        return
    context.user_data["boost_title"] = title
    context.user_data["boost_price"] = price
    context.user_data["boost_service_id"] = service_id
    context.user_data["awaiting"] = "boost_link"
    await q.edit_message_text(f"You pick: {title} - N{price:,}\n\nSend your account link now.\nExample: https://tiktok.com/@yourname\n\nSend /cancel to cancel.")

async def show_my_boosts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT title, link, price, status FROM boost_orders WHERE user_id=? ORDER BY id DESC LIMIT 5", (q.from_user.id,)).fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text("You no get any boost order yet.", reply_markup=back_home())
        return
    text = "My Boost Orders\n\n" + "\n".join([f"{t}\nLink: {l}\nN{p:,} - {s}\n" for t, l, p, s in rows])
    await q.edit_message_text(text, reply_markup=back_home())

async def check_pay_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    ref = context.user_data.get("pay_ref")
    if not ref:
        conn = db()
        row = conn.execute("SELECT ref FROM payments WHERE user_id=? AND status='pending' ORDER BY rowid DESC LIMIT 1", (q.from_user.id,)).fetchone()
        conn.close()
        ref = row[0] if row else None
    if not ref:
        await q.edit_message_text("No pending payment found. Try Add Funds again.", reply_markup=back_home())
        return
    if verify_payment(ref):
        conn = db()
        row = conn.execute("SELECT amount, status FROM payments WHERE ref=?", (ref,)).fetchone()
        if row and row[1] == "pending":
            conn.execute("UPDATE payments SET status='success' WHERE ref=?", (ref,))
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (row[0], q.from_user.id))
            conn.commit()
            bal, _ = get_balance(q.from_user.id)
            await q.edit_message_text(f"Payment Confirmed!\n\nN{row[0]:,} added.\nNew Balance: N{bal:,}", reply_markup=back_home())
            add_tx(q.from_user.id, row[0], "funding", "Funding via Paystack")
        else:
            await q.edit_message_text("This payment was already confirmed.", reply_markup=back_home())
        conn.close()
    else:
        kb = [[InlineKeyboardButton("Check Again", callback_data="check_pay")], [InlineKeyboardButton("Back", callback_data="home")]]
        await q.edit_message_text("Payment not confirmed yet. If you just paid, wait a few seconds and tap Check Again.", reply_markup=InlineKeyboardMarkup(kb))

async def show_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_admin(q.from_user.username):
        await q.answer("Not authorized", show_alert=True)
        return
    await q.answer()
    kb = [
        [InlineKeyboardButton("Add Log / Login", callback_data="admin_add_prod_logs")],
        [InlineKeyboardButton("Add Number", callback_data="admin_add_number")],
        [InlineKeyboardButton("Add Boost Service", callback_data="admin_add_boost")],
        [InlineKeyboardButton("View Products", callback_data="admin_view_products")],
        [InlineKeyboardButton("Manage Users / Balance", callback_data="manage_users")],
    ]
    if is_super_admin(q.from_user.username):
        kb.append([InlineKeyboardButton("Manage Admins", callback_data="manage_admins")])
    kb.append([InlineKeyboardButton("Back", callback_data="home")])
    await q.edit_message_text("Admin Panel\n\nOnly admins can see this.", reply_markup=InlineKeyboardMarkup(kb))

async def manage_admins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_super_admin(q.from_user.username):
        await q.answer("Only Super Admin", show_alert=True)
        return
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT username FROM admins").fetchall()
    conn.close()
    text = "Manage Admins\n\nSuper Admin: @hardesoy3 (permanent)\n\nOther Admins:\n"
    text += "\n".join([f"@{r[0]}" for r in rows]) if rows else "None yet"
    kb = [[InlineKeyboardButton("Add Admin", callback_data="add_admin")], [InlineKeyboardButton("Remove Admin", callback_data="remove_admin")], [InlineKeyboardButton("Back", callback_data="admin")]]
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))

async def manage_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_admin(q.from_user.username):
        await q.answer("Not authorized", show_alert=True)
        return
    await q.answer()
    kb = [
        [InlineKeyboardButton("Add Balance", callback_data="add_balance")],
        [InlineKeyboardButton("Subtract Balance", callback_data="remove_balance")],
        [InlineKeyboardButton("Edit / Set Balance", callback_data="edit_balance")],
        [InlineKeyboardButton("Check Balance", callback_data="check_balance")],
        [InlineKeyboardButton("Back", callback_data="admin")]
    ]
    await q.edit_message_text("Manage Users\n\nYou fit Add, Subtract, or Edit any user balance.", reply_markup=InlineKeyboardMarkup(kb))

async def admin_view_products(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT category, title, price FROM products ORDER BY id DESC LIMIT 20").fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text("No products yet.", reply_markup=back_home())
        return
    text = "Your Products:\n\n" + "\n".join([f"[{c}] {t} - N{p:,}" for c, t, p in rows])
    await q.edit_message_text(text, reply_markup=back_home())

async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    data = q.data
    if data == "home":
        await home_cb(update, context)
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
    elif data in ("cat_logs",):
        await show_category(update, context)
    elif data.startswith("buyprod_"):
        await buy_product_cb(update, context)
    elif data == "buy_numbers":
        await show_buy_numbers(update, context)
    elif data.startswith("buynum_"):
        await buy_num_cb(update, context)
    elif data == "my_numbers":
        await show_my_numbers(update, context)
    elif data == "cancel_number" or data.startswith("cancel_one_"):
        await cancel_number_cb(update, context)
    elif data == "boost":
        await show_boost(update, context)
    elif data.startswith("buyboost_"):
        await buy_boost_cb(update, context)
    elif data == "my_boosts":
        await show_my_boosts(update, context)
    elif data == "check_pay":
        await check_pay_cb(update, context)
    elif data == "admin":
        await show_admin(update, context)
    elif data == "manage_admins":
        await manage_admins(update, context)
    elif data == "manage_users":
        await manage_users(update, context)
    elif data == "admin_view_products":
        await admin_view_products(update, context)
    elif data.startswith("num_country_"):
        country = data.replace("num_country_", "")
        context.user_data["num_country"] = country
        kb = [
            [InlineKeyboardButton("WhatsApp", callback_data="num_service_whatsapp")],
            [InlineKeyboardButton("Telegram", callback_data="num_service_telegram")],
            [InlineKeyboardButton("Gmail", callback_data="num_service_gmail")],
            [InlineKeyboardButton("Back", callback_data="buy_numbers")]
        ]
        await q.edit_message_text(f"Country: {country}\n\nWhich platform you want the number for?", reply_markup=InlineKeyboardMarkup(kb))
    elif data.startswith("num_service_"):
        service = data.replace("num_service_", "")
        country = context.user_data.get("num_country", "USA")
        await q.edit_message_text(f"You pick: {country} number for {service}.\n\nAdmin go add price soon. For now, tap My Numbers to see your active numbers.", reply_markup=back_home())
    elif data.startswith("boost_platform_"):
        platform = data.replace("boost_platform_", "")
        await q.edit_message_text(f"You pick Boost for {platform}.\n\nSend your {platform} link now, and tell us how many followers / likes you want.\nExample: https://tiktok.com/@yourname - 1k followers", reply_markup=back_home())
    elif data == "add_funds":
        context.user_data["awaiting"] = "add_funds_amount"
        await q.answer()
        await q.edit_message_text("How much do you want to add?\nExample: 1000\n\nMinimum: N100\n\nSend /cancel to cancel.", reply_markup=back_home())
    elif data in ("admin_add_prod_logs",):
        if not is_admin(q.from_user.username):
            await q.answer("Not authorized", show_alert=True)
            return
        cat = data.replace("admin_add_prod_", "")
        context.user_data["prod_cat"] = cat
        context.user_data["awaiting"] = "prod_title"
        await q.answer()
        await q.edit_message_text(f"Send Product Title for {cat.upper()}.\nExample: USA Bank Log")
    elif data == "admin_add_number":
        if not is_admin(q.from_user.username):
            await q.answer("Not authorized", show_alert=True)
            return
        context.user_data["awaiting"] = "num_title"
        await q.answer()
        await q.edit_message_text("Send Number Title. Example: USA Number")
    elif data == "admin_add_boost":
        if not is_admin(q.from_user.username):
            await q.answer("Not authorized", show_alert=True)
            return
        context.user_data["awaiting"] = "boost_title"
        await q.answer()
        await q.edit_message_text("Send Boost Title. Example: TikTok Followers 1k")
    elif data == "add_admin":
        if not is_super_admin(q.from_user.username):
            await q.answer("Only Super Admin", show_alert=True)
            return
        context.user_data["awaiting"] = "add_admin"
        await q.answer()
        await q.edit_message_text("Send the username to make admin.\nExample: @someone")
    elif data == "remove_admin":
        if not is_super_admin(q.from_user.username):
            await q.answer("Only Super Admin", show_alert=True)
            return
        context.user_data["awaiting"] = "remove_admin"
        await q.answer()
        await q.edit_message_text("Send the username to remove from admin.\nExample: @someone")
    elif data == "add_balance":
        if not is_admin(q.from_user.username):
            await q.answer("Not authorized", show_alert=True)
            return
        context.user_data["awaiting"] = "add_bal_id"
        await q.answer()
        await q.edit_message_text("Send User ID to ADD balance to.\nExample: 7931919532")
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
        await q.edit_message_text("Send User ID to EDIT / SET balance for.")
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
            await update.message.reply_text("Please send a number only. Example: 1000")
            return
        if amount < 100:
            await update.message.reply_text("Minimum is N100. Try again.")
            return
        ref, url = create_payment(user.id, amount)
        if not url:
            await update.message.reply_text("Payment link could not be created now. Try again in a minute.")
            context.user_data["awaiting"] = None
            return
        context.user_data["pay_ref"] = ref
        context.user_data["awaiting"] = None
        kb = [[InlineKeyboardButton("Pay Now", url=url)], [InlineKeyboardButton("I Have Paid - Check Payment", callback_data="check_pay")], [InlineKeyboardButton("Back", callback_data="home")]]
        await update.message.reply_text(f"To add N{amount:,}, tap Pay Now to complete your payment.\n\nAfter you pay, tap 'I Have Paid' to confirm.", reply_markup=InlineKeyboardMarkup(kb))
        return

    if awaiting == "boost_link":
        if not text.startswith("http"):
            await update.message.reply_text("Send a valid link starting with https://")
            return
        title = context.user_data.get("boost_title")
        price = context.user_data.get("boost_price")
        service_id = context.user_data.get("boost_service_id", "")
        success, ext_id = external_boost_order(service_id, text)
        context.user_data["awaiting"] = None
        if not success:
            await update.message.reply_text("Service is not available now, try again soon!", reply_markup=main_menu(user))
            return
        conn = db()
        conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price, price, user.id))
        conn.execute("INSERT INTO boost_orders (user_id, title, link, price, status, external_id, created_at) VALUES (?,?,?,?, 'processing', ?, ?)", (user.id, title, text, price, ext_id, datetime.now().strftime("%Y-%m-%d %H:%M")))
        conn.commit()
        conn.close()
        add_tx(user.id, -price, "purchase", f"Bought {title}")
        await update.message.reply_text(f"Boost order placed!\n\nService: {title}\nLink: {text}\n\nYour order is processing.", reply_markup=main_menu(user))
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
            await update.message.reply_text("Send price as number only.")
            return
        context.user_data["prod_price"] = price
        context.user_data["awaiting"] = "prod_details"
        await update.message.reply_text("Send Product Details / Login Details")
        return
    if awaiting == "prod_details":
        conn = db()
        conn.execute("INSERT INTO products (category, title, price, details) VALUES (?,?,?,?)", (context.user_data.get("prod_cat", "logs"), context.user_data.get("prod_title"), context.user_data.get("prod_price"), text))
        conn.commit()
        conn.close()
        title = context.user_data.get("prod_title")
        context.user_data["awaiting"] = None
        await update.message.reply_text(f"Product added: {title}", reply_markup=main_menu(user))
        return

    if awaiting == "num_title":
        context.user_data["num_title"] = text
        context.user_data["awaiting"] = "num_price"
        await update.message.reply_text("Send Price. Example: 1500")
        return
    if awaiting == "num_price":
        try:
            price = int(text)
        except:
            await update.message.reply_text("Send price as number.")
            return
        conn = db()
        conn.execute("INSERT INTO numbers (title, price) VALUES (?,?)", (context.user_data.get("num_title"), price))
        conn.commit()
        conn.close()
        title = context.user_data.get("num_title")
        context.user_data["awaiting"] = None
        await update.message.reply_text(f"Number added: {title}", reply_markup=main_menu(user))
        return

    if awaiting == "boost_title":
        context.user_data["boost_title_admin"] = text
        context.user_data["awaiting"] = "boost_price"
        await update.message.reply_text("Send Price. Example: 3000")
        return
    if awaiting == "boost_price":
        try:
            price = int(text)
        except:
            await update.message.reply_text("Send price as number.")
            return
        conn = db()
        conn.execute("INSERT INTO boosts (title, price) VALUES (?,?)", (context.user_data.get("boost_title_admin"), price))
        conn.commit()
        conn.close()
        title = context.user_data.get("boost_title_admin")
        context.user_data["awaiting"] = None
        await update.message.reply_text(f"Boost service added: {title}", reply_markup=main_menu(user))
        return

    if awaiting == "add_admin":
        username = text.replace("@", "").strip().lower()
        if is_super_admin(username):
            await update.message.reply_text("That one na already Super Admin.")
            context.user_data["awaiting"] = None
            return
        conn = db()
        conn.execute("INSERT OR IGNORE INTO admins (username, added_by) VALUES (?,?)", (username, SUPER_ADMIN))
        conn.commit()
        conn.close()
        context.user_data["awaiting"] = None
        await update.message.reply_text(f"@{username} don become admin.", reply_markup=main_menu(user))
        return
    if awaiting == "remove_admin":
        username = text.replace("@", "").strip().lower()
        if is_super_admin(username):
            await update.message.reply_text("You no fit remove Super Admin @hardesoy3. E permanent.")
            context.user_data["awaiting"] = None
            return
        conn = db()
        conn.execute("DELETE FROM admins WHERE username=?", (username,))
        conn.commit()
        conn.close()
        context.user_data["awaiting"] = None
        await update.message.reply_text(f"@{username} don comot for admin.", reply_markup=main_menu(user))
        return

    if awaiting == "add_bal_id":
        try:
            uid = int(text)
        except:
            await update.message.reply_text("Send ID as number only.")
            return
        context.user_data["target_id"] = uid
        get_user(uid)
        bal, _ = get_balance(uid)
        context.user_data["awaiting"] = "add_bal_amount"
        await update.message.reply_text(f"User {uid}\nCurrent: N{bal:,}\n\nHow much to ADD?\nExample: 5000")
        return
    if awaiting == "add_bal_amount":
        try:
            amount = int(text)
        except:
            await update.message.reply_text("Send amount as number only.")
            return
        context.user_data["bal_amount"] = amount
        context.user_data["awaiting"] = "add_bal_reason"
        await update.message.reply_text("Wetin be the reason? This go show for user history.\nExample: Refund for failed order")
        return
    if awaiting == "add_bal_reason":
        uid = context.user_data["target_id"]
        amount = context.user_data["bal_amount"]
        conn = db()
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, uid))
        conn.commit()
        conn.close()
        add_tx(uid, amount, "funding", f"Admin adjustment: {text}")
        bal, _ = get_balance(uid)
        context.user_data["awaiting"] = None
        await update.message.reply_text(f"Added N{amount:,} to user {uid}\nReason: {text}\nNew Balance: N{bal:,}\n\nUser go see am for History.", reply_markup=main_menu(user))
        return

    if awaiting == "remove_bal_id":
        try:
            uid = int(text)
        except:
            await update.message.reply_text("Send ID as number only.")
            return
        context.user_data["target_id"] = uid
        get_user(uid)
        bal, _ = get_balance(uid)
        context.user_data["awaiting"] = "remove_bal_amount"
        await update.message.reply_text(f"User {uid}\nCurrent: N{bal:,}\n\nHow much to SUBTRACT?")
        return
    if awaiting == "remove_bal_amount":
        try:
            amount = int(text)
        except:
            await update.message.reply_text("Send amount as number only.")
            return
        context.user_data["bal_amount"] = amount
        context.user_data["awaiting"] = "remove_bal_reason"
        await update.message.reply_text("Wetin be the reason? This go show for user history.")
        return
    if awaiting == "remove_bal_reason":
        uid = context.user_data["target_id"]
        amount = context.user_data["bal_amount"]
        conn = db()
        conn.execute("UPDATE users SET balance = MAX(balance - ?, 0) WHERE user_id=?", (amount, uid))
        conn.commit()
        conn.close()
        add_tx(uid, -amount, "admin_adjust", f"Admin adjustment: {text}")
        bal, _ = get_balance(uid)
        context.user_data["awaiting"] = None
        await update.message.reply_text(f"Subtracted N{amount:,} from user {uid}\nReason: {text}\nNew Balance: N{bal:,}", reply_markup=main_menu(user))
        return

    if awaiting == "edit_bal_id":
        try:
            uid = int(text)
        except:
            await update.message.reply_text("Send ID as number only.")
            return
        context.user_data["target_id"] = uid
        get_user(uid)
        bal, _ = get_balance(uid)
        context.user_data["awaiting"] = "edit_bal_amount"
        await update.message.reply_text(f"User {uid}\nCurrent: N{bal:,}\n\nWhat should the NEW balance be?\nExample: 10000")
        return
    if awaiting == "edit_bal_amount":
        try:
            new_bal = int(text)
        except:
            await update.message.reply_text("Send amount as number only.")
            return
        context.user_data["bal_amount"] = new_bal
        context.user_data["awaiting"] = "edit_bal_reason"
        await update.message.reply_text("Wetin be the reason? This go show for user history.")
        return
    if awaiting == "edit_bal_reason":
        uid = context.user_data["target_id"]
        new_bal = context.user_data["bal_amount"]
        old_bal, _ = get_balance(uid)
        conn = db()
        conn.execute("UPDATE users SET balance=? WHERE user_id=?", (new_bal, uid))
        conn.commit()
        conn.close()
        diff = new_bal - old_bal
        add_tx(uid, diff, "funding" if diff >= 0 else "admin_adjust", f"Admin adjustment: {text} (Balance set to N{new_bal:,})")
        context.user_data["awaiting"] = None
        await update.message.reply_text(f"Balance for user {uid} don set to N{new_bal:,}\nReason: {text}", reply_markup=main_menu(user))
        return

    if awaiting == "check_bal_id":
        try:
            uid = int(text)
        except:
            await update.message.reply_text("Send ID as number only.")
            return
        bal, spent = get_balance(uid)
        context.user_data["awaiting"] = None
        await update.message.reply_text(f"User: {uid}\nBalance: N{bal:,}\nTotal Spent: N{spent:,}", reply_markup=main_menu(user))
        return

    await update.message.reply_text("Tap a button to continue.", reply_markup=main_menu(user))

async def cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["awaiting"] = None
    await update.message.reply_text("Cancelled.", reply_markup=main_menu(update.effective_user))

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.error(f"Error: {context.error}")

def main():
    if not BOT_TOKEN:
        print("ERROR: BOT_TOKEN not set")
        return
    db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("cancel", cancel_cmd))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    app.add_error_handler(error_handler)
    print("Bot starting...")
    Thread(target=run_web, daemon=True).start()
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
