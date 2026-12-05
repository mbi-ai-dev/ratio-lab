"""VfGH, review of regulations (Art 139 B-VG), case numbers V …/YYYY."""

import re

from bench.kinds import CaseKind, register
from bench.ris import outcome
from bench.ris.split import ProcedureType


def _input_flags(input_text: str, procedure: str | None, headnote: str | None) -> list[str]:
    # an ex-officio review states the court's preliminary concerns in section I
    return ["ex_officio"] if procedure == ProcedureType.EX_OFFICIO.value else []


def _case_outcome(items: list[outcome.OutcomeItem]) -> str | None:
    found = outcome.case_outcome(items)
    return found.value if found else None


KIND = register(
    CaseKind(
        key="vfgh_art139",
        label="Verordnungsprüfung (Art 139 B-VG)",
        court="vfgh",
        case_number=re.compile(r"^\s*V\s?\d+(?:-\d+)?/\d{4}"),
        outcome_items=outcome.outcome_items,
        case_outcome=_case_outcome,
        outcome_labels={
            "unlawful": "gesetzwidrig",
            "partly_unlawful": "teilweise gesetzwidrig",
            "dismissed": "abgewiesen",
            "rejected": "zurückgewiesen",
            "discontinued": "eingestellt",
        },
        item_labels={
            "annulled": "aufgehoben",
            "was_unlawful": "war gesetzwidrig",
            "not_annulled": "nicht aufgehoben",
            "dismissed": "abgewiesen",
            "rejected": "zurückgewiesen",
            "discontinued": "eingestellt",
        },
        flips={"unlawful": "dismissed", "dismissed": "unlawful"},
        spruch_texts={
            "unlawful": "Die angefochtene Verordnungsbestimmung wird als gesetzwidrig aufgehoben "
            "(oder: war gesetzwidrig).",
            "dismissed": "Der Antrag wird abgewiesen.",
        },
        input_flags=_input_flags,
        application_request=lambda section_one: outcome.application_request(section_one).as_dict(),
        flag_labels={
            "ex_officio": "Prüfung von Amts wegen (Eingabe verrät die vorläufige Sicht des VfGH)",
        },
        auto_exclude=frozenset({"ex_officio"}),
    )
)
