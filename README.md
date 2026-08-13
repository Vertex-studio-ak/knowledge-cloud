# Knowledge Cloud

Облачное хранилище знаний для ИИ-агентов. Сервис ничего не генерирует — он хранит
загруженное пользователем, обрабатывает (извлечение текста → чанкинг → эмбеддинги →
индексация) и отдаёт по запросу через API, MCP или function calling.

Два типа разделов:

| Тип | Что происходит при загрузке | Что получает агент |
|-----|------------------------------|--------------------|
| **Instructions** | текст хранится целиком, без чанкинга | всё содержимое при каждом запросе |
| **Memory** | чанкинг + эмбеддинги + HNSW-индекс | только релевантные фрагменты (векторный поиск) |

## Стек

| Слой | Технология | Обоснование |
|------|-----------|-------------|
| Backend | Python 3.9 · **FastAPI** · Uvicorn | автогенерация OpenAPI (нужна для раздела разработчика); npm-реестр в этой среде заблокирован (403), поэтому Node/Nest недоступны |
| БД | **PostgreSQL 16** | реляционная мультитенантность и векторный поиск в одном движке — нет второго хранилища для синхронизации |
| Вектора | **pgvector 0.8** (HNSW, cosine) | ранжирование внутри БД; рост от десятков до тысяч файлов без переписывания логики |
| Эмбеддинги | **multilingual-e5-small** (ONNX, 384-dim) | работает офлайн, без API-ключей и оплаты за запрос; корректно отвечает на русские и кросс-язычные запросы |
| ORM | SQLAlchemy 2 | |
| Frontend | **React 18 (UMD, без сборщика)** + vanilla CSS | сборщик недоступен из-за блокировки npm; вся логика хранения и обработки — на сервере |
| Auth | bcrypt (cost 12) + JWT в HttpOnly cookie | |

### Почему именно эта модель эмбеддингов

Выбор проверялся замером, а не по описанию. Запрос `"как вернуть деньги за товар"`
по корпусу из правил возврата / гарантии / доставки:

* `all-MiniLM-L6-v2` (англоязычная) → вернула **пункт о гарантии**. Неверно, отклонена.
* `multilingual-e5-small` → вернула **пункт о возврате**. Также верно отвечает на
  `"сколько длится гарантия"` и на англоязычный `"refund period"` по русскому тексту.

## Запуск

```bash
./run.sh
```

Скрипт идемпотентен: поднимает Postgres, создаёт БД, включает `pgvector`, применяет
схему и HNSW-индекс, запускает воркер и API-сервер, ждёт `/api/health`.

* Дашборд — http://127.0.0.1:8080/
* OpenAPI — http://127.0.0.1:8080/api/docs
* MCP — `POST http://127.0.0.1:8080/mcp`

## Структура

```
knowledge-cloud/
├── run.sh                     # bootstrap: Postgres → схема → воркер → сервер
├── app/
│   ├── main.py                # FastAPI, роутеры, health, SPA-shell
│   ├── config.py              # настройки, лимит 1.5 ГиБ, параметры чанкинга
│   ├── db/
│   │   ├── models.py          # 7 таблиц
│   │   └── session.py         # engine + TenantScope (точка контроля изоляции)
│   ├── core/
│   │   ├── security.py        # bcrypt, JWT, генерация/хеширование ключей
│   │   └── deps.py            # current_user (cookie) / current_principal (API-key)
│   ├── services/              # вся бизнес-логика, независимая от транспорта
│   │   ├── extract.py         # txt / md / pdf / docx → текст
│   │   ├── chunk.py           # чанкинг по границам абзацев
│   │   ├── embed.py           # ONNX e5-small, батчами
│   │   ├── retrieval.py       # search_memory() + get_instructions() ← общее ядро
│   │   ├── quota.py           # лимит места
│   │   └── analytics.py
│   ├── workers/processor.py   # обработчик очереди jobs
│   ├── api/                   # auth, sections, files, agent, keys, analytics,
│   │                          # schemas_tools, mcp
│   ├── templates/index.html
│   └── static/                # app.js, components.js, api.js, app.css, vendor/
├── scripts/verify.py          # 63 проверки API и безопасности
├── scripts/ui_test.py         # 28 проверок UI через headless Chromium
└── storage/{user_id}/         # оригиналы файлов; текст и вектора — в Postgres
```

## Схема БД

| Таблица | Ключевые поля | Назначение |
|---------|---------------|------------|
| `users` | email (uniq), password_hash, plan, storage_used_bytes | `plan` — задел под платные тарифы |
| `sections` | **user_id**, name, type `instruction\|memory` | uniq (user_id, name) |
| `files` | **user_id**, section_id, filename, size_bytes, status, raw_text | status: queued/processing/ready/error |
| `chunks` | **user_id**, section_id, file_id, ordinal, text, `embedding vector(384)` | HNSW-индекс, `vector_cosine_ops` |
| `api_keys` | **user_id**, key_prefix, key_hash, scoped_section_ids (JSONB), revoked_at | plaintext не хранится |
| `request_logs` | **user_id**, endpoint, query_text, result_count, latency_ms, transport | источник данных для аналитики |
| `jobs` | file_id, state, attempts, locked_at | очередь, устойчивая к перезапуску |

`user_id` продублирован во всех таблицах арендатора намеренно: изоляция не зависит
от того, вспомнит ли разработчик нужный JOIN, и позволяет индексы `(user_id, …)`.

## API

Авторизация: `Authorization: Bearer <api-key>`.

| Метод | Путь | Назначение |
|-------|------|-----------|
| GET | `/api/v1/instructions?merged=true` | все Instructions целиком |
| POST | `/api/v1/memory/search` | `{query, section_id?, top_k?, min_score?}` → релевантные фрагменты |
| GET | `/api/v1/context?query=…` | инструкции + память за один запрос |
| GET | `/api/v1/agent/sections` | какие разделы доступны ключу |
| POST | `/api/v1/sections` | создать раздел |
| POST | `/api/v1/sections/{id}/files` | загрузка файла (202 + фоновая обработка) |
| GET | `/api/v1/analytics/usage` | данные дашборда |
| GET | `/api/v1/tool-schemas` | схемы OpenAI / Anthropic / Google |
| POST | `/mcp` | MCP JSON-RPC: initialize, tools/list, tools/call |

Контракт не завязан на «ИИ-обёртку»: REST, MCP и tool calling вызывают одни и те же
функции из `services/retrieval.py`, поэтому поведение не может разойтись.

## Проверки

```bash
python3 scripts/verify.py    # 63/63 — API, безопасность, изоляция, лимиты
python3 scripts/ui_test.py   # 28/28 — UI в headless Chromium
```

Измерено на 300 файлах / 1501 фрагменте: индексация 17 с, тёплый поиск **12.2 мс**
(7.2 мс эмбеддинг + ~5 мс pgvector), нужный факт найден в top-3 (score 0.896).

### Особенности, найденные при разработке

* `passlib` 1.7.4 несовместим с `bcrypt` 5.x (обращается к удалённому `__about__`) и
  отклоняет пароли длиннее 72 байт → вызов `bcrypt` напрямую с SHA-256 pre-hash.
* Чанкинг сначала давал 1 фрагмент на документ из 5 фактов → точность поиска была
  3/6. После настройки (target 220 токенов, `CHUNK_MIN_TOKENS`, overlap только при
  принудительном разрыве абзаца) — **8/8**, включая кросс-язычные запросы.
* Битый PDF ронял `PdfReader` в конструкторе и давал 500 → теперь 422 с понятным
  сообщением; добавлен глобальный обработчик, чтобы внутренние детали не утекали.
* Маршрут `/sections/list` перекрывался `/sections/{section_id}` → перенесён в
  `/agent/sections`.
* `hnsw.iterative_scan = relaxed_order` включается на каждом соединении: при
  фильтре по `user_id` обычный HNSW может недобрать результаты на большой таблице.

## Ограничения текущей сборки

* Postgres запускается через `pg_ctl` в песочнице (без systemd), порт 5433.
* Frontend без сборщика (npm заблокирован) — React подключается как UMD-бандл.
* Файлы хранятся на локальном диске; для продакшена нужен S3-совместимый бэкенд.
* `SECRET_KEY` берётся из `KC_SECRET_KEY`; в продакшене задать обязательно,
  cookie переключить на `secure=True` за HTTPS.
