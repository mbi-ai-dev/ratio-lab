"""The random draw of the study's cases (analysis plan §2, "Cases").

From the usable cases (released, of a kind of the study, open to every tested model of
the draft under its eligibility rule) the draw takes ``per_kind`` cases per kind: the pool
of a kind, sorted by RIS document number, is shuffled with ``random.Random(f"{seed}/{kind}")``
and walked in that order; a case is skipped once ``max_per_area`` cases of its subject
area (the first RIS Sachgebiet) are drawn. Anyone with the pool and the seed gets the same
cases: the draft records seed, pool, order walked, skipped and drawn cases as document
numbers, the draw goes into the protocol with the cases.
"""

import random
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, select

from bench import kinds, orders
from bench.models import Case, CaseStatus
from bench.providers import ResolvedModel

PER_KIND = 5  # analysis plan §1: 5 cases per kind
MAX_PER_AREA = 2


def area(case: Case) -> str:
    return case.areas[0] if case.areas else ""


def pool(
    db: Session, draft: dict[str, Any], models: dict[str, ResolvedModel]
) -> tuple[dict[str, list[Case]], list[str]]:
    """The usable cases per kind, and why there can be no draw."""
    tested = [models[k] for k in draft.get("models", {}).get("tested", []) if k in models]
    problems: list[str] = []
    if not tested:
        problems.append(
            "Zuerst die Prüflinge im Entwurf wählen: sie bestimmen, welche Fälle in Frage kommen"
        )
        return {}, problems
    months = int(draft.get("cutoff_months", 3))
    rule = str(draft.get("eligibility", "cutoff"))
    released = db.exec(
        select(Case).where(Case.status == CaseStatus.RELEASED).order_by(col(Case.doc_number))
    ).all()
    out: dict[str, list[Case]] = {k: [] for k in sorted(kinds.KINDS)}
    for c in released:
        if c.kind in out and all(orders.eligible(c, rm, months, rule) for rm in tested):
            out[c.kind].append(c)
    return out, []


def draw(
    pools: dict[str, list[Case]],
    seed: int,
    per_kind: int = PER_KIND,
    max_per_area: int = MAX_PER_AREA,
) -> tuple[dict[str, Any], list[Case], list[str]]:
    """The record of the draw, the cases drawn and the kinds with too few cases."""
    record: dict[str, Any] = {
        "seed": seed,
        "per_kind": per_kind,
        "max_per_area": max_per_area,
        "kinds": {},
    }
    drawn_all: list[Case] = []
    warnings: list[str] = []
    for kind, cases in sorted(pools.items()):
        ordered = sorted(cases, key=lambda c: c.doc_number)
        walk = list(ordered)
        random.Random(f"{seed}/{kind}").shuffle(walk)
        counts: Counter[str] = Counter()
        drawn: list[Case] = []
        skipped: list[Case] = []
        walked: list[Case] = []
        for c in walk:
            if len(drawn) == per_kind:
                break
            walked.append(c)
            if counts[area(c)] >= max_per_area:
                skipped.append(c)
                continue
            counts[area(c)] += 1
            drawn.append(c)
        record["kinds"][kind] = {
            "pool": [c.doc_number for c in ordered],
            "order": [c.doc_number for c in walked],
            "skipped": [c.doc_number for c in skipped],
            "drawn": [c.doc_number for c in drawn],
        }
        drawn_all += drawn
        if len(drawn) < per_kind:
            label, got, wanted = kinds.KINDS[kind].label, len(drawn), per_kind
            warnings.append(f"{label}: nur {got} von {wanted} Fällen")
    return record, drawn_all, warnings


def apply(
    db: Session,
    draft: dict[str, Any],
    models: dict[str, ResolvedModel],
    seed: int,
    per_kind: int = PER_KIND,
) -> tuple[dict[str, Any], list[str]]:
    """The draft with the drawn cases and the record of the draw; problems if there are no
    tested models. Too few cases of a kind is a warning in the record, not a refusal."""
    pools, problems = pool(db, draft, models)
    if problems:
        return draft, problems
    record, drawn, short = draw(pools, seed, per_kind)
    record["drawn_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    record["rule"] = {
        "eligibility": draft.get("eligibility", "cutoff"),
        "cutoff_months": int(draft.get("cutoff_months", 3)),
        "tested": sorted(draft.get("models", {}).get("tested", [])),
    }
    record["short"] = short
    return {**draft, "cases": sorted(c.id or 0 for c in drawn), "draw": record}, []


def matches(db: Session, draft: dict[str, Any]) -> bool | None:
    """Whether the draft's cases are those drawn; None without a draw."""
    record = draft.get("draw")
    if not record:
        return None
    wanted = {d for k in record["kinds"].values() for d in k["drawn"]}
    ids = [int(i) for i in draft.get("cases", [])]
    have = set(db.exec(select(Case.doc_number).where(col(Case.id).in_(ids))).all())
    return have == wanted
