"""Search by meaning: stores each chunk of the vault in ChromaDB with its embedding.

The index is a snapshot. Rebuild it after the notes change:
    python -m agents.vault_search.semantic
"""

import hashlib
import os
from collections.abc import Callable, Sequence
from functools import cache
from pathlib import Path
from typing import Any

import chromadb
from chromadb.errors import NotFoundError
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

from .chunking import chunk_note
from .vault import Vault

MAX_CHUNKS = 10
MIN_SIMILARITY = 0.25  # below this, a chunk is only the least bad match
BATCH = 100


@cache
def default_embedding() -> DefaultEmbeddingFunction:
    """Load all-MiniLM-L6-v2 once. It runs on this computer."""
    return DefaultEmbeddingFunction()


class SemanticIndex:
    """The stored chunks of one vault. Each vault gets a collection of its own."""

    def __init__(self, vault: Vault, embed: Callable[[Sequence[str]], Any] | None = None) -> None:
        # The index holds note text, so it lives outside the repository.
        default_folder = Path.home() / ".aiden" / "vault-index"
        folder = Path(os.environ.get("AIDEN_INDEX_DIR") or default_folder).expanduser()
        self.vault = vault
        self.embed = embed or default_embedding()
        self.name = "vault-" + hashlib.sha256(str(vault.root).encode()).hexdigest()[:16]
        self.client = chromadb.PersistentClient(path=str(folder))

    def build(self) -> int:
        """Replace the collection with the vault as it is now. Return the chunk count."""
        try:
            self.client.delete_collection(self.name)
        except NotFoundError:
            pass  # first build
        collection = self.client.create_collection(
            self.name, configuration={"hnsw": {"space": "cosine"}}, embedding_function=None
        )
        rows = [
            (f"{note}#{number}", note, chunk)
            for note, text in self.vault.notes()
            for number, chunk in enumerate(chunk_note(Path(note).stem, text))
        ]
        for start in range(0, len(rows), BATCH):
            ids, notes, chunks = zip(*rows[start : start + BATCH])
            collection.add(
                ids=list(ids),
                documents=list(chunks),
                metadatas=[{"note": note} for note in notes],
                embeddings=self.embed(list(chunks)),
            )
        return len(rows)

    def search(self, query: str) -> list[dict[str, Any]] | None:
        """Return notes nearest in meaning, best first, or None if there is no index."""
        try:
            collection = self.client.get_collection(self.name, embedding_function=None)
        except NotFoundError:
            return None
        found = collection.query(query_embeddings=self.embed([query]), n_results=MAX_CHUNKS)

        best_chunk: dict[str, str] = {}
        for chunk, source, distance in zip(
            found["documents"][0], found["metadatas"][0], found["distances"][0]
        ):
            note = source["note"]
            if 1 - distance < MIN_SIMILARITY or note in best_chunk:
                continue
            if self.vault.has(note):  # it may have been deleted since the last build
                best_chunk[note] = chunk
        return [{"note": note, "snippets": [chunk]} for note, chunk in best_chunk.items()]


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).parent / ".env")
    from .tools import open_vault

    print("Building the index. This can take a few minutes.")
    print(f"Stored {SemanticIndex(open_vault()).build()} chunks.")
