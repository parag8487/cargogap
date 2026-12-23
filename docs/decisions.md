# Design decisions

Twelve choices that shaped the project. Each one gives the context, what was chosen, what was rejected, and what the choice costs. The common thread is that a wrong figure does more harm than a missing one.

| # | Choice | Main cost |
|---|---|---|
| 1 | [Rules calculate, models only propose](#1-rules-calculate-models-only-propose) | A person must review every document |
| 2 | [Decimal money and whole seconds](#2-decimal-money-and-whole-seconds) | Amounts travel as text |
| 3 | [Round each side before subtracting](#3-round-each-side-before-subtracting) | The difference can move by a cent |
| 4 | [Blocked instead of zero](#4-blocked-instead-of-zero) | Users may get no figure at all |
| 5 | [Accepted versions, not the latest upload](#5-accepted-versions-not-the-latest-upload) | One more step for the reviewer |
| 6 | [One clause family, with a safety net](#6-one-clause-family-with-a-safety-net) | Many real contracts are out of scope |
| 7 | [A revision number and a row lock](#7-a-revision-number-and-a-row-lock) | Some changes must be repeated |
| 8 | [PDFs are read in a separate process](#8-pdfs-are-read-in-a-separate-process) | A new process for each document and page |
| 9 | [Evidence instead of confidence scores](#9-evidence-instead-of-confidence-scores) | Nothing ranks what to check first |
| 10 | [PostgreSQL, and only PostgreSQL](#10-postgresql-and-only-postgresql) | Tests need a database server |
| 11 | [No vector database](#11-no-vector-database) | Long documents can exceed the budget |
| 12 | [Typed ISO times](#12-typed-iso-times) | No calendar to click |

## 1. Rules calculate, models only propose

**Context.** A language model reads unfamiliar wording far better than fixed rules do. It can also be wrong while sounding certain, and it can answer differently the next day.

**Choice.** The amounts come from a [rules engine](../backend/app/domain/laytime.py) with no model in it. A model may suggest the terms of one document. A person approves them before they count.

**Rejected.** Asking the model for the exposure directly. That would be less code, but nobody could repeat the calculation or defend it.

**Cost.** Every document needs a reviewer, so the application does not run unattended. [The benchmark](evaluation.md) shows why this is worth it.

## 2. Decimal money and whole seconds

**Context.** Binary floating-point numbers cannot hold most decimal fractions exactly, and small errors add up in money.

**Choice.** Time is counted in whole seconds and money uses Python's `Decimal`. The API sends amounts as strings, and the [interface](../frontend/src/lib/format.ts) formats them as text.

**Rejected.** Ordinary floating-point numbers with rounding at the end.

**Cost.** The interface cannot simply add two amounts, so even a what-if scenario needs a call to the server.

## 3. Round each side before subtracting

**Context.** At USD 20,000 a day, eight hours cost 6,666.67 and four hours cost 3,333.33. The printed amounts differ by 3,333.34, but the unrounded ones differ by 3,333.33.

**Choice.** Each side is rounded half-up to the cent once. The difference is taken between the rounded amounts, so a reader who checks the statement by hand gets the same answer.

**Rejected.** Rounding only the final difference, which is slightly more exact but does not match the lines above it.

**Cost.** The difference can be a cent away from the unrounded calculation.

## 4. Blocked instead of zero

**Context.** Zero is a claim. It says that both sides were compared and nothing is exposed. A missing time or an unread clause does not support that claim.

**Choice.** Anything missing, contradictory or unsupported stops the calculation. The engine returns [reasons](../backend/app/domain/blockers.py), each with a way to fix it, and no figure at all.

**Rejected.** Filling gaps with defaults and showing a warning. A figure can be copied without its warning.

**Cost.** The application often declines to answer, including in cases where an expert would make a sensible assumption.

## 5. Accepted versions, not the latest upload

**Context.** Contracts are amended, and drafts travel by email. The newest file is not always the agreement in force.

**Choice.** A version counts only after a reviewer accepts it and cites the paragraph that records acceptance. Accepted versions that disagree block the calculation until someone says which one replaces the other. The rules are in [`versions.py`](../backend/app/domain/versions.py).

**Rejected.** Letting the most recent upload win.

**Cost.** Accepting is an extra step after approving the terms. The checks between amendments also have [one known fault](edge-cases.md#known-gaps) that depends on the order of upload.

## 6. One clause family, with a safety net

**Context.** Demurrage clauses vary enormously. Covering them all would need a language for contracts and years of cases.

**Choice.** The engine supports one family of start rules for one full cargo at one port. Fixed patterns [screen every upload](../backend/app/domain/screening.py) for wording outside that family and block until a reviewer deals with it.

**Rejected.** A general clause editor, or accepting any clause and calculating approximately.

**Cost.** Many real contracts cannot be calculated. The screening only knows the wording it was given, so it reduces the need for careful reading but does not remove it.

## 7. A revision number and a row lock

**Context.** Two people can have the same case open. The second one to save should not silently overwrite the first.

**Choice.** Every approval, confirmation, calculation and decision carries the revision that the page was showing, and an old one is refused. The case row is locked during the check, so two requests at the same moment cannot both pass. The code is in [`cases.py`](../backend/app/services/cases.py).

**Rejected.** Letting the last save win, or locking a case while someone has it open. The first loses work, and the second leaves cases locked when a browser is closed.

**Cost.** The person who loses must reload and repeat the change. An unrelated change to the same case also counts as a conflict.

## 8. PDFs are read in a separate process

**Context.** PDF parsers are large native programs, and the files come from outside. A bad file can crash a parser or keep it busy for a long time.

**Choice.** A [short-lived process](../backend/app/integrations/pdf_worker.py) reads one file and exits. It has a time limit everywhere, and limits on memory and processor time on Linux.

**Rejected.** Parsing inside the web application, where one bad file could stop everybody's work. A full sandbox was also left out, as too much for a project of this size.

**Cost.** Starting a process for every document and every page image takes time. The process is contained, but it is not isolated from the file system or the network.

## 9. Evidence instead of confidence scores

**Context.** A reviewer has to decide whether to trust a proposed value. A score such as 87% looks helpful, but a model's own score is not a measured probability, and it gives the reviewer nothing to check.

**Choice.** Every value points to a paragraph, shown highlighted on the original page. A proposed value whose quote is not in that paragraph is [dropped](../backend/app/extraction/candidates.py). A number that cannot be seen in the cited words is marked.

**Rejected.** Showing a score, or accepting values above a threshold.

**Cost.** Nothing tells the reviewer which value to check first. A genuine quote can also support a wrong reading, and only the reviewer can catch that.

## 10. PostgreSQL, and only PostgreSQL

**Context.** Some rules must hold even if the application has a fault. For example, a case can have only one current result.

**Choice.** The [schema](../backend/app/persistence/models.py) uses partial unique indexes, composite foreign keys and check constraints for those rules. Row locks order the changes to a case, an advisory lock orders the loading of samples, and `JSONB` stores the steps of each result.

**Rejected.** Supporting SQLite as well, which would make the setup lighter but would leave the tests checking a different database from the real one.

**Cost.** Development and tests need a running PostgreSQL server. Docker Compose provides one, but it is still an extra part.

## 11. No vector database

**Context.** Applications that combine documents with a language model often search a vector index for relevant passages. Here, the question always concerns one short document that is already known.

**Choice.** The model reads that document page by page through a [read-only tool](../backend/app/integrations/mcp_server.py). There is no search step that could miss a clause.

**Rejected.** Splitting documents into indexed chunks and retrieving the closest ones. A clause that is never retrieved cannot be reported.

**Cost.** Token use grows with the length of the document. A long contract can use up the budget, and then the run fails and the review is done by hand. Questions across many documents are not possible.

## 12. Typed ISO times

**Context.** A browser's date field follows the settings of the machine. The text 01/10/2030 can mean January or October, and a wrong guess changes the amount.

**Choice.** Times are typed in one order, as in `2030-01-10 12:00`, and are always in UTC. The [field](../frontend/src/components/TimeInput.tsx) refuses anything else and says what to type. Imported times must state their [offset](../backend/app/domain/events.py).

**Rejected.** The browser's own date and time fields, and guessing the order from the data.

**Cost.** There is no calendar to click, typing is slower, and a statement of facts with local times must be corrected before it can be imported.
