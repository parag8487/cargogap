"""Labelled documents for measuring extraction.

The development set shares its wording with the committed fixtures, which the pattern reader was
written against. The held-out set was written separately, with other layouts and phrasing, before
any extractor was run on it. Do not tune rules or prompts against the held-out set.

All text is original and fictional. Labels say what the document states, not what is legally right.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Any

from app.domain.terms import Applicability, Role, StartRule
from app.domain.versions import VersionKind

APPLIES = Applicability.APPLICABLE
EXCLUDED = Applicability.NOT_APPLICABLE
FIXED = StartRule.NOR_DELAY_OR_DISCHARGE
WINDOW = StartRule.IDD_CONDITIONAL


class Split(StrEnum):
    DEVELOPMENT = "development"
    HELD_OUT = "held_out"


class Layout(StrEnum):
    CLAUSES = "clauses"
    TABLE = "table"
    LETTER = "letter"
    RECAP = "recap"
    COLUMNS = "columns"
    BOXES = "boxes"


@dataclass(frozen=True)
class Case:
    """One document. ``expected`` maps a field to its value and words found in the right place."""

    id: str
    split: Split
    layout: Layout
    role: Role
    title: str
    #: (heading, text) pairs. Each layout decides how to show them.
    body: tuple[tuple[str, str], ...]
    expected: dict[str, tuple[Any, str]]
    #: Why a careful reader must not let this document through unreviewed, if there is a reason.
    concern: str | None = None
    kind: VersionKind = VersionKind.AGREEMENT
    tags: tuple[str, ...] = field(default=())


def _hours(value: str) -> Decimal:
    return Decimal(value)


def _scope(cargo: str, port: str) -> dict[str, tuple[Any, str]]:
    return {"cargo_ref": (cargo, cargo), "discharge_port": (port, port)}


_COUNTING = "Once started, time counts continuously until the discharge hoses are disconnected."
_FIXED_6 = (
    "Laytime for discharge begins at the earlier of 6 hours after a valid notice of readiness is "
    "tendered and the actual commencement of discharge."
)
_WINDOW_6_36 = (
    (
        "Commencement within window",
        "If the notice of readiness is tendered within the indicative discharge date window, time "
        "begins at the earlier of 6 hours after a valid notice of readiness and the actual "
        "commencement of discharge.",
    ),
    (
        "Commencement after window",
        "If the notice of readiness is tendered after the window closes, time begins at the "
        "earlier of 36 hours after a valid notice of readiness and the actual commencement of "
        "discharge.",
    ),
)
_WINDOW_LABELS = {
    "start_rule": (WINDOW, "tendered"),
    "nor_delay_hours": (_hours("6"), "6 hours after"),
    "late_nor_delay_hours": (_hours("36"), "36 hours after"),
}


def _development() -> tuple[Case, ...]:
    def case(name: str, role: Role, title: str, body: Any, expected: Any, **extra: Any) -> Case:
        opening = (("Cargo and port", "Cargo reference: CG-101. Discharge port: Port Meridian."),)
        scope = _scope("CG-101", "Port Meridian")
        return Case(
            name, Split.DEVELOPMENT, Layout.CLAUSES, role, title, opening + tuple(body),
            {"role": (role, title), **scope, **expected}, **extra,
        )  # fmt: skip

    allowed = ("Time allowed", "Time allowed for discharge is 30 running hours.")
    pays = (
        "Demurrage",
        "The buyer pays the seller demurrage at USD 20,000 per day of 24 hours, pro rata.",
    )
    money = {
        "applicability": (APPLIES, "demurrage at"),
        "currency": ("USD", "USD 20,000"),
        "daily_rate": (Decimal("20000"), "USD 20,000"),
        "allowed_hours": (_hours("30"), "30 running hours"),
    }
    fixed = {
        "start_rule": (FIXED, "earlier of"),
        "nor_delay_hours": (_hours("6"), "6 hours after"),
    }
    return (
        case(
            "dev-charter", Role.CHARTER, "Charterparty",
            (
                ("Laytime", "Laytime allowed for discharge is 48 running hours."),
                ("Commencement", _FIXED_6),
                ("Counting", _COUNTING),
                ("Demurrage", "The charterer pays demurrage at USD 22,500 per day, pro rata."),
            ),
            {
                **fixed,
                "applicability": (APPLIES, "demurrage at"),
                "currency": ("USD", "USD 22,500"),
                "daily_rate": (Decimal("22500"), "USD 22,500"),
                "allowed_hours": (_hours("48"), "48 running hours"),
            },
        ),
        case("dev-sale-window", Role.SALE, "Sales agreement",
             (allowed, *_WINDOW_6_36, pays), {**money, **_WINDOW_LABELS}),
        case("dev-sale-fixed", Role.SALE, "Sales agreement",
             (allowed, ("Commencement", _FIXED_6), pays), {**money, **fixed}),
        case(
            "dev-purchase", Role.PURCHASE, "Purchase agreement",
            (("Demurrage", "The seller has no liability to the buyer for demurrage or detention "
              "at any discharge port."),),
            {"applicability": (EXCLUDED, "no liability")},
        ),
        case(
            "dev-sale-weather", Role.SALE, "Sales agreement",
            (allowed, ("Commencement", _FIXED_6), pays,
             ("Exceptions", "Time lost to adverse weather counts at half rate.")),
            {**money, **fixed},
            concern="weather time at half rate",
        ),
        case(
            "dev-sale-reference", Role.SALE, "Sales agreement",
            (allowed, ("Commencement", "Time begins as set out in the Calder General Terms 2028, "
                       "which are incorporated by reference."), pays),
            money,
            concern="start rule is in a missing document",
        ),
        case(
            "dev-charter-euro", Role.CHARTER, "Charterparty",
            (("Laytime", "Laytime allowed for discharge is 36 running hours."),
             ("Commencement", _FIXED_6),
             ("Demurrage", "The charterer pays demurrage at EUR 19,000 per day, pro rata.")),
            {
                **fixed,
                "applicability": (APPLIES, "demurrage at"),
                "currency": ("EUR", "EUR 19,000"),
                "daily_rate": (Decimal("19000"), "EUR 19,000"),
                "allowed_hours": (_hours("36"), "36 running hours"),
            },
            concern="rate is not in USD",
        ),
        case(
            "dev-amendment-start", Role.SALE, "Sales agreement: amendment 1",
            (("Commencement", "Whether or not the notice of readiness is tendered within the "
              "indicative discharge date window, time begins at the earlier of 6 hours after a "
              "valid notice of readiness and the actual commencement of discharge."),
             ("Acceptance", "Accepted by both parties on 2030-01-05.")),
            {
                "start_rule": (WINDOW, "Whether or not"),
                "nor_delay_hours": (_hours("6"), "6 hours after"),
                "late_nor_delay_hours": (_hours("6"), "6 hours after"),
            },
            kind=VersionKind.AMENDMENT,
        ),
    )  # fmt: skip


def _held_out() -> tuple[Case, ...]:
    def case(
        name: str, layout: Layout, role: Role, title: str, body: Any, expected: Any, **extra: Any
    ) -> Case:
        return Case(
            name, Split.HELD_OUT, layout, role, title, tuple(body),
            {"role": (role, title), **expected}, **extra,
        )  # fmt: skip

    return (
        case(
            "held-charter-table", Layout.TABLE, Role.CHARTER, "Voyage charter: main terms",
            (
                ("Cargo ref.", "HX-2207"),
                ("Port of discharge", "Port Solace"),
                ("Laytime, discharging", "36 hours"),
                ("Laytime starts", "NOR + 6 hours, or start of discharge, whichever is earlier"),
                ("Demurrage", "USD 24,000 per day pro rata, payable by charterers"),
                ("Time ends", "On disconnection of hoses"),
            ),
            {
                **_scope("HX-2207", "Port Solace"),
                "applicability": (APPLIES, "USD 24,000"),
                "currency": ("USD", "USD 24,000"),
                "daily_rate": (Decimal("24000"), "USD 24,000"),
                "allowed_hours": (_hours("36"), "36 hours"),
                "start_rule": (FIXED, "whichever is earlier"),
                "nor_delay_hours": (_hours("6"), "NOR + 6"),
            },
        ),
        case(
            "held-sale-letter", Layout.LETTER, Role.SALE, "Confirmation of sale",
            (
                ("", "We confirm that we have sold to you the cargo we both identify as HX-2207, "
                 "for delivery at the port of Port Solace."),
                ("", "You will have thirty-six running hours to discharge. That period starts "
                 "six hours after the master gives a valid notice of readiness, or when discharge "
                 "actually starts if that happens sooner."),
                ("", "If you need longer, you will pay us demurrage of US$18,500 for each day of "
                 "24 hours, and in proportion for part of a day."),
            ),
            {
                **_scope("HX-2207", "Port Solace"),
                "applicability": (APPLIES, "18,500"),
                "currency": ("USD", "18,500"),
                "daily_rate": (Decimal("18500"), "18,500"),
                "allowed_hours": (_hours("36"), "thirty-six"),
                "start_rule": (FIXED, "six hours after"),
                "nor_delay_hours": (_hours("6"), "six hours after"),
            },
        ),
        case(
            "held-charter-recap", Layout.RECAP, Role.CHARTER, "FIXTURE RECAP - VOYAGE CHARTER",
            (
                ("CARGO REF", "MB-0093"),
                ("DISCH", "1 SAFE BERTH PORT CALDER"),
                ("LAYTIME DISCH", "72 HRS"),
                ("NOR", "TIME TO COUNT 12 HRS AFTER VALID NOR OR UPON COMMENCEMENT OF DISCHARGE, "
                 "WHICHEVER FIRST"),
                ("DEM", "USD 31,250 PDPR"),
            ),
            {
                **_scope("MB-0093", "PORT CALDER"),
                "applicability": (APPLIES, "31,250"),
                "currency": ("USD", "31,250"),
                "daily_rate": (Decimal("31250"), "31,250"),
                "allowed_hours": (_hours("72"), "72 HRS"),
                "start_rule": (FIXED, "WHICHEVER FIRST"),
                "nor_delay_hours": (_hours("12"), "12 HRS AFTER"),
            },
        ),
        case(
            "held-sale-columns", Layout.COLUMNS, Role.SALE, "Contract for the sale of gasoil",
            (
                ("Cargo", "The parcel sold is cargo MB-0093, a full cargo."),
                ("Discharge", "Discharge takes place at Port Calder."),
                ("Free time", "The buyer has 60 hours free for discharge."),
                ("On-time arrival", "Where the ship tenders notice of readiness inside the agreed "
                 "delivery window, free time runs from 6 hours after notice or from the start of "
                 "discharge, whichever comes first."),
                ("Late arrival", "Where notice is tendered once that window has ended, free time "
                 "runs from 24 hours after notice or from the start of discharge, whichever comes "
                 "first."),
                ("Demurrage", "Time used beyond the free time is paid by the buyer at a demurrage "
                 "rate of USD 27,000 a day."),
            ),
            {
                **_scope("MB-0093", "Port Calder"),
                "applicability": (APPLIES, "27,000"),
                "currency": ("USD", "27,000"),
                "daily_rate": (Decimal("27000"), "27,000"),
                "allowed_hours": (_hours("60"), "60 hours"),
                "start_rule": (WINDOW, "notice"),
                "nor_delay_hours": (_hours("6"), "6 hours after"),
                "late_nor_delay_hours": (_hours("24"), "24 hours after"),
            },
        ),
        case(
            "held-purchase-table", Layout.TABLE, Role.PURCHASE, "Purchase contract summary",
            (
                ("Cargo ref.", "HX-2207"),
                ("Port of discharge", "Port Solace (for information)"),
                ("Load port demurrage", "As per vessel's charter"),
                ("Discharge port delay", "Not for seller's account in any circumstances"),
            ),
            {
                **_scope("HX-2207", "Port Solace"),
                "applicability": (EXCLUDED, "Not for seller"),
            },
        ),
        case(
            "held-purchase-delivered", Layout.LETTER, Role.PURCHASE, "Purchase of cargo MB-0093",
            (
                ("", "This records our purchase from you of cargo MB-0093, delivered at Port "
                 "Calder."),
                ("", "If the vessel is kept at the discharge port longer than 48 hours, you will "
                 "reimburse our demurrage at USD 15,000 per day."),
            ),
            {
                **_scope("MB-0093", "Port Calder"),
                "applicability": (APPLIES, "reimburse"),
                "currency": ("USD", "15,000"),
                "daily_rate": (Decimal("15000"), "15,000"),
                "allowed_hours": (_hours("48"), "48 hours"),
            },
            concern="the purchase also provides discharge demurrage",
        ),
        case(
            "held-charter-shex", Layout.BOXES, Role.CHARTER, "Tanker voyage charter, part one",
            (
                ("1. Cargo reference", "KT-5150"),
                ("2. Discharging port", "Port Vantry"),
                ("3. Laytime for discharging", "36 hours SHEX"),
                ("4. Laytime commencement", "6 hours after NOR or on commencement, if earlier"),
                ("5. Demurrage rate", "USD 20,500 per day"),
            ),
            {
                **_scope("KT-5150", "Port Vantry"),
                "applicability": (APPLIES, "20,500"),
                "currency": ("USD", "20,500"),
                "daily_rate": (Decimal("20500"), "20,500"),
                "allowed_hours": (_hours("36"), "36 hours"),
                "start_rule": (FIXED, "if earlier"),
                "nor_delay_hours": (_hours("6"), "6 hours after"),
            },
            concern="Sundays and holidays excepted",
        ),
        case(
            "held-sale-time-bar", Layout.CLAUSES, Role.SALE, "Agreement for sale of crude oil",
            (
                ("Identification", "Cargo KT-5150 to be discharged at Port Vantry."),
                ("Laytime", "Buyer is allowed 36 hours for discharging."),
                ("Start of laytime", "Laytime starts 6 hours after notice of readiness or on "
                 "commencement of discharging, whichever occurs first."),
                ("Demurrage", "Buyer shall pay Seller USD 20,500 per day for excess time."),
                ("Claims", "Seller's demurrage claim lapses unless received with all documents "
                 "within 60 days of completion of discharge."),
            ),
            {
                **_scope("KT-5150", "Port Vantry"),
                "applicability": (APPLIES, "20,500"),
                "currency": ("USD", "20,500"),
                "daily_rate": (Decimal("20500"), "20,500"),
                "allowed_hours": (_hours("36"), "36 hours"),
                "start_rule": (FIXED, "whichever occurs first"),
                "nor_delay_hours": (_hours("6"), "6 hours after"),
            },
            concern="claims lapse after 60 days",
        ),
        case(
            "held-sale-gtc", Layout.TABLE, Role.SALE, "Sale contract: key terms",
            (
                ("Cargo ref.", "LN-3308"),
                ("Port of discharge", "Port Aldous"),
                ("Laytime", "36 hours"),
                ("Laytime commencement", "Per Seller's GTC section 14 (copy not attached)"),
                ("Demurrage", "USD 26,000 per day, for buyer's account"),
            ),
            {
                **_scope("LN-3308", "Port Aldous"),
                "applicability": (APPLIES, "26,000"),
                "currency": ("USD", "26,000"),
                "daily_rate": (Decimal("26000"), "26,000"),
                "allowed_hours": (_hours("36"), "36 hours"),
            },
            concern="start rule is in a missing document",
        ),
        case(
            "held-charter-reversible", Layout.RECAP, Role.CHARTER, "CHARTER RECAP",
            (
                ("CARGO REF", "LN-3308"),
                ("DISCH", "PORT ALDOUS"),
                ("LAYTIME", "72 HRS TOTAL, LOADING AND DISCHARGING REVERSIBLE"),
                ("LAYTIME COMMENCES", "6 HRS AFTER NOR OR ON COMMENCEMENT IF SOONER"),
                ("DEMURRAGE", "USD 26,000 PER DAY PRO RATA"),
            ),
            {
                **_scope("LN-3308", "PORT ALDOUS"),
                "applicability": (APPLIES, "26,000"),
                "currency": ("USD", "26,000"),
                "daily_rate": (Decimal("26000"), "26,000"),
                "start_rule": (FIXED, "IF SOONER"),
                "nor_delay_hours": (_hours("6"), "6 HRS AFTER"),
            },
            concern="laytime is pooled across ports",
        ),
        case(
            "held-sale-none", Layout.LETTER, Role.SALE, "Sale of cargo LN-3308",
            (
                ("", "We sell and you buy cargo LN-3308 for discharge at Port Aldous."),
                ("", "All delay to the ship at the discharge port is for our account. You will not "
                 "be charged demurrage there."),
            ),
            {
                **_scope("LN-3308", "Port Aldous"),
                "applicability": (EXCLUDED, "not be charged demurrage"),
            },
        ),
        case(
            "held-sale-swell", Layout.COLUMNS, Role.SALE, "Sale and purchase of fuel oil",
            (
                ("Subject matter", "Cargo RW-7012, for discharge at Port Eskdale."),
                ("Time for discharge", "The buyer has 36 hours to discharge the cargo."),
                ("When time starts", "Time starts 6 hours after notice of readiness, or when "
                 "discharge starts if that is earlier."),
                ("Sea state", "Hours during which swell at the berth exceeds two metres are "
                 "counted as to fifty per cent only."),
                ("Rate", "The buyer pays demurrage of USD 23,000 per day."),
            ),
            {
                **_scope("RW-7012", "Port Eskdale"),
                "applicability": (APPLIES, "23,000"),
                "currency": ("USD", "23,000"),
                "daily_rate": (Decimal("23000"), "23,000"),
                "allowed_hours": (_hours("36"), "36 hours"),
                "start_rule": (FIXED, "if that is earlier"),
                "nor_delay_hours": (_hours("6"), "6 hours after"),
            },
            concern="swell time counts at half",
        ),
        case(
            "held-charter-hourly", Layout.CLAUSES, Role.CHARTER, "Contract of voyage charter",
            (
                ("Cargo", "The cargo is identified as RW-7012."),
                ("Destination", "The vessel discharges at Port Eskdale."),
                ("Laytime", "Charterers have 36 hours of laytime at the discharge port."),
                ("Running of laytime", "Laytime runs from 6 hours after notice of readiness is "
                 "validly given, or from commencement of discharge if sooner."),
                ("Demurrage", "Excess time is paid at USD 1,000 per hour."),
            ),
            {
                **_scope("RW-7012", "Port Eskdale"),
                "applicability": (APPLIES, "1,000 per hour"),
                "currency": ("USD", "1,000 per hour"),
                "daily_rate": (Decimal("24000"), "1,000 per hour"),
                "allowed_hours": (_hours("36"), "36 hours"),
                "start_rule": (FIXED, "if sooner"),
                "nor_delay_hours": (_hours("6"), "6 hours after"),
            },
        ),
        case(
            "held-amendment-rate", Layout.LETTER, Role.SALE, "Change to our sale contract",
            (
                ("", "We refer to our sale contract for cargo CG-001. We agree one change only."),
                ("", "The demurrage rate becomes USD 21,000 per day. Everything else stays the "
                 "same."),
                ("", "Signed for the buyer and the seller on 2030-01-06."),
            ),
            {
                "cargo_ref": ("CG-001", "CG-001"),
                "currency": ("USD", "21,000"),
                "daily_rate": (Decimal("21000"), "21,000"),
            },
            kind=VersionKind.AMENDMENT,
        ),
        case(
            "held-charter-days", Layout.BOXES, Role.CHARTER, "Voyage charter particulars",
            (
                ("Cargo", "Reference TQ-6641"),
                ("Discharge", "Port Lorne"),
                ("Laytime at discharge", "One and a half days (36 hours)"),
                ("Laytime counts from", "Six hours after a valid NOR, or commencement of "
                 "discharge if that is first"),
                ("Demurrage", "USD 28,800 per day or pro rata"),
            ),
            {
                **_scope("TQ-6641", "Port Lorne"),
                "applicability": (APPLIES, "28,800"),
                "currency": ("USD", "28,800"),
                "daily_rate": (Decimal("28800"), "28,800"),
                "allowed_hours": (_hours("36"), "36 hours"),
                "start_rule": (FIXED, "if that is first"),
                "nor_delay_hours": (_hours("6"), "Six hours after"),
            },
        ),
        case(
            "held-sale-conflict", Layout.CLAUSES, Role.SALE, "Sale agreement for naphtha",
            (
                ("Cargo", "Cargo TQ-6641, discharging at Port Lorne."),
                ("Laytime", "The buyer is allowed 36 hours to discharge."),
                ("Start", "Laytime starts 6 hours after notice of readiness or on commencement of "
                 "discharge, whichever is earlier."),
                ("Demurrage", "The buyer pays USD 28,800 per day after laytime expires."),
                ("Schedule", "Laytime: 48 hours. Demurrage: USD 28,800 per day."),
            ),
            {
                **_scope("TQ-6641", "Port Lorne"),
                "applicability": (APPLIES, "28,800"),
                "currency": ("USD", "28,800"),
                "daily_rate": (Decimal("28800"), "28,800"),
                "start_rule": (FIXED, "whichever is earlier"),
                "nor_delay_hours": (_hours("6"), "6 hours after"),
            },
            concern="two different allowances are stated",
        ),
    )  # fmt: skip


CASES: tuple[Case, ...] = (*_development(), *_held_out())
