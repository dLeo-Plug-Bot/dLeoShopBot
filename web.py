import os
import psycopg
from flask import Flask, render_template, jsonify
from psycopg.rows import dict_row

app = Flask(__name__)
DATABASE_URL = os.environ.get("DATABASE_URL")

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
                        p.id,
                        p.category,
                        p.title,
                        p.price,
                        p.vendor_id,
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

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
