from __future__ import annotations

from typing import Tuple

import pandas as pd


def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> Tuple[pd.Series, pd.Series, pd.Series]:
    fast_ema = ema(series, fast)
    slow_ema = ema(series, slow)
    macd_line = fast_ema - slow_ema
    signal_line = ema(macd_line, signal)
    hist = macd_line - signal_line
    return macd_line, signal_line, hist


def force_index(close: pd.Series, volume: pd.Series) -> pd.Series:
    diff = close.diff()
    return volume * diff


def force_index_ema(close: pd.Series, volume: pd.Series, span: int = 2) -> pd.Series:
    raw = force_index(close, volume)
    return ema(raw, span)
