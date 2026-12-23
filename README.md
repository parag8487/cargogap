# CargoGap

CargoGap compares the discharge demurrage terms in one oil cargo's purchase agreement, charterparty and sale agreement. It shows how much charter demurrage the sale would not recover, which clause causes the difference, and what is still missing before anyone should rely on the figure.

In the sample cargo both contracts charge USD 20,000 a day, but their clocks start at different times:

| Side | Clock starts | Allowed | Chargeable | Amount |
|---|---:|---:|---:|---:|
| Charterparty, owed | NOR + 6 h | 36 h | 174 h | USD 145,000.00 |
| Sale, recoverable | NOR + 36 h | 36 h | 144 h | USD 120,000.00 |
| **Potential uncovered exposure** | | | | **USD 25,000.00** |

> Independent portfolio prototype. Every party, vessel, port and document is fictional. It is not affiliated with any company named in the sources, and it does not give legal advice. A modeled gap is not a loss, a claim or proof of recoverability.

## Run it

You need Docker with Compose. From a clone of this repository:

```sh
docker compose up -d --build --wait
```

Open <http://127.0.0.1:8000> and choose **Load sample cargo**, or run `docker compose exec app python -m app.cli seed`. Migrations run at start. Data stays in Docker volumes; `docker compose down -v` deletes it.

Settings are optional. Copy `.env.example` to `.env` to change them.

## 90-second demo

1. Open CG-001. Both agreements charge the same rate, yet USD 25,000 is uncovered.
2. Select a cell marked **Differs**. The clause appears, highlighted on the original page.
3. Turn on **What-if**. Set discharge to T+12: the gap is USD 5,000. T+4: USD 0. The server recalculates each time and saves nothing.
4. Choose **Remove** next to *Hoses disconnected*. The figure disappears and the missing evidence is named.
5. Turn What-if off and open **Agreements and port events**. The draft amendment has no effect and cannot be accepted. Under Sale choose **Add amendment** and upload `fixtures/golden/sale-amendment-accepted.pdf`. Choose **Match known wording**, approve the terms, accept the version, then go back and recalculate: the gap closes. The first result stays in **History**.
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
- **Every value cites a paragraph.** A proposed value whose quote is not on the cited page is dropped. A matching quote shows that the words exist, not that the reading is right, so a reviewer still approves it.
- **Only accepted versions count.** Upload order is irrelevant. Accepted versions that disagree block the calculation.
- **Unclear means blocked, never zero.** Missing events, unreviewed or contradictory terms, unsupported clauses, wrong cargo or port, and early NOR all stop the calculation and say what would resolve it.
- **Results are immutable.** A change marks the current result out of date. Recalculating adds a new one.

The code is in `backend/app`: `domain` (framework-free rules), `services` (transactions), `extraction` (readers), `integrations` (PDF, storage, MCP), `persistence` and `api`. API docs are at `/api/docs`.

## Live extraction

Reading with a model is off until you set `CARGOGAP_LLM_PROVIDER` (`openai`, including compatible endpoints, or `anthropic`), `CARGOGAP_LLM_MODEL` and `CARGOGAP_LLM_API_KEY`. Keys belonging to other tools on your machine are ignored on purpose. When it is on, document text goes to that provider. Free tiers may use what you send to improve their products, so keep them to synthetic documents.

Google's Gemini has a free tier and works through its OpenAI-compatible endpoint. `.env.example` has the settings.

Runs have time, request, token and hourly limits. If a run fails, the interface says why and manual review still works.

## Measured results

`python -m evaluation.run` scores a reader on 24 labeled synthetic documents. Eight share the fixtures' wording (development). Sixteen are held out, with six layouts and different phrasing.

| | Wording rules, development | Wording rules, held-out | Gemini 2.5 Flash, development | Gemini 2.5 Flash, held-out |
|---|---:|---:|---:|---:|
| Fields read exactly | 63/63 | 29/124 | 56/63 | **120/124** |
| Fields read wrongly | 0 | 3 | 2 | 1 |
| Values given for unstated fields | 0 | 1 | 0 | 2 |
| Correct fields with the right citation | 63/63 | 29/29 | 53/56 | 109/120 |
| Concerning documents let through | 0/3 | 0/7 | 0/3 | 0/7 |
| Concerning documents explicitly flagged | 2/3 | 2/7 | 2/3 | 6/7 |
| Sound documents held back | 0/5 | 8/9 | 2/5 | 3/9 |
| Amounts correct, of sound documents cleared | 5/5 | 1/1 | 3/3 | 6/6 |

The model run is from 23 December 2026 on the free tier: `gemini-2.5-flash`, 24 of 24 readings completed, median 5.5 s each, 143,414 tokens in all. Newer Gemini models were overloaded that day, so this one was chosen for availability, before any scores were seen.

What the numbers mean:

- The rules only know the wording they were written for. On new wording they stay safe mostly by reading too little.
- The model copes with new wording, but it is not dependable alone. It often left out whether demurrage applies, and it sometimes chose the wrong start rule. That is why every value needs a citation and a reviewer.
- Reviewing the first model run exposed two faults in this project. A fixed start rule beside a separate late delay was not blocked, and the benchmark compared a floored difference that could match by accident. Both were fixed before the run above. The prompt was not changed.
- Results vary between runs, and 24 synthetic documents are a small sample. They do not predict accuracy on real contracts.

## Limits

- One full cargo, one discharge port, USD, continuous counted time, and one family of start rules.
- Not modeled: exclusions, half-rate time, weather, pooled laytime, part cargo, force majeure, claim deadlines and scanned documents. Known wording for these is flagged. Unknown wording may not be, so a person must read each document.
- The default mode has no login and listens only on your own machine. Before sharing it, use `CARGOGAP_AUTH_MODE=token` behind HTTPS, or `CARGOGAP_READ_ONLY=true`.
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
| Browser tests on the built app | `cd tests/e2e && npm ci && npx playwright install --only-shell chromium && npm test` |
| Rebuild fixtures | `uv run --project backend python -m fixtures.generate` from the root |

## Sources

These motivated the fictional fixtures. The clauses here are simplified and are not taken from any real deal.

- [BP Oil General Terms and Conditions 2015](https://www.trafigura.com/media/dwspfi0c/bp-oil-gtc-2015-version-12.pdf#page=34), section 16.4: discharge time under CFR and CIF sales depends on whether NOR falls within, before or after the indicative dates.
- [Trafigura's oil terms](https://www.trafigura.com/news-and-insights/publications/product-brochures/2019/trafigura-standard-terms-and-conditions-for-sales-and-purchases-of-crude-oil-and-petroleum-products-for-all-oil-products/): how a trading house amends those standard terms.
- [Kronos v Sempra, 2004](https://caselaw.nationalarchives.gov.uk/ewca/civ/2004/3): laytime under a sale can start at a different time from laytime under the charterparty.
- [Great Elephant v Trafigura, 2013](https://caselaw.nationalarchives.gov.uk/ewca/civ/2013/905): demurrage claimed down a chain of sale contracts.
