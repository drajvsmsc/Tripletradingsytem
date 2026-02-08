from __future__ import annotations

import logging
from typing import Dict

import pandas as pd

from scanner.config import Config
from .base import AgentContext, BaseAgent

logger = logging.getLogger(__name__)


class TripleScreenAgent(BaseAgent):
    name = "triple_screen"

    async def run(self, ctx: AgentContext) -> AgentContext:
        config = ctx.config
        indicators: pd.DataFrame = ctx.get("indicators")
        if indicators is None or indicators.empty:
            ctx.put("triple_screen", pd.DataFrame())
            return ctx

        enforce_extremes = bool(config.get("screen2.enforce_multiweek_extremes", False))
        tick_default = float(config.get("market.tick_size_default", 0.05))
        tick_overrides: Dict[str, float] = config.get("market.tick_size_overrides", {})
        ctx_overrides: Dict[str, float] = ctx.get("tick_size_overrides", {})
        merged_overrides = {**ctx_overrides, **tick_overrides}

        results = indicators.copy()
        results["tick_size"] = results["symbol"].map(lambda s: float(merged_overrides.get(s, tick_default)))

        results["long_screen1"] = results["weekly_slope"] == "UP"
        results["short_screen1"] = results["weekly_slope"] == "DOWN"

        results["long_screen2"] = results["daily_force_2ema"] < 0
        results["short_screen2"] = results["daily_force_2ema"] > 0

        if enforce_extremes:
            long_ok = results["daily_force_2ema"] > results["daily_force_2ema_min"]
            short_ok = results["daily_force_2ema"] < results["daily_force_2ema_max"]
            results["long_screen2"] &= long_ok | results["daily_force_2ema_min"].isna()
            results["short_screen2"] &= short_ok | results["daily_force_2ema_max"].isna()

        results["long_entry"] = results["last_high"] + results["tick_size"]
        results["short_entry"] = results["last_low"] - results["tick_size"]

        results["long_stop"] = results[["last_low", "prev_low"]].min(axis=1) - results["tick_size"]
        results["short_stop"] = results[["last_high", "prev_high"]].max(axis=1) + results["tick_size"]

        results["long_risk"] = (results["long_entry"] - results["long_stop"]).abs()
        results["short_risk"] = (results["short_entry"] - results["short_stop"]).abs()

        ctx.put("triple_screen", results)
        return ctx
