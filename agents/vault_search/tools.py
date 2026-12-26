"""The two vault tools. The ADK agent and the MCP server both use these.

Their names, type hints and docstrings are what a model sees, so word them with care.
"""

import os
from typing import Any

from .hybrid import merge
from .semantic import SemanticIndex
from .vault import MAX_RESULTS, Vault


def open_vault() -> Vault:
    """Open the vault that the environment settings point at."""
    root = os.environ.get("AIDEN_VAULT_DIR")
    if not root:
        raise ValueError("AIDEN_VAULT_DIR is not set. Add it to .env.")
    skipped = os.environ.get("AIDEN_VAULT_SKIP", "").split(",")
    return Vault(root, skipped_folders=[name.strip() for name in skipped if name.strip()])


def search_vault(query: str) -> dict[str, Any]:
    """Search the user's notes by key word and by meaning.

    Args:
        query: Two to four key words, for example "terraform state locking".

    Returns:
        The best matching notes, each with its path and a few matching lines.
    """
    try:
        vault = open_vault()
        by_word = vault.search(query)
        by_meaning = SemanticIndex(vault).search(query)
    except (OSError, ValueError) as error:
        return {"status": "error", "message": str(error)}

    results = merge(by_word, by_meaning or [], limit=MAX_RESULTS)
    if results:
        response = {"status": "success", "results": results}
    else:
        response = {"status": "no_match", "message": f"No notes match '{query}'."}
    if by_meaning is None:
        response["warning"] = "Searched by key word only: the meaning index is not built."
    return response


def read_note(note: str, start: int = 0) -> dict[str, Any]:
    """Read one note that search_vault returned.

    Args:
        note: The note's path, exactly as search_vault returned it.
        start: Where to begin. For a long note, pass next_start from the last read.

    Returns:
        The note's text. next_start is null when there is nothing more to read.
    """
    try:
        return {"status": "success", **open_vault().read(note, start)}
    except (OSError, ValueError) as error:
        return {"status": "error", "message": str(error)}
