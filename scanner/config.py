from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import yaml


@dataclass
class Config:
    raw: Dict[str, Any]
    path: Path

    def get(self, key: str, default: Any = None) -> Any:
        parts = key.split(".")
        current: Any = self.raw
        for part in parts:
            if not isinstance(current, dict) or part not in current:
                return default
            current = current[part]
        return current

    def set(self, key: str, value: Any) -> None:
        parts = key.split(".")
        current = self.raw
        for part in parts[:-1]:
            if part not in current or not isinstance(current[part], dict):
                current[part] = {}
            current = current[part]
        current[parts[-1]] = value


ENV_OVERRIDES = {
    "SCANNER_OUTPUT_DIR": "app.output_dir",
    "SCANNER_CACHE_DIR": "app.cache_dir",
    "SCANNER_DATA_DIR": "app.data_dir",
    "SCANNER_LOG_LEVEL": "app.log_level",
    "SCANNER_MODE": "app.mode",
    "SCANNER_UNIVERSE": "universe.default",
    "SCANNER_ASOF": "app.asof",
    "GROWW_BASE_URL": "groww.base_url",
    "GROWW_SYMBOLS_ENDPOINT": "groww.endpoints.symbols",
    "GROWW_OHLCV_ENDPOINT": "groww.endpoints.ohlcv",
}


def load_config(path: Optional[str] = None) -> Config:
    cfg_path = Path(path or os.environ.get("SCANNER_CONFIG", "config.yaml")).expanduser()
    if not cfg_path.is_absolute():
        cfg_path = Path.cwd() / cfg_path
    raw = yaml.safe_load(cfg_path.read_text())
    config = Config(raw=raw, path=cfg_path)
    apply_env_overrides(config)
    resolve_paths(config)
    return config


def apply_env_overrides(config: Config) -> None:
    for env_key, config_key in ENV_OVERRIDES.items():
        if env_key in os.environ:
            config.set(config_key, os.environ[env_key])


def resolve_paths(config: Config) -> None:
    base_dir = config.path.parent
    for key in ("app.data_dir", "app.cache_dir", "app.output_dir"):
        value = config.get(key)
        if not value:
            continue
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = (base_dir / path).resolve()
        config.set(key, str(path))
