"""Runs the eval cases against the real model and prints a pass or fail for each.

From the repository root:
    python -m agents.vault_search.evals.run
    python -m agents.vault_search.evals.run --case reports_a_broken_vault --runs 1
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

HERE = Path(__file__).parent
load_dotenv(HERE.parent / ".env")  # before the agent import, which reads the settings

from google.adk.runners import InMemoryRunner  # noqa: E402
from google.genai import types  # noqa: E402
from litellm.exceptions import APIConnectionError  # noqa: E402

from ..agent import MODEL, OLLAMA_URL, root_agent  # noqa: E402
from ..semantic import SemanticIndex  # noqa: E402
from ..vault import Vault  # noqa: E402
from .grading import grade, validate  # noqa: E402

VAULTS = {"sample": HERE / "vault", "missing": HERE / "no-such-vault"}


async def ask(question: str) -> tuple[str, list[str]]:
    """Ask one question in a fresh session. Return the answer and the tools called."""
    runner = InMemoryRunner(agent=root_agent)
    session = await runner.session_service.create_session(
        app_name=runner.app_name, user_id="eval"
    )
    message = types.Content(role="user", parts=[types.Part(text=question)])
    answer = ""
    tools_called = []
    async for event in runner.run_async(
        user_id="eval", session_id=session.id, new_message=message
    ):
        tools_called += [call.name for call in event.get_function_calls()]
        if event.is_final_response() and event.content:
            answer = "".join(part.text or "" for part in event.content.parts or [])
    return answer, tools_called


async def run_case(case: dict[str, Any], runs: int) -> bool:
    """Run one case several times, because a model does not answer the same way twice."""
    os.environ["AIDEN_VAULT_DIR"] = str(VAULTS[case.get("vault", "sample")])
    os.environ["AIDEN_VAULT_SKIP"] = ""

    failures = []
    for _ in range(runs):
        answer, tools_called = await ask(case["question"])
        problems = grade(case, answer, tools_called)
        if problems:
            failures.append((problems, answer, tools_called))

    print(f"{'FAIL' if failures else 'PASS'}  {case['name']}  ({runs - len(failures)}/{runs})")
    for problems, answer, tools_called in failures:
        print(f"      why:    {'; '.join(problems)}")
        print(f"      tools:  {', '.join(tools_called) or 'none'}")
        print(f"      answer: {' '.join(answer.split())}")
    return not failures


async def main() -> int:
    parser = argparse.ArgumentParser(description="Run the vault search evals.")
    parser.add_argument("--runs", type=int, default=3, help="times to ask each question")
    parser.add_argument("--case", help="run only the case with this name")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be at least 1")

    cases = yaml.safe_load((HERE / "cases.yaml").read_text(encoding="utf-8"))
    for case in cases:
        validate(case)
    if args.case:
        cases = [case for case in cases if case["name"] == args.case]
        if not cases:
            parser.error(f"no case named '{args.case}'")

    SemanticIndex(Vault(VAULTS["sample"])).build()
    print(f"Model: {MODEL}, {args.runs} run(s) per case\n")
    try:
        passed = [await run_case(case, args.runs) for case in cases]
    except APIConnectionError:
        print(f"Could not reach Ollama at {OLLAMA_URL}. Nothing was graded.")
        return 2
    print(f"\n{sum(passed)} of {len(passed)} cases passed")
    return 0 if all(passed) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
