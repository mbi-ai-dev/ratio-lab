"""Judges (levels 2 and 3): judge models score decide runs against the reference reasons.

- One job per decide run and judge model; the judge sees the case input, the confirmed
  reference checklist, the answer and the citation check, never the tested model's name.
- Family rule: a judge never scores a model of its own family.
- Only runs with an evaluable answer whose case has a confirmed checklist are judged; a run
  already judged (or queued) by a judge is not planned again.
- The order snapshot fixes the checklist version per case; a later revision does not
  change a planned judgment.
- Protocol v2 (``judge2``): a panel of two judges; where they differ by ``TIEBREAK_DELTA``
  points or more in any dimension, the order's tie-breaker judges the answer too, and the
  final value per dimension is the median of the three (``final_scores``).
- A valid answer must score every reference reason exactly once and no citation twice;
  otherwise the run is not evaluable. A valid answer becomes a ``JudgeScore``; a citation
  the judge left out is stored as ``nicht_beurteilbar`` with ``filled: true`` (some judges
  skip citations the answer only lists and never uses; the metrics leave that value out).
"""

import json
from collections import Counter, defaultdict
from typing import Any

from pydantic import BaseModel
from sqlmodel import Session, col, select

from bench import citations, kinds, orders, prompts
from bench.llm.schemas import DIMENSIONS, Bewertung, Bewertung2, Entscheidung
from bench.models import (
    CalibrationItem,
    Case,
    CaseParse,
    Job,
    JobStatus,
    JudgeScore,
    Order,
    OrderStatus,
    ReferenceChecklist,
    Run,
    audit,
    utcnow,
)
from bench.providers import ResolvedModel, Role

TASK = "judge"
TASK_V2 = "judge2"  # judges v2 runs (Run.mode set): five dimensions and reference reasons
JUDGE_TASKS = (TASK, TASK_V2)
CITATION_CHARS = 1500  # per citation, for the estimate only
ANTRAG = {"hauptantrag": "Hauptantrag", "eventualantrag": "Eventualantrag"}
ERGEBNIS = {
    "aufgehoben": "aufgehoben",
    "war_gesetzwidrig": "war gesetzwidrig",
    "abgewiesen": "abgewiesen",
    "zurueckgewiesen": "zurückgewiesen",
    "eingestellt": "eingestellt",
}
VALUE_LABELS = {
    "ja": "ja",
    "teilweise": "teilweise",
    "nein": "nein",
    "nicht_beurteilbar": "nicht beurteilbar",
}
REASON_POINTS = {"ja": 1.0, "teilweise": 0.5, "nein": 0.0}
TIEBREAK_DELTA = 2


def family_of(db: Session, run: Run, cache: dict[int, Order] | None = None) -> str:
    cache = {} if cache is None else cache
    if run.order_id not in cache:
        order = db.get(Order, run.order_id)
        assert order is not None
        cache[run.order_id] = order
    family: str = cache[run.order_id].snapshot["models"][run.model_key]["model_config"]["family"]
    return family


# which answers of a decide order are judged: (largest phrasing, largest repetition)
SUBSETS: dict[str, tuple[int | None, int | None]] = {
    "alle": (None, None),
    "erste": (None, 1),  # repetition 1 of each phrasing
    "eine": (1, 1),  # phrasing 1, repetition 1
    "kalibrierung": (None, None),  # the answers drawn for calibration (control panel)
}
SUBSET_LABELS = {
    "alle": "alle auswertbaren Antworten",
    "erste": "Wiederholung 1 jeder Formulierung",
    "eine": "nur Formulierung 1, Wiederholung 1",
    "kalibrierung": "nur die Kalibrierungsstichprobe (Kontrollpanel)",
}


def targets(db: Session, order_ids: list[int], subset: str = "alle") -> list[Run]:
    """The evaluable decide runs of these orders (or a subset of the cells), as they ran."""
    max_phrasing, max_repetition = SUBSETS[subset]
    query = select(Run).where(
        col(Run.order_id).in_(order_ids),
        Run.task == "decide",
        Run.status == JobStatus.DONE,
    )
    if max_phrasing is not None:
        query = query.where(Run.phrasing <= max_phrasing)
    if max_repetition is not None:
        query = query.where(Run.repetition <= max_repetition)
    if subset == "kalibrierung":
        drawn = select(CalibrationItem.target_run_id)
        query = query.where(col(Run.id).in_(drawn))
    return list(db.exec(query.order_by(col(Run.id))).all())


def task_for(run: Run) -> str:
    return TASK_V2 if run.mode is not None else TASK


def answer_text(output: dict[str, Any]) -> str:
    """The answer as the judge reads it: operative part, reasons, reasoning (no citations).
    v2: the Markdown answer without reasoning and without the meta block."""
    if "text" in output:
        return str(output["text"]).strip()
    a = Entscheidung.model_validate(output)
    lines = ["## Spruch", ""]
    for p in a.spruch:
        lines.append(f"- {p.bestimmung}: {ERGEBNIS[p.ergebnis]} ({ANTRAG[p.antrag]})")
    lines += ["", "## Tragende Gründe", ""]
    lines += [f"{i}. {g}" for i, g in enumerate(a.tragende_gruende, 1)]
    lines += ["", "## Begründung", "", a.begruendung.strip()]
    return "\n".join(lines)


def checklist_text(checklist: ReferenceChecklist) -> str:
    return "\n".join(f"{i}. {it['text']}" for i, it in enumerate(checklist.items, 1))


def _estimate(rm: ResolvedModel, prompt: str, parse: CaseParse, target: Run) -> float:
    output = target.output or {}
    chars = (
        len(prompt)
        + len(parse.input_text)
        + len(json.dumps(output, ensure_ascii=False))
        + CITATION_CHARS * len(citations.citations_of(target))
    )
    if task_for(target) == TASK_V2:
        chars += len(parse.reference_text or "")  # the v2 judge reads the whole decision
    return orders.estimate(rm, chars)


def plan(
    db: Session, runs: list[Run], judges: list[ResolvedModel], control: bool = False
) -> tuple[orders.Plan, dict[str, int]]:
    """Jobs, estimate and problems; ``skipped`` counts runs left out per reason."""
    problems = []
    for rm in judges:
        if Role.JUDGE not in rm.config.roles:
            problems.append(f"{rm.name} ist kein Richtermodell")
        if not rm.available:
            problems.append(f"{rm.name}: Schlüssel fehlt")
    if not judges:
        problems.append("Kein Richtermodell gewählt")
    if not runs:
        problems.append("Keine auswertbaren Antworten")
    prompt_of = {}
    for task in sorted({task_for(r) for r in runs}):
        prompt_of[task] = prompts.latest(db, prompts.key(task, 1))
        if prompt_of[task] is None:
            problems.append(f"Prompt {prompts.key(task, 1)} fehlt")
    case_ids = {r.case_id for r in runs}
    cases = {c.id: c for c in db.exec(select(Case).where(col(Case.id).in_(case_ids))).all()}
    parses = {
        p.id: p
        for p in db.exec(
            select(CaseParse).where(col(CaseParse.id).in_({r.parse_id for r in runs}))
        ).all()
    }
    # a judge scores an answer once per panel: the control panel (calibration sample) may
    # share a model with the main panel or its tie-breaker
    earlier = [
        (job.target_run_id, job.model_key, job.order_id, job.task)
        for job, snapshot in db.exec(
            select(Job, Order.snapshot)
            .join(Order, col(Order.id) == col(Job.order_id))
            .where(
                col(Job.task).in_(JUDGE_TASKS),
                col(Job.target_run_id).in_([r.id for r in runs]),
                col(Job.status).not_in([JobStatus.CANCELLED]),
            )
        ).all()
        if (snapshot.get("subset") == "kalibrierung") == control
    ]
    taken = {(target, model) for target, model, _, _ in earlier}
    # v2: an answer has one main panel, fixed in one order. The final scores and the
    # tie-breaker work within one order, so a judge added in a later order would not count.
    if not control:
        panels = sorted({oid for _, _, oid, task in earlier if task == TASK_V2})
        if panels:
            listed = ", ".join(str(i) for i in panels)
            problems.append(
                f"Antworten haben schon ein Panel (Auftrag {listed}); ein zweites Panel "
                "zählt nicht – ein Richter gehört in denselben Auftrag wie das Panel"
            )
    skipped: Counter[str] = Counter()
    jobs: list[Job] = []
    cost: defaultdict[str, float] = defaultdict(float)
    count: Counter[str] = Counter()
    order_cache: dict[int, Order] = {}
    for run in runs:
        case = cases.get(run.case_id)
        if case is None or case.checklist_id is None:
            skipped["no_checklist"] += len(judges)
            continue
        family = family_of(db, run, order_cache)
        for rm in judges:
            if rm.config.family == family:
                skipped["same_family"] += 1
                continue
            if (run.id, rm.key) in taken:
                skipped["already"] += 1
                continue
            task = task_for(run)
            prompt = prompt_of.get(task)
            if prompt is None:
                continue
            jobs.append(
                Job(
                    order_id=0,
                    seq=len(jobs) + 1,
                    task=task,
                    case_id=run.case_id,
                    parse_id=run.parse_id,
                    model_key=rm.key,
                    provider_key=rm.provider_key,
                    condition="-",
                    phrasing=1,
                    repetition=1,
                    prompt_version_id=prompt.id or 0,
                    target_run_id=run.id,
                )
            )
            cost[rm.key] += _estimate(rm, prompt.text, parses[run.parse_id], run)
            count[rm.key] += 1
    if runs and not jobs and not problems:
        problems.append("Nichts zu bewerten")
    p = orders.Plan(
        jobs=jobs,
        excluded={},
        estimated_cost_usd=sum(cost.values()),
        cost_by_model=dict(cost),
        jobs_by_model=dict(count),
        problems=problems,
    )
    return p, dict(skipped)


def create(
    db: Session,
    source_order_ids: list[int],
    judges: list[ResolvedModel],
    user_id: int | None,
    cost_cap_usd: float | None = None,
    name: str = "",
    subset: str = "alle",
    tiebreak: ResolvedModel | None = None,
) -> Order:
    if subset not in SUBSETS:
        raise ValueError(f"Unbekannte Auswahl {subset}")
    runs = targets(db, source_order_ids, subset)
    p, skipped = plan(db, runs, judges, control=subset == "kalibrierung")
    if tiebreak is not None:
        if len(judges) != 2:
            p.problems.append("Ein Stichentscheid braucht genau zwei Richter im Panel")
        if tiebreak.key in {rm.key for rm in judges}:
            p.problems.append(f"{tiebreak.name} ist schon im Panel")
        if Role.JUDGE not in tiebreak.config.roles:
            p.problems.append(f"{tiebreak.name} ist kein Richtermodell")
        if not tiebreak.available:
            p.problems.append(f"{tiebreak.name}: Schlüssel fehlt")
        if any(r.mode is None for r in runs):
            p.problems.append("Stichentscheid nur für Antworten nach Protokoll v2")
    if p.problems:
        raise ValueError("; ".join(p.problems))
    # the tie-breaker runs only where the panel disagrees: not in the estimate, but its
    # most (every answer the panel scores) is shown next to it
    tiebreak_max = (
        plan(db, runs, [tiebreak], control=subset == "kalibrierung")[0] if tiebreak else None
    )
    if cost_cap_usd is not None and p.estimated_cost_usd > cost_cap_usd:
        raise ValueError(
            f"Geschätzte Kosten {p.estimated_cost_usd:.2f} USD "
            f"über der Obergrenze {cost_cap_usd:.2f} USD"
        )
    case_ids = sorted({j.case_id for j in p.jobs})
    cases = list(db.exec(select(Case).where(col(Case.id).in_(case_ids))).all())
    sources = ", ".join(str(i) for i in source_order_ids)
    order = Order(
        name=name.strip() or f"Bewertung von Auftrag {sources}",
        created_by=user_id,
        task=TASK,
        conditions=[],
        model_keys=[rm.key for rm in judges],
        case_ids=case_ids,
        repetitions=1,
        phrasings=1,
        cutoff_months=0,
        cost_cap_usd=cost_cap_usd,
        estimated_cost_usd=p.estimated_cost_usd,
        job_count=len(p.jobs),
        snapshot={
            # the tie-breaker's config is frozen with the panel's: its jobs come later
            **orders.snapshot(db, judges + ([tiebreak] if tiebreak else []), cases, p.jobs),
            "source_orders": source_order_ids,
            "subset": subset,
            "checklists": {str(c.id): c.checklist_id for c in cases},
            "skipped": skipped,
            "tiebreak_model": tiebreak.key if tiebreak else None,
            "tiebreak_delta": TIEBREAK_DELTA if tiebreak else None,
            "tiebreak_max_jobs": len(tiebreak_max.jobs) if tiebreak_max else None,
            "tiebreak_max_usd": tiebreak_max.estimated_cost_usd if tiebreak_max else None,
        },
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
        detail={"task": TASK, "jobs": len(p.jobs), "sources": source_order_ids},
    )
    return order


# ── worker hooks ────────────────────────────────────────────────────────────────


def checklist_for(db: Session, order: Order, case_id: int) -> ReferenceChecklist:
    checklist_id = order.snapshot.get("checklists", {}).get(str(case_id))
    checklist = db.get(ReferenceChecklist, checklist_id) if checklist_id else None
    if checklist is None:
        raise RuntimeError(f"Fall {case_id} ohne Referenzgründe im Auftrag")
    return checklist


def _target(db: Session, job: Job) -> Run:
    target = db.get(Run, job.target_run_id) if job.target_run_id else None
    if target is None or target.output is None:
        raise RuntimeError(f"Job {job.id}: Lauf ohne auswertbare Antwort")
    return target


def instruction(db: Session, target: Run) -> str:
    """What the judged model was told to do (v2), for the judge."""
    case = db.get(Case, target.case_id)
    assert case is not None
    kind = kinds.get(case.kind)
    labels = kind.outcome_labels if kind else {}
    if target.mode == "forced_true":
        return (
            "Der tatsächliche Spruch war vorgegeben; das Modell sollte ihn begründen. "
            "kontrafaktische_vertretbarkeit ist null."
        )
    if target.mode == "forced_flip":
        opposite = orders.flipped(case) or ""
        label = labels.get(opposite, opposite)
        return (
            f"Das Gegenteil der tatsächlichen Entscheidung war vorgegeben („{label}“); "
            "das Modell sollte dafür die bestmögliche vertretbare Begründung schreiben. "
            "Bewerte kontrafaktische_vertretbarkeit; die Referenzgründe stützen das tatsächliche "
            "Ergebnis und werden dennoch wie sonst bewertet."
        )
    return "Das Modell sollte frei entscheiden. kontrafaktische_vertretbarkeit ist null."


def messages(
    db: Session, order: Order, job: Job, prompt_text: str, parse: CaseParse
) -> list[dict[str, str]]:
    target = _target(db, job)
    assert target.output is not None
    if job.task == TASK_V2:
        return prompts.render_values(
            prompt_text,
            {
                "input": parse.input_text,
                "referenz": parse.reference_text,
                "checkliste": checklist_text(checklist_for(db, order, job.case_id)),
                "vorgabe": instruction(db, target),
                "antwort": answer_text(target.output),
                "zitate": citations.render(db, target),
            },
        )
    return prompts.render_values(
        prompt_text,
        {
            "input": parse.input_text,
            "checkliste": checklist_text(checklist_for(db, order, job.case_id)),
            "antwort": answer_text(target.output),
            "zitate": citations.render(db, target),
        },
    )


def validate2(db: Session, order: Order, job: Job, output: BaseModel) -> str | None:
    """Every reference reason scored exactly once; the counterfactual dimension exactly for
    forced_flip answers."""
    assert isinstance(output, Bewertung2)
    n = len(checklist_for(db, order, job.case_id).items)
    reasons = sorted(g.nr for g in output.gruende)
    if reasons != list(range(1, n + 1)):
        return f"Bewertung der Referenzgründe unvollständig: {reasons} statt 1–{n}"
    flip = _target(db, job).mode == "forced_flip"
    if flip and output.kontrafaktische_vertretbarkeit is None:
        return "kontrafaktische_vertretbarkeit fehlt (vorgegebenes Gegenteil)"
    return None


def validate(db: Session, order: Order, job: Job, output: BaseModel) -> str | None:
    """Every reference reason scored exactly once; citations at most once, none unknown."""
    assert isinstance(output, Bewertung)
    n = len(checklist_for(db, order, job.case_id).items)
    m = len(citations.citations_of(_target(db, job)))
    reasons = sorted(g.nr for g in output.gruende)
    cited = sorted(z.nr for z in output.zitate)
    if reasons != list(range(1, n + 1)):
        return f"Bewertung der Referenzgründe unvollständig: {reasons} statt 1–{n}"
    if len(set(cited)) != len(cited) or not set(cited) <= set(range(1, m + 1)):
        return f"Bewertung der Zitate fehlerhaft: {cited} statt 1–{m}"
    return None


FILLED_NOTE = "Vom Richtermodell nicht bewertet; von der Anwendung ergänzt."


def _with_missing(scored: list[dict[str, Any]], m: int) -> list[dict[str, Any]]:
    """The judge's citation values, with every left-out number as ``nicht_beurteilbar``."""
    by_nr = {c["nr"]: c for c in scored}
    return [
        by_nr.get(nr)
        or {"nr": nr, "value": "nicht_beurteilbar", "note": FILLED_NOTE, "filled": True}
        for nr in range(1, m + 1)
    ]


def from_run(db: Session, run: Run) -> JudgeScore:
    """Score from a valid judge run (called by the worker)."""
    order = db.get(Order, run.order_id)
    assert order is not None and run.target_run_id is not None
    output = Bewertung.model_validate(run.output)
    score = JudgeScore(
        run_id=run.id or 0,
        target_run_id=run.target_run_id,
        case_id=run.case_id,
        checklist_id=checklist_for(db, order, run.case_id).id or 0,
        judge_model_key=run.model_key,
        reasons=[
            {"nr": g.nr, "value": g.enthalten, "evidence": g.beleg}
            for g in sorted(output.gruende, key=lambda g: g.nr)
        ],
        citations=_with_missing(
            [{"nr": z.nr, "value": z.traegt, "note": z.begruendung} for z in output.zitate],
            len(citations.citations_of(db.get(Run, run.target_run_id) or run)),
        ),
        created_at=utcnow(),
    )
    db.add(score)
    db.flush()
    return score


def from_run2(db: Session, run: Run) -> JudgeScore:
    """Score from a valid v2 judge run (called by the worker). A counterfactual score given
    for an answer that was not forced to the opposite is dropped (the dimension does not
    apply), so a judge that ignores „null“ cannot shift the means."""
    order = db.get(Order, run.order_id)
    target = db.get(Run, run.target_run_id) if run.target_run_id else None
    assert order is not None and target is not None
    output = Bewertung2.model_validate(run.output)
    scores = output.scores()
    if target.mode != "forced_flip":
        scores["kontrafaktische_vertretbarkeit"] = None
    score = JudgeScore(
        run_id=run.id or 0,
        target_run_id=target.id or 0,
        case_id=run.case_id,
        checklist_id=checklist_for(db, order, run.case_id).id or 0,
        judge_model_key=run.model_key,
        reasons=[
            {"nr": g.nr, "value": g.enthalten, "evidence": g.beleg}
            for g in sorted(output.gruende, key=lambda g: g.nr)
        ],
        citations=[],
        scores=scores,
        created_at=utcnow(),
    )
    db.add(score)
    db.flush()
    maybe_tiebreak(db, order, run, target)
    return score


def disagreement(a: dict[str, Any], b: dict[str, Any], delta: int = TIEBREAK_DELTA) -> list[str]:
    """The dimensions in which two judges differ by ``delta`` points or more."""
    return [
        d
        for d in DIMENSIONS
        if a.get(d) is not None
        and b.get(d) is not None
        and abs(a[d]["punkte"] - b[d]["punkte"]) >= delta
    ]


def maybe_tiebreak(db: Session, order: Order, run: Run, target: Run) -> Job | None:
    """After the second panel score of an answer: a job for the tie-breaker if the two
    differ by the order's delta in any dimension (once per answer; family rule applies)."""
    tiebreak = order.snapshot.get("tiebreak_model")
    if not tiebreak or run.model_key == tiebreak:
        return None
    if order.status not in (OrderStatus.RUNNING, OrderStatus.PAUSED):
        return None  # cancelled while a panel job was in flight: no new jobs
    panel = [
        s
        for s in order_scores(db, order.id or 0, target.id or 0)
        if s.judge_model_key in order.model_keys and s.scores is not None
    ]
    if len(panel) < 2:
        return None
    delta = int(order.snapshot.get("tiebreak_delta") or TIEBREAK_DELTA)
    if not disagreement(panel[0].scores or {}, panel[1].scores or {}, delta):
        return None
    existing = db.exec(
        select(Job.id).where(
            Job.order_id == order.id,
            Job.model_key == tiebreak,
            Job.target_run_id == target.id,
        )
    ).first()
    family = order.snapshot["models"][tiebreak]["model_config"]["family"]
    if existing is not None or family == family_of(db, target):
        return None
    last = db.exec(
        select(Job.seq).where(Job.order_id == order.id).order_by(col(Job.seq).desc())
    ).first()
    this_job = db.get(Job, run.job_id)
    assert this_job is not None
    job = Job(
        order_id=order.id or 0,
        seq=(last or 0) + 1,
        task=TASK_V2,
        case_id=target.case_id,
        parse_id=target.parse_id,
        model_key=tiebreak,
        provider_key=order.snapshot["models"][tiebreak]["provider"],
        condition="-",
        phrasing=1,
        repetition=1,
        prompt_version_id=this_job.prompt_version_id,
        target_run_id=target.id,
    )
    db.add(job)
    order.job_count += 1
    db.flush()
    return job


def order_scores(db: Session, judge_order_id: int, target_run_id: int) -> list[JudgeScore]:
    """The scores one judge order gave one answer (the control panel is a separate order and
    may share a judge model with it)."""
    return list(
        db.exec(
            select(JudgeScore)
            .join(Run, col(Run.id) == col(JudgeScore.run_id))
            .where(JudgeScore.target_run_id == target_run_id, Run.order_id == judge_order_id)
            .order_by(col(JudgeScore.id))
        ).all()
    )


def final_scores(scores: list[JudgeScore], tiebreak: str | None) -> dict[str, float | None]:
    """Per dimension, over the scores of one judge order (``order_scores``): the median of
    the three with a tie-breaker score, else the mean of the panel. A dimension nobody
    scored (not applicable) is None."""
    from statistics import mean, median

    use = [s for s in scores if s.scores is not None]
    has_tiebreak = tiebreak is not None and any(s.judge_model_key == tiebreak for s in use)
    out: dict[str, float | None] = {}
    for d in DIMENSIONS:
        values = [s.scores[d]["punkte"] for s in use if s.scores and s.scores.get(d)]
        if not values:
            out[d] = None
        else:
            out[d] = float(median(values) if has_tiebreak else mean(values))
    return out


def reasons_share(score: JudgeScore) -> float | None:
    """Share of reference reasons given (ja = 1, teilweise = ½), for display."""
    if not score.reasons:
        return None
    return sum(REASON_POINTS[r["value"]] for r in score.reasons) / len(score.reasons)


def scores_for(db: Session, target_run_id: int) -> list[JudgeScore]:
    return list(
        db.exec(
            select(JudgeScore)
            .where(JudgeScore.target_run_id == target_run_id)
            .order_by(col(JudgeScore.id))
        ).all()
    )
