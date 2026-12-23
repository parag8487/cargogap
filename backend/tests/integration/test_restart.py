"""What a new process puts right about work the previous one left behind."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import update

from app.config import Settings
from app.main import create_app
from app.persistence.models import AssessmentRun, ExtractionRun, RunStatus

from .client import CaseClient


def test_an_interrupted_reading_and_an_old_rule_version_are_settled(
    sample: CaseClient, settings: Settings
) -> None:
    sale = sample.documents("sale")[0]["id"]
    assert sample.extract(sale).status_code == 201
    first = sample.detail()["assessment"]["id"]
    long_ago = datetime.now(UTC) - timedelta(minutes=30)
    with sample.http.app.state.session_factory() as session:  # type: ignore[attr-defined]
        session.execute(update(ExtractionRun).values(status=RunStatus.RUNNING, started_at=long_ago))
        session.execute(update(AssessmentRun).values(rule_version="laytime-0.9.0"))
        session.commit()

    with TestClient(create_app(settings)) as restarted:
        case = CaseClient(restarted, sample.id)
        run = case.documents("sale")[0]["last_run"]
        assert (run["status"], run["error_code"]) == ("failed", "interrupted")
        assert case.detail()["assessment"]["stale_reason"] == "The calculation rules changed"

        again = case.calculate()["assessment"]
        assert again["id"] != first
        assert again["uncovered_exposure"] == "25000.00"
