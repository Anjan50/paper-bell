"""Replay the latest finished session through the real desk code, in a scratch folder.

It proves the whole day works (orders, fills, stops, closing, day file) and never touches data/.
At every step the desk only sees candles that existed at that moment.   python -m paperbell.rehearse [out-folder]
"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

from . import config as C
from . import engine, news
from . import market as M


def main(out):
    real_chart, real_spark, cache, clock = M.chart, M.spark, {}, {}
    day = datetime.fromtimestamp(real_chart("SPY", "5d", "1d")[0][-1]["t"], M.NY).date().isoformat()

    def chart(symbol, span="1y", interval="1d"):
        key = (symbol, span, interval)
        if key not in cache:
            cache[key] = real_chart(*key)
        bars, meta = cache[key]
        seen = [b for b in bars if b["t"] < clock["now"]]
        if interval != "1d" and seen:
            meta = {**meta, "regularMarketPrice": seen[-1]["o"]}
        return seen, meta

    def spark(symbols, span="1d", interval="5m"):
        if "spark" not in cache:
            cache["spark"] = real_spark(symbols, span, interval)
        got, bad = cache["spark"]
        return {s: {**x, "points": [p for p in x["points"] if p[0] < clock["now"]]} for s, x in got.items()}, bad

    out = Path(out)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for f in C.DATA.glob("backtest-*.json"):
        shutil.copy(f, out)
    M.chart, M.spark, C.DATA, C.FIRST_DAY = chart, spark, out, day
    stock_news = news.stock
    news.stock = lambda s, since: [n for n in stock_news(s, since) if n["t"] <= clock["now"]]
    minutes = [8 * 60, 9 * 60 + 22] + list(range(9 * 60 + 32, 16 * 60, 10)) + [16 * 60 + 6]
    for m in minutes:
        clock["now"] = M.at(day, f"{m // 60:02d}:{m % 60:02d}")
        desk = engine.Desk(clock["now"])
        if desk.tick():
            desk.store()
        for note in desk.notes:
            print(f"{m // 60:02d}:{m % 60:02d}", note)
    s, trades = engine.load("state.json", {}), engine.load("trades.json", [])
    total = C.START_CASH + sum(t["pnl"] for t in trades) + sum((p["last"] - p["entry"]) * p["qty"] for p in s["positions"])
    assert abs(total - s["equity"]) < 0.05, f"The books do not balance: {total} against {s['equity']}"
    print("Books balance:", s["equity"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".cache/rehearsal")
