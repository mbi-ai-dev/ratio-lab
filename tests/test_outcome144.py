"""Outcome rules for complaints under Art 144 B-VG and the case-kind registry.

The Spruch texts are abridged from real judgments (RIS, 2025–2026)."""

import pytest

from bench import kinds
from bench.ris import outcome144
from bench.ris.outcome import problems

VIOLATED = [
    "I. Der Beschwerdeführer ist durch das angefochtene Erkenntnis im verfassungsgesetzlich "
    "gewährleisteten Recht auf Gleichheit aller Staatsbürger vor dem Gesetz verletzt worden.",
    "Das Erkenntnis wird aufgehoben.",
    "II. Der Bund (Bundesminister für Inneres) ist schuldig, dem Beschwerdeführer zuhanden "
    "seines Rechtsvertreters die mit € 2.856,– bestimmten Prozesskosten binnen 14 Tagen bei "
    "sonstiger Exekution zu ersetzen.",
]
NOT_VIOLATED_CEDED = [
    "I. Der Beschwerdeführer ist durch das angefochtene Erkenntnis weder in einem "
    "verfassungsgesetzlich gewährleisteten Recht noch wegen Anwendung einer rechtswidrigen "
    "generellen Norm in seinen Rechten verletzt worden.",
    "II. Die Beschwerde wird abgewiesen und dem Verwaltungsgerichtshof zur Entscheidung darüber "
    "abgetreten, ob der Beschwerdeführer durch das angefochtene Erkenntnis in einem sonstigen "
    "Recht verletzt worden ist.",
]
PARTLY = [
    "I. Der Beschwerdeführer ist durch das angefochtene Erkenntnis im verfassungsgesetzlich "
    "gewährleisteten Recht auf Entscheidung durch den gesetzlichen Richter verletzt worden.",
    "Das Erkenntnis wird insoweit aufgehoben.",
    "II. 1. Im Übrigen wird die Behandlung der Beschwerde abgelehnt.",
    "2. Insoweit wird die Beschwerde dem Verwaltungsgerichtshof zur Entscheidung abgetreten.",
    "III. Das Land Niederösterreich ist schuldig, dem Beschwerdeführer zuhanden seines "
    "Rechtsvertreters die mit € 2.856,– bestimmten Prozesskosten zu ersetzen.",
]
# the item quotes a dismissal by the lower court; the VfGH annuls: violated
QUOTED_DISMISSAL = [
    "I. 1. Die Beschwerde wird zurückgewiesen, soweit sie sich gegen Spruchpunkt A)I) richtet.",
    "2. Die beschwerdeführende Partei ist durch die Spruchpunkte A)II) und A)III) des "
    "angefochtenen Erkenntnisses, soweit damit die Beschwerde gegen den Bescheid abgewiesen "
    "wurde, im verfassungsgesetzlich gewährleisteten Recht auf Meinungsfreiheit verletzt "
    "worden. Das Erkenntnis wird insoweit aufgehoben.",
]


@pytest.mark.parametrize(
    ("spruch", "expected", "items"),
    [
        (VIOLATED, "violated", ["violated", None]),
        (NOT_VIOLATED_CEDED, "not_violated", ["not_violated", "dismissed_ceded"]),
        (PARTLY, "partly_violated", ["violated", "declined", None, None]),
        (QUOTED_DISMISSAL, "partly_violated", ["rejected", "violated"]),
        (["Die Beschwerde wird zurückgewiesen."], "rejected", ["rejected"]),
    ],
)
def test_outcome(spruch: list[str], expected: str, items: list[str | None]) -> None:
    found = outcome144.outcome_items(spruch)
    assert [i.outcome for i in found] == items
    assert not problems(found)
    assert outcome144.case_outcome(found) == expected


def test_costs_are_accessory_even_when_they_mention_rights() -> None:
    (item,) = outcome144.outcome_items(
        ["Der Bund ist schuldig, die mit € 2.000,– bestimmten Prozesskosten zu ersetzen."]
    )
    assert item.outcome is None and item.accessory


@pytest.mark.parametrize(
    ("case_number", "key"),
    [
        ("V251/2025 (V251/2025-8)", "vfgh_art139"),
        ("V103-113/2025", "vfgh_art139"),
        ("E1909/2025", "vfgh_art144"),
        ("E3119/2025 ua", "vfgh_art144"),
        ("G186/2024", None),
        ("WI2/2025", None),
    ],
)
def test_kind_for_case_number(case_number: str, key: str | None) -> None:
    kind = kinds.kind_for(case_number)
    assert (kind.key if kind else None) == key


def test_follow_up_cases_are_flagged() -> None:
    kind = kinds.KINDS["vfgh_art144"]
    text = (
        "Aus Anlass dieser Beschwerde leitete der Verfassungsgerichtshof von Amts wegen ein "
        "Verordnungsprüfungsverfahren ein und hob mit Erkenntnis vom 27. Februar 2025 … auf."
    )
    assert kind.input_flags(text, None, None) == ["follow_up"]
    assert kind.input_flags(
        "Der Beschwerdeführer regt ein Gesetzesprüfungsverfahren an.", None, None
    ) == ["review_mentioned"]
    assert kind.input_flags("Sachverhalt ohne Normprüfung.", None, None) == []
    headnote = "Aufhebung des angefochtenen Erkenntnisses im Anlassfall"
    assert kind.input_flags("Sachverhalt.", None, headnote) == ["follow_up"]
    assert "follow_up" in kinds.auto_exclude()


def test_flips_are_symmetric() -> None:
    for kind in kinds.KINDS.values():
        for a, b in kind.flips.items():
            assert kind.flips[b] == a
            assert a in kind.outcome_labels and b in kind.outcome_labels


def test_spoiler_phrases_are_neutralised_and_recorded() -> None:
    from bench.ris.leak import neutralise

    text, hits = neutralise(
        "Der VfGH hat über die – zulässige – Beschwerde erwogen. Der (zulässige) Antrag. "
        "Gegen das Erkenntnis ist eine Beschwerde zulässig."
    )
    assert text == (
        "Der VfGH hat über die Beschwerde erwogen. Der Antrag. "
        "Gegen das Erkenntnis ist eine Beschwerde zulässig."
    )
    assert [h.original.strip() for h in hits] == ["– zulässige –", "(zulässige)"]
