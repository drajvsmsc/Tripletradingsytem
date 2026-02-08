from __future__ import annotations

import json
import logging
import time
from datetime import timezone
from dataclasses import dataclass
from datetime import datetime
from io import StringIO
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd
import requests

logger = logging.getLogger(__name__)


@dataclass
class GrowwConfig:
    base_url: str
    symbols_endpoint: str
    ohlcv_endpoint: str
    headers_template: Dict[str, str]
    timeout_sec: int
    max_retries: int
    backoff_sec: float
    params: Dict[str, Any]
    param_mapping: Dict[str, str]


class GrowwClient:
    def __init__(self, config: GrowwConfig, api_key: Optional[str], api_secret: Optional[str]) -> None:
        self.config = config
        self.api_key = api_key
        self.api_secret = api_secret

    def _headers(self) -> Dict[str, str]:
        headers = {}
        for key, value in self.config.headers_template.items():
            api_key = self.api_key or ""
            api_secret = self.api_secret or ""
            # Use simple placeholder replacement to avoid str.format conflicts
            # when API keys contain braces (e.g., JWT payloads).
            headers[key] = (
                str(value)
                .replace("{api_key}", api_key)
                .replace("{api_secret}", api_secret)
            )
        return headers

    def _build_url(self, endpoint: str) -> str:
        if endpoint.startswith("http://") or endpoint.startswith("https://"):
            return endpoint
        return self.config.base_url.rstrip("/") + endpoint

    def _request(self, method: str, url: str, params: Optional[Dict[str, Any]] = None) -> Any:
        headers = self._headers()
        attempt = 0
        while True:
            try:
                response = requests.request(method, url, headers=headers, params=params, timeout=self.config.timeout_sec)
                if response.status_code >= 400:
                    raise requests.HTTPError(f"HTTP {response.status_code}: {response.text}")
                return response.json()
            except Exception as exc:
                attempt += 1
                if attempt > self.config.max_retries:
                    raise
                sleep_for = self.config.backoff_sec * (2 ** (attempt - 1))
                logger.warning("groww_request_retry", extra={"extra": {"attempt": attempt, "sleep": sleep_for, "error": str(exc)}})
                time.sleep(sleep_for)

    def get_symbols(self) -> List[str]:
        url = self._build_url(self.config.symbols_endpoint)
        if url.endswith(".csv"):
            response = requests.get(url, headers=self._headers(), timeout=self.config.timeout_sec)
            response.raise_for_status()
            return normalize_symbols_csv(response.text)
        payload = self._request("GET", url)
        return normalize_symbols_response(payload)

    def get_instruments(self) -> Optional[pd.DataFrame]:
        url = self._build_url(self.config.symbols_endpoint)
        if url.endswith(".csv"):
            response = requests.get(url, headers=self._headers(), timeout=self.config.timeout_sec)
            response.raise_for_status()
            return pd.read_csv(StringIO(response.text), low_memory=False)
        payload = self._request("GET", url)
        if isinstance(payload, list):
            return pd.DataFrame(payload)
        if isinstance(payload, dict):
            for key in ("data", "items", "symbols", "result"):
                if key in payload and isinstance(payload[key], list):
                    return pd.DataFrame(payload[key])
        return None

    def get_ohlcv(self, symbol: str, start: Optional[str], end: Optional[str]) -> pd.DataFrame:
        url = self._build_url(self.config.ohlcv_endpoint.format(symbol=symbol))
        params = dict(self.config.params)
        mapping = self.config.param_mapping
        if "{symbol}" not in self.config.ohlcv_endpoint:
            symbol_param = mapping.get("symbol", "symbol")
            params[symbol_param] = symbol
        if start:
            params[mapping.get("start", "start")] = start
        if end:
            params[mapping.get("end", "end")] = end
        payload = self._request("GET", url, params=params)
        return normalize_ohlcv_response(payload)


def normalize_symbols_response(payload: Any) -> List[str]:
    if isinstance(payload, list):
        return [str(item) for item in payload]
    if isinstance(payload, dict):
        for key in ("data", "symbols", "items", "result"):
            if key in payload:
                return normalize_symbols_response(payload[key])
    return []


def normalize_symbols_csv(text: str) -> List[str]:
    import csv
    from io import StringIO

    reader = csv.DictReader(StringIO(text))
    symbols: List[str] = []
    for row in reader:
        exchange = row.get("exchange")
        segment = row.get("segment")
        instrument_type = row.get("instrument_type")
        if exchange and exchange != "NSE":
            continue
        if segment and segment != "CASH":
            continue
        if instrument_type and instrument_type != "EQ":
            continue
        symbol = row.get("trading_symbol") or row.get("symbol") or row.get("tradingsymbol")
        if symbol:
            symbols.append(symbol)
    return symbols


def _find_candle_list(payload: Any) -> Optional[Iterable[Any]]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("candles", "data", "items", "bars", "prices", "ohlcv", "result", "payload"):
            if key in payload:
                found = _find_candle_list(payload[key])
                if found is not None:
                    return found
        for value in payload.values():
            found = _find_candle_list(value)
            if found is not None:
                return found
    return None


def _extract_field(item: Dict[str, Any], *keys: str) -> Optional[Any]:
    for key in keys:
        if key in item:
            return item[key]
    return None


def normalize_ohlcv_response(payload: Any) -> pd.DataFrame:
    candles = _find_candle_list(payload) or []
    rows = []
    for item in candles:
        if isinstance(item, dict):
            ts = _extract_field(item, "timestamp", "time", "t", "date")
            if ts is None:
                continue
            if isinstance(ts, str):
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            else:
                ts_val = float(ts)
                if ts_val > 1e12:
                    ts_val /= 1000.0
                dt = datetime.fromtimestamp(ts_val, tz=timezone.utc)
            row = {
                "date": dt,
                "open": _extract_field(item, "open", "o"),
                "high": _extract_field(item, "high", "h"),
                "low": _extract_field(item, "low", "l"),
                "close": _extract_field(item, "close", "c"),
                "volume": _extract_field(item, "volume", "v"),
            }
            rows.append(row)
        elif isinstance(item, (list, tuple)) and len(item) >= 6:
            ts = item[0]
            if isinstance(ts, str):
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            else:
                ts_val = float(ts)
                if ts_val > 1e12:
                    ts_val /= 1000.0
                dt = datetime.fromtimestamp(ts_val, tz=timezone.utc)
            rows.append({
                "date": dt,
                "open": item[1],
                "high": item[2],
                "low": item[3],
                "close": item[4],
                "volume": item[5],
            })
    frame = pd.DataFrame(rows)
    return frame
