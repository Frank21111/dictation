import tomllib
from pathlib import Path

import pytest

from dictado import config
from dictado.config import ConfigError, parse

ROOT = Path(__file__).resolve().parent.parent


def test_defaults_when_empty():
    assert parse({}) == config.Config()


def test_overrides_and_int_to_float():
    cfg = parse({"audio": {"end_pause_ms": 900, "noise_factor": 3}, "prompts": {"fr": "Bonjour"}})
    assert cfg.audio.end_pause_ms == 900
    assert cfg.audio.noise_factor == 3.0
    assert cfg.prompts["fr"] == "Bonjour"
    assert "es" in cfg.prompts  # defaults kept


def test_unknown_key_suggests_the_right_one():
    with pytest.raises(ConfigError, match="did you mean 'end_pause_ms'"):
        parse({"audio": {"end_pause": 900}})


def test_unknown_section():
    with pytest.raises(ConfigError, match="did you mean 'audio'"):
        parse({"audoi": {}})


def test_wrong_type():
    with pytest.raises(ConfigError, match="must be int"):
        parse({"audio": {"end_pause_ms": "long"}})
    with pytest.raises(ConfigError, match="must be int"):
        parse({"model": {"beam_size": True}})


def test_example_file_is_up_to_date():
    """config.example.toml is generated; run `make config-example` if this fails."""
    assert (ROOT / "config.example.toml").read_text() == config.render_example()


def test_example_file_parses_to_defaults():
    assert parse(tomllib.loads(config.render_example())) == config.Config()
