import math
import pandas as pd

from scanner.indicators import ema, macd, force_index, force_index_ema


def manual_ema(values, span):
    alpha = 2 / (span + 1)
    ema_values = []
    prev = None
    for v in values:
        if prev is None:
            prev = v
        else:
            prev = (v - prev) * alpha + prev
        ema_values.append(prev)
    return ema_values


def test_ema_matches_manual():
    series = pd.Series([1, 2, 3, 4, 5], dtype=float)
    span = 3
    expected = manual_ema(series.tolist(), span)
    result = ema(series, span)
    assert result.round(6).tolist() == [round(v, 6) for v in expected]


def test_macd_shapes():
    series = pd.Series([10, 11, 12, 11, 10, 12, 13], dtype=float)
    macd_line, signal, hist = macd(series, fast=3, slow=5, signal=2)
    assert len(macd_line) == len(series)
    assert len(signal) == len(series)
    assert len(hist) == len(series)


def test_force_index():
    close = pd.Series([100, 102, 101], dtype=float)
    volume = pd.Series([1000, 1500, 1200], dtype=float)
    raw = force_index(close, volume)
    assert math.isnan(raw.iloc[0])
    assert raw.iloc[1] == 1500 * (102 - 100)
    assert raw.iloc[2] == 1200 * (101 - 102)


def test_force_index_ema_sign():
    close = pd.Series([100, 99, 98], dtype=float)
    volume = pd.Series([1000, 1000, 1000], dtype=float)
    smoothed = force_index_ema(close, volume, span=2)
    assert smoothed.iloc[-1] < 0
