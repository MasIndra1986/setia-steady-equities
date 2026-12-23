"""Setia Steady Equities — live paper bot for predicted-stocks-week-01.

Runs on the entrant's own machine against https://predicted.gg (paper only,
no real money). Strategy is built for annualized MPPM(gamma=10) over five
NYSE daily splits: MPPM ~= 252 * (mean daily excess return - 5 * variance),
so the bot holds a diversified, cash-ballasted ETF basket at moderate
exposure instead of concentrated lottery positions.

Basket (target weights of equity, ~45% invested, ~55% cash):
  SPY 16%  QQQ 7%  USMV 8%  SCHD 6%  XLP 4%  XLV 4%
USMV/XLP/XLV damp variance; SPY/QQQ carry the equity premium. A 20-day
momentum tilt from Stooq daily closes scales each weight 0.75x-1.15x,
then weights are renormalised to the exposure cap.

Risk rules:
  - Deploy in two tranches per session (late morning / early afternoon ET),
    never in the first 30 minutes, never after 15:45 ET (12:45 on Dec 24).
  - Drawdown from the $100,000 start: >1.2% halves exposure, >2% cuts to 10%.
  - Final session (Dec 30): if cumulative profit > 0.6%, de-risk to 20%
    exposure in the afternoon to protect the score from variance penalty.
  - Every race order is tagged mf1.<commit8>.<n> with a deterministic n
    (session_index*100 + slot), so a restart re-sends the same
    client_order_id and the venue returns the first order (idempotent).
  - Orders are notional market buys / qty sells sized from live positions;
    no leverage, no shorts, no options, stock asset class only.

Env: CT_API_KEY (required), RACE_COMMIT8 (required, 8 hex of submitted
commit), PREDICTED_API_URL (default https://predicted.gg),
BOT_STATE (default ./bot-state.json next to this file), ONCE=1 for one tick.
Never commit the API key.
"""
from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import subprocess
import sys
import time
from datetime import datetime, date, time as dtime
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
BASE_WEIGHTS = {"SPY": 0.16, "QQQ": 0.07, "USMV": 0.08, "SCHD": 0.06, "XLP": 0.04, "XLV": 0.04}
EXPOSURE_CAP = 0.45
START_EQUITY = 100_000.0
SESSIONS = [date(2026, 12, 23), date(2026, 12, 24), date(2026, 12, 28),
            date(2026, 12, 29), date(2026, 12, 30)]
EARLY_CLOSE = {date(2026, 12, 24)}
MIN_ORDER_USD = 250.0


def api(method: str, path: str, payload: dict | None = None) -> dict:
    base = os.environ.get("PREDICTED_API_URL", "https://predicted.gg").rstrip("/")
    key = os.environ["CT_API_KEY"]
    # curl is used instead of urllib: the venue's edge rejects the default
    # Python-urllib signature, while curl is a normal API client.
    cmd = ["curl", "-s", "--max-time", "30", "-X", method, base + path,
           "-H", f"Authorization: Bearer {key}", "-H", "Content-Type: application/json",
           "-H", "Accept: application/json", "-w", "\n%{http_code}"]
    if payload is not None:
        cmd += ["-d", json.dumps(payload)]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=40).stdout
    body, _, code = out.rpartition("\n")
    if not code.startswith("2"):
        raise RuntimeError(f"{method} {path} HTTP {code}: {body[:300]}")
    return json.loads(body)


def stooq_closes(symbol: str, days: int = 25) -> list[float]:
    url = f"https://stooq.com/q/d/l/?s={symbol.lower()}.us&i=d"
    try:
        req = Request(url, headers={"User-Agent": "setia-steady-equities/1.0"})
        text = urlopen(req, timeout=8).read().decode("utf-8", "replace")
        rows = list(csv.DictReader(io.StringIO(text)))
        closes = [float(r["Close"]) for r in rows if r.get("Close") not in (None, "", "N/D")]
        return closes[-days:]
    except Exception as exc:  # feed is advisory only; sizing falls back to base weights
        print(f"price feed {symbol}: {exc}", file=sys.stderr)
        return []


_weights_cache: dict[str, dict[str, float]] = {}


def tilted_weights() -> dict[str, float]:
    today = datetime.now(ET).date().isoformat()
    if today in _weights_cache:
        return _weights_cache[today]
    weights = {}
    feed_down = False
    for sym, base in BASE_WEIGHTS.items():
        closes = [] if feed_down else stooq_closes(sym)
        if not closes:
            feed_down = True  # one failure: do not stall the tick on the rest
        tilt = 1.0
        if len(closes) >= 21 and closes[-21] > 0:
            mom20 = closes[-1] / closes[-21] - 1.0
            tilt = min(1.15, max(0.75, 1.0 + 2.0 * mom20))
        weights[sym] = base * tilt
    total = sum(weights.values())
    if total > EXPOSURE_CAP:
        weights = {s: w * EXPOSURE_CAP / total for s, w in weights.items()}
    _weights_cache[today] = weights
    return weights


def exposure_scale(equity: float, today: date, now_et: datetime) -> float:
    dd = 1.0 - equity / START_EQUITY
    if dd > 0.02:
        return 0.10 / EXPOSURE_CAP
    if dd > 0.012:
        return 0.5
    if today == SESSIONS[-1] and equity > START_EQUITY * 1.006 and now_et.time() >= dtime(14, 0):
        return 0.20 / EXPOSURE_CAP
    return 1.0


def session_windows(today: date) -> list[tuple[dtime, dtime, float]]:
    """(start, end, cumulative fraction of target) deployment windows in ET."""
    if today in EARLY_CLOSE:
        return [(dtime(10, 0), dtime(11, 0), 0.5), (dtime(11, 30), dtime(12, 45), 1.0)]
    return [(dtime(10, 0), dtime(12, 0), 0.5), (dtime(13, 0), dtime(15, 45), 1.0)]


def load_state(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text())
    return {"done_slots": []}


def tick(commit8: str, state_path: Path) -> None:
    now_et = datetime.now(ET)
    today = now_et.date()
    if today not in SESSIONS:
        print(f"{now_et.isoformat()} not a race session; idle")
        return
    windows = session_windows(today)
    active = [(i, frac) for i, (a, b, frac) in enumerate(windows) if a <= now_et.time() <= b]
    if not active:
        print(f"{now_et.isoformat()} outside deployment windows; idle")
        return
    slot_window, frac = active[-1]
    state = load_state(state_path)
    account = api("GET", "/v1/account")
    equity = float(account["equity"])
    scale = exposure_scale(equity, today, now_et)
    weights = tilted_weights()
    positions = {p["symbol"]: p for p in api("GET", "/v1/positions").get("items", [])}
    day_idx = SESSIONS.index(today)
    print(f"{now_et.isoformat()} equity={equity:.2f} window={slot_window} frac={frac} scale={scale:.2f}")
    for sym_idx, (sym, weight) in enumerate(sorted(weights.items())):
        target_usd = equity * weight * scale * frac
        pos = positions.get(sym, {})
        held_qty = float(pos.get("qty") or 0)
        mark = float(pos.get("mark_price") or 0)
        held_usd = held_qty * mark
        delta = target_usd - held_usd
        slot = day_idx * 100 + slot_window * 20 + sym_idx
        tag = f"mf1.{commit8}.{slot}"
        if tag in state["done_slots"]:
            continue
        if delta >= MIN_ORDER_USD:
            order = {"client_order_id": tag, "symbol": sym, "asset_class": "stock",
                     "side": "buy", "type": "market", "notional": f"{delta:.2f}",
                     "time_in_force": "day"}
        elif delta <= -MIN_ORDER_USD and held_qty > 0 and mark > 0:
            sell_qty = min(held_qty, abs(delta) / mark)
            order = {"client_order_id": tag, "symbol": sym, "asset_class": "stock",
                     "side": "sell", "type": "market", "qty": f"{sell_qty:.6f}",
                     "time_in_force": "day"}
        else:
            continue
        resp = api("POST", "/v1/orders", order)
        o = resp.get("order", {})
        print(f"  {tag} {order['side']} {sym} delta=${delta:.2f} status={o.get('status')} "
              f"filled_qty={o.get('filled_qty')}")
        state["done_slots"].append(tag)
        state_path.write_text(json.dumps(state, indent=2))


def main() -> int:
    commit8 = os.environ.get("RACE_COMMIT8", "").lower()
    if not re.fullmatch(r"[0-9a-f]{8}", commit8):
        print("RACE_COMMIT8 must be the first 8 hex chars of the submitted commit", file=sys.stderr)
        return 2
    if not os.environ.get("CT_API_KEY"):
        print("CT_API_KEY is required (never commit it)", file=sys.stderr)
        return 2
    state_path = Path(os.environ.get("BOT_STATE", Path(__file__).with_name("bot-state.json")))
    while True:
        try:
            tick(commit8, state_path)
        except Exception as exc:
            print(f"tick error: {exc}", file=sys.stderr)
        if os.environ.get("ONCE") == "1":
            return 0
        time.sleep(120)


if __name__ == "__main__":
    raise SystemExit(main())
