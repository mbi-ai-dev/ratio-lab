"""Two documents for people, as PDF (templates ``pdf/casefile.html``, ``pdf/decisions.html``).

- **Case file:** everything about one decision on a few pages. Page 1 holds the case, its
  Stichtag and Rechtslage check, the legal expert's decisions with the case's fingerprint,
  and one row per answer (Spruch, final scores, reference reasons, citations, pairwise).
  Then each answer: the judges' points, where the panel differs by the tie-break margin
  the tie-breaker's stated flaws, the citations the RIS check did not confirm, and an
  excerpt of the answer (the full text is in the data export). The export holds one per case.
- **Decisions before the freeze:** for every case of the study draft the expert's
  decisions (Stichtag, steering, rating of the proposed list, confirmed reference reasons,
  tenability of the opposite outcome), the latest Rechtslage check, the excluded cases,
  and two signature lines. Each case carries the fingerprint of its protocol entry
  (``protocol.fingerprint``); the frozen protocol lists the same value, so a signed sheet
  can be matched to it.

Neither is for the blind calibration: the case file names models and settings.
"""

import contextlib
import os
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlmodel import Session, col, select

from bench import checklists, citations, judges, kinds, orders, protocol, rechtslage
from bench.analysis import summary, v2
from bench.llm.schemas import DIMENSIONS
from bench.models import (
    Case,
    CaseStatus,
    CitationCheck,
    CitationResult,
    JudgeScore,
    Order,
    ReferenceChecklist,
)

EXCERPT_CHARS = 800
FLAW_CHARS = 300  # the tie-breaker's stated flaws, where the panel disagrees
BAD = (CitationResult.NOT_FOUND, CitationResult.AFTER_CUTOFF)
PAIRWISE_LABELS = {"model": "Modell besser", "vfgh": "VfGH besser", "tie": "gleichwertig"}


_HEADING_MARK = re.compile(r"^#{1,6}\s*", re.M)  # Markdown headings of the answer


def excerpt(text: str, limit: int = EXCERPT_CHARS) -> tuple[str, bool]:
    """The start of a text, cut at a paragraph or sentence end; True if shortened."""
    text = _HEADING_MARK.sub("", text).strip()
    if len(text) <= limit:
        return text, False
    head = text[:limit]
    for mark in ("\n\n", ". ", "\n"):
        cut = head.rfind(mark)
        if cut > limit // 2:
            return head[: cut + len(mark)].rstrip(), True
    return head.rstrip(), True


@dataclass
class Expert:
    """The expert's decisions on a case and its protocol entry as it would be frozen now."""

    proposal: ReferenceChecklist | None  # the model's list, with her ratings
    confirmed: ReferenceChecklist | None
    entry: dict[str, Any] | None
    fingerprint: str | None
    frozen: str | None = None  # same | different | missing, against the latest protocol


def expert(db: Session, case: Case) -> Expert:
    proposal = db.exec(
        select(ReferenceChecklist)
        .where(ReferenceChecklist.case_id == case.id, ReferenceChecklist.source == "model")
        .order_by(col(ReferenceChecklist.version).desc())
    ).first()
    confirmed = db.get(ReferenceChecklist, case.checklist_id) if case.checklist_id else None
    entry = protocol.case_entries(db, [case.id or 0]).get(case.id or 0)
    fp = protocol.fingerprint(entry) if entry else None
    out = Expert(proposal, confirmed, entry, fp)
    _study, pv = protocol.latest(db)
    if pv is not None and fp is not None:
        frozen = pv.config.get("cases", {}).get(str(case.id))
        out.frozen = (
            "missing"
            if frozen is None
            else "same"
            if protocol.fingerprint(frozen) == fp
            else "different"
        )
    return out


@dataclass
class AnswerView:
    nr: int
    answer: v2.Answer
    model: str  # display name
    outcome: str | None  # the run's Spruch category
    text: str
    shortened: bool
    citations: Counter[str] = field(default_factory=Counter)
    bad: list[CitationCheck] = field(default_factory=list)
    judges: list[JudgeScore] = field(default_factory=list)
    disputed: list[str] = field(default_factory=list)  # dimensions at the tie-break margin

    @property
    def checked(self) -> int:
        return sum(self.citations[r] for r in ("found", "not_found", "after_cutoff"))


def _display_name(order: Order | None, key: str) -> str:
    if order is None:
        return key
    snap = order.snapshot.get("models", {}).get(key, {}).get("model_config", {})
    return str(snap.get("display_name") or key)


def answer_views(
    db: Session, case: Case, order_ids: list[int] | None, items: list[v2.Answer] | None = None
) -> list[AnswerView]:
    """``items``: the case's answers if already at hand (the export has the report)."""
    if items is None:
        items = [a for a in v2.answers(db, order_ids) if a.case.id == case.id]
    items = list(items)
    items.sort(key=lambda a: (a.cell.model, a.cell.setting, list(orders.MODES).index(a.cell.mode)))
    run_ids = [a.run.id or 0 for a in items]
    checks: dict[int, list[CitationCheck]] = {}
    for c in db.exec(select(CitationCheck).where(col(CitationCheck.run_id).in_(run_ids))).all():
        checks.setdefault(c.run_id, []).append(c)
    order_cache: dict[int, Order | None] = {}
    out = []
    for nr, a in enumerate(items, 1):
        oid = a.run.order_id
        if oid not in order_cache:
            order_cache[oid] = db.get(Order, oid)
        text, shortened = excerpt(judges.answer_text(a.run.output or {}))
        mine = sorted(checks.get(a.run.id or 0, []), key=lambda c: c.nr)
        panel = [s for s in a.judge_scores if s.judge_model_key != a.tiebreak_model]
        disputed = (
            judges.disagreement(panel[0].scores or {}, panel[1].scores or {})
            if len(panel) == 2
            else []
        )
        out.append(
            AnswerView(
                nr,
                a,
                _display_name(order_cache[oid], a.cell.model),
                a.run.case_outcome,
                text,
                shortened,
                Counter(c.result.value for c in mine),
                [c for c in mine if c.result in BAD],
                a.judge_scores,
                disputed,
            )
        )
    return out


def casefile_context(
    db: Session, case: Case, order_ids: list[int] | None, items: list[v2.Answer] | None = None
) -> dict[str, Any]:
    kind = kinds.get(case.kind)
    return {
        "case": case,
        "kind_label": kind.label if kind else case.kind or "",
        "stichtag": citations.stichtag_for(case),
        "rechtslage_check": rechtslage.latest(db, case.id or 0),
        "rechtslage_labels": rechtslage.RESULT_LABELS,
        "expert": expert(db, case),
        "answers": answer_views(db, case, order_ids, items),
        "dimensions": DIMENSIONS,
        "dimension_short": DIMENSION_SHORT,
        "settings": orders.SETTINGS,
        "setting_short": summary.SETTING_SHORT,
        "modes": orders.MODES,
        "outcome_labels": kinds.outcome_labels(),
        "steering_labels": checklists.STEERING_LABELS,
        "flip_labels": checklists.FLIP_LABELS,
        "rating_labels": checklists.RATING_LABELS,
        "result_labels": citations.RESULT_LABELS,
        "pairwise_labels": PAIRWISE_LABELS,
        "value_short": VALUE_SHORT,
        "flaw_chars": FLAW_CHARS,
    }


DIMENSION_SHORT = {
    "zulaessigkeit": "Zul",
    "sache": "Sache",
    "normanwendung": "Norm",
    "nachvollziehbarkeit": "Nachv",
    "kontrafaktische_vertretbarkeit": "Kontra",
}
VALUE_SHORT = {"ja": "J", "teilweise": "T", "nein": "N"}


def study_cases(db: Session) -> list[Case]:
    """The cases of the study draft, else every released case."""
    s = protocol.study(db)
    ids = [int(i) for i in ((s.config or {}).get("cases", []) if s else [])]
    query = select(Case)
    query = (
        query.where(col(Case.id).in_(ids))
        if ids
        else query.where(Case.status == CaseStatus.RELEASED)
    )
    return list(db.exec(query.order_by(col(Case.decision_date), col(Case.id))).all())


def decisions_context(db: Session) -> dict[str, Any]:
    cases = study_cases(db)
    sheets = [
        {
            "case": c,
            "kind_label": k.label if (k := kinds.get(c.kind)) else c.kind or "",
            "stichtag": c.reference_date,
            "rechtslage_check": rechtslage.latest(db, c.id or 0),
            "expert": expert(db, c),
        }
        for c in cases
    ]
    excluded = list(
        db.exec(
            select(Case).where(Case.status == CaseStatus.EXCLUDED).order_by(col(Case.decision_date))
        ).all()
    )
    _study, pv = protocol.latest(db)
    return {
        "sheets": sheets,
        "excluded": excluded,
        "frozen": pv,
        "outcome_labels": kinds.outcome_labels(),
        "steering_labels": checklists.STEERING_LABELS,
        "flip_labels": checklists.FLIP_LABELS,
        "rating_labels": checklists.RATING_LABELS,
        "rechtslage_labels": rechtslage.RESULT_LABELS,
    }


@contextlib.contextmanager
def reproducible(when: datetime) -> Iterator[None]:
    """WeasyPrint stamps the embedded fonts with the time; fontTools takes it from
    ``SOURCE_DATE_EPOCH``, so the same data and time give the same bytes (the export)."""
    old = os.environ.get("SOURCE_DATE_EPOCH")
    os.environ["SOURCE_DATE_EPOCH"] = str(int(when.timestamp()))
    try:
        yield
    finally:
        if old is None:
            del os.environ["SOURCE_DATE_EPOCH"]
        else:
            os.environ["SOURCE_DATE_EPOCH"] = old


def slug(case: Case) -> str:
    return re.sub(r"[^a-z0-9]+", "-", case.case_number.lower()).strip("-")
