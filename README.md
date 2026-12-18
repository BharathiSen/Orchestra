<div align="center">

# Orchestra

### Build AI agents you can actually debug.

Multi-agent LLM pipelines with memory and RAG, where every run is recorded —
per-step latency, tokens and cost — so it can be inspected, replayed and evaluated.

[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2-1C3C3C)](https://langchain-ai.github.io/langgraph/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20+%20pgvector-4169E1?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Redis](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)](https://redis.io/)

**[Live demo](https://orchestra.bharathis-ece2023.workers.dev/)** · [Quick start](#quick-start) · [Architecture](#architecture) · [Evaluation](#evaluation) · [Roadmap](#roadmap)

![A full-route Orchestra run: planner, research, writer and reviewer complete while the answer streams in](docs/demo.gif)

</div>

---

## Try it

Open the [live demo](https://orchestra.bharathis-ece2023.workers.dev/) and click **Try the demo** (one click, no signup). The shared account is `demo@orchestra.dev` / `orchestra-demo`, with a seeded workspace: two agents, a knowledge base and 20 traced executions. Anything you create is visible to others and may be reset.

The backend is on a free tier and sleeps when idle, so the first sign-in can take about a minute. Suggested path: send a short question with Orchestra on (simple route), then a writing prompt such as "Compare Redis and Postgres" (full route), then open the execution from the trace link to see per-step latency, retrieved chunks and Replay.

| Traced conversation | Execution detail |
|---|---|
| ![Chat with live agent steps](docs/screenshot-chat.png) | ![Per-step latency, tokens and cost](docs/screenshot-execution.png) |

## What it does

| | |
|---|---|
| **Two LangGraph workflows** | Tools graph (`planner → tool → reviewer → answer`) and a multi-agent pipeline (`planner → research → writer → reviewer`), chosen per request |
| **Conditional routing** | Short factual questions take a `fast_answer` branch that skips two LLM calls; comparison and writing tasks take the full pipeline |
| **RAG on pgvector** | PDF/DOCX/TXT → extract → chunk → embed (BGE-small, 384-d) → retrieve, all inside PostgreSQL |
| **Two-tier memory** | Redis rolling buffer with summarisation on overflow, plus durable user facts in Postgres |
| **Execution tracing and replay** | Per-step latency, tokens, cost and retrieved chunks for every run. Runs are `completed`, `degraded` (an agent failed but a fallback answered) or `error`, and only `completed` counts as success |
| **SSE streaming** | Real provider token streaming on the direct and both Orchestra routes, with live agent-step events (the tools path still buffers) |
| **Rate limiting** | Requests per minute, concurrent streams and a daily token budget, because none of the three bounds the others. Fails closed in production |
| **LLM-judge evaluation** | A fixed 20-question golden set, graded by a stronger judge model, with every run tagged by prompt, judge and question-set hashes ([details](#evaluation)) |
| **Tests** | 162 backend tests against real Postgres and Redis (stubbed LLM, no network) plus 6 Playwright browser tests, all run in CI |

Provider is one env var: Groq (default `openai/gpt-oss-20b`), Gemini or Ollama, all behind one `complete_chat` interface. Retired model IDs saved on an agent are mapped to a live replacement at call time instead of returning 404.

## Architecture

![Orchestra architecture](docs/architecture.png)

```
Next.js frontend ──REST + SSE, JWT──► FastAPI backend ──┬──► Postgres 16 + pgvector
                                          │             ├──► Redis 7
                          Orchestra pipeline · tools    └──► Groq / Gemini / Ollama
                          graph · RAG · memory · tracing
```

Backend layering is `API router → service → repository → model`: routers validate and delegate, ownership is enforced in the service layer (a resource is reachable only through a project the user owns; others get 404), and prompts live in `backend/app/prompts/`.

**Design choices**
- **The LLM client is wrapped, not the call sites.** `TrackingLLM` decorates the active provider, so every call is measured and new call sites cannot forget to be.
- **pgvector instead of a separate vector database.** One system to run, and retrieval joins directly against document metadata.
- **SSE instead of WebSockets.** Chat is one-way server-to-browser; SSE gives that over plain HTTP with reconnection. The SSE route opts out of gzip, which would hold bytes back and look like a hung request.
- **Degrade, don't die.** Redis down degrades memory; retrieval failure gives an ungrounded answer, not a 500. Rate limiting is the exception: it fails closed in production, because an unmetered public LLM endpoint is worse than a brief outage.

**Stack:** Python 3.12, FastAPI, SQLAlchemy 2, LangGraph, fastembed · Next.js 16, React 19, TypeScript, Tailwind · PostgreSQL + pgvector, Redis · Docker Compose · Cloudflare Workers (OpenNext), Render, Neon, Upstash.

## Quick start

Needs Docker and a free [Groq API key](https://console.groq.com/keys) (or [Ollama](https://ollama.com) for fully offline use).

```bash
git clone https://github.com/BharathiSen/Orchestra.git
cd Orchestra
cp .env.example .env          # add GROQ_API_KEY
cd docker
docker compose --env-file ../.env up --build
```

Frontend `http://localhost:13000` · API docs `http://localhost:18000/docs` · Health `http://localhost:18000/health/ready`

Seed a demo workspace (idempotent; `--reset` rebuilds it and deletes that project's runs; `--skip-embeddings` avoids the model download): `cd backend && python scripts/seed_demo.py`

<details>
<summary><b>Without Docker, and environment variables</b></summary>

Needs Python 3.12, Node 20+, PostgreSQL with pgvector, and Redis.

```bash
cd backend && python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000
cd frontend && npm install && npm run dev
```

| Variable | Notes |
|---|---|
| `ENVIRONMENT` | `development` or `production`. Production makes config problems fatal at boot (default or short `JWT_SECRET`, weak database password, missing LLM key), adds HSTS, and makes rate limiting fail closed |
| `DATABASE_URL` | `postgresql+psycopg2://…` on a pgvector database (managed providers give `postgres://`, which will not work) |
| `REDIS_URL` | Short-term memory and rate-limit counters (`rediss://` works for Upstash) |
| `JWT_SECRET` | Signing key, at least 32 characters. **Change before deploying** |
| `CORS_ORIGINS` / `ALLOWED_HOSTS` | Frontend origins (compared literally, no wildcards or trailing slash) / Host allow-list |
| `LLM_PROVIDER`, `GROQ_API_KEY`, `GEMINI_API_KEY` | Provider and credentials |
| `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SITE_URL` | Frontend settings, **inlined at build time**, so changing one needs a rebuild |

Limits (`CHAT_RATE_LIMIT_PER_MINUTE=10`, `CHAT_MAX_CONCURRENT_STREAMS=3`, `CHAT_DAILY_TOKEN_BUDGET=200000`, timeouts, retries) are listed with comments in [.env.example](.env.example).

</details>

<details>
<summary><b>Deployment</b></summary>

| Piece | Host | Notes |
|---|---|---|
| Frontend | Cloudflare Workers (OpenNext) | Deployed by `.github/workflows/deploy-frontend.yml` after CI passes on `main`; needs `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` repository secrets |
| Backend | Render | Auto-deploys from `main` |
| Postgres + pgvector | Neon | Enable the `vector` extension |
| Redis | Upstash | Free databases can be deleted when idle; if `/health/ready` reports Redis down, check the database still exists |

`/health/live` checks nothing external; `/health/ready` runs `SELECT 1`, pings Redis, reports embedding warm-up, and returns 503 when a dependency is down. If a reverse proxy buffers responses, chat looks frozen: disable buffering for the chat endpoint (the backend already sends `X-Accel-Buffering: no`). `docker-compose.prod.yml` is the production shape: compiled frontend, no bind mounts, non-root, no published database ports.

</details>

## Evaluation

Tests show the machinery works; they say nothing about whether answers are good. `backend/scripts/run_eval.py` measures that with a live model:

1. **A fixed golden set** (`app/evaluation/golden_set.py`) of 20 questions in four groups, each listing the key points a correct answer must cover: grounded in Orchestra's own docs, engineering comparisons, short factual questions, and eight harder design questions.
2. **An LLM judge** (`gpt-oss-120b`, temperature 0) grades each answer 1–5 on correctness, completeness, relevance and clarity *against those key points*. Replies that are not valid scores are recorded as errors, never guessed.
3. **Versioned runs.** Each run stores hashes of the prompts, judge prompt and question set, so runs on different sets are never compared. Runs are JSON files in `backend/evals/runs/` and appear on the Evaluations page.

**What the runs showed (12-question set, before the harder questions were added)**

| Run | Prompts | Overall | Degraded |
|---|---|---:|---:|
| baseline | `997678d0` | 4.917 | 2 / 12 |
| grounded writer | `2979535e` | 4.896 | 1 / 12 |
| grounded writer (repeat) | `2979535e` | 4.875 | 4 / 12 |
| grounded writer (paced) | `2979535e` | 4.896 | 1 / 12 |

- **My prompt change did not help.** Overall moved 0.02, as much as identical prompts moved between repeat runs. A single run is not evidence.
- **The set was too easy:** 10 of 12 questions scored 5.0 on every run, so prompts could not be told apart. That is why the harder set exists.
- **Degraded** means an agent hit a Groq 429 and a fallback answered; those answers are still judged. The cause is measurable: a full-route turn uses roughly 4,500–8,000 tokens against a free-tier limit of 8,000 per minute, so back-to-back questions degrade and `--pause 40` spaces them out. The free tier also caps `gpt-oss-20b` at 200,000 tokens per day, so only a few full runs fit in a day.

**Harder set (20 questions, set `c97a6a5a`; not comparable with the table above).** Two paced runs of the same prompts (`2979535e`) both scored **4.79** overall and **4.59** on the eight hard questions, with 3 of those 8 answers degraded in each run. The set now separates answers: the weakest misses operational detail (scaling SSE scored 3.50 and 3.25).

**An operational-detail writer prompt (`e009b574`) did not help.** It asks engineering answers to cover limits, failure modes and settings that must match. One complete run scored **4.76** overall and **4.56** on the hard eight, against 4.79 and 4.59 for both baselines: no gain, and inside the noise. Per question it moved both ways (`agent-failure` 4.25 to 5.0, `token-budget` 4.75 to 4.25), and `sse-scaling` stayed weakest. A second run was cut short by Groq's daily request limit and is not counted. The prompt change has been reverted, so production is back on `2979535e`. A single run cannot prove a change is *harmful* either, so the honest reading is "no measurable effect".

**Limits of this evidence:** no held-out questions, one judge model, no human check of its scores, free-tier limits that degrade some answers, and runs are started by hand.

```bash
cd backend
python scripts/run_eval.py --label "my change" --notes "what changed" --pause 40
python scripts/run_eval.py import evals/runs/*.json     # load runs into a database
```

Runs make real, billed model calls, so they never run from the browser or CI; `tests/test_evals.py` covers the machinery with a stub model.

## Performance

Measured 2026-11-11 on `openai/gpt-oss-20b` via Groq, local backend; page and health figures from the live site. Indicative, not a benchmark.

| Chat path | Time to first token | Total | Sequential LLM calls |
|---|---|---|---|
| Direct chat | 1.5 – 1.9 s | ~2 s | 1 |
| Orchestra, simple route | ~4.7 s | ~5 s | 3 |
| Orchestra, full route | 8 – 26 s | 9 – 27 s | 4 (the 26 s run included a ~7 s rate-limit retry) |

Live site: pages 100–260 ms warm (Cloudflare), backend `/health/ready` ~90–130 ms (Render), cold start 73 s observed (free tier asleep).

- **The model migration made chat slower.** Groq retired `llama-3.1-8b-instant`; `gpt-oss-20b` takes ~1.4 s to first token (was ~0.25 s), and every sequential call in a pipeline pays that again. Any one-shot LLM latency figure mostly measures the provider.
- **Real token streaming** replaced emitting fixed slices after the pipeline finished; on the full route the gain is partial, because the Reviewer's notes come first and the stream is held until its `FINAL:` marker.
- **Embedding warm-up** runs in the background, so the API answers in ~9.5 s instead of ~40 s on an empty model cache. The first RAG question had cost over four minutes before warm-up.
- **Pages** are prerendered and served from Workers static assets before the Next.js server loads, and fonts are self-hosted.
- **Rate limiting**, verified with 10 parallel chat requests: exactly 3 succeeded (the concurrency cap) and 7 returned `429` with `Retry-After`.
- Each execution stores a latency timeline (auth, memory, routing, embedding, retrieval, each LLM call, first token); `backend/scripts/benchmark_latency.py` is a reproducible FakeLLM harness for overhead, not provider speed.

## Production features

Startup validation, three-axis rate limiting plus signup-per-IP, security headers (HSTS, CSP, frame and content-type options), request-size caps, host validation, ownership checks returning 404, split liveness/readiness probes, non-root multi-stage containers, and honest run status. CI runs Ruff, pytest (with a guard that fails if the pgvector tests are skipped), ESLint, `tsc`, `next build`, Playwright and both Docker builds; a green run on `main` deploys the frontend.

## Roadmap

Known gaps, stated plainly:

- [ ] **Token streaming on the tools path.** Its answer node inspects the finished text to detect a refusal, which cannot be decided mid-stream.
- [ ] **Alembic migrations.** Schema comes from `create_all` plus idempotent `ALTER TABLE`, which races across replicas.
- [ ] **Async handlers.** The chat handler holds its database session for the whole stream, so the pool bounds simultaneous chats at roughly 15.
- [ ] **HNSW index** on `document_chunks.embedding` (retrieval is an exact scan, fine at demo scale), then **hybrid retrieval and reranking**.
- [ ] **A real web-search tool.** The built-in `search` covers Orchestra's own architecture and is labelled that way.
- [ ] **Sliding-window rate limiting**, **structured logs with request IDs**, and **running the eval in CI** when prompts change.

## Lessons learned

- **Observability has to be designed in.** Wrapping the LLM client rather than instrumenting call sites is what made per-step cost tracking possible at all.
- **"It works" is not "it works in production."** The deployed frontend was unreachable in Docker for weeks because compose published port 3000 while the dev server listened on 13000. And CI that ran one pytest file did not catch a frontend that failed type-checking.
- **Cold starts are a product problem.** A lazily loaded embedding model made the first grounded question take over four minutes. Everything about that request was correct, and it was still unusable.
- **Rate limiting an LLM endpoint is not one number.** It took three independent limits to protect the API budget.
- **A streaming response defers everything past the point where it can still fail properly.** Validation inside the generator ran after a 200 had gone out, so an unauthorised request got 200 and a truncated body instead of 404.
- **Providers retire models; your database remembers them.** Agents named a retired model and every stage fell back, so the demo kept "working" on generic text. Both halves were bugs: the ID needed resolving at the client, and the fallback needed to stop reporting itself as success.
- **A success rate that ignores failed steps is decoration.** Runs with failed agents counted as 100% success until they became `degraded`.
- **Honest labels beat impressive ones.** Naming a limitation costs less than being caught by it.

## Contributing

```bash
cd backend  && pytest tests/                                # stubbed LLM, no keys; runs on SQLite
cd frontend && npm run lint && npm run typecheck && npm run build
cd frontend && npm run test:e2e                             # Playwright; needs Postgres + Redis
```

Set `TEST_DATABASE_URL` to a pgvector database to also run the vector-similarity tests (skipped otherwise). Keep routers thin, prompts in `backend/app/prompts/`, and comments about *why*, not *what*.

## License

[MIT](LICENSE) · <sub>Built to learn production AI engineering by doing it.</sub>
