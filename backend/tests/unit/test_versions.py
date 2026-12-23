"""Only explicitly accepted versions decide the operative terms."""

from decimal import Decimal

from app.domain.terms import Role, StartRule, TermValues
from app.domain.versions import AgreementTerms, VersionKind, VersionTerms, resolve_agreement

from .builders import sale_terms, version


def amendment(document_id: str, hours: str, **options: object) -> VersionTerms:
    return version(
        document_id,
        TermValues(late_nor_delay_hours=Decimal(hours)),
        kind=VersionKind.AMENDMENT,
        **{"amends_id": "sale-v1", **options},  # type: ignore[arg-type]
    )


def resolve(*versions: VersionTerms) -> AgreementTerms:
    return resolve_agreement(Role.SALE, list(versions))


def codes(resolved: AgreementTerms) -> list[str]:
    return [blocker.code for blocker in resolved.blockers]


BASE = version("sale-v1", sale_terms())


def test_accepted_amendment_changes_only_the_fields_it_states() -> None:
    resolved = resolve(BASE, amendment("a1", "6"))

    assert resolved.terms.late_nor_delay_hours == Decimal("6")
    assert resolved.terms.daily_rate == Decimal("20000")
    assert resolved.sources["late_nor_delay_hours"].document_id == "a1"
    assert resolved.sources["daily_rate"].document_id == "sale-v1"
    assert resolved.snapshot_ids == ("snap-sale-v1", "snap-a1")


def test_draft_amendment_is_ignored() -> None:
    resolved = resolve(BASE, amendment("a1", "6", accepted=False))

    assert resolved.terms.late_nor_delay_hours == Decimal("36")
    assert resolved.snapshot_ids == ("snap-sale-v1",)


def test_contradictory_accepted_amendments_block() -> None:
    assert codes(resolve(BASE, amendment("a1", "6"), amendment("a2", "12"))) == [
        "conflicting_versions"
    ]


def test_agreeing_accepted_amendments_do_not_conflict() -> None:
    assert codes(resolve(BASE, amendment("a1", "6"), amendment("a2", "6"))) == []


def test_explicit_supersession_resolves_the_contradiction() -> None:
    resolved = resolve(BASE, amendment("a1", "6"), amendment("a2", "12", supersedes_id="a1"))

    assert resolved.blockers == ()
    assert resolved.terms.late_nor_delay_hours == Decimal("12")


def test_two_accepted_base_versions_block_until_one_supersedes_the_other() -> None:
    second = version("sale-v2", sale_terms(daily_rate=Decimal("25000")))
    assert codes(resolve(BASE, second)) == ["conflicting_versions"]

    replacement = version(
        "sale-v2", sale_terms(daily_rate=Decimal("25000")), supersedes_id="sale-v1"
    )
    assert resolve(BASE, replacement).terms.daily_rate == Decimal("25000")


def test_an_accepted_amendment_to_a_replaced_base_blocks_instead_of_vanishing() -> None:
    replacement = version("sale-v2", sale_terms(), supersedes_id="sale-v1")

    resolved = resolve(BASE, amendment("a1", "6"), replacement)

    assert resolved.terms.late_nor_delay_hours == Decimal("36")
    assert codes(resolved) == ["amendment_without_base"]
    assert codes(resolve(BASE, amendment("a1", "6", accepted=False), replacement)) == []


def test_missing_and_unreviewed_agreements_block() -> None:
    assert codes(resolve()) == ["agreement_missing"]
    assert codes(resolve(version("sale-v1", sale_terms(), accepted=False))) == [
        "agreement_not_accepted"
    ]
    assert codes(resolve(version("sale-v1", None))) == ["terms_not_reviewed"]


def test_accepted_amendment_without_reviewed_terms_blocks() -> None:
    unreviewed = version("a1", None, kind=VersionKind.AMENDMENT, amends_id="sale-v1")

    assert codes(resolve(BASE, unreviewed)) == ["terms_not_reviewed"]


def test_open_flags_on_an_operative_document_block() -> None:
    flagged = version("sale-v1", sale_terms(), open_flags=("Weather exception in clause 7",))

    assert codes(resolve(flagged)) == ["unsupported_clause"]


def test_flags_on_a_draft_do_not_block() -> None:
    draft = amendment("a1", "6", accepted=False, open_flags=("Weather exception",))

    assert codes(resolve(BASE, draft)) == []


def test_a_stated_value_without_evidence_blocks() -> None:
    bare = version("sale-v1", sale_terms(), evidence={})

    assert "evidence_missing" in codes(resolve(bare))


def test_a_fixed_start_rule_beside_a_separate_late_delay_blocks() -> None:
    fixed = StartRule.NOR_DELAY_OR_DISCHARGE
    contradictory = version("sale-v1", sale_terms(start_rule=fixed))

    assert codes(resolve(contradictory)) == ["contradictory_start_terms"]

    base = version("sale-v1", sale_terms(start_rule=fixed, late_nor_delay_hours=None))
    assert codes(resolve(base, amendment("a1", "6"))) == ["contradictory_start_terms"]


def test_an_amendment_may_replace_a_conditional_rule_with_a_fixed_one() -> None:
    replacement = version(
        "a1",
        TermValues(start_rule=StartRule.NOR_DELAY_OR_DISCHARGE, nor_delay_hours=Decimal("6")),
        kind=VersionKind.AMENDMENT,
        amends_id="sale-v1",
    )

    assert codes(resolve(BASE, replacement)) == []


def test_contradictory_amendments_block_in_either_upload_order() -> None:
    late_delay = amendment("a1", "12")
    fixed_rule = version(
        "a2",
        TermValues(start_rule=StartRule.NOR_DELAY_OR_DISCHARGE, nor_delay_hours=Decimal("6")),
        kind=VersionKind.AMENDMENT,
        amends_id="sale-v1",
    )

    assert codes(resolve(BASE, late_delay, fixed_rule)) == ["contradictory_start_terms"]
    assert codes(resolve(BASE, fixed_rule, late_delay)) == ["contradictory_start_terms"]


def test_an_amendment_can_repair_a_contradictory_base() -> None:
    base = version("sale-v1", sale_terms(start_rule=StartRule.NOR_DELAY_OR_DISCHARGE))
    repair = version(
        "a1",
        TermValues(start_rule=StartRule.IDD_CONDITIONAL),
        kind=VersionKind.AMENDMENT,
        amends_id="sale-v1",
    )

    assert codes(resolve(base, repair)) == []
