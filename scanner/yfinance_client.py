from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

import pandas as pd
import yfinance as yf


@dataclass
class YFinanceConfig:
    suffix: str
    interval: str
    auto_adjust: bool


class YFinanceClient:
    def __init__(self, config: YFinanceConfig) -> None:
        self.config = config

    def get_ohlcv(self, symbol: str, start: Optional[str], end: Optional[str]) -> pd.DataFrame:
        yf_symbol = self._symbol(symbol)
        start_date = self._to_date(start)
        end_date = self._to_date(end)
        if end_date:
            # yfinance end is exclusive; add 1 day to include end date.
            end_date = end_date + timedelta(days=1)
        frame = yf.download(
            yf_symbol,
            start=start_date,
            end=end_date,
            interval=self.config.interval,
            auto_adjust=self.config.auto_adjust,
            progress=False,
            threads=False,
        )
        if frame.empty:
            return frame
        frame = frame.reset_index().rename(
            columns={
                "Date": "date",
                "Open": "open",
                "High": "high",
                "Low": "low",
                "Close": "close",
                "Adj Close": "adj_close",
                "Volume": "volume",
            }
        )
        return frame

    def _symbol(self, symbol: str) -> str:
        suffix = self.config.suffix
        if suffix and not symbol.endswith(suffix):
            return f"{symbol}{suffix}"
        return symbol

    @staticmethod
    def _to_date(value: Optional[str]) -> Optional[datetime]:
        if not value:
            return None
        # Accept "YYYY-MM-DD" or "YYYY-MM-DD HH:MM:SS"
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return datetime.strptime(value.split(" ")[0], "%Y-%m-%d")
