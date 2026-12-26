"""Tests for the meaning index, using a tiny stand-in for the embedding model."""

import pytest

pytest.importorskip("chromadb", reason="needs requirements-agents.txt")

from agents.vault_search import semantic, tools  # noqa: E402
from agents.vault_search.vault import Vault  # noqa: E402

TOPICS = [("cold", "freeze", "winter"), ("heat", "boiler", "furnace")]


def embed(texts):
    """Give each text one number per topic, so related words land together."""
    return [
        [float(any(word in text.lower() for word in topic)) for topic in TOPICS] + [0.01]
        for text in texts
    ]


@pytest.fixture
def vault(tmp_path, monkeypatch):
    root = tmp_path / "vault"
    root.mkdir()
    (root / "Barrel.md").write_text("Drain it before the first freeze.", encoding="utf-8")
    (root / "Heating.md").write_text("The boiler is serviced in May.", encoding="utf-8")
    monkeypatch.setenv("AIDEN_VAULT_DIR", str(root))
    monkeypatch.setenv("AIDEN_VAULT_SKIP", "")
    monkeypatch.setenv("AIDEN_INDEX_DIR", str(tmp_path / "index"))
    monkeypatch.setattr(semantic, "default_embedding", lambda: embed)
    return Vault(root)


def notes(results):
    return [result["note"] for result in results]


def test_finds_a_note_that_shares_no_words_with_the_question(vault):
    semantic.SemanticIndex(vault).build()

    assert vault.search("cold weather") == []
    assert notes(tools.search_vault("cold weather")["results"]) == ["Barrel.md"]


def test_unrelated_question_is_still_no_match(vault):
    semantic.SemanticIndex(vault).build()
    assert tools.search_vault("tax forms")["status"] == "no_match"


def test_missing_index_falls_back_to_key_words_and_says_so(vault):
    response = tools.search_vault("boiler")
    assert notes(response["results"]) == ["Heating.md"]
    assert "not built" in response["warning"]
    assert "not built" in tools.search_vault("tax forms")["warning"]


def test_deleted_note_is_not_returned(vault):
    index = semantic.SemanticIndex(vault)
    index.build()
    (vault.root / "Barrel.md").unlink()
    assert index.search("winter") == []


def test_rebuild_replaces_the_old_index(vault):
    index = semantic.SemanticIndex(vault)
    assert index.build() == 2
    (vault.root / "Barrel.md").unlink()
    assert index.build() == 1
