import os
import sqlite3
import logging
import requests
import uuid
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes, ConversationHandler

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN")
PAYSTACK_SECRET = os.getenv("PAYSTACK_SECRET_KEY", "")
SUPER_ADMIN = os.getenv("SUPER_ADMIN_USERNAME", "hardesoy3").replace("@", "").lower()
DB = "shop.db"

# States
ASK_AMOUNT, ASK_LOG_TITLE, ASK_LOG_PRICE, ASK_LOG_DETAILS, ASK_NUMBER_TITLE, ASK_NUMBER_PRICE, ASK_BOOST_TITLE, ASK_BOOST_PRICE, ASK_ADMIN_ADD, ASK_ADMIN_REMOVE = range(10)

# ---------- DATABASE ----------
def db():
    conn = sqlite3.connect(DB)
    conn.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 0, spent INTEGER DEFAULT 0, ref_by INTEGER, ref_earned INTEGER DEFAULT 0)")
    conn.execute("CREATE TABLE IF NOT EXISTS admins (username TEXT PRIMARY KEY, added_by TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS logs (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, price INTEGER, details TEXT, source TEXT DEFAULT 'shop')")
    conn.execute("CREATE TABLE IF NOT EXISTS numbers (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, price INTEGER, details TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS boosts (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, price INTEGER, details TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS payments (ref TEXT PRIMARY KEY, user_id INTEGER, amount INTEGER, status TEXT DEFAULT 'pending')")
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
    row = conn.execute("SELECT * FROM admins WHERE username=?", (username.lower(),)).fetchone()
    conn.close()
    return bool(row)

def get_user(user_id, ref_by=None):
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    row = cur.fetchone()
    if not row:
        cur.execute("INSERT INTO users (user_id, ref_by) VALUES (?,?)", (user_id, ref_by))
        conn.commit()
        if ref_by and ref_by != user_id:
            cur.execute("UPDATE users SET balance = balance + 50 WHERE user_id=?", (ref_by,))
            conn.commit()
    conn.close()

def get_balance(user_id):
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT balance, spent FROM users WHERE user_id=?", (user_id,))
    r = cur.fetchone()
    conn.close()
    return (r[0], r[1]) if r else (0, 0)

# ---------- KEYBOARDS ----------
def main_menu(user):
    username = user.username if hasattr(user, 'username') else None
    # support both User object and id
    if isinstance(user, int):
        kb_username = None
    else:
        kb_username = username
    kb = [
        [InlineKeyboardButton("BUY LOGS 🛒", callback_data="buy_logs")],
        [InlineKeyboardButton("BUY NUMBERS 📞", callback_data="buy_numbers")],
        [InlineKeyboardButton("BOOST ACCOUNTS 🚀", callback_data="boost")],
        [InlineKeyboardButton("💰 Wallet", callback_data="wallet"), InlineKeyboardButton("👤 Profile", callback_data="profile")],
        [InlineKeyboardButton("🎁 Referral", callback_data="referral"), InlineKeyboardButton("❓ Help", callback_data="help")],
    ]
    # Admin check needs username - we check in start() where we have user object, fallback handled by callback
    # This function is called with User object in most places
    try:
        if kb_username and is_admin(kb_username):
            kb.append([InlineKeyboardButton("🛠 Admin Panel", callback_data="admin")])
    except:
        pass
    kb.append([InlineKeyboardButton("🏠 Home", callback_data="home")])
    return InlineKeyboardMarkup(kb)

def back_home():
    return InlineKeyboardMarkup([[InlineKeyboardButton("⬅ Back", callback_data="home")], [InlineKeyboardButton("🏠 Home", callback_data="home")]])

# ---------- PAYMENT (backend only, no provider name shown to user) ----------
def create_payment(user_id, amount_naira):
    amount_kobo = int(amount_naira) * 100
    ref = f"dleo_{user_id}_{uuid.uuid4().hex[:8]}"
    try:
        r = requests.post(
            "https://api.paystack.co/transaction/initialize",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET}", "Content-Type": "application/json"},
            json={"email": f"user{user_id}@dleo.shop", "amount": amount_kobo, "reference": ref},
            timeout=15
        )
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
        r = requests.get(
            f"https://api.paystack.co/transaction/verify/{ref}",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET}"},
            timeout=15
        )
        data = r.json()
        if data.get("status") and data["data"]["status"] == "success":
            return True
    except Exception as e:
        logger.error(e)
    return False

# ---------- START / HOME ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ref_by = None
    if context.args:
        try:
            ref_by = int(context.args[0].replace("ref_", ""))
        except:
            pass
    get_user(user.id, ref_by)
    bal, spent = get_balance(user.id)
    text = f"Welcome to dLeoShop 🛒\n\nYour ID: #{user.id}\nBalance: ₦{bal:,}\nTotal Spent: ₦{spent:,}\n\nChoose what you want to buy 👇"
    if update.message:
        await update.message.reply_text(text, reply_markup=main_menu(user))
    else:
        try:
            await update.callback_query.edit_message_text(text, reply_markup=main_menu(user))
        except:
            await update.callback_query.message.reply_text(text, reply_markup=main_menu(user))

async def home_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)

async def show_wallet(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    bal, spent = get_balance(q.from_user.id)
    text = f"💰 Wallet\n\nBalance: ₦{bal:,}\nTotal Spent: ₦{spent:,}\n\nAdd funds to buy anything in the shop."
    kb = [[InlineKeyboardButton("➕ Add Funds", callback_data="add_funds")], [InlineKeyboardButton("⬅ Back", callback_data="home")]]
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))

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
def fetch_external_logs():
    url = os.getenv("LOGS_SOURCE_URL", "")
    if not url:
        return []
    try:
        r = requests.get(url, timeout=10)
        data = r.json()
        items = data if isinstance(data, list) else data.get("data", [])
        out = []
        for it in items:
            out.append((f"ext_{it.get('id','')}", it.get("title") or it.get("name", "Log"), int(it.get("price", 0)), it.get("details", "")))
        return out
    except:
        return []

async def show_buy_logs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT id, title, price, details FROM logs ORDER BY id DESC").fetchall()
    conn.close()
    ext = fetch_external_logs()
    if not rows and not ext:
        await q.edit_message_text("No logs available now. Check again soon 👇", reply_markup=back_home())
        return
    kb = []
    for _id, title, price, _d in rows:
        kb.append([InlineKeyboardButton(f"{title} - ₦{price:,}", callback_data=f"buylog_{_id}")])
    for _id, title, price, _d in ext:
        kb.append([InlineKeyboardButton(f"{title} - ₦{price:,}", callback_data=f"buylog_{_id}")])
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
        await q.edit_message_text("This item is temporarily unavailable. Pick another one.", reply_markup=back_home())
        return
    title, price, details = row
    bal, _ = get_balance(q.from_user.id)
    if bal < price:
        kb = [[InlineKeyboardButton("➕ Add Funds", callback_data="add_funds")], [InlineKeyboardButton("⬅ Back", callback_data="buy_logs")]]
        await q.edit_message_text(f"You need ₦{price:,} for {title}.\nYour balance: ₦{bal:,}\n\nAdd funds first.", reply_markup=InlineKeyboardMarkup(kb))
        return
    conn = db()
    conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price, price, q.from_user.id))
    conn.commit()
    conn.close()
    await q.edit_message_text(f"✅ Purchase Successful!\n\nItem: {title}\n\nDetails:\n{details}\n\nThank you for shopping with dLeoShop 🛒", reply_markup=back_home())

# ---------- BUY NUMBERS ----------
async def show_buy_numbers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT id, title, price FROM numbers ORDER BY id DESC").fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text("No numbers available now. Check again soon 👇", reply_markup=back_home())
        return
    kb = [[InlineKeyboardButton(f"{t} - ₦{p:,}", callback_data=f"buynum_{i}")] for i, t, p in rows]
    kb.append([InlineKeyboardButton("⬅ Back", callback_data="home")])
    await q.edit_message_text("BUY NUMBERS 📞\n\nChoose a number 👇", reply_markup=InlineKeyboardMarkup(kb))

async def buy_num_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    num_id = q.data.replace("buynum_", "")
    conn = db()
    row = conn.execute("SELECT title, price, details FROM numbers WHERE id=?", (num_id,)).fetchone()
    conn.close()
    if not row:
        await q.edit_message_text("This item is unavailable.", reply_markup=back_home())
        return
    title, price, details = row
    bal, _ = get_balance(q.from_user.id)
    if bal < price:
        kb = [[InlineKeyboardButton("➕ Add Funds", callback_data="add_funds")], [InlineKeyboardButton("⬅ Back", callback_data="buy_numbers")]]
        await q.edit_message_text(f"You need ₦{price:,}.\nBalance: ₦{bal:,}", reply_markup=InlineKeyboardMarkup(kb))
        return
    conn = db()
    conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price, price, q.from_user.id))
    conn.commit()
    conn.close()
    await q.edit_message_text(f"✅ Purchase Successful!\n\nNumber: {title}\n\nDetails:\n{details}", reply_markup=back_home())

# ---------- BOOST ----------
async def show_boost(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    conn = db()
    rows = conn.execute("SELECT id, title, price FROM boosts ORDER BY id DESC").fetchall()
    conn.close()
    if not rows:
        await q.edit_message_text("BOOST ACCOUNTS 🚀\n\nNo boost services available now. Check again soon 👇", reply_markup=back_home())
        return
    kb = [[InlineKeyboardButton(f"{t} - ₦{p:,}", callback_data=f"buyboost_{i}")] for i, t, p in rows]
    kb.append([InlineKeyboardButton("⬅ Back", callback_data="home")])
    await q.edit_message_text("BOOST ACCOUNTS 🚀\n\nChoose a service 👇", reply_markup=InlineKeyboardMarkup(kb))

async def buy_boost_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    bid = q.data.replace("buyboost_", "")
    conn = db()
    row = conn.execute("SELECT title, price, details FROM boosts WHERE id=?", (bid,)).fetchone()
    conn.close()
    if not row:
        await q.edit_message_text("Unavailable.", reply_markup=back_home())
        return
    title, price, details = row
    bal, _ = get_balance(q.from_user.id)
    if bal < price:
        kb = [[InlineKeyboardButton("➕ Add Funds", callback_data="add_funds")], [InlineKeyboardButton("⬅ Back", callback_data="boost")]]
        await q.edit_message_text(f"You need ₦{price:,}.\nBalance: ₦{bal:,}", reply_markup=InlineKeyboardMarkup(kb))
        return
    conn = db()
    conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ? WHERE user_id=?", (price, price, q.from_user.id))
    conn.commit()
    conn.close()
    await q.edit_message_text(f"✅ Boost order placed!\n\nService: {title}\n\n{details}\n\nYour order is processing.", reply_markup=back_home())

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
        else:
            await q.edit_message_text("This payment was already confirmed.", reply_markup=back_home())
        conn.close()
    else:
        kb = [[InlineKeyboardButton("✅ Check Again", callback_data="check_pay")], [InlineKeyboardButton("⬅ Back", callback_data="home")]]
        await q.edit_message_text("Payment not confirmed yet. If you just paid, wait a few seconds and tap Check Again.", reply_markup=InlineKeyboardMarkup(kb))

# ---------- ADMIN PANEL ----------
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
    text += "\n\nYou can add or remove admins anytime."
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
    await update.message.reply_text("Send Log Details (the full log content user will receive after buying)")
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
    conn.execute("INSERT INTO numbers (title, price, details) VALUES (?,?,?)", (context.user_data["num_title"], price, "Your number details will be sent after purchase. Contact admin if needed."))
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
    conn.execute("INSERT INTO boosts (title, price, details) VALUES (?,?,?)", (context.user_data["boost_title"], price, "Send your account link to admin after purchase."))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"✅ Boost service added: {context.user_data['boost_title']}", reply_markup=main_menu(update.effective_user))
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Cancelled.", reply_markup=main_menu(update.effective_user))
    return ConversationHandler.END

def main():
    db()
    app = Application.builder().token(BOT_TOKEN).build()
    conv_funds = ConversationHandler(entry_points=[CallbackQueryHandler(add_funds_start, pattern="^add_funds$")], states={ASK_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_amount_received)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_log = ConversationHandler(entry_points=[CallbackQueryHandler(admin_add_log_start, pattern="^admin_add_log$")], states={ASK_LOG_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, log_title_recv)], ASK_LOG_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, log_price_recv)], ASK_LOG_DETAILS: [MessageHandler(filters.TEXT & ~filters.COMMAND, log_details_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_num = ConversationHandler(entry_points=[CallbackQueryHandler(admin_add_number_start, pattern="^admin_add_number$")], states={ASK_NUMBER_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, num_title_recv)], ASK_NUMBER_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, num_price_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_boost = ConversationHandler(entry_points=[CallbackQueryHandler(admin_add_boost_start, pattern="^admin_add_boost$")], states={ASK_BOOST_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, boost_title_recv)], ASK_BOOST_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, boost_price_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_add_admin = ConversationHandler(entry_points=[CallbackQueryHandler(add_admin_start, pattern="^add_admin$")], states={ASK_ADMIN_ADD: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_admin_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)
    conv_remove_admin = ConversationHandler(entry_points=[CallbackQueryHandler(remove_admin_start, pattern="^remove_admin$")], states={ASK_ADMIN_REMOVE: [MessageHandler(filters.TEXT & ~filters.COMMAND, remove_admin_recv)]}, fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True)

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv_funds)
    app.add_handler(conv_log)
    app.add_handler(conv_num)
    app.add_handler(conv_boost)
    app.add_handler(conv_add_admin)
    app.add_handler(conv_remove_admin)
    app.add_handler(CallbackQueryHandler(home_cb, pattern="^home$"))
    app.add_handler(CallbackQueryHandler(show_wallet, pattern="^wallet$"))
    app.add_handler(CallbackQueryHandler(show_profile, pattern="^profile$"))
    app.add_handler(CallbackQueryHandler(show_referral, pattern="^referral$"))
    app.add_handler(CallbackQueryHandler(show_help, pattern="^help$"))
    app.add_handler(CallbackQueryHandler(show_buy_logs, pattern="^buy_logs$"))
    app.add_handler(CallbackQueryHandler(buy_log_cb, pattern="^buylog_"))
    app.add_handler(CallbackQueryHandler(show_buy_numbers, pattern="^buy_numbers$"))
    app.add_handler(CallbackQueryHandler(buy_num_cb, pattern="^buynum_"))
    app.add_handler(CallbackQueryHandler(show_boost, pattern="^boost$"))
    app.add_handler(CallbackQueryHandler(buy_boost_cb, pattern="^buyboost_"))
    app.add_handler(CallbackQueryHandler(check_pay_cb, pattern="^check_pay$"))
    app.add_handler(CallbackQueryHandler(show_admin, pattern="^admin$"))
    app.add_handler(CallbackQueryHandler(manage_admins, pattern="^manage_admins$"))
    app.add_handler(CallbackQueryHandler(admin_view_logs, pattern="^admin_view_logs$"))
    app.run_polling()

if __name__ == "__main__":
    main()
