"""Settle what a stopped or older version of the server left behind."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.domain.laytime import RULE_VERSION
from app.persistence.models import AssessmentRun, ExtractionRun, RunStatus

#: Longer than any reading may take, so a reading in another process is left alone.
_ABANDONED_AFTER = timedelta(minutes=5)


def settle(session: Session) -> None:
    now = datetime.now(UTC)
    session.execute(
        update(ExtractionRun)
        .where(
            ExtractionRun.status == RunStatus.RUNNING,
            ExtractionRun.started_at < now - _ABANDONED_AFTER,
        )
        .values(
            status=RunStatus.FAILED,
            error_code="interrupted",
            error_message="The server stopped during this reading. Run it again.",
        )
    )
    session.execute(
        update(AssessmentRun)
        .where(AssessmentRun.stale_at.is_(None), AssessmentRun.rule_version != RULE_VERSION)
        .values(stale_at=now, stale_reason="The calculation rules changed")
    )
    session.commit()
