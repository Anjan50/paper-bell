"""Headlines, kept as title + source + link. The desk never copies articles."""
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urlparse

from . import market as M

GOOD = "beat beats tops raises raised upgrade upgraded surge surges jumps soars record wins approval approved buyback growth strong rally rallies outperform".split()
BAD = "miss misses cuts cut downgrade downgraded falls drops plunges sinks slump lawsuit probe recall warning warns weak layoffs fraud investigation delay delays underperform".split()
FEEDS = {
    "CNBC": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "CNBC Markets": "https://www.cnbc.com/id/15839069/device/rss/rss.html",
    "Federal Reserve": "https://www.federalreserve.gov/feeds/press_all.xml",
}


def tone(title):
    """A word count, nothing smarter, and labelled that way in the app."""
    words = re.findall(r"[a-z]+", title.lower())
    n = sum(w in GOOD for w in words) - sum(w in BAD for w in words)
    return (n > 0) - (n < 0)


TOPICS = [
    (r"\b(fed|fomc|interest rates?|rate (cut|hike)s?|powell)\b", "Interest rates change what every loan costs. Higher rates usually hurt fast-growing and property companies. Lower rates usually help them."),
    (r"\b(inflation|cpi|pce|prices rise)\b", "High inflation can keep interest rates high, and that weighs on most stocks. Falling inflation does the opposite."),
    (r"\b(jobs report|payrolls|unemployment|jobless|layoffs)\b", "Jobs show how healthy the economy is. A weak report can hurt shops and travel, but it can also bring rate cuts closer."),
    (r"\b(tariffs?|trade war|sanctions?|export (ban|controls?))\b", "Tariffs and trade limits raise costs for companies that buy or sell abroad, such as carmakers, chip makers and retailers."),
    (r"\b(oil|crude|opec|gas prices)\b", "Expensive oil helps energy companies and hurts airlines, cruise lines and delivery firms. Cheap oil does the reverse."),
    (r"\b(ai|chips?|semiconductors?|nvidia|micron|data cent(er|re)s?)\b", "Chip and AI companies are a big part of the S&P 500, so news about them can move the whole index."),
    (r"\b(earnings|profit|revenue|guidance|forecasts?)\b", "Profits drive prices over time. What a company expects next often matters more than the quarter it just finished."),
    (r"\b(war|strikes?|missiles?|invasion|attack(s|ed)?)\b", "Conflict makes investors nervous. Defence and energy stocks often rise first, while travel stocks often fall."),
    (r"\b(china|chinese|taiwan)\b", "Many large American companies sell or build things in China, so trouble there can reach their profits."),
    (r"\b(banks?|lending|credit)\b", "Banks lend to everyone else. Trouble there can spread, and calm there supports the rest of the market."),
]


def reason(title):
    """A general rule of thumb for why a headline can matter. The morning view adds the specific reading."""
    return next((why for pattern, why in TOPICS if re.search(pattern, title.lower())), None)


def parse(raw, source, since):
    out = []
    for it in ET.fromstring(raw).iter("item"):
        title, link = (it.findtext("title") or "").strip(), (it.findtext("link") or "").strip()
        try:
            t = int(parsedate_to_datetime(it.findtext("pubDate")).timestamp())
        except (TypeError, ValueError):
            continue
        if title and link.startswith("http") and t >= since:
            host = urlparse(link).netloc.removeprefix("www.")
            out.append({"title": title, "link": link, "source": source or host, "t": t, "tone": tone(title), "reason": reason(title)})
    return sorted(out, key=lambda x: -x["t"])


def stock(symbol, since):
    raw = M.get(f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={quote(symbol)}&region=US&lang=en-US", tries=2)
    return parse(raw, None, since)[:4]


def market(since):
    good, _ = M.many(list(FEEDS), lambda k: parse(M.get(FEEDS[k], tries=2), k, since)[:8], 3)
    seen, out = set(), []
    for x in sorted((i for v in good.values() for i in v), key=lambda x: -x["t"]):
        if x["title"] not in seen:
            seen.add(x["title"])
            out.append(x)
    return out[:14]
