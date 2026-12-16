"""Count returned texts on the full baseline replay and on matched initial requests."""

import argparse
import json
import re
from math import ceil
from pathlib import Path


def normalized(text):
    return " ".join(text.casefold().split())


def has_product_url(text):
    return bool(re.search(r"https?://[^/\s]+/\d{5,}(?:[-/?#\s)]|$)", text))


def coverage(dataset, replay, archive, metadata):
    rows = json.loads(dataset.read_text())
    observed = [json.loads(line) for line in replay.read_text().splitlines()]
    baseline = {row["id"]: row for row in observed}
    if len(baseline) != len(observed) or set(baseline) != {row["id"] for row in rows}:
        raise ValueError("Incomplete or duplicate baseline output")
    cases = {row["id"]: row for row in json.loads(archive.read_text())["cases"]}
    details = json.loads(metadata.read_text())
    pairs = []
    search = []
    for row in rows:
        case = cases.get(row["dialog_id"])
        if (
            not case
            or row["turn_index"] != 1
            or normalized(row["query"]) != normalized(case["query"])
        ):
            continue
        model = details[case["id"]]["Qwen3.8-27B"]
        if not model["clarifications"].strip():
            pair = (baseline[row["id"]]["answer"], model["answer"])
            pairs.append(pair)
            if row["category_c0"] == "Подбор и рекомендации":
                search.append(pair)
    print("Full baseline:", sum(bool(row["answer"].strip()) for row in observed), "/", len(rows))
    if observed and all("elapsed_seconds" in row for row in observed):
        durations = sorted(row["elapsed_seconds"] for row in observed)
        p95 = durations[ceil(0.95 * len(durations)) - 1]
        errors = sum(bool(row["error"]) for row in observed)
        possible_successes = sum(
            bool(row["answer"].strip()) and not row["error"] for row in observed
        )
        print(f"Baseline p95: {p95:.2f} s")
        print(f"Baseline technical errors: {errors}/{len(observed)}")
        print(f"Baseline SR_turn upper bound: {possible_successes}/{len(observed)}")
    print("Paired:", len(pairs))
    print(
        "Product URLs on search requests (baseline, model, total):",
        sum(has_product_url(a) for a, _ in search),
        sum(has_product_url(b) for _, b in search),
        len(search),
    )
    print("Baseline texts:", sum(bool(a.strip()) for a, _ in pairs))
    print("Model texts:", sum(bool(b.strip()) for _, b in pairs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("dataset", "replay", "archive", "metadata"):
        parser.add_argument(name, type=Path)
    coverage(**vars(parser.parse_args()))
