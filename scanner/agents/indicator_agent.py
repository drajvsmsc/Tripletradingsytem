from __future__ import annotations

import logging
from dataclasses import asdict
from typing import Dict, List

import pandas as pd

from scanner.config import Config
from scanner.indicators import macd, force_index_ema
from scanner.utils import last_two_rows, resample_weekly
from .base import AgentContext, BaseAgent

logger = logging.getLogger(__name__)


class IndicatorAgent(BaseAgent):
    name = "indicators"

    async def run(self, ctx: AgentContext) -> AgentContext:
        config = ctx.config
        ohlcv_map: Dict[str, pd.DataFrame] = ctx.get("ohlcv", {})
        sources: Dict[str, str] = ctx.get("data_sources", {})
        if not ohlcv_map:
            ctx.put("indicators", pd.DataFrame())
            return ctx

        rule = config.get("market.resample_rule", "W-FRI")
        liquidity_lookback = int(config.get("filters.liquidity_lookback_days", 50))
        force_extreme_lookback = int(config.get("screen2.extremes_lookback_days", 20))

        rows: List[dict] = []
        for symbol, frame in ohlcv_map.items():
            try:
                weekly = resample_weekly(frame, rule=rule)
                if len(weekly) < 2:
                    continue
                macd_line, signal_line, hist = macd(weekly["close"])
                weekly_hist = float(hist.iloc[-1])
                weekly_hist_prev = float(hist.iloc[-2])
                slope_value = weekly_hist - weekly_hist_prev
                if weekly_hist > weekly_hist_prev:
                    slope = "UP"
                elif weekly_hist < weekly_hist_prev:
                    slope = "DOWN"
                else:
                    slope = "FLAT"

                daily_force_2ema = force_index_ema(frame["close"], frame["volume"], span=2)
                force_last = float(daily_force_2ema.iloc[-1])
                force_window = daily_force_2ema.dropna().iloc[-force_extreme_lookback:]
                force_min = float(force_window.min()) if not force_window.empty else float("nan")
                force_max = float(force_window.max()) if not force_window.empty else float("nan")
                force_sign = "POS" if force_last > 0 else "NEG" if force_last < 0 else "ZERO"

                latest, prev = last_two_rows(frame)
                liquidity_slice = frame.iloc[-liquidity_lookback:]
                median_volume = float(liquidity_slice["volume"].median())
                median_value = float((liquidity_slice["close"] * liquidity_slice["volume"]).median())

                rows.append(
                    {
                        "symbol": symbol,
                        "weekly_macd_hist": weekly_hist,
                        "weekly_macd_hist_prev": weekly_hist_prev,
                        "weekly_slope": slope,
                        "weekly_slope_value": slope_value,
                        "daily_force_2ema": force_last,
                        "daily_force_sign": force_sign,
                        "daily_force_2ema_min": force_min,
                        "daily_force_2ema_max": force_max,
                        "last_close": float(latest["close"]),
                        "last_high": float(latest["high"]),
                        "last_low": float(latest["low"]),
                        "prev_high": float(prev["high"]),
                        "prev_low": float(prev["low"]),
                        "liquidity_median_volume": median_volume,
                        "liquidity_median_value": median_value,
                        "data_source": sources.get(symbol, "unknown"),
                    }
                )
            except Exception as exc:
                logger.warning("indicator_failed", extra={"extra": {"symbol": symbol, "error": str(exc)}})
                continue

        frame = pd.DataFrame(rows)
        ctx.put("indicators", frame)
        return ctx
