"""Tests for chunking and for merging the two searches (no model or database needed)."""

from agents.vault_search.chunking import MAX_CHARS, chunk_note
from agents.vault_search.hybrid import merge


def result(note, snippet="text"):
    return {"note": note, "snippets": [snippet]}


def test_chunks_follow_headings_and_carry_a_label():
    text = "---\ntype: project\n---\n# Pump\nIntro.\n\n## Parts\nSeal kit.\n"
    assert chunk_note("Pump", text) == ["Pump > Pump\nIntro.", "Pump > Parts\nSeal kit."]


def test_comment_in_a_code_block_is_not_a_heading():
    text = "## Setup\n```bash\n# install it\nmake install\n```\n"
    assert len(chunk_note("Tool", text)) == 1


def test_long_section_is_cut_between_lines():
    lines = [f"Line {number} " + "x" * 90 for number in range(30)]
    chunks = chunk_note("Long", "## Log\n" + "\n".join(lines))

    assert len(chunks) > 1
    assert all(len(chunk) < MAX_CHARS + 150 for chunk in chunks)
    assert [line for chunk in chunks for line in chunk.splitlines()[1:]] == lines


def test_unclosed_settings_block_does_not_break_chunking():
    assert chunk_note("Odd", "---\nno end") == ["Odd > \n---\nno end"]


def test_note_in_both_lists_beats_first_place_in_one():
    merged = merge([result("a"), result("b")], [result("c"), result("b")], limit=3)
    assert merged[0]["note"] == "b"


def test_merge_keeps_snippets_from_both_and_respects_the_limit():
    merged = merge([result("a", "word")], [result("a", "meaning"), result("b")], limit=1)
    assert merged == [{"note": "a", "snippets": ["word", "meaning"]}]
