"""Golden acceptance cases and boundaries for the deterministic engine."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import pairwise

import pytest

from app.domain.events import EventInputs, NorValidity
from app.domain.laytime import Assessment, CaseScope, NorTiming, SegmentKind, assess
from app.domain.terms import Applicability, Role, StartRule
from app.domain.versions import AgreementTerms, VersionKind

from .builders import (
    CARGO,
    PORT,
    agreements,
    at,
    charter_terms,
    events,
    purchase_terms,
    sale_terms,
    version,
)

SCOPE = CaseScope(cargo_ref=CARGO, discharge_port=PORT)


def run(
    terms: dict[Role, AgreementTerms] | None = None, port_events: EventInputs | None = None
) -> Assessment:
    return assess(SCOPE, terms or agreements(), port_events or events())


def codes(result: Assessment) -> set[str]:
    return {blocker.code for blocker in result.blockers}


def test_baseline_amounts_match_the_specification() -> None:
    result = run()

    charter, sale = result.leg(Role.CHARTER), result.leg(Role.SALE)
    assert charter.start_at == at(6)
    assert charter.excess_hours == Decimal("174")
    assert charter.amount == Decimal("145000.00")
    assert sale.start_at == at(36)
    assert sale.excess_hours == Decimal("144")
    assert sale.amount == Decimal("120000.00")
    assert result.signed_difference == Decimal("25000.00")
    assert result.uncovered_exposure == Decimal("25000.00")
    assert result.blockers == ()


@pytest.mark.parametrize(
    ("changes", "outgoing", "incoming", "gap"),
    [
        ({"discharge_commenced": at(12)}, "145000.00", "140000.00", "5000.00"),
        ({"discharge_commenced": at(4)}, "146666.67", "146666.67", "0.00"),
        ({"hoses_disconnected": at(50)}, "6666.67", "0.00", "6666.67"),
        (
            {"idd_end": datetime(2030, 1, 10, 23, 59, tzinfo=UTC)},
            "145000.00",
            "145000.00",
            "0.00",
        ),
    ],
    ids=["start T+12", "start T+4", "end T+50", "in-window NOR"],
)
def test_golden_event_variations(
    changes: dict[str, object], outgoing: str, incoming: str, gap: str
) -> None:
    result = run(port_events=events(**changes))

    assert result.leg(Role.CHARTER).amount == Decimal(outgoing)
    assert result.leg(Role.SALE).amount == Decimal(incoming)
    assert result.uncovered_exposure == Decimal(gap)


def test_accepted_alignment_amendment_closes_the_gap() -> None:
    amendment = version(
        "sale-a1",
        replace(purchase_terms(), applicability=None, late_nor_delay_hours=Decimal("6")),
        kind=VersionKind.AMENDMENT,
        amends_id="sale-v1",
    )

    assert run(agreements(sale_extra=(amendment,))).uncovered_exposure == Decimal("0.00")


def test_unaccepted_amendment_leaves_the_gap_in_place() -> None:
    draft = version(
        "sale-a1",
        replace(purchase_terms(), applicability=None, late_nor_delay_hours=Decimal("6")),
        kind=VersionKind.AMENDMENT,
        amends_id="sale-v1",
        accepted=False,
    )

    assert run(agreements(sale_extra=(draft,))).uncovered_exposure == Decimal("25000.00")


def test_purchase_is_excluded_with_evidence_rather_than_counted_as_zero() -> None:
    leg = run().leg(Role.PURCHASE)

    assert leg.applicability is Applicability.NOT_APPLICABLE
    assert leg.amount is None
    assert leg.evidence["applicability"] == ("purchase-v1:applicability",)


@pytest.mark.parametrize(
    ("missing", "code"),
    [
        ("nor_tendered", "missing_event"),
        ("discharge_commenced", "missing_event"),
        ("hoses_disconnected", "missing_event"),
        ("idd_start", "missing_event"),
        ("idd_end", "missing_event"),
    ],
)
def test_missing_required_event_blocks_instead_of_returning_zero(missing: str, code: str) -> None:
    result = run(port_events=events(**{missing: None}))

    assert codes(result) == {code}
    assert result.blockers[0].field == missing
    assert result.uncovered_exposure is None
    assert result.legs == ()


def test_idd_is_not_required_when_no_agreement_depends_on_it() -> None:
    fixed = agreements(sale=charter_terms())

    result = run(fixed, events(idd_start=None, idd_end=None))

    assert result.uncovered_exposure == Decimal("0.00")


@pytest.mark.parametrize(
    ("terms", "code"),
    [
        ({"charter": charter_terms(cargo_ref="CG-999")}, "cargo_mismatch"),
        ({"sale": sale_terms(discharge_port="Port Solace")}, "port_mismatch"),
        ({"purchase": purchase_terms(cargo_ref="CG-999")}, "cargo_mismatch"),
        ({"sale": sale_terms(currency="EUR")}, "unsupported_currency"),
        ({"sale": sale_terms(start_rule=None)}, "missing_term"),
        ({"sale": sale_terms(late_nor_delay_hours=None)}, "missing_term"),
        ({"charter": charter_terms(daily_rate=None)}, "missing_term"),
        ({"charter": charter_terms(daily_rate=Decimal("0"))}, "invalid_term"),
        ({"charter": charter_terms(allowed_hours=Decimal("-1"))}, "invalid_term"),
        ({"sale": sale_terms(applicability=Applicability.UNRESOLVED)}, "applicability_unresolved"),
        ({"purchase": purchase_terms(applicability=None)}, "applicability_unresolved"),
        (
            {"purchase": purchase_terms(applicability=Applicability.APPLICABLE)},
            "purchase_recovery_unsupported",
        ),
        (
            {"charter": charter_terms(applicability=Applicability.NOT_APPLICABLE)},
            "charter_must_apply",
        ),
    ],
)
def test_unsupported_or_unclear_terms_block(terms: dict[str, object], code: str) -> None:
    result = run(agreements(**terms))  # type: ignore[arg-type]

    assert code in codes(result)
    assert result.uncovered_exposure is None


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"hoses_disconnected": at(40)}, "end_before_commencement"),
        ({"hoses_disconnected": at(48)}, "end_before_commencement"),
        ({"discharge_commenced": at(-1)}, "commencement_before_nor"),
        ({"nor_tendered": datetime(2030, 1, 7, 23, 59, tzinfo=UTC)}, "early_nor_unsupported"),
        ({"idd_end": datetime(2030, 1, 7, tzinfo=UTC)}, "idd_window_invalid"),
        ({"nor_validity": NorValidity.DISPUTED}, "nor_validity_unconfirmed"),
        ({"nor_validity": NorValidity.UNREVIEWED}, "nor_validity_unconfirmed"),
        ({"single_full_parcel": False}, "assumption_unconfirmed"),
        ({"continuous_time": False}, "assumption_unconfirmed"),
        ({"no_post_disconnection_delay": False}, "assumption_unconfirmed"),
        ({"cargo_ref": "CG-999"}, "cargo_mismatch"),
        ({"discharge_port": "Port Solace"}, "port_mismatch"),
    ],
)
def test_event_problems_block(changes: dict[str, object], code: str) -> None:
    result = run(port_events=events(**changes))

    assert code in codes(result)
    assert result.uncovered_exposure is None


@pytest.mark.parametrize(
    ("nor", "timing"),
    [
        (datetime(2030, 1, 8, tzinfo=UTC), NorTiming.IN_WINDOW),
        (datetime(2030, 1, 9, 23, 59, tzinfo=UTC), NorTiming.IN_WINDOW),
        (datetime(2030, 1, 10, tzinfo=UTC), NorTiming.LATE),
    ],
    ids=["window opens", "window closes (inclusive)", "one minute late"],
)
def test_nor_window_boundaries(nor: datetime, timing: NorTiming) -> None:
    assert run(port_events=events(nor_tendered=nor)).leg(Role.SALE).nor_timing is timing


def test_unused_free_time_produces_no_demurrage() -> None:
    result = run(port_events=events(discharge_commenced=at(5), hoses_disconnected=at(41)))

    assert result.leg(Role.CHARTER).excess_hours == Decimal("0")
    assert result.leg(Role.CHARTER).amount == Decimal("0.00")
    assert result.uncovered_exposure == Decimal("0.00")


def test_partial_exhaustion_charges_only_the_excess() -> None:
    result = run(port_events=events(hoses_disconnected=at(78)))

    assert result.leg(Role.CHARTER).amount == Decimal("30000.00")
    assert result.leg(Role.SALE).amount == Decimal("5000.00")


def test_different_rates_and_a_negative_difference_are_not_reported_as_profit() -> None:
    result = run(agreements(sale=sale_terms(daily_rate=Decimal("30000"))))

    assert result.leg(Role.SALE).amount == Decimal("180000.00")
    assert result.signed_difference == Decimal("-35000.00")
    assert result.uncovered_exposure == Decimal("0.00")


def test_sale_without_recovery_leaves_the_whole_charter_amount_uncovered() -> None:
    result = run(agreements(sale=sale_terms(applicability=Applicability.NOT_APPLICABLE)))

    assert result.leg(Role.SALE).amount is None
    assert result.uncovered_exposure == Decimal("145000.00")


def test_rounding_is_half_up_to_the_cent_and_the_statement_foots() -> None:
    result = run(port_events=events(discharge_commenced=at(12), hoses_disconnected=at(80)))

    charter, sale = result.leg(Role.CHARTER).amount, result.leg(Role.SALE).amount
    assert (charter, sale) == (Decimal("31666.67"), Decimal("26666.67"))
    assert result.signed_difference == Decimal("5000.00")


def test_an_exact_half_cent_rounds_up() -> None:
    # One second beyond the allowance at USD 432 a day is exactly half a cent.
    one_second_over = at(42) + timedelta(seconds=1)
    result = run(
        agreements(charter=charter_terms(daily_rate=Decimal("432"))),
        events(discharge_commenced=at(12), hoses_disconnected=one_second_over),
    )

    assert result.leg(Role.CHARTER).amount == Decimal("0.01")


def test_each_side_is_rounded_before_the_subtraction() -> None:
    # 8 h and 4 h of excess: 6,666.67 less 3,333.33. Rounding only the difference gives 3,333.33.
    result = run(port_events=events(discharge_commenced=at(10), hoses_disconnected=at(50)))

    assert result.leg(Role.CHARTER).amount == Decimal("6666.67")
    assert result.leg(Role.SALE).amount == Decimal("3333.33")
    assert result.signed_difference == Decimal("3333.34")


def test_trace_segments_are_contiguous_and_cover_nor_to_disconnection() -> None:
    segments = run().leg(Role.SALE).segments

    assert [segment.kind for segment in segments] == [
        SegmentKind.WAITING,
        SegmentKind.FREE,
        SegmentKind.CHARGEABLE,
    ]
    assert segments[0].start_at == at(0)
    assert segments[-1].end_at == at(216)
    assert all(a.end_at == b.start_at for a, b in pairwise(segments))


def test_every_assessment_carries_limitations_and_a_rule_version() -> None:
    for result in (run(), run(port_events=events(nor_tendered=None))):
        assert result.rule_version
        assert result.limitations


def test_same_rule_family_is_available_to_both_sides() -> None:
    result = run(agreements(sale=charter_terms(nor_delay_hours=Decimal("12"))))

    assert result.leg(Role.SALE).start_rule is StartRule.NOR_DELAY_OR_DISCHARGE
    assert result.leg(Role.SALE).start_at == at(12)


def test_no_reviewed_events_is_one_clear_blocker() -> None:
    result = assess(SCOPE, agreements(), None)

    assert [blocker.code for blocker in result.blockers] == ["events_missing"]


@pytest.mark.parametrize(
    ("seconds", "timing"),
    [(-60, NorTiming.IN_WINDOW), (30, NorTiming.IN_WINDOW), (60, NorTiming.LATE)],
)
def test_the_closing_minute_of_the_window_counts_as_inside(seconds: int, timing: NorTiming) -> None:
    closes = at(0) - timedelta(minutes=1)
    result = run(
        port_events=events(idd_end=closes, nor_tendered=closes + timedelta(seconds=seconds))
    )

    assert result.leg(Role.SALE).nor_timing is timing


@pytest.mark.parametrize(
    ("discharge", "end", "charter", "sale"),
    [
        (0, 36, "0.00", "0.00"),  # laytime used exactly, from discharge at NOR itself
        (6, 42, "0.00", "0.00"),  # discharge at the very moment the charter clock starts
        (6, 43, "833.33", "833.33"),
    ],
)
def test_boundaries_where_a_clock_starts_or_the_allowance_ends(
    discharge: int, end: int, charter: str, sale: str
) -> None:
    result = run(port_events=events(discharge_commenced=at(discharge), hoses_disconnected=at(end)))

    assert result.leg(Role.CHARTER).amount == Decimal(charter)
    assert result.leg(Role.SALE).amount == Decimal(sale)


def test_no_allowance_charges_from_the_first_minute() -> None:
    terms = agreements(charter=charter_terms(allowed_hours=Decimal(0)))

    assert run(terms).leg(Role.CHARTER).excess_hours == Decimal(210)
