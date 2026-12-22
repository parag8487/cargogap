"""The MCP tools, called through a real MCP client session."""

import asyncio
import json
import uuid
from typing import Any

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from app.integrations.mcp_server import CASE_TOOLS, build_case_server
from app.services.actor import Actor

from .client import CaseClient

ACTOR = Actor("Local reviewer", "local")


def call(sample: CaseClient, tool: str, *, actor: Actor = ACTOR, **arguments: Any) -> Any:
    factory = sample.http.app.state.session_factory  # type: ignore[attr-defined]
    server = build_case_server(factory, actor, uuid.UUID(sample.id))

    async def run() -> Any:
        async with Client(server) as client:
            result = await client.call_tool(tool, arguments)
            return json.loads(result.content[0].text)  # type: ignore[union-attr]

    return asyncio.run(run())


def test_only_the_read_only_case_tools_are_exposed(sample: CaseClient) -> None:
    factory = sample.http.app.state.session_factory  # type: ignore[attr-defined]

    async def list_tools() -> list[Any]:
        async with Client(build_case_server(factory, ACTOR, uuid.UUID(sample.id))) as client:
            return list(await client.list_tools())

    tools = asyncio.run(list_tools())

    assert {tool.name for tool in tools} == set(CASE_TOOLS)
    assert all(tool.annotations.read_only_hint for tool in tools)


def test_get_evidence_returns_cited_paragraphs(sample: CaseClient) -> None:
    charter = sample.documents("charter")[0]["id"]

    page = call(sample, "get_evidence", document_id=charter, page=1)

    assert page["page_count"] == 1
    assert any("36 running hours" in p["text"] for p in page["paragraphs"])


def test_get_agreement_returns_operative_terms(sample: CaseClient) -> None:
    agreement = call(sample, "get_agreement", case_id=sample.id, role="sale")

    assert agreement["terms"]["late_nor_delay_hours"]["value"] == "36.00"
    assert [d["status"] for d in agreement["documents"]] == ["accepted", "draft"]


def test_get_port_events_returns_confirmed_times(sample: CaseClient) -> None:
    events = call(sample, "get_port_events", case_id=sample.id)

    assert events["events"]["nor_tendered"]["occurred_at"] == "2030-01-10T00:00:00Z"


def test_calculate_scenario_uses_an_approved_snapshot(sample: CaseClient) -> None:
    detail = sample.detail()

    result = call(
        sample,
        "calculate_scenario",
        case_id=sample.id,
        approved_snapshot_id=detail["assessment"]["id"],
        event_version_id=detail["events"]["confirmed"]["id"],
    )

    assert result["uncovered_exposure"] == "25000.00"


def test_calculate_scenario_refuses_unconfirmed_events(sample: CaseClient) -> None:
    proposed = sample.import_events("alternates/sof-start-t12.csv").json()

    with pytest.raises(ToolError, match="confirmed"):
        call(
            sample,
            "calculate_scenario",
            case_id=sample.id,
            approved_snapshot_id=sample.detail()["assessment"]["id"],
            event_version_id=proposed["id"],
        )


def test_tools_refuse_any_other_case(sample: CaseClient) -> None:
    other = sample.http.post("/api/samples/golden?fresh=true").json()["id"]
    foreign_document = CaseClient(sample.http, other).documents("sale")[0]["id"]

    with pytest.raises(ToolError, match="not part of this case"):
        call(sample, "get_agreement", case_id=other, role="sale")
    with pytest.raises(ToolError, match="no such document"):
        call(sample, "get_evidence", document_id=foreign_document, page=1)


def test_tools_refuse_an_actor_from_another_workspace(sample: CaseClient) -> None:
    with pytest.raises(ToolError, match="does not exist"):
        call(
            sample,
            "get_agreement",
            actor=Actor("Someone else", "elsewhere"),
            case_id=sample.id,
            role="sale",
        )
