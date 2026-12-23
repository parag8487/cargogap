"""Live extraction with the provider simulated and everything else real.

``FunctionModel`` stands in for the network call only. These tests show how the application treats
model output and failures. They say nothing about how accurate a real model is.
"""

import json
from collections.abc import Callable
from typing import Any

import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import text

from app.extraction.agent import AgentLimits, AgentReader

from .client import CaseClient

LIMITS = AgentLimits(timeout_seconds=5, max_requests=6, max_total_tokens=40_000)
Respond = Callable[[list[ModelMessage], AgentInfo], ModelResponse]


def use_model(sample: CaseClient, respond: Respond, limits: AgentLimits = LIMITS) -> None:
    state = sample.http.app.state  # type: ignore[attr-defined]
    model = FunctionModel(respond, model_name="simulated")
    state.live_reader = AgentReader(lambda: model, "simulated", state.session_factory, limits)


def sale_id(sample: CaseClient) -> str:
    document_id: str = sample.documents("sale")[0]["id"]
    return document_id


def tool_results(messages: list[ModelMessage]) -> list[ToolReturnPart]:
    return [part for m in messages for part in m.parts if isinstance(part, ToolReturnPart)]


def read_then_answer(document_id: str, answer: Callable[[list[Any]], dict[str, Any]]) -> Respond:
    """A cooperative model: read page 1 through MCP, then answer from what came back."""

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        results = tool_results(messages)
        if not results:
            arguments = {"document_id": document_id, "page": 1}
            return ModelResponse([ToolCallPart("get_evidence", arguments)])
        content = results[0].content
        page = json.loads(content) if isinstance(content, str) else content
        return ModelResponse([ToolCallPart(info.output_tools[0].name, answer(page["paragraphs"]))])

    return respond


def cite(paragraphs: list[Any], quote: str, value: object) -> dict[str, object]:
    ref = next(p["ref"] for p in paragraphs if quote in p["text"])
    return {"value": value, "paragraph": ref, "quote": quote}


def test_a_model_reading_becomes_a_candidate_and_nothing_more(sample: CaseClient) -> None:
    document_id = sale_id(sample)

    def answer(paragraphs: list[Any]) -> dict[str, Any]:
        return {
            "role": cite(paragraphs, "Sales agreement", "sale"),
            "daily_rate": cite(paragraphs, "USD 20,000 per day", "20000"),
            "allowed_hours": {"value": "36", "paragraph": "p1.1", "quote": "invented words"},
        }

    use_model(sample, read_then_answer(document_id, answer))

    response = sample.extract(document_id, "model")

    assert response.status_code == 201, response.text
    run = response.json()
    assert run["model_name"] == "simulated"
    assert [call["tool"] for call in run["tool_trace"]] == ["get_evidence"]
    assert run["input_tokens"] is not None
    assert len(run["notes"]) == 1
    document = sample.documents("sale")[0]
    assert document["candidate"]["origin"] == "model"
    assert document["candidate"]["values"]["daily_rate"] == "20000.00"
    assert document["candidate"]["values"]["allowed_hours"] is None
    assert document["approved"]["origin"] == "sample"
    assert sample.detail()["assessment"]["stale_at"] is None


def test_model_concerns_block_until_reviewed(sample: CaseClient) -> None:
    document_id = sale_id(sample)

    def answer(paragraphs: list[Any]) -> dict[str, Any]:
        issue = {"kind": "ambiguity", "description": "The window has no year.", "paragraph": None}
        return {"issues": [issue]}

    use_model(sample, read_then_answer(document_id, answer))
    sample.extract(document_id, "model")

    assert "unsupported_clause" in sample.blockers()
    assert sample.detail()["assessment"]["stale_at"] is not None


def test_no_key_gives_a_specific_error_and_leaves_manual_review_open(sample: CaseClient) -> None:
    response = sample.extract(sale_id(sample), "model")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "model_not_configured"
    assert sample.extract(sale_id(sample), "pattern").status_code == 201


def failing(error: Exception) -> Respond:
    def respond(_: list[ModelMessage], __: AgentInfo) -> ModelResponse:
        raise error

    return respond


def test_model_that_never_answers_properly_is_reported(sample: CaseClient) -> None:
    use_model(sample, lambda _m, _i: ModelResponse([TextPart("The rate is about 20k.")]))
    before = sample.documents("sale")[0]

    response = sample.extract(sale_id(sample), "model")

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "model_invalid_output"
    after = sample.documents("sale")[0]
    assert after["last_run"]["status"] == "failed"
    assert after["candidate"] is None
    assert after["approved"] == before["approved"]


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "model_auth_failed"),
        # Gemini reports a wrong key as 400, and an unknown model is usually 404.
        (400, "model_request_refused"),
        (404, "model_request_refused"),
        (429, "model_rate_limited"),
        (500, "model_unavailable"),
    ],
)
def test_provider_failures_are_named(sample: CaseClient, status: int, code: str) -> None:
    use_model(sample, failing(ModelHTTPError(status, "simulated", {"secret": "body"})))

    response = sample.extract(sale_id(sample), "model")

    assert response.status_code == 502
    assert response.json()["error"]["code"] == code
    assert "body" not in response.text


def test_a_slow_model_times_out(sample: CaseClient) -> None:
    import asyncio

    async def respond(_: list[ModelMessage], __: AgentInfo) -> ModelResponse:
        await asyncio.sleep(5)
        raise AssertionError("should have been cancelled")

    limits = AgentLimits(timeout_seconds=0.2, max_requests=6, max_total_tokens=40_000)
    use_model(sample, respond, limits)  # type: ignore[arg-type]

    response = sample.extract(sale_id(sample), "model")

    assert response.status_code == 504
    assert response.json()["error"]["code"] == "model_timeout"


def test_a_model_that_loops_hits_its_budget(sample: CaseClient) -> None:
    document_id = sale_id(sample)

    def respond(_: list[ModelMessage], __: AgentInfo) -> ModelResponse:
        return ModelResponse(
            [ToolCallPart("get_evidence", {"document_id": document_id, "page": 1})]
        )

    use_model(sample, respond)

    response = sample.extract(document_id, "model")

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "model_budget_exceeded"


def test_live_runs_are_limited_per_hour(sample: CaseClient) -> None:
    settings = sample.http.app.state.settings  # type: ignore[attr-defined]
    settings.llm_runs_per_hour = 1
    use_model(sample, read_then_answer(sale_id(sample), lambda _: {"issues": []}))

    assert sample.extract(sale_id(sample), "model").status_code == 201
    assert sample.extract(sale_id(sample), "model").status_code == 429


# --- Narrative --------------------------------------------------------------------------------


def narrate(text: str) -> Respond:
    """Check the figures through the calculator tool, then write the given text."""

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if not tool_results(messages):
            prompt = str(messages[0])
            identifiers = json.loads(prompt[prompt.index("{") : prompt.index("}") + 1])
            return ModelResponse([ToolCallPart("calculate_scenario", identifiers)])
        return ModelResponse([ToolCallPart(info.output_tools[0].name, {"paragraphs": [text]})])

    return respond


def explain(sample: CaseClient) -> Any:
    return sample.http.post(f"{sample.url}/explain", json={})


def test_a_narrative_that_repeats_engine_figures_is_returned(sample: CaseClient) -> None:
    use_model(sample, narrate("The sale recovers USD 120,000.00 of USD 145,000.00."))

    response = explain(sample)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["paragraphs"] == ["The sale recovers USD 120,000.00 of USD 145,000.00."]
    assert [call["tool"] for call in body["tool_trace"]] == ["calculate_scenario"]


@pytest.mark.parametrize("figure", ["USD 26,000", "$30,000", "26000.00", "USD 25k"])
def test_a_narrative_with_its_own_figures_is_refused(sample: CaseClient, figure: str) -> None:
    use_model(sample, narrate(f"The gap is {figure}."))

    response = explain(sample)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "unverified_figures"


def test_a_stale_result_is_not_narrated(sample: CaseClient) -> None:
    use_model(sample, narrate("Fine."))
    sample.use_events("alternates/sof-start-t12.csv")

    assert explain(sample).status_code == 409


def test_an_unexpected_failure_does_not_leave_the_run_open(sample: CaseClient) -> None:
    use_model(sample, failing(RuntimeError("a bug, not a provider problem")))

    with pytest.raises(RuntimeError):
        sample.extract(sale_id(sample), "model")

    run = sample.documents("sale")[0]["last_run"]
    assert (run["status"], run["error_code"]) == ("failed", "internal_error")


def test_descriptions_count_against_the_hourly_limit_even_when_they_fail(
    sample: CaseClient,
) -> None:
    sample.http.app.state.settings.llm_runs_per_hour = 2  # type: ignore[attr-defined]
    use_model(sample, failing(ModelHTTPError(500, "simulated")))

    statuses = [sample.http.post(f"{sample.url}/explain", json={}).status_code for _ in range(3)]

    assert statuses == [502, 502, 429]


def test_the_model_limit_can_be_shared_by_every_workspace(sample: CaseClient) -> None:
    sample.http.app.state.settings.llm_total_runs_per_hour = 1  # type: ignore[attr-defined]
    use_model(sample, failing(ModelHTTPError(500, "simulated")))

    assert sample.http.post(f"{sample.url}/explain", json={}).status_code == 502
    refused = sample.http.post(f"{sample.url}/explain", json={})

    assert refused.status_code == 429
    assert "Try again later" in refused.json()["error"]["message"]


def test_no_transaction_stays_open_while_the_model_answers(sample: CaseClient) -> None:
    sessions = sample.http.app.state.session_factory  # type: ignore[attr-defined]
    waiting: list[int] = []

    def respond(_: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        with sessions() as other:
            waiting.append(
                other.scalar(
                    text(
                        "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                        "AND state LIKE 'idle in transaction%'"
                    )
                )
            )
        return ModelResponse([ToolCallPart(info.output_tools[0].name, {})])

    use_model(sample, respond)

    assert sample.extract(sale_id(sample), "model").status_code == 201
    assert waiting == [0]


def test_a_new_concern_on_a_cleared_paragraph_blocks_again(sample: CaseClient) -> None:
    document_id = sale_id(sample)

    def concern(description: str) -> Callable[[list[Any]], dict[str, Any]]:
        return lambda _: {"issues": [{"kind": "ambiguity", "description": description}]}

    def open_flags() -> list[str]:
        flags = sample.http.get(f"{sample.url}/documents/{document_id}").json()["flags"]
        return [flag["message"] for flag in flags if flag["state"] == "open"]

    use_model(sample, read_then_answer(document_id, concern("The window is not defined.")))
    assert sample.extract(document_id, "model").status_code == 201
    assert open_flags() == ["The window is not defined."]
    flag = sample.http.get(f"{sample.url}/documents/{document_id}").json()["flags"][0]["id"]
    dismissed = [{"flag_id": flag, "reason": "Defined in clause 2."}]
    sample.extract(document_id)
    cleared = sample.approve_candidate(document_id, dismissed_flags=dismissed)
    assert cleared.status_code == 200, cleared.text

    assert sample.extract(document_id, "model").status_code == 201
    assert open_flags() == []
    use_model(sample, read_then_answer(document_id, concern("The rate appears twice.")))
    assert sample.extract(document_id, "model").status_code == 201
    assert open_flags() == ["The rate appears twice."]


def test_a_reading_that_cannot_be_stored_is_marked_as_failed(
    sample: CaseClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: object) -> None:
        raise RuntimeError("storing went wrong")

    monkeypatch.setattr("app.services.extraction._store_candidate", fail)

    with pytest.raises(RuntimeError):
        sample.extract(sale_id(sample))

    run = sample.documents("sale")[0]["last_run"]
    assert (run["status"], run["error_code"]) == ("failed", "internal_error")


@pytest.mark.parametrize(
    "sentence",
    ["The gap is 26000 USD.", "The gap is EUR 25,000.00.", "The gap is 26 thousand dollars."],
)
def test_amounts_are_checked_however_they_are_written(sample: CaseClient, sentence: str) -> None:
    use_model(sample, narrate(sentence))

    assert explain(sample).status_code == 502


def test_a_long_reference_from_a_model_is_refused_as_an_answer(sample: CaseClient) -> None:
    document_id = sale_id(sample)

    def answer(paragraphs: list[Any]) -> dict[str, Any]:
        return {"cargo_ref": cite(paragraphs, "Sales agreement", "X" * 60)}

    use_model(sample, read_then_answer(document_id, answer))

    assert sample.extract(document_id, "model").status_code == 502
    assert sample.documents("sale")[0]["last_run"]["status"] == "failed"
