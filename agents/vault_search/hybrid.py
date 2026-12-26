"""Merges keyword and meaning results into one ranking."""

from typing import Any

RANK_OFFSET = 60  # the usual value; stops first place from outweighing everything else


def merge(*rankings: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Combine rankings with reciprocal rank fusion.

    Each search scores in its own units, so scores cannot be compared. Positions can:
    a note earns 1 / (60 + position) from each list it is in, and the totals decide.
    """
    points: dict[str, float] = {}
    snippets: dict[str, list[str]] = {}
    for ranking in rankings:
        for position, result in enumerate(ranking, start=1):
            note = result["note"]
            points[note] = points.get(note, 0) + 1 / (RANK_OFFSET + position)
            snippets.setdefault(note, []).extend(result["snippets"])
    best = sorted(points, key=lambda note: points[note], reverse=True)[:limit]
    return [{"note": note, "snippets": snippets[note]} for note in best]
