import sqlite3
from flask import Flask, request, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "change_this_secret_key_later"

# --- CHANGE YOUR APP NAME HERE ---
APP_NAME = "BrightFX Risk Suite"
DB_NAME = "users.db"


def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL
            )
        """)


init_db()

BASE_STYLE = """
<style>
  * { box-sizing: border-box; }
  body {
    font-family: Arial, sans-serif;
    background: #0f172a;
    color: #f8fafc;
    display: flex;
    justify-content: center;
    align-items: flex-start;
    padding: 32px 16px;
    margin: 0;
    min-height: 100vh;
  }
  .workspace {
    display: flex;
    flex-wrap: wrap;
    gap: 24px;
    width: 100%;
    max-width: 1180px;
    justify-content: center;
    align-items: flex-start;
  }
  .chart-panel {
    flex: 1 1 560px;
    min-width: 300px;
    background: #1e293b;
    padding: 16px;
    border-radius: 12px;
    box-shadow: 0 10px 25px rgba(0, 0, 0, 0.4);
  }
  .chart-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 12px;
    font-size: 14px;
    color: #94a3b8;
  }
  .chart-header strong {
    color: #38bdf8;
    font-size: 15px;
  }
  .card {
    background: #1e293b;
    padding: 28px;
    border-radius: 12px;
    width: 100%;
    max-width: 440px;
    box-shadow: 0 10px 25px rgba(0, 0, 0, 0.4);
  }
  h2 { margin-top: 0; color: #38bdf8; }
  label { display: block; margin-top: 12px; font-size: 14px; color: #cbd5e1; }
  input {
    width: 100%;
    padding: 10px;
    margin-top: 5px;
    border-radius: 6px;
    border: 1px solid #334155;
    background: #0f172a;
    color: #fff;
  }
  button {
    width: 100%;
    padding: 12px;
    margin-top: 20px;
    background: #0284c7;
    color: white;
    border: none;
    border-radius: 6px;
    font-weight: bold;
    cursor: pointer;
  }
  button:hover { background: #0369a1; }
  .top-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 16px;
    font-size: 13px;
    color: #94a3b8;
  }
  .top-bar a { color: #38bdf8; text-decoration: none; }
  .error {
    background: #7f1d1d;
    padding: 10px;
    border-radius: 6px;
    margin-bottom: 12px;
    font-size: 14px;
  }
  .summary {
    background: #0f172a;
    padding: 16px;
    border-radius: 8px;
    margin-top: 20px;
    border-left: 4px solid #38bdf8;
    font-size: 14px;
    line-height: 1.6;
  }
  a { color: #38bdf8; }
</style>
"""


@app.route("/register", methods=["GET", "POST"])
def register():
    error = ""
    if request.method == "POST":
        full_name = request.form["full_name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        try:
            with sqlite3.connect(DB_NAME) as conn:
                conn.execute(
                    "INSERT INTO users (full_name, email, password_hash) VALUES (?, ?, ?)",
                    (full_name, email, generate_password_hash(password)),
                )
            session["user_name"] = full_name
            session["user_email"] = email
            return redirect(url_for("home"))
        except sqlite3.IntegrityError:
            error = "That email is already registered. Please log in."

    error_html = f'<div class="error">{error}</div>' if error else ""
    return f"""<!DOCTYPE html>
<html><head><title>Register - {APP_NAME}</title>{BASE_STYLE}</head>
<body><div class="card">
  <h2>{APP_NAME}</h2>
  <p style="color:#94a3b8;font-size:14px;">Create an account to access the calculator.</p>
  {error_html}
  <form method="POST">
    <label>Full Name</label>
    <input type="text" name="full_name" required>
    <label>Email Address</label>
    <input type="email" name="email" required>
    <label>Password</label>
    <input type="password" name="password" required>
    <button type="submit">Register & Enter</button>
  </form>
  <p style="text-align:center;margin-top:16px;font-size:14px;">
    Already registered? <a href="/login">Log in</a>
  </p>
</div></body></html>"""


@app.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        with sqlite3.connect(DB_NAME) as conn:
            row = conn.execute(
                "SELECT full_name, password_hash FROM users WHERE email = ?",
                (email,),
            ).fetchone()

        if row and check_password_hash(row[1], password):
            session["user_name"] = row[0]
            session["user_email"] = email
            return redirect(url_for("home"))
        error = "Invalid email or password."

    error_html = f'<div class="error">{error}</div>' if error else ""
    return f"""<!DOCTYPE html>
<html><head><title>Login - {APP_NAME}</title>{BASE_STYLE}</head>
<body><div class="card">
  <h2>{APP_NAME}</h2>
  <p style="color:#94a3b8;font-size:14px;">Log in to continue.</p>
  {error_html}
  <form method="POST">
    <label>Email Address</label>
    <input type="email" name="email" required>
    <label>Password</label>
    <input type="password" name="password" required>
    <button type="submit">Log In</button>
  </form>
  <p style="text-align:center;margin-top:16px;font-size:14px;">
    New here? <a href="/register">Create an account</a>
  </p>
</div></body></html>"""


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/", methods=["GET", "POST"])
def home():
    if "user_email" not in session:
        return redirect(url_for("register"))

    vals = {
        "balance": "",
        "risk_percent": "",
        "stop_loss_pips": "",
        "profit_target_percent": "",
        "consistency_limit": "",
    }
    result_html = ""

    if request.method == "POST":
        for key in vals:
            vals[key] = request.form[key]

        balance = float(vals["balance"])
        risk_percent = float(vals["risk_percent"])
        stop_loss_pips = float(vals["stop_loss_pips"])
        profit_target_percent = float(vals["profit_target_percent"])
        consistency_limit = float(vals["consistency_limit"])

        risk_amount = balance * (risk_percent / 100)
        lot_size = risk_amount / (stop_loss_pips * 10)
        profit_target = balance * (profit_target_percent / 100)
        max_daily_profit = profit_target * (consistency_limit / 100)

        status = (
            "WARNING: Risk above 2% is aggressive."
            if risk_percent > 2
            else "STATUS: Risk within 2% guard."
        )

        result_html = f"""
        <div class="summary">
          <h3 style="margin-top:0;color:#38bdf8;">Summary</h3>
          <strong>Dollar Risk:</strong> ${round(risk_amount, 2)}<br>
          <strong>Lot Size:</strong> {round(lot_size, 2)}<br>
          <strong>Max Single-Day Profit:</strong> ${round(max_daily_profit, 2)}<br>
          <strong>{status}</strong>
        </div>
        """

    return f"""<!DOCTYPE html>
<html><head><title>{APP_NAME}</title>{BASE_STYLE}</head>
<body>
  <div class="workspace">
    <div class="chart-panel">
      <div class="chart-header">
        <strong>Live Market Chart</strong>
        <span>Switch pair in chart search bar</span>
      </div>
      <div id="tradingview_forex_chart" style="height: 460px; width: 100%;"></div>
      <script type="text/javascript" src="https://s3.tradingview.com/tv.js"></script>
      <script type="text/javascript">
        new TradingView.widget({{
          "autosize": true,
          "symbol": "FX:EURUSD",
          "interval": "15",
          "timezone": "Africa/Lagos",
          "theme": "dark",
          "style": "1",
          "locale": "en",
          "allow_symbol_change": true,
          "container_id": "tradingview_forex_chart"
        }});
      </script>
    </div>

    <div class="card">
      <div class="top-bar">
        <span>Welcome, <strong>{session["user_name"]}</strong></span>
        <a href="/logout">Log out</a>
      </div>
      <h2>{APP_NAME}</h2>
      <form method="POST">
        <label>Account Balance ($):</label>
        <input type="number" step="any" name="balance" value="{vals['balance']}" required>
        <label>Risk per trade (%):</label>
        <input type="number" step="any" name="risk_percent" value="{vals['risk_percent']}" required>
        <label>Stop Loss (pips):</label>
        <input type="number" step="any" name="stop_loss_pips" value="{vals['stop_loss_pips']}" required>
        <label>Profit Target (%):</label>
        <input type="number" step="any" name="profit_target_percent" value="{vals['profit_target_percent']}" required>
        <label>Consistency Rule (%):</label>
        <input type="number" step="any" name="consistency_limit" value="{vals['consistency_limit']}" required>
        <button type="submit">Calculate</button>
      </form>
      {result_html}
    </div>
  </div>
</body></html>"""


if __name__ == "__main__":
    app.run(debug=True)