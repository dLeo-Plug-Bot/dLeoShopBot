import os
import time
import hmac
import hashlib
import psycopg
from flask import Flask, render_template, jsonify, request, session
from psycopg.rows import dict_row

app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "change-me")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=True,
)

DATABASE_URL = os.environ.get("DATABASE_URL")
BOT_TOKEN = os.environ.get("BOT_TOKEN")

def get_db():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/health")
def health():
    return {"status": "ok", "service": "dLeo Plug Website"}

@app.route("/api/products")
def products():
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT
                        p.id, p.category, p.title, p.price, p.vendor_id,
                        COUNT(s.id) FILTER (WHERE s.status = 'available') AS stock
                    FROM log_products p
                    LEFT JOIN log_stock s ON s.product_id = p.id
                    WHERE COALESCE(p.status, 'active') = 'active'
                    GROUP BY p.id, p.category, p.title, p.price, p.vendor_id
                    ORDER BY p.category, p.title
                """)
                rows = cur.fetchall()
        return jsonify({"ok": True, "products": rows})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

def verify_telegram(data):
    received_hash = data.get("hash")
    if not received_hash or not BOT_TOKEN:
        return False

    auth_date = int(data.get("auth_date", 0))
    if time.time() - auth_date > 86400:
        return False

    check_items = []
    for key in sorted(data.keys()):
        if key != "hash":
            check_items.append(f"{key}={data[key]}")

    data_check_string = "\n".join(check_items)
    secret_key = hashlib.sha256(BOT_TOKEN.encode()).digest()
    calculated_hash = hmac.new(
        secret_key,
        data_check_string.encode(),
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(calculated_hash, received_hash)

@app.route("/api/auth/telegram", methods=["POST"])
def telegram_auth():
    data = request.get_json(silent=True) or {}

    if not verify_telegram(data):
        return jsonify({"ok": False, "error": "Invalid Telegram login"}), 401

    user_id = int(data["id"])
    username = data.get("username")

    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO users (user_id, username)
                    VALUES (%s, %s)
                    ON CONFLICT (user_id)
                    DO UPDATE SET username = EXCLUDED.username
                    RETURNING user_id, username, balance, spent, banned, restricted
                """, (user_id, username))
                user = cur.fetchone()
            conn.commit()

        if user["banned"]:
            return jsonify({"ok": False, "error": "Account banned"}), 403

        session.clear()
        session["user_id"] = user["user_id"]

        return jsonify({"ok": True, "user": user})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

@app.route("/api/me")
def me():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"ok": True, "logged_in": False, "user": None})

    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT user_id, username, balance, spent, banned, restricted
                    FROM users
                    WHERE user_id = %s
                """, (user_id,))
                user = cur.fetchone()

        if not user:
            session.clear()
            return jsonify({"ok": True, "logged_in": False, "user": None})

        return jsonify({"ok": True, "logged_in": True, "user": user})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
