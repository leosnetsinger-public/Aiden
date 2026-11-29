"""Configuration loading for AIDEN.

The shared config (config/aiden_config.yaml) is committed. A machine-specific
local config (config/aiden_config.local.yaml, gitignored) is merged over it, so
household details and server paths never go into git.
"""

import os
from pathlib import Path
from typing import Any

import yaml

CONFIG_PATH = Path("config/aiden_config.yaml")
LOCAL_CONFIG_PATH = Path("config/aiden_config.local.yaml")


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Return base updated recursively with override (dicts merged, other values replaced)."""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_config(
    path: Path | str = CONFIG_PATH,
    local_path: Path | str = LOCAL_CONFIG_PATH,
) -> dict[str, Any]:
    """Load the shared config, then apply the local config if it exists."""
    with open(path, "r") as f:
        config = yaml.safe_load(f) or {}
    if Path(local_path).exists():
        with open(local_path, "r") as f:
            config = deep_merge(config, yaml.safe_load(f) or {})
    return config


def resolve_data_dir(config: dict[str, Any]) -> Path:
    """Directory for databases, vector store and voice models.

    AIDEN_DATA_DIR wins over paths.data_dir in the config; the default is ./data.
    """
    data_dir = os.environ.get("AIDEN_DATA_DIR") or config.get("paths", {}).get("data_dir", "data")
    return Path(data_dir).expanduser()
