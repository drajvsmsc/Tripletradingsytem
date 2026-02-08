import asyncio
from pathlib import Path

import pandas as pd
import pytest

from scanner.config import Config
from scanner.agents.base import AgentContext
from scanner.agents.indicator_agent import IndicatorAgent
from scanner.agents.triple_screen_agent import TripleScreenAgent
from scanner.agents.risk_agent import RiskAgent


def make_frame(start_date, closes, volume=1_000_000):
    dates = pd.date_range(start=start_date, periods=len(closes), freq="D")
    data = {
        "date": dates,
        "open": [c - 0.5 for c in closes],
        "high": [c + 1.0 for c in closes],
        "low": [c - 1.0 for c in closes],
        "close": closes,
        "volume": [volume] * len(closes),
    }
    return pd.DataFrame(data).set_index("date")


def build_config():
    raw = {
        "app": {"cache_dir": "/tmp", "output_dir": "/tmp"},
        "market": {"tick_size_default": 0.05, "resample_rule": "W-FRI", "lookback_days": 30},
        "screen2": {"enforce_multiweek_extremes": False, "extremes_lookback_days": 10},
        "filters": {
            "min_price": 0,
            "max_price": 1e9,
            "min_median_volume": 0,
            "min_median_value": 0,
            "liquidity_lookback_days": 5,
            "max_risk_pct": 1.0,
        },
        "ranking": {"weights": {"trend": 0.3, "pullback": 0.2, "liquidity": 0.2, "risk": 0.3}},
    }
    return Config(raw=raw, path=Path("/tmp/config.yaml"))


def test_triple_screen_long_short():
    config = build_config()
    ctx = AgentContext(config=config)

    # Long candidate: weekly close rising, last daily Force Index negative
    long_closes = [100, 101, 102, 103, 105, 120, 119, 118, 117, 116]
    short_closes = [200, 199, 198, 197, 196, 180, 181, 182, 183, 184]

    ctx.put("ohlcv", {
        "AAA": make_frame("2024-01-01", long_closes),
        "BBB": make_frame("2024-01-01", short_closes),
    })

    ctx = asyncio.run(IndicatorAgent().run(ctx))
    ctx = asyncio.run(TripleScreenAgent().run(ctx))
    ctx = asyncio.run(RiskAgent().run(ctx))

    long_candidates = ctx.get("long_candidates")
    short_candidates = ctx.get("short_candidates")

    assert "AAA" in long_candidates["symbol"].tolist()
    assert "BBB" in short_candidates["symbol"].tolist()

    aaa = long_candidates[long_candidates["symbol"] == "AAA"].iloc[0]
    assert aaa["screen3_order_price"] == pytest.approx(aaa["last_high"] + 0.05)
    assert aaa["suggested_stop_price"] == pytest.approx(min(aaa["last_low"], aaa["prev_low"]) - 0.05)
