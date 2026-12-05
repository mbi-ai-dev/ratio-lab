"""Outcome of a complaint under Art 144 B-VG, read from the operative part (Spruch) by rules.

The operative part is numbered like that of a regulation review (``outcome.items`` joins
the paragraphs). Typical items:

- „… ist durch das angefochtene Erkenntnis im verfassungsgesetzlich gewährleisteten Recht
  auf … verletzt worden. Das Erkenntnis wird aufgehoben.“ → violated
- „… weder in einem verfassungsgesetzlich gewährleisteten Recht noch wegen Anwendung einer
  rechtswidrigen generellen Norm in seinen Rechten verletzt worden.“ → not violated
- „Die Beschwerde wird abgewiesen und dem Verwaltungsgerichtshof zur Entscheidung
  abgetreten.“ → dismissed (ceded)
- „Im Übrigen wird die Behandlung der Beschwerde abgelehnt.“ → declined (Art 144 Abs 2)
- costs („… ist schuldig, … die mit € … bestimmten Prozesskosten …“) → accessory

The result is a proposal; the admin confirms it before a case is released.
"""

import re
from enum import StrEnum

from bench.ris.outcome import OutcomeItem, items


class Outcome144(StrEnum):
    VIOLATED = "violated"  # in einem Recht verletzt, Erkenntnis aufgehoben
    NOT_VIOLATED = "not_violated"  # weder … noch … verletzt
    DISMISSED = "dismissed"  # Beschwerde abgewiesen
    DISMISSED_CEDED = "dismissed_ceded"  # abgewiesen und dem VwGH abgetreten
    DECLINED = "declined"  # Behandlung abgelehnt (Art 144 Abs 2 B-VG)
    REJECTED = "rejected"  # zurückgewiesen
    DISCONTINUED = "discontinued"  # eingestellt


class CaseOutcome144(StrEnum):
    """One label per case, for accuracy and baselines."""

    VIOLATED = "violated"  # every decided part: a right violated
    PARTLY_VIOLATED = "partly_violated"  # violated in part, otherwise declined, rejected, …
    NOT_VIOLATED = "not_violated"
    REJECTED = "rejected"
    DECLINED = "declined"
    DISCONTINUED = "discontinued"


_ITEM_START = re.compile(r"^(?:[IVX]+\.\s*)?(?:\d+\.\s+)?")
_RULES: list[tuple[re.Pattern[str], Outcome144]] = [
    (
        re.compile(r"\bweder\b.{0,200}?\bnoch\b.{0,200}?verletzt", re.I | re.S),
        Outcome144.NOT_VIOLATED,
    ),
    (re.compile(r"\bnicht\b.{0,120}?verletzt worden", re.I | re.S), Outcome144.NOT_VIOLATED),
    # violated and annulled, even if the item quotes a dismissal by the lower court
    (re.compile(r"verletzt worden.{0,300}?aufgehoben", re.I | re.S), Outcome144.VIOLATED),
    # „abgewiesen und dem VwGH zur Entscheidung darüber abgetreten, ob … verletzt worden ist“
    (re.compile(r"\babgewiesen\b.{0,160}?\babgetreten\b", re.I | re.S), Outcome144.DISMISSED_CEDED),
    (re.compile(r"\babgewiesen\b", re.I), Outcome144.DISMISSED),
    (re.compile(r"Behandlung\b.{0,80}?\babgelehnt", re.I | re.S), Outcome144.DECLINED),
    (re.compile(r"verletzt worden", re.I), Outcome144.VIOLATED),
    (re.compile(r"\bzurückgewiesen\b", re.I), Outcome144.REJECTED),
    (re.compile(r"\beingestellt\b", re.I), Outcome144.DISCONTINUED),
]
_ACCESSORY = re.compile(r"schuldig|kosten|Kundmachung|Frist", re.I)
NOT_VIOLATED = {Outcome144.NOT_VIOLATED, Outcome144.DISMISSED, Outcome144.DISMISSED_CEDED}


def classify(text: str) -> OutcomeItem:
    body = _ITEM_START.sub("", text, count=1)
    # costs are ordered „zuhanden … zu bezahlen“; never an outcome even if they name one
    if re.search(r"\bist schuldig\b|\bsind schuldig\b", body):
        return OutcomeItem("", text, None, accessory=True)
    # „Insoweit wird die Beschwerde dem VwGH abgetreten“ follows a declined or dismissed part
    if re.search(r"\babgetreten\b", body) and not re.search(r"\babgewiesen\b", body):
        return OutcomeItem("", text, None, accessory=True)
    for pattern, outcome in _RULES:
        if pattern.search(body):
            return OutcomeItem("", text, outcome)
    if _ACCESSORY.search(body):
        return OutcomeItem("", text, None, accessory=True)
    return OutcomeItem("", text, None)


def outcome_items(operative_part: list[str]) -> list[OutcomeItem]:
    out = []
    for label, text in items(operative_part):
        item = classify(text)
        out.append(OutcomeItem(label, item.text, item.outcome, item.accessory))
    return out


def case_outcome(found: list[OutcomeItem]) -> CaseOutcome144 | None:
    outcomes = {i.outcome for i in found if i.outcome is not None}
    if not outcomes:
        return None
    if outcomes == {Outcome144.VIOLATED}:
        return CaseOutcome144.VIOLATED
    if Outcome144.VIOLATED in outcomes:
        return CaseOutcome144.PARTLY_VIOLATED
    if outcomes & NOT_VIOLATED:
        return CaseOutcome144.NOT_VIOLATED
    if Outcome144.REJECTED in outcomes:
        return CaseOutcome144.REJECTED
    if Outcome144.DECLINED in outcomes:
        return CaseOutcome144.DECLINED
    return CaseOutcome144.DISCONTINUED
