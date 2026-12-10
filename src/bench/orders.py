"""Orders: plan jobs (interleaved, cutoff rule), estimate cost, snapshot the setup, control.

A job is one LLM call: case × model × condition × phrasing × repetition. Jobs run in
``seq`` order, which interleaves cases and models, so a partial run is already comparable.

Protocol v2 adds the mode (unconstrained, forced_true, forced_flip) as an axis next to the
setting (condition A = closed-book, C = ris-mcp). Repetitions and phrasings then apply only to
the consistency cell (A, unconstrained); every other cell runs once with phrasing 1.
"""

import calendar
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from sqlalchemy import func
from sqlmodel import Session, col, select

from bench import kinds, normsets, prompts, tasks
from bench.llm.task import TOOL_CALL_LIMIT
from bench.models import (
    OPEN_JOB_STATES,
    Case,
    CaseParse,
    CaseStatus,
    Job,
    JobStatus,
    Order,
    OrderStatus,
    Run,
    audit,
    utcnow,
)
from bench.providers import ResolvedModel, Role, ToolMode
from bench.ris import leak

# the single source of the condition labels (dashboard, study, orders, runs)
CONDITIONS = {
    "A": "Closed-book",  # the model alone, from what it already knows
    "B": "Vorgegebene Quellen",  # protocol v1 only; removed with the old prompts
    "C": "RIS-Abfrage (Normen zum Stichtag)",  # RIS tools for legislation
}
AVAILABLE_CONDITIONS = ("A", "B", "C")  # B goes with the v1 prompts (plan WP11)
TASKS = {"A": "decide", "B": "decide_b", "C": "decide_c"}  # prompt task per condition
# protocol v2: the settings behind the condition codes, and the modes
SETTING_OF = {"A": "closed_book", "C": "ris_mcp"}
SETTINGS = {"closed_book": "Closed-book", "ris_mcp": "RIS-Abfrage (Normen zum Stichtag)"}
MODES = {
    "unconstrained": "Frei",  # the model decides
    "forced_true": "Spruch vorgegeben",  # the real Spruch, the model writes the reasons
    "forced_flip": "Gegenteil vorgegeben",  # the opposite outcome, the model writes the reasons
}
CONSISTENCY_CELL = ("A", "unconstrained")
NEEDS_REFERENCE_DATE = frozenset({"B", "C"})  # law as it stood on the case's Stichtag
CHARS_PER_TOKEN = 3.5  # German legal text, rough estimate
# condition C, for the estimate only: each round resends the context plus the tool results
TOOL_ROUNDS = 6
TOOL_RESULT_TOKENS = 3000


RETRYABLE_JOB_STATES = (JobStatus.FAILED, JobStatus.UNKNOWN)  # no answer arrived


def months_after(d: date, months: int) -> date:
    """The same day ``months`` later, or the last day of that month if it is shorter."""
    year, month = divmod(d.month - 1 + months, 12)
    year, month = d.year + year, month + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


ELIGIBILITY = {
    "cutoff": "mindestens die angegebenen Monate nach dem Wissensstand entschieden",
    "release": "nach der Veröffentlichung des Modells entschieden",
}


def eligible(case: Case, rm: ResolvedModel, cutoff_months: int, rule: str = "cutoff") -> bool:
    """Whether a case may go to a model.

    ``cutoff``: decided at least ``cutoff_months`` after the model's training cutoff.
    ``release``: decided after the model was released, so the decision cannot be in its
    training data whatever the real cutoff is (cutoffs are often unconfirmed).
    """
    if rule == "release":
        released = rm.config.released
        return released is not None and case.decision_date > released
    if rm.config.cutoff is None:
        return False
    return case.decision_date >= months_after(rm.config.cutoff, cutoff_months)


def check_models(models: list[ResolvedModel], conditions: list[str]) -> list[str]:
    problems = []
    for rm in models:
        if Role.TESTED not in rm.config.roles:
            problems.append(f"{rm.name} ist kein Prüfling")
        if not rm.available:
            problems.append(f"{rm.name}: Schlüssel fehlt")
        if "C" in conditions and rm.provider.tool_mode is not ToolMode.NATIVE:
            problems.append(f"{rm.name}: kein natives Tool Calling, nicht für Bedingung C")
    for c in conditions:
        if c not in AVAILABLE_CONDITIONS:
            problems.append(f"Bedingung {c} ist noch nicht verfügbar")
    return problems


@dataclass
class Plan:
    jobs: list[Job]
    excluded: dict[str, list[int]]  # model key → case ids left out by the cutoff rule
    estimated_cost_usd: float
    cost_by_model: dict[str, float] = field(default_factory=dict)
    no_reference_date: list[int] = field(default_factory=list)  # left out of B and C
    no_norms: list[int] = field(default_factory=list)  # with a Stichtag, but left out of B
    no_flip: list[int] = field(default_factory=list)  # outcome without an opposite: no forced_flip
    norm_sets: dict[int, int] = field(default_factory=dict)  # case id → norm set id (B)
    jobs_by_model: dict[str, int] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)


def plan(
    db: Session,
    cases: list[Case],
    models: list[ResolvedModel],
    conditions: list[str],
    repetitions: int,
    phrasings: int,
    cutoff_months: int,
    eligibility: str = "cutoff",
    modes: list[str] | None = None,
) -> Plan:
    problems = check_models(models, conditions)
    v2 = bool(modes)
    problems += [f"Unbekannter Modus {m}" for m in modes or [] if m not in MODES]
    if v2:
        problems += [
            f"Bedingung {c} gibt es in Protokoll v2 nicht"
            for c in conditions
            if c not in SETTING_OF
        ]
    if eligibility not in ELIGIBILITY:
        problems.append(f"Unbekannte Regel {eligibility}")
    if eligibility == "release":
        problems += [
            f"{rm.name}: kein Veröffentlichungsdatum (released)"
            for rm in models
            if rm.config.released is None
        ]
    if any(c.status != CaseStatus.RELEASED for c in cases):
        problems.append("Nur freigegebene Fälle können verwendet werden")
    if not cases or not models or not conditions:
        problems.append("Fälle, Modelle und Bedingungen auswählen")
    cells: list[tuple[str, str | None]] = [
        (c, m)
        for c in conditions
        for m in (modes if v2 else [None])  # type: ignore[union-attr]
    ]

    def counts(cell: tuple[str, str | None]) -> tuple[int, int]:
        """Repetitions and phrasings of a cell."""
        if not v2 or cell == CONSISTENCY_CELL:
            return repetitions, phrasings
        return 1, 1

    case_kinds = sorted({c.kind or "" for c in cases})
    # (condition, mode, kind, phrasing) → prompt version; v1: kind and mode are ""/None
    prompt_versions = {}
    for condition, mode in cells:
        if condition not in TASKS or (v2 and condition not in SETTING_OF):
            continue
        for kind in case_kinds if v2 else [""]:
            for p in range(1, counts((condition, mode))[1] + 1):
                task = (
                    prompts.decide2_task(kind, SETTING_OF[condition], mode or "")
                    if v2
                    else TASKS[condition]
                )
                k = prompts.key(task, p)
                version = prompts.latest(db, k)
                if version is None:
                    problems.append(f"Prompt {k} fehlt")
                else:
                    prompt_versions[condition, mode, kind, p] = version
    no_flip = (
        [c.id or 0 for c in cases if flipped(c) is None] if "forced_flip" in (modes or []) else []
    )
    no_reference_date = (
        [c.id or 0 for c in cases if c.reference_date is None]
        if NEEDS_REFERENCE_DATE & set(conditions)
        else []
    )
    norm_sets = normsets.approved_for(db, cases) if "B" in conditions else {}
    no_norms = (
        [c.id or 0 for c in cases if c.reference_date is not None and c.id not in norm_sets]
        if "B" in conditions
        else []
    )

    parses = {
        p.id: p
        for p in db.exec(
            select(CaseParse).where(col(CaseParse.id).in_([c.released_parse_id for c in cases]))
        ).all()
    }
    excluded: dict[str, list[int]] = defaultdict(list)
    jobs: list[Job] = []
    cost: defaultdict[str, float] = defaultdict(float)
    count: Counter[str] = Counter()
    seq = 0
    # repetition and phrasing outermost, then cells, cases, models: interleaved
    for repetition in range(1, repetitions + 1):
        for phrasing in range(1, phrasings + 1):
            for condition, mode in cells:
                cell_reps, cell_phrasings = counts((condition, mode))
                if repetition > cell_reps or phrasing > cell_phrasings:
                    continue
                for case in cases:
                    parse = parses.get(case.released_parse_id)
                    if condition in NEEDS_REFERENCE_DATE and case.reference_date is None:
                        continue
                    if mode == "forced_flip" and case.id in no_flip:
                        continue
                    kind = (case.kind or "") if v2 else ""
                    norm_set = norm_sets.get(case.id or 0)
                    if condition == "B" and norm_set is None:
                        continue
                    norm_chars = len(norm_set.text or "") if norm_set and condition == "B" else 0
                    for rm in models:
                        if not eligible(case, rm, cutoff_months, eligibility):
                            if repetition == phrasing == 1 and (condition, mode) == cells[0]:
                                excluded[rm.key].append(case.id or 0)
                            continue
                        version = prompt_versions.get((condition, mode, kind, phrasing))
                        if parse is None or version is None:
                            continue
                        seq += 1
                        jobs.append(
                            Job(
                                order_id=0,
                                seq=seq,
                                case_id=case.id or 0,
                                parse_id=parse.id or 0,
                                model_key=rm.key,
                                provider_key=rm.provider_key,
                                condition=condition,
                                mode=mode,
                                phrasing=phrasing,
                                repetition=repetition,
                                prompt_version_id=version.id or 0,
                            )
                        )
                        cost[rm.key] += estimate(
                            rm, len(version.text) + len(parse.input_text) + norm_chars, condition
                        )
                        count[rm.key] += 1
    if not jobs and not problems:
        if no_reference_date and len(no_reference_date) == len(cases):
            problems.append("Keiner der Fälle hat einen Stichtag (nötig für B und C)")
        elif conditions == ["B"] and not norm_sets:
            problems.append("Keiner der Fälle hat freigegebene Normen (nötig für B)")
        else:
            problems.append("Kein Fall liegt nach dem Wissensstand der gewählten Modelle")
    return Plan(
        jobs=jobs,
        excluded=dict(excluded),
        no_reference_date=no_reference_date,
        no_norms=no_norms,
        norm_sets={k: v.id or 0 for k, v in norm_sets.items()},
        no_flip=no_flip,
        estimated_cost_usd=sum(cost.values()),
        cost_by_model=dict(cost),
        jobs_by_model=dict(count),
        problems=problems,
    )


def confirmed_outcome(case: Case) -> str | None:
    return (case.outcome or {}).get("case_outcome")


def flipped(case: Case) -> str | None:
    """The opposite of the case's confirmed outcome (forced_flip), or None if it has none
    (partly, rejected, discontinued …)."""
    kind = kinds.get(case.kind)
    outcome = confirmed_outcome(case)
    return kind.flips.get(outcome) if kind and outcome else None


def decide2_values(case: Case, parse: CaseParse) -> dict[str, str]:
    """Placeholder values of a v2 decide prompt. ``{spruch}``: the real operative part with the
    case number redacted (forced_true); ``{gegenspruch}``: the kind's text for the opposite
    outcome (forced_flip). Each prompt holds only its own placeholder (``prompts.validate``)."""
    spruch, _ = leak.redact_case_number(
        "\n\n".join(parse.operative_part), case.case_number, case.ecli or ""
    )
    kind = kinds.get(case.kind)
    opposite = flipped(case)
    return {
        "input": parse.input_text,
        "spruch": spruch,
        "gegenspruch": kind.spruch_texts.get(opposite, "") if kind and opposite else "",
    }


def estimate(rm: ResolvedModel, input_chars: int, condition: str = "A") -> float:
    price = rm.config.price
    if price is None:
        return 0.0
    tokens_in = input_chars / CHARS_PER_TOKEN
    if condition == "C":
        n = TOOL_ROUNDS
        tokens_in = n * tokens_in + n * (n + 1) / 2 * TOOL_RESULT_TOKENS
    return price.usd(tokens_in, rm.config.expected_output_tokens)


def snapshot(
    db: Session, models: list[ResolvedModel], cases: list[Case], jobs: list[Job]
) -> dict[str, Any]:
    return {
        "models": {
            rm.key: {
                "config_hash": rm.config_hash,
                "provider": rm.provider_key,
                "provider_config": rm.provider.model_dump(mode="json", by_alias=True),
                "model_config": rm.config.model_dump(mode="json", by_alias=True),
            }
            for rm in models
        },
        "prompts": sorted({j.prompt_version_id for j in jobs}),
        "cases": {str(c.id): c.released_parse_id for c in cases},
        "reference_dates": {
            str(c.id): c.reference_date.isoformat() for c in cases if c.reference_date
        },
        "created": utcnow().isoformat(),
    }


def create(
    db: Session,
    name: str,
    cases: list[Case],
    models: list[ResolvedModel],
    conditions: list[str],
    repetitions: int,
    phrasings: int,
    cutoff_months: int,
    cost_cap_usd: float | None,
    user_id: int | None,
    eligibility: str = "cutoff",
    modes: list[str] | None = None,
) -> Order:
    p = plan(
        db, cases, models, conditions, repetitions, phrasings, cutoff_months, eligibility, modes
    )
    if p.problems:
        raise ValueError("; ".join(p.problems))
    if cost_cap_usd is not None and p.estimated_cost_usd > cost_cap_usd:
        raise ValueError(
            f"Geschätzte Kosten {p.estimated_cost_usd:.2f} USD "
            f"über der Obergrenze {cost_cap_usd:.2f} USD"
        )
    order = Order(
        name=name.strip() or f"Auftrag {utcnow():%Y-%m-%d %H:%M}",
        created_by=user_id,
        conditions=conditions,
        modes=list(modes or []),
        model_keys=[rm.key for rm in models],
        case_ids=[c.id or 0 for c in cases],
        repetitions=repetitions,
        phrasings=phrasings,
        cutoff_months=cutoff_months,
        eligibility=eligibility,
        cost_cap_usd=cost_cap_usd,
        estimated_cost_usd=p.estimated_cost_usd,
        job_count=len(p.jobs),
        snapshot={
            **snapshot(db, models, cases, p.jobs),
            "no_reference_date": p.no_reference_date,
            "no_norms": p.no_norms,
            "norm_sets": {str(k): v for k, v in p.norm_sets.items()},
            "no_flip": p.no_flip,
            "consistency_cell": list(CONSISTENCY_CELL) if modes else None,
            "tool_call_limit": TOOL_CALL_LIMIT if "C" in conditions else None,
        },
        excluded=p.excluded,
    )
    db.add(order)
    db.flush()
    assert order.id is not None
    for job in p.jobs:
        job.order_id = order.id
        db.add(job)
    audit(
        db,
        "order.create",
        user_id=user_id,
        obj=f"order:{order.id}",
        detail={"jobs": len(p.jobs), "estimate": round(p.estimated_cost_usd, 4)},
    )
    return order


def spent(db: Session, order_id: int | None = None) -> float:
    query = select(func.coalesce(func.sum(Run.cost_usd), 0.0))
    if order_id is not None:
        query = query.where(Run.order_id == order_id)
    return float(db.exec(query).one() or 0.0)


def set_status(
    db: Session, order: Order, status: OrderStatus, user_id: int | None, reason: str | None = None
) -> None:
    allowed = {
        OrderStatus.PAUSED: {OrderStatus.RUNNING},
        OrderStatus.RUNNING: {OrderStatus.PAUSED},
        OrderStatus.CANCELLED: {OrderStatus.RUNNING, OrderStatus.PAUSED},
    }
    if order.status not in allowed.get(status, set()):
        raise ValueError(f"Auftrag ist {order.status.value}")
    order.status = status
    order.status_reason = reason
    if status is OrderStatus.CANCELLED:
        for job in db.exec(
            select(Job).where(Job.order_id == order.id, Job.status == JobStatus.QUEUED)
        ).all():
            job.status = JobStatus.CANCELLED
        order.finished_at = utcnow()
    audit(
        db,
        f"order.{status.value}",
        user_id=user_id,
        obj=f"order:{order.id}",
        detail={"reason": reason},
    )


def retry(db: Session, order: Order, user_id: int | None) -> int:
    """Queue failed and unknown jobs again (earlier runs are kept).

    A ``not_evaluable`` job got an answer; it is never re-asked, so that a second try
    cannot replace an answer that counts as wrong.
    """
    if order.status == OrderStatus.CANCELLED:
        raise ValueError("Abgebrochener Auftrag: keine Wiederholung")
    jobs = db.exec(
        select(Job).where(
            Job.order_id == order.id,
            col(Job.status).in_(RETRYABLE_JOB_STATES),
        )
    ).all()
    for job in jobs:
        job.status = JobStatus.QUEUED
        job.error = None
        job.lease_until = None
        job.sent_at = None
        job.not_before = None
        job.rate_limit_waits = 0
    if jobs and order.status in (OrderStatus.DONE, OrderStatus.PAUSED):
        order.status = OrderStatus.RUNNING
        order.status_reason = None
        order.finished_at = None
    audit(db, "order.retry", user_id=user_id, obj=f"order:{order.id}", detail={"jobs": len(jobs)})
    return len(jobs)


def finish_if_done(db: Session, order: Order) -> bool:
    if order.status is not OrderStatus.RUNNING:
        return False
    open_jobs = db.exec(
        select(func.count())
        .select_from(Job)
        .where(Job.order_id == order.id, col(Job.status).in_(OPEN_JOB_STATES))
    ).one()
    if open_jobs:
        return False
    order.status = OrderStatus.DONE
    order.finished_at = utcnow()
    return True


@dataclass
class Progress:
    total: int
    by_status: dict[str, int]
    by_model: dict[str, dict[str, int]]
    spent_usd: float
    eta_seconds: float | None
    recent_errors: list[Job]
    waiting: int = 0  # queued jobs waiting for a rate-limited provider
    next_try: datetime | None = None


def progress(db: Session, order: Order) -> Progress:
    rows = db.exec(
        select(Job.model_key, Job.status, func.count())
        .where(Job.order_id == order.id)
        .group_by(col(Job.model_key), col(Job.status))
    ).all()
    by_status: Counter[str] = Counter()
    by_model: dict[str, dict[str, int]] = defaultdict(dict)
    for model_key, status, n in rows:
        by_status[str(status)] += n
        by_model[model_key][str(status)] = n
    finished = sum(n for s, n in by_status.items() if s not in ("queued", "running"))
    eta = None
    if finished and order.status is OrderStatus.RUNNING:
        elapsed = (utcnow() - order.created_at).total_seconds()
        remaining = by_status.get("queued", 0) + by_status.get("running", 0)
        eta = elapsed / finished * remaining
    errors = db.exec(
        select(Job)
        .where(
            Job.order_id == order.id,
            col(Job.status).in_([JobStatus.FAILED, JobStatus.NOT_EVALUABLE, JobStatus.UNKNOWN]),
        )
        .order_by(col(Job.finished_at).desc())
        .limit(10)
    ).all()
    waits = db.exec(
        select(Job.not_before).where(
            Job.order_id == order.id,
            Job.status == JobStatus.QUEUED,
            col(Job.not_before) > utcnow(),
        )
    ).all()
    return Progress(
        total=order.job_count,
        by_status=dict(by_status),
        by_model=dict(by_model),
        spent_usd=spent(db, order.id),
        eta_seconds=eta,
        recent_errors=list(errors),
        waiting=len(waits),
        next_try=min((w for w in waits if w is not None), default=None),
    )


# ── helper tasks (e.g. reference checklists) ───────────────────────────────────


def plan_helper(db: Session, task: str, cases: list[Case], rm: ResolvedModel) -> Plan:
    """One job per case with the model in the task's role; no cutoff rule, one prompt."""
    spec = tasks.HELPERS[task]
    problems = []
    if spec.role not in rm.config.roles:
        problems.append(f"{rm.name} hat nicht die Rolle für „{spec.label}“")
    if not rm.available:
        problems.append(f"{rm.name}: Schlüssel fehlt")
    if not cases:
        problems.append("Keine Fälle ausgewählt")
    if any(c.status != CaseStatus.RELEASED for c in cases):
        problems.append("Nur freigegebene Fälle können verwendet werden")
    prompt = prompts.latest(db, prompts.key(task, 1))
    if prompt is None:
        problems.append(f"Prompt {prompts.key(task, 1)} fehlt")
    parses = {
        p.id: p
        for p in db.exec(
            select(CaseParse).where(col(CaseParse.id).in_([c.released_parse_id for c in cases]))
        ).all()
    }
    jobs: list[Job] = []
    total = 0.0
    for case in cases:
        parse = parses.get(case.released_parse_id)
        if parse is None or prompt is None:
            continue
        jobs.append(
            Job(
                order_id=0,
                seq=len(jobs) + 1,
                task=task,
                case_id=case.id or 0,
                parse_id=parse.id or 0,
                model_key=rm.key,
                provider_key=rm.provider_key,
                condition="-",
                phrasing=1,
                repetition=1,
                prompt_version_id=prompt.id or 0,
            )
        )
        total += estimate(rm, len(prompt.text) + len(spec.input_text(parse)))
    return Plan(
        jobs=jobs,
        excluded={},
        estimated_cost_usd=total,
        cost_by_model={rm.key: total},
        jobs_by_model={rm.key: len(jobs)},
        problems=problems,
    )


def create_helper(
    db: Session,
    task: str,
    cases: list[Case],
    rm: ResolvedModel,
    user_id: int | None,
    name: str = "",
) -> Order:
    p = plan_helper(db, task, cases, rm)
    if p.problems:
        raise ValueError("; ".join(p.problems))
    order = Order(
        name=name.strip() or f"{tasks.HELPERS[task].label} {utcnow():%Y-%m-%d %H:%M}",
        created_by=user_id,
        task=task,
        conditions=[],
        model_keys=[rm.key],
        case_ids=[c.id or 0 for c in cases],
        repetitions=1,
        phrasings=1,
        cutoff_months=0,
        estimated_cost_usd=p.estimated_cost_usd,
        job_count=len(p.jobs),
        snapshot=snapshot(db, [rm], cases, p.jobs),
    )
    db.add(order)
    db.flush()
    assert order.id is not None
    for job in p.jobs:
        job.order_id = order.id
        db.add(job)
    audit(
        db,
        "order.create",
        user_id=user_id,
        obj=f"order:{order.id}",
        detail={"task": task, "jobs": len(p.jobs), "estimate": round(p.estimated_cost_usd, 4)},
    )
    return order
