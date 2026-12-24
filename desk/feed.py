"""Live data feed: Yahoo front-month futures -> daily returns of a held front future. Standalone (yfinance, pandas, numpy).

Yahoo splices contracts without adjustment: the bar after the old contract's last trading day jumps by the calendar spread.
Method
- Roll bars come from exchange expiry calendars (below), checked against adjusted futures returns for 2010 to Mar 2024 only.
  A roll bar is the first bar AFTER the expiry date, so it is known in real time. Its return is replaced by close/open-1
  (both prices are the new contract; only the overnight move is lost). No open -> 0.
- Metals: Yahoo's switch date could not be identified from the data (gaps are too small); first-notice on the
  active-month cycle is assumed.
- CL non-positive price (April 2020): that day and the next use Brent's return (0 if unavailable).
- Bad ticks: a move over 10% AND over 10 trailing sigmas (past data only) that at least 90% reverses on the next bar
  -> both set to 0. Deliberately strict: looser filters mostly deleted real crash/rebound days (checked 2010-Mar 2024).
  NOT fully causal: a spike on the newest bar is passed through and is removed retroactively one bar later.
- |return| > 50%, or a gap of more than 7 calendar days between closes -> NaN.
- Today's bar is dropped until 17:30 New York time.
Known limit: expiry dates use an approximate US holiday calendar; a one-off exchange closure can shift a roll by a day.
"""
import logging, time
import numpy as np, pandas as pd
from pandas.tseries.holiday import (AbstractHolidayCalendar, Holiday, GoodFriday, USLaborDay, USMartinLutherKingJr,
    USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday, sunday_to_monday)
from pandas.tseries.offsets import CustomBusinessDay

# same tickers and classes as data/fetch_yahoo.py
Y = {"CL=F":"Oil","BZ=F":"Oil","HO=F":"Oil","RB=F":"Oil","NG=F":"Oil","GC=F":"Metals","SI=F":"Metals","HG=F":"Metals","PL=F":"Metals","PA=F":"Metals",
     "ZC=F":"Ags","ZW=F":"Ags","ZS=F":"Ags","ZM=F":"Ags","ZL=F":"Ags","KE=F":"Ags","LE=F":"Ags","HE=F":"Ags","GF=F":"Ags","KC=F":"Ags","SB=F":"Ags","CT=F":"Ags",
     "ES=F":"Equity","NQ=F":"Equity","YM=F":"Equity","RTY=F":"Equity","NKD=F":"Equity","ZT=F":"Bond","ZF=F":"Bond","ZN=F":"Bond","ZB=F":"Bond",
     "6E=F":"FX","6J=F":"FX","6B=F":"FX","6A=F":"FX","6C=F":"FX","6S=F":"FX","6N=F":"FX","6M=F":"FX"}
NAMES = dict(zip(Y, [
    "WTI crude oil","Brent crude oil","Heating oil","RBOB gasoline","Natural gas","Gold","Silver","Copper","Platinum","Palladium",
    "Corn","Chicago wheat","Soybeans","Soybean meal","Soybean oil","Kansas wheat","Live cattle","Lean hogs","Feeder cattle","Coffee","Sugar","Cotton",
    "S&P 500","Nasdaq 100","Dow Jones","Russell 2000","Nikkei 225 (USD)","US 2-year note","US 5-year note","US 10-year note","US 30-year bond",
    "Euro","Japanese yen","British pound","Australian dollar","Canadian dollar","Swiss franc","New Zealand dollar","Mexican peso"]))

ALL = tuple(range(1, 13)); Q = (3, 6, 9, 12); G = (3, 5, 7, 9, 12)
# ticker root: (contract months, expiry rule, rule argument)
ROLL = {
    "CL": (ALL, "pre25", 0), "BZ": (ALL, "eopm", 0), "HO": (ALL, "eopm", 0), "RB": (ALL, "eopm", 0), "NG": (ALL, "eopm", 2),
    "GC": ((2,4,6,8,10,12), "eopm", 1), "SI": (G, "eopm", 1), "HG": (G, "eopm", 1), "PL": ((1,4,7,10), "eopm", 1), "PA": (Q, "eopm", 1),
    "ZC": (G, "pre15", 0), "ZW": (G, "pre15", 0), "KE": (G, "pre15", 0), "ZS": ((1,3,5,7,8,9,11), "pre15", 0),
    "ZM": ((1,3,5,7,8,9,10,12), "pre15", 0), "ZL": ((1,3,5,7,8,9,10,12), "pre15", 0),
    "LE": ((2,4,6,8,10,12), "eom", 0), "HE": ((2,4,5,6,7,8,10,12), "nbd", 10), "GF": ((1,3,4,5,8,9,10,11), "lthu", 0),
    "KC": (G, "eom", 8), "SB": ((3,5,7,10), "eopm", 0), "CT": ((3,5,7,10,12), "eom", 16),
    "ES": (Q, "fri3", 0), "NQ": (Q, "fri3", 0), "YM": (Q, "fri3", 0), "RTY": (Q, "fri3", 0), "NKD": (Q, "thu2", 0),
    "ZT": (Q, "eom", 0), "ZF": (Q, "eom", 0), "ZN": (Q, "eom", 7), "ZB": (Q, "eom", 7),
    "6E": (Q, "wed3", 2), "6J": (Q, "wed3", 2), "6B": (Q, "wed3", 2), "6A": (Q, "wed3", 2), "6C": (Q, "wed3", 1),
    "6S": (Q, "wed3", 2), "6N": (Q, "wed3", 2), "6M": (ALL, "wed3", 2),
}

class _Holidays(AbstractHolidayCalendar):
    rules = [Holiday("NewYear", month=1, day=1, observance=sunday_to_monday), USMartinLutherKingJr, USPresidentsDay, GoodFriday,
             USMemorialDay, Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
             Holiday("July4", month=7, day=4, observance=nearest_workday), USLaborDay, USThanksgivingDay,
             Holiday("Christmas", month=12, day=25, observance=nearest_workday)]

def _expiry_dates(rule, arg, months, first_year, last_year):
    """Last trading day of each listed contract between the two years."""
    bd = pd.date_range(f"{first_year - 1}-01-01", f"{last_year + 2}-12-31", freq=CustomBusinessDay(calendar=_Holidays()))
    out = []
    for m in pd.period_range(f"{first_year}-01", f"{last_year + 1}-12", freq="M"):
        if m.month not in months: continue
        first, nxt = m.to_timestamp(), (m + 1).to_timestamp()
        at = lambda d, side="left": bd.searchsorted(d, side)
        if rule == "pre25": i = at((m - 1).to_timestamp() + pd.Timedelta(days=24), "right") - 4   # 3 bd before the 25th
        elif rule == "eom": i = at(nxt) - 1 - arg                                                # arg bd before month end
        elif rule == "eopm": i = at(first) - 1 - arg                                             # ... of the prior month
        elif rule == "nbd": i = at(first) + arg - 1                                              # arg-th bd of month
        elif rule == "pre15": i = at(first + pd.Timedelta(days=14)) - 1
        elif rule == "fri3": i = at(first + pd.Timedelta(days=(4 - first.dayofweek) % 7 + 14), "right") - 1
        elif rule == "thu2": i = at(first + pd.Timedelta(days=(4 - first.dayofweek) % 7 + 7)) - 1  # day before 2nd Friday
        elif rule == "wed3": i = at(first + pd.Timedelta(days=(2 - first.dayofweek) % 7 + 14)) - arg
        elif rule == "lthu":
            last = nxt - pd.Timedelta(days=1)
            i = at(last - pd.Timedelta(days=(last.dayofweek - 3) % 7), "right") - 1
        out.append(bd[i])
    return pd.DatetimeIndex(out)

def fetch(start="2000-01-01", retries=3, timeout=20):
    """Raw Yahoo daily bars, columns (field, ticker). Tickers that fail are absent; raises only if nothing arrives."""
    import yfinance as yf
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)
    got, missing = {}, list(Y)
    for attempt in range(retries):
        try:
            d = yf.download(missing, start=start, auto_adjust=False, progress=False, threads=8, timeout=timeout)
            for k in list(missing):
                if ("Close", k) in d.columns and d["Close"][k].notna().any():
                    got[k] = d.xs(k, axis=1, level=1).dropna(how="all"); missing.remove(k)
        except Exception as e:
            logging.warning("Yahoo download failed (%s)", type(e).__name__)
        if not missing: break
        if attempt < retries - 1: time.sleep(2 * (attempt + 1))
    if not got: raise RuntimeError("No data from Yahoo")
    if missing: logging.warning("No Yahoo data for: %s", ", ".join(missing))
    raw = pd.concat(got, axis=1, sort=True).swaplevel(axis=1).sort_index(axis=1)
    raw.index = pd.DatetimeIndex(raw.index).tz_localize(None).normalize()
    return raw.sort_index()

def _completed(raw, now=None):
    """Weekday bars of finished sessions only."""
    now = pd.Timestamp.now(tz="America/New_York") if now is None else now
    cutoff = now.tz_localize(None).normalize()
    if (now.hour, now.minute) >= (17, 30): cutoff += pd.Timedelta(days=1)
    d = raw[~raw.index.duplicated(keep="last")].sort_index()
    return d[(d.index.dayofweek < 5) & (d.index < cutoff)]

def _roll_bars(k, idx):
    f = np.zeros(len(idx), bool)
    if len(idx) < 2 or k[:-2] not in ROLL: return f
    months, rule, arg = ROLL[k[:-2]]
    j = idx.searchsorted(_expiry_dates(rule, arg, months, idx[0].year, idx[-1].year), "right")
    f[j[(j > 0) & (j < len(idx))]] = True
    return f

def roll_flags(raw, now=None):
    """Boolean DataFrame: True where a bar is treated as the first of a new contract."""
    d = _completed(raw, now)
    out = pd.DataFrame(False, index=d.index, columns=list(Y))
    for k in Y:
        if ("Close", k) in d.columns:
            idx = d["Close"][k].dropna().index
            out.loc[idx, k] = _roll_bars(k, idx)
    return out

def _returns(d, k):
    c = d["Close"][k].dropna()
    o = d["Open"][k].reindex(c.index)
    r = c / c.shift() - 1
    roll = _roll_bars(k, c.index)
    r[roll] = (c / o - 1).where((o > 0) & (c > 0) & ((c / o - 1).abs() < .3), 0)[roll]
    gap = c.index.to_series().diff().dt.days > 7
    nonpos = (c <= 0) | (c.shift() <= 0)
    r = r.mask(gap | (r.abs() > .5) | nonpos)
    sig = 1.4826 * r.abs().rolling(60, min_periods=20).median().shift()
    nxt = r.shift(-1)
    spike = (r.abs() > .10) & (r.abs() > 10 * sig) & (r * nxt < 0) & (((1 + r) * (1 + nxt) - 1).abs() < .10 * r.abs())
    r[spike | spike.shift(fill_value=False)] = 0
    return r, nonpos

def clean_returns(raw, now=None):
    """Daily simple returns of a held front future; index = weekdays, columns = all of Y, NaN where no data."""
    d = _completed(raw, now)
    res = {k: _returns(d, k) for k in Y if ("Close", k) in d.columns and d["Close"][k].notna().any()}
    out = pd.DataFrame({k: v[0].reindex(d.index) for k, v in res.items()}, index=d.index).reindex(columns=list(Y))
    if "CL=F" in res:
        bad = res["CL=F"][1]; bad = bad[bad].index
        out.loc[bad, "CL=F"] = out.loc[bad, "BZ=F"].fillna(0)
    return out.astype(float)

# Fixed before the sealed test: daily correlation with adjusted futures < 0.9 or bias > 3%/yr on 2010 - Mar 2024 (feed_validation.csv)
EXCLUDE = frozenset("BZ=F HO=F RB=F NG=F GC=F SI=F ZC=F ZS=F ZM=F LE=F HE=F GF=F KC=F CT=F RTY=F NKD=F".split())
