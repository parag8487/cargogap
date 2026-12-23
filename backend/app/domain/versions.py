"""Decide which terms are operative for an agreement from its document versions.

Upload order never matters. Only versions a reviewer accepted take part, and accepted versions
that disagree block the calculation instead of the newest one winning.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from .blockers import Blocker
from .terms import FIELD_LABELS, TERM_FIELDS, Role, StartRule, TermValues


class VersionKind(StrEnum):
    AGREEMENT = "agreement"
    AMENDMENT = "amendment"


@dataclass(frozen=True, slots=True)
class VersionTerms:
    """One document version with its reviewer-approved terms, if it has any."""

    document_id: str
    label: str
    kind: VersionKind
    accepted: bool
    amends_id: str | None = None
    supersedes_id: str | None = None
    snapshot_id: str | None = None
    terms: TermValues | None = None
    evidence: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    open_flags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class TermSource:
    """Where an operative value came from."""

    document_id: str
    label: str
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AgreementTerms:
    role: Role
    terms: TermValues
    sources: Mapping[str, TermSource]
    document_ids: tuple[str, ...]
    snapshot_ids: tuple[str, ...]
    blockers: tuple[Blocker, ...]


def resolve_agreement(role: Role, versions: Sequence[VersionTerms]) -> AgreementTerms:
    """Overlay accepted amendments on the accepted base version of one agreement."""
    if not versions:
        return _blocked(
            role,
            Blocker(
                "agreement_missing",
                f"No {role.value} agreement has been uploaded.",
                f"Upload the {role.value} agreement as a text PDF.",
                role,
            ),
        )

    accepted = [version for version in versions if version.accepted]
    replaced = {version.supersedes_id for version in accepted if version.supersedes_id}
    live = [version for version in accepted if version.document_id not in replaced]
    bases = [version for version in live if version.kind is VersionKind.AGREEMENT]
    if not bases:
        return _blocked(
            role,
            Blocker(
                "agreement_not_accepted",
                f"No version of the {role.value} agreement has been accepted.",
                "Review the document and approve its terms.",
                role,
            ),
        )
    if len(bases) > 1:
        names = " and ".join(version.label for version in bases)
        return _blocked(
            role,
            Blocker(
                "conflicting_versions",
                f"{names} are both accepted, so the operative {role.value} agreement is unclear.",
                "Reject one version, or record which one supersedes the other.",
                role,
            ),
        )

    base = bases[0]
    amendments = [
        version
        for version in live
        if version.kind is VersionKind.AMENDMENT and version.amends_id == base.document_id
    ]
    operative = [base, *amendments]
    blockers = [
        *_document_blockers(role, operative),
        *_conflicts(role, amendments),
        *_contradictory_start(role, base, amendments),
        *_orphaned(role, live, base),
    ]

    values: dict[str, object] = {}
    sources: dict[str, TermSource] = {}
    for version in operative:
        for name, value in version.terms.stated() if version.terms else ():
            values[name] = value
            sources[name] = TermSource(
                version.document_id, version.label, version.evidence.get(name, ())
            )
    blockers.extend(
        Blocker(
            "evidence_missing",
            f"The {FIELD_LABELS[name]} in {source.label} has no cited evidence.",
            "Cite the paragraph that states this value.",
            role,
            name,
        )
        for name, source in sources.items()
        if not source.evidence_ids
    )
    return AgreementTerms(
        role=role,
        terms=TermValues(**values),  # type: ignore[arg-type]
        sources=sources,
        document_ids=tuple(version.document_id for version in operative),
        snapshot_ids=tuple(v.snapshot_id for v in operative if v.snapshot_id is not None),
        blockers=tuple(blockers),
    )


def _document_blockers(role: Role, operative: Sequence[VersionTerms]) -> list[Blocker]:
    blockers = [
        Blocker(
            "terms_not_reviewed",
            f"{version.label} has no approved interpretation.",
            "Review the document and approve or correct its terms.",
            role,
        )
        for version in operative
        if version.terms is None
    ]
    blockers.extend(
        Blocker(
            "unsupported_clause",
            f"{version.label}: {flag}",
            "Refer the clause for contract review, or record why it does not apply here.",
            role,
        )
        for version in operative
        for flag in version.open_flags
    )
    return blockers


def _conflicts(role: Role, amendments: Sequence[VersionTerms]) -> list[Blocker]:
    blockers = []
    for name in TERM_FIELDS:
        stated = [
            (version.label, getattr(version.terms, name))
            for version in amendments
            if version.terms is not None and getattr(version.terms, name) is not None
        ]
        if len({value for _, value in stated}) > 1:
            names = " and ".join(label for label, _ in stated)
            blockers.append(
                Blocker(
                    "conflicting_versions",
                    f"{names} are both accepted but state a different {FIELD_LABELS[name]}.",
                    "Reject one amendment, or record which one supersedes the other.",
                    role,
                    name,
                )
            )
    return blockers


def _orphaned(role: Role, live: Sequence[VersionTerms], base: VersionTerms) -> list[Blocker]:
    """An accepted amendment must never drop out quietly because its base was replaced."""
    return [
        Blocker(
            "amendment_without_base",
            f"{version.label} is accepted, but the version it amends is no longer in force.",
            "Withdraw it. If the change still applies, upload it again for the version in force.",
            role,
        )
        for version in live
        if version.kind is VersionKind.AMENDMENT and version.amends_id != base.document_id
    ]


def _contradictory_start(
    role: Role, base: VersionTerms, amendments: Sequence[VersionTerms]
) -> list[Blocker]:
    """A separate delay for a late NOR means the start rule cannot be a fixed one.

    The base's late delay is retired when an amendment sets the rule. A late delay in an amendment
    is not, whichever of the two was uploaded first.
    """
    amended = {v.terms.start_rule for v in amendments if v.terms and v.terms.start_rule}
    base_rule = base.terms.start_rule if base.terms else None
    fixed = StartRule.NOR_DELAY_OR_DISCHARGE
    is_fixed = fixed in amended if amended else base_rule is fixed
    if not is_fixed:
        return []
    return [
        Blocker(
            "contradictory_start_terms",
            f"{version.label} has a separate delay for a late NOR, but the start rule is recorded "
            "as one fixed delay.",
            "Choose the start rule that depends on the discharge window, or clear the late delay "
            "if the document does not state one.",
            role,
            "start_rule",
        )
        for version in (amendments if amended else (base, *amendments))
        if version.terms and version.terms.late_nor_delay_hours is not None
    ]


def _blocked(role: Role, blocker: Blocker) -> AgreementTerms:
    return AgreementTerms(role, TermValues(), {}, (), (), (blocker,))
