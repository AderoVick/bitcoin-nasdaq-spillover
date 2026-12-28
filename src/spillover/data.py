"""Download and align the two FRED series used in the study."""
from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

SERIES = {"BTC": "CBBTCUSD", "NDX": "NASDAQ100"}
FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"


def download(raw_dir: Path) -> dict:
    """Fetch both series from FRED into ``raw_dir`` and return their SHA-256 digests."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    digests = {}
    for code in SERIES.values():
        path = raw_dir / f"{code}.csv"
        with urllib.request.urlopen(FRED_CSV.format(code), timeout=60) as r:
            path.write_bytes(r.read())
        digests[code] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digests


def window_sha256(path: Path, start: str = "2015-02-01", end: str = "2026-12-25") -> str:
    """SHA-256 of the raw "date,value" lines between ``start`` and ``end``. FRED appends new
    days and may revise the latest ones, so this checks the rows the study uses rather than
    the whole file."""
    # Christmas closure. A later empty holiday row does not enter this sample.
    if path.name == "NASDAQ100.csv":
        end = min(end, "2026-12-24")
    rows = [ln.strip() for ln in path.read_text().splitlines()[1:] if start <= ln[:10] <= end]
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


def load(raw_dir: Path, start: str, end: str) -> pd.DataFrame:
    """Daily closes of both series between ``start`` and ``end`` (inclusive),
    calendar-indexed, with FRED's missing-value markers removed."""
    out = {}
    for name, code in SERIES.items():
        df = pd.read_csv(raw_dir / f"{code}.csv", parse_dates=["observation_date"], na_values=["."])
        s = df.set_index("observation_date")[code].astype(float).dropna()
        out[name] = s.loc[start:end]
    return pd.DataFrame(out)


def daily_returns(prices: pd.DataFrame) -> pd.DataFrame:
    """Percentage log returns on days when both markets have a closing value.
    Bitcoin trades every day, so its return on a Monday spans the weekend."""
    common = prices.dropna()
    return (100 * np.log(common).diff()).dropna()


def weekly_log_rv(prices: pd.DataFrame) -> pd.DataFrame:
    """Weekly realized variance (sum of squared daily log returns, in percent squared),
    weeks ending Friday, in logs. Bitcoin uses all seven days of the week and the
    NASDAQ-100 its trading days. A return after a missing day spans both days, so the return is
    assigned to the week of the next recorded price. The first and last weeks
    are dropped if they are incomplete (fewer than 7 Bitcoin returns or 3 index returns)."""
    cols = {}
    for name in prices:
        r = 100 * np.log(prices[name].dropna()).diff().dropna()
        g = r.groupby(pd.Grouper(freq="W-FRI"))
        rv = g.apply(lambda x: float((x ** 2).sum()))
        n = g.size()
        full = 7 if name == "BTC" else 3
        keep = pd.Series(True, index=rv.index)
        for edge in (rv.index[0], rv.index[-1]):
            keep[edge] = n[edge] >= full
        cols[name] = np.log(rv[keep & (n > 0)])
    df = pd.DataFrame(cols).dropna()
    gaps = df.index.to_series().diff().dropna()
    if not (gaps == pd.Timedelta(days=7)).all():
        raise ValueError("weekly series has a missing week")
    return df
