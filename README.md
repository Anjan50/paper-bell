# Paper Bell

An AI gets $10,000 of pretend money and 21 trading days. It trades S&P 500 stocks on real prices, explains every decision in plain words, and makes a five-minute video after each closing bell.

**Live account:** https://anjan50.github.io/paper-bell/

First day: December 30, 2026. Last day: January 29, 2027.

> Pretend money only. This is a learning project, not financial advice. Please do not copy the trades.

## How a day goes (New York time)

| Time | What happens |
| --- | --- |
| 8:00 am | Scan all 503 stocks in the index, read the news, list the best ideas |
| 9:20 am | Place up to two limit orders for trades that last a few days |
| 9:30 am | Opening bell. Orders fill, and the hunt for day trades runs until 11:30 |
| 3:50 pm | Every day trade is sold |
| 4:05 pm | Count the money, update how much each strategy is trusted, save the day |
| Evening | Write the script, make the video |

GitHub Actions runs the desk about every 10 minutes. GitHub sometimes starts late. That is safe: stops, targets and limit orders are checked against every one-minute candle since the last visit, and new trades are only ever made at the current price.

## The five strategies and their past results

| Strategy | Type | Past trades | Made money | Average result per $100 at risk |
| --- | --- | --- | --- | --- |
| Opening breakout | Day | 1,284 | 45% | -$4 |
| Gap that holds | Day | 447 | 54% | +$13 |
| Dip in a rising stock | A few days | 5,637 | 60% | +$3 |
| 20-day high | A few days | 3,212 | 46% | about $0 |
| Leader on sale | A few days | 1,223 | 46% | +$4 |

These are small edges at best, and one of the five lost money. That is on purpose: the project shows what the popular rules really do. The day-trade tests cover only 60 days and the others about two years. They use today's index members, which flatters the past a little.

## Safety rules

- Risk about 1% of the account on a trade, or 0.5% for a strategy without a proven edge
- At most 25% of the account in one stock, four stocks at once, three new trades a day, and one stock per sector for multi-day trades
- No new trades after a 2% loss in a day
- No borrowing, no short selling, no options

## How it learns

Each strategy starts with its backtest, counted as 20 trades. Every live result is added to that. A strategy trades full size while its expected result is clearly positive, half size when it is not, and pauses after eight or more live trades with poor results. The app also checks whether trades marked "55% confident" really win about 55% of the time.

## Where everything is

| Path | What it holds |
| --- | --- |
| `data/state.json` | The account right now: cash, positions, orders, ideas |
| `data/trades.json` | Every finished trade with its reasons |
| `data/days/` | One complete record per trading day |
| `data/calls/` | The morning view and changes to confidence |
| `data/journal/` | The script of each video |
| `paperbell/` | Market data, strategies, pretend broker, daily engine |
| `video/` | The video maker |
| `site/` | The app |
| `docs/DAILY.md` | The written routine for the morning and evening |

The commit history is the audit trail: every order is committed with a time before it can fill.

## Run it yourself

Python 3.11 or newer. The trading part needs nothing installed (Windows also needs `pip install tzdata`).

```bash
python -m unittest discover -s tests     # tests
python -m paperbell.rehearse             # replay the last session through the real code
python -m paperbell.backtest swing       # repeat the past results
python -m http.server 8791               # then open http://localhost:8791/site/
```

## Credits

The idea of separate jobs for scanning, news, entry, exit and risk was inspired by [day-trader-skill](https://github.com/jakeschincariol/day-trader-skill) (MIT). No code was copied. Prices come from Yahoo Finance's public charts, which are unofficial and can be late or wrong. The narration is an AI version of the maker's own voice from [Fish Audio](https://fish.audio) (repository secrets `FISH_API_KEY` and `FISH_VOICE_ID`). Without them, the video uses the open [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) voice.

MIT licence.
