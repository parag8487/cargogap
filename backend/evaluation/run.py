"""Measure an extractor on the labelled documents. Run it from the backend folder.

    uv run python -m evaluation.run --method pattern
    uv run python -m evaluation.run --method model --limit 4

``pattern`` needs nothing else. ``model`` calls the provider in CARGOGAP_LLM_* and costs money; it
also needs the database, because the model reads documents through the application's own tools.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from app.config import Settings, get_settings
from app.domain.screening import screen
from app.domain.versions import VersionKind
from app.errors import AppError
from app.extraction.candidates import SCHEMA_VERSION, CandidateTerms, Paragraph, verify_citations
from app.extraction.patterns import read_terms
from app.integrations.pdf import PdfLimits, extract_paragraphs

from .documents import CASES, Case, Split
from .layouts import render
from .pacing import ProviderBusyError, patiently
from .scoring import Outcome, Score, score, summarise

RESULTS = Path(__file__).parent / "results"
Reader = Callable[[Case, bytes, list[Paragraph]], Outcome]


def flags_for(
    paragraphs: list[Paragraph], candidate: CandidateTerms, case: Case
) -> tuple[str, ...]:
    """Everything that would block the document in the application."""
    flags = [finding.code for finding in screen([p.text for p in paragraphs])]
    flags += [issue.kind.value for issue in candidate.issues]
    if candidate.role is not None and candidate.role.value is not case.role:
        flags.append("role_mismatch")
    return tuple(flags)


def read_with_patterns(case: Case, _: bytes, paragraphs: list[Paragraph]) -> Outcome:
    started = time.perf_counter()
    candidate, _notes = verify_citations(read_terms(paragraphs), paragraphs)
    elapsed = (time.perf_counter() - started) * 1000
    return Outcome(candidate, flags_for(paragraphs, candidate, case), elapsed)


def model_reader(settings: Settings) -> Reader:
    """Build a reader that files each document in its own case and asks the configured model."""
    # Imported here so that the pattern run needs neither a provider SDK nor a database.
    from app.extraction.agent import AgentLimits, AgentReader
    from app.extraction.models import model_factory
    from app.integrations.storage import open_store
    from app.persistence.session import build_engine, build_session_factory
    from app.schemas import CaseCreate
    from app.services import cases, documents
    from app.services.actor import Actor

    build_model = model_factory(settings)
    if build_model is None or settings.llm_model is None:
        sys.exit("NOT RUN: set CARGOGAP_LLM_PROVIDER, CARGOGAP_LLM_MODEL and CARGOGAP_LLM_API_KEY.")
    engine = build_engine(settings.database_url)
    sessions = build_session_factory(engine)
    limits = AgentLimits(
        settings.llm_timeout_seconds, settings.llm_max_requests, settings.llm_max_total_tokens
    )
    live = AgentReader(build_model, settings.llm_model, sessions, limits)
    actor = Actor("Evaluation", "evaluation")
    store = open_store(settings, engine)
    pdf_limits = PdfLimits(settings.max_pdf_pages, settings.pdf_timeout_seconds)

    def read(case: Case, data: bytes, paragraphs: list[Paragraph]) -> Outcome:
        with sessions() as session:
            created = cases.create_case(
                session,
                actor,
                CaseCreate(
                    label=f"{case.id} {uuid.uuid4().hex[:8]}",
                    cargo_ref="evaluation",
                    vessel="evaluation",
                    discharge_port="evaluation",
                    commodity="evaluation",
                ),
            )
            session.commit()
            # Filed as an agreement even when it is an amendment, since there is no base to amend.
            upload = documents.Upload(case.role, VersionKind.AGREEMENT, "case.pdf", data)
            document = documents.ingest(
                session, store, pdf_limits, settings.max_upload_bytes, actor, created.id, upload
            )
            started = time.perf_counter()
            try:
                reading = live.read(actor, created.id, document)
            except AppError as error:
                elapsed = round((time.perf_counter() - started) * 1000)
                return Outcome(None, ("model_failed",), elapsed, error=error.code)
        elapsed = round((time.perf_counter() - started) * 1000)
        candidate, _notes = verify_citations(reading.candidate, paragraphs)
        tokens = (reading.input_tokens or 0) + (reading.output_tokens or 0)
        return Outcome(candidate, flags_for(paragraphs, candidate, case), elapsed, tokens)

    return read


def evaluate(case: Case, reader: Reader) -> Score:
    data = render(case)
    _, extracted = extract_paragraphs(data, PdfLimits(max_pages=60, timeout_seconds=30))
    paragraphs = [Paragraph(f"p{p.page}.{p.ordinal}", p.text) for p in extracted]
    return score(case, patiently(lambda: reader(case, data, paragraphs)), paragraphs)


def report(title: str, scores: list[Score]) -> str:
    result = summarise(scores)
    rows = (
        ("Documents", str(result.documents)),
        ("Failed runs", str(result.failed)),
        ("Fields read exactly", str(result.fields)),
        ("Correct fields with the right citation", str(result.citations)),
        ("Fields read wrongly", str(result.wrong)),
        ("Values given for unstated fields", str(result.invented)),
        ("False clear: concerning documents let through", str(result.false_clear)),
        ("Concerning documents explicitly flagged", str(result.concern_flagged)),
        ("Unnecessary escalation: sound documents held back", str(result.unnecessary_escalation)),
        ("Correct amount, of sound documents cleared", str(result.amounts)),
        ("Median extraction time", f"{result.median_ms:.1f} ms"),
        ("Tokens", str(result.tokens) if result.tokens is not None else "none, no model used"),
    )
    lines = [f"### {title}", "", "| Measure | Result |", "|---|---:|"]
    return "\n".join([*lines, *(f"| {name} | {value} |" for name, value in rows)])


def main() -> int:
    parser = argparse.ArgumentParser(prog="evaluation.run")
    parser.add_argument("--method", choices=("pattern", "model"), default="pattern")
    parser.add_argument("--split", choices=[split.value for split in Split])
    parser.add_argument("--limit", type=int, help="only the first N documents of each split")
    parser.add_argument(
        "--workers", type=int, help="documents read at once (default: 4, or 1 with a model)"
    )
    parser.add_argument("--details", action="store_true", help="list every wrong field")
    options = parser.parse_args()

    settings = get_settings()
    reader = read_with_patterns if options.method == "pattern" else model_reader(settings)
    name = "pattern rules" if options.method == "pattern" else f"model {settings.llm_model}"
    # Free tiers allow few requests a minute, so a model reads one document at a time by default.
    workers = options.workers or (4 if options.method == "pattern" else 1)
    everything: list[Score] = []
    for split in Split:
        if options.split not in (None, split.value):
            continue
        cases = [case for case in CASES if case.split is split][: options.limit]
        with ThreadPoolExecutor(workers) as pool:
            try:
                scores = list(pool.map(lambda case: evaluate(case, reader), cases))
            except ProviderBusyError as busy:
                pool.shutdown(cancel_futures=True)
                sys.exit(
                    f"STOPPED: the provider kept refusing ({busy}). No partial score is given."
                )
        everything += scores
        sys.stdout.write(report(f"{split.value.replace('_', '-')} set, {name}", scores) + "\n\n")
        if options.details:
            for item in scores:
                state = "cleared" if item.cleared else f"held {list(item.outcome.flags)}"
                state += f" ({item.outcome.error})" if item.outcome.error else ""
                sys.stdout.write(f"{item.case.id}: {state}; concern: {item.case.concern}\n")
                sys.stdout.writelines(f"    {line}\n" for line in item.wrong)
            sys.stdout.write("\n")

    RESULTS.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    record = {
        "method": name,
        "schema_version": SCHEMA_VERSION,
        "run_at": stamp,
        "summary": asdict(summarise(everything)),
        "documents": [
            {
                "id": item.case.id,
                "split": item.case.split.value,
                "concern": item.case.concern,
                "cleared": item.cleared,
                "fields": f"{item.fields_correct}/{item.fields_expected}",
                "wrong": item.wrong,
                "error": item.outcome.error,
                "elapsed_ms": item.outcome.elapsed_ms,
                "tokens": item.outcome.tokens,
            }
            for item in everything
        ],
    }
    target = RESULTS / f"{options.method}-{stamp}.json"
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
