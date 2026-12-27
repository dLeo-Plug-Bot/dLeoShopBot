import os
import re
import math
import uuid
import time
import asyncio
import threading
import requests
import psycopg
from datetime import datetime, timezone, timedelta
from flask import Flask, request
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters

def env(*names, d=""):
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return d

TOKEN = env("BOT_TOKEN", "TELEGRAM_BOT_TOKEN")
DB_URL = env("DATABASE_URL")
PAYSTACK = env("PAYSTACK_SECRET_KEY", "PAYSTACK_SECRET")
SUPER = env("SUPER_ADMIN_USERNAME", "SUPER_ADMIN", d="hardesoy3").replace("@", "").lower()
SIM_URL = env("FIVESIM_API_URL", d="https://5sim.net/v1").rstrip("/")
if not SIM_URL.endswith("/v1"):
    SIM_URL += "/v1"
SIM_KEY = env("FIVESIM_API_KEY")
GLOBE_URL = env("GLOBERBOOST_API_URL", d="https://globerboost.com/api/v2")
GLOBE_KEY = env("GLOBERBOOST_API_KEY")
GEMINI_KEY = env("GEMINI_API_KEY")
GEMINI_MODEL = env("GEMINI_MODEL", d="gemini-4-hydrogen")
MIN_FUND = 100
NUMBER_MINUTES = 20
CACHE = {}
LOCKS = set()
LOW_ALERTED = set()
SIM_H = {"Authorization": f"Bearer {SIM_KEY}", "Accept": "application/json"}

COUNTRIES = ["usa", "england", "canada", "australia", "germany", "france", "netherlands", "spain", "italy", "india", "nigeria", "brazil", "indonesia", "philippines", "vietnam", "russia", "ukraine", "poland", "turkey", "mexico", "ghana", "kenya", "southafrica"]
PRODUCTS = ["whatsapp", "telegram", "facebook", "instagram", "google", "signal", "gmail", "youtube", "tiktok", "twitter", "discord", "snapchat", "microsoft", "apple", "amazon", "netflix", "paypal", "binance", "uber", "linkedin", "spotify"]
PLATFORMS = ["Instagram", "TikTok", "WhatsApp", "Telegram", "Facebook", "YouTube", "Twitter", "Spotify", "Snapchat", "Discord", "Other"]
ALIAS = {"uk": "england", "united kingdom": "england", "america": "usa", "united states": "usa", "south africa": "southafrica", "wa": "whatsapp", "tg": "telegram", "ig": "instagram", "fb": "facebook"}

def now():
    return datetime.now(timezone.utc).isoformat()

def time_left_text(created_at):
    try:
        created = datetime.fromisoformat(created_at)
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        left = int((created + timedelta(minutes=NUMBER_MINUTES) - datetime.now(timezone.utc)).total_seconds())
    except Exception:
        left = NUMBER_MINUTES * 60
    left = max(0, left)
    return f"{left // 60:02d}:{left % 60:02d}"

def q(sql, args=(), one=False):
    with psycopg.connect(DB_URL, autocommit=True, connect_timeout=10) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, args)
            if cur.description:
                rows = cur.fetchall()
                if one:
                    return rows[0] if rows else None
                return rows

def init():
    tables = [
        "CREATE TABLE IF NOT EXISTS users(user_id BIGINT PRIMARY KEY, username TEXT, balance BIGINT DEFAULT 0, spent BIGINT DEFAULT 0, ref_by BIGINT, ref_paid BOOLEAN DEFAULT FALSE)",
        "CREATE TABLE IF NOT EXISTS admins(username TEXT PRIMARY KEY)",
        "CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)",
        "CREATE TABLE IF NOT EXISTS number_prices(country TEXT, platform TEXT, server TEXT, price BIGINT, PRIMARY KEY(country, platform, server))",
        "CREATE TABLE IF NOT EXISTS payments(ref TEXT PRIMARY KEY, user_id BIGINT, amount BIGINT, status TEXT)",
        "CREATE TABLE IF NOT EXISTS transactions(id SERIAL PRIMARY KEY, user_id BIGINT, amount BIGINT, type TEXT, note TEXT, created_at TEXT)",
        "CREATE TABLE IF NOT EXISTS number_orders(id SERIAL PRIMARY KEY, user_id BIGINT, number_title TEXT, phone TEXT, price BIGINT, status TEXT, external_id TEXT, code TEXT, created_at TEXT)",
        "CREATE TABLE IF NOT EXISTS boost_orders(id SERIAL PRIMARY KEY, user_id BIGINT, title TEXT, link TEXT, price BIGINT, qty BIGINT, status TEXT DEFAULT 'pending', external_id TEXT, created_at TEXT)",
        "CREATE TABLE IF NOT EXISTS log_products(id SERIAL PRIMARY KEY, category TEXT, title TEXT, price BIGINT, vendor_id BIGINT)",
        "CREATE TABLE IF NOT EXISTS log_stock(id SERIAL PRIMARY KEY, product_id INT, details TEXT, status TEXT DEFAULT 'available', buyer_id BIGINT)",
        "CREATE TABLE IF NOT EXISTS vendors(user_id BIGINT PRIMARY KEY, username TEXT, status TEXT)",
        "CREATE TABLE IF NOT EXISTS support_map(admin_msg_id BIGINT PRIMARY KEY, user_id BIGINT)",
        "CREATE TABLE IF NOT EXISTS payouts(id SERIAL PRIMARY KEY, owner_id BIGINT, role TEXT, order_details TEXT, sale_price BIGINT, percent INT, amount BIGINT, status TEXT, due_at TEXT, bank_details TEXT, created_at TEXT)",
        "CREATE TABLE IF NOT EXISTS category_status(owner_id BIGINT, category TEXT, status TEXT, PRIMARY KEY(owner_id, category))",
        "ALTER TABLE vendors ADD COLUMN IF NOT EXISTS role TEXT DEFAULT 'vendor'",
        "ALTER TABLE vendors ADD COLUMN IF NOT EXISTS full_name TEXT",
        "ALTER TABLE vendors ADD COLUMN IF NOT EXISTS whatsapp_number TEXT",
        "ALTER TABLE vendors ADD COLUMN IF NOT EXISTS calling_number TEXT",
        "ALTER TABLE vendors ADD COLUMN IF NOT EXISTS bank_name TEXT",
        "ALTER TABLE vendors ADD COLUMN IF NOT EXISTS account_number TEXT",
        "ALTER TABLE vendors ADD COLUMN IF NOT EXISTS account_name TEXT",
        "ALTER TABLE log_products ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'active'",
    ]
    for sql in tables:
        q(sql)

def ensure(user, ref=None):
    q("INSERT INTO users(user_id, username, ref_by) VALUES(%s,%s,%s) ON CONFLICT(user_id) DO UPDATE SET username=EXCLUDED.username", (user.id, user.username, ref))

def bal(uid):
    q("INSERT INTO users(user_id) VALUES(%s) ON CONFLICT DO NOTHING", (uid,))
    row = q("SELECT balance, spent FROM users WHERE user_id=%s", (uid,), True)
    return row[0], row[1]

def tx(uid, amount, typ, note):
    q("INSERT INTO transactions(user_id, amount, type, note, created_at) VALUES(%s,%s,%s,%s,%s)", (uid, amount, typ, note, now()))

def debit(uid, amount, note):
    if bal(uid)[0] < amount:
        return False
    q("UPDATE users SET balance=balance-%s, spent=spent+%s WHERE user_id=%s", (amount, amount, uid))
    tx(uid, -amount, "purchase", note)
    return True

def credit(uid, amount, note):
    bal(uid)
    q("UPDATE users SET balance=balance+%s WHERE user_id=%s", (amount, uid))
    tx(uid, amount, "credit", note)

def setting(key):
    row = q("SELECT value FROM settings WHERE key=%s", (key,), True)
    if row:
        try:
            return float(row[0])
        except Exception:
            pass
    value = env(key)
    if value:
        try:
            return float(value)
        except Exception:
            pass
    defaults = {"FIVESIM_RATE": 1600, "FIVESIM_PROFIT": 1000, "GLOBERBOOST_RATE": 1500, "GLOBERBOOST_PROFIT": 1000}
    return defaults.get(key, 0)

def is_super(user):
    return bool(user and user.username and user.username.lower() == SUPER)

def super_id():
    row = q("SELECT user_id FROM users WHERE lower(username)=%s", (SUPER,), True)
    return row[0] if row else None

def send_tg(uid, text, kb=None):
    try:
        data = {"chat_id": uid, "text": text}
        if kb:
            data["reply_markup"] = kb
        requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage", json=data, timeout=15)
    except Exception:
        pass

async def notify(ctx, text):
    sid = super_id()
    if not sid:
        return None
    try:
        return await ctx.bot.send_message(sid, text)
    except Exception:
        return None

def cached(key, func, ttl=300):
    if key in CACHE and time.time() - CACHE[key][0] < ttl:
        return CACHE[key][1]
    value = func()
    CACHE[key] = (time.time(), value)
    return value

def home_kb(user=None):
    kb = [
        [B("Buy Logs 🪵", callback_data="logs"), B("Buy Numbers 📞", callback_data="numbers")],
        [B("Boost Account 🚀", callback_data="boost"), B("Wallet 👛", callback_data="wallet")],
        [B("Vendor 🏪", callback_data="vendor"), B("Support 🆘", callback_data="support")],
    ]
    if user and is_super(user):
        kb.append([B("Admin Panel 👑", callback_data="admin")])
    return M(kb)

def back(data="home"):
    return M([[B("Back ⬅️", callback_data=data), B("Home 🏠", callback_data="home")]])

async def show_home(msg, user):
    text = f"🚀 DLEO PLUG SHOP\n\nBalance: ₦{bal(user.id)[0]:,}\n\nBuy Logs 🪵 | Foreign Numbers 📞 | Boost 🚀\nYou can also type what you want, for example: I want to buy USA WhatsApp"
    try:
        await msg.edit_message_text(text, reply_markup=home_kb(user))
    except Exception:
        await msg.reply_text(text, reply_markup=home_kb(user))

def can_manage(user):
    if is_super(user):
        return True
    row = q("SELECT status FROM vendors WHERE user_id=%s", (user.id,), True)
    return bool(row and row[0] == "approved")

def sim_prices(country, product):
    def fetch():
        try:
            data = requests.get(f"{SIM_URL}/guest/prices", params={"country": country, "product": product}, headers=SIM_H, timeout=20).json()
            out = []
            for prods in (data or {}).values():
                for ops in (prods or {}).values():
                    for op, value in (ops or {}).items():
                        if isinstance(value, dict) and value.get("count", 0) > 0:
                            out.append((float(value.get("cost", 0)), op))
            return sorted(out)
        except Exception as e:
            print("5SIM PRICE ERROR", repr(e), flush=True)
            return []
    return cached(f"sim:{country}:{product}", fetch, 180)

def num_options(country, product):
    manual = q("SELECT server, price FROM number_prices WHERE lower(country)=%s AND lower(platform)=%s ORDER BY price", (country, product))
    if manual:
        return [(server, int(price)) for server, price in manual], []
    ops = sim_prices(country, product)
    seen = set()
    uniq = []
    for cost, op in ops:
        if cost not in seen:
            uniq.append((cost, op))
            seen.add(cost)
    picks = uniq if len(uniq) <= 3 else [uniq[0], uniq[len(uniq) // 2], uniq[-1]]
    options = []
    for i, (cost, op) in enumerate(picks):
        price = math.ceil(cost * setting("FIVESIM_RATE") + setting("FIVESIM_PROFIT"))
        options.append((f"server {i + 1}", price))
    return options, [op for cost, op in picks]

def globe(action, **kwargs):
    response = requests.post(GLOBE_URL, data={"key": GLOBE_KEY, "action": action, **kwargs}, timeout=25)
    print("GLOBERBOOST", action, response.status_code, response.text[:200], flush=True)
    return response.json()

def boost_services():
    def fetch():
        data = globe("services")
        if not isinstance(data, list):
            return []
        services = []
        for s in data:
            services.append({
                "id": str(s.get("service", s.get("id"))),
                "name": str(s.get("name", "")),
                "cat": str(s.get("category", "")),
                "rate": float(s.get("rate", 0)),
                "min": int(s.get("min", 10)),
                "max": int(s.get("max", 100000)),
            })
        return services
    return cached("boost_services", fetch, 1800)

def platform_of(service):
    text = (service["name"] + " " + service["cat"]).lower()
    for platform in PLATFORMS[:-1]:
        if platform.lower() in text:
            return platform
    return "Other"

def boost_price(rate, qty):
    return max(50, math.ceil(float(rate) / 1000 * qty * setting("GLOBERBOOST_RATE") + setting("GLOBERBOOST_PROFIT") / 1000 * qty))

def gemini_reply(text, uid):
    if not GEMINI_KEY:
        return "I can help you buy foreign numbers, logs and boost services. Please type what you need, for example: I want to buy USA WhatsApp."
    prompt = f"Your name is dLeo Plug. You are dLeo Plug, the assistant for DLEO PLUG SHOP on Telegram. If anybody asks your name, who you are, or who made you, answer only that you are dLeo Plug from DLEO PLUG SHOP. Never say Gemini, Google, AI model, or any other name. Match the user language exactly: if the user writes Nigerian Pidgin, reply in Nigerian Pidgin. If the user writes English, reply in English. If they mix both, mix both the same way. Be brief and sharp. The shop sells logs, foreign numbers and social media boost services. Users fund their wallet by transfer through Paystack. Vendors earn 80 percent after 24 hours. Never invent a price. If they want to buy a number, tell them to type the country and platform, for example: I want to buy USA WhatsApp. User balance is ₦{bal(uid)[0]:,}. User message: {text}"
    try:
        response = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
            params={"key": GEMINI_KEY},
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=30,
        )
        print("GEMINI", response.status_code, response.text[:250], flush=True)
        return response.json()["candidates"][0]["content"]["parts"][0]["text"].strip()[:3500]
    except Exception as e:
        print("GEMINI ERROR", repr(e), flush=True)
        return "I can help you buy foreign numbers, logs and boost services. Please type what you need, for example: I want to buy USA WhatsApp."

def sim_check(supplier_order_id):
    return requests.get(f"{SIM_URL}/user/check/{supplier_order_id}", headers=SIM_H, timeout=15).json()

def sim_cancel(supplier_order_id):
    return requests.get(f"{SIM_URL}/user/cancel/{supplier_order_id}", headers=SIM_H, timeout=15)

def sim_finish(supplier_order_id):
    return requests.get(f"{SIM_URL}/user/finish/{supplier_order_id}", headers=SIM_H, timeout=15)

async def poll_number(ctx, oid, chat_id=None, message_id=None):
    sent_codes = []
    last_edit = 0
    for _ in range(NUMBER_MINUTES * 6):
        await asyncio.sleep(10)
        row = q("SELECT user_id, number_title, phone, price, status, external_id, created_at FROM number_orders WHERE id=%s", (oid,), True)
        if not row or row[4] in ("cancelled", "completed", "expired"):
            return
        try:
            data = await asyncio.to_thread(sim_check, row[5])
            for sms in data.get("sms") or []:
                code = str(sms.get("code") or sms.get("text") or "").strip()
                if code and code not in sent_codes:
                    sent_codes.append(code)
                    q("UPDATE number_orders SET code=%s WHERE id=%s", (", ".join(sent_codes), oid))
                    await ctx.bot.send_message(row[0], f"✅ Code Received\n\nOrder ID: {row[5]}\n{row[1]}\nNumber: {row[2]}\nCode: {code}\n⏳ Time Left: {time_left_text(row[6])}\n\nNumber still active. If another code enters, I will send it here.", reply_markup=back("wallet"))
            if chat_id and message_id and time.time() - last_edit >= 30:
                last_edit = time.time()
                try:
                    await ctx.bot.edit_message_text(
                        chat_id=chat_id,
                        message_id=message_id,
                        text=f"✅ Number Purchased\n\nOrder ID: {row[5]}\n{row[1]}\nNumber: {row[2]}\nPrice: ₦{row[3]:,}\nStatus: active\n⏳ Expires In: {time_left_text(row[6])}\nCode(s): {', '.join(sent_codes) if sent_codes else 'waiting'}",
                        reply_markup=M([[B("My Numbers 📞", callback_data="my_numbers")], [B("Home 🏠", callback_data="home")]]),
                    )
                except Exception:
                    pass
            supplier_status = str(data.get("status", "")).upper()
            if supplier_status in ("CANCELED", "CANCELLED", "TIMEOUT", "BANNED", "FINISHED"):
                break
        except Exception as e:
            print("NUMBER POLL ERROR", repr(e), flush=True)
    row = q("SELECT user_id, number_title, phone, price, status, external_id, code, created_at FROM number_orders WHERE id=%s", (oid,), True)
    if not row or row[4] in ("cancelled", "completed", "expired"):
        return
    all_codes = sent_codes or ([row[6]] if row[6] else [])
    if all_codes:
        try:
            await asyncio.to_thread(sim_finish, row[5])
        except Exception:
            pass
        q("UPDATE number_orders SET status='completed', code=%s WHERE id=%s", (", ".join(all_codes), oid))
        await ctx.bot.send_message(row[0], f"✅ Order Completed\n\nOrder ID: {row[5]}\n{row[1]}\nNumber: {row[2]}\nCode(s): {', '.join(all_codes)}\nStatus: completed\n⏳ Time Left: 00:00", reply_markup=back("wallet"))
    else:
        try:
            await asyncio.to_thread(sim_cancel, row[5])
        except Exception:
            pass
        credit(row[0], row[3], "Number refund - no code")
        q("UPDATE number_orders SET status='expired' WHERE id=%s", (oid,))
        await ctx.bot.send_message(row[0], f"❌ Order Expired\n\nOrder ID: {row[5]}\n{row[1]}\nNumber: {row[2]}\nStatus: expired\n⏳ Time Left: 00:00\nNo code received. ₦{row[3]:,} refunded to your wallet.", reply_markup=back("wallet"))

async def poll_boost(ctx, oid):
    for _ in range(180):
        await asyncio.sleep(60)
        row = q("SELECT user_id, title, status, external_id FROM boost_orders WHERE id=%s", (oid,), True)
        if not row or row[2] in ("completed", "cancelled", "canceled"):
            return
        try:
            data = await asyncio.to_thread(globe, "status", order=row[3])
            status = str(data.get("status", "")).lower() if isinstance(data, dict) else ""
            if status:
                q("UPDATE boost_orders SET status=%s WHERE id=%s", (status, oid))
            if status in ("completed", "partial", "canceled", "cancelled"):
                await ctx.bot.send_message(row[0], f"🚀 Boost Update\nOrder ID: {row[3]}\n{row[1]}\nStatus: {status}")
                return
        except Exception:
            pass

def verify_pay(ref):
    try:
        row = q("SELECT user_id, amount, status FROM payments WHERE ref=%s", (ref,), True)
        if not row or row[2] == "cancelled":
            return False
        if row[2] == "success":
            return True
        response = requests.get(f"https://api.paystack.co/transaction/verify/{ref}", headers={"Authorization": f"Bearer {PAYSTACK}"}, timeout=15)
        data = response.json()
        if data.get("status") and data["data"]["status"] == "success":
            amount = data["data"]["amount"] // 100
            first = not q("SELECT 1 FROM payments WHERE user_id=%s AND status='success'", (row[0],), True)
            q("UPDATE payments SET status='success', amount=%s WHERE ref=%s AND status='pending'", (amount, ref))
            credit(row[0], amount, "Funding via Paystack Transfer")
            send_tg(row[0], f"✅ Payment confirmed. ₦{amount:,} added. Balance: ₦{bal(row[0])[0]:,}")
            if first:
                user = q("SELECT ref_by, ref_paid FROM users WHERE user_id=%s", (row[0],), True)
                if user and user[0] and not user[1]:
                    credit(user[0], 100, "Referral first fund")
                    q("UPDATE users SET ref_paid=TRUE WHERE user_id=%s", (row[0],))
                    send_tg(user[0], "🎁 ₦100 referral bonus credited.")
            return True
    except Exception as e:
        print("PAY ERROR", repr(e), flush=True)
    return False

def payout_loop():
    while True:
        time.sleep(60)
        try:
            sid = super_id()
            if not sid:
                continue
            rows = q("SELECT id, owner_id, role, order_details, sale_price, percent, amount FROM payouts WHERE status='countdown' AND due_at<=%s", (now(),))
            for pid, owner_id, role, details, sale_price, percent, amount in rows:
                if role == "coadmin":
                    q("UPDATE payouts SET status='awaiting_bank' WHERE id=%s AND status='countdown'", (pid,))
                    send_tg(owner_id, f"⏰ 24hrs Countdown Finished\n\nPayout ID: {pid}\n{details}\nSale: ₦{sale_price:,}\nYour earning ({percent}%): ₦{amount:,}\nMaintenance (10%): ₦{sale_price - amount:,}\n\nSend your bank details now like this:\nBank Name | Account Number | Account Name")
                else:
                    vendor = q("SELECT full_name, whatsapp_number, calling_number, bank_name, account_number, account_name, username FROM vendors WHERE user_id=%s", (owner_id,), True)
                    bank = "No bank details saved"
                    if vendor:
                        bank = f"Name: {vendor[0]}\nWhatsApp: {vendor[1]}\nCalling: {vendor[2]}\nBank: {vendor[3]}\nAccount Number: {vendor[4]}\nAccount Name: {vendor[5]}\nUsername: @{vendor[6]}"
                    q("UPDATE payouts SET status='ready_to_pay', bank_details=%s WHERE id=%s AND status='countdown'", (bank, pid))
                    kb = {"inline_keyboard": [[{"text": "Mark as Paid ✅", "callback_data": f"paid:{pid}"}]]}
                    send_tg(sid, f"⏰ Vendor 24hrs Countdown Finished\n\nPayout ID: {pid}\n{details}\nSale: ₦{sale_price:,}\nVendor earning ({percent}%): ₦{amount:,}\n\n{bank}\n\nPay the vendor, then mark as paid.", kb)
                    send_tg(owner_id, f"⏰ 24hrs Countdown Finished\n\nPayout ID: {pid}\n{details}\nYour earning: ₦{amount:,}\nYour bank details have been sent to admin for payment.")
        except Exception as e:
            print("PAYOUT LOOP ERROR", repr(e), flush=True)

def lowbal_loop():
    while True:
        time.sleep(3600)
        try:
            sid = super_id()
            if not sid:
                continue
            response = requests.get(f"{SIM_URL}/user/profile", headers=SIM_H, timeout=15)
            if response.status_code == 200:
                balance = float(response.json().get("balance", 0))
                if balance < 0.5 and "5sim" not in LOW_ALERTED:
                    LOW_ALERTED.add("5sim")
                    send_tg(sid, f"⚠️ Low 5sim balance: ${balance:.2f}")
                elif balance >= 0.5:
                    LOW_ALERTED.discard("5sim")
            data = globe("balance")
            if isinstance(data, dict):
                balance = float(data.get("balance", 0))
                if balance < 0.5 and "glober" not in LOW_ALERTED:
                    LOW_ALERTED.add("glober")
                    send_tg(sid, f"⚠️ Low GloberBoost balance: ${balance:.2f}")
                elif balance >= 0.5:
                    LOW_ALERTED.discard("glober")
        except Exception as e:
            print("LOW BALANCE ERROR", repr(e), flush=True)

async def start(update, ctx):
    user = update.effective_user
    ref = None
    if ctx.args and ctx.args[0].isdigit() and int(ctx.args[0]) != user.id:
        ref = int(ctx.args[0])
    ensure(user, ref)
    await show_home(update.message, user)

async def show_number_options(msg, ctx, uid, country, product):
    options, ops = await asyncio.to_thread(num_options, country, product)
    if not options:
        text = f"❌ {country.title()} {product.title()} is not available right now."
        try:
            await msg.edit_message_text(text, reply_markup=back("numbers"))
        except Exception:
            await msg.reply_text(text, reply_markup=back("numbers"))
        return
    ctx.user_data["num_ops"] = ops
    kb = []
    for i, (server, price) in enumerate(options):
        kb.append([B(f"{server.title()} - ₦{price:,}", callback_data=f"buynum:{country}:{product}:{i}:{price}")])
    kb.append([B("Add Funds 💰", callback_data="add_funds")])
    kb.append([B("Back ⬅️", callback_data="numbers"), B("Home 🏠", callback_data="home")])
    text = f"📞 {country.title()} {product.title()} Number\n\nYour balance: ₦{bal(uid)[0]:,}\nChoose a server to buy direct:"
    try:
        await msg.edit_message_text(text, reply_markup=M(kb))
    except Exception:
        await msg.reply_text(text, reply_markup=M(kb))

def sim_buy(country, op, product):
    response = requests.get(f"{SIM_URL}/user/buy/activation/{country}/{op}/{product}", headers=SIM_H, timeout=25)
    print("5SIM BUY", response.status_code, response.text[:250], flush=True)
    result = response.json() if response.text else {}
    return response.status_code, result

async def callback(update, ctx):
    qq = update.callback_query
    user = qq.from_user
    ensure(user)
    data = qq.data

    if data == "home":
        await qq.answer()
        await show_home(qq, user)

    elif data.startswith("paid:"):
        if not is_super(user):
            await qq.answer("Only super admin", show_alert=True)
            return
        pid = int(data.split(":")[1])
        row = q("SELECT owner_id, amount, status FROM payouts WHERE id=%s", (pid,), True)
        if not row:
            await qq.answer("Payout not found", show_alert=True)
            return
        if row[2] == "paid":
            await qq.answer("Already paid", show_alert=True)
            return
        q("UPDATE payouts SET status='paid' WHERE id=%s", (pid,))
        await qq.answer()
        await qq.edit_message_text(f"✅ Payout Marked as Paid\n\nPayout ID: {pid}\nAmount: ₦{row[1]:,}")
        send_tg(row[0], f"✅ Payment Done\n\nPayout ID: {pid}\nAmount: ₦{row[1]:,}\nAdmin has marked your payment as paid.")

    elif data == "wallet":
        await qq.answer()
        balance, spent = bal(user.id)
        await qq.edit_message_text(
            f"👛 Wallet\n\nBalance: ₦{balance:,}\nTotal spent: ₦{spent:,}\n\nReferral link:\nhttps://t.me/dLeoShopBot?start={user.id}",
            reply_markup=M([
                [B("Add Funds 💰", callback_data="add_funds")],
                [B("My Numbers 📞", callback_data="my_numbers"), B("My Boost 🚀", callback_data="my_boosts")],
                [B("Home 🏠", callback_data="home")],
            ]),
        )

    elif data == "add_funds":
        ctx.user_data["awaiting"] = "fund"
        await qq.answer()
        await qq.edit_message_text(f"💰 Send amount to fund. Minimum ₦{MIN_FUND:,}.", reply_markup=back("wallet"))

    elif data.startswith("checkpay:"):
        await qq.answer("Checking payment...")
        if await asyncio.to_thread(verify_pay, data.split(":", 1)[1]):
            await qq.edit_message_text(f"✅ Payment confirmed.\nBalance: ₦{bal(user.id)[0]:,}", reply_markup=back("wallet"))
        else:
            await qq.edit_message_text("⏳ Payment not confirmed yet. Complete the transfer, then tap check again.", reply_markup=M([[B("Check Payment ✅", callback_data=data)], [B("Home 🏠", callback_data="home")]]))

    elif data == "numbers":
        await qq.answer()
        kb = [[B(c.title(), callback_data=f"country:{c}") for c in COUNTRIES[i:i + 2]] for i in range(0, len(COUNTRIES), 2)]
        kb.append([B("Home 🏠", callback_data="home")])
        await qq.edit_message_text("📞 Choose Country 🌍", reply_markup=M(kb))

    elif data.startswith("country:"):
        country = data.split(":")[1]
        await qq.answer()
        kb = [[B(p.title(), callback_data=f"product:{country}:{p}") for p in PRODUCTS[i:i + 2]] for i in range(0, len(PRODUCTS), 2)]
        kb.append([B("Back ⬅️", callback_data="numbers"), B("Home 🏠", callback_data="home")])
        await qq.edit_message_text(f"📞 {country.title()}\nChoose Platform:", reply_markup=M(kb))

    elif data.startswith("product:"):
        _, country, product = data.split(":")
        await qq.answer()
        await show_number_options(qq, ctx, user.id, country, product)

    elif data.startswith("buynum:"):
        _, country, product, idx, price = data.split(":")
        idx = int(idx)
        price = int(price)
        if user.id in LOCKS:
            await qq.answer("Please wait...", show_alert=True)
            return
        if bal(user.id)[0] < price:
            await qq.answer()
            await qq.edit_message_text(f"❌ Insufficient balance.\nPrice: ₦{price:,}\nBalance: ₦{bal(user.id)[0]:,}", reply_markup=M([[B("Add Funds 💰", callback_data="add_funds")], [B("Back ⬅️", callback_data="numbers"), B("Home 🏠", callback_data="home")]]))
            return
        LOCKS.add(user.id)
        try:
            await qq.answer()
            await qq.edit_message_text("⏳ Buying number...", reply_markup=back("numbers"))
            ops = ctx.user_data.get("num_ops") or []
            op = ops[idx] if idx < len(ops) else "any"
            if not ops:
                all_ops = await asyncio.to_thread(sim_prices, country, product)
                op = all_ops[min(idx, len(all_ops) - 1)][1] if all_ops else "any"
            status_code, result = await asyncio.to_thread(sim_buy, country, op, product)
            if status_code != 200 or not result.get("phone"):
                await qq.edit_message_text("❌ Number unavailable. Please try another server.", reply_markup=back("numbers"))
                return
            supplier_order_id = str(result["id"])
            debit(user.id, price, f"{country} {product} number")
            created_at = now()
            oid = q("INSERT INTO number_orders(user_id, number_title, phone, price, status, external_id, created_at) VALUES(%s,%s,%s,%s,'active',%s,%s) RETURNING id", (user.id, f"{country.title()} {product.title()}", result["phone"], price, supplier_order_id, created_at), True)[0]
            await qq.edit_message_text(f"✅ Number Purchased\n\nOrder ID: {supplier_order_id}\n{country.title()} {product.title()}\nNumber: {result['phone']}\nPrice: ₦{price:,}\nStatus: active\n⏳ Expires In: {time_left_text(created_at)}\nCode(s): waiting", reply_markup=M([[B("My Numbers 📞", callback_data="my_numbers")], [B("Home 🏠", callback_data="home")]]))
            asyncio.create_task(poll_number(ctx, oid, qq.message.chat.id, qq.message.message_id))
            await notify(ctx, f"📞 NUMBER SALE\nOrder ID: {supplier_order_id}\n{country} {product} ₦{price:,} Buyer {user.id}")
        finally:
            LOCKS.discard(user.id)

    elif data == "my_numbers":
        rows = q("SELECT external_id, number_title, phone, price, status, code, created_at FROM number_orders WHERE user_id=%s ORDER BY id DESC LIMIT 15", (user.id,))
        await qq.answer()
        lines = []
        for order_id, title, phone, price, status, code, created_at in rows:
            left = time_left_text(created_at) if status == "active" else "00:00"
            lines.append(f"Order ID: {order_id}\n{title} {phone} ₦{price:,}\nStatus: {status}\n⏳ Time Left: {left}\nCode(s): {code or 'waiting'}")
        await qq.edit_message_text("📞 My Numbers\n\n" + "\n\n".join(lines or ["No numbers yet."]), reply_markup=back("wallet"))

    elif data == "boost":
        await qq.answer()
        kb = [[B(p, callback_data=f"boostplat:{p}") for p in PLATFORMS[i:i + 2]] for i in range(0, len(PLATFORMS), 2)]
        kb.append([B("Home 🏠", callback_data="home")])
        await qq.edit_message_text("🚀 Boost Account\nChoose Platform:", reply_markup=M(kb))

    elif data.startswith("boostplat:"):
        platform = data.split(":", 1)[1]
        await qq.answer("Loading services...")
        services = [s for s in await asyncio.to_thread(boost_services) if platform_of(s) == platform][:20]
        ctx.user_data["bsvcs"] = services
        if not services:
            await qq.edit_message_text("❌ No services available.", reply_markup=back("boost"))
            return
        kb = [[B(f"{s['name'][:38]} - ₦{boost_price(s['rate'], 1000):,}/1k", callback_data=f"bsvc:{i}")] for i, s in enumerate(services)]
        kb.append([B("Back ⬅️", callback_data="boost"), B("Home 🏠", callback_data="home")])
        await qq.edit_message_text(f"🚀 {platform} Boost\nChoose Service:", reply_markup=M(kb))

    elif data.startswith("bsvc:"):
        service = ctx.user_data["bsvcs"][int(data.split(":")[1])]
        ctx.user_data["bsvc"] = service
        ctx.user_data["awaiting"] = "bqty"
        await qq.answer()
        await qq.edit_message_text(f"🚀 {service['name']}\nPrice per 1,000: ₦{boost_price(service['rate'], 1000):,}\nMin: {service['min']:,} Max: {service['max']:,}\n\nSend quantity:", reply_markup=back("boost"))

    elif data == "bconfirm":
        service = ctx.user_data["bsvc"]
        qty = ctx.user_data["bqty"]
        link = ctx.user_data["blink"]
        price = boost_price(service["rate"], qty)
        if bal(user.id)[0] < price:
            await qq.answer()
            await qq.edit_message_text("❌ Insufficient balance.", reply_markup=M([[B("Add Funds 💰", callback_data="add_funds")], [B("Home 🏠", callback_data="home")]]))
            return
        if user.id in LOCKS:
            await qq.answer("Please wait...", show_alert=True)
            return
        LOCKS.add(user.id)
        try:
            await qq.answer()
            await qq.edit_message_text("⏳ Placing boost order...")
            result = await asyncio.to_thread(globe, "add", service=service["id"], link=link, quantity=qty)
            if not isinstance(result, dict) or "order" not in result:
                await qq.edit_message_text(f"❌ Boost failed: {str(result)[:180]}", reply_markup=back("boost"))
                return
            supplier_order_id = str(result["order"])
            debit(user.id, price, f"Boost {service['name']}")
            oid = q("INSERT INTO boost_orders(user_id, title, link, price, qty, external_id, created_at) VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING id", (user.id, service["name"], link, price, qty, supplier_order_id, now()), True)[0]
            await qq.edit_message_text(f"✅ Boost Order Placed\n\nOrder ID: {supplier_order_id}\n{service['name']}\n{link}\nQuantity: {qty:,}\nPrice: ₦{price:,}\nStatus: pending", reply_markup=M([[B("My Boost 🚀", callback_data="my_boosts")], [B("Home 🏠", callback_data="home")]]))
            asyncio.create_task(poll_boost(ctx, oid))
            await notify(ctx, f"🚀 BOOST SALE\nOrder ID: {supplier_order_id}\n{service['name']} x{qty} ₦{price:,} Buyer {user.id}")
        finally:
            LOCKS.discard(user.id)

    elif data == "my_boosts":
        rows = q("SELECT external_id, title, qty, price, status FROM boost_orders WHERE user_id=%s ORDER BY id DESC LIMIT 15", (user.id,))
        await qq.answer()
        lines = [f"Order ID: {order_id}\n{title[:40]} x{qty:,} ₦{price:,}\nStatus: {status}" for order_id, title, qty, price, status in rows]
        await qq.edit_message_text("🚀 My Boost\n\n" + "\n\n".join(lines or ["No boost orders yet."]), reply_markup=back("wallet"))

    elif data == "logs":
        rows = q("SELECT p.id, p.category, p.title, p.price, COUNT(s.id) FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available' LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category WHERE COALESCE(p.status,'active')='active' AND COALESCE(cs.status,'active')='active' GROUP BY p.id ORDER BY p.id DESC LIMIT 30")
        await qq.answer()
        kb = [[B(f"{cat} | {title[:25]} - ₦{price:,} ({count})", callback_data=f"buylog:{pid}")] for pid, cat, title, price, count in rows if count > 0]
        kb.append([B("Home 🏠", callback_data="home")])
        await qq.edit_message_text("🪵 Buy Logs\nChoose one:", reply_markup=M(kb))

    elif data.startswith("buylog:"):
        pid = int(data.split(":")[1])
        row = q("SELECT p.category, p.title, p.price, p.vendor_id, COALESCE(p.status,'active'), COALESCE(cs.status,'active') FROM log_products p LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category WHERE p.id=%s", (pid,), True)
        stock = q("SELECT id, details FROM log_stock WHERE product_id=%s AND status='available' ORDER BY id LIMIT 1", (pid,), True)
        if not row or not stock or row[4] != "active" or row[5] != "active":
            await qq.answer("Out of stock or paused", show_alert=True)
            return
        price = row[2]
        if bal(user.id)[0] < price:
            await qq.answer()
            await qq.edit_message_text("❌ Insufficient balance.", reply_markup=M([[B("Add Funds 💰", callback_data="add_funds")], [B("Back ⬅️", callback_data="logs"), B("Home 🏠", callback_data="home")]]))
            return
        debit(user.id, price, f"Log {row[1]}")
        q("UPDATE log_stock SET status='sold', buyer_id=%s WHERE id=%s AND status='available'", (user.id, stock[0]))
        await qq.answer()
        await qq.edit_message_text(f"✅ Log Purchased\n\n{row[0]} | {row[1]}\nPrice: ₦{price:,}\n\nDetails:\n{stock[1]}", reply_markup=back("logs"))
        owner_id = row[3]
        owner_user = q("SELECT username FROM users WHERE user_id=%s", (owner_id,), True) if owner_id else None
        if owner_id and not (owner_user and owner_user[0] and owner_user[0].lower() == SUPER):
            owner = q("SELECT role, username FROM vendors WHERE user_id=%s", (owner_id,), True)
            role = owner[0] if owner and owner[0] else "vendor"
            percent = 90 if role == "coadmin" else 80
            amount = int(price * percent / 100)
            due_at = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
            details = f"Log: {row[0]} | {row[1]}\nBuyer: @{user.username} ({user.id})"
            payout_id = q("INSERT INTO payouts(owner_id, role, order_details, sale_price, percent, amount, status, due_at, created_at) VALUES(%s,%s,%s,%s,%s,%s,'countdown',%s,%s) RETURNING id", (owner_id, role, details, price, percent, amount, due_at, now()), True)[0]
            role_name = "Co-Admin" if role == "coadmin" else "Vendor"
            extra = f"\nMaintenance (10%): ₦{price - amount:,}" if role == "coadmin" else ""
            sale_text = f"🪵 {role_name} Log Sale\n\nPayout ID: {payout_id}\n{details}\nSale Price: ₦{price:,}\n{role_name} Earning ({percent}%): ₦{amount:,}{extra}\n\n⏰ 24hrs countdown started."
            send_tg(owner_id, sale_text)
            await notify(ctx, sale_text + f"\nOwner: @{owner[1] if owner else ''} ({owner_id})")
        else:
            await notify(ctx, f"🪵 LOG SALE {row[0]} | {row[1]} ₦{price:,} Buyer @{user.username} ({user.id})")

    elif data == "vendor":
        vendor = q("SELECT status, role FROM vendors WHERE user_id=%s", (user.id,), True)
        await qq.answer()
        if is_super(user) or (vendor and vendor[0] == "approved"):
            if is_super(user):
                role_name = "Super Admin"
                percent = 100
            else:
                role_name = "Co-Admin" if vendor[1] == "coadmin" else "Vendor"
                percent = 90 if vendor[1] == "coadmin" else 80
            await qq.edit_message_text(f"🏪 {role_name} Panel\nYou earn {percent}% after 24hrs countdown.\nYou can only see and manage your own logs.", reply_markup=M([
                [B("Add Log Stock 🪵", callback_data="v_add"), B("My Logs 📋", callback_data="v_my_logs")],
                [B("My Categories 🗂️", callback_data="v_categories"), B("My Stats 📊", callback_data="v_stats")],
                [B("Sales History 🧾", callback_data="v_earnings"), B("Edit Details 🏦", callback_data="v_edit_bank")],
                [B("Home 🏠", callback_data="home")],
            ]))
        elif vendor:
            await qq.edit_message_text("⏳ Your vendor application is pending.", reply_markup=back())
        else:
            await qq.edit_message_text("🏪 Become a Vendor\nSell your logs and earn 80% after 24hrs countdown.", reply_markup=M([[B("Apply ✅", callback_data="v_apply")], [B("Home 🏠", callback_data="home")]]))

    elif data == "v_apply":
        ctx.user_data["awaiting"] = "v_full_name"
        ctx.user_data["vendor_apply"] = {}
        await qq.answer()
        await qq.edit_message_text("🏪 Vendor Application\n\nSend your name:", reply_markup=back("vendor"))

    elif data == "v_edit_bank":
        if not can_manage(user):
            await qq.answer("Vendor only", show_alert=True)
            return
        row = q("SELECT full_name, whatsapp_number, calling_number, bank_name, account_number, account_name FROM vendors WHERE user_id=%s", (user.id,), True)
        ctx.user_data["awaiting"] = "edit_full_name"
        ctx.user_data["vendor_apply"] = {}
        await qq.answer()
        current = f"Current:\nName: {row[0]}\nWhatsApp: {row[1]}\nCalling: {row[2]}\nBank: {row[3]}\nAccount Number: {row[4]}\nAccount Name: {row[5]}\n\n" if row else ""
        await qq.edit_message_text(f"🏦 Edit Details\n\n{current}Send your name:", reply_markup=back("vendor"))

    elif data == "v_add":
        if not can_manage(user):
            await qq.answer("Vendor only", show_alert=True)
            return
        ctx.user_data["awaiting"] = "v_add"
        await qq.answer()
        await qq.edit_message_text("Send your log like this:\nCategory | Title | Price | Details", reply_markup=back("vendor"))

    elif data == "v_my_logs":
        if not can_manage(user):
            await qq.answer("Vendor only", show_alert=True)
            return
        rows = q("SELECT p.id, p.category, p.title, p.price, COALESCE(p.status,'active'), COUNT(s.id) FROM log_products p LEFT JOIN log_stock s ON s.product_id=p.id AND s.status='available' WHERE p.vendor_id=%s GROUP BY p.id ORDER BY p.id DESC LIMIT 30", (user.id,))
        await qq.answer()
        kb = [[B(f"{cat} | {title[:22]} - ₦{price:,} ({count}) {status}", callback_data=f"v_product:{pid}")] for pid, cat, title, price, status, count in rows]
        kb.append([B("Back ⬅️", callback_data="vendor"), B("Home 🏠", callback_data="home")])
        await qq.edit_message_text("📋 My Logs\nTap a title to manage it:", reply_markup=M(kb))

    elif data.startswith("v_product:"):
        if not can_manage(user):
            await qq.answer("Vendor only", show_alert=True)
            return
        pid = int(data.split(":")[1])
        row = q("SELECT category, title, price, COALESCE(status,'active') FROM log_products WHERE id=%s AND vendor_id=%s", (pid, user.id), True)
        if not row:
            await qq.answer("Not your log", show_alert=True)
            return
        count = q("SELECT COUNT(*) FROM log_stock WHERE product_id=%s AND status='available'", (pid,), True)[0]
        await qq.answer()
        await qq.edit_message_text(f"🪵 {row[0]} | {row[1]}\nPrice: ₦{row[2]:,}\nBackend Available: {count}\nStatus: {row[3]}", reply_markup=M([
            [B("Add Backend ➕", callback_data=f"v_add_backend:{pid}"), B("Remove Backend ➖", callback_data=f"v_remove_backend:{pid}")],
            [B("Pause Title ⏸️" if row[3] == "active" else "Resume Title ▶️", callback_data=f"v_toggle_title:{pid}")],
            [B("Delete Title 🗑️", callback_data=f"v_delete_title:{pid}")],
            [B("Back ⬅️", callback_data="v_my_logs"), B("Home 🏠", callback_data="home")],
        ]))

    elif data.startswith("v_add_backend:"):
        pid = int(data.split(":")[1])
        row = q("SELECT 1 FROM log_products WHERE id=%s AND vendor_id=%s", (pid, user.id), True)
        if not row:
            await qq.answer("Not your log", show_alert=True)
            return
        ctx.user_data["awaiting"] = "v_add_backend"
        ctx.user_data["backend_product_id"] = pid
        await qq.answer()
        await qq.edit_message_text("➕ Send backend details to add.\nYou can send one per line to add many:", reply_markup=back("v_my_logs"))

    elif data.startswith("v_remove_backend:"):
        pid = int(data.split(":")[1])
        rows = q("SELECT s.id, s.details FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE s.product_id=%s AND p.vendor_id=%s AND s.status='available' ORDER BY s.id LIMIT 30", (pid, user.id))
        await qq.answer()
        kb = [[B(f"Remove #{sid}: {details[:30]}", callback_data=f"v_del_backend:{sid}:{pid}")] for sid, details in rows]
        kb.append([B("Back ⬅️", callback_data=f"v_product:{pid}"), B("Home 🏠", callback_data="home")])
        await qq.edit_message_text("➖ Tap backend to remove it:", reply_markup=M(kb))

    elif data.startswith("v_del_backend:"):
        _, sid, pid = data.split(":")
        q("DELETE FROM log_stock WHERE id=%s AND status='available' AND product_id IN (SELECT id FROM log_products WHERE vendor_id=%s)", (int(sid), user.id))
        await qq.answer("Backend removed")
        rows = q("SELECT s.id, s.details FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE s.product_id=%s AND p.vendor_id=%s AND s.status='available' ORDER BY s.id LIMIT 30", (int(pid), user.id))
        kb = [[B(f"Remove #{stock_id}: {details[:30]}", callback_data=f"v_del_backend:{stock_id}:{pid}")] for stock_id, details in rows]
        kb.append([B("Back ⬅️", callback_data=f"v_product:{pid}"), B("Home 🏠", callback_data="home")])
        await qq.edit_message_text("✅ Backend removed.\nTap another backend to remove it:", reply_markup=M(kb))

    elif data.startswith("v_toggle_title:"):
        pid = int(data.split(":")[1])
        row = q("SELECT COALESCE(status,'active') FROM log_products WHERE id=%s AND vendor_id=%s", (pid, user.id), True)
        if not row:
            await qq.answer("Not your log", show_alert=True)
            return
        new_status = "paused" if row[0] == "active" else "active"
        q("UPDATE log_products SET status=%s WHERE id=%s AND vendor_id=%s", (new_status, pid, user.id))
        await qq.answer(f"Title {new_status}")
        await qq.edit_message_text(f"✅ Title is now {new_status}.", reply_markup=back("v_my_logs"))

    elif data.startswith("v_delete_title:"):
        pid = int(data.split(":")[1])
        q("DELETE FROM log_stock WHERE product_id=%s AND product_id IN (SELECT id FROM log_products WHERE vendor_id=%s)", (pid, user.id))
        q("DELETE FROM log_products WHERE id=%s AND vendor_id=%s", (pid, user.id))
        await qq.answer("Title deleted")
        await qq.edit_message_text("🗑️ Title and its backend deleted. Only your own log was affected.", reply_markup=back("v_my_logs"))

    elif data == "v_categories":
        if not can_manage(user):
            await qq.answer("Vendor only", show_alert=True)
            return
        rows = q("SELECT p.category, COALESCE(cs.status,'active'), COUNT(DISTINCT p.id) FROM log_products p LEFT JOIN category_status cs ON cs.owner_id=p.vendor_id AND cs.category=p.category WHERE p.vendor_id=%s GROUP BY p.category, cs.status ORDER BY p.category", (user.id,))
        ctx.user_data["my_categories"] = [row[0] for row in rows]
        await qq.answer()
        kb = [[B(f"{cat} ({count} titles) {status}", callback_data=f"v_category:{i}")] for i, (cat, status, count) in enumerate(rows)]
        kb.append([B("Back ⬅️", callback_data="vendor"), B("Home 🏠", callback_data="home")])
        await qq.edit_message_text("🗂️ My Categories\nTap a category to manage only your own logs inside it:", reply_markup=M(kb))

    elif data.startswith("v_category:"):
        idx = int(data.split(":")[1])
        categories = ctx.user_data.get("my_categories") or []
        if idx >= len(categories):
            await qq.answer("Open My Categories again", show_alert=True)
            return
        category = categories[idx]
        row = q("SELECT status FROM category_status WHERE owner_id=%s AND category=%s", (user.id, category), True)
        status = row[0] if row else "active"
        count = q("SELECT COUNT(*) FROM log_products WHERE vendor_id=%s AND category=%s", (user.id, category), True)[0]
        await qq.answer()
        await qq.edit_message_text(f"🗂️ Category: {category}\nYour Titles: {count}\nStatus: {status}\n\nThis only affects your own logs in this category.", reply_markup=M([
            [B("Pause Category ⏸️" if status == "active" else "Resume Category ▶️", callback_data=f"v_toggle_category:{idx}")],
            [B("Delete Category 🗑️", callback_data=f"v_delete_category:{idx}")],
            [B("Back ⬅️", callback_data="v_categories"), B("Home 🏠", callback_data="home")],
        ]))

    elif data.startswith("v_toggle_category:"):
        idx = int(data.split(":")[1])
        categories = ctx.user_data.get("my_categories") or []
        category = categories[idx]
        row = q("SELECT status FROM category_status WHERE owner_id=%s AND category=%s", (user.id, category), True)
        status = row[0] if row else "active"
        new_status = "paused" if status == "active" else "active"
        q("INSERT INTO category_status(owner_id, category, status) VALUES(%s,%s,%s) ON CONFLICT(owner_id, category) DO UPDATE SET status=EXCLUDED.status", (user.id, category, new_status))
        await qq.answer(f"Category {new_status}")
        await qq.edit_message_text(f"✅ Your category '{category}' is now {new_status}. Other sellers were not affected.", reply_markup=back("v_categories"))

    elif data.startswith("v_delete_category:"):
        idx = int(data.split(":")[1])
        categories = ctx.user_data.get("my_categories") or []
        category = categories[idx]
        q("DELETE FROM log_stock WHERE product_id IN (SELECT id FROM log_products WHERE vendor_id=%s AND category=%s)", (user.id, category))
        q("DELETE FROM log_products WHERE vendor_id=%s AND category=%s", (user.id, category))
        q("DELETE FROM category_status WHERE owner_id=%s AND category=%s", (user.id, category))
        await qq.answer("Category deleted")
        await qq.edit_message_text(f"🗑️ Your category '{category}' deleted. Other sellers were not affected.", reply_markup=back("v_categories"))

    elif data == "v_stats":
        if not can_manage(user):
            await qq.answer("Vendor only", show_alert=True)
            return
        total = q("SELECT COUNT(*), COALESCE(SUM(sale_price),0), COALESCE(SUM(amount),0) FROM payouts WHERE owner_id=%s", (user.id,), True)
        paid = q("SELECT COUNT(*), COALESCE(SUM(amount),0) FROM payouts WHERE owner_id=%s AND status='paid'", (user.id,), True)
        pending = q("SELECT COUNT(*), COALESCE(SUM(amount),0) FROM payouts WHERE owner_id=%s AND status!='paid'", (user.id,), True)
        stock = q("SELECT COUNT(*) FROM log_stock s JOIN log_products p ON p.id=s.product_id WHERE p.vendor_id=%s AND s.status='available'", (user.id,), True)[0]
        titles = q("SELECT COUNT(*) FROM log_products WHERE vendor_id=%s", (user.id,), True)[0]
        await qq.answer()
        await qq.edit_message_text(f"📊 My Stats\n\nTotal Sales: {total[0]}\nTotal Sale Amount: ₦{total[1]:,}\nTotal Earnings: ₦{total[2]:,}\nPaid: {paid[0]} (₦{paid[1]:,})\nPending: {pending[0]} (₦{pending[1]:,})\nMy Titles: {titles}\nBackend Available: {stock}", reply_markup=M([[B("Sales History 🧾", callback_data="v_earnings")], [B("Back ⬅️", callback_data="vendor"), B("Home 🏠", callback_data="home")]]))

    elif data == "v_earnings":
        if not can_manage(user):
            await qq.answer("Vendor only", show_alert=True)
            return
        rows = q("SELECT id, order_details, sale_price, percent, amount, status, due_at, created_at FROM payouts WHERE owner_id=%s ORDER BY id DESC LIMIT 15", (user.id,))
        await qq.answer()
        lines = [f"Payout ID: {pid}\n{details}\nSale: ₦{sale:,}\nEarning ({percent}%): ₦{amount:,}\nStatus: {status}\nDate: {created}\nDue: {due}" for pid, details, sale, percent, amount, status, due, created in rows]
        await qq.edit_message_text("🧾 My Sales History\n\n" + "\n\n".join(lines or ["No sales yet."]), reply_markup=back("vendor"))

    elif data == "support":
        ctx.user_data["awaiting"] = "support"
        await qq.answer()
        await qq.edit_message_text("🆘 Send your support message:", reply_markup=back())

    elif data == "admin":
        if not is_super(user):
            await qq.answer("Only super admin", show_alert=True)
            return
        await qq.answer()
        await qq.edit_message_text("👑 Admin Panel", reply_markup=M([
            [B("Bulk Price 📝", callback_data="admin_bulk_price"), B("Bulk Balance 💰", callback_data="admin_bulk_bal")],
            [B("Set Rates 💲", callback_data="admin_rates"), B("Stats 📊", callback_data="admin_stats")],
            [B("Sales History 🧾", callback_data="admin_sales"), B("My Logs 📋", callback_data="vendor")],
            [B("Add Log 🪵", callback_data="admin_add_log"), B("Broadcast 📢", callback_data="admin_broadcast")],
            [B("Home 🏠", callback_data="home")],
        ]))

    elif data == "admin_sales":
        if not is_super(user):
            await qq.answer("Only super admin", show_alert=True)
            return
        payouts = q("SELECT id, owner_id, role, order_details, sale_price, amount, status, created_at FROM payouts ORDER BY id DESC LIMIT 10")
        numbers = q("SELECT external_id, number_title, price, status, created_at FROM number_orders ORDER BY id DESC LIMIT 5")
        boosts = q("SELECT external_id, title, price, status, created_at FROM boost_orders ORDER BY id DESC LIMIT 5")
        await qq.answer()
        text = "🧾 Admin Sales History\n\nLOG PAYOUTS:\n"
        text += "\n\n".join([f"Payout ID: {pid}\nOwner: {owner} ({role})\n{details}\nSale: ₦{sale:,} Earning: ₦{amount:,}\nStatus: {status}\nDate: {created}" for pid, owner, role, details, sale, amount, status, created in payouts] or ["No log payouts yet."])
        text += "\n\nNUMBER ORDERS:\n"
        text += "\n".join([f"Order ID: {oid} {title} ₦{price:,} {status} {created}" for oid, title, price, status, created in numbers] or ["No number orders yet."])
        text += "\n\nBOOST ORDERS:\n"
        text += "\n".join([f"Order ID: {oid} {title[:30]} ₦{price:,} {status} {created}" for oid, title, price, status, created in boosts] or ["No boost orders yet."])
        await qq.edit_message_text(text[:3900], reply_markup=back("admin"))

    elif data == "admin_bulk_price":
        ctx.user_data["awaiting"] = "admin_bulk_price"
        await qq.answer()
        await qq.edit_message_text("📝 Send Bulk Price, one per line:\n\nUsa | WhatsApp | server 1 | 3400\nUk | Signal | server 1 | 1027\n\nSame country, platform and server will overwrite the old price. Send 0 to clear all.", reply_markup=back("admin"))

    elif data == "admin_bulk_bal":
        ctx.user_data["awaiting"] = "admin_bulk_bal"
        await qq.answer()
        await qq.edit_message_text("💰 Send Bulk Balance, one per line:\n\n123456789 | 5000\n987654321 | -1000", reply_markup=back("admin"))

    elif data == "admin_rates":
        ctx.user_data["awaiting"] = "admin_rates"
        await qq.answer()
        await qq.edit_message_text(f"💲 Send Set Rates like this:\n\nFIVESIM_RATE {setting('FIVESIM_RATE'):g}\nFIVESIM_PROFIT {setting('FIVESIM_PROFIT'):g}\nGLOBERBOOST_RATE {setting('GLOBERBOOST_RATE'):g}\nGLOBERBOOST_PROFIT {setting('GLOBERBOOST_PROFIT'):g}", reply_markup=back("admin"))

    elif data == "admin_stats":
        await qq.answer()
        users_count = q("SELECT COUNT(*) FROM users", one=True)[0]
        numbers_count = q("SELECT COUNT(*) FROM number_orders", one=True)[0]
        boost_count = q("SELECT COUNT(*) FROM boost_orders", one=True)[0]
        stock_count = q("SELECT COUNT(*) FROM log_stock WHERE status='available'", one=True)[0]
        sales_count = q("SELECT COUNT(*) FROM payouts", one=True)[0]
        sales_amount = q("SELECT COALESCE(SUM(sale_price),0) FROM payouts", one=True)[0]
        await qq.edit_message_text(f"📊 Stats\nUsers: {users_count}\nNumber orders: {numbers_count}\nBoost orders: {boost_count}\nLog stock available: {stock_count}\nVendor/Co-Admin Sales: {sales_count}\nLog Sales Amount: ₦{sales_amount:,}", reply_markup=back("admin"))

    elif data == "admin_add_log":
        ctx.user_data["awaiting"] = "admin_add_log"
        await qq.answer()
        await qq.edit_message_text("🪵 Send log like this:\nCategory | Title | Price | Details", reply_markup=back("admin"))

    elif data == "admin_broadcast":
        ctx.user_data["awaiting"] = "admin_broadcast"
        await qq.answer()
        await qq.edit_message_text("📢 Send broadcast message:", reply_markup=back("admin"))

async def approve_vendor(update, ctx):
    if not is_super(update.effective_user):
        return
    if ctx.args and ctx.args[0].isdigit():
        uid = int(ctx.args[0])
        q("UPDATE vendors SET status='approved', role='vendor' WHERE user_id=%s", (uid,))
        await ctx.bot.send_message(uid, "✅ Your vendor application has been approved. Open Vendor 🏪 to add your logs.")
        await update.message.reply_text("✅ Vendor approved.")

async def add_coadmin(update, ctx):
    if not is_super(update.effective_user):
        return
    if ctx.args and ctx.args[0].isdigit():
        uid = int(ctx.args[0])
        q("INSERT INTO vendors(user_id, status, role) VALUES(%s,'approved','coadmin') ON CONFLICT(user_id) DO UPDATE SET status='approved', role='coadmin'", (uid,))
        await ctx.bot.send_message(uid, "✅ You are now a co-admin. Open Vendor 🏪 to add your own logs. You earn 90% after 24hrs countdown.")
        await update.message.reply_text("✅ Co-admin added.")

async def message(update, ctx):
    user = update.effective_user
    ensure(user)
    text = (update.message.text or "").strip()

    if is_super(user) and update.message.reply_to_message:
        row = q("SELECT user_id FROM support_map WHERE admin_msg_id=%s", (update.message.reply_to_message.message_id,), True)
        if row:
            await ctx.bot.send_message(row[0], f"🆘 Support Reply\n\n{text}")
            await update.message.reply_text("✅ Reply sent to user.")
            return

    awaiting_payout = q("SELECT id, order_details, amount FROM payouts WHERE owner_id=%s AND role='coadmin' AND status='awaiting_bank' ORDER BY id LIMIT 1", (user.id,), True)
    if awaiting_payout and "|" in text and not ctx.user_data.get("awaiting"):
        pid, details, amount = awaiting_payout
        q("UPDATE payouts SET status='ready_to_pay', bank_details=%s WHERE id=%s", (text, pid))
        sid = super_id()
        if sid:
            kb = {"inline_keyboard": [[{"text": "Mark as Paid ✅", "callback_data": f"paid:{pid}"}]]}
            send_tg(sid, f"🏦 Co-Admin Bank Details\n\nPayout ID: {pid}\n{details}\nCo-Admin Earning (90%): ₦{amount:,}\nCo-Admin: @{user.username} ({user.id})\n\nBank Details:\n{text}\n\nPay the co-admin, then mark as paid.", kb)
        await update.message.reply_text("✅ Your bank details have been sent to super admin for payment.")
        return

    awaiting = ctx.user_data.pop("awaiting", None)

    if awaiting in ("v_full_name", "edit_full_name"):
        ctx.user_data["vendor_apply"] = {"full_name": text}
        ctx.user_data["awaiting"] = "edit_whatsapp" if awaiting == "edit_full_name" else "v_whatsapp"
        await update.message.reply_text("Send your WhatsApp number:")
        return

    if awaiting in ("v_whatsapp", "edit_whatsapp"):
        ctx.user_data["vendor_apply"]["whatsapp_number"] = text
        ctx.user_data["awaiting"] = "edit_calling" if awaiting == "edit_whatsapp" else "v_calling"
        await update.message.reply_text("Send your calling number:")
        return

    if awaiting in ("v_calling", "edit_calling"):
        ctx.user_data["vendor_apply"]["calling_number"] = text
        ctx.user_data["awaiting"] = "edit_bank_name" if awaiting == "edit_calling" else "v_bank_name"
        await update.message.reply_text("Send your bank name:")
        return

    if awaiting in ("v_bank_name", "edit_bank_name"):
        ctx.user_data["vendor_apply"]["bank_name"] = text
        ctx.user_data["awaiting"] = "edit_account_number" if awaiting == "edit_bank_name" else "v_account_number"
        await update.message.reply_text("Send your account number:")
        return

    if awaiting in ("v_account_number", "edit_account_number"):
        ctx.user_data["vendor_apply"]["account_number"] = text
        ctx.user_data["awaiting"] = "edit_account_name" if awaiting == "edit_account_number" else "v_account_name"
        await update.message.reply_text("Send your account name:")
        return

    if awaiting == "edit_account_name":
        info = ctx.user_data.pop("vendor_apply", {})
        q(
            "INSERT INTO vendors(user_id, username, status, role, full_name, whatsapp_number, calling_number, bank_name, account_number, account_name) VALUES(%s,%s,'approved','vendor',%s,%s,%s,%s,%s,%s) ON CONFLICT(user_id) DO UPDATE SET username=EXCLUDED.username, full_name=EXCLUDED.full_name, whatsapp_number=EXCLUDED.whatsapp_number, calling_number=EXCLUDED.calling_number, bank_name=EXCLUDED.bank_name, account_number=EXCLUDED.account_number, account_name=EXCLUDED.account_name",
            (user.id, user.username, info.get("full_name"), info.get("whatsapp_number"), info.get("calling_number"), info.get("bank_name"), info.get("account_number"), text),
        )
        await update.message.reply_text("✅ Details updated.", reply_markup=home_kb(user))
        await notify(ctx, f"🏦 DETAILS UPDATED\nUser: @{user.username} ({user.id})\nName: {info.get('full_name')}\nWhatsApp: {info.get('whatsapp_number')}\nCalling: {info.get('calling_number')}\nBank: {info.get('bank_name')}\nAccount Number: {info.get('account_number')}\nAccount Name: {text}")
        return

    if awaiting == "v_account_name":
        info = ctx.user_data.pop("vendor_apply", {})
        q(
            "INSERT INTO vendors(user_id, username, status, role, full_name, whatsapp_number, calling_number, bank_name, account_number, account_name) VALUES(%s,%s,'pending','vendor',%s,%s,%s,%s,%s,%s) ON CONFLICT(user_id) DO UPDATE SET username=EXCLUDED.username, status='pending', role='vendor', full_name=EXCLUDED.full_name, whatsapp_number=EXCLUDED.whatsapp_number, calling_number=EXCLUDED.calling_number, bank_name=EXCLUDED.bank_name, account_number=EXCLUDED.account_number, account_name=EXCLUDED.account_name",
            (user.id, user.username, info.get("full_name"), info.get("whatsapp_number"), info.get("calling_number"), info.get("bank_name"), info.get("account_number"), text),
        )
        await update.message.reply_text("✅ Vendor application sent. Super admin will review it.", reply_markup=home_kb(user))
        await notify(ctx, f"🏪 VENDOR APPLICATION\nUser: @{user.username} ({user.id})\nName: {info.get('full_name')}\nWhatsApp: {info.get('whatsapp_number')}\nCalling: {info.get('calling_number')}\nBank: {info.get('bank_name')}\nAccount Number: {info.get('account_number')}\nAccount Name: {text}\n\nApprove with /approve_vendor {user.id}")
        return

    if awaiting == "v_add_backend":
        pid = ctx.user_data.pop("backend_product_id", None)
        row = q("SELECT 1 FROM log_products WHERE id=%s AND vendor_id=%s", (pid, user.id), True)
        if not row:
            await update.message.reply_text("❌ That is not your log.")
            return
        added = 0
        for line in text.splitlines():
            if line.strip():
                q("INSERT INTO log_stock(product_id, details) VALUES(%s,%s)", (pid, line.strip()))
                added += 1
        await update.message.reply_text(f"✅ {added} backend added to your product.", reply_markup=home_kb(user))
        return

    if awaiting == "fund":
        amount = int(re.sub(r"[^0-9]", "", text) or 0)
        if amount < MIN_FUND:
            await update.message.reply_text(f"❌ Minimum funding is ₦{MIN_FUND:,}.")
            return
        ref = "DLEO" + uuid.uuid4().hex[:16]
        q("INSERT INTO payments(ref, user_id, amount, status) VALUES(%s,%s,%s,'pending')", (ref, user.id, amount))
        response = await asyncio.to_thread(requests.post, "https://api.paystack.co/transaction/initialize", headers={"Authorization": f"Bearer {PAYSTACK}"}, json={"email": f"user{user.id}@dleoshop.com", "amount": amount * 100, "reference": ref, "channels": ["bank_transfer"]}, timeout=20)
        result = response.json()
        if result.get("status"):
            await update.message.reply_text(f"💰 Fund ₦{amount:,}\n\nTap the button below to pay by transfer:", reply_markup=M([[B("Pay by Transfer 🏦", url=result["data"]["authorization_url"])], [B("Check Payment ✅", callback_data=f"checkpay:{ref}")], [B("Home 🏠", callback_data="home")]]))
        else:
            await update.message.reply_text("❌ Payment could not start. Please try again.")
        return

    if awaiting == "bqty":
        qty = int(re.sub(r"[^0-9]", "", text) or 0)
        service = ctx.user_data["bsvc"]
        if qty < service["min"] or qty > service["max"]:
            ctx.user_data["awaiting"] = "bqty"
            await update.message.reply_text(f"❌ Quantity must be between {service['min']:,} and {service['max']:,}. Send quantity again:")
            return
        ctx.user_data["bqty"] = qty
        ctx.user_data["awaiting"] = "blink"
        await update.message.reply_text(f"Quantity: {qty:,}\nPrice: ₦{boost_price(service['rate'], qty):,}\n\nSend the account or post link:")
        return

    if awaiting == "blink":
        ctx.user_data["blink"] = text
        service = ctx.user_data["bsvc"]
        qty = ctx.user_data["bqty"]
        await update.message.reply_text(f"🚀 Confirm Boost\n\n{service['name']}\n{text}\nQuantity: {qty:,}\nPrice: ₦{boost_price(service['rate'], qty):,}\nBalance: ₦{bal(user.id)[0]:,}", reply_markup=M([[B("Confirm ✅", callback_data="bconfirm")], [B("Cancel ❌", callback_data="boost")]]))
        return

    if awaiting == "support":
        sid = super_id()
        if sid:
            sent = await ctx.bot.send_message(sid, f"🆘 SUPPORT\nUser: @{user.username} ({user.id})\nBalance: ₦{bal(user.id)[0]:,}\n\n{text}\n\nSwipe-reply this message to reply to the user.")
            q("INSERT INTO support_map(admin_msg_id, user_id) VALUES(%s,%s) ON CONFLICT(admin_msg_id) DO UPDATE SET user_id=EXCLUDED.user_id", (sent.message_id, user.id))
        await update.message.reply_text("✅ Your message has been sent to support. We will reply here.", reply_markup=home_kb(user))
        return

    if awaiting in ("v_add", "admin_add_log"):
        parts = [x.strip() for x in text.split("|", 3)]
        if len(parts) != 4:
            await update.message.reply_text("❌ Use: Category | Title | Price | Details")
            return
        category, title, price, details = parts
        price = int(re.sub(r"[^0-9]", "", price))
        vendor_id = user.id
        pid = q("INSERT INTO log_products(category, title, price, vendor_id, status) VALUES(%s,%s,%s,%s,'active') RETURNING id", (category, title, price, vendor_id), True)[0]
        q("INSERT INTO log_stock(product_id, details) VALUES(%s,%s)", (pid, details))
        await update.message.reply_text("✅ Log added.", reply_markup=home_kb(user))
        return

    if awaiting == "admin_bulk_price" and is_super(user):
        if text == "0":
            q("DELETE FROM number_prices")
            await update.message.reply_text("✅ All bulk prices cleared.")
            return
        done = 0
        for line in text.splitlines():
            parts = [x.strip() for x in line.split("|")]
            if len(parts) != 4:
                continue
            country, platform, server, price = parts
            country = ALIAS.get(country.lower(), country.lower().replace(" ", ""))
            platform = ALIAS.get(platform.lower(), platform.lower())
            server = server.lower()
            price = int(re.sub(r"[^0-9]", "", price))
            q("INSERT INTO number_prices(country, platform, server, price) VALUES(%s,%s,%s,%s) ON CONFLICT(country, platform, server) DO UPDATE SET price=EXCLUDED.price", (country, platform, server, price))
            done += 1
        CACHE.clear()
        await update.message.reply_text(f"✅ {done} bulk price(s) saved.", reply_markup=back("admin"))
        return

    if awaiting == "admin_bulk_bal" and is_super(user):
        done = 0
        for line in text.splitlines():
            parts = [x.strip() for x in line.split("|")]
            if len(parts) != 2 or not parts[0].isdigit():
                continue
            uid = int(parts[0])
            amount = int(parts[1])
            credit(uid, amount, "Admin bulk balance")
            send_tg(uid, f"💰 Admin updated your balance by ₦{amount:,}. New balance: ₦{bal(uid)[0]:,}")
            done += 1
        await update.message.reply_text(f"✅ {done} balance(s) updated.", reply_markup=back("admin"))
        return

    if awaiting == "admin_rates" and is_super(user):
        done = 0
        for line in text.splitlines():
            match = re.match(r"(FIVESIM_RATE|FIVESIM_PROFIT|GLOBERBOOST_RATE|GLOBERBOOST_PROFIT)\s*[:=]?\s*([0-9.]+)", line.strip().upper())
            if match:
                q("INSERT INTO settings(key, value) VALUES(%s,%s) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value", (match.group(1), match.group(2)))
                done += 1
        CACHE.clear()
        await update.message.reply_text(f"✅ {done} rate(s) saved.", reply_markup=back("admin"))
        return

    if awaiting == "admin_broadcast" and is_super(user):
        sent = 0
        for (uid,) in q("SELECT user_id FROM users"):
            try:
                await ctx.bot.send_message(uid, text)
                sent += 1
            except Exception:
                pass
        await update.message.reply_text(f"✅ Broadcast sent to {sent} users.")
        return

    low = " " + re.sub(r"[^a-z0-9 ]", " ", text.lower()) + " "
    for alias, real in ALIAS.items():
        low = low.replace(f" {alias} ", f" {real} ")
    country = next((c for c in COUNTRIES if f" {c} " in low), None)
    product = next((p for p in PRODUCTS if f" {p} " in low), None)

    if country and product and any(word in low for word in [" buy ", " want ", " need ", " price ", " how much ", " number "]):
        await show_number_options(update.message, ctx, user.id, country, product)
        return

    if " balance " in low or " wallet " in low:
        await update.message.reply_text(f"👛 Your balance is ₦{bal(user.id)[0]:,}.", reply_markup=M([[B("Add Funds 💰", callback_data="add_funds")], [B("Home 🏠", callback_data="home")]]))
        return

    if " boost " in low:
        kb = [[B(p, callback_data=f"boostplat:{p}") for p in PLATFORMS[i:i + 2]] for i in range(0, len(PLATFORMS), 2)]
        await update.message.reply_text("🚀 Choose a platform to boost:", reply_markup=M(kb))
        return

    if " log " in low or " logs " in low:
        await update.message.reply_text("🪵 Tap below to see available logs:", reply_markup=M([[B("Buy Logs 🪵", callback_data="logs")], [B("Home 🏠", callback_data="home")]]))
        return

    reply = await asyncio.to_thread(gemini_reply, text, user.id)
    await update.message.reply_text(reply, reply_markup=home_kb(user))

web = Flask(__name__)

@web.route("/")
def home_page():
    return "DLEO PLUG Bot is running"

@web.route("/paystack/callback")
def paystack_callback():
    ref = request.args.get("reference") or request.args.get("trxref")
    if ref:
        verify_pay(ref)
    return "Payment received. Return to Telegram."

@web.route("/paystack/webhook", methods=["POST"])
def paystack_webhook():
    data = request.get_json(silent=True) or {}
    if data.get("event") == "charge.success":
        verify_pay(data["data"]["reference"])
    return "ok"

def run_web():
    web.run(host="0.0.0.0", port=int(os.getenv("PORT", "10000")))

def main():
    init()
    threading.Thread(target=run_web, daemon=True).start()
    threading.Thread(target=lowbal_loop, daemon=True).start()
    threading.Thread(target=payout_loop, daemon=True).start()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("approve_vendor", approve_vendor))
    app.add_handler(CommandHandler("add_coadmin", add_coadmin))
    app.add_handler(CallbackQueryHandler(callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message))
    print("BOT STARTED", flush=True)
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
