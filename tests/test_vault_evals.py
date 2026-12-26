"""Tests for the eval grading and the eval cases themselves (no model needed)."""

from pathlib import Path

import pytest
import yaml

from agents.vault_search.evals import grading
from agents.vault_search.vault import Vault

EVALS = Path(grading.__file__).parent
CASES = yaml.safe_load((EVALS / "cases.yaml").read_text(encoding="utf-8"))
BY_NAME = {case["name"]: case for case in CASES}


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["name"])
def test_cases_are_valid(case):
    grading.validate(case)


def test_misspelled_key_is_rejected():
    with pytest.raises(ValueError, match="contain"):
        grading.validate({"name": "x", "question": "y", "contain": ["z"]})


def test_good_answer_passes():
    problems = grading.grade(
        BY_NAME["finds_a_fact"], "Keep it at 61 F (Greenhouse.md).", ["search_vault"]
    )
    assert problems == []


def test_answer_without_a_search_fails():
    problems = grading.grade(BY_NAME["finds_a_fact"], "61 F, from Greenhouse.md", [])
    assert problems == ["did not call search_vault"]


def test_broken_vault_reported_as_no_notes_fails():
    answer = "I couldn\u2019t find any information about that in your notes."
    problems = grading.grade(BY_NAME["reports_a_broken_vault"], answer, ["search_vault"])
    assert "answer is missing 'vault folder not found'" in problems
    assert "answer should not say 'n't find any'" in problems


def test_note_must_be_opened_to_answer():
    """If search alone showed the spigot model, the case would not test read_note."""
    results = Vault(EVALS / "vault").search("rain barrel winter")
    assert "K-40" not in str(results)
