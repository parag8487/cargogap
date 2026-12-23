# CargoGap

[![quality](https://github.com/parag8487/cargogap/actions/workflows/quality.yml/badge.svg)](https://github.com/parag8487/cargogap/actions/workflows/quality.yml)

CargoGap compares the discharge demurrage terms in one oil cargo's purchase agreement, charterparty and sale agreement. It shows how much charter demurrage the sale would not recover, which clause causes the difference, and what is still missing before anyone should rely on the figure.

**[Open the live demo](https://parag8487.github.io/cargogap/)**. It needs no account, and a short tour explains the screen. The front page is always there. The application behind it sleeps when nobody visits and wakes up while you read, which can take about 20 seconds. Or follow the [90-second demo](#90-second-demo).

In the sample cargo both contracts charge USD 20,000 a day, but their clocks start at different times:

| Side | Clock starts | Allowed | Chargeable | Amount |
|---|---:|---:|---:|---:|
| Charterparty, owed | NOR + 6 h | 36 h | 174 h | USD 145,000.00 |
| Sale, recoverable | NOR + 36 h | 36 h | 144 h | USD 120,000.00 |
| **Potential uncovered exposure** | | | | **USD 25,000.00** |

> Independent portfolio prototype. Every party, vessel, port and document is fictional. It is not affiliated with any company named in the sources, and it does not give legal advice. A modeled gap is not a loss, a claim or proof of recoverability.

**Built with** Python 3.13, FastAPI, SQLAlchemy and PostgreSQL 17. React 19, TypeScript and Tailwind CSS. Pydantic AI with MCP tools. Docker and GitHub Actions.

## Run it

You need Docker with Compose. From a clone of this repository:

```sh
docker compose up -d --build --wait
```

Open <http://127.0.0.1:8000> and choose **Open the sample case**, or run `docker compose exec app python -m app.cli seed`. Migrations run at start. Data stays in Docker volumes; `docker compose down -v` deletes it.

Settings are optional. Copy `.env.example` to `.env` to change them.

### Host it

One container and one PostgreSQL database are enough. The container listens on `$PORT` and applies migrations when it starts. For a public demo, set:

| Variable | Value |
|---|---|
| `CARGOGAP_DATABASE_URL` | the database address your host provides |
| `CARGOGAP_ALLOWED_HOSTS` | your public host name, plus any name the host uses for health checks |
| `CARGOGAP_AUTH_MODE` | `guest`: every browser gets a private workspace with limits |
| `CARGOGAP_STORAGE` | `database`: uploaded documents survive restarts |
| `CARGOGAP_DATABASE_POOL` | `false` where the host puts an idle server to sleep |

Point the health check at `/api/health`. The four `CARGOGAP_LLM_*` variables are optional.

## 90-second demo

1. Choose **Open the sample case** and take or skip the tour. Both agreements charge the same rate, yet USD 25,000 is uncovered.
2. Select a cell marked **Differs**. The clause appears, highlighted on the original page.
3. Choose **Unload sooner, after 12 hours**: the gap is USD 5,000. Set *Discharge commenced* to T+4: USD 0. The server recalculates each time and saves nothing.
4. Choose **Remove the finish time**. The figure disappears and the missing evidence is named.
5. Choose **Add the signed amendment**, then **Use the signed amendment**. The line marked *Next* names each step: match known wording, approve the terms, accept the version, go back and recalculate. The gap closes. The first result stays in **History**.
6. Record a decision under **Decision**. It is stored locally and contacts nobody.

## How it works

```mermaid
flowchart LR
  UI["React interface"] --> API["FastAPI"]
  API --> Review["Review workflow<br>versions, evidence, decisions"]
  Review --> Engine["Laytime engine<br>pure Python, Decimal"]
  Review --> DB[("PostgreSQL")]
  API --> PDF["PDF worker<br>separate process"]
  API --> Reader["Term readers"]
  Reader --> Rules["Wording rules"]
  Reader --> Model["Configured model"]
  Model --> Tools["Read-only MCP tools<br>scoped to one case"]
  Tools --> Review
```

- **Rules calculate, people decide, models only propose.** No amount comes from a model. The engine uses integer seconds and `Decimal`, rounds each side half-up to the cent once, and subtracts the rounded amounts so the statement adds up.
- **Two AI agents, both read-only.** The reader agent proposes the terms of one document. The explainer agent describes a finished result, and its text is discarded if it contains an amount that was not calculated.
- **Every contract term cites a paragraph.** A proposed value whose quote is not on the cited page is dropped. A matching quote shows that the words exist, not that the reading is right, so a reviewer still approves it.
- **Only accepted versions count.** Upload order is irrelevant. Accepted versions that disagree block the calculation.
- **Unclear means blocked, never zero.** Missing events, unreviewed or contradictory terms, unsupported clauses, wrong cargo or port, and early NOR all stop the calculation and say what would resolve it.
- **Results are immutable.** A change marks the current result out of date. Recalculating adds a new one.

### Where to look in the code

| Question | Start here |
|---|---|
| How is an amount calculated, and what blocks it? | [`domain/laytime.py`](backend/app/domain/laytime.py) and its [tests](backend/tests/unit/test_laytime.py) |
| Which version of a contract counts? | [`domain/versions.py`](backend/app/domain/versions.py) |
| What if two people change a case at once? | [`services/cases.py`](backend/app/services/cases.py) and [`test_review.py`](backend/tests/integration/test_review.py) |
| What can the language model do, and how is it checked? | [`extraction/agent.py`](backend/app/extraction/agent.py), [`candidates.py`](backend/app/extraction/candidates.py) and [`mcp_server.py`](backend/app/integrations/mcp_server.py) |
| How are untrusted PDFs handled? | [`pdf_worker.py`](backend/app/integrations/pdf_worker.py), a separate process with limits |
| How does the interface cope with mistakes and failures? | [`robustness.spec.ts`](tests/e2e/robustness.spec.ts) |

`domain` has no framework code, `services` own the transactions, and `api` stays thin. The running app documents its API at `/api/docs`.

For more: [architecture](docs/architecture.md), [design decisions and what they cost](docs/decisions.md), and [the edge cases that were tested](docs/edge-cases.md).

## Live extraction

Reading with a model is off until you set `CARGOGAP_LLM_PROVIDER` (`openai`, including compatible endpoints, or `anthropic`), `CARGOGAP_LLM_MODEL` and `CARGOGAP_LLM_API_KEY`. Keys belonging to other tools on your machine are ignored on purpose. When it is on, document text goes to that provider. Free tiers may use what you send to improve their products, so keep them to synthetic documents.

Google's Gemini has a free tier and works through its OpenAI-compatible endpoint. `.env.example` has the settings.

Runs have time, request, token and hourly limits. If a run fails, the interface says why and manual review still works.

## Measured results

`python -m evaluation.run` scores a reader on 24 labeled synthetic documents. Eight share the fixtures' wording. These are the sixteen held-out ones, with six layouts and different phrasing:

| | Wording rules | Gemini 2.5 Flash | Gemini 3.5 Flash-Lite |
|---|---:|---:|---:|
| Fields read exactly | 29/124 | **120/124** | **121/124** |
| Concerning documents let through | 0/7 | 0/7 | 0/7 |
| Concerning documents explicitly flagged | 2/7 | 6/7 | 6/7 |
| Sound documents held back | 8/9 | 3/9 | 5/9 |
| Median time for one document | under 1 ms | 5.5 s | 6.1 s |

The models cope with wording they have never seen, but neither is dependable alone: both sometimes left out whether demurrage applies or chose the wrong start rule. That is why every value needs a citation and a reviewer.

The first model run also exposed two faults in this project, which were fixed before these runs. The sample is small and synthetic, and results vary between runs. [How the benchmark works, all measures and their limits](docs/evaluation.md).

## Limits

- One full cargo, one discharge port, USD, continuous counted time, and one family of start rules.
- Not modeled: exclusions, half-rate time, weather, pooled laytime, part cargo, force majeure, claim deadlines and scanned documents. Known wording for these is flagged. Unknown wording may not be, so a person must read each document.
- The default mode has no login and listens only on your own machine. To share it, use HTTPS with `CARGOGAP_AUTH_MODE=guest` for a public demo, `token` for named reviewers, or `CARGOGAP_READ_ONLY=true`.
- Guest mode limits storage and model calls. It does not limit how often a visitor may ask the server to calculate or parse.
- The agreed discharge window is entered with the port events. It is not compared with the window written in the sale agreement, so a reviewer has to check it.
- No domain specialist has reviewed it yet.
- PyMuPDF is licensed under AGPL-3.0. Consider that before distributing a derivative. This repository has no license of its own yet.

## Develop and test

You need Python 3.13 with [uv](https://docs.astral.sh/uv/), Node 22 or later, and Docker.

```sh
docker compose up -d --wait db
docker compose --profile test up -d --wait db-test

cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn --factory app.main:create_app --port 8000
```

In a second terminal, for the interface on port 5173:

```sh
cd frontend
npm ci
npm run dev
```

| Check | Command |
|---|---|
| Backend lint and types | `uv run ruff check . && uv run mypy app evaluation` |
| Backend tests, real PostgreSQL | `uv run pytest -n 8` |
| Reader benchmark | `uv run python -m evaluation.run --method pattern` |
| Frontend | `npm run lint && npm run typecheck && npm test && npm run build` |
| Browser tests on the built app | `npm run build:front --prefix frontend && cd tests/e2e && npm ci && npx playwright install --only-shell chromium && npm test` |
| Rebuild fixtures | `uv run --project backend python -m fixtures.generate` from the root |

## Sources

These motivated the fictional fixtures. The clauses here are simplified and are not taken from any real deal.

- [BP Oil General Terms and Conditions 2015](https://www.trafigura.com/media/dwspfi0c/bp-oil-gtc-2015-version-12.pdf#page=34), section 16.4: discharge time under CFR and CIF sales depends on whether NOR falls within, before or after the indicative dates.
- [Trafigura's oil terms](https://www.trafigura.com/news-and-insights/publications/product-brochures/2019/trafigura-standard-terms-and-conditions-for-sales-and-purchases-of-crude-oil-and-petroleum-products-for-all-oil-products/): how a trading house amends those standard terms.
- [Kronos v Sempra, 2004](https://caselaw.nationalarchives.gov.uk/ewca/civ/2004/3): laytime under a sale can start at a different time from laytime under the charterparty.
- [Great Elephant v Trafigura, 2013](https://caselaw.nationalarchives.gov.uk/ewca/civ/2013/905): demurrage claimed down a chain of sale contracts.
