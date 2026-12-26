"""Tests for the vault search used by the ADK agent (no model needed)."""

import pytest

from agents.vault_search.vault import MAX_NOTE_CHARS, Vault


@pytest.fixture
def vault(tmp_path):
    root = tmp_path / "vault"
    notes = {
        "Home.md": "Links to every topic, including Terraform.",
        "Reference/Terraform - State.md": "# State\nLocking stops two applies at once.\n",
        "Reference/Shrimp.md": "Keep the water at 82 F.",
        "Archive/Old Terraform.md": "Old state locking notes.",
        ".obsidian/plugin.md": "terraform state locking",
    }
    for name, text in notes.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (tmp_path / "secret.md").write_text("terraform secret", encoding="utf-8")
    return Vault(root, skipped_folders=["Archive"])


def test_search_ranks_best_match_first_and_skips_excluded_folders(vault):
    results = vault.search("What do my notes say about terraform state locking?")

    assert [result["note"] for result in results] == ["Reference/Terraform - State.md", "Home.md"]
    assert "Locking stops two applies at once." in results[0]["snippets"]


def test_search_without_a_match_returns_nothing(vault):
    assert vault.search("kubernetes") == []
    assert vault.search("what is the") == []


def test_read_returns_long_notes_in_parts(vault):
    (vault.root / "Long.md").write_text("a" * MAX_NOTE_CHARS + "end", encoding="utf-8")

    first = vault.read("Long.md")
    second = vault.read("Long.md", start=first["next_start"])

    assert second["text"] == "end"
    assert second["next_start"] is None


@pytest.mark.parametrize(
    "note", ["../secret.md", "Archive/Old Terraform.md", ".obsidian/plugin.md", "Missing.md"]
)
def test_read_refuses_notes_it_should_not_open(vault, note):
    with pytest.raises(ValueError):
        vault.read(note)


def test_symlink_out_of_the_vault_is_not_followed(vault):
    (vault.root / "Link.md").symlink_to(vault.root.parent / "secret.md")

    assert "Link.md" not in [result["note"] for result in vault.search("secret")]
    with pytest.raises(ValueError):
        vault.read("Link.md")


def test_missing_vault_folder_is_reported(tmp_path):
    with pytest.raises(ValueError):
        Vault(tmp_path / "nope")
