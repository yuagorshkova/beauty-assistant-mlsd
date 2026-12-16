"""Measure the full agent via its local HTTP endpoint."""

import argparse
import asyncio
import math
import time
from collections import Counter
from uuid import uuid4

import httpx

QUESTIONS = [
    "Покажи коричневую тушь Clinique",
    "Как наносить крем для лица?",
    "Подбери чёрную водостойкую тушь до 2000 рублей",
    "Чем отличается парфюмерная вода от туалетной?",
    "Подбери увлажняющий крем для сухой кожи до 1500 рублей",
]


async def ask(client, question):
    payload = {
        "dialog_id": str(uuid4()),
        "client_request_id": str(uuid4()),
        "user_id": "load-demo",
        "language": "ru",
        "catalog_availability_params": {"region_id": "1", "city": "Москва"},
        "entry_point": "catalog",
        "page_context": {"type": "catalog"},
        "query": {"text": question},
        "messages": [],
    }
    start = time.perf_counter()
    try:
        response = await client.post("/api/v1/chat", json=payload)
        response.raise_for_status()
        data = response.json()
        if data.get("products"):
            kind = "products"
        elif data.get("clarifying_questions"):
            kind = "clarification"
        elif data["text"].strip():
            kind = "text"
        else:
            kind = "empty"
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        kind = type(exc).__name__
    return time.perf_counter() - start, kind


async def run(port):
    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}", timeout=45, trust_env=False
    ) as client:
        warm = await ask(client, QUESTIONS[0])
        print("warmup", warm, flush=True)
        if warm[1] not in ("products", "clarification", "text"):
            raise RuntimeError("Warm-up failed")

        async def worker(offset):
            return [await ask(client, QUESTIONS[(i + offset) % len(QUESTIONS)]) for i in range(10)]

        for n in (1, 2):
            start = time.perf_counter()
            groups = await asyncio.gather(*(worker(i) for i in range(n)))
            elapsed = time.perf_counter() - start
            rows = [row for group in groups for row in group]
            times = sorted(t for t, _ in rows)
            print(
                n,
                len(rows),
                round(len(rows) / elapsed, 3),
                [round(times[math.ceil(q * len(rows)) - 1], 3) for q in (0.5, 0.95)],
                sum(t > 12 for t in times),
                Counter(k for _, k in rows),
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    asyncio.run(run(parser.parse_args().port))
