# Beauty Assistant — ML System Design

Проект собственного диалогового бьюти-ассистента: подбор товаров
по запросу и консультации по конкретному продукту.

**Автор:** Юлия Горшкова. **Текущая работа:** HW4 — инференс и внедрение.

- [ML System Design документ](docs/ml_system_design_doc.md)
- [EDA оценочного набора: состав, качество, графики и выводы](reports/eda/report.md)

## Инференс

Из корня репозитория запустить API на Python 3.11+:

```bash
uv sync --locked
uv run --locked uvicorn assistant_api:app --no-access-log
```

Во втором терминале проверить подбор, консультацию и нагрузку:

```bash
curl -fsS http://127.0.0.1:8000/healthz
curl -fsS http://127.0.0.1:8000/api/v1/chat -H 'Content-Type: application/json' \
  -d '{"history":["Тушь до 2 000"],"query":"А водостойкую?"}'
curl -fsS http://127.0.0.1:8000/api/v1/chat -H 'Content-Type: application/json' \
  -d '{"sku":"M1","query":"Какой состав?"}'
uv run --locked python scripts/load_test.py
```

Первый запрос вернёт M1 за 1 490 ₽, второй — состав из карточки. Интерактивная схема API
доступна на `/docs`. Для нагрузочного теста используйте локальный режим по умолчанию.

Сервис работает на пяти синтетических карточках. Для проверки интеграции с LLM перед
запуском задайте `LLM_BASE_URL` (включая `/v1`), `LLM_MODEL` и при необходимости
`LLM_API_KEY`. В этом режиме вопрос и фразы из карточек отправляются указанному сервису.
[Архитектура и замеры](docs/ml_system_design_doc.md#4-%D0%B2%D0%BD%D0%B5%D0%B4%D1%80%D0%B5%D0%BD%D0%B8%D0%B5).

### Замер полного агента

Для стенда с запущенным полным агентом, подключёнными моделью и каталогом:

```bash
uv run --locked python scripts/agent_load.py --port 18765
```

Скрипт обращается к локальному процессу полного агента по его HTTP-контракту с контекстом
страницы и диалога. Порт задаётся при запуске. Для автономной версии выше используйте
`scripts/load_test.py`.

## Локальная работа

Нужны Git, Python 3.11+ и [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
uv sync --locked
uv run pre-commit install
uv run pre-commit run --all-files
```

Проверки: Ruff для Python-кода, mdformat для Markdown,
валидность YAML, пробелы и окончания файлов. Версии зависимостей закреплены
в `uv.lock`.

Отдельный запуск:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mdformat --check README.md docs
```

Для воспроизведения графиков по опубликованным агрегатам:

```bash
uv sync --locked --group eda
uv run --group eda python scripts/eda.py --summary reports/eda/summary.json
```

Полный профиль пересчитывается по локальному JSON-массиву реплик:

```bash
uv run --group eda python scripts/eda.py --input data/evaluation.json
```

Сырые обращения хранятся отдельно. Скрипт сохраняет агрегаты без текстов и исходных ID;
правила интерпретации результатов описаны в отчёте EDA.
После смены набора выводы отчёта пересматриваются по новым агрегатам.

## Состав проекта

```text
docs/ml_system_design_doc.md   — цели, требования, scope, схема и оценка
pyproject.toml / uv.lock       — инструменты и версии зависимостей
.pre-commit-config.yaml        — проверки перед коммитом
scripts/eda.py                — расчёт агрегатов и графиков
reports/eda/                  — результаты EDA
```

## Сравнение версий и пилот

[Результаты оценки](reports/evaluation/report.md) и
[подготовка пилота](docs/ml_system_design_doc.md#24-%D0%BF%D0%BE%D0%B4%D0%B3%D0%BE%D1%82%D0%BE%D0%B2%D0%BA%D0%B0-%D0%BF%D0%B8%D0%BB%D0%BE%D1%82%D0%B0).

Пересчёт по ключу ответов и четырём основным экспертным выгрузкам:

```bash
python scripts/evaluation.py --key model_key.csv reviewer1.csv reviewer2.csv reviewer3.json reviewer4.csv
```

Прогон в окружении агента с настроенным каталогом и LLM, все диалоги входного набора:

```bash
python scripts/replay.py dataset.json responses.jsonl --factory src.container:Container
```

Команда сохраняет длительность каждой реплики и исключения. Штатные сообщения о
техническом сбое можно указать опцией `--failure-response` для каждого точного текста.

Расчёт технических метрик и сравнение текстового покрытия с архивом основной модели:

```bash
python scripts/coverage.py dataset.json responses.jsonl archived_cases.json source_metadata.json
```
