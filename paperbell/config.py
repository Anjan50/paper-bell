"""Every number the desk trades by. Change it here and the app, the tests and the video follow."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

START_CASH = 100_000.0
FIRST_DAY = "2026-12-30"
LAST_DAY = "2027-02-26"          # 60 days, 40 of them trading days; then everything is sold and the test ends

RISK_FULL = 0.010                # lose at most about 1% of the account if a stop is hit
RISK_HALF = 0.005                # half size for a strategy that has not proved itself
MAX_POSITION = 0.25              # never more than a quarter of the account in one stock
MAX_OPEN = 4
MAX_NEW_PER_DAY = 3
DAILY_LOSS_STOP = 0.02           # down 2% on the day: no new trades until tomorrow
MIN_CONFIDENCE = 40              # below this the evidence is against the trade, so skip it
SLIPPAGE = 0.0005                # each market or stop fill is made 0.05% worse than the price seen

ORB_LAST_ENTRY = "11:30"
GAP_WINDOW = ("10:00", "10:45")
DAY_TRADE_EXIT = "15:50"         # day trades are always sold before the close
