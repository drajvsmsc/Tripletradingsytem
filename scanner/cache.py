from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd


@dataclass
class CacheEntry:
    path: Path
    updated_at: datetime


class FileCache:
    def __init__(self, root: str, ttl_minutes: int = 60) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.ttl = timedelta(minutes=ttl_minutes)

    def _key_path(self, key: str, extension: str) -> Path:
        safe = key.replace("/", "_")
        return self.root / f"{safe}.{extension}"

    def is_fresh(self, key: str) -> bool:
        path = self._key_path(key, "parquet")
        if not path.exists():
            path = self._key_path(key, "csv")
        if not path.exists():
            return False
        mtime = datetime.fromtimestamp(path.stat().st_mtime)
        return datetime.utcnow() - mtime <= self.ttl

    def load(self, key: str) -> Optional[pd.DataFrame]:
        parquet_path = self._key_path(key, "parquet")
        if parquet_path.exists():
            try:
                return pd.read_parquet(parquet_path)
            except Exception:
                pass
        csv_path = self._key_path(key, "csv")
        if csv_path.exists():
            return pd.read_csv(csv_path)
        return None

    def save(self, key: str, frame: pd.DataFrame) -> CacheEntry:
        parquet_path = self._key_path(key, "parquet")
        try:
            frame.to_parquet(parquet_path, index=False)
            path = parquet_path
        except Exception:
            csv_path = self._key_path(key, "csv")
            frame.to_csv(csv_path, index=False)
            path = csv_path
        return CacheEntry(path=path, updated_at=datetime.utcnow())
