"""Case kinds: everything that depends on the court and the type of procedure.

The core (import, masking, orders, worker, evaluation, analysis) asks the case's kind for
what differs between procedures; a new court or procedure is a new module here plus test
cases and prompts. Keys name the court first (``vfgh_art139``), so that later kinds such as
``vwgh_revision`` fit in.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from bench.ris.outcome import OutcomeItem


@dataclass(frozen=True)
class CaseKind:
    key: str
    label: str  # German, for pages
    court: str  # "vfgh"
    case_number: re.Pattern[str]  # matches the Geschäftszahl of this kind
    outcome_items: Callable[[list[str]], list[OutcomeItem]]
    case_outcome: Callable[[list[OutcomeItem]], str | None]
    outcome_labels: dict[str, str]  # case outcome → German label
    item_labels: dict[str, str]  # outcome of one Spruch item → German label
    # case outcome → the opposite outcome for forced-flip; outcomes without a flip are absent
    flips: dict[str, str]
    # case outcome → a neutral Spruch text, given as {gegenspruch} in forced_flip
    spruch_texts: dict[str, str]
    # flags from the input text, the procedure guessed by the split and the RIS headnote
    # (metadata, never shown to a model): leaks and exclusions
    input_flags: Callable[[str, str | None, str | None], list[str]]
    # what the application asked for, from section I (regulation review only)
    application_request: Callable[[str], dict[str, object] | None] = lambda _: None
    flag_labels: dict[str, str] = field(default_factory=dict)
    auto_exclude: frozenset[str] = frozenset()


KINDS: dict[str, CaseKind] = {}


def register(kind: CaseKind) -> CaseKind:
    if kind.key in KINDS:
        raise ValueError(f"case kind {kind.key} registered twice")
    KINDS[kind.key] = kind
    return kind


def kind_for(case_number: str) -> CaseKind | None:
    """The kind whose case-number pattern matches first (Geschäftszahl from the RIS)."""
    for kind in KINDS.values():
        if kind.case_number.search(case_number):
            return kind
    return None


def get(key: str | None) -> CaseKind | None:
    return KINDS.get(key or "")


def outcome_labels() -> dict[str, str]:
    """All case outcome labels of all kinds (keys of different kinds agree where shared)."""
    out: dict[str, str] = {}
    for kind in KINDS.values():
        out.update(kind.outcome_labels)
    return out


def item_labels() -> dict[str, str]:
    out: dict[str, str] = {}
    for kind in KINDS.values():
        out.update(kind.item_labels)
    return out


def flag_labels() -> dict[str, str]:
    out: dict[str, str] = {}
    for kind in KINDS.values():
        out.update(kind.flag_labels)
    return out


def auto_exclude() -> dict[str, str]:
    labels = flag_labels()
    return {f: labels[f] for kind in KINDS.values() for f in kind.auto_exclude}


# the modules register themselves; keep the order (matching goes first to last)
from bench.kinds import vfgh_art139, vfgh_art144  # noqa: E402, F401
