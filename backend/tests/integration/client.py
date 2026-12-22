"""A thin driver for the public API. It never touches the database."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from httpx import Response

from app.config import REPOSITORY_ROOT

FIXTURES = REPOSITORY_ROOT / "fixtures"


class CaseClient:
    def __init__(self, http: TestClient, case_id: str) -> None:
        self.http = http
        self.id = case_id

    @property
    def url(self) -> str:
        return f"/api/cases/{self.id}"

    def detail(self) -> dict[str, Any]:
        response = self.http.get(self.url)
        assert response.status_code == 200, response.text
        body: dict[str, Any] = response.json()
        return body

    @property
    def revision(self) -> int:
        revision: int = self.detail()["revision"]
        return revision

    def documents(self, role: str) -> list[dict[str, Any]]:
        return next(a["documents"] for a in self.detail()["agreements"] if a["role"] == role)

    def blockers(self) -> set[str]:
        return {blocker["code"] for blocker in self.detail()["readiness"]["blockers"]}

    def upload(self, role: str, path: str | Path, *, kind: str = "agreement") -> Response:
        source = FIXTURES / path
        return self.http.post(
            f"{self.url}/documents",
            data={"role": role, "kind": kind},
            files={"file": (source.name, source.read_bytes(), "application/pdf")},
        )

    def extract(self, document_id: str, method: str = "pattern") -> Response:
        return self.http.post(
            f"{self.url}/extract", json={"document_id": document_id, "method": method}
        )

    def approve_candidate(self, document_id: str, **overrides: Any) -> Response:
        """Approve the latest reading as it stands, unless a test overrides something."""
        document = self.http.get(f"{self.url}/documents/{document_id}").json()
        candidate = document["candidate"] or document["approved"]
        values = {k: v for k, v in candidate["values"].items() if v is not None}
        values.update(overrides.pop("values", {}))
        evidence = {k: v["span_id"] for k, v in candidate["evidence"].items()}
        evidence.update(overrides.pop("evidence", {}))
        body = {
            "expected_revision": self.revision,
            "document_id": document_id,
            "based_on_id": candidate["id"],
            "values": values,
            "evidence": evidence,
            **overrides,
        }
        return self.http.post(f"{self.url}/terms/review", json=body)

    def review_version(self, document: dict[str, Any], decision: str, **extra: Any) -> Response:
        collection = "amendments" if document["kind"] == "amendment" else "documents"
        body = {
            "expected_revision": self.revision,
            "decision": decision,
            "acceptance_span_id": document["suggested_acceptance_span_id"]
            if decision == "accept"
            else None,
            "rationale": "Checked against the executed copy.",
            **extra,
        }
        return self.http.post(f"{self.url}/{collection}/{document['id']}/review", json=body)

    def add_reviewed(
        self, role: str, path: str, *, kind: str = "agreement", **review: Any
    ) -> dict[str, Any]:
        """Upload, read, approve and accept one document through the public workflow."""
        uploaded = self.upload(role, path, kind=kind)
        assert uploaded.status_code == 201, uploaded.text
        document: dict[str, Any] = uploaded.json()
        assert self.extract(document["id"]).status_code == 201
        approved = self.approve_candidate(document["id"])
        assert approved.status_code == 200, approved.text
        accepted = self.review_version(document, "accept", **review)
        assert accepted.status_code == 200, accepted.text
        return document

    def import_events(self, path: str) -> Response:
        source = FIXTURES / path
        return self.http.post(
            f"{self.url}/events/import", files={"file": (source.name, source.read_bytes())}
        )

    def confirm_events(self, event_set_id: str, **changes: Any) -> Response:
        body = {
            "expected_revision": self.revision,
            "nor_validity": "valid",
            "single_full_parcel": True,
            "continuous_time": True,
            "no_post_disconnection_delay": True,
            "basis": "Stipulated in the statement of facts.",
            **changes,
        }
        return self.http.post(f"{self.url}/events/{event_set_id}/confirm", json=body)

    def use_events(self, path: str) -> None:
        imported = self.import_events(path)
        assert imported.status_code == 201, imported.text
        confirmed = self.confirm_events(imported.json()["id"])
        assert confirmed.status_code == 200, confirmed.text

    def calculate(self, **extra: Any) -> dict[str, Any]:
        headers = extra.pop("headers", {})
        body = {"expected_revision": self.revision, **extra}
        response = self.http.post(f"{self.url}/calculate", json=body, headers=headers)
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()
        return result

    def simulate(self, **events: str | None) -> dict[str, Any]:
        response = self.http.post(f"{self.url}/simulate", json={"events": events})
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()
        return result
