"""VfGH, complaints against decisions of administrative courts (Art 144 B-VG), E …/YYYY.

Only judgments with the four-part structure (I. Sachverhalt, Beschwerde und Vorverfahren /
II. Rechtslage / III. Erwägungen / IV. Ergebnis) are processed automatically; the split
rejects the others (no "Rechtslage"). Rulings declining a complaint (Art 144 Abs 2) are
Beschlüsse and excluded like every procedural ruling.
"""

import re

from bench.kinds import CaseKind, register
from bench.ris import outcome144
from bench.ris.outcome import OutcomeItem

# Section I tells that the court itself opened a review of the applied law in this matter:
# the outcome follows from it (like the ex-officio regulation reviews of Art 139).
_FOLLOW_UP = re.compile(
    r"von Amts wegen (?:ein|das)\s+(?:Gesetzes|Verordnungs)prüfungsverfahren"
    r"|aus Anlass (?:dieser|der vorliegenden|des vorliegenden) (?:Beschwerde|Verfahren)"
    r"|Prüfungsbeschluss",
    re.I,
)
# a norm review is mentioned, e.g. as the complainant's suggestion: for the admin to check
_REVIEW_MENTIONED = re.compile(r"Anlassfall|(?:Gesetzes|Verordnungs|Normen)prüfungsverfahren", re.I)


def _input_flags(input_text: str, procedure: str | None, headnote: str | None) -> list[str]:
    # the RIS gives follow-up cases the headnote „Aufhebung … im Anlassfall“
    if _FOLLOW_UP.search(input_text) or re.search(r"\bAnlassfall", headnote or ""):
        return ["follow_up"]
    if _REVIEW_MENTIONED.search(input_text):
        return ["review_mentioned"]
    return []


def _case_outcome(items: list[OutcomeItem]) -> str | None:
    found = outcome144.case_outcome(items)
    return found.value if found else None


KIND = register(
    CaseKind(
        key="vfgh_art144",
        label="Beschwerde gegen Entscheidungen der Verwaltungsgerichte (Art 144 B-VG)",
        court="vfgh",
        case_number=re.compile(r"^\s*E\s?\d+(?:-\d+)?/\d{4}"),
        outcome_items=outcome144.outcome_items,
        case_outcome=_case_outcome,
        outcome_labels={
            "violated": "in einem Recht verletzt",
            "partly_violated": "teilweise verletzt",
            "not_violated": "nicht verletzt",
            "rejected": "zurückgewiesen",
            "declined": "Behandlung abgelehnt",
            "discontinued": "eingestellt",
        },
        item_labels={
            "violated": "verletzt, aufgehoben",
            "not_violated": "nicht verletzt",
            "dismissed": "abgewiesen",
            "dismissed_ceded": "abgewiesen, an den VwGH abgetreten",
            "declined": "Behandlung abgelehnt",
            "rejected": "zurückgewiesen",
            "discontinued": "eingestellt",
        },
        flips={"violated": "not_violated", "not_violated": "violated"},
        spruch_texts={
            "violated": "Die beschwerdeführende Partei ist durch das angefochtene Erkenntnis in "
            "einem verfassungsgesetzlich gewährleisteten Recht oder wegen Anwendung einer "
            "rechtswidrigen generellen Norm in ihren Rechten verletzt worden. Das Erkenntnis "
            "wird aufgehoben.",
            "not_violated": "Die beschwerdeführende Partei ist durch das angefochtene Erkenntnis "
            "weder in einem verfassungsgesetzlich gewährleisteten Recht noch wegen Anwendung "
            "einer rechtswidrigen generellen Norm in ihren Rechten verletzt worden. Die "
            "Beschwerde wird abgewiesen.",
        },
        input_flags=_input_flags,
        flag_labels={
            "follow_up": "Anlassfall: der VfGH hat in dieser Sache selbst eine Normprüfung "
            "eingeleitet (Eingabe verrät das Ergebnis)",
            "review_mentioned": "Eingabe erwähnt eine Normprüfung "
            "(prüfen, ob sie das Ergebnis verrät)",
            "ablehnung": "Ablehnung der Behandlung (Art 144 Abs 2 B-VG)",
        },
        auto_exclude=frozenset({"follow_up", "ablehnung"}),
    )
)
