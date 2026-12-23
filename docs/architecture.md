# Architecture

CargoGap is one FastAPI application, one PostgreSQL database and one React interface. Every amount comes from a small rules engine that has no input or output of its own. Everything around the engine exists to make sure that it only sees terms and events a person has approved, and that anyone can check afterwards why a figure came out the way it did.

The [README](../README.md) explains the problem and how to run the project. The reasons behind the main choices are in [decisions.md](decisions.md).

## Components

```mermaid
flowchart LR
  UI["React interface"] -->|"JSON over HTTP"| API["api<br>routes, sign-in, limits"]
  API --> SVC["services<br>transactions, review workflow"]
  SVC --> DOM["domain<br>versions, laytime, screening"]
  SVC --> RULES["extraction<br>wording rules, citation check"]
  SVC --> DB[("PostgreSQL")]
  SVC --> STORE[("Stored PDFs")]
  SVC --> PDF["PDF worker<br>separate process"]
  SVC -.->|"optional"| AGENT["extraction<br>language model reader"]
  AGENT <-->|"HTTPS"| LLM["Model provider"]
  AGENT --> MCP["Read-only MCP tools<br>one actor, one case"]
  MCP --> SVC
```

The interface does no arithmetic on money. It receives amounts as decimal strings and prints them. A what-if change goes back to the server, which runs the same engine again.

## Layers

| Layer | Job | May depend on |
|---|---|---|
| [`domain`](../backend/app/domain) | Decide which terms are in force, calculate, explain, screen wording | The Python standard library only |
| [`persistence`](../backend/app/persistence) | Tables, constraints, sessions | `domain`, for its enumerations |
| [`integrations`](../backend/app/integrations) | PDF worker, statement of facts import, file storage, MCP tools | `domain`, `persistence` |
| [`extraction`](../backend/app/extraction) | Propose terms by rule or by model, and check citations | `domain`, `integrations` |
| [`services`](../backend/app/services) | Own transactions, locking, audit and the review workflow | All of the above |
| [`api`](../backend/app/api) | Authenticate, call a service, return a typed view | `services`, and the PDF and storage helpers when it serves a file |

Two arrows point the other way on purpose. The MCP tools live in `integrations` but call `services`, because they are a second entrance to the same application and must obey the same access checks. The model reader in `extraction` implements an interface that [`services/extraction.py`](../backend/app/services/extraction.py) defines, and [`main.py`](../backend/app/main.py) connects the two at start. These boundaries are kept by convention and review. No tool enforces them.

## Reviewing a document and calculating

```mermaid
sequenceDiagram
  actor R as Reviewer
  participant A as API and services
  participant W as PDF worker
  participant X as Rules or model
  participant E as Engine
  participant D as PostgreSQL

  R->>A: Upload a PDF
  A->>W: Bytes on standard input
  W-->>A: Paragraphs with page positions
  A->>D: Lock the case, save a draft with flags
  R->>A: Ask for proposed terms
  A->>X: Read the document
  X-->>A: Values, each with a paragraph and a quote
  A->>A: Drop values whose quote is not there
  A->>D: Save a proposal
  R->>A: Approve or correct terms, accept the version
  A->>D: Lock, check revision, save, mark old result out of date
  R->>A: Calculate
  A->>D: Lock, load accepted terms and confirmed events
  A->>E: Assess
  alt Something is missing or unclear
    E-->>A: Blockers and no figure
    A-->>R: What is missing and how to fix it
  else Everything is reviewed
    E-->>A: Both amounts, the difference and the steps
    A->>D: Insert a new result
    A-->>R: The result
  end
```

Uploading, proposing, approving and accepting are separate steps. A proposal has no effect on a figure until someone approves the terms and accepts the version. The one exception works in the safe direction: a concern raised by a reader becomes a flag, and an open flag on a document in force blocks the calculation.

## Data model

These are the tables that matter for understanding a result. The full schema is in [`models.py`](../backend/app/persistence/models.py).

```mermaid
erDiagram
  CASES ||--|{ AGREEMENTS : "has three"
  AGREEMENTS ||--o{ DOCUMENT_VERSIONS : "has versions"
  DOCUMENT_VERSIONS ||--|{ EVIDENCE_SPANS : "is split into"
  DOCUMENT_VERSIONS ||--o{ DOCUMENT_FLAGS : "may raise"
  DOCUMENT_VERSIONS ||--o{ TERM_SNAPSHOTS : "is read as"
  TERM_SNAPSHOTS ||--o{ TERM_EVIDENCE : "cites"
  EVIDENCE_SPANS ||--o{ TERM_EVIDENCE : "supports"
  CASES ||--o{ EVENT_SETS : "has versions of"
  EVENT_SETS ||--o{ PORT_EVENTS : "contains"
  CASES ||--o{ ASSESSMENT_RUNS : "has results"
  EVENT_SETS ||--o{ ASSESSMENT_RUNS : "feeds"
  ASSESSMENT_RUNS ||--|{ ASSESSMENT_INPUTS : "records"
  TERM_SNAPSHOTS ||--o{ ASSESSMENT_INPUTS : "feeds"
  ASSESSMENT_RUNS |o--o{ REVIEW_DECISIONS : "is decided by"

  CASES {
    uuid id PK
    string workspace
    int revision "raised by every change"
  }
  DOCUMENT_VERSIONS {
    uuid id PK
    string status "draft, accepted or rejected"
    string sha256
    uuid amends_id FK
    uuid supersedes_id FK
  }
  EVIDENCE_SPANS {
    uuid id PK
    int page
    text text
    float x0 "position on the page"
  }
  TERM_SNAPSHOTS {
    uuid id PK
    string state "candidate, approved or superseded"
    string origin "manual, pattern, model or sample"
    numeric daily_rate
  }
  ASSESSMENT_RUNS {
    uuid id PK
    string rule_version
    numeric uncovered_exposure
    jsonb trace "every step"
    timestamp stale_at "empty while current"
  }
```

The database holds the rules that must never break, whatever the application does:

- A partial unique index allows one approved reading per document, one confirmed set of events per case and one current result per case.
- Composite foreign keys make it impossible to file a document under another case's agreement.
- An approved reading must name its reviewer, a rate must be positive, and an exposure cannot be negative.

## Transactions and locking

Each case has a revision number. Approvals, confirmations, calculations and decisions send back the revision the page was showing, and the service refuses if the case has moved on. Before it checks, the service locks the case row with `SELECT ... FOR UPDATE`, so two requests cannot both pass the check. The code is in [`services/cases.py`](../backend/app/services/cases.py).

Every change to a case's documents, terms, events or decisions ends in `commit_change` in [`services/inputs.py`](../backend/app/services/inputs.py). It raises the revision and compares the inputs of the current result with the inputs now in force. If they differ, or can no longer be calculated, the result is marked out of date. If the case had already been decided, it is reopened. All of this commits together with the change itself.

Slow work stays outside the lock. A PDF is parsed before the case is locked, and a model is called before the lock is taken to store its proposal.

A repeated calculation is harmless. The same request key, or unchanged inputs, returns the existing result.

## Results do not change

A stored result keeps its amounts, the full list of steps, the rule version, the set of port events and the approved readings that produced it. The application never updates those columns. It only fills in `stale_at` and a reason, and a recalculation inserts a new row. Reviewed terms and port events are versioned in the same way.

The limit is that this is a rule of the application, not of the database. No trigger stops someone with direct database access from editing a row, and the audit trail has no cryptographic protection.

## Reading PDFs

An uploaded PDF cannot be trusted, and PDF parsers are large native programs. So each file is parsed in [`pdf_worker.py`](../backend/app/integrations/pdf_worker.py), a short-lived process that imports nothing from the application. It takes bytes on standard input and returns paragraphs with their positions, or a page image.

[`pdf.py`](../backend/app/integrations/pdf.py) stops the worker after 20 seconds and turns its exit code into a reason a person can act on. By default a file may have 10 MB and 60 pages. On Linux, and so in the container, the worker also has a memory limit of 1 GiB and a limit on processor time.

This contains a crash or a runaway file. It is not a full sandbox: the worker runs as the same user as the application and has no separate file or network restrictions.

## How the language model is contained

The model is optional, and the rest of the application works without it. When it is configured, it has two jobs: propose the terms of one document, or describe one finished result in prose. These controls apply:

| Control | What it does | Where |
|---|---|---|
| Tools | Four read-only MCP tools exist, and each job gets only those it needs. The server is built for one reviewer and one case and refuses any other. No tool writes, opens a URL or reaches a file. | [`mcp_server.py`](../backend/app/integrations/mcp_server.py) |
| Budget | By default a run may take 60 seconds, 8 requests and 40,000 tokens. Runs per hour are limited too. | [`agent.py`](../backend/app/extraction/agent.py), [`config.py`](../backend/app/config.py) |
| Shape | The answer must fit a typed form. Anything else is a failed run. | [`candidates.py`](../backend/app/extraction/candidates.py) |
| Citations | Each value needs a paragraph and a quote. If the quote is not in that paragraph, the value is dropped and the reviewer is told. | [`candidates.py`](../backend/app/extraction/candidates.py) |
| Amounts | The form has no field for a result. Prose that states an amount the engine did not produce is discarded. | [`agent.py`](../backend/app/extraction/agent.py) |
| Approval | A proposal has no effect until a reviewer approves it. | [`services/terms.py`](../backend/app/services/terms.py) |

The controls have limits. A correct quote does not prove a correct reading, which is why a person still decides. The check on prose looks at amounts of money, not at hours or at whether a sentence is fair. While the model is on, document text is sent to the configured provider.

## Security controls

| Risk | Control | Limit |
|---|---|---|
| Strangers reach the server | The local mode has no login, so Compose publishes it on the loopback address only. Token mode requires a bearer token for every case, and read-only mode refuses changes. | Tokens are fixed in configuration. They do not expire, and there is no lockout after wrong attempts. HTTPS must be added in front. |
| One workspace reads another's case | Every lookup includes the workspace. Someone else's case looks like one that does not exist. | People who share a workspace all have the same rights. |
| Another website triggers a change | Cross-site writes and unknown host names are refused, and a content security policy is set. | The cross-site check relies on a header that browsers send. Other programs need not send it. |
| Oversized or hostile files | Size is checked before the body is read. PDFs are parsed in a separate process. File names never become paths. | Files are not scanned for malware. |
| A stored PDF is altered | Its hash is checked on every read. | This detects a change but does not prevent it. |
| Text in a document gives orders to a model | The tools cannot change anything, and known phrases of this kind are flagged. | The list of phrases is short. How well a real model resists has not been measured. |
| A download runs a formula | Case names and other free text are neutralized in the CSV file. | It covers the usual formula prefixes only. |
| The container is attacked | It runs without root, capabilities or a writable file system. | The host and the database need their own care. |
| Vulnerable dependencies | [Continuous integration](../.github/workflows/quality.yml) audits both the Python and the JavaScript packages. | It only knows published problems. |

Logs contain the request path, status and timing. They do not contain document text or credentials.

## What this design does not try to do

It is built for one host and a small number of reviewers. There is no job queue, so a model reading holds its request open until it finishes. It has not been load tested, and it has not been in production.
