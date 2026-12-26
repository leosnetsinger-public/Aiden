"""The two vault tools. The ADK agent and the MCP server both use these.

Their names, type hints and docstrings are what a model sees, so word them with care.
"""

import os
from typing import Any

from .vault import Vault


def _vault() -> Vault:
    root = os.environ.get("AIDEN_VAULT_DIR")
    if not root:
        raise ValueError("AIDEN_VAULT_DIR is not set. Add it to .env.")
    skipped = os.environ.get("AIDEN_VAULT_SKIP", "").split(",")
    return Vault(root, skipped_folders=[name.strip() for name in skipped if name.strip()])


def search_vault(query: str) -> dict[str, Any]:
    """Search the user's notes by key word.

    Args:
        query: Two to four key words, for example "terraform state locking".

    Returns:
        The best matching notes, each with its path and a few matching lines.
    """
    try:
        results = _vault().search(query)
    except (OSError, ValueError) as error:
        return {"status": "error", "message": str(error)}
    if not results:
        return {"status": "no_match", "message": f"No notes match '{query}'."}
    return {"status": "success", "results": results}


def read_note(note: str, start: int = 0) -> dict[str, Any]:
    """Read one note that search_vault returned.

    Args:
        note: The note's path, exactly as search_vault returned it.
        start: Where to begin. For a long note, pass next_start from the last read.

    Returns:
        The note's text. next_start is null when there is nothing more to read.
    """
    try:
        return {"status": "success", **_vault().read(note, start)}
    except (OSError, ValueError) as error:
        return {"status": "error", "message": str(error)}
