import os, json, time, math, threading, requests, psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime, timezone

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
FIVESIM_KEY = os.getenv("FIVESIM_API_KEY", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
DATABASE_URL = os.getenv("DATABASE_URL", "")
API = f"https://api.telegram.org/bot{BOT_TOKEN}"
states = {}

COUNTRIES = [("USA 🇺🇸","usa"),("UK 🇬🇧","england"),("Canada 🇨🇦","canada"),("Germany 🇩🇪","germany"),("France 🇫🇷","france"),("Netherlands 🇳🇱","netherlands"),("Spain 🇪🇸","spain"),("Italy 🇮🇹","italy"),("Poland 🇵🇱","poland"),("Indonesia 🇮🇩","indonesia"),("Philippines 🇵🇭","philippines"),("Vietnam 🇻🇳","vietnam"),("India 🇮🇳","india"),("Brazil 🇧🇷","brazil"),("Mexico 🇲🇽","mexico"),("South Africa 🇿🇦","southafrica"),("Nigeria 🇳🇬","nigeria"),("Kenya 🇰🇪","kenya"),("Australia 🇦🇺","australia"),("Japan 🇯🇵","japan")]
PLATFORMS = [("WhatsApp","whatsapp"),("Telegram","telegram"),("Facebook","facebook"),("Instagram","instagram"),("TikTok","tiktok"),("Twitter/X","twitter"),("Google","google"),("Signal","signal"),("Discord","discord"),("Netflix","netflix"),("Amazon","amazon"),("Microsoft","microsoft"),("Apple","apple"),("PayPal","paypal"),("Binance","binance"),("Other","other")]

def db():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)

def q(sql, p=(), one=False):
    sql = sql.replace("?", "%s")
    c = db(); cur = c.cursor(); cur.execute(sql, p)
    rows = []
    if cur.description:
        rows = cur.fetchall()
    c.commit(); cur.close(); c.close()
    return (rows[0] if rows else None) if one else rows

def insert(sql, p=()):
    sql = sql.replace("?", "%s") + " RETURNING id"
    c = db(); cur = c.cursor(); cur.execute(sql, p)
    oid = cur.fetchone()["id"]; c.commit(); cur.close(); c.close()
    return oid

def init():
    stmts = [
    "CREATE TABLE IF NOT EXISTS users(id BIGINT PRIMARY KEY, username TEXT, balance DOUBLE PRECISION DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT)",
    "CREATE TABLE IF NOT EXISTS categories(id SERIAL PRIMARY KEY, name TEXT)",
    "CREATE TABLE IF NOT EXISTS products(id SERIAL PRIMARY KEY, category_id INTEGER, name TEXT, price DOUBLE PRECISION)",
    "CREATE TABLE IF NOT EXISTS logs(id SERIAL PRIMARY KEY, product_id INTEGER, content TEXT, status TEXT DEFAULT 'available')",
    "CREATE TABLE IF NOT EXISTS orders(id SERIAL PRIMARY KEY, user_id BIGINT, kind TEXT, details TEXT, price DOUBLE PRECISION, status TEXT, fivesim_id TEXT, phone TEXT, expires TEXT, sent_codes TEXT DEFAULT '[]', message_id BIGINT)",
    "CREATE TABLE IF NOT EXISTS support_map(admin_msg_id BIGINT PRIMARY KEY, user_id BIGINT)",
    "CREATE TABLE IF NOT EXISTS support_active(user_id BIGINT PRIMARY KEY, order_id INTEGER)",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS username TEXT",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS balance DOUBLE PRECISION DEFAULT 0",
    "ALTER TABLE products ADD COLUMN IF NOT EXISTS category_id INTEGER",
    "ALTER TABLE products ADD COLUMN IF NOT EXISTS price DOUBLE PRECISION",
    "ALTER TABLE logs ADD COLUMN IF NOT EXISTS product_id INTEGER",
    "ALTER TABLE logs ADD COLUMN IF NOT EXISTS content TEXT",
    "ALTER TABLE logs ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'available'",
    "INSERT INTO settings(k,v) VALUES('rate','1600') ON CONFLICT(k) DO NOTHING",
    "INSERT INTO settings(k,v) VALUES('profit','1000') ON CONFLICT(k) DO NOTHING",
    ]
    for s in stmts:
        try: q(s)
        except Exception as e: print("init", e)

def setting(k):
    r = q("SELECT v FROM settings WHERE k=?", (k,), True)
    return float(str(r["v"]).replace(",", "")) if r else 0

def set_setting(k, v):
    q("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=EXCLUDED.v", (k, str(v).replace(",", "").strip()))

def money(x): return f"₦{float(x or 0):,.0f}"
def calc(cost): return math.ceil(float(cost) * setting("rate") + setting("profit"))

def tg(method, **data):
    try: return requests.post(f"{API}/{method}", json=data, timeout=35).json()
    except Exception as e: print(method, e); return {}

def send(uid, text, kb=None):
    d = {"chat_id": uid, "text": text, "parse_mode": "HTML"}
    if kb: d["reply_markup"] = {"inline_keyboard": kb}
    return tg("sendMessage", **d).get("result", {}).get("message_id")

def edit(uid, mid, text, kb=None):
    tg("editMessageText", chat_id=uid, message_id=mid, text=text, parse_mode="HTML", reply_markup={"inline_keyboard": kb or []})

def btn(text, data): return {"text": text, "callback_data": data}
def rows(items, n=2): return [items[i:i+n] for i in range(0, len(items), n)]

def ensure_user(u):
    q("INSERT INTO users(id,username) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET username=EXCLUDED.username", (u["id"], u.get("username","")))

def balance(uid):
    r = q("SELECT balance FROM users WHERE id=?", (uid,), True)
    return r["balance"] if r and r["balance"] else 0

def main_menu(uid):
    kb = [[btn("Buy Numbers 📱","numbers"), btn("Buy Logs 🪵","buy_logs")],
          [btn("Wallet 👛","wallet"), btn("My Orders 📦","my_orders")],
          [btn("Support 🎧","support")]]
    if uid == ADMIN_ID: kb.append([btn("Admin Panel ⚙️","admin")])
    send(uid, f"👋 <b>Welcome</b>\nBalance: <b>{money(balance(uid))}</b>\n\nChoose wetin you wan do:", kb)

def fivesim(path):
    r = requests.get(f"https://5sim.net/v1{path}", headers={"Authorization": f"Bearer {FIVESIM_KEY}", "Accept":"application/json"}, timeout=30)
    return r.json()

def get_servers(country, product):
    data = fivesim(f"/guest/prices?country={country}&product={product}")
    ops = []
    try:
        for op, info in data[country][product].items():
            if info.get("count", 0) > 0: ops.append((op, float(info["cost"])))
    except Exception: pass
    ops.sort(key=lambda x: x[1])
    uniq, seen = [], set()
    for op, cost in ops:
        if cost not in seen: uniq.append((op, cost)); seen.add(cost)
    if len(uniq) <= 3: return uniq
    return [uniq[0], uniq[len(uniq)//2], uniq[-1]]

def buy_number(uid, country, product, operator, cost):
    price = calc(cost)
    if balance(uid) < price:
        send(uid, f"❌ Insufficient balance.\nPrice: {money(price)}\nBalance: {money(balance(uid))}"); return
    data = fivesim(f"/user/buy/activation/{country}/{operator}/{product}")
    if not data.get("id"):
        send(uid, "❌ Number no available now. Try another server."); return
    q("UPDATE users SET balance=balance-? WHERE id=?", (price, uid))
    oid = insert("INSERT INTO orders(user_id,kind,details,price,status,fivesim_id,phone,expires) VALUES(?,?,?,?,?,?,?,?)",
        (uid, "number", f"{country} - {product}", price, "waiting", str(data["id"]), data.get("phone",""), data.get("expires","")))
    kb = [[btn("Get Another Code 🔄", f"another:{oid}")],[btn("Cancel Order ❌", f"cancel:{oid}")]]
    mid = send(uid, f"✅ <b>Number Purchased</b>\n\nOrder ID: <code>{oid}</code>\nCountry: {country}\nPlatform: {product}\nNumber: <code>{data.get('phone','')}</code>\nPrice: {money(price)}\n\n⏳ Waiting for code...", kb)
    q("UPDATE orders SET message_id=? WHERE id=?", (mid, oid))

def check_order(order, manual=False):
    data = fivesim(f"/user/check/{order['fivesim_id']}")
    sent = json.loads(order["sent_codes"] or "[]"); new = []
    for s in data.get("sms") or []:
        code = str(s.get("code") or s.get("text") or "")
        if code and code not in sent: sent.append(code); new.append(code)
    expired = data.get("status") in ("CANCELED","TIMEOUT","BANNED")
    if order["expires"]:
        try: expired = expired or datetime.now(timezone.utc) >= datetime.fromisoformat(str(order["expires"]).replace("Z","+00:00"))
        except Exception: pass
    q("UPDATE orders SET sent_codes=? WHERE id=?", (json.dumps(sent), order["id"]))
    for code in new:
        send(order["user_id"], f"✅ <b>Order Completed</b>\n\nOrder ID: <code>{order['id']}</code>\n{order['details']}\nNumber: <code>{order['phone']}</code>\nCode: <code>{code}</code>\nPrice: {money(order['price'])}")
    if expired:
        q("UPDATE orders SET status='expired' WHERE id=?", (order["id"],))
        if order["message_id"]:
            tg("editMessageReplyMarkup", chat_id=order["user_id"], message_id=order["message_id"], reply_markup={"inline_keyboard":[]})
        if manual: send(order["user_id"], "❌ This number has expired, no more codes.")
        elif not sent:
            q("UPDATE users SET balance=balance+? WHERE id=?", (order["price"], order["user_id"]))
            send(order["user_id"], f"⌛ Order {order['id']} expired, no code. {money(order['price'])} refunded.")
    elif manual and not new:
        send(order["user_id"], "⏳ No new code yet. Wait small, try again.")

def poller():
    while True:
        try:
            for o in q("SELECT * FROM orders WHERE kind='number' AND status='waiting'"): check_order(o)
        except Exception as e: print("poller", e)
        time.sleep(10)

def support_start(uid):
    orders = q("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 3", (uid,))
    kb = [[btn(f"Order {o['id']} - {o['details']} - {money(o['price'])}", f"support_order:{o['id']}")] for o in orders]
    kb.append([btn("Enter Order ID ⌨️","support_enter_id")]); kb.append([btn("General Issue","support_order:0")])
    send(uid, "Support 🎧\n\nChoose the order wey get issue, or enter Order ID:", kb)

def forward_support(uid, text):
    o = q("SELECT order_id FROM support_active WHERE user_id=?", (uid,), True)
    oid = o["order_id"] if o else 0
    user = q("SELECT * FROM users WHERE id=?", (uid,), True)
    order = q("SELECT * FROM orders WHERE id=?", (oid,), True) if oid else None
    details = f"\nOrder: {order['id']} - {order['details']} - {money(order['price'])} - {order['status']}" if order else "\nOrder: General"
    mid = send(ADMIN_ID, f"🎧 <b>Support Message</b>\nUser: @{user['username'] if user else ''}\nUser ID: <code>{uid}</code>{details}\n\n{text}\n\n<i>Reply this message to answer buyer.</i>")
    if mid: q("INSERT INTO support_map VALUES(?,?) ON CONFLICT(admin_msg_id) DO UPDATE SET user_id=EXCLUDED.user_id", (mid, uid))
    send(uid, "⏳ Please wait for our team response", [[btn("End Chat ❌","end_support")]])

def admin_menu(uid):
    send(uid, "Admin Panel ⚙️", [[btn("Manage Logs 🪵","manage_logs")],
        [btn("Set Rate 💱","set_rate"), btn("Set Profit 💰","set_profit")],
        [btn("Message User ✉️","msg_user"), btn("Add Balance 👛","add_balance")],
        [btn("Stats 📊","stats")]])

def categories_kb(prefix):
    return [[btn(c["name"], f"{prefix}:{c['id']}")] for c in q("SELECT * FROM categories ORDER BY id")]

def handle_callback(cb):
    uid = cb["from"]["id"]; data = cb["data"]; mid = cb["message"]["message_id"]; parts = data.split(":")
    ensure_user(cb["from"]); tg("answerCallbackQuery", callback_query_id=cb["id"])
    if data == "numbers":
        edit(uid, mid, "Buy Numbers 📱\nChoose country:", rows([btn(n, f"country:{v}") for n,v in COUNTRIES]))
    elif parts[0] == "country":
        edit(uid, mid, "Choose platform:", rows([btn(n, f"platform:{parts[1]}:{v}") for n,v in PLATFORMS]))
    elif parts[0] == "platform":
        servers = get_servers(parts[1], parts[2])
        if not servers: edit(uid, mid, "❌ No server available now."); return
        kb = [[btn(f"Server {i+1} - {money(calc(cost))}", f"buy:{parts[1]}:{parts[2]}:{op}:{cost}")] for i,(op,cost) in enumerate(servers)]
        edit(uid, mid, f"Choose server for <b>{parts[2]}</b>:", kb)
    elif parts[0] == "buy":
        buy_number(uid, parts[1], parts[2], parts[3], float(parts[4]))
    elif parts[0] == "another":
        o = q("SELECT * FROM orders WHERE id=? AND user_id=?", (parts[1], uid), True)
        if o: check_order(o, manual=True)
    elif parts[0] == "cancel":
        o = q("SELECT * FROM orders WHERE id=? AND user_id=? AND status='waiting'", (parts[1], uid), True)
        if not o or json.loads(o["sent_codes"] or "[]"): send(uid, "Order no fit cancel/refund again."); return
        fivesim(f"/user/cancel/{o['fivesim_id']}")
        q("UPDATE orders SET status='canceled' WHERE id=?", (o["id"],))
        q("UPDATE users SET balance=balance+? WHERE id=?", (o["price"], uid))
        edit(uid, mid, f"❌ Order {o['id']} canceled. {money(o['price'])} refunded.")
    elif data == "wallet":
        send(uid, f"Wallet 👛\nBalance: <b>{money(balance(uid))}</b>\n\nTo fund, contact Support 🎧")
    elif data == "my_orders":
        orders = q("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,))
        send(uid, "My Orders 📦\n\n" + ("\n".join([f"{o['id']}. {o['details']} - {money(o['price'])} - {o['status']}" for o in orders]) or "No orders yet."))
    elif data == "buy_logs":
        kb = categories_kb("shop_cat"); edit(uid, mid, "Buy Logs 🪵\nChoose category:" if kb else "No logs category yet.", kb)
    elif parts[0] == "shop_cat":
        prods = q("SELECT p.*, (SELECT COUNT(*) FROM logs WHERE product_id=p.id AND status='available') stock FROM products p WHERE category_id=?", (parts[1],))
        edit(uid, mid, "Choose product:", [[btn(f"{p['name']} - {money(p['price'])} ({p['stock']} left)", f"shop_prod:{p['id']}")] for p in prods])
    elif parts[0] == "shop_prod":
        p = q("SELECT * FROM products WHERE id=?", (parts[1],), True)
        log = q("SELECT * FROM logs WHERE product_id=? AND status='available' ORDER BY id LIMIT 1", (parts[1],), True)
        if not log: send(uid, "❌ Out of stock."); return
        if balance(uid) < p["price"]: send(uid, "❌ Insufficient balance."); return
        q("UPDATE logs SET status='sold' WHERE id=?", (log["id"],))
        q("UPDATE users SET balance=balance-? WHERE id=?", (p["price"], uid))
        oid = insert("INSERT INTO orders(user_id,kind,details,price,status) VALUES(?,?,?,?,?)", (uid,"log",p["name"],p["price"],"completed"))
        send(uid, f"✅ <b>{p['name']}</b>\nOrder ID: <code>{oid}</code>\n\n<code>{log['content']}</code>")
    elif data == "support": support_start(uid)
    elif parts[0] == "support_order":
        q("INSERT INTO support_active VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET order_id=EXCLUDED.order_id", (uid, int(parts[1])))
        states[uid] = ("support_text",); send(uid, "Wetin be the problem? Write am send:")
    elif data == "support_enter_id":
        states[uid] = ("support_id",); send(uid, "Send Order ID:")
    elif data == "end_support":
        q("DELETE FROM support_active WHERE user_id=?", (uid,)); states.pop(uid, None)
        send(uid, "✅ Support chat ended. You fit start another complaint anytime.", [[btn("Support 🎧","support")]])
    elif data == "admin" and uid == ADMIN_ID: admin_menu(uid)
    elif data == "manage_logs" and uid == ADMIN_ID:
        kb = categories_kb("ml_cat"); kb.append([btn("Add Category ➕","add_cat")])
        edit(uid, mid, "Manage Logs 🪵\nChoose category:", kb)
    elif data == "add_cat" and uid == ADMIN_ID:
        states[uid] = ("add_cat",); send(uid, "Send category name:")
    elif parts[0] == "ml_cat" and uid == ADMIN_ID:
        prods = q("SELECT * FROM products WHERE category_id=?", (parts[1],))
        kb = [[btn(p["name"], f"ml_prod:{p['id']}")] for p in prods]; kb.append([btn("Add Product ➕", f"add_prod:{parts[1]}")])
        edit(uid, mid, "Choose product:", kb)
    elif parts[0] == "add_prod" and uid == ADMIN_ID:
        states[uid] = ("add_prod", parts[1]); send(uid, "Send like:\n<code>Product Name | 5000</code>")
    elif parts[0] == "ml_prod" and uid == ADMIN_ID:
        p = q("SELECT * FROM products WHERE id=?", (parts[1],), True)
        logs = q("SELECT * FROM logs WHERE product_id=? AND status!='sold' ORDER BY id", (parts[1],))
        txt = "\n".join([f"{l['id']}. [{l['status']}] {str(l['content'])[:60]}" for l in logs]) or "No backend logs."
        kb = [[btn("Add Logs ➕", f"add_logs:{p['id']}")],
              [btn("Pause Logs ⏸", f"log_action:paused:{p['id']}"), btn("Resume Logs ▶️", f"log_action:available:{p['id']}")],
              [btn("Remove Logs 🗑", f"log_action:delete:{p['id']}")]]
        send(uid, f"Manage Logs 🪵\n<b>{p['name']}</b> - {money(p['price'])}\n\n{txt}", kb)
    elif parts[0] == "add_logs" and uid == ADMIN_ID:
        states[uid] = ("add_logs", parts[1]); send(uid, "Send logs, one per line:")
    elif parts[0] == "log_action" and uid == ADMIN_ID:
        states[uid] = ("log_action", parts[1], parts[2]); send(uid, "Send log ID(s): <code>1,2,3</code>")
    elif data in ("set_rate","set_profit","msg_user","add_balance") and uid == ADMIN_ID:
        states[uid] = (data,)
        send(uid, {"set_rate":"Send new rate: 1,600","set_profit":"Send profit: 1,000","msg_user":"Send: <code>UserID | message</code>","add_balance":"Send: <code>UserID | 5000</code>"}[data])
    elif data == "stats" and uid == ADMIN_ID:
        send(uid, f"Stats 📊\nUsers: {q('SELECT COUNT(*) c FROM users',(),True)['c']}\nOrders: {q('SELECT COUNT(*) c FROM orders',(),True)['c']}\nRate: {setting('rate'):,.0f}\nProfit: {money(setting('profit'))}")

def handle_message(msg):
    uid = msg["from"]["id"]; text = (msg.get("text") or "").strip(); ensure_user(msg["from"])
    if text in ("/start","/menu"): states.pop(uid, None); main_menu(uid); return
    if uid == ADMIN_ID and msg.get("reply_to_message"):
        m = q("SELECT user_id FROM support_map WHERE admin_msg_id=?", (msg["reply_to_message"]["message_id"],), True)
        if m:
            q("INSERT INTO support_active VALUES(?,0) ON CONFLICT(user_id) DO NOTHING", (m["user_id"],))
            send(m["user_id"], f"Support 🎧\n\n{text}", [[btn("End Chat ❌","end_support")]]); send(uid, "✅ Sent to buyer."); return
    state = states.get(uid)
    if state:
        kind = state[0]
        if kind == "support_id":
            if not text.isdigit(): send(uid, "Order ID must be number."); return
            q("INSERT INTO support_active VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET order_id=EXCLUDED.order_id", (uid, int(text)))
            states[uid] = ("support_text",); send(uid, "Wetin be the problem? Write am send:"); return
        if kind == "support_text": states.pop(uid, None); forward_support(uid, text); return
        if uid == ADMIN_ID:
            if kind == "add_cat": q("INSERT INTO categories(name) VALUES(?)", (text,)); states.pop(uid); send(uid, "✅ Category added."); return
            if kind == "add_prod":
                name, price = [x.strip() for x in text.split("|",1)]
                q("INSERT INTO products(category_id,name,price) VALUES(?,?,?)", (state[1], name, float(price.replace(",",""))))
                states.pop(uid); send(uid, "✅ Product added."); return
            if kind == "add_logs":
                lines = [x.strip() for x in text.splitlines() if x.strip()]
                for line in lines: q("INSERT INTO logs(product_id,content) VALUES(?,?)", (state[1], line))
                states.pop(uid); send(uid, f"✅ {len(lines)} logs added."); return
            if kind == "log_action":
                ids = [int(x) for x in text.replace(" ",",").split(",") if x.strip().isdigit()]
                for i in ids:
                    if state[1] == "delete": q("DELETE FROM logs WHERE id=? AND product_id=?", (i, state[2]))
                    else: q("UPDATE logs SET status=? WHERE id=? AND product_id=?", (state[1], i, state[2]))
                states.pop(uid); send(uid, f"✅ Done for {len(ids)} log(s)."); return
            if kind in ("set_rate","set_profit"):
                set_setting("rate" if kind=="set_rate" else "profit", text); states.pop(uid); send(uid, "✅ Updated immediately."); return
            if kind == "msg_user":
                target, message = [x.strip() for x in text.split("|",1)]
                q("INSERT INTO support_active VALUES(?,0) ON CONFLICT(user_id) DO NOTHING", (int(target),))
                send(int(target), f"Support 🎧\n\n{message}", [[btn("End Chat ❌","end_support")]])
                states.pop(uid); send(uid, "✅ Message sent."); return
            if kind == "add_balance":
                target, amount = [x.strip() for x in text.split("|",1)]; amount = float(amount.replace(",",""))
                q("INSERT INTO users(id) VALUES(?) ON CONFLICT(id) DO NOTHING", (int(target),))
                q("UPDATE users SET balance=COALESCE(balance,0)+? WHERE id=?", (amount, int(target)))
                send(int(target), f"Wallet 👛\n{money(amount)} added. Balance: {money(balance(int(target)))}")
                states.pop(uid); send(uid, "✅ Balance added."); return
    if uid != ADMIN_ID and q("SELECT * FROM support_active WHERE user_id=?", (uid,), True):
        forward_support(uid, text); return
    main_menu(uid)

def main():
    init(); threading.Thread(target=poller, daemon=True).start(); offset = 0; print("Bot running...")
    while True:
        for up in tg("getUpdates", offset=offset, timeout=30).get("result", []):
            offset = up["update_id"] + 1
            try:
                if "callback_query" in up: handle_callback(up["callback_query"])
                elif "message" in up: handle_message(up["message"])
            except Exception as e: print("ERROR", e)

if __name__ == "__main__":
    main()
