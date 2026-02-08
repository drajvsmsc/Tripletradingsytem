from __future__ import annotations

import asyncio
import logging
from typing import Optional

from scanner.config import Config
from .base import AgentContext
from .data_agent import DataAgent
from .indicator_agent import IndicatorAgent
from .triple_screen_agent import TripleScreenAgent
from .risk_agent import RiskAgent
from .report_agent import ReportAgent

logger = logging.getLogger(__name__)


def openai_agents_available() -> bool:
    try:
        import openai  # noqa: F401
        from openai import agents as _agents  # noqa: F401
        return True
    except Exception:
        return False


class Coordinator:
    def __init__(self, config: Config, use_openai_agents: Optional[bool] = None) -> None:
        self.config = config
        if use_openai_agents is None:
            use_openai_agents = openai_agents_available()
        self.use_openai_agents = use_openai_agents
        if self.use_openai_agents:
            logger.info("openai_agents_enabled")
        else:
            logger.info("openai_agents_fallback")

        self.pipeline = [
            DataAgent(),
            IndicatorAgent(),
            TripleScreenAgent(),
            RiskAgent(),
            ReportAgent(),
        ]

    def run(self, universe: Optional[str] = None, asof: Optional[str] = None) -> AgentContext:
        ctx = AgentContext(config=self.config)
        if universe:
            ctx.put("universe", universe)
        if asof:
            ctx.put("asof", asof)
        return asyncio.run(self._run_pipeline(ctx))

    async def _run_pipeline(self, ctx: AgentContext) -> AgentContext:
        for agent in self.pipeline:
            ctx = await agent.run(ctx)
        return ctx
