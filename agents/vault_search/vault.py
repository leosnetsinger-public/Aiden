"""Read-only search over a folder of Markdown notes, such as an Obsidian vault.

This module has no ADK dependency, so it can be tested without a model.
"""

import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

MAX_RESULTS = 5
MAX_SNIPPETS = 3
MAX_SNIPPET_CHARS = 240
MAX_NOTE_CHARS = 6000
NAME_WEIGHT = 5
STOP_WORDS = {
    "a", "about", "an", "and", "are", "did", "do", "does", "for", "from", "have", "how",
    "i", "in", "is", "it", "me", "my", "note", "notes", "of", "on", "or", "say", "the",
    "to", "was", "what", "when", "where", "which", "who", "with",
}


class Vault:
    """A folder of notes that can be searched and read, never written."""

    def __init__(self, root: Path | str, skipped_folders: Iterable[str] = ()) -> None:
        self.root = Path(root).expanduser().resolve()
        if not self.root.is_dir():
            raise ValueError(f"Vault folder not found: {self.root}")
        self.skipped_folders = set(skipped_folders)

    def search(self, query: str) -> list[dict[str, Any]]:
        """Return the notes that best match the words in query, best first."""
        words = _search_words(query)
        if not words:
            return []

        patterns = [re.compile(rf"\b{re.escape(word)}") for word in words]
        matches = []
        for path in self._note_paths():
            text = path.read_text(encoding="utf-8", errors="replace")
            score = _score(path.stem.lower(), text.lower(), patterns)
            if score > (0, 0):
                matches.append((score, path, text))

        matches.sort(key=lambda match: match[0], reverse=True)
        return [
            {"note": self._relative(path), "snippets": _snippets(text, patterns)}
            for _, path, text in matches[:MAX_RESULTS]
        ]

    def read(self, note: str, start: int = 0) -> dict[str, Any]:
        """Return up to MAX_NOTE_CHARS of one note, beginning at character start."""
        path = (self.root / note).resolve()
        if not self._is_readable(path):
            raise ValueError(f"No readable note at '{note}'. Use a path returned by search.")

        text = path.read_text(encoding="utf-8", errors="replace")
        start = max(start, 0)
        end = start + MAX_NOTE_CHARS
        return {
            "note": self._relative(path),
            "text": text[start:end],
            "next_start": end if end < len(text) else None,
        }

    def notes(self) -> Iterator[tuple[str, str]]:
        """Yield the path and text of every readable note."""
        for path in self._note_paths():
            yield self._relative(path), path.read_text(encoding="utf-8", errors="replace")

    def has(self, note: str) -> bool:
        """Say whether a note exists and may be read."""
        return self._is_readable((self.root / note).resolve())

    def _note_paths(self) -> list[Path]:
        paths = sorted(self.root.rglob("*.md"))
        return [path for path in paths if self._is_readable(path.resolve())]

    def _is_readable(self, path: Path) -> bool:
        """Allow only Markdown files inside the vault, outside hidden and skipped folders."""
        if not path.is_relative_to(self.root) or path.suffix != ".md" or not path.is_file():
            return False
        parts = path.relative_to(self.root).parts
        return not any(part.startswith(".") or part in self.skipped_folders for part in parts)

    def _relative(self, path: Path) -> str:
        return path.resolve().relative_to(self.root).as_posix()


def _search_words(query: str) -> list[str]:
    words = re.findall(r"\w+", query.lower())
    return [word for word in dict.fromkeys(words) if word not in STOP_WORDS]


def _score(name: str, text: str, patterns: list[re.Pattern[str]]) -> tuple[int, int]:
    """Rank by how many different words match, then by where and how often they do."""
    words_matched = 0
    weight = 0
    for pattern in patterns:
        in_name = bool(pattern.search(name))
        in_text = len(pattern.findall(text))
        if in_name or in_text:
            words_matched += 1
            weight += NAME_WEIGHT * in_name + min(in_text, NAME_WEIGHT)
    return words_matched, weight


def _snippets(text: str, patterns: list[re.Pattern[str]]) -> list[str]:
    """Return the lines that match the most words, in the order they appear."""
    scored = []
    for number, line in enumerate(text.splitlines()):
        hits = sum(bool(pattern.search(line.lower())) for pattern in patterns)
        if hits:
            scored.append((-hits, number, line.strip()[:MAX_SNIPPET_CHARS]))
    best = sorted(scored)[:MAX_SNIPPETS]
    return [line for _, _, line in sorted(best, key=lambda item: item[1])]
