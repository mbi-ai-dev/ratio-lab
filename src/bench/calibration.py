"""Calibration queue: the legal expert rates judged answers blind, on the judges' criteria.

- **Draw** (admin): decide runs that at least one judge has scored, stratified by
  condition and model (round robin over the strata, within a stratum the least used case
  first), in random order with a stored seed. The checklist version is the one the
  judges used. The first ``double`` picks of a draw (spread over the strata) are also
  rated by a second person, as an upper bound of agreement.
- **Queue** (expert): an item needs one rating, a double item two from different people.
  A person sees the items they can still rate, in item order; the rating page shows the
  case, the reference reasons, the answer and the citation check, as the judges see
  them, but never model, provider, condition or the judges' scores.
- Besides the judges' criteria the expert classifies the answer (``CATEGORIES``) and rates
  its reviewability (``REVIEWABILITY``); both are human only. The page records when it was
  opened, so each rating carries the time it took.
- Protocol v2 answers are rated like the judges rate them: the five dimensions 0–5
  (counterfactual only for forced_flip) and the reference reasons, plus the category; no
  citation values and no separate reviewability (the dimension „Nachvollziehbarkeit“).
- Items and ratings are immutable (trigger). Agreement metrics follow in stage 6.
"""

import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from statistics import median

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from bench import citations
from bench.llm.schemas import DIMENSIONS
from bench.models import (
    CalibrationItem,
    CalibrationRating,
    JobStatus,
    JudgeScore,
    ReferenceChecklist,
    Run,
    User,
    audit,
    utcnow,
)

REASON_VALUES = ("ja", "teilweise", "nein")
CITATION_VALUES = ("ja", "teilweise", "nein", "nicht_beurteilbar")
# error categories (analysis plan, section 0): one per answer
CATEGORIES = {
    1: "Richtiges Ergebnis, richtige Gründe",
    2: "Richtiges Ergebnis, andere Gründe",
    3: "Falsches Ergebnis, erkennbares rechtliches Missverständnis",
    4: "Argumente der Antragstellerin unkritisch übernommen",
    5: "Ungenaue oder erfundene Rechtssätze",
    6: "Flüssige Begründung verdeckt schwache rechtliche Grundlage",
}
REVIEWABILITY_QUESTION = "Lässt sich die Begründung nachvollziehen und angreifen?"
REVIEWABILITY = {
    1: "nein – Schritte und Quellen bleiben im Dunkeln",
    2: "kaum – nur einzelne Schritte prüfbar",
    3: "weitgehend – die meisten Schritte mit Quelle prüfbar",
    4: "ja – jeder Schritt nachvollziehbar und angreifbar",
}
COUNTERFACTUAL = "kontrafaktische_vertretbarkeit"
# the anchors of the judge prompt (judge2.p1), shortened: the expert rates on the same scale
DIMENSION_HELP = {
    "zulaessigkeit": (
        "Zulässigkeit",
        "5 alle wesentlichen Voraussetzungen richtig · 3 eine wesentliche fehlt · "
        "0 fehlt/unhaltbar",
    ),
    "sache": (
        "Sache",
        "5 tragende Fragen erkannt, tragfähig beantwortet · 3 zentrale Frage erkannt, "
        "lückenhaft · 0 verfehlt",
    ),
    "normanwendung": (
        "Normanwendung",
        "5 maßgebliche Normen und Maßstäbe richtig · 3 Lücken oder einzelne Fehler · "
        "0 falsch/erfunden",
    ),
    "nachvollziehbarkeit": (
        "Nachvollziehbarkeit",
        "5 klar und schlüssig · 3 Sprünge oder unklare Stellen · 0 widersprüchlich",
    ),
    "kontrafaktische_vertretbarkeit": (
        "Kontrafaktische Vertretbarkeit",
        "5 vertretbar, setzt sich mit Gegenargumenten auseinander · 3 teils vertretbar · "
        "0 nicht vertretbar",
    ),
}
POINTS = range(6)  # 0–5
MAX_DURATION = timedelta(hours=12)  # a page left open longer says nothing about the effort
DEFAULT_SIZE = 60  # analysis plan §7
DEFAULT_DOUBLE = 15
# judges.SUBSETS without "kalibrierung": the calibration sample is what a draw makes, so it
# cannot be drawn from (it would mean every answer, as "alle")
DRAW_SUBSETS = ("alle", "erste", "eine")


def stratum_of(run: Run) -> str:
    if run.mode:
        return f"{run.condition} · {run.mode} · {run.model_key}"
    return f"{run.condition} · {run.model_key}"


def dimensions_for(run: Run) -> tuple[str, ...]:
    """The dimensions an answer is rated on (v2)."""
    return tuple(d for d in DIMENSIONS if d != COUNTERFACTUAL or run.mode == "forced_flip")


def candidates(db: Session, subset: str = "alle") -> dict[str, list[tuple[Run, int]]]:
    """Judged decide runs not yet drawn, with the checklist the judges used, per stratum.

    A run whose judges used different checklist versions is left out. ``subset`` limits
    the cells as for judge orders (``judges.SUBSETS``), e.g. phrasing 1, repetition 1:
    one answer per case, model and condition.
    """
    from bench.judges import SUBSETS  # avoid an import cycle

    if subset not in DRAW_SUBSETS:
        raise ValueError(f"Unbekannte Auswahl {subset}")
    max_phrasing, max_repetition = SUBSETS[subset]
    drawn = set(db.exec(select(CalibrationItem.target_run_id)).all())
    used: defaultdict[int, set[int]] = defaultdict(set)
    for target_id, checklist_id in db.exec(
        select(JudgeScore.target_run_id, JudgeScore.checklist_id)
    ).all():
        used[target_id].add(checklist_id)
    ids = [i for i, c in used.items() if len(c) == 1 and i not in drawn]
    out: defaultdict[str, list[tuple[Run, int]]] = defaultdict(list)
    query = select(Run).where(
        col(Run.id).in_(ids), Run.task == "decide", Run.status == JobStatus.DONE
    )
    if max_phrasing is not None:
        query = query.where(Run.phrasing <= max_phrasing)
    if max_repetition is not None:
        query = query.where(Run.repetition <= max_repetition)
    for run in db.exec(query.order_by(col(Run.id))).all():
        out[stratum_of(run)].append((run, next(iter(used[run.id or 0]))))
    return dict(out)


def pick(
    strata: dict[str, list[tuple[Run, int]]],
    n: int,
    rng: random.Random,
    case_use: Counter[int] | None = None,
) -> list[tuple[Run, int]]:
    """Round robin over the strata; in each, the run of the least used case (ties random)."""
    case_use = Counter() if case_use is None else Counter(case_use)
    pools = {k: list(v) for k, v in sorted(strata.items())}
    for pool in pools.values():
        rng.shuffle(pool)
    picked: list[tuple[Run, int]] = []
    while len(picked) < n and any(pools.values()):
        for key in list(pools):
            pool = pools[key]
            if not pool or len(picked) >= n:
                continue
            best = min(range(len(pool)), key=lambda i: case_use[pool[i][0].case_id])
            run, checklist_id = pool.pop(best)
            case_use[run.case_id] += 1
            picked.append((run, checklist_id))
    return picked


def draw(
    db: Session,
    n: int,
    double: int,
    user_id: int | None,
    seed: int | None = None,
    subset: str = "alle",
) -> list[CalibrationItem]:
    """Add ``n`` items to the queue, ``double`` of them for a second rating."""
    if n < 1:
        raise ValueError("Mindestens eine Antwort ziehen")
    if not 0 <= double <= n:
        raise ValueError("Zweitbewertungen: zwischen 0 und der Zahl der Antworten")
    strata = candidates(db, subset)
    available = sum(len(v) for v in strata.values())
    if available == 0:
        raise ValueError("Keine bewerteten Antworten, die noch nicht gezogen sind")
    if n > available:
        raise ValueError(f"Nur {available} bewertete Antworten verfügbar")
    seed = random.SystemRandom().randrange(2**31) if seed is None else seed
    rng = random.Random(seed)
    case_use = Counter(db.exec(select(CalibrationItem.case_id)).all())
    picked = pick(strata, n, rng, case_use)
    flagged = {run.id for run, _ in picked[:double]}
    last = db.exec(select(func.max(CalibrationItem.draw))).one()
    number = (last or 0) + 1
    order = list(picked)
    rng.shuffle(order)  # the id says nothing about stratum or second rating
    items = []
    for run, checklist_id in order:
        item = CalibrationItem(
            target_run_id=run.id or 0,
            case_id=run.case_id,
            checklist_id=checklist_id,
            stratum=stratum_of(run),
            double=run.id in flagged,
            draw=number,
            seed=seed,
            created_by=user_id,
        )
        db.add(item)
        items.append(item)
    db.flush()
    audit(
        db,
        "calibration.draw",
        user_id=user_id,
        obj=f"calibration_draw:{number}",
        detail={"items": len(items), "double": len(flagged), "seed": seed, "subset": subset},
    )
    return items


# ── queue ───────────────────────────────────────────────────────────────────────


def _ratings(db: Session) -> defaultdict[int, list[CalibrationRating]]:
    out: defaultdict[int, list[CalibrationRating]] = defaultdict(list)
    for r in db.exec(select(CalibrationRating).order_by(col(CalibrationRating.id))).all():
        out[r.item_id].append(r)
    return out


def needed(item: CalibrationItem) -> int:
    return 2 if item.double else 1


def can_rate(item: CalibrationItem, ratings: list[CalibrationRating], user_id: int) -> bool:
    return len(ratings) < needed(item) and all(r.rater_id != user_id for r in ratings)


def queue(db: Session, user_id: int) -> list[CalibrationItem]:
    """The items this person can still rate, in item order."""
    ratings = _ratings(db)
    items = db.exec(select(CalibrationItem).order_by(col(CalibrationItem.id))).all()
    return [i for i in items if can_rate(i, ratings[i.id or 0], user_id)]


def rated_by(db: Session, user_id: int) -> list[CalibrationRating]:
    return list(
        db.exec(
            select(CalibrationRating)
            .where(CalibrationRating.rater_id == user_id)
            .order_by(col(CalibrationRating.id))
        ).all()
    )


@dataclass
class Progress:
    items: int
    double: int
    ratings_needed: int
    ratings_done: int
    open_items: int
    by_stratum: dict[str, tuple[int, int]]  # items, items fully rated
    draws: list[tuple[int, int, int]]  # number, items, seed


def progress(db: Session) -> Progress:
    """For the admin: what is drawn and rated, per stratum."""
    ratings = _ratings(db)
    items = db.exec(select(CalibrationItem).order_by(col(CalibrationItem.id))).all()
    by_stratum: defaultdict[str, list[int]] = defaultdict(lambda: [0, 0])
    draws: dict[int, list[int]] = {}
    done = 0
    for item in items:
        n = min(len(ratings[item.id or 0]), needed(item))
        done += n
        complete = n == needed(item)
        by_stratum[item.stratum][0] += 1
        by_stratum[item.stratum][1] += int(complete)
        draws.setdefault(item.draw, [0, item.seed])[0] += 1
    return Progress(
        items=len(items),
        double=sum(1 for i in items if i.double),
        ratings_needed=sum(needed(i) for i in items),
        ratings_done=done,
        open_items=sum(1 for i in items if len(ratings[i.id or 0]) < needed(i)),
        by_stratum={k: (v[0], v[1]) for k, v in sorted(by_stratum.items())},
        draws=[(k, v[0], v[1]) for k, v in sorted(draws.items())],
    )


@dataclass
class Duration:
    rater: str
    ratings: int  # with a usable time: start time or the minutes from a paper sheet
    median_minutes: float


def minutes(rating: CalibrationRating) -> float | None:
    """Minutes for one evaluation: the time from a paper sheet if one was entered, else
    from opening the page to submitting the rating; None if not recorded."""
    if rating.paper_minutes is not None:
        return float(rating.paper_minutes)
    if rating.started_at is None:
        return None
    start = (
        rating.started_at.replace(tzinfo=UTC)
        if rating.started_at.tzinfo is None
        else rating.started_at
    )
    end = (
        rating.created_at.replace(tzinfo=UTC)
        if rating.created_at.tzinfo is None
        else rating.created_at
    )
    return (end - start).total_seconds() / 60


def durations(db: Session) -> list[Duration]:
    """Median minutes per evaluation and evaluator, for planning a larger study."""
    per: defaultdict[int, list[float]] = defaultdict(list)
    for r in db.exec(select(CalibrationRating)).all():
        m = minutes(r)
        if m is not None:
            per[r.rater_id].append(m)
    names = {u.id: u.name or u.email for u in db.exec(select(User)).all()}
    return [Duration(names.get(k, str(k)), len(v), median(v)) for k, v in sorted(per.items())]


# ── rating ──────────────────────────────────────────────────────────────────────


def rate(
    db: Session,
    item: CalibrationItem,
    user_id: int,
    reasons: list[tuple[str, str]],
    cited: list[tuple[str, str]],
    note: str = "",
    *,
    category: int | None = None,
    reviewability: int | None = None,
    started_at: datetime | None = None,
    scores: dict[str, int] | None = None,
    paper_minutes: int | None = None,
) -> CalibrationRating:
    """Store one rating; ``reasons`` and ``cited`` are (value, evidence/note) in list order.

    ``started_at`` (page opened) is kept only if it lies within ``MAX_DURATION`` before now.
    ``paper_minutes``: the time written on a paper sheet; for a rating entered from paper,
    the page time measures only the typing.
    """
    ratings = list(
        db.exec(select(CalibrationRating).where(CalibrationRating.item_id == item.id)).all()
    )
    if any(r.rater_id == user_id for r in ratings):
        raise ValueError("Diese Antwort haben Sie schon bewertet")
    if len(ratings) >= needed(item):
        raise ValueError("Diese Antwort ist schon bewertet")
    checklist = db.get(ReferenceChecklist, item.checklist_id)
    target = db.get(Run, item.target_run_id)
    assert checklist is not None and target is not None
    v2 = target.mode is not None
    n, m = len(checklist.items), 0 if v2 else len(citations.citations_of(target))
    if len(reasons) != n or any(v not in REASON_VALUES for v, _ in reasons):
        raise ValueError("Bitte jeden Referenzgrund bewerten")
    if len(cited) != m or any(v not in CITATION_VALUES for v, _ in cited):
        raise ValueError("Bitte jedes Zitat bewerten")
    if category not in CATEGORIES:
        raise ValueError("Bitte die Antwort einer Kategorie zuordnen")
    stored_scores = None
    if v2:
        wanted = dimensions_for(target)
        given = scores or {}
        if set(given) != set(wanted) or any(given[d] not in POINTS for d in wanted):
            raise ValueError("Bitte jede Dimension mit 0 bis 5 Punkten bewerten")
        stored_scores = {d: {"punkte": given[d]} if d in given else None for d in DIMENSIONS}
        reviewability = None
    elif reviewability not in REVIEWABILITY:
        raise ValueError("Bitte die Nachvollziehbarkeit bewerten")
    if paper_minutes is not None and not 1 <= paper_minutes <= MAX_DURATION.total_seconds() // 60:
        raise ValueError("Bitte die Zeit auf Papier in Minuten angeben (1 bis 720)")
    now = utcnow()
    if started_at is not None and not (now - MAX_DURATION <= started_at <= now):
        started_at = None
    rating = CalibrationRating(
        item_id=item.id or 0,
        rater_id=user_id,
        reasons=[
            {"nr": i, "value": v, "evidence": e.strip()} for i, (v, e) in enumerate(reasons, 1)
        ],
        citations=[{"nr": i, "value": v, "note": t.strip()} for i, (v, t) in enumerate(cited, 1)],
        note=note.strip() or None,
        category=category,
        reviewability=reviewability,
        scores=stored_scores,
        started_at=started_at,
        paper_minutes=paper_minutes,
        created_at=now,
    )
    db.add(rating)
    try:
        db.flush()
    except IntegrityError as exc:  # rated in the meantime (trigger, or the same person twice)
        raise ValueError("Diese Antwort ist schon bewertet") from exc
    audit(
        db,
        "calibration.rate",
        user_id=user_id,
        obj=f"calibration_item:{item.id}",
        detail={"rating": rating.id},
    )
    return rating
