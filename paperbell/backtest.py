"""How did these exact rules do in the past? Writes data/backtest-swing.json and data/backtest-day.json, the starting point for confidence.

  python -m paperbell.backtest swing     two years of daily candles, all current S&P 500 members
  python -m paperbell.backtest day       the last 60 days of 5-minute candles

Known flaw, also shown in the app: it uses today's S&P 500 list, so companies that fell out of the
index are missing. That makes the past look a little better than it was.
"""
import json
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime

from . import config as C
from . import market as M
from . import strategies as S


def trade_r(entry, exit_, stop):
    """Result in R: +1 means the trade made what it risked, -1 means it lost what it risked."""
    paid = entry * (1 + C.SLIPPAGE)
    return (exit_ - paid) / (paid - stop)


def swing_symbol(bars, key):
    out, i, fn = [], 205, S.SWING[key]
    while i < len(bars) - 1:
        p = fn(bars[:i + 1][-260:])
        i += 1
        if not p or bars[i]["l"] > p["limit"]:
            continue
        entry, held, done = min(bars[i]["o"], p["limit"]), 0, None
        for j in range(i, len(bars)):
            b, held = bars[j], j - i + 1
            if j > i and (held > p["max_days"] or (p["exit_ma"] and bars[j - 1]["c"] > S.mean([x["c"] for x in bars[j - p["exit_ma"]:j]]))):
                done = (j, b["o"] * (1 - C.SLIPPAGE))
            elif b["l"] <= p["stop"]:
                done = (j, min(b["o"], p["stop"]) * (1 - C.SLIPPAGE))
            elif j > i and p["target"] and b["h"] >= p["target"]:
                done = (j, max(b["o"], p["target"]))
            if done:
                break
        if not done:
            break
        out.append(trade_r(entry, done[1], p["stop"]))
        i = done[0]
    return out


def day_symbol(bars):
    days, out = defaultdict(list), {"orb": [], "gap": []}
    for b in bars:
        days[datetime.fromtimestamp(b["t"], M.NY).date().isoformat()].append(b)
    keys = sorted(days)
    for n in range(10, len(keys)):
        today, prev = days[keys[n]], days[keys[n - 1]][-1]["c"]
        if len(today) < 70:
            continue
        usual = S.mean([sum(b["v"] for b in days[k][:3]) for k in keys[n - 10:n]])
        for key in out:
            p = at = None
            if key == "orb":
                for i in range(4, 25):
                    p = S.orb(today[:i], prev, usual, M.at(keys[n], C.ORB_LAST_ENTRY))
                    if p:
                        at = i
                        break
            else:
                p, at = S.gap(today[:6], prev), 6
            if not p or today[at]["o"] <= p["stop"]:
                continue
            entry, end = today[at]["o"], M.at(keys[n], C.DAY_TRADE_EXIT)
            exit_ = today[-1]["c"]
            for b in today[at:]:
                if b["t"] >= end:
                    exit_ = b["o"] * (1 - C.SLIPPAGE)
                    break
                if b["l"] <= p["stop"]:
                    exit_ = min(b["o"], p["stop"]) * (1 - C.SLIPPAGE)
                    break
                if b["h"] >= p["target"]:
                    exit_ = max(b["o"], p["target"])
                    break
            out[key].append(trade_r(entry, exit_, p["stop"]))
    return out


def summary(rs, period):
    wins = [r for r in rs if r > 0]
    return {"trades": len(rs), "win_rate": round(len(wins) / len(rs), 3) if rs else 0,
            "avg_r": round(S.mean(rs), 3) if rs else 0, "period": period}


def job(args):
    which, symbol, now = args
    try:
        if which == "day":
            return day_symbol(M.chart(symbol, "60d", "5m")[0])
        bars = M.finished_days(M.chart(symbol, "3y")[0], now)[-705:]
        return {k: swing_symbol(bars, k) for k in S.SWING}
    except Exception as e:
        return f"{symbol} {type(e).__name__}"


def main(which):
    now = M.now_ny().timestamp()
    with ProcessPoolExecutor(8) as pool:
        done = list(pool.map(job, [(which, s, now) for s in M.sp500()], chunksize=8))
    bad = [d for d in done if isinstance(d, str)]
    good = [d for d in done if not isinstance(d, str)]
    period = "last 60 days, 5-minute candles" if which == "day" else "about 2 years, daily candles"
    keys = ("orb", "gap") if which == "day" else S.SWING
    result = {k: summary([r for d in good for r in d[k]], period) for k in keys}
    print(which, "symbols", len(good), "failed", bad[:5])
    print(json.dumps(result, indent=1))
    (C.DATA / f"backtest-{which}.json").write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
