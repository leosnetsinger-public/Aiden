"""
Worked example 1: a tiny agent loop, written by hand.

This runs on the AIDEN server against your local Ollama model. No cloud and no cost.

What it shows: the agent loop that ADK will later do for you.
  1. Send the question plus a list of tools to the model.
  2. If the model asks for a tool, run it in Python.
  3. Send the tool's result back to the model.
  4. Repeat until the model answers in plain text.

Setup (on the AIDEN server):
    python -m pip install ollama
    ollama list          # check the exact name of your model, then set MODEL below
    python agent_loop.py

If your model ignores the tools, it may not support tool calling in Ollama.
Try a model that does, for example:  ollama pull qwen3:8b
"""

from datetime import datetime
from pathlib import Path

import ollama

MODEL = "gemma4:12b"         # change to the name `ollama list` shows
NOTES_FOLDER = Path("notes")  # the only folder the read tool is allowed to read


# ---------------------------------------------------------------------------
# Tools: ordinary Python functions.
# The Ollama library reads each function's name, type hints and docstring and
# turns them into a tool description for the model. So the docstring matters:
# it's how the model decides when to use the tool.
# ---------------------------------------------------------------------------

def get_current_time() -> str:
    """Get the current local date and time."""
    return datetime.now().strftime("%A %B %d, %Y %I:%M %p")


def read_note(file_name: str) -> str:
    """Read a text note from the notes folder.

    Args:
        file_name: The note's file name, for example "shopping.txt".
    """
    path = (NOTES_FOLDER / file_name).resolve()
    # Guardrail: refuse anything outside the notes folder (e.g. "../secrets.txt").
    if NOTES_FOLDER.resolve() not in path.parents:
        return "Error: that file is outside the notes folder."
    if not path.exists():
        return f"Error: no note called {file_name}."
    return path.read_text()[:2000]  # guardrail: cap how much text goes back


# A dictionary from tool name to function, so we can run whichever one the model picks.
TOOLS = {
    "get_current_time": get_current_time,
    "read_note": read_note,
}


def run_agent(question: str) -> str:
    # The conversation so far. Every message is a dict with a role and content.
    messages = [
        {"role": "system", "content": "You are AIDEN, a helpful home assistant. Use tools when they help."},
        {"role": "user", "content": question},
    ]

    for step in range(5):  # guardrail: never loop forever
        response = ollama.chat(
            model=MODEL,
            messages=messages,
            tools=list(TOOLS.values()),
        )
        reply = response.message
        messages.append(reply)  # keep the model's turn in the history

        # No tool requested: the model has answered, so we're done.
        if not reply.tool_calls:
            return reply.content

        # The model asked for one or more tools. Run each one.
        for call in reply.tool_calls:
            name = call.function.name
            args = call.function.arguments  # already a dict, e.g. {"file_name": "x.txt"}
            print(f"  [step {step + 1}] model called {name}({args})")

            function = TOOLS.get(name)
            if function is None:
                result = f"Error: unknown tool {name}."
            else:
                result = function(**args)  # ** unpacks the dict into named arguments

            # Send the result back so the model can use it on the next pass.
            messages.append({"role": "tool", "content": str(result), "tool_name": name})

    return "Stopped: too many steps."


if __name__ == "__main__":
    NOTES_FOLDER.mkdir(exist_ok=True)
    (NOTES_FOLDER / "shopping.txt").write_text("milk\neggs\nshrimp feed\n")

    print(run_agent("What time is it?"))
    print()
    print(run_agent("What's on my shopping list in shopping.txt?"))


# ---------------------------------------------------------------------------
# Staged practice. Do these in order, one per session. Each builds on the last.
#
# 1. Run it as is. Read every line, then add a print(messages) just before
#    the final return and look at the whole conversation the model saw.
# 2. Change the system prompt so AIDEN answers in one short sentence.
# 3. Copy read_note and turn the copy into list_notes(), which returns the
#    file names in NOTES_FOLDER. Add it to TOOLS. Ask "What notes do I have?"
# 4. Ask a question that needs two tools in a row, e.g.
#    "List my notes, then read the shopping one." Watch the steps print.
# 5. Try to break the guardrail: ask it to read "../agent_loop.py".
#    Check that read_note refuses.
#
# After this, ADK does steps 1-4 of the loop for you. You'll only write the tools.
# ---------------------------------------------------------------------------