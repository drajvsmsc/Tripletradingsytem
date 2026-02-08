from __future__ import annotations

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import pandas as pd

from scanner.cache import FileCache
from scanner.config import Config
from scanner.groww_client import GrowwClient, GrowwConfig
from scanner.yfinance_client import YFinanceClient, YFinanceConfig
from scanner.utils import coerce_numeric, ensure_datetime_index
from .base import AgentContext, BaseAgent

logger = logging.getLogger(__name__)


class DataAgent(BaseAgent):
    name = "data"

    async def run(self, ctx: AgentContext) -> AgentContext:
        self._groww_cooldown_until = 0.0
        config = ctx.config
        universe = ctx.get("universe", config.get("universe.default"))
        asof = ctx.get("asof")
        lookback_days = int(config.get("market.lookback_days", 300))
        cache_dir = config.get("app.cache_dir")
        ttl_minutes = int(config.get("cache.ttl_minutes", 60))
        cache = FileCache(cache_dir, ttl_minutes=ttl_minutes)
        providers = config.get("data.providers", ["groww"])
        max_workers = int(config.get("data.max_workers", 1))
        cooldown_sec = float(config.get("groww.rate_limit_cooldown_sec", 120))

        instruments = self._load_instruments(config, cache)
        symbols = self._load_universe(config, universe, instruments=instruments)
        logger.info("universe_loaded", extra={"extra": {"universe": universe, "count": len(symbols)}})

        start = None
        end = None
        if asof:
            session_start = config.get("market.session_start", "09:15:00")
            session_end = config.get("market.session_end", "15:30:00")
            end = f"{asof} {session_end}"
            start_dt = datetime.fromisoformat(asof) - timedelta(days=lookback_days)
            start = f"{start_dt.date().isoformat()} {session_start}"

        groww_client = self._build_client(config)
        yfinance_client = self._build_yfinance(config)
        data: Dict[str, pd.DataFrame] = {}
        sources: Dict[str, str] = {}
        tick_map = self._build_tick_map(instruments)

        if max_workers <= 1:
            for symbol in symbols:
                symbol, frame, source_used = self._fetch_symbol(
                    symbol,
                    providers,
                    cache,
                    lookback_days,
                    config,
                    groww_client,
                    yfinance_client,
                    start,
                    end,
                    cooldown_sec,
                )
                self._process_symbol(
                    symbol,
                    frame,
                    source_used,
                    data,
                    sources,
                    config,
                    asof,
                )
        else:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [
                    executor.submit(
                        self._fetch_symbol,
                        symbol,
                        providers,
                        cache,
                        lookback_days,
                        config,
                        groww_client,
                        yfinance_client,
                        start,
                        end,
                        cooldown_sec,
                    )
                    for symbol in symbols
                ]
                for future in as_completed(futures):
                    symbol, frame, source_used = future.result()
                    self._process_symbol(
                        symbol,
                        frame,
                        source_used,
                        data,
                        sources,
                        config,
                        asof,
                    )

        ctx.put("symbols", list(data.keys()))
        ctx.put("ohlcv", data)
        ctx.put("data_sources", sources)
        ctx.put("tick_size_overrides", tick_map)
        return ctx

    def _build_client(self, config: Config) -> GrowwClient:
        groww_cfg = GrowwConfig(
            base_url=config.get("groww.base_url"),
            symbols_endpoint=config.get("groww.endpoints.symbols"),
            ohlcv_endpoint=config.get("groww.endpoints.ohlcv"),
            headers_template=config.get("groww.auth.headers", {}),
            timeout_sec=int(config.get("groww.request.timeout_sec", 20)),
            max_retries=int(config.get("groww.request.max_retries", 3)),
            backoff_sec=float(config.get("groww.request.backoff_sec", 1.0)),
            params=config.get("groww.request.params", {}),
            param_mapping=config.get("groww.request.param_mapping", {}),
        )
        api_key = os.environ.get("GROWW_API_KEY")
        api_secret = os.environ.get("GROWW_API_SECRET")
        return GrowwClient(groww_cfg, api_key=api_key, api_secret=api_secret)

    def _build_yfinance(self, config: Config) -> Optional[YFinanceClient]:
        enabled = bool(config.get("yfinance.enabled", False))
        if not enabled:
            return None
        yf_cfg = YFinanceConfig(
            suffix=str(config.get("yfinance.suffix", ".NS")),
            interval=str(config.get("yfinance.interval", "1d")),
            auto_adjust=bool(config.get("yfinance.auto_adjust", False)),
        )
        return YFinanceClient(yf_cfg)

    def _load_universe(self, config: Config, universe: str, instruments: Optional[pd.DataFrame] = None) -> List[str]:
        sources = config.get("universe.sources", {})
        source = sources.get(universe, universe)
        if source == "groww":
            if instruments is None or instruments.empty:
                client = self._build_client(config)
                return client.get_symbols()
            filtered = self._filter_instruments(instruments)
            if "trading_symbol" in filtered.columns:
                symbols = filtered["trading_symbol"]
            else:
                symbols = filtered.iloc[:, 0]
            return symbols.dropna().astype(str).drop_duplicates().tolist()
        if isinstance(source, str) and source.lower().endswith(".csv"):
            path = source
            if not os.path.isabs(path):
                path = str((config.path.parent / path).resolve())
            if not os.path.exists(path):
                logger.warning("universe_csv_missing", extra={"extra": {"path": path}})
                return []
            frame = pd.read_csv(path)
            for col in ("symbol", "symbols", "ticker", "Symbol"):
                if col in frame.columns:
                    return frame[col].dropna().astype(str).tolist()
            return frame.iloc[:, 0].dropna().astype(str).tolist()
        return []

    def _load_instruments(self, config: Config, cache: FileCache) -> Optional[pd.DataFrame]:
        ttl_minutes = int(config.get("cache.instruments_ttl_minutes", 1440))
        instrument_cache = FileCache(config.get("app.cache_dir"), ttl_minutes=ttl_minutes)
        key = "groww_instruments"
        if instrument_cache.is_fresh(key):
            cached = instrument_cache.load(key)
            if cached is not None and not cached.empty:
                return cached
        client = self._build_client(config)
        instruments = client.get_instruments()
        if instruments is not None and not instruments.empty:
            instrument_cache.save(key, instruments)
        return instruments

    def _build_tick_map(self, instruments: Optional[pd.DataFrame]) -> Dict[str, float]:
        if instruments is None or instruments.empty:
            return {}
        frame = self._filter_instruments(instruments)
        if "trading_symbol" not in frame.columns or "tick_size" not in frame.columns:
            return {}
        frame = frame.dropna(subset=["trading_symbol", "tick_size"])
        return {str(row["trading_symbol"]): float(row["tick_size"]) for _, row in frame.iterrows()}

    def _filter_instruments(self, instruments: pd.DataFrame) -> pd.DataFrame:
        frame = instruments.copy()
        for col in ("exchange", "segment", "instrument_type", "series"):
            if col in frame.columns:
                frame[col] = frame[col].astype(str)
        if "exchange" in frame.columns:
            frame = frame[frame["exchange"] == "NSE"]
        if "segment" in frame.columns:
            frame = frame[frame["segment"] == "CASH"]
        if "instrument_type" in frame.columns:
            frame = frame[frame["instrument_type"] == "EQ"]
        if "series" in frame.columns:
            frame = frame[frame["series"] == "EQ"]
        return frame

    def _normalize_frame(self, frame: pd.DataFrame) -> pd.DataFrame:
        columns = {col.lower(): col for col in frame.columns}
        rename = {}
        for key in ("open", "high", "low", "close", "volume", "date"):
            if key in frame.columns:
                rename[key] = key
            elif key in columns:
                rename[columns[key]] = key
        frame = frame.rename(columns=rename)
        frame = coerce_numeric(frame, ["open", "high", "low", "close", "volume"])
        frame = ensure_datetime_index(frame, column="date")
        frame = frame.dropna(subset=["open", "high", "low", "close", "volume"])
        return frame

    def _fetch_provider(
        self,
        provider: str,
        config: Config,
        groww_client: GrowwClient,
        yfinance_client: Optional[YFinanceClient],
        symbol: str,
        start: Optional[str],
        end: Optional[str],
    ) -> Optional[pd.DataFrame]:
        if provider == "groww":
            symbol_value = self._resolve_symbol(config, symbol)
            return groww_client.get_ohlcv(symbol_value, start, end)
        if provider == "yfinance" and yfinance_client is not None:
            return yfinance_client.get_ohlcv(symbol, start, end)
        return None

    def _fetch_symbol(
        self,
        symbol: str,
        providers: list[str],
        cache: FileCache,
        lookback_days: int,
        config: Config,
        groww_client: GrowwClient,
        yfinance_client: Optional[YFinanceClient],
        start: Optional[str],
        end: Optional[str],
        cooldown_sec: float,
    ) -> tuple[str, Optional[pd.DataFrame], Optional[str]]:
        frame: Optional[pd.DataFrame] = None
        source_used: Optional[str] = None
        for provider in providers:
            if provider == "groww" and time.time() < self._groww_cooldown_until:
                continue
            key = f"ohlcv_{provider}_{symbol}_{lookback_days}d"
            if cache.is_fresh(key):
                frame = cache.load(key)
            if frame is None or frame.empty:
                try:
                    frame = self._fetch_provider(
                        provider,
                        config,
                        groww_client,
                        yfinance_client,
                        symbol,
                        start,
                        end,
                    )
                    if frame is not None and not frame.empty:
                        cache.save(key, frame)
                except Exception as exc:
                    logger.warning(
                        "provider_failed",
                        extra={"extra": {"symbol": symbol, "provider": provider, "error": str(exc)}},
                    )
                    if provider == "groww" and "429" in str(exc):
                        self._groww_cooldown_until = time.time() + cooldown_sec
                    frame = None
            if frame is not None and not frame.empty:
                source_used = provider
                break
        return symbol, frame, source_used

    def _process_symbol(
        self,
        symbol: str,
        frame: Optional[pd.DataFrame],
        source_used: Optional[str],
        data: Dict[str, pd.DataFrame],
        sources: Dict[str, str],
        config: Config,
        asof: Optional[str],
    ) -> None:
        if frame is None or frame.empty:
            logger.warning("ohlcv_empty", extra={"extra": {"symbol": symbol}})
            return
        frame = self._normalize_frame(frame)
        if asof:
            session_end = config.get("market.session_end", "15:30:00")
            asof_ts = pd.Timestamp(f"{asof} {session_end}")
            if getattr(frame.index, "tz", None) is not None and asof_ts.tzinfo is None:
                asof_ts = asof_ts.tz_localize(frame.index.tz)
            if getattr(frame.index, "tz", None) is None and asof_ts.tzinfo is not None:
                asof_ts = asof_ts.tz_localize(None)
            frame = frame[frame.index <= asof_ts]
        if len(frame) < 50:
            logger.warning("ohlcv_insufficient", extra={"extra": {"symbol": symbol, "rows": len(frame)}})
            return
        data[symbol] = frame
        if source_used:
            sources[symbol] = source_used

    def _resolve_symbol(self, config: Config, symbol: str) -> str:
        mapping = config.get("groww.request.param_mapping", {})
        symbol_param = mapping.get("symbol")
        if symbol_param == "groww_symbol":
            prefix = config.get("groww.symbol_prefix", "NSE-")
            if "-" in symbol:
                return symbol
            return f"{prefix}{symbol}"
        return symbol
