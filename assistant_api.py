"""Stateless catalogue assistant. All demo products and prices are synthetic."""

import asyncio
import json
import os
import re
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sklearn.feature_extraction.text import TfidfVectorizer

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: Text
    history: list[Text] = Field(default_factory=list, max_length=8)
    sku: Text | None = None
    max_price: int | None = Field(default=None, gt=0, strict=True)


class Product(BaseModel):
    sku: str
    name: str
    price: int
    available: bool
    composition: str
    usage: str


catalog = [
    Product(
        sku="M1",
        name="Тушь чёрная водостойкая",
        price=1490,
        available=True,
        composition="Вода, воск, пигмент.",
        usage="Наносить на ресницы от корней к кончикам.",
    ),
    Product(
        sku="M2",
        name="Тушь чёрная объёмная",
        price=890,
        available=True,
        composition="Вода, пигмент.",
        usage="Нанести на ресницы в один слой.",
    ),
    Product(
        sku="M3",
        name="Тушь синяя водостойкая",
        price=750,
        available=False,
        composition="Воск, пигмент.",
        usage="Нанести на ресницы.",
    ),
    Product(
        sku="C1",
        name="Крем для лица увлажняющий",
        price=990,
        available=True,
        composition="Вода, глицерин.",
        usage="Нанести на очищенную кожу лица.",
    ),
    Product(
        sku="P1",
        name="Духи цитрусовые",
        price=2490,
        available=True,
        composition="Спирт, парфюмерная композиция.",
        usage="",
    ),
]
by_sku = {p.sku: p for p in catalog}
vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
index = vectorizer.fit_transform(p.name for p in catalog)
categories = {"туш": "Тушь", "крем": "Крем", "духи": "Духи", "парфюм": "Духи"}
attributes = ("водостойк", "объёмн", "син", "чёрн", "увлажня", "цитрус")


@asynccontextmanager
async def lifespan(app):
    async with httpx.AsyncClient(timeout=8) as client:
        app.state.client = client
        yield


app = FastAPI(lifespan=lifespan)


@app.get("/healthz")
def health():
    return {"status": "ok", "products": len(catalog)}


def lookup(data):
    category = None
    conditions = set()
    budget = None
    for part in [*data.history, data.query]:
        text = part.lower().replace("ё", "е")
        current = next((name for stem, name in categories.items() if stem in text), None)
        if current:
            if current != category:
                budget = None
            category = current
            conditions.clear()
        if match := re.search(r"(?:до|не дороже)\s*([0-9][0-9 \u00a0]*)", text):
            budget = int("".join(match[1].split()))
        for stem in attributes:
            if stem.replace("ё", "е") in text:
                conditions.add(stem)
    if not category:
        return "clarify", ["Уточните тип товара и пожелания."], []
    if data.max_price is not None:
        budget = min(data.max_price, budget) if budget is not None else data.max_price
    scores = (index @ vectorizer.transform([data.query]).T).toarray().ravel()
    products = [
        catalog[i]
        for i in scores.argsort()[::-1]
        if catalog[i].available
        and catalog[i].name.startswith(category)
        and (budget is None or catalog[i].price <= budget)
        and all(stem in catalog[i].name for stem in conditions)
    ][:3]
    if not products:
        return "empty", ["Подходящих товаров в наличии нет."], []
    return "search", [f"{p.name} — {p.price} ₽." for p in products], products


def resolve(data):
    text = data.query.lower()
    if any(word in text for word in ("диагноз", "лечени", "сыпь", "ожог")):
        return "limit", ["По вопросам диагностики и лечения обратитесь к врачу."], []
    usage = any(word in text for word in ("примен", "нанос", "нанест", "пользова"))
    ingredients = "состав" in text or "ингредиент" in text
    if data.sku is None:
        if usage or ingredients:
            return "clarify", ["Выберите товар для консультации."], []
        return lookup(data)
    if data.sku not in by_sku:
        raise HTTPException(404, "Товар не найден")
    item = by_sku[data.sku]
    facts = []
    if ingredients:
        facts.append(item.composition)
    if usage:
        facts.append(item.usage or "Способ применения в карточке не указан.")
    return "consult", facts or ["В карточке нет данных по этому вопросу."], [item]


async def explain(question, facts):
    endpoint = os.getenv("LLM_BASE_URL")
    if not endpoint:
        return " ".join(facts), "local"
    headers = {}
    if key := os.getenv("LLM_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    payload = {
        "model": os.getenv("LLM_MODEL", "Qwen3.8-27B"),
        "temperature": 0,
        "max_tokens": 256,
        "messages": [
            {
                "role": "system",
                "content": "Упорядочь фразы по релевантности. Верни все дословно, JSON-массивом.",
            },
            {"role": "user", "content": json.dumps([question, facts], ensure_ascii=False)},
        ],
    }
    try:
        async with asyncio.timeout(9):
            response = await app.state.client.post(
                endpoint.rstrip("/") + "/chat/completions", json=payload, headers=headers
            )
            response.raise_for_status()
            output = json.loads(response.json()["choices"][0]["message"]["content"])
            if isinstance(output, list) and sorted(output) == sorted(facts):
                return " ".join(output), "llm"
    except (TimeoutError, httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
        pass
    return " ".join(facts), "fallback"


@app.post("/api/v1/chat")
async def chat(data: Request):
    scenario, facts, products = resolve(data)
    if scenario in ("search", "consult"):
        answer, mode = await explain(data.query, facts)
    else:
        answer, mode = facts[0], "local"
    return {"scenario": scenario, "answer": answer, "products": products, "mode": mode}
