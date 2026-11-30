import json
import os
import sqlite3
import urllib.error
import urllib.request
from datetime import datetime
from functools import wraps
from flask import Flask, Response, request, redirect, url_for, session, render_template_string, flash
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "brightfx-secret-key-2026")

# Email & Admin settings from Render Environment Variables
BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "").strip()
SMTP_USER = os.environ.get("SMTP_USER", "").strip()
MAIL_FROM = os.environ.get("MAIL_FROM", SMTP_USER or "brightesr@gmail.com").strip()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "").strip()

DB_PATH = os.path.join(os.path.dirname(__file__), "users.db")
serializer = URLSafeTimedSerializer(app.secret_key)


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS saved_setups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            balance REAL NOT NULL,
            risk_pct REAL NOT NULL,
            stop_loss REAL NOT NULL,
            lot_size REAL NOT NULL,
            risk_usd REAL NOT NULL,
            target_usd REAL NOT NULL,
            max_daily_profit REAL NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


init_db()


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    conn.close()
    return user


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated


def send_reset_email(to_email, reset_url):
    if not BREVO_API_KEY:
        return False, "BREVO_API_KEY is not configured on the server yet."
    if not MAIL_FROM:
        return False, "Sender email is not configured."

    payload = {
        "sender": {"name": "BrightFX Risk Suite", "email": MAIL_FROM},
        "to": [{"email": to_email}],
        "subject": "Reset Your BrightFX Risk Suite Password",
        "textContent": (
            "Hello,\n\n"
            "We received a request to reset your BrightFX Risk Suite password.\n"
            "Click the link below to set a new password (valid for 30 minutes):\n\n"
            f"{reset_url}\n\n"
            "If you did not request this, you can safely ignore this email."
        ),
        "htmlContent": (
            "<p>Hello,</p>"
            "<p>We received a request to reset your BrightFX Risk Suite password.</p>"
            "<p>Click the link below to set a new password (valid for 30 minutes):</p>"
            f"<p><a href='{reset_url}'>{reset_url}</a></p>"
            "<p>If you did not request this, you can safely ignore this email.</p>"
        ),
    }

    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "api-key": BREVO_API_KEY,
            "content-type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status in (200, 201, 202):
                return True, "Sent"
            return False, f"Brevo returned unexpected status {resp.status}"
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return False, f"Brevo HTTP {exc.code}: {body}"
    except Exception as exc:
        return False, str(exc)


BASE_STYLE = """
<meta name="google-site-verification" content="PErv6WmNRxOaUZ2qT_gZRTEe46_5Z9I5fLzvbokN2IE" />
<meta name="description" content="BrightFX Risk Suite: Free forex lot size calculator, prop-firm consistency rule tracker, and live TradingView chart for traders.">
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%230b1322'/%3E%3Crect x='2' y='2' width='60' height='60' rx='12' fill='none' stroke='%2338bdf8' stroke-width='4'/%3E%3Ctext x='32' y='41' font-family='Segoe UI,Arial,sans-serif' font-weight='800' font-size='24' fill='%2338bdf8' text-anchor='middle'%3EBFX%3C/text%3E%3C/svg%3E">
<style>
  * { box-sizing: border-box; font-family: 'Segoe UI', system-ui, sans-serif; }
  body { margin: 0; background: #070d19; color: #f8fafc; }
  .topbar { max-width: 1120px; margin: 0 auto; padding: 16px 20px; display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1e293b; flex-wrap: wrap; gap: 10px; }
  .logo { font-size: 20px; font-weight: 800; color: #38bdf8; text-decoration: none; }
  .tagline { font-size: 13px; color: #94a3b8; margin-top: 2px; }
  .nav-actions a { text-decoration: none; font-size: 13px; font-weight: 600; padding: 8px 14px; border-radius: 8px; margin-left: 8px; display: inline-block; }
  .btn-ghost { color: #cbd5e1; border: 1px solid #334155; }
  .btn-primary-sm { background: #0ea5e9; color: #ffffff; border: 1px solid #0ea5e9; }
  .wrap { max-width: 1120px; margin: 22px auto; padding: 0 20px; display: grid; grid-template-columns: 1.2fr 0.8fr; gap: 22px; }
  @media (max-width: 900px) { .wrap { grid-template-columns: 1fr; } }
  .card { background: #111b2e; border: 1px solid #1e293b; border-radius: 14px; padding: 22px; }
  .card-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
  label { display: block; font-size: 13px; color: #cbd5e1; margin: 12px 0 6px; font-weight: 600; }
  input, select { width: 100%; padding: 11px 12px; border-radius: 8px; border: 1px solid #293854; background: #19263f; color: #f8fafc; font-size: 14px; }
  input:focus { outline: none; border-color: #38bdf8; }
  .btn-submit { width: 100%; margin-top: 18px; padding: 12px; border: none; border-radius: 8px; background: #0ea5e9; color: #ffffff; font-weight: 700; font-size: 15px; cursor: pointer; }
  .btn-submit:hover { background: #0284c7; }
  .result-box { margin-top: 18px; padding: 16px; border-radius: 10px; background: #0b1322; border: 1px solid #0ea5e9; }
  .result-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 8px; }
  .stat-label { font-size: 11px; color: #94a3b8; text-transform: uppercase; }
  .stat-val { font-size: 18px; font-weight: 800; color: #38bdf8; margin-top: 2px; }
  .alert { padding: 11px 14px; border-radius: 8px; background: #1e3a8a; color: #dbeafe; font-size: 13px; margin-bottom: 14px; line-height: 1.5; }
  .footer { max-width: 1120px; margin: 28px auto; padding: 18px 20px; border-top: 1px solid #1e293b; font-size: 12px; color: #64748b; line-height: 1.6; }
  table { width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 12px; }
  th, td { text-align: left; padding: 8px 6px; border-bottom: 1px solid #1e293b; }
  th { color: #94a3b8; }
</style>
"""


@app.route("/robots.txt")
def robots_txt():
    content = (
        "User-agent: *\n"
        "Allow: /\n"
        "Allow: /login\n"
        "Allow: /register\n"
        "Disallow: /admin\n"
        "Sitemap: https://brightfx-risk-suite.onrender.com/sitemap.xml\n"
    )
    return Response(content, mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap_xml():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://brightfx-risk-suite.onrender.com/</loc></url>
  <url><loc>https://brightfx-risk-suite.onrender.com/login</loc></url>
  <url><loc>https://brightfx-risk-suite.onrender.com/register</loc></url>
</urlset>"""
    return Response(xml, mimetype="application/xml")


@app.route("/", methods=["GET", "POST"])
def home():
    user = current_user()
    result = None
    form_data = {
        "balance": "50000",
        "risk_pct": "1.0",
        "stop_loss": "15",
        "profit_target": "8",
        "consistency_rule": "20",
        "pip_value": "10",
    }

    if request.method == "POST":
        try:
            balance = float(request.form.get("balance", 0))
            risk_pct = float(request.form.get("risk_pct", 0))
            stop_loss = float(request.form.get("stop_loss", 0))
            profit_target = float(request.form.get("profit_target", 8))
            consistency_rule = float(request.form.get("consistency_rule", 20))
            pip_value = float(request.form.get("pip_value", 10))

            form_data = {
                "balance": request.form.get("balance", ""),
                "risk_pct": request.form.get("risk_pct", ""),
                "stop_loss": request.form.get("stop_loss", ""),
                "profit_target": request.form.get("profit_target", ""),
                "consistency_rule": request.form.get("consistency_rule", ""),
                "pip_value": request.form.get("pip_value", "10"),
            }

            if balance <= 0 or risk_pct <= 0 or stop_loss <= 0 or pip_value <= 0:
                flash("Please enter positive numbers for balance, risk %, and stop loss.")
            else:
                risk_usd = balance * (risk_pct / 100.0)
                lot_size = risk_usd / (stop_loss * pip_value)
                target_usd = balance * (profit_target / 100.0)
                max_daily_profit = target_usd * (consistency_rule / 100.0)

                result = {
                    "lot_size": round(lot_size, 2),
                    "risk_usd": round(risk_usd, 2),
                    "target_usd": round(target_usd, 2),
                    "max_daily_profit": round(max_daily_profit, 2),
                }

                if user:
                    conn = get_db()
                    conn.execute(
                        """INSERT INTO saved_setups
                           (user_id, balance, risk_pct, stop_loss, lot_size, risk_usd, target_usd, max_daily_profit, created_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            user["id"],
                            balance,
                            risk_pct,
                            stop_loss,
                            result["lot_size"],
                            result["risk_usd"],
                            result["target_usd"],
                            result["max_daily_profit"],
                            datetime.now().strftime("%d %b %H:%M"),
                        ),
                    )
                    conn.commit()
                    conn.close()
        except ValueError:
            flash("Please enter valid numeric values.")

    setups = []
    if user:
        conn = get_db()
        setups = conn.execute(
            "SELECT * FROM saved_setups WHERE user_id = ? ORDER BY id DESC LIMIT 6",
            (user["id"],),
        ).fetchall()
        conn.close()

    if user:
        nav_html = (
            f"<span style='font-size:13px; color:#94a3b8;'>Welcome, <strong style='color:#f8fafc;'>{user['name']}</strong></span>"
            f"<a href='/logout' class='btn-ghost'>Log out</a>"
        )
    else:
        nav_html = (
            "<a href='/login' class='btn-ghost'>Sign in</a>"
            "<a href='/register' class='btn-primary-sm'>Create account</a>"
        )

    history_html = ""
    if user:
        rows = "".join(
            f"<tr><td>{s['created_at']}</td><td>${s['balance']:,.0f}</td><td>{s['lot_size']}</td><td>${s['risk_usd']:,.0f}</td><td>${s['max_daily_profit']:,.0f}</td></tr>"
            for s in setups
        ) or "<tr><td colspan='5' style='color:#64748b;'>Run a calculation to log it here.</td></tr>"
        history_html = f"""
        <div style="margin-top:20px;">
          <strong style="font-size:13px; color:#cbd5e1;">Recent Calculations</strong>
          <table>
            <thead><tr><th>Date</th><th>Bal</th><th>Lot</th><th>Risk</th><th>Max Day</th></tr></thead>
            <tbody>{rows}</tbody>
          </table>
        </div>
        """
    else:
        history_html = """
        <p style="font-size:12px; color:#94a3b8; margin-top:16px;">
          <a href="/register" style="color:#38bdf8;">Create a free account</a> to save your calculation history across sessions.
        </p>
        """

    return render_template_string(f"""
    <!doctype html>
    <html>
    <head>
      <title>BrightFX Risk Suite — Prop-Firm Position Size & Consistency Calculator</title>
      <meta name="viewport" content="width=device-width, initial-scale=1">
      {BASE_STYLE}
    </head>
    <body>
      <div class="topbar">
        <div>
          <a href="/" class="logo">BrightFX Risk Suite</a>
          <div class="tagline">Calculate exact lot size and prop-firm consistency limits in seconds.</div>
        </div>
        <div class="nav-actions">
          {nav_html}
        </div>
      </div>

      <div class="wrap">
        <div class="card" style="padding:14px;">
          <div class="card-head" style="padding:0 6px;">
            <strong style="font-size:15px;">Live Market Chart</strong>
            <span style="font-size:12px; color:#94a3b8;">Switch pair in chart search bar</span>
          </div>
          <div style="height:490px; border-radius:10px; overflow:hidden;">
            <iframe
              src="https://s.tradingview.com/widgetembed/?symbol=FX%3AEURUSD&interval=15&hidesidetoolbar=0&symboledit=1&saveimage=0&toolbarbg=f1f3f6&theme=dark&style=1&timezone=Etc%2FUTC"
              style="width:100%; height:100%; border:0;"
              allowtransparency="true"
              scrolling="no">
            </iframe>
          </div>
        </div>

        <div class="card">
          <h2 style="margin:0 0 12px; color:#38bdf8; font-size:21px;">BrightFX Risk Suite</h2>

          {{% with msgs = get_flashed_messages() %}}
            {{% for m in msgs %}}<div class="alert">{{{{ m }}}}</div>{{% endfor %}}
          {{% endwith %}}

          <form method="post">
            <label>Account Balance ($)</label>
            <input type="number" step="any" name="balance" value="{form_data['balance']}" required>

            <label>Risk per trade (%)</label>
            <input type="number" step="any" name="risk_pct" value="{form_data['risk_pct']}" required>

            <label>Stop Loss (pips)</label>
            <input type="number" step="any" name="stop_loss" value="{form_data['stop_loss']}" required>

            <label>Pair Pip Value ($ per standard lot)</label>
            <select name="pip_value">
              <option value="10" {'selected' if form_data['pip_value']=='10' else ''}>$10 / pip (EURUSD, GBPUSD, XAUUSD 0.10)</option>
              <option value="1" {'selected' if form_data['pip_value']=='1' else ''}>$1 / pip (Gold / Indices 1-point step)</option>
              <option value="6.8" {'selected' if form_data['pip_value']=='6.8' else ''}>$6.80 / pip (USDJPY approx.)</option>
            </select>

            <label>Profit Target (%)</label>
            <input type="number" step="any" name="profit_target" value="{form_data['profit_target']}" required>

            <label>Consistency Rule (%)</label>
            <input type="number" step="any" name="consistency_rule" value="{form_data['consistency_rule']}" required>

            <button class="btn-submit" type="submit">Calculate</button>

            {f'''
            <div class="result-box">
              <div class="result-grid">
                <div>
                  <div class="stat-label">Recommended Lot Size</div>
                  <div class="stat-val">{result["lot_size"]} lots</div>
                </div>
                <div>
                  <div class="stat-label">Dollar Risk</div>
                  <div class="stat-val" style="color:#f87171;">${result["risk_usd"]:,.2f}</div>
                </div>
                <div>
                  <div class="stat-label">Challenge Target ($)</div>
                  <div class="stat-val" style="color:#34d399;">${result["target_usd"]:,.2f}</div>
                </div>
                <div>
                  <div class="stat-label">Max Daily Profit (Consistency)</div>
                  <div class="stat-val" style="color:#fbbf24;">${result["max_daily_profit"]:,.2f}</div>
                </div>
              </div>
            </div>
            ''' if result else ''}
          </form>

          {history_html}
        </div>
      </div>

      <div class="footer">
        <strong>Risk Disclaimer:</strong> BrightFX Risk Suite is a position-sizing and risk calculation utility only and does not constitute financial or investment advice. Trading leveraged forex and prop-firm accounts carries significant risk.<br>
        <strong>Privacy Note:</strong> Account passwords are encrypted using secure cryptographic hashing.
      </div>
    </body>
    </html>
    """)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        pw = request.form.get("password", "").strip()
        if not name or not email or len(pw) < 6:
            flash("Enter your name, valid email, and a password of at least 6 characters.")
            return redirect(url_for("register"))
        conn = get_db()
        try:
            cur = conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, generate_password_hash(pw)),
            )
            conn.commit()
            session["user_id"] = cur.lastrowid
            return redirect(url_for("home"))
        except sqlite3.IntegrityError:
            flash("An account with that email already exists. Please sign in.")
        finally:
            conn.close()

    return render_template_string(f"""
    <!doctype html><html><head><title>Sign Up - BrightFX Risk Suite</title><meta name="viewport" content="width=device-width, initial-scale=1">{BASE_STYLE}</head><body>
    <div style="max-width:420px; margin:50px auto; padding:0 16px;">
      <div class="card">
        <h2 style="margin:0 0 6px; color:#38bdf8;">Create Account</h2>
        <p style="margin:0 0 14px; font-size:13px; color:#94a3b8;">Sign up to save your BrightFX Risk Suite calculations.</p>
        {{% with msgs = get_flashed_messages() %}}{{% for m in msgs %}}<div class="alert">{{{{ m }}}}</div>{{% endfor %}}{{% endwith %}}
        <form method="post">
          <label>Name or Trader Handle</label>
          <input name="name" required>
          <label>Email Address</label>
          <input type="email" name="email" required>
          <label>Password (min. 6 characters)</label>
          <div style="position:relative;">
            <input type="password" id="pw" name="password" required>
            <button type="button" onclick="togglePw('pw')" style="position:absolute; right:10px; top:10px; background:none; border:none; color:#38bdf8; cursor:pointer; font-size:12px;">Show</button>
          </div>
          <button class="btn-submit" type="submit">Create Account</button>
        </form>
        <p style="font-size:13px; color:#94a3b8; margin-top:14px;">Already have an account? <a href="/login" style="color:#38bdf8;">Sign in</a></p>
      </div>
    </div>
    <div class="footer">
      <strong>Risk Disclaimer:</strong> For risk calculation only; not financial advice.<br>
      <strong>Privacy Note:</strong> Passwords are stored as cryptographic hashes.
    </div>
    <script>
      function togglePw(id) {{
        const x = document.getElementById(id);
        x.type = x.type === "password" ? "text" : "password";
      }}
    </script>
    </body></html>
    """)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        pw = request.form.get("password", "").strip()
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        conn.close()
        if user and check_password_hash(user["password_hash"], pw):
            session["user_id"] = user["id"]
            return redirect(url_for("home"))
        flash("Invalid email or password.")

    return render_template_string(f"""
    <!doctype html><html><head><title>Sign In - BrightFX Risk Suite</title><meta name="viewport" content="width=device-width, initial-scale=1">{BASE_STYLE}</head><body>
    <div style="max-width:420px; margin:50px auto; padding:0 16px;">
      <div class="card">
        <h2 style="margin:0 0 6px; color:#38bdf8;">Sign In</h2>
        <p style="margin:0 0 14px; font-size:13px; color:#94a3b8;">Sign in to save setups on BrightFX Risk Suite.</p>
        {{% with msgs = get_flashed_messages() %}}{{% for m in msgs %}}<div class="alert">{{{{ m }}}}</div>{{% endfor %}}{{% endwith %}}
        <form method="post">
          <label>Email Address</label>
          <input type="email" name="email" required>
          <label>Password</label>
          <div style="position:relative;">
            <input type="password" id="pw" name="password" required>
            <button type="button" onclick="togglePw('pw')" style="position:absolute; right:10px; top:10px; background:none; border:none; color:#38bdf8; cursor:pointer; font-size:12px;">Show</button>
          </div>
          <div style="text-align:right; margin-top:8px;">
            <a href="/forgot-password" style="font-size:12px; color:#38bdf8; text-decoration:none;">Forgot password?</a>
          </div>
          <button class="btn-submit" type="submit">Sign In</button>
        </form>
        <p style="font-size:13px; color:#94a3b8; margin-top:14px;">New trader? <a href="/register" style="color:#38bdf8;">Create an account</a></p>
      </div>
    </div>
    <div class="footer">
      <strong>Risk Disclaimer:</strong> For risk calculation only; not financial advice.<br>
      <strong>Privacy Note:</strong> Passwords are stored as cryptographic hashes.
    </div>
    <script>
      function togglePw(id) {{
        const x = document.getElementById(id);
        x.type = x.type === "password" ? "text" : "password";
      }}
    </script>
    </body></html>
    """)


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        conn.close()
        if user:
            token = serializer.dumps(email, salt="password-reset")
            reset_url = url_for("reset_password", token=token, _external=True)
            ok, err = send_reset_email(email, reset_url)
            if not ok:
                flash(f"Email could not be sent yet: {err}")
                return redirect(url_for("forgot_password"))
        flash("If that email is registered, a password reset link has been sent to your inbox (check spam too).")
        return redirect(url_for("login"))

    return render_template_string(f"""
    <!doctype html><html><head><title>Forgot Password - BrightFX Risk Suite</title><meta name="viewport" content="width=device-width, initial-scale=1">{BASE_STYLE}</head><body>
    <div style="max-width:420px; margin:50px auto; padding:0 16px;">
      <div class="card">
        <h2 style="margin:0 0 6px; color:#38bdf8;">Forgot Password</h2>
        <p style="margin:0 0 14px; font-size:13px; color:#94a3b8;">Enter your registered email address and we will send you a secure password reset link.</p>
        {{% with msgs = get_flashed_messages() %}}{{% for m in msgs %}}<div class="alert">{{{{ m }}}}</div>{{% endfor %}}{{% endwith %}}
        <form method="post">
          <label>Registered Email Address</label>
          <input type="email" name="email" required>
          <button class="btn-submit" type="submit">Send Reset Link</button>
        </form>
        <p style="font-size:13px; color:#94a3b8; margin-top:14px;"><a href="/login" style="color:#38bdf8;">← Back to Sign In</a></p>
      </div>
    </div>
    </body></html>
    """)


@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    try:
        email = serializer.loads(token, salt="password-reset", max_age=1800)  # 30 minutes
    except (BadSignature, SignatureExpired):
        flash("That password reset link is invalid or has expired. Please request a new one.")
        return redirect(url_for("forgot_password"))

    if request.method == "POST":
        new_pw = request.form.get("new_password", "").strip()
        if len(new_pw) < 6:
            flash("New password must be at least 6 characters.")
            return redirect(url_for("reset_password", token=token))
        conn = get_db()
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE email = ?",
            (generate_password_hash(new_pw), email),
        )
        conn.commit()
        conn.close()
        flash("Your password has been reset! You can now sign in.")
        return redirect(url_for("login"))

    return render_template_string(f"""
    <!doctype html><html><head><title>Set New Password - BrightFX Risk Suite</title><meta name="viewport" content="width=device-width, initial-scale=1">{BASE_STYLE}</head><body>
    <div style="max-width:420px; margin:50px auto; padding:0 16px;">
      <div class="card">
        <h2 style="margin:0 0 6px; color:#38bdf8;">Set New Password</h2>
        <p style="margin:0 0 14px; font-size:13px; color:#94a3b8;">Creating a new password for <strong>{email}</strong>.</p>
        {{% with msgs = get_flashed_messages() %}}{{% for m in msgs %}}<div class="alert">{{{{ m }}}}</div>{{% endfor %}}{{% endwith %}}
        <form method="post">
          <label>New Password (min. 6 characters)</label>
          <div style="position:relative;">
            <input type="password" id="newpw" name="new_password" required>
            <button type="button" onclick="togglePw('newpw')" style="position:absolute; right:10px; top:10px; background:none; border:none; color:#38bdf8; cursor:pointer; font-size:12px;">Show</button>
          </div>
          <button class="btn-submit" type="submit">Update Password</button>
        </form>
      </div>
    </div>
    <script>
      function togglePw(id) {{
        const x = document.getElementById(id);
        x.type = x.type === "password" ? "text" : "password";
      }}
    </script>
    </body></html>
    """)


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        entered_pw = request.form.get("admin_password", "").strip()
        if not ADMIN_PASSWORD:
            flash("ADMIN_PASSWORD is not set in Render environment variables yet.")
        elif entered_pw == ADMIN_PASSWORD:
            session["is_admin"] = True
            return redirect(url_for("admin_dashboard"))
        else:
            flash("Invalid admin password.")

    return render_template_string(f"""
    <!doctype html>
    <html>
    <head>
      <title>Admin Sign In - BrightFX Risk Suite</title>
      <meta name="viewport" content="width=device-width, initial-scale=1">
      {BASE_STYLE}
    </head>
    <body>
      <div style="max-width:420px; margin:60px auto; padding:0 16px;">
        <div class="card">
          <h2 style="margin:0 0 6px; color:#38bdf8;">Admin Access</h2>
          <p style="margin:0 0 14px; font-size:13px; color:#94a3b8;">Enter the admin password to view registered users.</p>
          {{% with msgs = get_flashed_messages() %}}
            {{% for m in msgs %}}<div class="alert">{{{{ m }}}}</div>{{% endfor %}}
          {{% endwith %}}
          <form method="post">
            <label>Admin Password</label>
            <div style="position:relative;">
              <input type="password" id="adminpw" name="admin_password" required>
              <button type="button" onclick="togglePw('adminpw')" style="position:absolute; right:10px; top:10px; background:none; border:none; color:#38bdf8; cursor:pointer; font-size:12px;">Show</button>
            </div>
            <button class="btn-submit" type="submit">Unlock Dashboard</button>
          </form>
          <p style="font-size:13px; color:#94a3b8; margin-top:14px;"><a href="/login" style="color:#38bdf8;">← Back to User Sign In</a></p>
        </div>
      </div>
      <script>
        function togglePw(id) {{
          const x = document.getElementById(id);
          x.type = x.type === "password" ? "text" : "password";
        }}
      </script>
    </body>
    </html>
    """)


@app.route("/admin")
@admin_required
def admin_dashboard():
    conn = get_db()
    users = conn.execute("""
        SELECT
            u.id,
            u.name,
            u.email,
            COUNT(s.id) AS total_setups
        FROM users u
        LEFT JOIN saved_setups s ON s.user_id = u.id
        GROUP BY u.id, u.name, u.email
        ORDER BY u.id DESC
    """).fetchall()
    conn.close()

    rows_html = "".join(
        f"<tr>"
        f"<td>{u['id']}</td>"
        f"<td>{u['name']}</td>"
        f"<td>{u['email']}</td>"
        f"<td>{u['total_setups']}</td>"
        f"</tr>"
        for u in users
    ) or "<tr><td colspan='4' style='color:#64748b;'>No registered users yet.</td></tr>"

    return render_template_string(f"""
    <!doctype html>
    <html>
    <head>
      <title>Admin Dashboard - BrightFX Risk Suite</title>
      <meta name="viewport" content="width=device-width, initial-scale=1">
      {BASE_STYLE}
    </head>
    <body>
      <div class="topbar">
        <div>
          <a href="/admin" class="logo">BrightFX Admin</a>
          <div class="tagline">Registered users overview ({len(users)} total)</div>
        </div>
        <div class="nav-actions">
          <a href="/" class="btn-ghost">Calculator</a>
          <a href="/admin/logout" class="btn-ghost">Lock Admin</a>
        </div>
      </div>

      <div style="max-width:960px; margin:26px auto; padding:0 20px;">
        <div class="card">
          <div class="card-head">
            <h2 style="margin:0; color:#38bdf8; font-size:20px;">Registered Users</h2>
            <span style="font-size:12px; color:#94a3b8;">Password hashes hidden</span>
          </div>
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Name / Handle</th>
                <th>Email</th>
                <th>Saved Setups</th>
              </tr>
            </thead>
            <tbody>
              {rows_html}
            </tbody>
          </table>
        </div>
      </div>
    </body>
    </html>
    """)


@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("admin_login"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)