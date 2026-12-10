#!/usr/bin/env python3
"""GOOGL/FLNC price check, single run for GitHub Actions cron (every 5 min).
Triggers: GOOGL < $285 or > $300; FLNC > $6.00 or < $4.50.
Alerts once per trigger per day; state in alert_state.json (committed back).
Push via ntfy (NTFY_TOPIC env) and/or Discord webhook (DISCORD_WEBHOOK_URL env).
Only checks during US market hours (Mon-Fri 09:30-16:00 America/New_York).
"""
import json
import os
import urllib.request
import urllib.error
from datetime import datetime
from zoneinfo import ZoneInfo

STATE_FILE = "alert_state.json"
TRIGGERS = [
    ("GOOGL", "GOOGL 跌回 $285 下方", lambda p: p < 285.00),
    ("GOOGL", "GOOGL 涨到 $300 上方", lambda p: p > 300.00),
    ("FLNC", "FLNC 涨到 $6.00 上方", lambda p: p > 6.00),
    ("FLNC", "FLNC 跌破 $4.50", lambda p: p < 4.50),
]


def fetch_price(symbol):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1d&interval=1m"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        meta = data["chart"]["result"][0]["meta"]
        price = meta.get("regularMarketPrice") or meta.get("previousClose")
        return float(price) if price else None
    except Exception as e:
        print(f"fetch {symbol} failed: {e}", flush=True)
        return None


def send_alert(text):
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if topic:
        req = urllib.request.Request(
            f"https://ntfy.sh/{topic}",
            data=f"价格提醒：{text}".encode("utf-8"),
            headers={"Title": "GOOGL/FLNC Price Alert"},
        )
        try:
            urllib.request.urlopen(req, timeout=20)
            print(f"ntfy sent: {text}", flush=True)
        except Exception as e:
            print(f"ntfy failed: {e}", flush=True)
    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if webhook:
        payload = json.dumps({"content": f"📈 价格提醒：{text}"}).encode("utf-8")
        req = urllib.request.Request(webhook, data=payload,
                                     headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=20)
            print(f"discord sent: {text}", flush=True)
        except Exception as e:
            print(f"discord failed: {e}", flush=True)
    if not topic and not webhook:
        print(f"ALERT (no push configured): {text}", flush=True)


def main():
    now_et = datetime.now(ZoneInfo("America/New_York"))
    if now_et.weekday() >= 5 or not (9.5 <= now_et.hour + now_et.minute / 60 < 16):
        print(f"outside market hours ({now_et}), skip", flush=True)
        return
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, json.JSONDecodeError):
        state = {}
    today = now_et.strftime("%Y-%m-%d")
    prices = {s: fetch_price(s) for s in ("GOOGL", "FLNC")}
    for s, p in prices.items():
        print(f"{s} ${p:.2f}" if p else f"{s} no price", flush=True)
    changed = False
    for symbol, label, cond in TRIGGERS:
        price = prices.get(symbol)
        key = f"{today}:{label}"
        if price is not None and cond(price) and not state.get(key):
            send_alert(f"{label}，当前价 ${price:.2f}（不是投资建议）")
            state[key] = True
            changed = True
    # prune old days, keep file small; always write to keep repo active
    state = {k: v for k, v in state.items() if k.startswith(today)}
    state["last_check_et"] = now_et.strftime("%Y-%m-%d %H:%M")
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
