"""The script for the daily video, saved as data/journal/<date>.json.

The good version is written each evening by Claude, following docs/DAILY.md. If that does not happen,
this module writes a plain one from the day's numbers, so there is a video every trading day.

  python -m paperbell.journal write 2026-12-30     write the plain version, unless one exists
  python -m paperbell.journal check 2026-12-30     check length, facts and shape
"""
import json
import re
import sys

from . import config as C
from . import strategies as S

SCENES = {"open", "market", "news", "trade", "quiet", "strategy", "lesson", "plan", "close"}
WORDS = (560, 860)          # about four and a half to six minutes at speaking pace


def money(x):
    return f"${abs(x):,.2f}"


def words(journal):
    return sum(len(b.split()) for s in journal["scenes"] for b in s["say"])


def plain(day):
    """A complete script made only from the day file."""
    pnl, n = day["pnl"], day["day"]
    idx = {i["name"]: i for i in day["market"].get("indexes", [])}
    spx = idx.get("S&P 500")
    move = lambda i: f"{'rose' if i['change'] >= 0 else 'fell'} {abs(i['change'])}%"
    buys = [t for t in day["sold"] + day["positions"] if t["day"] == day["date"]]
    old = [t for t in day["sold"] if t["day"] != day["date"]]
    result = f"{'made' if pnl >= 0 else 'lost'} {money(pnl)}"
    total = day["equity"] - C.START_CASH
    scenes = [{"type": "open", "headline": f"Day {n}: the account {result}", "say": [
        f"This is day {n} of {day['of']}. I started with one hundred thousand pretend dollars, and I trade them on real prices.",
        f"Today the account {result}. It is now worth {money(day['equity'])}. In total I am {'up' if total >= 0 else 'down'} {money(total)}.",
        "Every price and every reason is saved on GitHub, so you can check all of it."]}]
    if spx:
        nas = idx.get("Nasdaq")
        vix = idx.get("Fear index (VIX)")
        say = [f"First, the whole market. The S&P 500, which follows 500 of the biggest American companies, {move(spx)} today."]
        if nas:
            say.append(f"The Nasdaq, which holds more technology companies, {move(nas)}.")
        if vix:
            say.append(f"The fear index is at {vix['price']:.1f}. Under 20 usually means a calm market. Over 30 means people are worried.")
        say.append("I look at this first because most stocks move with the market. Even a good pick struggles on a bad day.")
        scenes.append({"type": "market", "headline": f"The S&P 500 {move(spx)}", "say": say})
    if day["news"]:
        items = sorted(day["news"], key=lambda x: not x.get("reason"))[:3]
        scenes.append({"type": "news", "headline": "Headlines I read today", "items": [{"title": x["title"], "source": x["source"], "effect": x.get("reason")} for x in items],
                       "say": ["These headlines were on my desk today."] + [f"{x['source']} reports: {x['title'].rstrip('.')}. {x.get('reason') or ''}".strip() for x in items] +
                              ["A headline alone is never a reason to buy. The price has to agree with it first."]})
    for t in (buys + old)[:3]:
        info = S.INFO[t["strategy"]]
        say = [f"I bought {t['qty']} shares of {t['name']} at {money(t['entry'])}, using the strategy I call {info['name']}." if t in buys else
               f"I also closed an older trade, {t['name']}, which I bought at {money(t['entry'])}.",
               t["why"],
               f"My confidence was {t['confidence']}%. My stop, the price where I admit I am wrong, was {money(t['stop'])}. That put about ${t['risk']:.0f} at risk."]
        if "exit" in t:
            say.append(f"I sold at {money(t['exit'])} and {'made' if t['pnl'] >= 0 else 'lost'} {money(t['pnl'])}. {t['exit_note']}")
        else:
            say.append("I still own it tonight. It can move against me while the market is closed, and that is why I keep the position small.")
        scenes.append({"type": "trade", "id": t["id"], "headline": f"{t['name']}: " + (f"{'made' if t['pnl'] >= 0 else 'lost'} {money(t['pnl'])}" if "exit" in t else "still open"), "say": say})
    if not buys and not old:
        scenes.append({"type": "quiet", "headline": "No trades today", "say": [
            f"I made no trades today. I checked {len(day['ideas'])} ideas closely, and none of them passed all my rules at a price I liked.",
            "That can feel like a wasted day. It is not. Every trade has a cost, and waiting costs nothing.",
            "New traders often lose money because they are bored. My rules do not get bored."]})
    key = list(S.INFO)[(n - 1) % len(S.INFO)]
    info, st = S.INFO[key], day["strategies"][key]
    b = st["backtest"]
    scenes.append({"type": "strategy", "key": key, "headline": f"Strategy: {info['name']}", "say": [
        f"Now one strategy explained simply. Today it is {info['name']}.", info["idea"], f"When do I buy? {info['buy']}",
        f"Where is my stop? {info['stop']} And when do I sell? {info['exit']}",
        f"I tested these rules on {b['trades']:,} past trades. {round(b['win_rate'] * 100)}% of them made money, and the average result was {b['avg_r']:+.2f} times the amount risked. "
        + ("That is a small edge, not a magic trick." if b["avg_r"] > 0.02 else "That is not a real edge, so I trade it at half size."),
        f"My tip: {info['tip']}"]})
    learned = [e["text"] for e in day["events"] if e["kind"] == "learn"]
    scenes.append({"type": "lesson", "headline": "What I learned today", "points": ["One day proves nothing", "Small losses keep you in the game", "Write the reason down first"], "say":
        (learned[:4] or ["Today's results were not big enough to change how much I trust any strategy. One day proves almost nothing, and I need many trades before I change my mind."]) +
        ["The habit I want you to copy is simple. Before you buy, write down why, and write down the price where you would admit you are wrong.",
         "If you cannot finish those two sentences, you do not have a trade yet."]})
    scenes.append({"type": "close", "headline": "See you after the next bell", "say": [
        "That is today. The live account, every trade and all the code are free to look at. The links are in the description.",
        "This is pretend money and a learning project. It is not advice to buy or sell anything. See you after the next closing bell."]})
    title = f"Day {n}: I {'made' if pnl >= 0 else 'lost'} {money(pnl)} paper trading | $100,000 experiment"
    return {"date": day["date"], "title": title, "author": "automatic", "scenes": scenes}


def check(journal, day):
    """Problems that would make the video wrong or too long. Empty means it is ready."""
    bad = []
    n = words(journal)
    if not WORDS[0] <= n <= WORDS[1]:
        bad.append(f"{n} spoken words; it should be {WORDS[0]} to {WORDS[1]}.")
    if len(journal["title"]) > 100:
        bad.append("The title is over YouTube's 100 characters.")
    ids = {t["id"] for t in day["sold"] + day["positions"]}
    for s in journal["scenes"]:
        if s["type"] not in SCENES:
            bad.append(f"Unknown scene type {s['type']}.")
        if s["type"] == "trade" and s.get("id") not in ids:
            bad.append(f"Trade {s.get('id')} is not in the day file.")
        if s["type"] == "strategy" and s.get("key") not in S.INFO:
            bad.append(f"Unknown strategy {s.get('key')}.")
        if not s.get("say") or not s.get("headline"):
            bad.append(f"The {s['type']} scene needs a headline and something to say.")
    if [s["type"] for s in journal["scenes"]][:1] != ["open"] or journal["scenes"][-1]["type"] != "close":
        bad.append("It must begin with open and end with close.")
    text = " ".join(b for s in journal["scenes"] for b in s["say"])
    if not re.search(r"not (financial )?advice", text):
        bad.append("Say that this is not advice.")
    if f"{day['equity']:,.2f}" not in text and f"{round(day['equity']):,}" not in text:
        bad.append(f"Say the true account value, ${day['equity']:,.2f}.")
    return bad


def main():
    what, date = sys.argv[1:3]
    day = json.loads((C.DATA / f"days/{date}.json").read_text(encoding="utf8"))
    path = C.DATA / f"journal/{date}.json"
    if what == "write" and not path.exists():
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(plain(day), indent=1, ensure_ascii=False), encoding="utf8", newline="\n")
    journal = json.loads(path.read_text(encoding="utf8"))
    bad = check(journal, day)
    print(f"{words(journal)} words by {journal.get('author')}.", *(bad or ["Ready."]), sep="\n")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
