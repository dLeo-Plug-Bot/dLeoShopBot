# dLeoShopBot - Main File
# Features: Sujan + 5sim + Globerboost + Manual + Wallet + Referral + Admin

import os
import threading, http.server
PORT = int(os.environ.get("PORT", 10000))
threading.Thread(target=http.server.HTTPServer(('0.0.0.0', PORT), http.server.SimpleHTTPRequestHandler).serve_forever, daemon=True).start()
import sqlite3
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = os.getenv("ADMIN_USERNAME", "@hardesoy3")  # you fit change later
SUJAN_API = os.getenv("SUJAN_API", "")
FIVESIM_API = os.getenv("FIVESIM_API", "")
GLOBER_API = os.getenv("GLOBER_API", "")

# --- Database (no expire, free) ---
db = sqlite3.connect("dleoshop.db", check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS users (tg_id INTEGER PRIMARY KEY, username TEXT, phone TEXT, balance INTEGER DEFAULT 0, total_spent INTEGER DEFAULT 0, referred_by TEXT)")
db.execute("CREATE TABLE IF NOT EXISTS orders (order_id TEXT PRIMARY KEY, user_id INTEGER, product TEXT, amount INTEGER, status TEXT)")
db.execute("CREATE TABLE IF NOT EXISTS wallet_history (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER, reason TEXT)")
db.commit()

def get_user(tg_id, username):
    cur = db.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,))
    u = cur.fetchone()
    if not u:
        db.execute("INSERT INTO users (tg_id, username) VALUES (?,?)", (tg_id, username))
        db.commit()
    return db.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,)).fetchone()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    get_user(user.id, user.username)
    # Detect pidgin vs english - simple: if user first message pidgin, we use pidgin later
    text = (
        f"Welcome to dLeoShop 🛒\n\n"
        f"Your ID: #{user.id}\n"
        f"Balance: ₦0\n\n"
        f"Wet in you wan buy today? / How you wan buy?"
    )
    keyboard = [
        [InlineKeyboardButton("🛒 Sujan Logs", callback_data="sujan")],
        [InlineKeyboardButton("📱 5sim Numbers", callback_data="fivesim")],
        [InlineKeyboardButton("🚀 Boosting - TikTok/FB/IG/X", callback_data="boost")],
        [InlineKeyboardButton("📦 Manual Logs", callback_data="manual")],
        [InlineKeyboardButton("💰 Wallet | 👤 Profile | 🎁 Referral", callback_data="profile")],
        [InlineKeyboardButton("🆘 Support", callback_data="support")],
    ]
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "profile":
        u = get_user(q.from_user.id, q.from_user.username)
        await q.message.reply_text(f"ID: #{q.from_user.id}\nBalance: ₦{u[3]}\nTotal Spent: ₦{u[4]}\nReferral Link: https://t.me/dLeoShopBot?start={q.from_user.id}\nInvite person wey go buy ₦1,000+ total, you get ₦250. No withdrawal.")
    else:
        await q.message.reply_text(f"You click {q.data}. This section go load from Sujan / 5sim / Globerboost live. Next file go add am.")

async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Only @hardesoy3 for now, you fit change later for /admin
    if f"@{update.effective_user.username}" != ADMIN_ID and update.effective_user.username != "hardesoy3":
        await update.message.reply_text("You no be admin.")
        return
    await update.message.reply_text("Admin Panel:\n/dashboard - users, orders, profit\n/balance - Sujan/5sim/Glober balances\n/categories - add/remove/edit price\n/add_log - add manual log\n/users - search user by ID #...\n/add_balance - add/subtract/edit user balance with reason e.g 'Reward ₦200'\n/api_keys - add/change Sujan/5sim/Glober/Paystack keys\n/support - reply support messages")

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(CallbackQueryHandler(button))
    app.run_polling()

if __name__ == "__main__":
    main()
