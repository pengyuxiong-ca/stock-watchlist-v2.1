"""Config validation: explicit stop slippage (EN-2) and the effective-sample floor (EV-2)."""

from pathlib import Path

import pytest
import yaml

from stockwatch.config import ConfigError, load_research_config

ROOT = Path(__file__).resolve().parents[1]
REPO_CONFIG = ROOT / "config" / "research.yml"


def _write(tmp_path, mutate):
    data = yaml.safe_load(REPO_CONFIG.read_text())
    mutate(data)
    path = tmp_path / "research.yml"
    path.write_text(yaml.safe_dump(data))
    return path


def test_repo_config_loads():
    cfg = load_research_config(REPO_CONFIG)
    assert cfg["model_version"] == "v2.1.1"
    assert cfg["scoring"]["weights_status"] == "PROVISIONAL"


def test_missing_stop_slippage_is_config_error(tmp_path):
    path = _write(tmp_path, lambda d: d["validation"].pop("stop_slippage_bps"))
    with pytest.raises(ConfigError, match="stop_slippage_bps"):
        load_research_config(path)


def test_null_stop_slippage_is_config_error(tmp_path):
    path = _write(tmp_path, lambda d: d["validation"].update(stop_slippage_bps=None))
    with pytest.raises(ConfigError, match="stop_slippage_bps"):
        load_research_config(path)


def test_explicit_zero_stop_slippage_is_allowed(tmp_path):
    path = _write(tmp_path, lambda d: d["validation"].update(stop_slippage_bps=0))
    assert load_research_config(path)["validation"]["stop_slippage_bps"] == 0


def test_min_effective_sample_below_20_rejected(tmp_path):
    path = _write(tmp_path, lambda d: d["forward_monitoring"].update(min_effective_sample=10))
    with pytest.raises(ConfigError, match="min_effective_sample"):
        load_research_config(path)


def test_min_effective_sample_at_floor_allowed(tmp_path):
    path = _write(tmp_path, lambda d: d["forward_monitoring"].update(min_effective_sample=20))
    assert load_research_config(path)["forward_monitoring"]["min_effective_sample"] == 20


def test_weights_must_sum_to_one(tmp_path):
    path = _write(tmp_path, lambda d: d["scoring"].update(quality_weight=0.5))
    with pytest.raises(ConfigError, match="weights"):
        load_research_config(path)


def test_empty_config_is_config_error(tmp_path):
    path = tmp_path / "research.yml"
    path.write_text("")
    with pytest.raises(ConfigError):
        load_research_config(path)


def test_non_numeric_min_effective_sample_is_config_error(tmp_path):
    path = _write(tmp_path, lambda d: d["forward_monitoring"].update(min_effective_sample="thirty"))
    with pytest.raises(ConfigError, match="min_effective_sample"):
        load_research_config(path)
