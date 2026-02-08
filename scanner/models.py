from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class SymbolMeta:
    symbol: str
    tick_size: float


@dataclass
class ScreenResult:
    symbol: str
    weekly_hist: float
    weekly_hist_prev: float
    weekly_slope: str
    weekly_slope_value: float
    daily_force_2ema: float
    daily_force_sign: str
    screen1_pass: bool
    screen2_pass: bool
    screen3_order_price: float
    suggested_stop_price: float
    risk_per_share: float
    risk_pct: float
    liquidity_median_volume: float
    liquidity_median_value: float
    last_close: float
    last_high: float
    last_low: float
    prev_high: float
    prev_low: float
    rank_score: Optional[float] = None
    rationale: Optional[str] = None
    direction: Optional[str] = None
