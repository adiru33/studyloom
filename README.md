# Studyloom

Studyloom gives students a course workspace and an AI tutor grounded in materials assigned by an administrator. The tutor links each supported answer to its source passage and explains when the uploaded materials are insufficient.

- **Educators** organize subjects, chapters, and topics, upload or replace PDF, DOCX, PPTX, and UTF-8 TXT files, monitor ingestion, assign student access, and view usage.
- **Students** browse assigned files, use Quick answer and six language-model learning modes, read page or section citations, take quizzes, resume conversations, save explanations, and share original notes with classmates.
- **Operators** can run the entire stack with Docker Compose and local AI. PostgreSQL, Redis, original files, and model weights use persistent volumes.

## Start locally

Requirements are Docker with the Compose plugin, Python 3 to generate secrets, and enough storage and RAM for the selected Ollama model. The default Qwen download is about 4.7 GB. Allow roughly 8 GB of available memory and 12 GB of free disk for a comfortable starting point. CPU inference speed varies with the host and document size.

```sh
cp .env.example .env
python3 -c 'import secrets; print(secrets.token_hex(32)); print(secrets.token_hex(32))'
```

Put the two different values in `POSTGRES_PASSWORD` and `JWT_SECRET` in `.env`. Set `ADMIN_EMAIL` and `ADMIN_PASSWORD` (12 or more characters), then run:

```sh
docker compose up --build -d
docker compose exec api python -m app.cli create-admin
docker compose logs -f model-init
```

Open [Studyloom](http://localhost:8080). First-time model pulls can take several minutes. The web interface is available during the pull. The ingestion worker starts after the models are present.

1. Sign in as the administrator. Create a subject from **Curriculum** and optionally add chapters or topics.
2. Upload one or more documents to that subject in **Document library**. Wait for **Ready**.
3. Create a student account using a separate browser session or after signing out. In the administrator session, open **Students → Assignments** and grant either the entire subject or a selection of files.
4. Sign in as the student. Open **AI tutor**, choose the subject, and ask something that appears in the uploaded document. Open a citation to review the source.

## Class notes and Quick answer

Students can upload PDF, DOCX, PPTX, and TXT notes to an assigned subject from **Class notes**. A private note becomes available to its author’s tutor as soon as it reaches **Ready**. Sharing makes a ready note available to classmates currently assigned to the subject and creates one in-app notification per eligible classmate. Authors can make an upload private again. The permission change applies to the library, tutor, and previous citations. Administrators can remove shared files through **Document library**.

`STUDENT_UPLOAD_MB` caps the size of a student file, subject to the global `MAX_UPLOAD_MB`. `STUDENT_NOTE_LIMIT` caps uploads per student. The notifications bell refreshes while a student is signed in.

**Quick answer** is the default browser mode. It searches ready course materials and student notes by subject, chapter, and topic and returns directly quoted passages with citations. PostgreSQL full-text search avoids a chat-model call. Use **Explain**, **Solve a problem**, or the other learning modes for generated responses. These modes can take longer on CPU-only hosts.

## AI provider configuration

| Setting | Default or value | Behavior |
| --- | --- | --- |
| `EMBEDDING_PROVIDER` | `ollama` | Indexes and embeds queries locally with a 768-dimensional model. |
| `EMBEDDING_MODEL` | `nomic-embed-text:v1.5` | Changing the model requires reprocessing documents before the new index is searchable. |
| `LLM_PROVIDER` | `ollama` | Generates locally with `qwen2.5:7b` unless `LLM_MODEL` is set. |
| `LLM_PROVIDER` | `groq` | Set `ALLOW_HOSTED_AI=true` and `GROQ_API_KEY`. Defaults to `openai/gpt-oss-20b`. |
| `LLM_PROVIDER` | `openai` | Set `ALLOW_HOSTED_AI=true`, `OPENAI_API_KEY`, and optional `OPENAI_BASE_URL` and `LLM_MODEL` for an OpenAI-compatible endpoint. |
| `LLM_PROVIDER` / `EMBEDDING_PROVIDER` | `mock` | Deterministic test adapters, available only in `APP_ENV=test`. |

[Qwen on Ollama](https://ollama.com/library/qwen2.5:7b) and [Nomic Embed Text](https://ollama.com/library/nomic-embed-text) require no API key or per-token payment when self-hosted. On a lower-memory host, a smaller model such as `qwen2.5:1.5b` can run with reduced answer quality. A hosted deployment still requires compute, storage, and bandwidth.

[Groq's free plan](https://console.groq.com/docs/rate-limits) offers limited requests and tokens at the organization level. If a hosted provider is enabled, the tutor sends the student's question and retrieved passages to that provider. Local embedding remains unchanged. Use hosting mode with materials you are allowed to share with the provider.

Set `CHUNK_SIZE`, `CHUNK_OVERLAP`, `TOP_K`, and `SIMILARITY_THRESHOLD` in `.env` to tune retrieval. Reprocess documents after changing chunk settings. Measure retrieval against your course questions before adjusting the threshold.

## Deploy on a server you control

Use a server that can run Docker, point a hostname at it, and allow inbound ports 80 and 443. Configure the following values in `.env` before starting Compose:

```dotenv
APP_ENV=production
COOKIE_SECURE=true
SITE_ADDRESS=study.example.org
HTTP_BIND=0.0.0.0:80
HTTPS_BIND=0.0.0.0:443
```

Caddy serves the browser application and API under one origin and manages HTTPS for the hostname. Database, Redis, and Ollama ports stay inside the Compose network. Leave registration open while onboarding students, or set `REGISTRATION_OPEN=false` after onboarding. Remove `ADMIN_PASSWORD` from `.env` after bootstrap and recreate the backend containers to clear it from their environment.

Back up PostgreSQL and the originals volume together. Test restoration before a rollout. Keep the API, worker, and scheduler on the same shared originals volume. Run one scheduler. Additional workers can use the same broker and database. Do not remove volumes during routine updates. The [architecture notes](ARCHITECTURE.md) describe job recovery, source validation, and the limits of this deployment.

For an upgrade from before student sharing, back up the database and originals and stop the old web, API, worker, and scheduler processes before applying the migration. Run the new services together after the migration. The older API cannot enforce the new note permissions. Once students have uploaded notes, use a compatible database backup if a rollback to the older application is required.

## Development and tests

```sh
cd backend
uv sync --locked
uv run ruff check .
uv run pytest
```

Set `STUDYLOOM_TEST_DATABASE_URL` to a **test** PostgreSQL database to exercise the native pgvector query. The test runner uses an isolated schema. Without that variable the tests use SQLite for portability. Run `alembic upgrade head` against the development database before starting the API. Point `DATABASE_URL`, `REDIS_URL`, and `OLLAMA_URL` at local services and set `JWT_SECRET`.

```sh
uv run uvicorn app.main:app --reload
uv run celery -A app.worker:celery worker --loglevel=INFO
uv run celery -A app.worker:celery beat --schedule=/tmp/studyloom-beat --loglevel=INFO
```

Run the frontend in a separate terminal. It proxies `/api` to port 8000 by default.

```sh
cd frontend
pnpm install --frozen-lockfile
pnpm dev
pnpm build
```

The [browser test](frontend/tests/study-workflow.spec.ts) uses a running, isolated app with a test administrator, registration enabled, and a working job worker. Set `STUDYLOOM_E2E_URL`, `STUDYLOOM_E2E_ADMIN_EMAIL`, and `STUDYLOOM_E2E_ADMIN_PASSWORD`. Set `STUDYLOOM_CHROMIUM_PATH` to use an existing Chromium binary, or install Playwright Chromium with `pnpm exec playwright install chromium`. Run `pnpm test:e2e`.

The development API schema is available at [localhost:8000/api/docs](http://localhost:8000/api/docs). Health is at `/api/health`.

## Dashboard artwork

[Study books](frontend/public/study-books.webp) was generated with the built-in image tool from a prompt for a transparent isometric illustration of an open ivory book, stacked indigo textbooks, and a lavender orbital ribbon. The packaged image is WebP.

The final image prompt requested a transparent 3:2 editorial isometric illustration with an open ivory book over stacked lavender and indigo hardcovers, a thin lavender orbit, and small sparkles. It specified matte materials, soft violet light, a clean silhouette, and no text or background panel.
