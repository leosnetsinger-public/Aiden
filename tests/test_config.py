"""Tests for config loading and the memory database (no GPU or services needed)."""

from pathlib import Path

import pytest
import yaml

from aiden.config import deep_merge, load_config, resolve_data_dir
from aiden.memory_db import MemoryDB

REPO = Path(__file__).resolve().parent.parent


def test_deep_merge_overrides_nested_keys_and_keeps_the_rest():
    base = {"household": {"default_user": "user", "rooms": {}}, "stt": {"device": "cuda"}}
    override = {"household": {"default_user": "alex", "rooms": {"office": "alex"}}}

    merged = deep_merge(base, override)

    assert merged["household"] == {"default_user": "alex", "rooms": {"office": "alex"}}
    assert merged["stt"] == {"device": "cuda"}
    assert base["household"]["default_user"] == "user"  # input not mutated


def test_load_config_applies_local_file(tmp_path):
    shared = tmp_path / "shared.yaml"
    local = tmp_path / "local.yaml"
    shared.write_text(yaml.safe_dump({"household": {"default_user": "user", "users": ["user"]}}))
    local.write_text(yaml.safe_dump({"household": {"default_user": "alex"}}))

    config = load_config(shared, local)

    assert config["household"] == {"default_user": "alex", "users": ["user"]}


def test_load_config_without_local_file(tmp_path):
    shared = tmp_path / "shared.yaml"
    shared.write_text(yaml.safe_dump({"paths": {"data_dir": "data"}}))

    assert load_config(shared, tmp_path / "missing.yaml") == {"paths": {"data_dir": "data"}}


def test_shared_config_contains_no_household_details():
    config = load_config(REPO / "config" / "aiden_config.yaml", REPO / "config" / "none.yaml")

    assert config["household"] == {"default_user": "user", "users": ["user"], "rooms": {}}


def test_shared_config_sets_ollama_timeout_and_keep_alive():
    config = load_config(REPO / "config" / "aiden_config.yaml", REPO / "config" / "none.yaml")

    assert config["ollama"]["timeout"] == 120
    assert config["ollama"]["keep_alive"] == "30m"


@pytest.mark.parametrize(
    ("env", "config", "expected"),
    [
        (None, {}, Path("data")),
        (None, {"paths": {"data_dir": "/srv/aiden"}}, Path("/srv/aiden")),
        ("/opt/aiden-data", {"paths": {"data_dir": "/srv/aiden"}}, Path("/opt/aiden-data")),
    ],
)
def test_resolve_data_dir(monkeypatch, env, config, expected):
    if env is None:
        monkeypatch.delenv("AIDEN_DATA_DIR", raising=False)
    else:
        monkeypatch.setenv("AIDEN_DATA_DIR", env)

    assert resolve_data_dir(config) == expected


def test_memory_db_round_trip(tmp_path):
    db = MemoryDB(tmp_path / "memory.db")
    db.add_user("alex")
    db.log_conversation("office", "alex", "what's the weather", "Sunny and warm.")
    db.add_fact("alex", "preference", "likes sunny weather")

    conversations = db.get_recent_conversations("alex")
    facts = db.get_facts("alex")

    assert [c["aiden_response"] for c in conversations] == ["Sunny and warm."]
    assert [f["fact_text"] for f in facts] == ["likes sunny weather"]


def test_memory_db_uses_aiden_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("AIDEN_DATA_DIR", str(tmp_path))

    MemoryDB()

    assert (tmp_path / "aiden_memory.db").exists()


def test_memory_db_search_filters_by_text_and_user(tmp_path):
    db = MemoryDB(tmp_path / "memory.db")
    db.log_conversation("office", "alex", "turn on the lights", "Done.")
    db.log_conversation("kitchen", "sam", "what's for dinner", "Pasta.")
    db.log_conversation("office", "sam", "lights off please", "Done.")

    assert [c["user_text"] for c in db.search_conversations(query="lights", user_name="sam")] == [
        "lights off please"
    ]
    assert len(db.search_conversations(query="lights")) == 2
    assert len(db.get_recent_conversations(limit=2)) == 2
