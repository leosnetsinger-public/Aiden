"""Starts the real MCP server and talks to it as a client would (no model needed)."""

import asyncio
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp", reason="needs requirements-agents.txt")

from mcp import StdioServerParameters  # noqa: E402
from mcp.client.client import Client  # noqa: E402

ROOT = Path(__file__).parent.parent
SAMPLE_VAULT = ROOT / "agents" / "vault_search" / "evals" / "vault"


def talk_to_server(vault_dir, conversation, index_dir="/tmp/aiden-test-no-index"):
    """Start the server on vault_dir and run one conversation with it."""

    async def run():
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "agents.vault_search.mcp_server"],
            env={"AIDEN_VAULT_DIR": str(vault_dir), "AIDEN_VAULT_SKIP": "", "AIDEN_INDEX_DIR": index_dir},
            cwd=ROOT,
        )
        async with Client(server) as client:
            return await conversation(client)

    return asyncio.run(run())


def test_offers_only_the_two_read_only_tools():
    async def conversation(client):
        return (await client.list_tools()).tools

    tools = talk_to_server(SAMPLE_VAULT, conversation)

    assert {tool.name for tool in tools} == {"search_vault", "read_note"}
    assert all(tool.annotations.read_only_hint for tool in tools)
    assert all(tool.description for tool in tools)


def test_search_then_read():
    async def conversation(client):
        found = await client.call_tool("search_vault", {"query": "rain barrel"})
        note = found.structured_content["results"][0]["note"]
        return await client.call_tool("read_note", {"note": note})

    result = talk_to_server(SAMPLE_VAULT, conversation)

    assert result.structured_content["status"] == "success"
    assert "K-40" in result.structured_content["text"]


def test_cannot_read_outside_the_vault():
    async def conversation(client):
        return await client.call_tool("read_note", {"note": "../cases.yaml"})

    result = talk_to_server(SAMPLE_VAULT, conversation)

    assert result.structured_content["status"] == "error"


def test_missing_vault_is_reported(tmp_path):
    async def conversation(client):
        return await client.call_tool("search_vault", {"query": "anything"})

    result = talk_to_server(tmp_path / "nope", conversation)

    assert "Vault folder not found" in result.structured_content["message"]
