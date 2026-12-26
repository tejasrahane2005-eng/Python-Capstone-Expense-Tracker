import os
import sqlite3
from datetime import date
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "expense_tracker.db")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-before-deployment")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                kind TEXT NOT NULL CHECK(kind IN ('Income', 'Expense')),
                category TEXT NOT NULL,
                amount REAL NOT NULL CHECK(amount > 0),
                description TEXT,
                trans_date TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)
        # Demo account: username tejas, password Tejas@123
        existing = db.execute("SELECT id FROM users WHERE username = ?", ("tejas",)).fetchone()
        if not existing:
            db.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                ("tejas", generate_password_hash("Tejas@123"))
            )

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped

@app.route("/", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with get_db() as db:
            user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            return redirect(url_for("dashboard"))
        flash("Username किंवा password चुकीचा आहे.")
    return render_template("login.html")

@app.route("/dashboard")
@login_required
def dashboard():
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM transactions WHERE user_id = ? ORDER BY trans_date DESC, id DESC",
            (session["user_id"],)
        ).fetchall()
        totals = db.execute("""
            SELECT
              COALESCE(SUM(CASE WHEN kind='Income' THEN amount END), 0) AS income,
              COALESCE(SUM(CASE WHEN kind='Expense' THEN amount END), 0) AS expense
            FROM transactions WHERE user_id = ?
        """, (session["user_id"],)).fetchone()
        month = date.today().strftime("%Y-%m")
        monthly = db.execute("""
            SELECT
              COALESCE(SUM(CASE WHEN kind='Income' THEN amount END), 0) AS income,
              COALESCE(SUM(CASE WHEN kind='Expense' THEN amount END), 0) AS expense
            FROM transactions WHERE user_id = ? AND substr(trans_date, 1, 7) = ?
        """, (session["user_id"], month)).fetchone()
    income = totals["income"]
    expense = totals["expense"]
    return render_template(
        "dashboard.html", transactions=rows, income=income, expense=expense,
        balance=income-expense, monthly_income=monthly["income"],
        monthly_expense=monthly["expense"], today=date.today().isoformat()
    )

@app.route("/add", methods=["POST"])
@login_required
def add_transaction():
    kind = request.form.get("kind")
    category = request.form.get("category", "").strip()
    description = request.form.get("description", "").strip()
    trans_date = request.form.get("trans_date") or date.today().isoformat()
    try:
        amount = float(request.form.get("amount", "0"))
    except ValueError:
        amount = 0
    if kind not in ("Income", "Expense") or not category or amount <= 0:
        flash("कृपया योग्य प्रकार, category आणि शून्यापेक्षा जास्त amount भरा.")
        return redirect(url_for("dashboard"))
    with get_db() as db:
        db.execute("""
            INSERT INTO transactions (user_id, kind, category, amount, description, trans_date)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (session["user_id"], kind, category, amount, description, trans_date))
    flash("Transaction यशस्वीरित्या सेव्ह झाले.")
    return redirect(url_for("dashboard"))

@app.route("/delete/<int:transaction_id>", methods=["POST"])
@login_required
def delete_transaction(transaction_id):
    with get_db() as db:
        db.execute(
            "DELETE FROM transactions WHERE id = ? AND user_id = ?",
            (transaction_id, session["user_id"])
        )
    flash("Transaction delete झाले.")
    return redirect(url_for("dashboard"))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
