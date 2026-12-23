"""Review gating, versioning, staleness, decisions and concurrency."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from .client import CaseClient


def add_amendment(sample: CaseClient, path: str) -> dict[str, object]:
    return sample.add_reviewed("sale", path, kind="amendment")


def test_draft_amendment_does_not_change_the_result(sample: CaseClient) -> None:
    amendment = next(d for d in sample.documents("sale") if d["kind"] == "amendment")
    assert amendment["status"] == "draft"

    assert sample.extract(amendment["id"]).status_code == 201
    assert sample.approve_candidate(amendment["id"]).status_code == 200

    detail = sample.detail()
    assert detail["assessment"]["stale_at"] is None
    assert sample.calculate()["assessment"]["uncovered_exposure"] == "25000.00"


def test_a_document_that_calls_itself_a_draft_cannot_be_accepted(sample: CaseClient) -> None:
    amendment = next(d for d in sample.documents("sale") if d["kind"] == "amendment")
    span = sample.http.get(f"{sample.url}/documents/{amendment['id']}").json()["spans"][0]["id"]

    response = sample.review_version(amendment, "accept", acceptance_span_id=span)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "document_is_draft"


def test_accepting_an_amendment_makes_the_result_stale_until_recalculated(
    sample: CaseClient,
) -> None:
    first = sample.detail()["assessment"]
    add_amendment(sample, "golden/sale-amendment-accepted.pdf")

    stale = sample.detail()["assessment"]
    assert stale["id"] == first["id"]
    assert stale["stale_at"] is not None
    assert "amendment" in stale["stale_reason"].lower()

    result = sample.calculate()
    assert result["assessment"]["uncovered_exposure"] == "0.00"
    history = sample.http.get(f"{sample.url}/assessment").json()["history"]
    assert [run["uncovered_exposure"] for run in history] == ["0.00", "25000.00"]


def test_contradictory_accepted_amendments_block_until_one_is_rejected(
    sample: CaseClient,
) -> None:
    add_amendment(sample, "golden/sale-amendment-accepted.pdf")
    second = add_amendment(sample, "alternates/sale-amendment-contradictory.pdf")
    assert sample.calculate()["status"] == "blocked"
    assert sample.blockers() == {"conflicting_versions"}

    assert sample.review_version(second, "reject").status_code == 200

    assert sample.calculate()["assessment"]["uncovered_exposure"] == "0.00"


def test_superseding_an_amendment_resolves_the_contradiction(sample: CaseClient) -> None:
    first = add_amendment(sample, "golden/sale-amendment-accepted.pdf")
    sample.add_reviewed(
        "sale",
        "alternates/sale-amendment-contradictory.pdf",
        kind="amendment",
        supersedes_id=first["id"],
    )

    # The replacement starts the sale clock at NOR + 12 h, six hours after the charter clock.
    assert sample.calculate()["assessment"]["uncovered_exposure"] == "5000.00"


def test_acceptance_evidence_must_come_from_the_document_itself(sample: CaseClient) -> None:
    uploaded = sample.upload("sale", "golden/sale-amendment-accepted.pdf", kind="amendment").json()
    charter = sample.documents("charter")[0]

    response = sample.review_version(
        uploaded, "accept", acceptance_span_id=charter["acceptance_span_id"]
    )

    assert response.status_code == 422


def test_a_value_needs_evidence_from_the_same_document(sample: CaseClient) -> None:
    sale = sample.documents("sale")[0]
    charter_span = sample.documents("charter")[0]["approved"]["evidence"]["daily_rate"]["span_id"]
    sample.extract(sale["id"])

    response = sample.approve_candidate(sale["id"], evidence={"daily_rate": charter_span})

    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["field"] == "daily_rate"


def test_correction_is_recorded_as_manual_and_needs_a_reason(sample: CaseClient) -> None:
    sale = sample.documents("sale")[0]
    sample.extract(sale["id"])

    refused = sample.approve_candidate(sale["id"], values={"allowed_hours": "48"})
    assert refused.status_code == 422
    assert refused.json()["error"]["fields"][0]["field"] == "rationale"

    accepted = sample.approve_candidate(
        sale["id"], values={"allowed_hours": "48"}, rationale="Side letter agreed 48 hours."
    )
    assert accepted.status_code == 200
    evidence = sample.documents("sale")[0]["approved"]["evidence"]
    assert evidence["allowed_hours"]["origin"] == "manual"
    assert evidence["allowed_hours"]["corrected"] is True
    assert evidence["allowed_hours"]["value_in_text"] is False
    assert evidence["daily_rate"]["origin"] == "pattern"
    assert sample.calculate()["assessment"]["incoming_amount"] == "110000.00"


@pytest.mark.parametrize(
    "values",
    [{"daily_rate": "0"}, {"daily_rate": "-5"}, {"allowed_hours": "NaN"}, {"currency": "usd!"}],
)
def test_invalid_numbers_are_refused(sample: CaseClient, values: dict[str, str]) -> None:
    sale = sample.documents("sale")[0]
    sample.extract(sale["id"])

    response = sample.approve_candidate(sale["id"], values=values, rationale="Trying it out.")

    assert response.status_code == 422


def test_flags_are_cleared_only_with_a_recorded_reason(sample: CaseClient) -> None:
    first = sample.documents("sale")[0]["id"]
    document = sample.add_reviewed(
        "sale", "alternates/sale-weather-exception.pdf", supersedes_id=first
    )
    assert "unsupported_clause" in sample.blockers()
    flag = document["flags"][0]

    response = sample.approve_candidate(
        document["id"],
        dismissed_flags=[{"flag_id": flag["id"], "reason": "No weather time in this SOF."}],
    )

    assert response.status_code == 200, response.text
    assert sample.blockers() == set()
    flags = next(d["flags"] for d in sample.documents("sale") if d["id"] == document["id"])
    assert flags[0]["resolution"] == "No weather time in this SOF."


def test_changed_events_make_the_result_stale_and_keep_the_old_version(
    sample: CaseClient,
) -> None:
    sample.use_events("alternates/sof-start-t12.csv")

    detail = sample.detail()
    assert detail["assessment"]["stale_at"] is not None
    assert [e["version_no"] for e in detail["events"]["history"]] == [2, 1]
    assert sample.calculate()["assessment"]["uncovered_exposure"] == "5000.00"


def test_manual_event_correction_preserves_the_original_text(sample: CaseClient) -> None:
    response = sample.http.post(
        f"{sample.url}/events",
        json={
            "expected_revision": sample.revision,
            "cargo_ref": "CG-001",
            "discharge_port": "Port Meridian",
            "events": {
                "nor_tendered": "2030-01-10T04:00+04:00",
                "idd_start": "2030-01-08T00:00Z",
                "idd_end": "2030-01-09T23:59Z",
                "discharge_commenced": "2030-01-10T12:00Z",
                "hoses_disconnected": "2030-01-19T00:00Z",
            },
            "nor_validity": "valid",
            "single_full_parcel": True,
            "continuous_time": True,
            "no_post_disconnection_delay": True,
            "basis": "Corrected from the signed SOF.",
        },
    )

    assert response.status_code == 201, response.text
    nor = next(e for e in response.json()["events"] if e["event"] == "nor_tendered")
    assert nor["original_text"] == "2030-01-10T04:00+04:00"
    assert nor["occurred_at"] == "2030-01-10T00:00:00Z"


@pytest.mark.parametrize(
    ("path", "field"),
    [("alternates/sof-ambiguous-dates.csv", "nor_tendered")],
)
def test_ambiguous_sof_dates_are_refused(sample: CaseClient, path: str, field: str) -> None:
    response = sample.import_events(path)

    assert response.status_code == 422
    assert field in {item["field"] for item in response.json()["error"]["fields"]}


def test_impossible_sequence_cannot_be_confirmed(sample: CaseClient) -> None:
    proposed = sample.import_events("alternates/sof-bad-sequence.csv").json()

    response = sample.confirm_events(proposed["id"])

    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["field"] == "hoses_disconnected"


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("alternates/sof-missing-disconnection.csv", "missing_event"),
        ("alternates/sof-wrong-cargo.csv", "cargo_mismatch"),
        ("alternates/sof-early-nor.csv", "early_nor_unsupported"),
    ],
)
def test_unsupported_events_block(sample: CaseClient, path: str, code: str) -> None:
    sample.use_events(path)

    result = sample.calculate()

    assert result["status"] == "blocked"
    assert [blocker["code"] for blocker in result["blockers"]] == [code]


def test_unconfirmed_nor_validity_blocks(sample: CaseClient) -> None:
    proposed = sample.import_events("alternates/sof-start-t12.csv").json()
    assert sample.confirm_events(proposed["id"], nor_validity="disputed").status_code == 200

    assert sample.blockers() == {"nor_validity_unconfirmed"}


def test_recalculating_unchanged_inputs_does_not_create_another_run(sample: CaseClient) -> None:
    first = sample.detail()["assessment"]["id"]

    assert sample.calculate()["assessment"]["id"] == first
    assert len(sample.http.get(f"{sample.url}/assessment").json()["history"]) == 1


def test_a_retried_request_returns_the_original_run(sample: CaseClient) -> None:
    sample.use_events("alternates/sof-start-t12.csv")
    body = {"expected_revision": sample.revision}
    headers = {"Idempotency-Key": "retry-1"}

    first = sample.http.post(f"{sample.url}/calculate", json=body, headers=headers).json()
    retry = sample.http.post(f"{sample.url}/calculate", json=body, headers=headers).json()

    assert retry["assessment"]["id"] == first["assessment"]["id"]


def test_stale_revision_is_a_conflict(sample: CaseClient) -> None:
    old = sample.revision
    sample.use_events("alternates/sof-start-t12.csv")

    response = sample.http.post(f"{sample.url}/calculate", json={"expected_revision": old})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "stale_revision"


def test_only_one_of_two_simultaneous_approvals_wins(sample: CaseClient) -> None:
    sale = sample.documents("sale")[0]
    sample.extract(sale["id"])
    document = sample.http.get(f"{sample.url}/documents/{sale['id']}").json()
    candidate = document["candidate"]
    body = {
        "expected_revision": sample.revision,
        "document_id": sale["id"],
        "based_on_id": candidate["id"],
        "values": {k: v for k, v in candidate["values"].items() if v is not None},
        "evidence": {k: v["span_id"] for k, v in candidate["evidence"].items()},
    }

    with ThreadPoolExecutor(2) as pool:
        responses = list(
            pool.map(lambda _: sample.http.post(f"{sample.url}/terms/review", json=body), range(2))
        )

    assert sorted(r.status_code for r in responses) == [200, 409]


def test_decision_is_recorded_against_the_current_result(sample: CaseClient) -> None:
    assessment = sample.detail()["assessment"]["id"]
    response = sample.http.post(
        f"{sample.url}/decisions",
        json={
            "expected_revision": sample.revision,
            "assessment_id": assessment,
            "disposition": "risk_accepted",
            "rationale": "Exposure is within the voyage tolerance.",
        },
    )

    assert response.status_code == 201, response.text
    detail = sample.detail()
    assert detail["review_status"] == "risk_accepted"
    assert detail["decisions"][0]["assessment_id"] == assessment
    audit = sample.http.get(f"{sample.url}/audit").json()
    assert audit[0]["action"] == "decision_recorded"
    assert audit[0]["reason"] == "Exposure is within the voyage tolerance."


def test_a_change_after_a_decision_reopens_the_case(sample: CaseClient) -> None:
    test_decision_is_recorded_against_the_current_result(sample)

    sample.use_events("alternates/sof-start-t12.csv")

    detail = sample.detail()
    assert detail["review_status"] == "open"
    assert len(detail["decisions"]) == 1


def test_risk_cannot_be_accepted_on_a_stale_result(sample: CaseClient) -> None:
    assessment = sample.detail()["assessment"]["id"]
    sample.use_events("alternates/sof-start-t12.csv")

    response = sample.http.post(
        f"{sample.url}/decisions",
        json={
            "expected_revision": sample.revision,
            "assessment_id": assessment,
            "disposition": "risk_accepted",
            "rationale": "Accepting the old figure.",
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "stale_assessment"


def test_clarification_can_be_requested_while_blocked(sample: CaseClient) -> None:
    sample.use_events("alternates/sof-missing-disconnection.csv")

    response = sample.http.post(
        f"{sample.url}/decisions",
        json={
            "expected_revision": sample.revision,
            "assessment_id": None,
            "disposition": "clarification_requested",
            "rationale": "Ask the agent for the hose disconnection time.",
        },
    )

    assert response.status_code == 201


def test_an_approved_reading_replaces_the_older_proposal(sample: CaseClient) -> None:
    sale = sample.documents("sale")[0]
    sample.extract(sale["id"])
    assert sample.documents("sale")[0]["candidate"] is not None

    sample.approve_candidate(sale["id"])

    assert sample.documents("sale")[0]["candidate"] is None


def test_editing_one_approved_term_keeps_the_provenance_of_the_others(sample: CaseClient) -> None:
    approved = sample.documents("sale")[0]["approved"]
    values = {k: v for k, v in approved["values"].items() if v is not None}
    response = sample.http.post(
        f"{sample.url}/terms/review",
        json={
            "expected_revision": sample.revision,
            "document_id": sample.documents("sale")[0]["id"],
            "based_on_id": approved["id"],
            "values": {**values, "allowed_hours": "48"},
            "evidence": {k: v["span_id"] for k, v in approved["evidence"].items()},
            "rationale": "Side letter agreed 48 hours.",
        },
    )

    assert response.status_code == 200, response.text
    evidence = sample.documents("sale")[0]["approved"]["evidence"]
    assert evidence["allowed_hours"]["origin"] == "manual"
    assert evidence["allowed_hours"]["corrected"] is True
    assert evidence["daily_rate"]["origin"] == "sample"


def test_an_amendment_can_be_filed_again_after_its_base_was_replaced(sample: CaseClient) -> None:
    path = "golden/sale-amendment-accepted.pdf"
    amendment = sample.upload("sale", path, kind="amendment").json()
    sample.extract(amendment["id"])
    sample.approve_candidate(amendment["id"])
    assert sample.review_version(amendment, "accept").status_code == 200
    base = next(d for d in sample.documents("sale") if d["kind"] == "agreement")
    other = sample.upload("sale", "alternates/sale-lower-rate.pdf").json()
    sample.extract(other["id"])
    sample.approve_candidate(other["id"])
    sample.review_version(other, "accept", supersedes_id=base["id"])

    assert "amendment_without_base" in sample.blockers()
    assert sample.upload("sale", path, kind="amendment").status_code == 409

    assert sample.review_version(amendment, "reject").status_code == 200
    assert "amendment_without_base" not in sample.blockers()
    again = sample.upload("sale", path, kind="amendment")
    assert again.status_code == 201, again.text
    assert again.json()["amends_id"] == other["id"]
    assert sample.review_version(amendment, "accept").status_code == 409


def test_a_key_used_again_after_a_change_still_returns_its_own_run(sample: CaseClient) -> None:
    body = {"expected_revision": sample.revision}
    headers = {"Idempotency-Key": "retry-2"}
    sample.use_events("alternates/sof-start-t12.csv")
    body["expected_revision"] = sample.revision
    first = sample.http.post(f"{sample.url}/calculate", json=body, headers=headers).json()
    sample.use_events("alternates/sof-start-t4.csv")

    late = sample.http.post(f"{sample.url}/calculate", json=body, headers=headers).json()

    assert late["assessment"]["id"] == first["assessment"]["id"]
    assert late["assessment"]["uncovered_exposure"] == "5000.00"


def test_a_decision_made_while_blocked_is_reopened_by_the_next_change(sample: CaseClient) -> None:
    sample.use_events("alternates/sof-missing-disconnection.csv")
    decision = {
        "expected_revision": sample.revision,
        "assessment_id": None,
        "disposition": "clarification_requested",
        "rationale": "When were the hoses disconnected?",
    }
    assert sample.http.post(f"{sample.url}/decisions", json=decision).status_code == 201
    assert sample.detail()["review_status"] == "clarification_requested"

    sample.use_events("alternates/sof-start-t12.csv")

    assert sample.detail()["review_status"] == "open"
