from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from flask import Flask, jsonify, request, render_template

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "stockwise.db"
app = Flask(__name__, template_folder="templates")


def connect_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def init_db():
    with connect_db() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS app_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            state_json TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS products (
            product_id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT,
            cost REAL DEFAULT 0, price REAL DEFAULT 0, stock REAL DEFAULT 0,
            supplier TEXT, expiry TEXT, product_json TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS daily_sales (
            sale_date TEXT NOT NULL, product_id TEXT NOT NULL,
            opening_stock REAL DEFAULT 0, received REAL DEFAULT 0,
            sold REAL DEFAULT 0, returns REAL DEFAULT 0, damaged REAL DEFAULT 0,
            PRIMARY KEY (sale_date, product_id)
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS festival_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, event_date TEXT,
            category TEXT, demand_lift REAL DEFAULT 0
        )""")


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/health")
def health():
    return jsonify({"app": "StockWise AI", "status": "running", "database": "SQLite"})


@app.get("/api/state")
def get_state():
    with connect_db() as db:
        row = db.execute("SELECT state_json, updated_at FROM app_state WHERE id=1").fetchone()
    if not row:
        return jsonify({"state": None, "updated_at": None})
    return jsonify({"state": json.loads(row["state_json"]), "updated_at": row["updated_at"]})


@app.put("/api/state")
def save_state():
    state = request.get_json(silent=True)
    if not isinstance(state, dict):
        return jsonify({"error": "A JSON object is required."}), 400
    if not isinstance(state.get("products", []), list):
        return jsonify({"error": "products must be a list."}), 400
    if not isinstance(state.get("daily", {}), dict):
        return jsonify({"error": "daily sales must be an object."}), 400

    state_json = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
    with connect_db() as db:
        db.execute("""INSERT INTO app_state(id,state_json,updated_at)
            VALUES(1,?,CURRENT_TIMESTAMP)
            ON CONFLICT(id) DO UPDATE SET state_json=excluded.state_json,
            updated_at=CURRENT_TIMESTAMP""", (state_json,))

        # Maintain searchable SQLite tables as well as the full application snapshot.
        db.execute("DELETE FROM products")
        for p in state.get("products", []):
            if not isinstance(p, dict) or not p.get("id"):
                continue
            db.execute("""INSERT INTO products
                (product_id,name,category,cost,price,stock,supplier,expiry,product_json)
                VALUES(?,?,?,?,?,?,?,?,?)""", (
                str(p.get("id")), str(p.get("name", "Unnamed product")),
                str(p.get("cat", "")), float(p.get("cost", 0) or 0),
                float(p.get("price", 0) or 0), float(p.get("stock", 0) or 0),
                str(p.get("supplier", "")), str(p.get("expiry", "")),
                json.dumps(p, ensure_ascii=False)))

        db.execute("DELETE FROM daily_sales")
        for sale_date, entries in state.get("daily", {}).items():
            if not isinstance(entries, dict):
                continue
            for product_id, values in entries.items():
                if not isinstance(values, dict):
                    continue
                db.execute("""INSERT OR REPLACE INTO daily_sales
                    (sale_date,product_id,opening_stock,received,sold,returns,damaged)
                    VALUES(?,?,?,?,?,?,?)""", (
                    str(sale_date), str(product_id), float(values.get("open", 0) or 0),
                    float(values.get("received", 0) or 0), float(values.get("sold", 0) or 0),
                    float(values.get("returns", 0) or 0), float(values.get("damaged", 0) or 0)))

        db.execute("DELETE FROM festival_events")
        for event in state.get("events", []):
            if not isinstance(event, dict):
                continue
            db.execute("""INSERT INTO festival_events(name,event_date,category,demand_lift)
                VALUES(?,?,?,?)""", (str(event.get("name", "")),
                str(event.get("date", "")), str(event.get("cat", "")),
                float(event.get("lift", 0) or 0)))
    return jsonify({"saved": True, "products": len(state.get("products", []))})


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)
