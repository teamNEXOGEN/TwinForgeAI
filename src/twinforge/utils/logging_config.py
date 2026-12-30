"""Structured logging setup for TwinForgeAI."""

from __future__ import annotations

import logging
import logging.config
from pathlib import Path
from typing import Any

import yaml


DEFAULT_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"


def configure_logging(
    level: str | int = "INFO",
    log_file: str | Path | None = None,
    yaml_config: str | Path | None = None,
) -> logging.Logger:
    """Configure root logging from an optional YAML config or standard console/file handlers."""
    if yaml_config is not None:
        cfg_path = Path(yaml_config)
        if cfg_path.exists():
            config_dict: dict[str, Any] = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
            logging.config.dictConfig(config_dict)
            return logging.getLogger("twinforge")

    root = logging.getLogger("twinforge")
    numeric_level = logging.getLevelName(level) if isinstance(level, str) else int(level)
    root.setLevel(numeric_level)

    for handler in list(root.handlers):
        root.removeHandler(handler)

    formatter = logging.Formatter(DEFAULT_FORMAT)
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    root.addHandler(stream_handler)

    if log_file is not None:
        file_path = Path(log_file)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(file_path, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    root.propagate = False
    return root


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced TwinForgeAI logger."""
    if name.startswith("twinforge"):
        return logging.getLogger(name)
    return logging.getLogger(f"twinforge.{name}")
