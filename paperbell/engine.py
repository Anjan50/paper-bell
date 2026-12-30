"""The desk. One call to tick() looks at the clock and does whatever is due.

  08:00  prep    read the index's daily candles, pick swing ideas, read the news
  09:20  orders  place the day's limit orders
  09:30  trade   fill orders, run stops and targets, look for day trades until 11:30
  16:05  close   update the score, change what the desk believes, write the day file

Run it with: python -m paperbell.engine [tick|prep]
"""
import json
import sys
from datetime import date, datetime

from . import broker, learning, news
from . import config as C
from . import market as M
from . import strategies as S

INDEXES = {"^GSPC": "S&P 500", "^IXIC": "Nasdaq", "^DJI": "Dow", "^VIX": "Fear index (VIX)"}


def load(name, default):
    p = C.DATA / name
    return json.loads(p.read_text(encoding="utf8")) if p.exists() else default


def save(name, value):
    p = C.DATA / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf8", newline="\n")


def row(b):
    return [b["t"]] + [round(b[k], 2) for k in "ohlc"] + [b["v"]]


def save_rows(name, rows):
    """Candles as [time, open, high, low, close, volume], one per line, so each commit only adds the new lines."""
    p = C.DATA / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("[" + ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows) + "]", encoding="utf8", newline="\n")


def day_number(day):
    days = M.trading_days(C.FIRST_DAY, C.LAST_DAY)
    return sum(d <= day for d in days), len(days)


def confidence(strat, mood, tone, adjust, learned=()):
    """My estimate of the chance that a trade makes money, with every ingredient listed."""
    parts = [["How often this setup has worked", round(strat["win_chance"] * 100)]]
    if mood:
        parts.append(["The whole market is " + ("rising" if mood > 0 else "falling"), 3 * mood])
    if tone:
        parts.append(["Recent headlines sound " + ("good" if tone > 0 else "bad"), 3 * tone])
    parts += [list(p) for p in learned]
    if adjust:
        parts.append(["My own reading of the news", max(-10, min(10, adjust))])
    return max(20, min(75, sum(p[1] for p in parts))), parts


class Desk:
    def __init__(self, now=None):
        self.now = int(now or M.now_ny().timestamp())
        self.today = datetime.fromtimestamp(self.now, M.NY).date().isoformat()
        self.s = load("state.json", {
            "cash": C.START_CASH, "positions": [], "orders": [], "ideas": [], "news": [], "market": {},
            "equity": C.START_CASH, "day_start": C.START_CASH, "day": None, "new_today": 0, "curve": [],
        })
        self.trades = load("trades.json", [])
        self.events = load("events.json", [])
        self.notes = []
        self.practice = load("practice.json", [])
        _, self.strat, self.patterns, self.cal = learning.state()

    # ---- small helpers
    def say(self, kind, text, symbol=None, t=None):
        self.events.append({"t": int(t or self.now), "kind": kind, "symbol": symbol, "text": text})
        self.notes.append(text)

    def clock(self, hhmm):
        return M.at(self.today, hhmm)

    def calls(self):
        return load(f"calls/{self.today}.json", {})

    def free_cash(self):
        return self.s["cash"] - sum(o["qty"] * o["limit"] * (1 + C.SLIPPAGE) for o in self.s["orders"])

    def blocked(self):
        """The reason no new trade is allowed right now, or None."""
        if self.today > C.LAST_DAY:
            return "The experiment has ended."
        if self.today < C.FIRST_DAY:
            return "The experiment starts on " + C.FIRST_DAY + "."
        if self.s["equity"] <= self.s["day_start"] * (1 - C.DAILY_LOSS_STOP):
            return "The account is down 2% today, so I stop buying until tomorrow."
        if len(self.s["positions"]) + len(self.s["orders"]) >= C.MAX_OPEN:
            return "I already have four stocks open or on order."
        if self.s["new_today"] >= C.MAX_NEW_PER_DAY:
            return "I already used my three new trades for today."
        return None

    def learned(self, key, tone, sector):
        """What my own past days say about a trade like this one, at most 10 points in total."""
        now = learning.situation(S.INFO[key]["kind"], self.s["market"].get("mood", 0), tone, sector, learning.minute_of(self.now))
        found = [("My own record: " + p["name"].lower(), p["points"]) for p in self.patterns if p["points"] and now.get(p["dim"]) == p["name"]]
        if self.cal["points"]:
            found.append(("Correcting my past " + ("overconfidence" if self.cal["points"] < 0 else "caution"), self.cal["points"]))
        total = sum(v for _, v in found)
        if abs(total) > 10:
            found.append(("Limit on how much I change at once", (10 if total > 0 else -10) - total))
        return found

    def plan(self, key, symbol, entry, stop, tone, facts):
        """Turn a setup into a sized trade, or say why not."""
        st, call = self.strat[key], self.calls().get("stocks", {}).get(symbol, {})
        mood, who = self.s["market"].get("mood", 0), self.members()[symbol]
        conf, parts = confidence(st, mood, tone, call.get("adjust", 0), self.learned(key, tone, who["sector"]))
        risk = C.RISK_FULL if st["status"] == "full" else C.RISK_HALF
        qty = broker.size(self.s["equity"], self.free_cash(), entry, stop, risk)
        no = ("This strategy is paused after poor results." if st["status"] == "paused" else
              "My note this morning said to skip it: " + call.get("reason", "") if call.get("skip") else
              f"My confidence is only {conf}%. I need at least {C.MIN_CONFIDENCE}%." if conf < C.MIN_CONFIDENCE else
              "One share costs more than I allow for this trade." if qty < 1 else None)
        why = S.why(key, facts)
        if call.get("reason") and not call.get("skip"):
            why += " " + call["reason"]
        return {"strategy": key, "symbol": symbol, "name": who["name"], "sector": who["sector"], "mood": mood, "tone": tone,
                "qty": qty, "confidence": conf, "parts": parts, "why": why, "facts": facts, "no": no}

    def members(self):
        if not hasattr(self, "_members"):
            self._members = M.sp500()
        return self._members

    # ---- 08:00
    def prep(self):
        good, bad = M.many(list(self.members()), lambda s: M.finished_days(M.chart(s)[0], self.now), 8)
        if len(good) < 400:
            raise RuntimeError(f"Only {len(good)} of {len(self.members())} price histories arrived, so I will not pick stocks. First error: {next(iter(bad.values()))}")
        self.read_market()
        ideas = []
        for key, fn in S.SWING.items():
            found = [(sym, fn(b)) for sym, b in good.items()]
            top = sorted(((s, p) for s, p in found if p), key=lambda x: -x[1]["score"])[:8]
            for sym, p in top:
                last = good[sym][-1]
                ideas.append({**p, "strategy": key, "symbol": sym, "last": last["c"], "last_day": last["d"], "chart": [round(b["c"], 2) for b in good[sym][-30:]]})
        since = self.now - 3 * 86400
        heads, _ = M.many([i["symbol"] for i in ideas], lambda s: news.stock(s, since), 6)
        for i in ideas:
            i["news"] = heads.get(i["symbol"], [])
            t = sum(n["tone"] for n in i["news"])
            i["tone"] = (t > 0) - (t < 0)
            i.update({k: v for k, v in self.plan(i["strategy"], i["symbol"], i["limit"], i["stop"], i["tone"], i["facts"]).items()})
        ideas.sort(key=lambda i: (i["no"] is not None, -i["confidence"], -i["score"]))
        self.s["ideas"], self.s["scanned"] = ideas, len(good)
        # rule-based exits for swing trades are decided on finished days and done at the next open
        for p in self.s["positions"]:
            bars = good.get(p["symbol"])
            if not bars or p["kind"] != "swing" or p.get("exit_at"):
                continue
            c = [b["c"] for b in bars]
            held = sum(d["d"] >= p["day"] for d in bars)
            note = ("It closed above its 5-day average, so the bounce happened." if p.get("exit_ma") and held >= 1 and c[-1] > S.mean(c[-p["exit_ma"]:]) else
                    f"It had its {p['max_days']} days and did not reach the target." if held >= p["max_days"] else None)
            if note:
                p["exit_at"], p["exit_note"] = self.clock("09:30"), note
                self.say("plan", f"I will sell {p['symbol']} at the open. {note}", p["symbol"])
        self.daily = good
        for old in (C.DATA / "candles").glob("*.json"):
            old.unlink()            # rebuilt below for today's list; candles of finished trades live in candles/trades
        index, _ = M.many(["^GSPC", "^IXIC", "^DJI"], lambda s: M.finished_days(M.chart(s)[0], self.now), 3)
        self.daily = {**good, **index}
        self.s["prep_day"] = self.today
        self.say("plan", f"Checked {len(good)} stocks and found {len(ideas)} ideas worth a closer look.")

    def read_market(self):
        idx, _ = M.many(list(INDEXES), lambda s: (M.chart(s, "6mo")[0], M.chart(s, "1d", "5m")), 4)
        rows = []
        for sym, name in INDEXES.items():
            if sym not in idx:
                continue
            daily, (intra, meta) = idx[sym]
            prev = meta.get("previousClose") or meta["chartPreviousClose"]
            price = meta["regularMarketPrice"]
            rows.append({"symbol": sym, "name": name, "price": price, "change": round((price / prev - 1) * 100, 2), "prev": prev,
                         "points": [[b["t"], round(b["c"], 2)] for b in intra]})
            if sym == "^GSPC":
                self.s["market"]["mood"] = 1 if price > S.mean([b["c"] for b in daily[-50:]]) else -1
        self.s["market"]["indexes"] = rows
        try:
            self.s["news"] = news.market(self.now - 30 * 3600)
        except Exception as e:
            self.s["health"] = f"News did not load: {e}"

    # ---- 09:20
    def place_orders(self):
        self.s["orders_day"] = self.today
        if self.today == C.LAST_DAY:
            return
        used = {x["symbol"] for x in self.s["positions"]}
        sectors = [x["sector"] for x in self.s["positions"]]
        for i in self.s["ideas"]:
            i.update(self.plan(i["strategy"], i["symbol"], i["limit"], i["stop"], i["tone"], i["facts"]))
            stop_reason = "I already placed my two orders for today." if len(self.s["orders"]) >= 2 else self.blocked()     # leave room for day trades
            if stop_reason and not i["no"]:
                i["no"] = stop_reason
            elif i["symbol"] in used:
                i["no"] = "I already own it."
            elif i["sector"] in sectors and not i["no"]:
                i["no"] = f"I already have a stock from the same group, {i['sector']}. If one falls the other often does too."
            if i["no"]:         # not bought, but followed on paper so the desk learns whether skipping was right
                if not any(p["symbol"] == i["symbol"] and ("r" not in p or p["day"] == self.today) for p in self.practice) and i["symbol"] not in used:
                    self.practice.append(learning.record(self.today, i, "swing", **{k: i[k] for k in ("limit", "stop", "target", "max_days", "exit_ma")}))
                continue
            o = {k: i[k] for k in ("symbol", "name", "sector", "strategy", "qty", "limit", "stop", "target", "max_days", "exit_ma", "confidence", "parts", "why", "facts", "news", "mood", "tone")}
            o.update(placed=max(self.now, self.clock("09:30")), expires=M.session(self.today)[1], day=self.today)
            self.s["orders"].append(o)
            sectors.append(i["sector"])
            used.add(i["symbol"])
            i["no"], i["ordered"] = None, True
            self.say("order", f"Order: buy {o['qty']} {o['symbol']} if it trades at ${o['limit']:.2f} or less today.", o["symbol"])

    # ---- 09:30 to 16:00
    def bars(self, symbol):
        b, meta = M.chart(symbol, "5d", "1m")
        return M.finished(b, 60, self.now), meta

    def open_position(self, plan, t, price, stop, target, kind, extra):
        paid = price * (1 + C.SLIPPAGE)
        self.s["cash"] -= paid * plan["qty"]
        self.s["new_today"] += 1
        p = {**{k: plan[k] for k in ("symbol", "name", "sector", "strategy", "qty", "confidence", "parts", "why", "facts", "mood", "tone")},
             "id": f"{self.today}-{plan['symbol']}", "news": plan.get("news", []), "kind": kind, "day": self.today, "bought": t, "entry": round(paid, 4),
             "stop": round(stop, 2), "target": round(target, 2) if target else None, "risk": round((paid - stop) * plan["qty"], 2),
             "last": price, "checked": t + 60, "path": [], **extra}
        if self.today == C.LAST_DAY or kind == "day":
            p["exit_at"] = self.clock(C.DAY_TRADE_EXIT)
        self.s["positions"].append(p)
        self.say("buy", f"Bought {p['qty']} {p['symbol']} at ${paid:.2f}. If I am wrong I get out at ${p['stop']:.2f} and lose about ${p['risk']:.0f}.", p["symbol"], t)

    def settle(self):
        if self.today == C.LAST_DAY:
            for p in self.s["positions"]:
                p["exit_at"] = min(p.get("exit_at") or 9e12, self.clock(C.DAY_TRADE_EXIT))
        need = {x["symbol"] for x in self.s["positions"] + self.s["orders"]}
        if not need:
            return
        data, bad = M.many(sorted(need), self.bars, 6)
        if bad:
            self.s["health"] = "No fresh price for " + ", ".join(bad) + ". I will check its stop again on the next run."
        for o in list(self.s["orders"]):
            if o["symbol"] not in data:
                continue
            bars = data[o["symbol"]][0]
            hit = broker.fill_limit_buy(o, bars)
            if hit:
                self.s["orders"].remove(o)
                self.open_position(o, hit[0], hit[1], o["stop"], o["target"], "swing", {"max_days": o["max_days"], "exit_ma": o["exit_ma"]})
            elif self.now >= o["expires"]:
                self.s["orders"].remove(o)
                self.say("cancel", f"The {o['symbol']} order ran out. The price never came down to ${o['limit']:.2f}, and I do not chase.", o["symbol"])
        for p in list(self.s["positions"]):
            if p["symbol"] not in data:
                continue
            bars = data[p["symbol"]][0]
            fresh = [b for b in bars if b["t"] >= p["checked"]]
            if fresh and abs(fresh[0]["o"] / p["last"] - 1) > 0.4:
                self.s["health"] = f"{p['symbol']} moved more than 40% between checks. That looks like a stock split or bad data, so I left it alone."
                continue
            hit = broker.find_exit(p, bars)
            step = 300 if p["kind"] == "day" else 1800
            start = p["path"][-1][0] if p["path"] else M.at(p["day"], "09:30") - 1
            end = hit[0] if hit else 9e12
            p["path"] += [[b["t"], round(b["c"], 2)] for b in bars if start < b["t"] <= end and b["t"] % step == 0]
            if hit:
                self.close_position(p, *hit)
            elif bars:
                p["last"], p["checked"] = bars[-1]["c"], max(p["checked"], bars[-1]["t"] + 60)

    def close_position(self, p, t, price, reason):
        self.s["positions"].remove(p)
        self.s["cash"] += price * p["qty"]
        pnl = (price - p["entry"]) * p["qty"]
        r = pnl / p["risk"] if p["risk"] else 0
        note = {"stop": f"It fell to my stop at ${p['stop']:.2f}. The stop did its job and kept the loss small.",
                "target": f"It reached my target of ${p['target'] or 0:.2f}, so I took the money.",
                "time": p.get("exit_note") or ("Day trades never stay overnight, so I sold just before the close." if p["kind"] == "day" else "The experiment ends today, so everything is sold.")}[reason]
        done = {k: v for k, v in p.items() if k not in ("checked", "last", "exit_at", "exit_note")}
        done.update(sold=t, exit=round(price, 4), pnl=round(pnl, 2), r=round(r, 2), exit_reason=reason, exit_note=note, sold_day=self.today)
        done["path"].append([t, round(price, 2)])
        self.trades.append(done)
        self.save_trade_candles(done)
        self.say("sell", f"Sold {p['qty']} {p['symbol']} at ${price:.2f}: {'made' if pnl >= 0 else 'lost'} ${abs(pnl):.2f}. {note}", p["symbol"], t)

    def scan_day_trades(self):
        if not (self.clock("09:45") <= self.now <= self.clock(C.ORB_LAST_ENTRY) + 600):
            return
        gap_time = self.clock(C.GAP_WINDOW[0]) <= self.now <= self.clock(C.GAP_WINDOW[1])
        look, missed = M.spark(list(self.members()))
        if missed:
            self.s["health"] = f"{len(missed)} stocks were missing from this scan."
        own, picks = {x["symbol"] for x in self.s["positions"] + self.s["orders"]}, []
        own |= {t["symbol"] for t in self.trades if t["day"] == self.today}     # one try per stock per day
        for sym, x in look.items():
            pts = [p for p in x["points"] if p[0] >= self.clock("09:30") and p[0] + 300 <= self.now]
            prev = x["meta"].get("previousClose") or x["meta"].get("chartPreviousClose")
            if sym in own or len(pts) < 4 or not prev:
                continue
            jump, last = pts[0][1] / prev - 1, pts[-1][1]
            if last > max(c for _, c in pts[:3]) and abs(jump) < 0.025:
                picks.append((last / pts[2][1] - 1, sym, "orb", prev))
            elif gap_time and 0.015 <= jump <= 0.11 and last > prev * 1.015:
                picks.append((jump + 1, sym, "gap", prev))
        picks = sorted(picks, reverse=True)[:24]
        charts, _ = M.many([p[1] for p in picks], lambda s: M.chart(s, "1mo", "5m"), 6)
        setups, open_t = [], self.clock("09:30")
        for _, sym, key, prev in picks:
            if sym not in charts:
                continue
            bars, meta = charts[sym]
            today = [b for b in M.finished(bars, 300, self.now) if b["t"] >= open_t]
            price, plan = meta["regularMarketPrice"], None
            if key == "gap":
                plan = S.gap(today, prev)
            else:
                days = {}
                for b in bars:
                    if b["t"] < open_t:
                        days.setdefault(datetime.fromtimestamp(b["t"], M.NY).date(), []).append(b)
                usual = S.mean([sum(b["v"] for b in d[:3]) for _, d in sorted(days.items())[-10:]] or [0])
                for i in range(max(4, len(today) - 4), len(today) + 1):     # a breakout from the last 20 minutes still counts
                    plan = S.orb(today[:i], prev, usual, self.clock(C.ORB_LAST_ENTRY)) or plan
            if plan and plan["stop"] < price <= plan["entry"] + 0.25 * (plan["entry"] - plan["stop"]):
                reward = (plan["target"] - plan["entry"]) / (plan["entry"] - plan["stop"])
                setups.append({**plan, "key": key, "symbol": sym, "price": price, "reward": reward})
        for x in sorted(setups, key=lambda x: -x["score"]):
            try:
                heads = news.stock(x["symbol"], self.now - 86400)
            except Exception:
                heads = []
            t = sum(n["tone"] for n in heads)
            p = self.plan(x["key"], x["symbol"], x["price"], x["stop"], (t > 0) - (t < 0), x["facts"])
            p["news"] = heads
            if not any(k["day"] == self.today and k["symbol"] == x["symbol"] for k in self.practice):
                self.practice.append(learning.record(self.today, p, "day", t=self.now, entry=x["price"], stop=x["stop"], target=x["price"] + x["reward"] * (x["price"] - x["stop"])))
            p["no"] = p["no"] or self.blocked()
            if p["no"]:
                seen = self.s.setdefault("skipped", [])
                if x["symbol"] not in [k["symbol"] for k in seen]:
                    seen.append({k: p[k] for k in ("symbol", "name", "strategy", "confidence", "parts", "why", "no")} | {"stop": round(x["stop"], 2), "target": round(x["price"] + x["reward"] * (x["price"] - x["stop"]), 2), "limit": x["price"], "news": heads})
                continue
            self.open_position(p, self.now, x["price"], x["stop"], x["price"] + x["reward"] * (x["price"] - x["stop"]), "day", {})

    def mark(self):
        self.s["equity"] = round(self.s["cash"] + sum(p["last"] * p["qty"] for p in self.s["positions"]), 2)
        self.s["curve"].append([self.now, self.s["equity"]])

    # ---- 16:05
    def close_day(self):
        eq = load("equity.json", [])
        sp = next((i for i in self.s["market"].get("indexes", []) if i["symbol"] == "^GSPC"), None)
        if not eq:
            eq.append({"date": "start", "equity": C.START_CASH, "sp": sp["prev"] if sp else None})
        eq.append({"date": self.today, "equity": self.s["equity"], "sp": sp["price"] if sp else None})
        save("equity.json", eq)
        for t in self.trades:
            if t["sold_day"] == self.today:
                self.save_trade_candles(t)      # again, so the chart also shows what happened after I sold
        self.relearn()
        n, total = day_number(self.today)
        sold = [t for t in self.trades if t["sold_day"] == self.today]
        pnl = round(self.s["equity"] - self.s["day_start"], 2)
        self.say("close", f"Day {n} of {total}: {'up' if pnl >= 0 else 'down'} ${abs(pnl):.2f}. The account is worth ${self.s['equity']:,.2f}.")
        save(f"days/{self.today}.json", {
            "date": self.today, "day": n, "of": total, "equity": self.s["equity"], "pnl": pnl, "market": self.s["market"], "news": self.s["news"],
            "sold": sold, "positions": self.s["positions"], "ideas": self.s["ideas"], "skipped": self.s.get("skipped", []), "curve": self.s["curve"],
            "events": [e for e in self.events if e["t"] >= self.clock("00:00")], "strategies": self.strat, "equity_history": eq})
        self.s["close_day"] = self.today

    def relearn(self):
        """Mark every setup of the last days, then rebuild every belief from the desk's own record."""
        before = self.strat
        self.practice = learning.follow(self.practice, self.now, self.today)
        save("practice.json", self.practice)
        save("trades.json", self.trades)
        rows, self.strat, self.patterns, self.cal = learning.state()
        new = [r for r in rows if (r.get("sold_day") or r.get("done")) == self.today]
        found = learning.lessons(before, self.strat, self.patterns, self.cal, new)
        for text in found:
            self.say("learn", text)
        log = [d for d in load("learning.json", {"days": []})["days"] if d["date"] != self.today]
        log.append({"date": self.today, "lessons": found, "finished": len(new), "following": sum("r" not in p for p in self.practice),
                    "beliefs": {k: {f: v[f] for f in ("win_chance", "avg_r", "status", "own")} for k, v in self.strat.items()}})
        save("learning.json", {"days": log, "patterns": self.patterns, "calibration": self.cal})

    def five_minutes(self, symbol, days):
        """Finished 5-minute candles of the last few sessions. Yahoo adds an empty one at the closing bell; it is dropped."""
        bars = [b for b in M.finished(M.chart(symbol, "5d", "5m")[0], 300, self.now) if (datetime.fromtimestamp(b["t"], M.NY)).hour < 16]
        dates = sorted({datetime.fromtimestamp(b["t"], M.NY).date() for b in bars})[-days:]
        return [row(b) for b in bars if datetime.fromtimestamp(b["t"], M.NY).date() in dates]

    def save_trade_candles(self, trade):
        try:
            save_rows(f"candles/trades/{trade['id']}.json", self.five_minutes(trade["symbol"], 5))
            save_rows(f"candles/trades/{trade['id']}.day.json", [row(b) for b in M.finished_days(M.chart(trade["symbol"])[0], self.now)[-120:]])
        except Exception as e:      # a missing picture must never stop a sale from being recorded
            self.s["health"] = f"The chart of {trade['symbol']} did not save: {e}"

    def save_candles(self, symbols):
        """Candles for the charts in the app."""
        own = {p["symbol"] for p in self.s["positions"]}
        got, _ = M.many(symbols, lambda s: self.five_minutes(s, 5 if s in own else 2), 6)
        for s, rows in got.items():
            save_rows(f"candles/{s.strip('^')}.json", rows)
        for s, bars in getattr(self, "daily", {}).items():
            if s in symbols:
                save_rows(f"candles/{s.strip('^')}.day.json", [row(b) for b in bars[-252:]])

    def on_screen(self):
        s = self.s
        return list(dict.fromkeys(["^GSPC", "^IXIC", "^DJI"] + [x["symbol"] for x in s["positions"] + s["orders"] + s["ideas"][:14] + s.get("skipped", [])[:8]]))

    def tick(self):
        if not M.is_trading_day(self.today) or not (C.FIRST_DAY <= self.today <= C.LAST_DAY) or self.now < self.clock("08:00"):
            return False
        opens, closes = M.session(self.today)
        if self.s["day"] != self.today:
            self.s.update(day=self.today, new_today=0, curve=[], skipped=[], day_start=self.s["equity"], market={}, orders=[])
        if self.s.get("close_day") == self.today:
            return False
        self.s["health"] = None
        if self.s.get("prep_day") != self.today:
            self.prep()
        if self.now >= opens - 600 and self.s.get("orders_day") != self.today and self.now < closes:
            self.place_orders()
        if self.now >= opens:
            self.settle()
            self.mark()
            if self.now < closes:
                self.scan_day_trades()
            self.read_market()
            self.mark()
        if self.now >= closes + 300:
            self.close_day()
        return True

    def store(self):
        n, total = day_number(self.today)
        self.s.update(updated=self.now, day_number=n, days_total=total, first_day=C.FIRST_DAY, last_day=C.LAST_DAY, start_cash=C.START_CASH,
                      blocked=self.blocked(), next_day=M.next_trading_day(date.fromisoformat(self.today)).isoformat())
        save("state.json", self.s)
        save("trades.json", self.trades)
        save("events.json", self.events)
        save("practice.json", self.practice)
        save("strategies.json", self.strat)
        self.save_candles(self.on_screen())


def main():
    desk, what = Desk(), sys.argv[1] if len(sys.argv) > 1 else "tick"
    if what == "prep":
        desk.prep()
        did = True
    else:
        did = desk.tick()
    if did:
        desk.store()
    line = desk.notes[-1] if desk.notes else f"Checked prices. Account ${desk.s['equity']:,.2f}"
    print(line if did else "NOTHING")


if __name__ == "__main__":
    main()
