"""Cuts notes into pieces small enough to search by meaning."""

MAX_CHARS = 800  # the embedding model ignores text past roughly 1,000 characters


def split_by_heading(text: str) -> list[tuple[str, str]]:
    """Return (heading, body) pairs, one for each section of the note."""
    sections = []
    heading, lines, in_code = "", [], False
    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code  # inside a code block, "# ..." is a comment
        if line.startswith(("# ", "## ", "### ", "#### ")) and not in_code:
            sections.append((heading, "\n".join(lines).strip()))
            heading, lines = line.lstrip("# "), []
        else:
            lines.append(line)
    sections.append((heading, "\n".join(lines).strip()))
    return [(heading, body) for heading, body in sections if body]


def split_by_size(body: str) -> list[str]:
    """Cut a long section between lines, so no line is split in half."""
    pieces = [""]
    for line in body.splitlines():
        if pieces[-1] and len(pieces[-1]) + len(line) > MAX_CHARS:
            pieces.append("")
        pieces[-1] += line + "\n"
    return [piece.strip() for piece in pieces]


def chunk_note(name: str, text: str) -> list[str]:
    """Cut a note into chunks, each labelled with the note and heading it came from."""
    if text.startswith("---\n") and "\n---\n" in text:
        text = text.split("\n---\n", 1)[1]  # drop the settings block at the top
    chunks = []
    for heading, body in split_by_heading(text):
        for piece in split_by_size(body):
            chunks.append(f"{name} > {heading}\n{piece}")
    return chunks
