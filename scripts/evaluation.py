"""Aggregate confirmed ballots from four primary reviewers."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def load_ballots(path):
    if path.suffix == ".json":
        state = json.loads(path.read_text())["state"]
        return {
            case: (row["all_bad"], set(row["selected"]))
            for case, row in state["annotations"].items()
            if row["confirmed"]
        }
    ballots = {}
    with path.open(encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            if row["status"] != "confirmed":
                continue
            rejected, selected = ballots.setdefault(
                row["case_id"], (row["all_bad"] == "true", set())
            )
            if rejected != (row["all_bad"] == "true"):
                raise ValueError("Inconsistent ballot")
            if row["selected_best"] == "true":
                selected.add(row["response_id"])
    return ballots


def summarize(key, ballots, model):
    with key.open(encoding="utf-8-sig") as file:
        responses = {
            row["case_id"]: row["response_id"]
            for row in csv.DictReader(file)
            if row["model"] == model
        }
    votes = defaultdict(list)
    for path in ballots:
        for case, ballot in load_ballots(path).items():
            votes[case].append(ballot)
    if set(votes) != set(responses) or any(len(rows) != 2 for rows in votes.values()):
        raise ValueError("Expected two ballots for each case with a model response")
    rejects = Counter()
    choices = 0
    supporters = Counter()
    for case, rows in votes.items():
        supporters[sum(responses[case] in selected for _, selected in rows)] += 1
        rejects[sum(rejected for rejected, _ in rows)] += 1
        for rejected, selected in rows:
            if rejected == bool(selected):
                raise ValueError("Expected a selection or an explicit rejection")
            choices += responses[case] in selected
    print(
        f"Cases: {len(votes)}, zero / one / two rejections: {rejects[0]}/{rejects[1]}/{rejects[2]}"
    )
    print(f"Cases with one / two votes for the model: {supporters[1]}/{supporters[2]}")
    print(f"Selected model: {choices}/{2 * len(votes)} ballots")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--key", required=True, type=Path)
    parser.add_argument("--model", default="Qwen3.8-27B")
    parser.add_argument("ballots", type=Path, nargs=4)
    args = parser.parse_args()
    summarize(args.key, args.ballots, args.model)
