"""Replay complete dialogues through an installed graph in its runtime environment."""

import argparse
import asyncio
import json
from collections import defaultdict
from importlib import import_module
from pathlib import Path
from time import perf_counter


async def replay(args):
    module, factory = args.factory.split(":")
    container = getattr(import_module(module), factory)()
    try:
        cases = json.loads(args.dataset.read_text())
        dialogues = defaultdict(list)
        if len({row["id"] for row in cases}) != len(cases):
            raise ValueError("Duplicate turn IDs")
        for row in cases:
            dialogues[row["dialog_id"]].append(row)
        with args.output.open("x") as output:
            for turns in dialogues.values():
                history = []
                for row in sorted(turns, key=lambda turn: turn["turn_index"]):
                    history.append({"role": "user", "content": row["query"]})
                    answer = error = ""
                    started = perf_counter()
                    try:
                        state = await asyncio.wait_for(
                            container.agent_graph.ainvoke({"messages": list(history)}), 150
                        )
                        answer = state.get("response") or ""
                        if answer in args.failure_response:
                            error = "failure_message"
                    except Exception as exc:
                        error = type(exc).__name__
                    elapsed = perf_counter() - started
                    if answer:
                        history.append({"role": "assistant", "content": answer})
                    record = {
                        "id": row["id"],
                        "answer": answer,
                        "error": error,
                        "elapsed_seconds": elapsed,
                    }
                    print(json.dumps(record, ensure_ascii=False), file=output, flush=True)
    finally:
        await container.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--factory", default="src.container:Container")
    parser.add_argument("--failure-response", action="append", default=[])
    asyncio.run(replay(parser.parse_args()))
