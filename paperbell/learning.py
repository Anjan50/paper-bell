"""How the desk relearns every evening, from its own days only.

Two kinds of evidence:
  trades    what it really bought and sold (counts as 1)
  practice  every setup it saw but did not buy, followed to the end with the same rules (counts as a half)

One wild day can fill the record with ten setups that all won or lost together, so a single day never
counts for more than three trades. The backtest is only the starting guess and counts as ten trades.
"""
import json
from collections import defaultdict

from . import broker
from . import config as C
from . import market as M
from . import strategies as S

START_WEIGHT, DAY_CAP = 10, 3


def load(name, default):
    p = C.DATA / name
    return json.loads(p.read_text(encoding="utf8")) if p.exists() else default


def record(day, plan, kind, **more):
    """Remember a setup so it can be marked right or wrong later."""
    keep = ("symbol", "name", "sector", "strategy", "confidence", "mood", "tone")
    return {"id": f"{day}-{plan['symbol']}-{plan['strategy']}", "day": day, "kind": kind, **{k: plan[k] for k in keep}, **more}


def follow(practice, now, today):
    """Mark every open practice setup with what really happened next. Unfilled orders are dropped."""
    todo = [p for p in practice if "r" not in p]
    day = [p for p in todo if p["kind"] == "day"]
    swing = [p for p in todo if p["kind"] == "swing"]
    minute, _ = M.many(sorted({p["symbol"] for p in day}), lambda s: M.finished(M.chart(s, "5d", "1m")[0], 60, now), 6)
    daily, _ = M.many(sorted({p["symbol"] for p in swing}), lambda s: M.finished_days(M.chart(s, "1mo")[0], now), 6)
    for p in day:
        bars = minute.get(p["symbol"])
        if not bars:
            continue
        hit = broker.find_exit({"checked": p["t"] + 60, "stop": p["stop"], "target": p["target"], "exit_at": M.at(p["day"], C.DAY_TRADE_EXIT)}, bars)
        if hit:
            p.update(r=broker.in_r(p["entry"], hit[1], p["stop"]), done=today, how=hit[2])
    for p in swing:
        bars = daily.get(p["symbol"], [])
        i = next((k for k, b in enumerate(bars) if b["d"] == p["day"]), None)
        if i is None:
            continue
        if bars[i]["l"] > p["limit"]:
            p["drop"] = True
            continue
        end = broker.play_swing(bars, i, p)
        if end:
            p.update(r=broker.in_r(min(bars[i]["o"], p["limit"]), end[1], p["stop"]), done=today, how=end[2])
    return [p for p in practice if not p.get("drop")]


def evidence(trades=None, practice=None):
    trades = load("trades.json", []) if trades is None else trades
    practice = load("practice.json", []) if practice is None else practice
    real = {(t["day"], t["symbol"]) for t in trades}
    rows = [{**t, "w": 1.0, "real": True, "t": t["bought"]} for t in trades]
    rows += [{**p, "w": 0.5, "real": False} for p in practice if "r" in p and (p["day"], p["symbol"]) not in real]
    return rows


def pool(rows, value):
    """Average of value(row), with each day capped. Returns (trades counted, average, days)."""
    days = defaultdict(list)
    for r in rows:
        days[r["day"]].append(r)
    n = total = 0.0
    for part in days.values():
        w = sum(r["w"] for r in part)
        use = min(w, DAY_CAP)
        n += use
        total += use * sum(r["w"] * value(r) for r in part) / w
    return n, (total / n if n else 0.0), len(days)


def won(r):
    return float(r["r"] > 0)


def beliefs(rows):
    """What the desk now expects from each strategy."""
    past = {**load("backtest-swing.json", {}), **load("backtest-day.json", {})}
    out = {}
    for key, info in S.INFO.items():
        b = past.get(key, {"trades": 0, "win_rate": 0.45, "avg_r": 0.0, "period": "none"})
        mine = [r for r in rows if r["strategy"] == key]
        n, win, days = pool(mine, won)
        _, avg, _ = pool(mine, lambda r: max(-2, min(3, r["r"])))
        real = [r for r in mine if r["real"]]
        win, avg = (b["win_rate"] * START_WEIGHT + win * n) / (START_WEIGHT + n), (b["avg_r"] * START_WEIGHT + avg * n) / (START_WEIGHT + n)
        status = "paused" if n >= 8 and days >= 3 and avg < -0.15 else "full" if avg > 0.02 else "half"
        out[key] = {**info, "backtest": b, "win_chance": round(win, 3), "avg_r": round(avg, 3), "status": status, "own": round(n / (n + START_WEIGHT), 2),
                    "live": {"trades": len(real), "wins": sum(r["pnl"] > 0 for r in real), "pnl": round(sum(r["pnl"] for r in real), 2)},
                    "practice": {"trades": len(mine) - len(real), "wins": sum(r["r"] > 0 for r in mine if not r["real"])}}
    return out


def situation(kind, mood, tone, sector, minute=None):
    """The circumstances of a trade, in words. These are the patterns the desk studies."""
    out = {"market": "Rising market" if mood > 0 else "Falling market", "news": {1: "Good headlines", -1: "Bad headlines"}.get(tone, "No clear headlines"), "sector": sector}
    if kind == "day" and minute is not None:
        out["time"] = "Bought before 10:15 am" if minute < 615 else "Bought after 10:15 am"
    return out


def minute_of(t):
    d = M.datetime.fromtimestamp(t, M.NY)
    return d.hour * 60 + d.minute


def patterns(rows, strat):
    """Which circumstances beat or trail what each strategy normally does. Points move future confidence."""
    groups = defaultdict(list)
    for r in rows:
        for dim, name in situation(r["kind"], r["mood"], r["tone"], r["sector"], minute_of(r["t"]) if r.get("t") else None).items():
            groups[dim, name].append(r)
    out = []
    for (dim, name), part in groups.items():
        n, win, days = pool(part, won)
        _, gap, _ = pool(part, lambda r: won(r) - strat[r["strategy"]]["win_chance"])
        _, avg, _ = pool(part, lambda r: r["r"])
        points = max(-6, min(6, round(100 * gap * n / (n + 10)))) if n >= 6 and days >= 3 else 0
        out.append({"dim": dim, "name": name, "seen": len(part), "days": days, "win": round(win, 3), "avg_r": round(avg, 2), "points": points})
    return sorted(out, key=lambda p: (-abs(p["points"]), -p["seen"]))


def calibration(rows):
    """When it said 50%, did half of them win? A steady error is corrected in the next predictions."""
    bands = []
    for name, lo, hi in (("Under 45%", 0, 45), ("45 to 49%", 45, 50), ("50 to 54%", 50, 55), ("55% and over", 55, 101)):
        part = [r for r in rows if lo <= r["confidence"] < hi]
        n, win, _ = pool(part, won)
        _, said, _ = pool(part, lambda r: r["confidence"] / 100)
        bands.append({"name": name, "seen": len(part), "said": round(said, 3), "won": round(win, 3)})
    n, gap, days = pool(rows, lambda r: won(r) - r["confidence"] / 100)
    points = max(-6, min(6, round(100 * gap * n / (n + 30)))) if n >= 10 and days >= 3 else 0
    return {"bands": bands, "points": points}


def lessons(before, after, pats, cal, new):
    """The evening's conclusions, in plain words. Only says what the record supports."""
    out = []
    for k, a in after.items():
        b, change = before[k], round((a["win_chance"] - before[k]["win_chance"]) * 100)
        if b["status"] != a["status"]:
            out.append(f"{a['name']} goes from {b['status']} size to {a['status']}." if "paused" not in (a["status"], b["status"]) else
                       f"{a['name']} is paused. My own record says it loses. I keep testing it without money." if a["status"] == "paused" else f"{a['name']} is back. Its practice trades improved.")
        elif abs(change) >= 2:
            out.append(f"I now expect {a['name']} to win {round(a['win_chance'] * 100)}% of the time, {'up' if change > 0 else 'down'} from {round(b['win_chance'] * 100)}%.")
    for p in pats[:3]:
        if p["points"]:
            out.append(f"{p['name']}: {round(p['win'] * 100)}% of {p['seen']} setups won. I {'add' if p['points'] > 0 else 'take off'} {abs(p['points'])} points of confidence when I see it again.")
    if cal["points"]:
        out.append(f"I have been {'too sure of myself' if cal['points'] < 0 else 'too careful'}, so I move every new confidence score by {cal['points']:+d} points.")
    if new:
        w = sum(r["r"] > 0 for r in new)
        out.append(f"{len(new)} setup{'s' if len(new) != 1 else ''} finished today, real and practice together. {w or 'None'} made money.")
    return out or ["No setup finished today, so nothing changes. I do not invent lessons."]


def state():
    """Everything the desk believes right now."""
    rows = evidence()
    strat = beliefs(rows)
    return rows, strat, patterns(rows, strat), calibration(rows)
