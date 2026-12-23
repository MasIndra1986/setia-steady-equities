"""Offline checks for bot.py logic (no network, no orders). Run: python3 test_bot.py"""
import math
from datetime import date, datetime, time as dtime
from zoneinfo import ZoneInfo

import bot

ET = ZoneInfo("America/New_York")

# Basket is cash-ballasted and inside the venue 25%-per-order cap.
assert abs(sum(bot.BASE_WEIGHTS.values()) - bot.EXPOSURE_CAP) < 1e-9
assert max(bot.BASE_WEIGHTS.values()) < 0.25

# MPPM(gamma=10) sanity: steady +0.2%/day beats alternating +1%/-0.6%
# at the same arithmetic mean, because variance is penalised 5x.
def mppm(rs, gamma=10):
    return (252 / (1 - gamma)) * math.log(sum((1 + r) ** (1 - gamma) for r in rs) / len(rs))

steady = mppm([0.002] * 5)
wild = mppm([0.01, -0.006, 0.01, -0.006, 0.002])
assert steady > wild > mppm([0.0] * 5) == 0.0
# 45% exposure to a +0.4% index day with tiny variance stays positive.
assert mppm([0.45 * 0.004] * 5) > 0
# One -3% portfolio day is heavily punished: the reason for the cash ballast.
assert mppm([0.002, 0.002, -0.03, 0.002, 0.002]) < 0

# Risk scale: drawdown brakes and final-day profit protection.
assert bot.exposure_scale(100_000, date(2026, 12, 23), datetime(2026, 12, 23, 11, tzinfo=ET)) == 1.0
assert bot.exposure_scale(98_500, date(2026, 12, 28), datetime(2026, 12, 28, 11, tzinfo=ET)) == 0.5
assert bot.exposure_scale(97_500, date(2026, 12, 28), datetime(2026, 12, 28, 11, tzinfo=ET)) < 0.25
assert bot.exposure_scale(101_000, date(2026, 12, 30), datetime(2026, 12, 30, 15, tzinfo=ET)) < 0.5

# Session windows respect the Dec 24 early close.
assert bot.session_windows(date(2026, 12, 24))[-1][1] == dtime(12, 45)
assert bot.session_windows(date(2026, 12, 30))[-1][1] == dtime(15, 45)
assert len(bot.SESSIONS) == 5

print("all offline checks passed; steady MPPM=%.3f wild MPPM=%.3f" % (steady, wild))
