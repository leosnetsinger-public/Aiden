"""Checks the vault MCP server without a model: lists its tools, then runs one search.

From the repository root:
    python -m scripts.try_vault_server "wake word"
"""

import asyncio
import sys

from mcp import StdioServerParameters
from mcp.client.client import Client

SERVER = StdioServerParameters(
    command=sys.executable, args=["-m", "agents.vault_search.mcp_server"]
)


async def main(query: str) -> None:
    async with Client(SERVER) as client:
        print("Tools the server offers:")
        for tool in (await client.list_tools()).tools:
            print(f"  {tool.name}: {tool.description.strip().splitlines()[0]}")

        print(f"\nsearch_vault({query!r}) returned:")
        result = await client.call_tool("search_vault", {"query": query})
        for part in result.content:
            print(part.text)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit('Usage: python -m scripts.try_vault_server "key words"')
    asyncio.run(main(sys.argv[1]))
