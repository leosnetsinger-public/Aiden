"""Checks an agent's answer against an eval case. Needs no model, so it is unit tested."""

from typing import Any

CASE_KEYS = {
    "name", "question", "vault", "tools", "contains", "contains_any", "excludes",
}


def validate(case: dict[str, Any]) -> None:
    """Reject a misspelled key, which would otherwise turn a check off silently."""
    unknown = set(case) - CASE_KEYS
    if unknown:
        raise ValueError(f"Unknown keys in case {case.get('name')}: {sorted(unknown)}")
    if not {"name", "question"} <= set(case):
        raise ValueError(f"A case needs a name and a question: {case}")


def grade(case: dict[str, Any], answer: str, tools_called: list[str]) -> list[str]:
    """Return what is wrong with the answer. An empty list means it passed."""
    text = answer.lower().replace("\u2019", "'")
    problems = []

    for tool in case.get("tools", []):
        if tool not in tools_called:
            problems.append(f"did not call {tool}")
    for expected in case.get("contains", []):
        if expected.lower() not in text:
            problems.append(f"answer is missing '{expected}'")
    options = case.get("contains_any", [])
    if options and not any(option.lower() in text for option in options):
        problems.append("answer has none of the expected phrases")
    for banned in case.get("excludes", []):
        if banned.lower() in text:
            problems.append(f"answer should not say '{banned}'")
    return problems
