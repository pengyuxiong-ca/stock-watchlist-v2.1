"""Load and validate ``config/research.yml`` (DECISIONS EN-2, EV-2, SC-1)."""

from __future__ import annotations

import math
from pathlib import Path

import yaml

MIN_EFFECTIVE_SAMPLE_FLOOR = 20


class ConfigError(ValueError):
    """The research configuration violates a v2.1.1 rule."""


def load_research_config(path: Path) -> dict:
    cfg = yaml.safe_load(Path(path).read_text())
    _validate(cfg)
    return cfg


def _validate(cfg: dict) -> None:
    if not isinstance(cfg, dict):
        raise ConfigError("research config is empty or not a mapping")
    validation = cfg.get("validation", {})
    if validation.get("stop_slippage_bps") is None:
        raise ConfigError("validation.stop_slippage_bps must be set explicitly (0 is allowed)")

    floor = cfg.get("forward_monitoring", {}).get("min_effective_sample")
    if isinstance(floor, bool) or not isinstance(floor, int) or floor < MIN_EFFECTIVE_SAMPLE_FLOOR:
        raise ConfigError(
            f"forward_monitoring.min_effective_sample must be >= {MIN_EFFECTIVE_SAMPLE_FLOOR}, got {floor}"
        )

    scoring = cfg.get("scoring", {})
    total = sum(scoring.get(k, 0) for k in ("quality_weight", "price_momentum_weight", "valuation_weight"))
    if not math.isclose(total, 1.0, abs_tol=1e-9):
        raise ConfigError(f"scoring weights must sum to 1.0, got {total}")
