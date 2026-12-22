"""Builders for the golden case. Each test states only what it varies."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.domain.events import EventInputs, NorValidity
from app.domain.terms import Applicability, Role, StartRule, TermValues
from app.domain.versions import AgreementTerms, VersionKind, VersionTerms, resolve_agreement

NOR = datetime(2030, 1, 10, tzinfo=UTC)
CARGO = "CG-001"
PORT = "Port Meridian"


def at(hours: float) -> datetime:
    """Timestamp at T+hours, where T is the golden NOR."""
    return NOR + timedelta(hours=hours)


def charter_terms(**changes: object) -> TermValues:
    base = TermValues(
        applicability=Applicability.APPLICABLE,
        cargo_ref=CARGO,
        discharge_port=PORT,
        currency="USD",
        daily_rate=Decimal("20000"),
        allowed_hours=Decimal("36"),
        start_rule=StartRule.NOR_DELAY_OR_DISCHARGE,
        nor_delay_hours=Decimal("6"),
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def sale_terms(**changes: object) -> TermValues:
    base = replace(
        charter_terms(),
        start_rule=StartRule.IDD_CONDITIONAL,
        late_nor_delay_hours=Decimal("36"),
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def purchase_terms(**changes: object) -> TermValues:
    base = TermValues(
        applicability=Applicability.NOT_APPLICABLE, cargo_ref=CARGO, discharge_port=PORT
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def version(
    document_id: str,
    terms: TermValues | None,
    *,
    kind: VersionKind = VersionKind.AGREEMENT,
    accepted: bool = True,
    amends_id: str | None = None,
    supersedes_id: str | None = None,
    open_flags: tuple[str, ...] = (),
    evidence: dict[str, tuple[str, ...]] | None = None,
) -> VersionTerms:
    if evidence is None and terms is not None:
        evidence = {name: (f"{document_id}:{name}",) for name, _ in terms.stated()}
    return VersionTerms(
        document_id=document_id,
        label=document_id,
        kind=kind,
        accepted=accepted,
        amends_id=amends_id,
        supersedes_id=supersedes_id,
        snapshot_id=f"snap-{document_id}" if terms is not None else None,
        terms=terms,
        evidence=evidence or {},
        open_flags=open_flags,
    )


def agreements(
    *,
    charter: TermValues | None = None,
    sale: TermValues | None = None,
    purchase: TermValues | None = None,
    sale_extra: tuple[VersionTerms, ...] = (),
) -> dict[Role, AgreementTerms]:
    return {
        Role.PURCHASE: resolve_agreement(
            Role.PURCHASE, [version("purchase-v1", purchase or purchase_terms())]
        ),
        Role.CHARTER: resolve_agreement(
            Role.CHARTER, [version("charter-v1", charter or charter_terms())]
        ),
        Role.SALE: resolve_agreement(
            Role.SALE, [version("sale-v1", sale or sale_terms()), *sale_extra]
        ),
    }


def events(**changes: object) -> EventInputs:
    base = EventInputs(
        cargo_ref=CARGO,
        discharge_port=PORT,
        nor_tendered=NOR,
        idd_start=datetime(2030, 1, 8, tzinfo=UTC),
        idd_end=datetime(2030, 1, 9, 23, 59, tzinfo=UTC),
        discharge_commenced=at(48),
        hoses_disconnected=at(216),
        nor_validity=NorValidity.VALID,
        single_full_parcel=True,
        continuous_time=True,
        no_post_disconnection_delay=True,
    )
    return replace(base, **changes)  # type: ignore[arg-type]
