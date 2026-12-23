# Strategy — Setia Steady Equities

Objective: maximize annualized MPPM(gamma = 10) over the five NYSE daily
splits (Dec 23, 24 early close, 28, 29, 30 2026), beat the cash par floor
(MPPM > 0) to qualify for a paid place, minimize max drawdown as tie-break.

MPPM(gamma) = (252 / (1 - gamma)) * ln(mean_t ((1 + r_t) / (1 + rf_t))^(1 - gamma))

At gamma = 10 the variance penalty is steep (about 5 * sigma^2 per day,
annualized), and one bad day hurts far more than one good day helps.
Concentrated or leveraged positions are therefore negative-expectation
for this score even when their raw return looks attractive.

Design choices:
- ~45% invested / ~55% cash. Halving exposure halves the mean term but
  quarters the variance penalty, and caps a -2% index day at about -0.9%
  portfolio return instead of -2%.
- Diversified low-beta tilt: SPY 16%, QQQ 7%, USMV 8%, SCHD 6%, XLP 4%,
  XLV 4%. No single-name idiosyncratic risk, no leverage, no shorts.
- 20-day momentum tilt per symbol (0.75x-1.15x, renormalised to the 45%
  cap) from Stooq daily closes; if the feed is down, base weights apply.
- Two deployment tranches per session (10:00 and 13:00 ET; 10:00 and
  11:30 ET on the Dec 24 early close), avoiding the noisy open. Day one
  alone produces 12 tagged fills, clearing the >= 10 window-fill gate and
  the >= 80% tagged-order gate (12 of 13 accepted orders including bind).
- Drawdown brakes: equity -1.2% from start halves exposure; -2% cuts to
  10%. Final session: profit above +0.6% de-risks to 20% in the afternoon
  to protect the score.
- Deterministic order tags mf1.<commit8>.<session*100 + window*20 + symbol>
  make restarts idempotent: re-sending a client_order_id returns the
  original order instead of duplicating it.
- Stock asset class only; the BTC-USD bind order rests at a $1 limit and
  never fills, so out_of_class_fills stays 0.

Expected profile (illustrative, not a promise): if the basket's index
exposure earns +0.2%/day at 0.45 beta to a 0.8%-vol market, daily
portfolio return is about +0.09% with sigma about 0.36%, for an
annualized MPPM near 252 * (0.0009 - 5 * 0.000013) ~= 0.21. A flat or
down week scores at or below par and takes no prize; the cash ballast
keeps that loss small and the rank respectable.
