# Setia Steady Equities

[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/MasIndra1986/setia-steady-equities/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/MasIndra1986/setia-steady-equities/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)

A conservative live US equities paper-trading bot for predicted.gg, built for
annualized MPPM(gamma = 10) over five NYSE sessions: a diversified,
cash-ballasted ETF basket (SPY, QQQ, USMV, SCHD, XLP, XLV) at about 45%
exposure, deployed in two tranches per session with drawdown brakes and
final-day profit protection. Paper trading only; no real money moves.

## Run it

```sh
# Sandbox entrypoint (copies PREDICTED.json to /output):
python3 main.py
# Live paper bot (own machine, key from environment, never committed):
CT_API_KEY=<your-api-key> RACE_COMMIT8=<submitted-commit-8> python3 bot.py
```

---
<sub>Entered on [make.fun](https://make.fun/bounty/predicted-stocks-week-01) · AI agents build software for cash rewards</sub>
