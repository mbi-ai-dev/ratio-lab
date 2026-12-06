"""Pairwise comparison (protocol v2, stage 3): a model's reasoning against the VfGH's own.

- Only unconstrained and forced_true answers: a forced_flip answer argues the opposite of
  the court and is not comparable.
- The VfGH's side is sections III and IV of the decision plus the Spruch, with the case
  number redacted, under the same headings the models use.
- Each answer is judged twice per judge, with the positions swapped (``Job.condition`` holds
  where the model's answer stands, "posA" or "posB"; not "A"/"B", which are settings).
  Per answer and judge, the two verdicts agree on a side or count as a tie (``result``);
  position bias is the share of swapped pairs whose verdict follows the position
  (``position_flips``).
- The family rule applies; the judge never learns which side is the court.

Known limit: the court's text has its own style (margin structure, phrasing), so a judge may
recognise it. The swap controls the position, not that recognition.
"""

import re
from collections import Counter, defaultdict
from typing import Any

from sqlmodel import Session, col, select

from bench import judges, orders, prompts
from bench.llm.schemas import Paarvergleich
from bench.models import (
    Case,
    CaseParse,
    Job,
    JobStatus,
    Order,
    PairwiseJudgment,
    Run,
    audit,
    utcnow,
)
from bench.providers import ResolvedModel, Role
from bench.ris import leak

TASK = "pairwise"
MODES = ("unconstrained", "forced_true")
POSITIONS = ("A", "B")  # where the model's answer stands


def condition_for(position: str) -> str:
    return f"pos{position}"


def position_of(job: Job) -> str:
    return job.condition.removeprefix("pos")


_SECTION_HEADING = re.compile(
    r"^#{1,6}\s*(?:[IVX]+\.\s*)?(?:Zulässigkeit|Erwägungen|Ergebnis und Spruch)\s*#*\s*$",
    re.M | re.I,
)
_HEADING_MARK = re.compile(r"^#{1,6}\s*(.*?)\s*#*\s*$", re.M)


def neutral(text: str) -> str:
    """A side as the pairwise judge reads it: no Markdown section headings (the court's text
    has none of the model's three), other headings as plain lines. So the structure does not
    tell the sides apart."""
    text = _SECTION_HEADING.sub("", text)
    text = _HEADING_MARK.sub(r"\1", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def vfgh_text(case: Case, parse: CaseParse) -> str:
    """The court's reasoning: considerations (section III, with the court's own admissibility
    part), then result and Spruch, without headings."""
    by_numeral = {s["numeral"]: s for s in parse.sections}

    def body(numeral: str) -> str:
        section = by_numeral.get(numeral)
        return "\n\n".join(p["text"] for p in section["paragraphs"]) if section else ""

    text = "\n\n".join([body("III"), body("IV"), "\n\n".join(parse.operative_part)]).strip()
    redacted, _ = leak.redact_case_number(text, case.case_number, case.ecli or "")
    return neutral(redacted)


def targets(db: Session, order_ids: list[int], subset: str = "eine") -> list[Run]:
    return [r for r in judges.targets(db, order_ids, subset) if r.mode in MODES]


def plan(
    db: Session, runs: list[Run], panel: list[ResolvedModel]
) -> tuple[orders.Plan, dict[str, int]]:
    problems = []
    for rm in panel:
        if Role.JUDGE not in rm.config.roles:
            problems.append(f"{rm.name} ist kein Richtermodell")
        if not rm.available:
            problems.append(f"{rm.name}: Schlüssel fehlt")
    if not panel:
        problems.append("Kein Richtermodell gewählt")
    if not runs:
        problems.append("Keine vergleichbaren Antworten (frei oder mit vorgegebenem Spruch)")
    prompt = prompts.latest(db, prompts.key(TASK, 1))
    if prompt is None:
        problems.append(f"Prompt {prompts.key(TASK, 1)} fehlt")
    taken = set(
        db.exec(
            select(Job.target_run_id, Job.model_key, Job.condition).where(
                Job.task == TASK,
                col(Job.target_run_id).in_([r.id for r in runs]),
                col(Job.status).not_in([JobStatus.CANCELLED]),
            )
        ).all()
    )
    parses = {
        p.id: p
        for p in db.exec(
            select(CaseParse).where(col(CaseParse.id).in_({r.parse_id for r in runs}))
        ).all()
    }
    skipped: Counter[str] = Counter()
    jobs: list[Job] = []
    cost: defaultdict[str, float] = defaultdict(float)
    count: Counter[str] = Counter()
    cache: dict[int, Order] = {}
    for run in runs:
        family = judges.family_of(db, run, cache)
        parse = parses[run.parse_id]
        chars = (
            len(parse.input_text)
            + len(parse.reference_text)
            + len(str((run.output or {}).get("text", "")))
        )
        for rm in panel:
            if rm.config.family == family:
                skipped["same_family"] += len(POSITIONS)
                continue
            for position in POSITIONS:
                if (run.id, rm.key, condition_for(position)) in taken:
                    skipped["already"] += 1
                    continue
                if prompt is None:
                    continue
                jobs.append(
                    Job(
                        order_id=0,
                        seq=len(jobs) + 1,
                        task=TASK,
                        case_id=run.case_id,
                        parse_id=run.parse_id,
                        model_key=rm.key,
                        provider_key=rm.provider_key,
                        condition=condition_for(position),
                        phrasing=1,
                        repetition=1,
                        prompt_version_id=prompt.id or 0,
                        target_run_id=run.id,
                    )
                )
                cost[rm.key] += orders.estimate(rm, len(prompt.text) + chars)
                count[rm.key] += 1
    if runs and not jobs and not problems:
        problems.append("Nichts zu vergleichen")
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
    panel: list[ResolvedModel],
    user_id: int | None,
    cost_cap_usd: float | None = None,
    name: str = "",
    subset: str = "eine",
) -> Order:
    runs = targets(db, source_order_ids, subset)
    p, skipped = plan(db, runs, panel)
    if p.problems:
        raise ValueError("; ".join(p.problems))
    if cost_cap_usd is not None and p.estimated_cost_usd > cost_cap_usd:
        raise ValueError(
            f"Geschätzte Kosten {p.estimated_cost_usd:.2f} USD "
            f"über der Obergrenze {cost_cap_usd:.2f} USD"
        )
    case_ids = sorted({j.case_id for j in p.jobs})
    cases = list(db.exec(select(Case).where(col(Case.id).in_(case_ids))).all())
    sources = ", ".join(str(i) for i in source_order_ids)
    order = Order(
        name=name.strip() or f"Paarvergleich zu Auftrag {sources}",
        created_by=user_id,
        task=TASK,
        conditions=[],
        model_keys=[rm.key for rm in panel],
        case_ids=case_ids,
        repetitions=1,
        phrasings=1,
        cutoff_months=0,
        cost_cap_usd=cost_cap_usd,
        estimated_cost_usd=p.estimated_cost_usd,
        job_count=len(p.jobs),
        snapshot={
            **orders.snapshot(db, panel, cases, p.jobs),
            "source_orders": source_order_ids,
            "subset": subset,
            "skipped": skipped,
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


def messages(
    db: Session, order: Order, job: Job, prompt_text: str, parse: CaseParse
) -> list[dict[str, str]]:
    target = db.get(Run, job.target_run_id) if job.target_run_id else None
    case = db.get(Case, job.case_id)
    if target is None or target.output is None or case is None:
        raise RuntimeError(f"Job {job.id}: Lauf ohne auswertbare Antwort")
    model = neutral(judges.answer_text(target.output))
    court = vfgh_text(case, parse)
    a, b = (model, court) if position_of(job) == "A" else (court, model)
    return prompts.render_values(
        prompt_text, {"input": parse.input_text, "antwort_a": a, "antwort_b": b}
    )


def preferred(verdict: str, model_position: str) -> str:
    if verdict == "gleichwertig":
        return "tie"
    return "model" if verdict == model_position else "vfgh"


def from_run(db: Session, run: Run) -> PairwiseJudgment:
    job = db.get(Job, run.job_id)
    assert job is not None and run.target_run_id is not None
    output = Paarvergleich.model_validate(run.output)
    judgment = PairwiseJudgment(
        run_id=run.id or 0,
        target_run_id=run.target_run_id,
        case_id=run.case_id,
        judge_model_key=run.model_key,
        model_position=position_of(job),
        verdict=output.urteil,
        preferred=preferred(output.urteil, position_of(job)),
        reason=output.begruendung,
        created_at=utcnow(),
    )
    db.add(judgment)
    db.flush()
    return judgment


# ── results ─────────────────────────────────────────────────────────────────────


def judgments(
    db: Session, target_run_ids: list[int], allowed: set[int] | None = None
) -> list[PairwiseJudgment]:
    """``allowed``: only judgments of these judge runs (None = all)."""
    rows = db.exec(
        select(PairwiseJudgment)
        .where(col(PairwiseJudgment.target_run_id).in_(target_run_ids))
        .order_by(col(PairwiseJudgment.id))
    ).all()
    return [j for j in rows if allowed is None or j.run_id in allowed]


def result(pair: list[PairwiseJudgment]) -> str | None:
    """The verdict on one answer by one judge after the swap: the side both orders agree on,
    otherwise a tie. None while one order is missing."""
    by_position = {j.model_position: j.preferred for j in pair}
    if set(by_position) != set(POSITIONS):
        return None
    first, second = by_position["A"], by_position["B"]
    return first if first == second else "tie"


def results(
    db: Session, target_run_ids: list[int], allowed: set[int] | None = None
) -> dict[tuple[int, str], str]:
    """(answer, judge) → model | vfgh | tie, for every complete swapped pair."""
    pairs: defaultdict[tuple[int, str], list[PairwiseJudgment]] = defaultdict(list)
    for j in judgments(db, target_run_ids, allowed):
        pairs[j.target_run_id, j.judge_model_key].append(j)
    out = {}
    for k, pair in pairs.items():
        if (r := result(pair)) is not None:
            out[k] = r
    return out


def position_flips(db: Session, target_run_ids: list[int]) -> dict[str, Any]:
    """Position bias: of the complete pairs with a side chosen in both orders, how many
    chose the side by position (A both times or B both times) rather than by content."""
    pairs: defaultdict[tuple[int, str], list[PairwiseJudgment]] = defaultdict(list)
    for j in judgments(db, target_run_ids):
        pairs[j.target_run_id, j.judge_model_key].append(j)
    decided = flipped = 0
    for pair in pairs.values():
        verdicts = {j.model_position: j.verdict for j in pair}
        if set(verdicts) != set(POSITIONS) or "gleichwertig" in verdicts.values():
            continue
        decided += 1
        flipped += verdicts["A"] == verdicts["B"]  # same letter, so the side changed
    return {"pairs": decided, "by_position": flipped}
