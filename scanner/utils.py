from __future__ import annotations

from datetime import datetime
from typing import Tuple

import pandas as pd


def ensure_datetime_index(frame: pd.DataFrame, column: str = "date") -> pd.DataFrame:
    if column in frame.columns:
        frame = frame.copy()
        frame[column] = pd.to_datetime(frame[column], utc=False)
        frame = frame.set_index(column)
    if not isinstance(frame.index, pd.DatetimeIndex):
        raise ValueError("DataFrame must have a DatetimeIndex or a date column")
    frame = frame.sort_index()
    return frame


def resample_weekly(frame: pd.DataFrame, rule: str = "W-FRI") -> pd.DataFrame:
    agg = {
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum",
    }
    return frame.resample(rule, label="right", closed="right").agg(agg).dropna()


def last_two_rows(frame: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
    if len(frame) < 2:
        raise ValueError("Need at least two rows of data")
    return frame.iloc[-1], frame.iloc[-2]


def coerce_numeric(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    out = frame.copy()
    for col in columns:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")
    return out


def utc_now() -> datetime:
    return datetime.utcnow()
