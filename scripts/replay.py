"""Replay single-turn cases through an installed graph in its runtime environment."""

import argparse
import asyncio
import json
from importlib import import_module
from pathlib import Path


async def replay(args):
    module, factory = args.factory.split(":")
    container = getattr(import_module(module), factory)()
    try:
        cases = json.loads(args.dataset.read_text())
        key_ids = set(args.case_ids.read_text().splitlines())
        selected = [row for row in cases if row["id"] in key_ids]
        if len(selected) != len(key_ids) or any(row["n_turns"] != 1 for row in selected):
            raise ValueError("Expected distinct single-turn cases from the dataset")
        with args.output.open("x") as output:
            for row in selected:
                state = await container.agent_graph.ainvoke(
                    {"messages": [{"role": "user", "content": row["query"]}]}
                )
                print(
                    json.dumps(
                        {
                            "id": row["id"],
                            "response": state.get("response") or "",
                            "product_count": len(state.get("products") or []),
                        },
                        ensure_ascii=False,
                    ),
                    file=output,
                    flush=True,
                )
    finally:
        await container.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("case_ids", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--factory", default="src.container:Container")
    asyncio.run(replay(parser.parse_args()))
