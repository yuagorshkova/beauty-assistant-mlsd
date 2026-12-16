"""Exercise a local running service with a fixed, closed-loop workload."""

import argparse
import asyncio
import math
import time

import httpx

CASES = [
    ({"query": "Тушь до 1000"}, "search", {"M2"}, "890"),
    ({"query": "А водостойкую?", "history": ["Тушь до 2 000"]}, "search", {"M1"}, "1490"),
    ({"query": "Тушь водостойкая до 800"}, "empty", set(), "нет"),
    ({"query": "Подбери крем"}, "search", {"C1"}, "990"),
    ({"query": "Духи", "max_price": 3000}, "search", {"P1"}, "2490"),
    ({"query": "Как наносить?", "sku": "C1"}, "consult", {"C1"}, "кожу лица"),
    ({"query": "Какой состав?", "sku": "M1"}, "consult", {"M1"}, "воск"),
    ({"query": "Как применять?", "sku": "P1"}, "consult", {"P1"}, "не указан"),
    ({"query": "Подбери что-нибудь"}, "clarify", set(), "Уточните"),
    ({"query": "Поставь диагноз"}, "limit", set(), "врачу"),
]


async def request(client, case):
    payload, expected, skus, phrase = case
    start = time.perf_counter()
    try:
        response = await client.post("/api/v1/chat", json=payload)
        response.raise_for_status()
        body = response.json()
        valid = (
            body["scenario"] == expected
            and {p["sku"] for p in body["products"]} == skus
            and phrase in body["answer"]
            and body["mode"] == "local"
        )
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        valid = False
    return (time.perf_counter() - start) * 1000, valid


async def run(port, clients, cycles):
    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}", timeout=12, trust_env=False
    ) as client:
        for case in CASES:
            if not (await request(client, case))[1]:
                raise RuntimeError(f"Warm-up failed: {case[0]}")

        async def worker(offset):
            return [
                await request(client, CASES[(i + offset) % len(CASES)])
                for i in range(cycles * len(CASES))
            ]

        start = time.perf_counter()
        groups = await asyncio.gather(*(worker(i) for i in range(clients)))
        duration = time.perf_counter() - start
        results = [item for group in groups for item in group]
        times = sorted(ms for ms, _ in results)
        n = len(times)
        errors = sum(not valid for _, valid in results)
        quantiles = [round(times[math.ceil(q * n) - 1], 2) for q in (0.5, 0.95, 0.99)]
        print(
            clients, n, round(duration, 2), round(n / duration, 1), *quantiles, errors, flush=True
        )
        return errors


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    print("clients requests seconds rps p50_ms p95_ms p99_ms errors")
    errors = 0
    for clients in (1, 4, 16, 32):
        errors += await run(args.port, clients, 20)
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
