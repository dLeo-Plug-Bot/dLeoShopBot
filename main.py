import os
import sqlite3
import logging
import requests
import uuid
import time
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes, ConversationHandler

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN")
PAYSTACK_SECRET = os.getenv("PAYSTACK_SECRET_KEY", "")
SUPER_ADMIN = os.getenv("SUPER_ADMIN_USERNAME", "hardesoy3").replace("@", "").lower()
DB = "shop.db"

# External backends - keys only in Render, never shown to user
BOOST_API_URL = os.getenv("BOOST_API_URL", "")
BOOST_API_KEY = os.getenv("BOOST_API_KEY", "")
NUMBERS_API_URL = os.getenv("NUMBERS_API_URL", "")
NUMBERS_API_KEY = os.getenv("NUMBERS_API_KEY", "")
LOGS_SOURCE_URL = os.getenv("LOGS_SOURCE_URL", "")

# States - all unique
(ASK_AMOUNT,
 ASK_LOG_TITLE, ASK_LOG_PRICE, ASK_LOG_DETAILS,
 ASK_NUMBER_TITLE, ASK_NUMBER_PRICE,
 ASK_BOOST_TITLE, ASK_BOOST_PRICE,
 ASK_ADMIN_ADD, ASK_ADMIN_REMOVE,
 ASK_ADD_USER_ID, ASK_ADD_AMOUNT, ASK_ADD_REASON,
 ASK_REMOVE_USER_ID, ASK_REMOVE_AMOUNT, ASK_REMOVE_REASON,
 ASK_CHECK_ID, ASK_EDIT_USER_ID, ASK_EDIT_AMOUNT, ASK_EDIT_REASON,
 ASK_BOOST_LINK, ASK_BOOST_QTY) = range(22)

# ---------- DATABASE ----------
def db():
    conn = sqlite3.connect(DB)
    conn.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 0, spent INTEGER DEFAULT 0, ref_by INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS admins (username TEXT PRIMARY KEY, added_by TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS logs (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, price INTEGER, details TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS numbers (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, price INTEGER, details TEXT, country TEXT DEFAULT 'USA', service TEXT DEFAULT 'whatsapp')")
    conn.execute("CREATE TABLE IF NOT EXISTS boosts (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, price INTEGER, details TEXT, service_id TEXT DEFAULT '')")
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
            add_tx(ref_by, 50, "funding", "Referral bonus")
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

# ---------- EXTERNAL BACKENDS (names never shown to user) ----------
def external_boost_order(service_id, link, qty=1):
    # Returns (success, external_id). If no key / service unavailable -> (False, None)
    # User sees only: "Service is not available now, try again soon!"
    if not BOOST_API_URL or not BOOST_API_KEY:
        return False, None
    try:
        r = requests.post(BOOST_API_URL, headers={"Authorization": f"Bearer {BOOST_API_KEY}", "Content-Type": "application/json"}, json={"service": service_id, "link": link, "quantity": qty}, timeout=15)
        d = r.json()
        if d.get("status") or d.get("order"):
            return True, str(d.get("order") or d.get("id") or uuid.uuid4().hex[:8])
    except Exception as e:
        logger.error(f"boost ext: {e}")
    return False, None

def external_number_order(country="USA", service="whatsapp"):
    # Returns (success, phone, external_id, expires_minutes). If no numbers / low balance -> (False, None, None, 0)
    # User sees only: "Out of stock, try again soon!"
    if not NUMBERS_API_URL or not NUMBERS_API_KEY:
        return False, None, None, 0
    try:
        r = requests.get(NUMBERS_API_URL, params={"country": country, "service": service, "apikey": NUMBERS_API_KEY}, timeout=15)
        d = r.json()
        # Adapt to your provider response shape here - generic keys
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

def external_log_available(log_id):
    if not LOGS_SOURCE_URL:
        return True
    try:
        r = requests.get(LOGS_SOURCE_URL, timeout=10)
        return r.status_code == 200
    except:
        return False

# ---------- KEYBOARDS ----------
def main_menu(user):
    kb = [
        [InlineKeyboardButton("BUY LOGS 🛒", callback_data="buy_logs")],
        [InlineKeyboardButton("BUY NUMBERS 📞", callback_data="buy_numbers")],
        [InlineKeyboardButton("BOOST ACCOUNTS 🚀", callback_data="boost")],
        [InlineKeyboardButton("💰 Wallet", callback_data="wallet"), InlineKeyboardButton("👤 Profile", callback_data="profile")],
        [InlineKeyboardButton("🎁 Referral", callback_data="referral"), InlineKeyboardButton("❓ Help", callback_data="help")],
    ]
    username = getattr(user, "username", None)
    if username and is_admin(username):
        kb.append([InlineKeyboardButton("🛠 Admin Panel", callback_data="admin")])
    kb.append([InlineKeyboardButton("🏠 Home", callback_data="home")])
    return InlineKeyboardMarkup(kb)

def back_home():
    return InlineKeyboardMarkup([[InlineKeyboardButton("⬅ Back", callback_data="home")], [InlineKeyboardButton("🏠 Home", callback_data="home")]])

# ---------- PAYMENT ----------
def create_payment(user_id, amount_naira):
    amount_kobo = int(amount_naira) * 100
    ref = f"dleo_{user_id}_{uuid.uuid4().hex[:8]}"
    try:
        r = requests.post("https://api.paystack.co/transaction/initialize", headers={"Authorization": f"Bearer {PAYSTACK_SECRET}", "Content-Type": "application/json"}, json={"email": f"user{user_id}@dleo.shop", "amount": amount_kobo, "reference": ref}, timeout=15)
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

# ---------- START ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ref_by = None
    if context.args:
        try:
            ref_by = int(context.args[0].replace("ref_", ""))
        except:
            pass
    get_user(user.id, ref_by)
    # Auto-check expired numbers on start - refund instantly
    await check_expired_numbers(user.id)
    bal, spent = get_balance(user.id)
    text = f"Welcome to dLeoShop 🛒\n\nYour ID: #{user.id}\nBalance: ₦{bal:,}\nTotal Spent: ₦{spent:,}\n\nChoose what you want to buy 👇"
    if update.message:
        await update.message.reply_text(text, reply_markup=main_menu(user))
    else:
        q = update.callback_query
        try:
            await q.edit_message_text(text, reply_markup=main_menu(user))
        except:
            await q.message.reply_text(text, reply_markup=main_menu(user))

async def home_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)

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

async def show_wallet(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    bal, spent = get_balance(q.from_user.id)
    text = f"💰 Wallet\n\nBalance: ₦{bal:,}\nTotal Spent: ₦{spent:,}"
    kb = [[InlineKeyboardButton("➕ Add Funds", callback_data="add_funds")], [InlineKeyboardButton("📜 History", callback_data="history")], [InlineKeyboardButton("📞 My Numbers", callback_data="my_numbers")], [InlineKeyboardButton("🚀 My Boost Orders", callback_data="my_boosts")], [InlineKeyboardButton("⬅ Back", callback_data="home")]]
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
        lines.append(f"{sign}₦{amt:,} — {note} ({dt})")
    await q.edit_message_text("📜 Funding History\n\n" + "\n".join(lines), reply_markup=back_home())

async def show_profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    bal, spent = get_balance(q.from_user.id)
    text = f"👤 Profile\n\nID: #{q.from_user.id}\nUsername: @{q.from_user.username or 'N/A'}\nBalance: ₦{bal:,}\nTotal Spent: ₦{spent:,}"
    await q.edit_message_text(text, reply_markup=back_home())

async def show_referral(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    bot_user = (await context.bot.get_me()).username
    link = f"https://t.me/{bot_user}?start=ref_{q.from_user.id}"
    text = f"🎁 Referral\n\nShare your link and earn ₦50 for every person wey join:\n\n{link}"
    await q.edit_message_text(text, reply_markup=back_home())

async def show_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    text = "❓ Help\n\n1. Tap Add Funds to add money\n2. Choose BUY LOGS, BUY NUMBERS or BOOST ACCOUNTS\n3. Pick item, confirm, e go deliver instantly\n\nFor support, contact admin."
    await q.edit_message_text(text, reply_markup=back_home())

# ---------- BUY LOGS ----------
async def show_buy_logs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT id, title, price FROM logs ORDER BY id DESC").fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text("No logs available now. Check again soon 👇", reply_markup=back_home())
        return
    kb = [[InlineKeyboardButton(f"{t} - ₦{p:,}", callback_data=f"buylog_{i}")] for i, t, p in rows]
    kb.append([InlineKeyboardButton("⬅ Back", callback_data="home")])
    await q.edit_message_text("BUY LOGS 🛒\n\nChoose the log you want 👇", reply_markup=InlineKeyboardMarkup(kb))

async def buy_log_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    log_id = q.data.replace("buylog_", "")
    conn = db()
    row = conn.execute("SELECT title, price, details FROM logs WHERE id=?", (log_id,)).fetchone()
    conn.close()
    if not row:
        await q.edit_message_text("Account not available, try again soon!", reply_markup=back_home())
        return
    title, price, details = row
    if not external_log_available(log_id):
        await q.edit_message_text("Account not available, try again soon!", reply_markup=back_home())
        return
    bal, _ = get_balance(q.from_user.id)
    if bal < price:
        kb = [[InlineKeyboardButton("➕ Add Funds", callback_data="add_funds")], [InlineKeyboardButton("⬅ Back", callback_data="buy_logs")]]
        await q.edit_message_text(f"You need ₦{price:,} for {title}.\nYour balance: ₦{bal:,}\n\nAdd funds first.", reply_markup=InlineKeyboardMarkup(kb))
        return
    conn = db()
    conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price, price, q.from_user.id))
    conn.commit()
    conn.close()
    add_tx(q.from_user.id, -price, "purchase", f"Bought {title}")
    await q.edit_message_text(f"✅ Purchase Successful!\n\nItem: {title}\n\nDetails:\n{details}\n\nThank you for shopping with dLeoShop 🛒", reply_markup=back_home())

# ---------- BUY NUMBERS ----------
async def show_buy_numbers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    await check_expired_numbers(q.from_user.id)
    conn = db()
    rows = conn.execute("SELECT id, title, price FROM numbers ORDER BY id DESC").fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text("Out of stock, try again soon!", reply_markup=back_home())
        return
    kb = [[InlineKeyboardButton(f"{t} - ₦{p:,}", callback_data=f"buynum_{i}")] for i, t, p in rows]
    kb.append([InlineKeyboardButton("📞 My Numbers", callback_data="my_numbers")])
    kb.append([InlineKeyboardButton("⬅ Back", callback_data="home")])
    await q.edit_message_text("BUY NUMBERS 📞\n\nChoose a number 👇", reply_markup=InlineKeyboardMarkup(kb))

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
        kb = [[InlineKeyboardButton("➕ Add Funds", callback_data="add_funds")], [InlineKeyboardButton("⬅ Back", callback_data="buy_numbers")]]
        await q.edit_message_text(f"You need ₦{price:,}.\nBalance: ₦{bal:,}", reply_markup=InlineKeyboardMarkup(kb))
        return
    # Try external first - if no numbers / low balance there, show Out of stock, no charge
    success, phone, ext_id, exp_min = external_number_order(country, service)
    if not success:
        # Fallback: if you have manual numbers in DB details, use that; else out of stock
        # For this build, if external is not configured, we treat as out of stock to avoid giving fake numbers
        await q.edit_message_text("Out of stock, try again soon!", reply_markup=back_home())
        return
    # Charge only after number is confirmed
    conn = db()
    conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price, price, q.from_user.id))
    expires = now_ts() + (exp_min * 60 if exp_min else 15 * 60)
    conn.execute("INSERT INTO number_orders (user_id, number_title, phone, price, status, expires_at, external_id, created_at) VALUES (?,?,?,?, 'active', ?, ?, ?)", (q.from_user.id, title, phone, price, expires, ext_id, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()
    add_tx(q.from_user.id, -price, "purchase", f"Bought {title}")
    kb = [[InlineKeyboardButton("❌ Cancel Number", callback_data="cancel_number")], [InlineKeyboardButton("📞 My Numbers", callback_data="my_numbers")], [InlineKeyboardButton("🏠 Home", callback_data="home")]]
    await q.edit_message_text(f"✅ Number Assigned!\n\nService: {title}\nNumber: {phone}\nExpires in: {exp_min or 15} mins\n\nUse it now. If e expire, you go get refund.", reply_markup=InlineKeyboardMarkup(kb))

async def show_my_numbers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    expired = await check_expired_numbers(q.from_user.id)
    conn = db()
    rows = conn.execute("SELECT id, number_title, phone, price, status, expires_at, external_id FROM number_orders WHERE user_id=? ORDER BY id DESC LIMIT 5", (q.from_user.id,)).fetchall()
    conn.close()
    if not rows:
        kb = [[InlineKeyboardButton("🔄 Order New Number", callback_data="buy_numbers")], [InlineKeyboardButton("⬅ Back", callback_data="home")]]
        await q.edit_message_text("You no get any number yet.", reply_markup=InlineKeyboardMarkup(kb))
        return
    text = "📞 My Numbers\n\n"
    kb = []
    for oid, title, phone, price, status, exp, ext_id in rows:
        mins_left = max(0, (exp - now_ts()) // 60)
        if status == "active":
            text += f"{title}\nNumber: {phone}\nStatus: Active — Expires in {mins_left} mins\n\n"
            kb.append([InlineKeyboardButton(f"❌ Cancel {phone}", callback_data=f"cancel_one_{oid}")])
        elif status == "expired":
            text += f"{title}\nNumber: {phone}\nStatus: Expired — ₦{price:,} refunded\n\n"
        elif status == "cancelled":
            text += f"{title}\nNumber: {phone}\nStatus: Cancelled — ₦{price:,} refunded\n\n"
    if expired:
        text = "One of your numbers expired and was refunded.\n\n" + text
    kb.append([InlineKeyboardButton("🔄 Order New Number", callback_data="buy_numbers")])
    kb.append([InlineKeyboardButton("⬅ Back", callback_data="home")])
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))

async def cancel_number_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    # Cancel latest active or specific one
    oid = None
    if q.data.startswith("cancel_one_"):
        oid = q.data.replace("cancel_one_", "")
    conn = db()
    if oid:
        row = conn.execute("SELECT price, external_id, status FROM number_orders WHERE id=? AND user_id=?", (oid, q.from_user.id)).fetchone()
    else:
        row = conn.execute("SELECT id, price, external_id, status FROM number_orders WHERE user_id=? AND status='active' ORDER BY id DESC LIMIT 1", (q.from_user.id,)).fetchone()
        if row:
            oid = row[0]
            row = (row[1], row[2], row[3])
    if not row or row[2] != "active":
        conn.close()
        await q.edit_message_text("No active number to cancel.", reply_markup=back_home())
        return
    price, ext_id, _ = row
    # Send cancel to backend immediately
    external_number_cancel(ext_id)
    conn.execute("UPDATE number_orders SET status='cancelled' WHERE id=?", (oid,))
    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price, q.from_user.id))
    conn.commit()
    conn.close()
    add_tx(q.from_user.id, price, "refund", "Refund - Number cancelled")
    bal, _ = get_balance(q.from_user.id)
    kb = [[InlineKeyboardButton("🔄 Order New Number", callback_data="buy_numbers")], [InlineKeyboardButton("🏠 Home", callback_data="home")]]
    await q.edit_message_text(f"Cancelled — ₦{price:,} refunded to your balance.\nNew Balance: ₦{bal:,}", reply_markup=InlineKeyboardMarkup(kb))

# ---------- BOOST - NO CANCEL ----------
async def show_boost(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT id, title, price FROM boosts ORDER BY id DESC").fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text("Service is not available now, try again soon!", reply_markup=back_home())
        return
    kb = [[InlineKeyboardButton(f"{t} - ₦{p:,}", callback_data=f"buyboost_{i}")] for i, t, p in rows]
    kb.append([InlineKeyboardButton("⬅ Back", callback_data="home")])
    await q.edit_message_text("BOOST ACCOUNTS 🚀\n\nChoose a service 👇", reply_markup=InlineKeyboardMarkup(kb))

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
        kb = [[InlineKeyboardButton("➕ Add Funds", callback_data="add_funds")], [InlineKeyboardButton("⬅ Back", callback_data="boost")]]
        await q.edit_message_text(f"You need ₦{price:,}.\nBalance: ₦{bal:,}", reply_markup=InlineKeyboardMarkup(kb))
        return
    context.user_data["boost_title"] = title
    context.user_data["boost_price"] = price
    context.user_data["boost_service_id"] = service_id
    await q.edit_message_text(f"You pick: {title} - ₦{price:,}\n\nSend your account link now.\nExample: https://tiktok.com/@yourname")
    return ASK_BOOST_LINK

async def boost_link_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    link = update.message.text.strip()
    if not link.startswith("http"):
        await update.message.reply_text("Send a valid link starting with https://")
        return ASK_BOOST_LINK
    title = context.user_data.get("boost_title")
    price = context.user_data.get("boost_price")
    service_id = context.user_data.get("boost_service_id", "")
    # Send order to backend automatically
    success, ext_id = external_boost_order(service_id, link, 1)
    if not success:
        await update.message.reply_text("Service is not available now, try again soon!", reply_markup=main_menu(update.effective_user))
        return ConversationHandler.END
    # Charge only after backend accepts
    conn = db()
    conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price, price, update.effective_user.id))
    conn.execute("INSERT INTO boost_orders (user_id, title, link, price, status, external_id, created_at) VALUES (?,?,?,?, 'processing', ?, ?)", (update.effective_user.id, title, link, price, ext_id, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()
    add_tx(update.effective_user.id, -price, "purchase", f"Bought {title}")
    # NO cancel button, NO "No Cancel" text for buyer
    await update.message.reply_text(f"✅ Boost order placed!\n\nService: {title}\nLink: {link}\n\nYour order is processing.", reply_markup=main_menu(update.effective_user))
    return ConversationHandler.END

async def show_my_boosts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT title, link, price, status FROM boost_orders WHERE user_id=? ORDER BY id DESC LIMIT 5", (q.from_user.id,)).fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text("You no get any boost order yet.", reply_markup=back_home())
        return
    text = "🚀 My Boost Orders\n\n" + "\n".join([f"{t}\nLink: {l}\n₦{p:,} — {s}\n" for t, l, p, s in rows])
    await q.edit_message_text(text, reply_markup=back_home())

# ---------- ADD FUNDS ----------
async def add_funds_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    await q.edit_message_text("How much do you want to add?\nExample: 1000\n\nMinimum: ₦100", reply_markup=back_home())
    return ASK_AMOUNT

async def ask_amount_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        amount = int(update.message.text.strip())
    except:
        await update.message.reply_text("Please send a number only. Example: 1000")
        return ASK_AMOUNT
    if amount < 100:
        await update.message.reply_text("Minimum is ₦100. Try again.")
        return ASK_AMOUNT
    ref, url = create_payment(update.effective_user.id, amount)
    if not url:
        await update.message.reply_text("Payment link could not be created now. Try again in a minute.")
        return ConversationHandler.END
    context.user_data["pay_ref"] = ref
    kb = [[InlineKeyboardButton("💳 Pay Now", url=url)], [InlineKeyboardButton("✅ I Have Paid - Check Payment", callback_data="check_pay")], [InlineKeyboardButton("⬅ Back", callback_data="home")]]
    await update.message.reply_text(f"To add ₦{amount:,}, tap Pay Now to complete your payment.\n\nAfter you pay, tap 'I Have Paid' to confirm.", reply_markup=InlineKeyboardMarkup(kb))
    return ConversationHandler.END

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
            await q.edit_message_text(f"✅ Payment Confirmed!\n\n₦{row[0]:,} added.\nNew Balance: ₦{bal:,}", reply_markup=back_home())
            add_tx(q.from_user.id, row[0], "funding", "Funding")
        else:
            await q.edit_message_text("This payment was already confirmed.", reply_markup=back_home())
        conn.close()
    else:
        kb = [[InlineKeyboardButton("✅ Check Again", callback_data="check_pay")], [InlineKeyboardButton("⬅ Back", callback_data="home")]]
        await q.edit_message_text("Payment not confirmed yet. If you just paid, wait a few seconds and tap Check Again.", reply_markup=InlineKeyboardMarkup(kb))

# ---------- ADMIN ----------
async def show_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_admin(q.from_user.username):
        await q.answer("Not authorized", show_alert=True)
        return
    await q.answer()
    kb = [
        [InlineKeyboardButton("➕ Add Log", callback_data="admin_add_log")],
        [InlineKeyboardButton("➕ Add Number", callback_data="admin_add_number")],
        [InlineKeyboardButton("➕ Add Boost Service", callback_data="admin_add_boost")],
        [InlineKeyboardButton("📋 View Logs", callback_data="admin_view_logs")],
        [InlineKeyboardButton("👥 Manage Users / Balance", callback_data="manage_users")],
    ]
    if is_super_admin(q.from_user.username):
        kb.append([InlineKeyboardButton("👑 Manage Admins", callback_data="manage_admins")])
    kb.append([InlineKeyboardButton("⬅ Back", callback_data="home")])
    await q.edit_message_text("🛠 Admin Panel\n\nOnly admins can see this.", reply_markup=InlineKeyboardMarkup(kb))

async def manage_admins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_super_admin(q.from_user.username):
        await q.answer("Only Super Admin", show_alert=True)
        return
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT username FROM admins").fetchall()
    conn.close()
    text = "👑 Manage Admins\n\nSuper Admin: @hardesoy3 (permanent)\n\nOther Admins:\n"
    text += "\n".join([f"@{r[0]}" for r in rows]) if rows else "None yet"
    kb = [[InlineKeyboardButton("➕ Add Admin", callback_data="add_admin")], [InlineKeyboardButton("➖ Remove Admin", callback_data="remove_admin")], [InlineKeyboardButton("⬅ Back", callback_data="admin")]]
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))

async def add_admin_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_super_admin(q.from_user.username):
        await q.answer("Only Super Admin", show_alert=True)
        return ConversationHandler.END
    await q.answer()
    await q.edit_message_text("Send the username to make admin.\nExample: @someone")
    return ASK_ADMIN_ADD

async def add_admin_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username = update.message.text.replace("@", "").strip().lower()
    if is_super_admin(username):
        await update.message.reply_text("That one na already Super Admin.")
        return ConversationHandler.END
    conn = db()
    conn.execute("INSERT OR IGNORE INTO admins (username, added_by) VALUES (?,?)", (username, SUPER_ADMIN))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"✅ @{username} don become admin.", reply_markup=main_menu(update.effective_user))
    return ConversationHandler.END

async def remove_admin_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_super_admin(q.from_user.username):
        await q.answer("Only Super Admin", show_alert=True)
        return ConversationHandler.END
    await q.answer()
    await q.edit_message_text("Send the username to remove from admin.\nExample: @someone")
    return ASK_ADMIN_REMOVE

async def remove_admin_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username = update.message.text.replace("@", "").strip().lower()
    if is_super_admin(username):
        await update.message.reply_text("❌ You no fit remove Super Admin @hardesoy3. E permanent.")
        return ConversationHandler.END
    conn = db()
    conn.execute("DELETE FROM admins WHERE username=?", (username,))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"✅ @{username} don comot for admin.", reply_markup=main_menu(update.effective_user))
    return ConversationHandler.END

# ---------- MANAGE USERS / BALANCE WITH REASON + HISTORY ----------
async def manage_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_admin(q.from_user.username):
        await q.answer("Not authorized", show_alert=True)
        return
    await q.answer()
    kb = [
        [InlineKeyboardButton("➕ Add Balance", callback_data="add_balance")],
        [InlineKeyboardButton("➖ Subtract Balance", callback_data="remove_balance")],
        [InlineKeyboardButton("✏️ Edit / Set Balance", callback_data="edit_balance")],
        [InlineKeyboardButton("🔍 Check Balance", callback_data="check_balance")],
        [InlineKeyboardButton("⬅ Back", callback_data="admin")]
    ]
    await q.edit_message_text("👥 Manage Users\n\nYou fit Add, Subtract, or Edit any user balance.", reply_markup=InlineKeyboardMarkup(kb))

async def add_bal_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_admin(q.from_user.username):
        await q.answer("Not authorized", show_alert=True)
        return ConversationHandler.END
    await q.answer()
    await q.edit_message_text("Send User ID to ADD balance to.\nExample: 7931919532")
    return ASK_ADD_USER_ID

async def add_bal_id_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        uid = int(update.message.text.strip())
    except:
        await update.message.reply_text("Send ID as number only.")
        return ASK_ADD_USER_ID
    context.user_data["target_id"] = uid
    get_user(uid)
    bal, _ = get_balance(uid)
    await update.message.reply_text(f"User {uid}\nCurrent: ₦{bal:,}\n\nHow much to ADD?\nExample: 5000")
    return ASK_ADD_AMOUNT

async def add_bal_amount_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        amount = int(update.message.text.strip())
    except:
        await update.message.reply_text("Send amount as number only.")
        return ASK_ADD_AMOUNT
    context.user_data["bal_amount"] = amount
    await update.message.reply_text("Wetin be the reason? This go show for user history.\nExample: Refund for failed order")
    return ASK_ADD_REASON

async def add_bal_reason_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    reason = update.message.text.strip()
    uid = context.user_data["target_id"]
    amount = context.user_data["bal_amount"]
    conn = db()
    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, uid))
    conn.commit()
    conn.close()
    add_tx(uid, amount, "funding", f"Admin adjustment: {reason}")
    bal, _ = get_balance(uid)
    await update.message.reply_text(f"✅ Added ₦{amount:,} to user {uid}\nReason: {reason}\nNew Balance: ₦{bal:,}\n\nUser go see am for History.", reply_markup=main_menu(update.effective_user))
    return ConversationHandler.END

async def remove_bal_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_admin(q.from_user.username):
        await q.answer("Not authorized", show_alert=True)
        return ConversationHandler.END
    await q.answer()
    await q.edit_message_text("Send User ID to SUBTRACT balance from.\nExample: 7931919532")
    return ASK_REMOVE_USER_ID

async def remove_bal_id_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        uid = int(update.message.text.strip())
    except:
        await update.message.reply_text("Send ID as number only.")
        return ASK_REMOVE_USER_ID
    context.user_data["target_id"] = uid
    get_user(uid)
    bal, _ = get_balance(uid)
    await update.message.reply_text(f"User {uid}\nCurrent: ₦{bal:,}\n\nHow much to SUBTRACT?")
    return ASK_REMOVE_AMOUNT

async def remove_bal_amount_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        amount = int(update.message.text.strip())
    except:
        await update.message.reply_text("Send amount as number only.")
        return ASK_REMOVE_AMOUNT
    context.user_data["bal_amount"] = amount
    await update.message.reply_text("Wetin be the reason? This go show for user history.\nExample: Correction")
    return ASK_REMOVE_REASON

async def remove_bal_reason_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    reason = update.message.text.strip()
    uid = context.user_data["target_id"]
    amount = context.user_data["bal_amount"]
    conn = db()
    conn.execute("UPDATE users SET balance = MAX(balance - ?, 0) WHERE user_id=?", (amount, uid))
    conn.commit()
    conn.close()
    add_tx(uid, -amount, "admin_adjust", f"Admin adjustment: {reason}")
    bal, _ = get_balance(uid)
    await update.message.reply_text(f"✅ Subtracted ₦{amount:,} from user {uid}\nReason: {reason}\nNew Balance: ₦{bal:,}", reply_markup=main_menu(update.effective_user))
    return ConversationHandler.END

async def edit_bal_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_admin(q.from_user.username):
        await q.answer("Not authorized", show_alert=True)
        return ConversationHandler.END
    await q.answer()
    await q.edit_message_text("Send User ID to EDIT / SET balance for.")
    return ASK_EDIT_USER_ID

async def edit_bal_id_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        uid = int(update.message.text.strip())
    except:
        await update.message.reply_text("Send ID as number only.")
        return ASK_EDIT_USER_ID
    context.user_data["target_id"] = uid
    get_user(uid)
    bal, _ = get_balance(uid)
    await update.message.reply_text(f"User {uid}\nCurrent: ₦{bal:,}\n\nWhat should the NEW balance be?\nExample: 10000")
    return ASK_EDIT_AMOUNT

async def edit_bal_amount_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        new_bal = int(update.message.text.strip())
    except:
        await update.message.reply_text("Send amount as number only.")
        return ASK_EDIT_AMOUNT
    context.user_data["bal_amount"] = new_bal
    await update.message.reply_text("Wetin be the reason? This go show for user history.")
    return ASK_EDIT_REASON

async def edit_bal_reason_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    reason = update.message.text.strip()
    uid = context.user_data["target_id"]
    new_bal = context.user_data["bal_amount"]
    old_bal, _ = get_balance(uid)
    conn = db()
    conn.execute("UPDATE users SET balance=? WHERE user_id=?", (new_bal, uid))
    conn.commit()
    conn.close()
    diff = new_bal - old_bal
    add_tx(uid, diff, "funding" if diff >= 0 else "admin_adjust", f"Admin adjustment: {reason} (Balance set to ₦{new_bal:,})")
    await update.message.reply_text(f"✅ Balance for user {uid} don set to ₦{new_bal:,}\nReason: {reason}", reply_markup=main_menu(update.effective_user))
    return ConversationHandler.END

async def check_bal_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_admin(q.from_user.username):
        await q.answer("Not authorized", show_alert=True)
        return ConversationHandler.END
    await q.answer()
    await q.edit_message_text("Send User ID to check.")
    return ASK_CHECK_ID

async def check_bal_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        uid = int(update.message.text.strip())
    except:
        await update.message.reply_text("Send ID as number only.")
        return ASK_CHECK_ID
    bal, spent = get_balance(uid)
    await update.message.reply_text(f"User: {uid}\nBalance: ₦{bal:,}\nTotal Spent: ₦{spent:,}", reply_markup=main_menu(update.effective_user))
    return ConversationHandler.END

# ---------- ADMIN ADD ITEMS ----------
async def admin_add_log_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    await q.edit_message_text("Send Log Title. Example: USA Bank Log")
    return ASK_LOG_TITLE

async def log_title_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["log_title"] = update.message.text
    await update.message.reply_text("Send Price. Example: 5000")
    return ASK_LOG_PRICE

async def log_price_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        context.user_data["log_price"] = int(update.message.text.strip())
    except:
        await update.message.reply_text("Send price as number only.")
        return ASK_LOG_PRICE
    await update.message.reply_text("Send Log Details")
    return ASK_LOG_DETAILS

async def log_details_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    conn = db()
    conn.execute("INSERT INTO logs (title, price, details) VALUES (?,?,?)", (context.user_data["log_title"], context.user_data["log_price"], update.message.text))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"✅ Log added: {context.user_data['log_title']}", reply_markup=main_menu(update.effective_user))
    return ConversationHandler.END

async def admin_view_logs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT id, title, price FROM logs ORDER BY id DESC LIMIT 20").fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text("No logs yet.", reply_markup=back_home())
        return
    text = "📋 Your Logs:\n\n" + "\n".join([f"{i}. {t} - ₦{p:,}" for i, t, p in rows])
    await q.edit_message_text(text, reply_markup=back_home())

async def admin_add_number_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    await q.edit_message_text("Send Number Title. Example: USA Number")
    return ASK_NUMBER_TITLE

async def num_title_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["num_title"] = update.message.text
    await update.message.reply_text("Send Price. Example: 1500")
    return ASK_NUMBER_PRICE

async def num_price_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        price = int(update.message.text.strip())
    except:
        await update.message.reply_text("Send price as number.")
        return ASK_NUMBER_PRICE
    conn = db()
    conn.execute("INSERT INTO numbers (title, price, details) VALUES (?,?,?)", (context.user_data["num_title"], price, "Number will be assigned after purchase."))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"✅ Number added: {context.user_data['num_title']}", reply_markup=main_menu(update.effective_user))
    return ConversationHandler.END

async def admin_add_boost_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    await q.edit_message_text("Send Boost Title. Example: TikTok Followers 1k")
    return ASK_BOOST_TITLE

async def boost_title_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["boost_title"] = update.message.text
    await update.message.reply_text("Send Price. Example: 3000")
    return ASK_BOOST_PRICE

async def boost_price_recv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        price = int(update.message.text.strip())
    except:
        await update.message.reply_text("Send price as number.")
        return ASK_BOOST_PRICE
    conn = db()
    conn.execute("INSERT INTO boosts (title, price, details) VALUES (?,?,?)", (context.user_data["boost_title"], price, "Send your account link after purchase."))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"✅ Boost service added: {context.user_data['boost_title']}", reply_markup=main_menu(update.effective_user))
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Cancelled.", reply_markup=main_menu(update.effective_user))
    return ConversationHandler.END

def main():
    if not BOT_TOKEN:
        print("ERROR: BOT_TOKEN not set")
        return
    db()
    app = Application.builder().token(BOT_TOKEN).build()
    conv_funds = ConversationHandler(entry_points=[CallbackQueryHandler(add_funds_start, pattern="^add_funds$")], states={ASK_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_amount_received)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_log = ConversationHandler(entry_points=[CallbackQueryHandler(admin_add_log_start, pattern="^admin_add_log$")], states={ASK_LOG_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, log_title_recv)], ASK_LOG_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, log_price_recv)], ASK_LOG_DETAILS: [MessageHandler(filters.TEXT & ~filters.COMMAND, log_details_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_num = ConversationHandler(entry_points=[CallbackQueryHandler(admin_add_number_start, pattern="^admin_add_number$")], states={ASK_NUMBER_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, num_title_recv)], ASK_NUMBER_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, num_price_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_boost_add = ConversationHandler(entry_points=[CallbackQueryHandler(admin_add_boost_start, pattern="^admin_add_boost$")], states={ASK_BOOST_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, boost_title_recv)], ASK_BOOST_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, boost_price_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_add_admin = ConversationHandler(entry_points=[CallbackQueryHandler(add_admin_start, pattern="^add_admin$")], states={ASK_ADMIN_ADD: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_admin_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_remove_admin = ConversationHandler(entry_points=[CallbackQueryHandler(remove_admin_start, pattern="^remove_admin$")], states={ASK_ADMIN_REMOVE: [MessageHandler(filters.TEXT & ~filters.COMMAND, remove_admin_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_add_bal = ConversationHandler(entry_points=[CallbackQueryHandler(add_bal_start, pattern="^add_balance$")], states={ASK_ADD_USER_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_bal_id_recv)], ASK_ADD_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_bal_amount_recv)], ASK_ADD_REASON: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_bal_reason_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_remove_bal = ConversationHandler(entry_points=[CallbackQueryHandler(remove_bal_start, pattern="^remove_balance$")], states={ASK_REMOVE_USER_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, remove_bal_id_recv)], ASK_REMOVE_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, remove_bal_amount_recv)], ASK_REMOVE_REASON: [MessageHandler(filters.TEXT & ~filters.COMMAND, remove_bal_reason_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_edit_bal = ConversationHandler(entry_points=[CallbackQueryHandler(edit_bal_start, pattern="^edit_balance$")], states={ASK_EDIT_USER_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_bal_id_recv)], ASK_EDIT_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_bal_amount_recv)], ASK_EDIT_REASON: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_bal_reason_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_check_bal = ConversationHandler(entry_points=[CallbackQueryHandler(check_bal_start, pattern="^check_balance$")], states={ASK_CHECK_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, check_bal_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_boost_buy = ConversationHandler(entry_points=[CallbackQueryHandler(buy_boost_cb, pattern="^buyboost_")], states={ASK_BOOST_LINK: [MessageHandler(filters.TEXT & ~filters.COMMAND, boost_link_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv_funds)
    app.add_handler(conv_log)
    app.add_handler(conv_num)
    app.add_handler(conv_boost_add)
    app.add_handler(conv_add_admin)
    app.add_handler(conv_remove_admin)
    app.add_handler(conv_add_bal)
    app.add_handler(conv_remove_bal)
    app.add_handler(conv_edit_bal)
    app.add_handler(conv_check_bal)
    app.add_handler(conv_boost_buy)
    app.add_handler(CallbackQueryHandler(home_cb, pattern="^home$"))
    app.add_handler(CallbackQueryHandler(show_wallet, pattern="^wallet$"))
    app.add_handler(CallbackQueryHandler(show_history, pattern="^history$"))
    app.add_handler(CallbackQueryHandler(show_profile, pattern="^profile$"))
    app.add_handler(CallbackQueryHandler(show_referral, pattern="^referral$"))
    app.add_handler(CallbackQueryHandler(show_help, pattern="^help$"))
    app.add_handler(CallbackQueryHandler(show_buy_logs, pattern="^buy_logs$"))
    app.add_handler(CallbackQueryHandler(buy_log_cb, pattern="^buylog_"))
    app.add_handler(CallbackQueryHandler(show_buy_numbers, pattern="^buy_numbers$"))
    app.add_handler(CallbackQueryHandler(buy_num_cb, pattern="^buynum_"))
    app.add_handler(CallbackQueryHandler(show_my_numbers, pattern="^my_numbers$"))
    app.add_handler(CallbackQueryHandler(cancel_number_cb, pattern="^cancel_number$"))
    app.add_handler(CallbackQueryHandler(cancel_number_cb, pattern="^cancel_one_"))
    app.add_handler(CallbackQueryHandler(show_boost, pattern="^boost$"))
    app.add_handler(CallbackQueryHandler(show_my_boosts, pattern="^my_boosts$"))
    app.add_handler(CallbackQueryHandler(check_pay_cb, pattern="^check_pay$"))
    app.add_handler(CallbackQueryHandler(show_admin, pattern="^admin$"))
    app.add_handler(CallbackQueryHandler(manage_admins, pattern="^manage_admins$"))
    app.add_handler(CallbackQueryHandler(manage_users, pattern="^manage_users$"))
    app.add_handler(CallbackQueryHandler(admin_view_logs, pattern="^admin_view_logs$"))
    print("Bot starting...")
    app.run_polling()

if __name__ == "__main__":
    main()
