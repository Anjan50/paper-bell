"""A pretend broker. It fills orders against real one-minute prices and never against prices from before the order."""
from . import config as C


def size(equity, cash, entry, stop, risk_pct):
    """Whole shares, limited by the risk budget, the position cap and the cash that is left."""
    if entry <= 0 or stop >= entry:
        return 0
    return max(0, int(min(equity * risk_pct / (entry - stop), equity * C.MAX_POSITION / entry, cash / (entry * (1 + C.SLIPPAGE)))))


def fill_limit_buy(order, bars):
    """First bar at or after the order time that trades at or below the limit. Opening below it fills at the better open."""
    for b in bars:
        if order["placed"] <= b["t"] < order["expires"] and b["l"] <= order["limit"]:
            return b["t"], min(b["o"], order["limit"])
    return None


def find_exit(pos, bars):
    """Walk the bars after the last check. Returns (time, price, reason) or None.

    If one bar touches both the stop and the target, the stop counts: we cannot know which came first,
    so the desk takes the worse answer. A stop that is jumped over fills at the open, not at the stop.
    """
    for b in bars:
        if b["t"] < pos["checked"]:
            continue
        if pos.get("exit_at") and b["t"] >= pos["exit_at"]:
            return b["t"], b["o"] * (1 - C.SLIPPAGE), "time"
        if b["l"] <= pos["stop"]:
            return b["t"], min(b["o"], pos["stop"]) * (1 - C.SLIPPAGE), "stop"
        if pos.get("target") and b["h"] >= pos["target"]:
            return b["t"], max(b["o"], pos["target"]), "target"
    return None
