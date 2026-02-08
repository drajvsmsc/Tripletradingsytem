from __future__ import annotations

import logging
import math
from typing import Dict, Tuple

import numpy as np
import pandas as pd

from scanner.config import Config
from .base import AgentContext, BaseAgent

logger = logging.getLogger(__name__)


def zscore(series: pd.Series) -> pd.Series:
    if series.empty:
        return series
    std = series.std(ddof=0)
    if std == 0 or math.isnan(std):
        return pd.Series([0.0] * len(series), index=series.index)
    return (series - series.mean()) / std


class RiskAgent(BaseAgent):
    name = "risk"

    async def run(self, ctx: AgentContext) -> AgentContext:
        config = ctx.config
        frame: pd.DataFrame = ctx.get("triple_screen")
        if frame is None or frame.empty:
            ctx.put("long_candidates", pd.DataFrame())
            ctx.put("short_candidates", pd.DataFrame())
            return ctx

        filtered = frame.copy()
        min_price = float(config.get("filters.min_price", 0))
        max_price = float(config.get("filters.max_price", float("inf")))
        min_volume = float(config.get("filters.min_median_volume", 0))
        min_value = float(config.get("filters.min_median_value", 0))
        max_risk_pct = float(config.get("filters.max_risk_pct", 1.0))

        filtered = filtered[(filtered["last_close"] >= min_price) & (filtered["last_close"] <= max_price)]
        filtered = filtered[filtered["liquidity_median_volume"] >= min_volume]
        filtered = filtered[filtered["liquidity_median_value"] >= min_value]

        long_candidates = self._build_directional(filtered, direction="LONG", max_risk_pct=max_risk_pct, config=config)
        short_candidates = self._build_directional(filtered, direction="SHORT", max_risk_pct=max_risk_pct, config=config)

        ctx.put("long_candidates", long_candidates)
        ctx.put("short_candidates", short_candidates)
        return ctx

    def _build_directional(self, frame: pd.DataFrame, direction: str, max_risk_pct: float, config: Config) -> pd.DataFrame:
        if direction == "LONG":
            screen1 = frame["long_screen1"]
            screen2 = frame["long_screen2"]
            entry = frame["long_entry"]
            stop = frame["long_stop"]
            risk = frame["long_risk"]
        else:
            screen1 = frame["short_screen1"]
            screen2 = frame["short_screen2"]
            entry = frame["short_entry"]
            stop = frame["short_stop"]
            risk = frame["short_risk"]

        candidates = frame[screen1 & screen2].copy()
        if candidates.empty:
            return candidates

        candidates["screen1_pass"] = True
        candidates["screen2_pass"] = True
        candidates["screen3_order_price"] = entry[screen1 & screen2]
        candidates["suggested_stop_price"] = stop[screen1 & screen2]
        candidates["risk_per_share"] = risk[screen1 & screen2]
        candidates["risk_pct"] = candidates["risk_per_share"] / candidates["screen3_order_price"].replace(0, np.nan)
        candidates = candidates[candidates["risk_pct"] <= max_risk_pct]
        if candidates.empty:
            return candidates

        equity = float(config.get("portfolio.account_equity", 0) or 0)
        risk_per_trade_pct = float(config.get("portfolio.risk_per_trade_pct", 0) or 0)
        max_position_value_pct = float(config.get("portfolio.max_position_value_pct", 0) or 0)
        if equity > 0 and risk_per_trade_pct > 0:
            risk_budget = equity * risk_per_trade_pct
            shares = (risk_budget / candidates["risk_per_share"]).fillna(0).astype(int)
            if max_position_value_pct > 0:
                max_position_value = equity * max_position_value_pct
                max_shares = (max_position_value / candidates["screen3_order_price"]).fillna(0).astype(int)
                shares = shares.where(shares <= max_shares, max_shares)
            candidates["position_size"] = shares
            candidates["position_value"] = shares * candidates["screen3_order_price"]
            candidates["risk_budget"] = risk_budget

        weights = config.get("ranking.weights", {})
        trend_weight = float(weights.get("trend", 0.35))
        pullback_weight = float(weights.get("pullback", 0.2))
        liquidity_weight = float(weights.get("liquidity", 0.2))
        risk_weight = float(weights.get("risk", 0.25))

        trend_strength = zscore(candidates["weekly_slope_value"].abs())
        pullback_strength = zscore(-candidates["daily_force_2ema"].abs())
        liquidity_strength = zscore(np.log1p(candidates["liquidity_median_value"]))
        risk_strength = zscore(-candidates["risk_pct"].fillna(0))

        candidates["rank_score"] = (
            trend_weight * trend_strength
            + pullback_weight * pullback_strength
            + liquidity_weight * liquidity_strength
            + risk_weight * risk_strength
        )

        candidates["direction"] = direction
        candidates["rationale"] = candidates.apply(
            lambda row: f"{direction} tide={row['weekly_slope']} force={row['daily_force_sign']} entry={row['screen3_order_price']:.2f} stop={row['suggested_stop_price']:.2f}",
            axis=1,
        )

        return candidates.sort_values("rank_score", ascending=False)
