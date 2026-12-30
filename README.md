# Paper Bell

An AI gets $100,000 of pretend money and 60 days. It trades S&P 500 stocks on real prices, explains every decision in plain words, and makes a five-minute video after each closing bell.

**Live account:** https://anjan50.github.io/paper-bell/

First day: December 30, 2026. Last day: February 26, 2027. That is 40 trading days.

> Pretend money only. This is a learning project, not financial advice. Please do not copy the trades.

## How a day goes (New York time)

| Time | What happens |
| --- | --- |
| 8:00 am | Scan all 503 stocks in the index, read the news, list the best ideas |
| 9:20 am | Place up to two limit orders for trades that last a few days |
| 9:30 am | Opening bell. Orders fill, and the hunt for day trades runs until 11:30 |
| 3:50 pm | Every day trade is sold |
| 4:05 pm | Count the money, relearn from the day, save it |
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

It relearns every evening, from its own days.

1. **It marks every setup.** Real trades count fully. Setups it saw but skipped are followed on paper with the same rules and count half. Practice results are always labelled and never touch the account.
2. **It rebuilds its trust in each strategy.** The backtest is only the starting guess and counts as 10 trades, so the desk's own days soon outweigh it. One day never counts for more than three trades, because stocks rise and fall together.
3. **It looks for patterns:** time of day, market direction, headlines and sector. A pattern can change confidence only after six counted trades on three different days.
4. **It checks its own honesty.** If "50% confident" trades win less often than that, later scores are lowered.
5. **It changes size.** Full size while the expected result is clearly positive, half size when it is not, paused after eight counted trades with poor results. A paused strategy keeps practising and can come back.

Lessons move a confidence score by 10 points at most. The five strategies' rules stay fixed. Forty trading days is a small sample, so this can still learn the wrong thing.

## Where everything is

| Path | What it holds |
| --- | --- |
| `data/state.json` | The account right now: cash, positions, orders, ideas |
| `data/trades.json` | Every finished trade with its reasons |
| `data/candles/` | Real candles for the charts: 5 minutes and 1 day |
| `data/practice.json` | Setups it saw but did not buy, followed on paper |
| `data/learning.json` | The lessons of each day, the patterns, and how honest its confidence was |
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
python -m paperbell.rehearse .cache/rehearsal 4    # or the last four
python -m paperbell.backtest swing       # repeat the past results
python -m http.server 8791               # then open http://localhost:8791/site/
```

## Credits

The idea of separate jobs for scanning, news, entry, exit and risk was inspired by [day-trader-skill](https://github.com/jakeschincariol/day-trader-skill) (MIT). No code was copied. Prices come from Yahoo Finance's public charts, which are unofficial and can be late or wrong. The narration is an AI version of the maker's own voice from [Fish Audio](https://fish.audio) (repository secrets `FISH_API_KEY` and `FISH_VOICE_ID`). Without them, the video uses the open [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) voice.

Charts by [Lightweight Charts](https://github.com/tradingview/lightweight-charts) from TradingView (Apache 2.0).

MIT licence.
