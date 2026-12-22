"""Read-only MCP tools for one case.

A server is built for a single actor and case, and every tool checks its arguments against that
scope before reading. There is no tool that writes, fetches a URL, or touches a file or shell.
"""

from __future__ import annotations

import uuid
from collections.abc import Collection
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from sqlalchemy.orm import Session

from app.domain.terms import Role
from app.errors import AppError
from app.persistence.models import Case
from app.persistence.session import SessionFactory
from app.services import assessments, cases, views
from app.services.actor import Actor

CASE_TOOLS = ("get_agreement", "get_evidence", "get_port_events", "calculate_scenario")

_READ_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)


class CaseTools:
    """The tool implementations, bound to one actor and one case."""

    def __init__(self, sessions: SessionFactory, actor: Actor, case_id: uuid.UUID) -> None:
        self._sessions = sessions
        self._actor = actor
        self._case_id = case_id

    def get_agreement(self, case_id: uuid.UUID, role: Role) -> dict[str, Any]:
        """Return an agreement's operative reviewed terms and its document versions."""
        with self._sessions() as session:
            detail = views.case_detail(session, self._case(session, case_id))
        agreement = next(item for item in detail.agreements if item.role is role)
        return {
            "role": role.value,
            "terms": {
                name: {
                    "value": term.value.value if hasattr(term.value, "value") else str(term.value),
                    "document_id": str(term.document_id),
                    "paragraph": term.evidence.ref if term.evidence else None,
                }
                for name, term in agreement.operative.items()
            },
            "documents": [
                {
                    "document_id": str(document.id),
                    "label": document.label,
                    "status": document.status.value,
                    "operative": document.operative,
                }
                for document in agreement.documents
            ],
        }

    def get_evidence(self, document_id: uuid.UUID, page: int) -> dict[str, Any]:
        """Return the numbered paragraphs on one page of a document in this case."""
        with self._sessions() as session:
            document = _checked(
                cases.get_document, session, self._case(session, self._case_id), document_id
            )
            if not 1 <= page <= document.page_count:
                raise ToolError(f"This document has {document.page_count} page(s).")
            return {
                "document_id": str(document.id),
                "page": page,
                "page_count": document.page_count,
                "paragraphs": [
                    {"ref": span.ref, "text": span.text}
                    for span in document.spans
                    if span.page == page
                ],
            }

    def get_port_events(self, case_id: uuid.UUID) -> dict[str, Any]:
        """Return the confirmed port events and what the reviewer attested."""
        with self._sessions() as session:
            confirmed = views.case_detail(session, self._case(session, case_id)).events.confirmed
        if confirmed is None:
            raise ToolError("This case has no confirmed port events.")
        fields = {"id", "version_no", "nor_validity", "basis"}
        return {
            **confirmed.model_dump(mode="json", include=fields),
            "events": {
                event.event.value: event.model_dump(mode="json", exclude={"event"})
                for event in confirmed.events
            },
        }

    def calculate_scenario(
        self, case_id: uuid.UUID, approved_snapshot_id: uuid.UUID, event_version_id: uuid.UUID
    ) -> dict[str, Any]:
        """Re-run the engine on a stored result's approved terms and a confirmed event version."""
        with self._sessions() as session:
            case = self._case(session, case_id)
            scenario = _checked(
                assessments.recalculate, session, case, approved_snapshot_id, event_version_id
            )
        figures: dict[str, Any] = scenario.model_dump(mode="json", exclude={"trace"})
        return figures

    def _case(self, session: Session, case_id: uuid.UUID) -> Case:
        if case_id != self._case_id:
            raise ToolError("That record is not part of this case.")
        case: Case = _checked(cases.get_case, session, self._actor, case_id)
        return case


def build_case_server(
    sessions: SessionFactory,
    actor: Actor,
    case_id: uuid.UUID,
    tools: Collection[str] = CASE_TOOLS,
) -> MCPServer[Any]:
    """Create a server that exposes only the named tools for only this case."""
    server: MCPServer[Any] = MCPServer("cargogap-case", log_level=None)
    implementation = CaseTools(sessions, actor, case_id)
    for name in CASE_TOOLS:
        if name in tools:
            server.tool(name=name, annotations=_READ_ONLY)(getattr(implementation, name))
    return server


def _checked(operation: Any, *arguments: Any) -> Any:
    """Pass a refusal to the caller as a tool error, without internal details."""
    try:
        return operation(*arguments)
    except AppError as error:
        raise ToolError(error.message) from None
