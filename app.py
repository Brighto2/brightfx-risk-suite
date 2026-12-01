import json
import os
import sqlite3
from datetime import datetime, timezone, timedelta
from flask import request, jsonify

WAT = timezone(timedelta(hours=1))
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "brightfx-secret-2026")
DB_PATH = os.environ.get("DB_PATH", "users.db")


def init_signals_table():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT,
            symbol TEXT,
            side TEXT,
            model TEXT,
            entry REAL,
            stop_loss REAL,
            take_profit REAL,
            rr REAL,
            score INTEGER,
            verdict TEXT,
            suggested_lots REAL,
            reasons TEXT,
            status TEXT DEFAULT 'PENDING'
        )
    """)
    conn.commit()
    conn.close()


init_signals_table()


def evaluate_aplus_setup(data: dict) -> tuple[int, str, float, list[str]]:
    """
    Scores incoming Break & Retest / Breaker Block ('BB') and
    Smart Money Concepts ('SMC') setups.
    - Minimum R:R floor: 2.5R (below 2.5R is rejected)
    - A+ R:R sweet spot: 3.0R+ (or runner_mode=True / take_profit=0)
    - A+ approval threshold: score >= 75/100
    Returns: (score, verdict, rr, reasons)
    """
    setup_type = str(data.get("model", "BB")).upper()
    if setup_type not in ("BB", "SMC"):
        setup_type = "BB"

    score = 0
    reasons = []

    entry = float(data.get("entry", 0))
    sl = float(data.get("stop_loss", 0))
    tp = float(data.get("take_profit", 0))
    runner_mode = bool(data.get("runner_mode", False)) or tp == 0

    risk_dist = abs(entry - sl)
    if risk_dist <= 0:
        return 0, "REJECTED_INVALID_SL", 0.0, ["Stop-loss distance cannot be zero"]

    # 1. R:R check (2.5R minimum gate, 3.0R+ full A+ points)
    if runner_mode:
        rr = 999.0
        score += 25
        reasons.append("Runner mode active (3R partial + runner) (+25)")
    else:
        reward_dist = abs(tp - entry)
        rr = round(reward_dist / risk_dist, 2)
        if rr < 2.5:
            return 0, "REJECTED_LOW_RR", rr, [f"R:R {rr}R below 2.5R minimum"]
        elif rr >= 3.0:
            score += 25
            reasons.append(f"A+ R:R of {rr}R (>= 3.0R target) (+25)")
        else:
            score += 15
            reasons.append(f"Valid R:R of {rr}R (+15)")

    # 2. Retest freshness (avoid stale over-tested zones)
    retest_count = int(data.get("retest_count", 1))
    if retest_count == 1:
        score += 25
        reasons.append("Fresh 1st retest (+25)")
    elif retest_count == 2:
        score += 10
        reasons.append("2nd retest — caution (+10)")
    elif retest_count > 2:
        return 0, "REJECTED_STALE_ZONE", rr, [f"Zone tested {retest_count} times (stale)"]
    else:
        reasons.append("No retest confirmed yet (+0)")

    # 3. Displacement / Structure break quality for BB and SMC
    displacement = float(data.get("displacement_score", 0.65))
    if displacement >= 0.65:
        score += 25
        reasons.append(f"Strong {setup_type} displacement ({displacement}) (+25)")
    elif displacement >= 0.50:
        score += 15
        reasons.append(f"Moderate {setup_type} break ({displacement}) (+15)")
    else:
        reasons.append(f"Weak {setup_type} displacement ({displacement}) (+0)")

    # 4. Active session window (London 08:00-11:30 or NY 13:30-17:30 WAT)
    now_wat = datetime.now(WAT)
    hhmm = now_wat.hour * 100 + now_wat.minute
    in_london = 800 <= hhmm <= 1130
    in_ny = 1330 <= hhmm <= 1730

    if in_london or in_ny:
        session_name = "London" if in_london else "New York"
        score += 25
        reasons.append(f"{session_name} session active ({now_wat.strftime('%H:%M')} WAT) (+25)")
    else:
        reasons.append(f"Outside peak London/NY window ({now_wat.strftime('%H:%M')} WAT) (+0)")

    verdict = "A_PLUS_APPROVED" if score >= 75 else "SKIPPED"
    return score, verdict, rr, reasons


@app.route("/webhook/signal", methods=["POST"])
def webhook_signal():
    data = request.get_json(silent=True) or {}

    if data.get("secret") != WEBHOOK_SECRET:
        return jsonify({"ok": False, "error": "Invalid webhook secret"}), 401

    symbol = str(data.get("symbol", "EURUSD")).upper()
    side = str(data.get("side", "BUY")).upper()
    model = str(data.get("model", "BB")).upper()
    if model not in ("BB", "SMC"):
        model = "BB"

    entry = float(data.get("entry", 0))
    sl = float(data.get("stop_loss", 0))
    tp = float(data.get("take_profit", 0))
    balance = float(data.get("balance", 10000))
    risk_pct = float(data.get("risk_pct", 1.0))

    score, verdict, rr, reasons = evaluate_aplus_setup(data)

    pip_factor = 100 if "JPY" in symbol else (10 if "XAU" in symbol else 10000)
    pip_distance = abs(entry - sl) * pip_factor
    risk_usd = balance * (risk_pct / 100.0)
    suggested_lots = round(risk_usd / (pip_distance * 10.0), 2) if pip_distance > 0 else 0.01

    status = "READY_FOR_DEMO" if verdict == "A_PLUS_APPROVED" else "SKIPPED"

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT INTO signals (
            created_at, symbol, side, model, entry, stop_loss, take_profit,
            rr, score, verdict, suggested_lots, reasons, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        datetime.now(WAT).strftime("%Y-%m-%d %H:%M:%S WAT"),
        symbol, side, model, entry, sl, tp,
        rr, score, verdict, suggested_lots,
        json.dumps(reasons),
        status
    ))
    signal_id = c.lastrowid
    conn.commit()
    conn.close()

    return jsonify({
        "ok": True,
        "signal_id": signal_id,
        "symbol": symbol,
        "side": side,
        "model": model,
        "score": score,
        "verdict": verdict,
        "rr": rr,
        "suggested_lots": suggested_lots,
        "status": status,
        "reasons": reasons
    }), 200


@app.route("/api/demo-signals", methods=["GET"])
def get_demo_signals():
    secret = request.args.get("secret", "")
    if secret != WEBHOOK_SECRET:
        return jsonify({"ok": False, "error": "Unauthorized"}), 401

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM signals WHERE status = 'READY_FOR_DEMO' ORDER BY id ASC")
    rows = [dict(r) for r in c.fetchall()]
    conn.close()

    return jsonify({"ok": True, "signals": rows}), 200


@app.route("/api/demo-signals/<int:signal_id>/ack", methods=["POST"])
def ack_demo_signal(signal_id: int):
    data = request.get_json(silent=True) or {}
    if data.get("secret") != WEBHOOK_SECRET:
        return jsonify({"ok": False, "error": "Unauthorized"}), 401

    new_status = str(data.get("status", "EXECUTED_DEMO")).upper()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE signals SET status = ? WHERE id = ?", (new_status, signal_id))
    conn.commit()
    conn.close()

    return jsonify({"ok": True, "signal_id": signal_id, "status": new_status}), 200