"""Five beginner-friendly strategies. Each one is a pure function: bars in, trade plan or None out.

The live desk and the backtest call the same functions, so the past results shown in the app
describe the rules that are really being traded. Buying only: no shorting, no borrowing, no options.
"""

INFO = {
    "orb": {
        "name": "Opening breakout", "kind": "day",
        "idea": "The first 15 minutes set a high and a low. If the price then closes above that high on busy trading, buyers are in charge, so I join them for the rest of the day.",
        "buy": "A 5-minute candle closes above the high of the first 15 minutes, before 11:30 am, on at least 1.5 times the usual opening volume.",
        "stop": "Halfway back into the opening range.", "exit": "At 1.5 times the risk, or 3:50 pm New York time the same day.",
        "tip": "Wait for the candle to close above the line. A quick poke above it often falls straight back.",
    },
    "gap": {
        "name": "Gap that holds", "kind": "day",
        "idea": "Big news overnight can make a stock open well above yesterday's close. If it is still holding that jump after 30 minutes, the news may matter to big investors.",
        "buy": "The stock opens 2% to 10% higher, and at 10:00 am it is above both its opening price and the day's average price.",
        "stop": "The lowest price of the first 30 minutes.", "exit": "At 2 times the risk, or 3:50 pm New York time the same day.",
        "tip": "Never buy a gap in the first minutes. Let the early rush finish and see who is left.",
    },
    "dip": {
        "name": "Dip in a rising stock", "kind": "swing",
        "idea": "Healthy stocks take breathers. When a stock in a long climb drops sharply for a few days, it often bounces.",
        "buy": "The price is above its 200-day average, but the 2-day RSI is under 10, which means it fell hard and fast. I place a limit order at the last close.",
        "stop": "2.5 normal days of movement below the entry.", "exit": "When it closes above its 5-day average, or after 5 trading days.",
        "tip": "A dip is only a dip if the bigger trend is up. In a falling stock it is just a fall.",
    },
    "breakout": {
        "name": "20-day high", "kind": "swing",
        "idea": "A stock that closes at its highest price in a month has no recent buyers sitting on a loss and waiting to sell. That can let it keep going.",
        "buy": "It closes at a 20-day high on 1.5 times normal volume, in a rising trend. I place a limit order at that close.",
        "stop": "2 normal days of movement below the entry.", "exit": "At 1.5 times the risk, or after 10 trading days.",
        "tip": "Volume is the lie detector. A new high that nobody traded is easy to undo.",
    },
    "leader": {
        "name": "Leader on sale", "kind": "swing",
        "idea": "The strongest stocks of the last few months tend to stay strong for a while. I wait for one to come back to its 20-day average instead of chasing it.",
        "buy": "Up at least 20% in 3 months, above its 50-day average, and back within 1% of its 20-day average. I place a limit order at the last close.",
        "stop": "2 normal days of movement below the entry.", "exit": "At 2 times the risk, or after 10 trading days.",
        "tip": "Strong stock, calm price. If you feel you must buy this second, you are probably chasing.",
    },
}


def mean(xs):
    return sum(xs) / len(xs)


def atr(bars, n=14):
    """Average true range: how many dollars the stock normally moves in a day."""
    trs = [max(b["h"] - b["l"], abs(b["h"] - a["c"]), abs(b["l"] - a["c"])) for a, b in zip(bars[-n - 1:-1], bars[-n:])]
    return mean(trs)


def rsi2(closes):
    """2-day RSI with Wilder smoothing, warmed up over the last 60 closes. 0 is a hard fall, 100 a hard rise."""
    c = closes[-60:]
    up = down = 0.0
    for a, b in zip(c, c[1:]):
        up, down = (up + max(b - a, 0)) / 2, (down + max(a - b, 0)) / 2
    return 100.0 if down == 0 else 100 - 100 / (1 + up / down)


def asleep(bars):
    """A stock that barely moves, usually because a takeover price is already agreed. Nothing to trade there."""
    return atr(bars) / bars[-1]["c"] < 0.008


def dip(bars):
    if len(bars) < 205 or asleep(bars):
        return None
    c = [b["c"] for b in bars]
    sma200, rsi = mean(c[-200:]), rsi2(c)
    if not (c[-1] > sma200 and rsi < 10):
        return None
    a = atr(bars)
    return {"limit": c[-1], "stop": c[-1] - 2.5 * a, "target": None, "max_days": 5, "exit_ma": 5, "score": 10 - rsi,
            "facts": {"rsi": round(rsi, 1), "above200": round((c[-1] / sma200 - 1) * 100, 1), "fall5": round((c[-1] / c[-6] - 1) * 100, 1)}}


def breakout(bars):
    if len(bars) < 60 or asleep(bars):
        return None
    c = [b["c"] for b in bars]
    vol = bars[-1]["v"] / max(mean([b["v"] for b in bars[-21:-1]]), 1)
    if not (c[-1] > max(c[-21:-1]) and vol >= 1.5 and c[-1] > mean(c[-50:])):
        return None
    a = atr(bars)
    return {"limit": c[-1], "stop": c[-1] - 2 * a, "target": c[-1] + 3 * a, "max_days": 10, "exit_ma": None, "score": min(vol, 5),
            "facts": {"volume": round(vol, 1), "day": round((c[-1] / c[-2] - 1) * 100, 1)}}


def leader(bars):
    if len(bars) < 70 or asleep(bars):
        return None
    c = [b["c"] for b in bars]
    gain, sma20 = c[-1] / c[-64] - 1, mean(c[-20:])
    if not (gain >= 0.20 and c[-1] > mean(c[-50:]) and abs(c[-1] / sma20 - 1) <= 0.01):
        return None
    a = atr(bars)
    return {"limit": c[-1], "stop": c[-1] - 2 * a, "target": c[-1] + 4 * a, "max_days": 10, "exit_ma": None, "score": min(gain * 10, 8),
            "facts": {"gain3m": round(gain * 100, 1), "from20": round((c[-1] / sma20 - 1) * 100, 1)}}


SWING = {"dip": dip, "breakout": breakout, "leader": leader}


def orb(bars, prev_close, usual_open_volume, last_entry_t):
    """bars: today's finished 5-minute candles. Fires only when the newest one is the first close above the range."""
    if len(bars) < 4 or bars[-1]["t"] + 300 > last_entry_t:
        return None
    first = bars[:3]
    high, low = max(b["h"] for b in first), min(b["l"] for b in first)
    width, opened = (high - low) / low, first[0]["o"] / prev_close - 1
    volume = sum(b["v"] for b in first) / max(usual_open_volume, 1)
    if not (0.003 <= width <= 0.025 and abs(opened) < 0.02 and volume >= 1.5):
        return None
    if bars[-1]["c"] <= high or any(b["c"] > high for b in bars[3:-1]):
        return None
    entry, stop = bars[-1]["c"], (high + low) / 2
    if entry - high > (high - low) / 2:     # it already ran away, do not chase
        return None
    return {"entry": entry, "stop": stop, "target": entry + 1.5 * (entry - stop), "score": min(volume, 5),
            "facts": {"range_high": round(high, 2), "range_low": round(low, 2), "volume": round(volume, 1)}}


def gap(bars, prev_close):
    """bars: today's finished 5-minute candles, at least the first six (30 minutes)."""
    if len(bars) < 6:
        return None
    opened = bars[0]["o"] / prev_close - 1
    total = sum(b["v"] for b in bars)
    if not (0.02 <= opened <= 0.10) or total == 0:
        return None
    vwap = sum((b["h"] + b["l"] + b["c"]) / 3 * b["v"] for b in bars) / total
    entry, stop = bars[-1]["c"], min(b["l"] for b in bars[:6])
    if not (stop > prev_close and entry > bars[0]["o"] and entry > vwap and 0.003 <= (entry - stop) / entry <= 0.04):
        return None
    return {"entry": entry, "stop": stop, "target": entry + 2 * (entry - stop), "score": opened * 50,
            "facts": {"gap": round(opened * 100, 1), "vwap": round(vwap, 2)}}


def why(key, facts):
    """The reason for a trade, in words a beginner can follow."""
    f = facts
    return {
        "orb": lambda: f"It closed above ${f['range_high']:.2f}, the highest price of the first 15 minutes, with {f['volume']} times its usual opening volume. Buyers are showing up.",
        "gap": lambda: f"It opened {f['gap']}% higher than yesterday and was still holding the jump after 30 minutes, above the day's average price of ${f['vwap']:.2f}.",
        "dip": lambda: f"It {'fell' if f['fall5'] < 0 else 'rose'} {abs(f['fall5'])}% over five days, but it is still {f['above200']}% above its 200-day average. The 2-day RSI is {f['rsi']}, so the fall looks stretched and a bounce is worth a small try.",
        "breakout": lambda: f"It closed at its highest price in 20 days, a {f['day']}% day, on {f['volume']} times normal volume. More people than usual agreed on the higher price.",
        "leader": lambda: f"It is up {f['gain3m']}% in three months and has eased back to within {abs(f['from20'])}% of its 20-day average. I would rather buy a strong stock when it is calm than when it is jumping.",
    }[key]()
