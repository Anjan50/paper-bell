"""Prices, the S&P 500 list and the New York trading calendar. Free public data, no key."""
import csv
import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
UA = {"User-Agent": "Mozilla/5.0 (compatible; paper-bell)"}
HOLIDAYS = {
    "2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31",
    "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
}
EARLY_CLOSE = {"2026-12-24", "2027-11-26"}


def now_ny():
    return datetime.now(NY)


def is_trading_day(d):
    d = d if isinstance(d, date) else date.fromisoformat(d)
    return d.weekday() < 5 and d.isoformat() not in HOLIDAYS


def next_trading_day(d):
    d = (d if isinstance(d, date) else date.fromisoformat(d)) + timedelta(days=1)
    while not is_trading_day(d):
        d += timedelta(days=1)
    return d


def at(day, hhmm):
    """Epoch seconds for a New York clock time on a given day."""
    h, m = map(int, hhmm.split(":"))
    d = day if isinstance(day, date) else date.fromisoformat(day)
    return int(datetime(d.year, d.month, d.day, h, m, tzinfo=NY).timestamp())


def session(day):
    iso = day if isinstance(day, str) else day.isoformat()
    return at(day, "09:30"), at(day, "13:00" if iso in EARLY_CLOSE else "16:00")


def trading_days(first, last):
    d, out = date.fromisoformat(first), []
    while d.isoformat() <= last:
        if is_trading_day(d):
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def get(url, tries=4, timeout=20):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (400, 404) or n == tries - 1:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if n == tries - 1:
                raise
        url = url.replace("//query1.", "//queryX.").replace("//query2.", "//query1.").replace("//queryX.", "//query2.")
        time.sleep(1.5 * (n + 1))


def chart(symbol, span="1y", interval="1d"):
    """Bars as dicts: t (epoch start), o, h, l, c, v. Returns (bars, meta)."""
    q = urllib.parse.urlencode({"range": span, "interval": interval, "includePrePost": "false"})
    raw = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?{q}"))
    res = raw["chart"]["result"][0]
    k = res["indicators"]["quote"][0]
    bars = []
    for i, t in enumerate(res.get("timestamp") or []):
        o, h, l, c, v = (k[f][i] for f in ("open", "high", "low", "close", "volume"))
        if None not in (o, h, l, c):
            bars.append({"t": t, "o": o, "h": h, "l": l, "c": c, "v": v or 0})
    return bars, res["meta"]


def many(symbols, fn, workers=6):
    """Run fn(symbol) for many symbols. Failures come back separately, never silently."""
    good, bad = {}, {}

    def one(s):
        try:
            return s, fn(s), None
        except Exception as e:  # one bad symbol must not stop the scan
            return s, None, f"{type(e).__name__}: {e}"

    with ThreadPoolExecutor(workers) as pool:
        for s, value, err in pool.map(one, symbols):
            if err:
                bad[s] = err
            else:
                good[s] = value
    return good, bad


def spark(symbols, span="1d", interval="5m"):
    """Close prices for up to 20 symbols per request: a cheap look at the whole index."""
    groups = [symbols[i:i + 20] for i in range(0, len(symbols), 20)]

    def one(i):
        q = urllib.parse.urlencode({"symbols": ",".join(groups[i]), "range": span, "interval": interval})
        raw = json.loads(get(f"https://query1.finance.yahoo.com/v7/finance/spark?{q}"))
        out = {}
        for r in raw["spark"]["result"]:
            x = r["response"][0]
            closes = x["indicators"]["quote"][0].get("close") or []
            pts = [(t, c) for t, c in zip(x.get("timestamp") or [], closes) if c is not None]
            out[r["symbol"]] = {"points": pts, "meta": x["meta"]}
        return out

    good, bad = many(range(len(groups)), one, 4)
    merged = {}
    for part in good.values():
        merged.update(part)
    return merged, [s for i in bad for s in groups[i]]


def sp500():
    """Current members, from the open datasets/s-and-p-500-companies list."""
    raw = get("https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv").decode()
    return {r["Symbol"].replace(".", "-"): {"name": r["Security"], "sector": r["GICS Sector"]}
            for r in csv.DictReader(io.StringIO(raw))}


def finished(bars, seconds, now):
    """Drop the bar that is still forming, so no decision uses a half-made candle."""
    return [b for b in bars if b["t"] + seconds <= now]


def finished_days(bars, now):
    """Daily bars whose session is over."""
    out = []
    for b in bars:
        d = datetime.fromtimestamp(b["t"], NY).date()
        if session(d)[1] <= now:
            out.append({**b, "d": d.isoformat()})
    return out
