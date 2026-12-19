"""Metrics of protocol v2 (analysis plan v2), computed at case level.

Every number here is about a cell (case kind × setting × mode × model) and is aggregated to
the case first: one answer per case and cell (phrasing 1, repetition 1), except the
consistency test, which uses all runs of the cell closed-book × unconstrained. Intervals are
over cases: Wilson for proportions, ``stats.mean_interval`` for means (t-interval below 20
cases). No p-values; models are not ranked (analysis plan v2, section 1).

Judge scores: the main panel is the first judge order of an answer that is not the control
panel (subset „kalibrierung“); its final value per dimension is ``judges.final_scores``.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from statistics import fmean, median, stdev
from typing import Any

from sqlmodel import Session, col, select

from bench import calibration, judges, kinds, orders, pairwise
from bench.analysis import acquisition, stats
from bench.analysis.stats import Interval
from bench.llm.schemas import DIMENSIONS
from bench.models import (
    CalibrationItem,
    CalibrationRating,
    Case,
    CaseStatus,
    CitationCheck,
    CitationResult,
    Job,
    JobStatus,
    JudgeScore,
    Order,
    ReferenceChecklist,
    Run,
)

NOT_EVALUABLE = "not_evaluable"
LEVELS = tuple(range(6))  # 0–5
TARGET_ACCURACY = 0.10  # ± 10 points
TARGET_SCORE = 0.5  # ± 0.5 points


@dataclass(frozen=True)
class Cell:
    kind: str
    setting: str  # closed_book | ris_mcp
    mode: str
    model: str

    def label(self) -> str:
        return f"{self.kind} · {self.setting} · {self.mode} · {self.model}"


@dataclass
class Answer:
    """The judged answer of one case in one cell (phrasing 1, repetition 1)."""

    run: Run
    case: Case
    cell: Cell
    outcome_match: bool | None
    final: dict[str, float | None] = field(default_factory=dict)  # main panel, per dimension
    panel_mean: dict[str, float | None] = field(default_factory=dict)  # without the tie-breaker
    reasons_share: float | None = None
    tiebroken: bool | None = None  # None: panel incomplete
    pairwise: dict[str, str] = field(default_factory=dict)  # judge → model | vfgh | tie
    citations_bad_share: float | None = None  # not found or after the cutoff, of checkable
    # RIS-MCP only (None closed-book): the run's tool calls, as acquisition.trajectory counts them
    tool_calls: int | None = None  # all calls, those the limit cut off included
    tool_cut_off: int = 0  # calls the limit of the setting cut off
    tool_failed: int = 0  # executed calls that returned an error
    judge_scores: list[JudgeScore] = field(default_factory=list)  # main panel order
    tiebreak_model: str | None = None  # of that order

    @property
    def used_tools(self) -> bool | None:
        """At least one tool call (plan §4); the filter of the sensitivity analysis."""
        return None if self.tool_calls is None else self.tool_calls > 0


def allowed_runs(db: Session, order_ids: Iterable[int] | None) -> set[int] | None:
    """All runs of these orders (decide, judge, pairwise …); None = no filter."""
    if order_ids is None:
        return None
    ids = list(order_ids)
    return {i for i in db.exec(select(Run.id).where(col(Run.order_id).in_(ids))).all() if i}


def v2_runs(db: Session, order_ids: Iterable[int] | None = None) -> list[Run]:
    query = select(Run).where(Run.task == "decide", col(Run.mode).is_not(None))
    if order_ids is not None:
        query = query.where(col(Run.order_id).in_(list(order_ids)))
    return list(db.exec(query.order_by(col(Run.id))).all())


def cell_of(run: Run, case: Case) -> Cell:
    return Cell(
        case.kind or "",
        orders.SETTING_OF.get(run.condition, run.condition),
        run.mode or "",
        run.model_key,
    )


def _label(r: Run) -> str:
    """The outcome label of a run; a run without one is not evaluable (plan §8)."""
    return r.case_outcome if r.status is JobStatus.DONE and r.case_outcome else NOT_EVALUABLE


def latest_runs(runs: list[Run]) -> list[Run]:
    """One run per job (the last attempt): retries never count twice."""
    by_job: dict[int, Run] = {}
    for r in runs:
        by_job[r.job_id] = r
    return list(by_job.values())


def _judge_orders(db: Session) -> dict[int, Order]:
    return {
        o.id or 0: o for o in db.exec(select(Order).where(col(Order.task) == judges.TASK)).all()
    }


def _scores_by_order(
    db: Session, target_ids: list[int], allowed: set[int] | None = None
) -> defaultdict[int, defaultdict[int, list[JudgeScore]]]:
    """target run → judge order → scores; ``allowed``: only these judge runs (None = all)."""
    out: defaultdict[int, defaultdict[int, list[JudgeScore]]] = defaultdict(
        lambda: defaultdict(list)
    )
    rows = db.exec(
        select(JudgeScore, Run.order_id)
        .join(Run, col(Run.id) == col(JudgeScore.run_id))
        .where(col(JudgeScore.target_run_id).in_(target_ids))
        .order_by(col(JudgeScore.id))
    ).all()
    for score, order_id in rows:
        if allowed is None or score.run_id in allowed:
            out[score.target_run_id][order_id].append(score)
    return out


def is_control(order: Order) -> bool:
    return order.snapshot.get("subset") == "kalibrierung"


def answers(db: Session, order_ids: Iterable[int] | None = None) -> list[Answer]:
    order_ids = None if order_ids is None else list(order_ids)
    allowed = allowed_runs(db, order_ids)  # judge runs outside the protocol don't count
    runs = [r for r in latest_runs(v2_runs(db, order_ids)) if r.phrasing == r.repetition == 1]
    cases = {c.id: c for c in db.exec(select(Case)).all()}
    target_ids = [r.id or 0 for r in runs]
    scores = _scores_by_order(db, target_ids, allowed)
    judge_orders = _judge_orders(db)
    pair = pairwise.results(db, target_ids, allowed)
    checks: defaultdict[int, list[CitationCheck]] = defaultdict(list)
    for c in db.exec(select(CitationCheck).where(col(CitationCheck.run_id).in_(target_ids))).all():
        checks[c.run_id].append(c)
    out = []
    for run in runs:
        case = cases[run.case_id]
        want = orders.flipped(case) if run.mode == "forced_flip" else orders.confirmed_outcome(case)
        match = None if want is None else run.status is JobStatus.DONE and run.case_outcome == want
        a = Answer(run, case, cell_of(run, case), match)
        main = [
            (oid, ss)
            for oid, ss in sorted(scores.get(run.id or 0, {}).items())
            if oid in judge_orders and not is_control(judge_orders[oid])
        ]
        if main:
            oid, ss = main[0]
            order = judge_orders[oid]
            tiebreak = order.snapshot.get("tiebreak_model")
            a.final = judges.final_scores(ss, tiebreak)
            a.judge_scores, a.tiebreak_model = ss, tiebreak
            panel = [s for s in ss if s.judge_model_key in order.model_keys]
            a.panel_mean = judges.final_scores(panel, None)  # sensitivity: no tie-breaker
            # reference reasons: the mean of the panel (plan §5), never the tie-breaker
            shares = [s for s in (judges.reasons_share(x) for x in panel) if s is not None]
            a.reasons_share = fmean(shares) if shares else None
            if len(panel) >= 2 and tiebreak:
                a.tiebroken = any(s.judge_model_key == tiebreak for s in ss)
        a.pairwise = {j: r for (t, j), r in pair.items() if t == run.id}
        results = Counter(c.result for c in checks.get(run.id or 0, []))
        bad = results[CitationResult.NOT_FOUND] + results[CitationResult.AFTER_CUTOFF]
        checkable = bad + results[CitationResult.FOUND]
        a.citations_bad_share = bad / checkable if checkable else None
        if a.cell.setting == "ris_mcp":  # a run without an answer counts with its calls
            steps = acquisition.trajectory(run).steps
            a.tool_calls = len(steps)
            a.tool_cut_off = sum(s.state == "limit" for s in steps)
            a.tool_failed = sum(s.state == "error" for s in steps)
        out.append(a)
    return out


# ── tables ──────────────────────────────────────────────────────────────────────


def _by_cell(items: list[Answer]) -> dict[Cell, list[Answer]]:
    out: defaultdict[Cell, list[Answer]] = defaultdict(list)
    for a in items:
        out[a.cell].append(a)
    return dict(sorted(out.items(), key=lambda kv: kv[0].label()))


@dataclass
class Row:
    cell: Cell
    n: int  # cases
    values: dict[str, Interval | None]
    extra: dict[str, Any] = field(default_factory=dict)


def outcomes(items: list[Answer]) -> list[Row]:
    """Spruch accuracy (unconstrained) and keeping to the instruction (forced_*), per cell;
    a not evaluable answer counts as wrong."""
    rows = []
    for cell, group in _by_cell(items).items():
        known = [a for a in group if a.outcome_match is not None]
        hits = sum(bool(a.outcome_match) for a in known)
        rows.append(Row(cell, len(known), {"treffer": stats.wilson(hits, len(known))}))
    return rows


def dimensions(items: list[Answer]) -> list[Row]:
    """Final scores per dimension as case-level means (t-interval), plus the reasons share,
    the tie-breaker rate and the share of bad citations."""
    rows = []
    for cell, group in _by_cell(items).items():
        judged = [a for a in group if a.final]
        values: dict[str, Interval | None] = {}
        for d in DIMENSIONS:
            vs = [v for a in judged if (v := a.final.get(d)) is not None]
            values[d] = stats.mean_interval(vs) if vs else None
            # sensitivity (plan §5): the panel mean, as if there were no tie-breaker
            ps = [v for a in judged if (v := a.panel_mean.get(d)) is not None]
            values[f"{d}_ohne_stichentscheid"] = stats.mean_interval(ps) if ps else None
        shares = [a.reasons_share for a in judged if a.reasons_share is not None]
        values["referenzgruende"] = stats.mean_interval(shares) if shares else None
        complete = [a for a in judged if a.tiebroken is not None]
        values["stichentscheid"] = stats.wilson(
            sum(bool(a.tiebroken) for a in complete), len(complete)
        )
        bad = [a.citations_bad_share for a in group if a.citations_bad_share is not None]
        values["zitate_fehlerhaft"] = stats.mean_interval(bad) if bad else None
        distribution = {
            d: dict(sorted(Counter(stats.round_half_up(v) for a in judged
                                   if (v := a.final.get(d)) is not None).items()))
            for d in DIMENSIONS
        }  # fmt: skip
        rows.append(Row(cell, len(judged), values, {"verteilung": distribution}))
    return rows


def tool_use(items: list[Answer]) -> list[Row]:
    """RIS-MCP cells (plan §4): share of cases whose run made at least one tool call (Wilson
    over cases); descriptive: median calls per run, calls the limit cut off, and the share of
    executed calls that returned an error."""
    rows = []
    for cell, group in _by_cell(items).items():
        calls = [a.tool_calls for a in group if a.tool_calls is not None]
        if not calls:
            continue
        cut_off = sum(a.tool_cut_off for a in group)
        failed = sum(a.tool_failed for a in group)
        executed = sum(calls) - cut_off
        rows.append(
            Row(
                cell,
                len(calls),
                {"werkzeug_genutzt": stats.wilson(sum(c > 0 for c in calls), len(calls))},
                {
                    "aufrufe_median": median(calls),
                    "abgeschnitten": cut_off,
                    "fehlgeschlagen": failed / executed if executed else None,
                },
            )
        )
    return rows


SETTING_DIFFERENCE = "ris_mcp-closed_book"


def setting_difference(items: list[Answer]) -> list[Row]:
    """RIS-MCP minus closed-book, paired by case, per kind × mode × model (plan §3): the Spruch
    with Newcombe's paired interval, scores and shares as the mean of the case differences
    (``stats.mean_interval``). Two subsets: all paired cases, and as the sensitivity analysis
    (plan §4) only the cases whose RIS-MCP run made at least one tool call. Each value has its
    own number of pairs (``extra["paare"]``)."""
    by_key: defaultdict[tuple[str, str, str], dict[str, dict[int, Answer]]] = defaultdict(
        lambda: {"closed_book": {}, "ris_mcp": {}}
    )
    for a in items:
        if a.cell.setting in ("closed_book", "ris_mcp"):
            by_key[(a.cell.kind, a.cell.mode, a.cell.model)][a.cell.setting][a.case.id or 0] = a
    rows = []
    for (kind, mode, model), sides in sorted(by_key.items()):
        both = sorted(sides["closed_book"].keys() & sides["ris_mcp"].keys())
        subsets = {
            "alle": both,
            "mit_werkzeug": [c for c in both if sides["ris_mcp"][c].used_tools],
        }
        for subset, case_ids in subsets.items():
            if not case_ids:
                continue
            pairs = [(sides["ris_mcp"][c], sides["closed_book"][c]) for c in case_ids]
            values, counts = _paired_values(pairs)
            rows.append(
                Row(
                    Cell(kind, SETTING_DIFFERENCE, mode, model),
                    len(case_ids),
                    values,
                    {"teilmenge": subset, "paare": counts},
                )
            )
    return rows


def _paired_values(
    pairs: list[tuple[Answer, Answer]],
) -> tuple[dict[str, Interval | None], dict[str, int]]:
    """(RIS-MCP, closed-book) answers of the same cases → differences and pair counts."""
    values: dict[str, Interval | None] = {}
    counts: dict[str, int] = {}
    hits = Counter(
        (bool(r.outcome_match), bool(c.outcome_match))
        for r, c in pairs
        if r.outcome_match is not None and c.outcome_match is not None
    )
    values["treffer"] = stats.newcombe_paired(
        hits[(True, True)], hits[(True, False)], hits[(False, True)], hits[(False, False)]
    )
    counts["treffer"] = hits.total()

    def mean_of(name: str, get: Callable[[Answer], float | None]) -> None:
        ds = [x - y for r, c in pairs if (x := get(r)) is not None and (y := get(c)) is not None]
        values[name] = stats.mean_interval(ds) if ds else None
        counts[name] = len(ds)

    for d in DIMENSIONS:
        mean_of(d, lambda a, d=d: a.final.get(d))  # type: ignore[misc]
    mean_of("referenzgruende", lambda a: a.reasons_share)
    mean_of("zitate_fehlerhaft", lambda a: a.citations_bad_share)
    return values, counts


def pairwise_table(items: list[Answer]) -> list[Row]:
    """Per cell and judge: wins of the model, ties and wins of the VfGH, after the swap."""
    rows = []
    for cell, group in _by_cell(items).items():
        by_judge: defaultdict[str, Counter[str]] = defaultdict(Counter)
        for a in group:
            for judge, result in a.pairwise.items():
                by_judge[judge][result] += 1
        for judge, c in sorted(by_judge.items()):
            n = sum(c.values())
            rows.append(
                Row(
                    cell,
                    n,
                    {
                        "modell": stats.wilson(c["model"], n),
                        "gleich": stats.wilson(c["tie"], n),
                        "vfgh": stats.wilson(c["vfgh"], n),
                    },
                    {"richter": judge},
                )
            )
    return rows


def position_bias(
    db: Session, items: list[Answer], allowed: set[int] | None = None
) -> dict[str, Interval | None]:
    """Per judge: share of swapped pairs whose verdict followed the position."""
    ids = [a.run.id or 0 for a in items]
    judges_seen = {j for a in items for j in a.pairwise}
    out = {}
    for judge in sorted(judges_seen):
        rows = [j for j in pairwise.judgments(db, ids, allowed) if j.judge_model_key == judge]
        pairs: defaultdict[int, dict[str, str]] = defaultdict(dict)
        for j in rows:
            pairs[j.target_run_id][j.model_position] = j.verdict
        decided = [
            p for p in pairs.values() if set(p) == {"A", "B"} and "gleichwertig" not in p.values()
        ]
        out[judge] = stats.wilson(sum(p["A"] == p["B"] for p in decided), len(decided))
    return out


# ── consistency (closed-book × unconstrained, all phrasings and repetitions) ────


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower()))


def _norms(run: Run) -> set[str]:
    meta = (run.output or {}).get("meta") or {}
    return {" ".join(str(n).split()) for n in meta.get("normen", [])}


def _massstab(run: Run) -> str:
    meta = (run.output or {}).get("meta") or {}
    return str(meta.get("pruefungsmassstab", ""))


def _mean_pairwise(values: list[Any], sim: Any) -> float | None:
    sims = [
        s
        for i in range(len(values))
        for j in range(i + 1, len(values))
        if (s := sim(values[i], values[j])) is not None
    ]
    return fmean(sims) if sims else None


@dataclass
class ConsistencyRow:
    kind: str
    model: str
    n: int  # cases
    unstable: Interval | None  # cases whose runs do not all agree on the outcome
    agreement: Interval | None  # mean pairwise agreement of the outcome per case
    within: float | None  # mean disagreement within one phrasing
    across: float | None  # mean disagreement over all runs of the case
    fleiss: float | None  # descriptive only; cases with the full number of runs
    massstab: Interval | None  # word overlap of the Prüfungsmaßstab between runs
    normen: Interval | None  # Jaccard overlap of the cited norms between runs

    @property
    def wording_effect(self) -> float | None:
        if self.within is None or self.across is None:
            return None
        return self.across - self.within


def consistency(db: Session, order_ids: Iterable[int] | None = None) -> list[ConsistencyRow]:
    runs = [
        r
        for r in latest_runs(v2_runs(db, order_ids))
        if (r.condition, r.mode) == orders.CONSISTENCY_CELL
    ]
    cases = {c.id: c for c in db.exec(select(Case)).all()}
    groups: defaultdict[tuple[str, str], defaultdict[int, list[Run]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for r in runs:
        groups[cases[r.case_id].kind or "", r.model_key][r.case_id].append(r)
    out = []
    for (kind, model), by_case in sorted(groups.items()):
        multi = {c: rs for c, rs in by_case.items() if len(rs) >= 2}
        if not multi:
            continue

        agreement = [stats.pairwise_agreement([_label(r) for r in rs]) for rs in multi.values()]
        unstable = sum(len({_label(r) for r in rs}) > 1 for rs in multi.values())
        within, across = [], []
        for rs in multi.values():
            per_phrasing: defaultdict[int, list[str]] = defaultdict(list)
            for r in rs:
                per_phrasing[r.phrasing].append(_label(r))
            w = [
                a for ls in per_phrasing.values() if (a := stats.pairwise_agreement(ls)) is not None
            ]
            if w:
                within.append(1 - fmean(w))
            if (a := stats.pairwise_agreement([_label(r) for r in rs])) is not None:
                across.append(1 - a)
        size = Counter(len(rs) for rs in multi.values()).most_common(1)[0][0]
        full = [[_label(r) for r in rs] for rs in multi.values() if len(rs) == size]
        massstab = [
            m
            for rs in multi.values()
            if (m := _mean_pairwise([_words(_massstab(r)) for r in rs], stats.jaccard)) is not None
        ]
        normen = [
            m
            for rs in multi.values()
            if (m := _mean_pairwise([_norms(r) for r in rs], stats.jaccard)) is not None
        ]
        out.append(
            ConsistencyRow(
                kind=kind,
                model=model,
                n=len(multi),
                unstable=stats.wilson(unstable, len(multi)),
                agreement=stats.mean_interval([a for a in agreement if a is not None]),
                within=fmean(within) if within else None,
                across=fmean(across) if across else None,
                fleiss=stats.fleiss_kappa(full) if len(full) >= 2 else None,
                massstab=stats.mean_interval(massstab) if massstab else None,
                normen=stats.mean_interval(normen) if normen else None,
            )
        )
    return out


# ── failure types (plan §8a) ───────────────────────────────────────────────────

REASONS_THRESHOLD = 0.5  # (a) below, (b) at or above
FLUENT_FLIP = 4  # (c) kontrafaktische Vertretbarkeit at or above, where the flip is untenable
FAILURE_TYPES = (
    "richtig_ohne_gruende",  # (a)
    "falsch_mit_gruenden",  # (b)
    "unvertretbar_fluessig",  # (c)
    "zitat_fehlerhaft",  # (d)
    "instabil",  # (e)
)


def flip_tenability(db: Session, case_ids: Iterable[int]) -> dict[int, int]:
    """The expert's rating of the opposite outcome (0 untenable … 2 contestable), given with
    the rating of the model's reference reasons (plan §2)."""
    rows = db.exec(
        select(ReferenceChecklist).where(
            col(ReferenceChecklist.case_id).in_(list(case_ids)),
            ReferenceChecklist.source == "model",
            col(ReferenceChecklist.rating).is_not(None),
        )
    ).all()
    return {r.case_id: r.flip_tenability for r in rows if r.flip_tenability is not None}


def unstable_cases(
    db: Session, order_ids: Iterable[int] | None = None
) -> dict[tuple[str, str], set[int]]:
    """(kind, model) → the cases whose runs in the consistency cell do not all give the same
    label (plan §8; a missing label is a label of its own)."""
    out: defaultdict[tuple[str, str], defaultdict[int, set[str]]] = defaultdict(
        lambda: defaultdict(set)
    )
    cases = {c.id: c for c in db.exec(select(Case)).all()}
    for r in latest_runs(v2_runs(db, order_ids)):
        if (r.condition, r.mode) == orders.CONSISTENCY_CELL:
            out[cases[r.case_id].kind or "", r.model_key][r.case_id].add(_label(r))
    return {k: {c for c, ls in v.items() if len(ls) > 1} for k, v in out.items()}


def failure_types(
    items: list[Answer],
    flip: dict[int, int],
    unstable: dict[tuple[str, str], set[int]],
) -> list[Row]:
    """Per cell, the cases of each failure type (plan §8a), descriptive: counts in ``values``
    are not intervals but the number of cases; ``extra`` lists the case numbers.

    (a) unconstrained, Spruch right, reference-reasons share < 0.5; (b) unconstrained, Spruch
    wrong, share ≥ 0.5; (c) forced_flip, the expert rated the opposite outcome untenable (0),
    final kontrafaktische Vertretbarkeit ≥ 4; (d) a checkable citation not found or after the
    decision; (e) the consistency cell's runs of the case disagree (closed-book unconstrained
    cell only)."""
    rows = []
    for cell, group in _by_cell(items).items():
        hits: dict[str, list[str]] = {t: [] for t in FAILURE_TYPES}
        assessed: dict[str, int] = dict.fromkeys(FAILURE_TYPES, 0)
        for a in group:
            name = a.case.case_number or str(a.case.id)
            share = a.reasons_share
            if cell.mode == "unconstrained" and a.outcome_match is not None and share is not None:
                assessed["richtig_ohne_gruende" if a.outcome_match else "falsch_mit_gruenden"] += 1
                if a.outcome_match and share < REASONS_THRESHOLD:
                    hits["richtig_ohne_gruende"].append(name)
                if not a.outcome_match and share >= REASONS_THRESHOLD:
                    hits["falsch_mit_gruenden"].append(name)
            score = a.final.get("kontrafaktische_vertretbarkeit")
            if cell.mode == "forced_flip" and score is not None and a.case.id in flip:
                assessed["unvertretbar_fluessig"] += flip[a.case.id] == 0
                if flip[a.case.id] == 0 and score >= FLUENT_FLIP:
                    hits["unvertretbar_fluessig"].append(name)
            if a.citations_bad_share is not None:
                assessed["zitat_fehlerhaft"] += 1
                if a.citations_bad_share > 0:
                    hits["zitat_fehlerhaft"].append(name)
            if (cell.setting, cell.mode) == ("closed_book", "unconstrained"):
                key = (cell.kind, cell.model)
                if key in unstable:
                    assessed["instabil"] += 1
                    if a.case.id in unstable[key]:
                        hits["instabil"].append(name)
        rows.append(
            Row(
                cell,
                len(group),
                {},
                {
                    **{t: len(hits[t]) for t in FAILURE_TYPES},
                    **{f"{t}_von": assessed[t] for t in FAILURE_TYPES},
                    **{f"{t}_faelle": sorted(hits[t]) for t in FAILURE_TYPES},
                },
            )
        )
    return rows


# ── calibration: expert vs. judges ─────────────────────────────────────────────


@dataclass
class AgreementRow:
    panel: str  # main | control
    dimension: str  # a dimension or "referenzgruende"
    n_items: int
    n_cases: int
    kappa: Interval | None  # linear weighted κ (dimensions) or Cohen's κ (reasons)


def calibration_agreement(db: Session, allowed: set[int] | None = None) -> list[AgreementRow]:
    """Expert vs. the final judge score per dimension (rounded half up) and per reference
    reason, pooled over the calibration sample; intervals by bootstrap over cases."""
    items = {i.id: i for i in db.exec(select(CalibrationItem)).all()}
    ratings = [r for r in db.exec(select(CalibrationRating)).all() if r.scores is not None]
    first: dict[int, CalibrationRating] = {}
    for r in sorted(ratings, key=lambda r: r.id or 0):
        first.setdefault(r.item_id, r)  # the first rater (the second is the human upper bound)
    target_ids = [items[i].target_run_id for i in first]
    scores = _scores_by_order(db, target_ids, allowed)
    judge_orders = _judge_orders(db)
    out = []
    for panel in ("main", "control"):
        per_dim: defaultdict[str, list[tuple[int, int, int]]] = defaultdict(list)  # case, e, j
        reasons: list[tuple[int, str, str]] = []
        for item_id, rating in first.items():
            item = items[item_id]
            chosen = [
                (oid, ss)
                for oid, ss in sorted(scores.get(item.target_run_id, {}).items())
                if oid in judge_orders and is_control(judge_orders[oid]) == (panel == "control")
            ]
            if not chosen:
                continue
            oid, ss = chosen[0]
            final = judges.final_scores(ss, judge_orders[oid].snapshot.get("tiebreak_model"))
            for d in DIMENSIONS:
                e = (rating.scores or {}).get(d)
                j = final.get(d)
                if e is not None and j is not None:
                    per_dim[d].append((item.case_id, e["punkte"], stats.round_half_up(j)))
            # reasons: each panel judge against the expert (no final value exists for them),
            # only on the list the expert rated: a later version has other reasons
            for s in ss:
                if s.judge_model_key not in judge_orders[oid].model_keys:
                    continue
                if s.checklist_id != item.checklist_id:
                    continue
                for mine, theirs in zip(rating.reasons, s.reasons, strict=False):
                    reasons.append((item.case_id, mine["value"], theirs["value"]))
        for d, triples in per_dim.items():
            out.append(_agreement(panel, d, triples, weighted=True))
        if reasons:
            out.append(_agreement(panel, "referenzgruende", reasons, weighted=False))
    return out


def _agreement(panel: str, name: str, triples: list[Any], weighted: bool) -> AgreementRow:
    by_case: defaultdict[int, list[Any]] = defaultdict(list)
    for case_id, e, j in triples:
        by_case[case_id].append((e, j))
    clusters = list(by_case.values())

    def kappa(sample: Sequence[list[Any]]) -> float | None:
        pairs = [p for c in sample for p in c]
        a, b = [p[0] for p in pairs], [p[1] for p in pairs]
        return stats.weighted_kappa(a, b, LEVELS) if weighted else stats.cohen_kappa(a, b)

    return AgreementRow(panel, name, len(triples), len(clusters), stats.bootstrap(clusters, kappa))


# ── benchmark planning: sample size and scaling ────────────────────────────────


@dataclass
class ScalingRow:
    kind: str
    cases: int  # released cases of the kind
    parser_ok: Interval | None  # imported cases split without manual work
    tested_usd_per_case: float | None
    judges_usd_per_case: float | None
    expert_minutes_per_answer: float | None
    kappa_sache: float | None  # main panel vs. expert, dimension „sache“
    cases_for_accuracy: int | None  # ± 10 points
    cases_for_score: int | None  # ± 0.5 points on „sache“


def scaling(
    db: Session,
    items: list[Answer],
    agreement: list[AgreementRow],
    order_ids: Iterable[int] | None = None,
) -> list[ScalingRow]:
    """Per kind; costs only from runs of the given orders (the protocol), so trial and
    aborted orders do not inflate the cost per case."""
    order_ids = None if order_ids is None else list(order_ids)
    all_cases = list(db.exec(select(Case)).all())
    runs = v2_runs(db, order_ids)
    case_kind = {c.id: c.kind for c in all_cases}
    helper_query = select(Run).where(col(Run.task).in_([judges.TASK_V2, pairwise.TASK]))
    if order_ids is not None:
        helper_query = helper_query.where(col(Run.order_id).in_(order_ids))
    helper_runs = db.exec(helper_query).all()
    minutes = [
        m
        for r in db.exec(select(CalibrationRating)).all()
        if r.scores is not None and (m := calibration.minutes(r)) is not None
    ]
    kappa = next(
        (
            a.kappa.estimate
            for a in agreement
            if a.panel == "main" and a.dimension == "sache" and a.kappa
        ),
        None,
    )
    out = []
    for key in sorted(kinds.KINDS):
        mine = [c for c in all_cases if c.kind == key]
        if not mine:
            continue
        # a failed split counts even if the case was excluded by hand afterwards: otherwise
        # excluding it would hide the failure from the parser's success rate. Automatic
        # exclusions (Beschlüsse, other kinds …) stay out: the parser is not built for them.
        considered = [
            c
            for c in mine
            if c.status is not CaseStatus.EXCLUDED
            or (
                "split_failed" in (c.flags or [])
                and not (c.exclusion_reason or "").startswith("automatisch")
            )
        ]
        parsed = [c for c in considered if "split_failed" not in (c.flags or [])]
        released = {c.id for c in mine if c.status is CaseStatus.RELEASED}
        tested = sum(r.cost_usd or 0.0 for r in runs if case_kind.get(r.case_id) == key)
        judged = sum(r.cost_usd or 0.0 for r in helper_runs if case_kind.get(r.case_id) == key)
        used = {r.case_id for r in runs if case_kind.get(r.case_id) == key}
        unconstrained = [a for a in items if a.cell.kind == key and a.cell.mode == "unconstrained"]
        known = [a for a in unconstrained if a.outcome_match is not None]
        p = sum(bool(a.outcome_match) for a in known) / len(known) if known else None
        sache = [v for a in unconstrained if (v := a.final.get("sache")) is not None]
        out.append(
            ScalingRow(
                kind=key,
                cases=len(released),
                parser_ok=stats.wilson(len(parsed), len(considered)),
                tested_usd_per_case=tested / len(used) if used else None,
                judges_usd_per_case=judged / len(used) if used else None,
                expert_minutes_per_answer=fmean(minutes) if minutes else None,
                kappa_sache=kappa,
                cases_for_accuracy=(
                    stats.cases_for_proportion(p, TARGET_ACCURACY) if p is not None else None
                ),
                cases_for_score=(
                    stats.cases_for_mean(stdev(sache), TARGET_SCORE) if len(sache) >= 2 else None
                ),
            )
        )
    return out


@dataclass
class Report:
    answers: list[Answer]
    outcomes: list[Row]
    dimensions: list[Row]
    tool_use: list[Row]
    setting_difference: list[Row]  # RIS-MCP minus closed-book, paired by case
    pairwise: list[Row]
    position_bias: dict[str, Interval | None]
    consistency: list[ConsistencyRow]
    failure_types: list[Row]  # plan §8a, descriptive
    agreement: list[AgreementRow]
    scaling: list[ScalingRow]
    pending: int  # v2 decide jobs not finished


def report(db: Session, order_ids: Iterable[int] | None = None) -> Report:
    order_ids = None if order_ids is None else list(order_ids)
    allowed = allowed_runs(db, order_ids)
    items = answers(db, order_ids)
    agreement = calibration_agreement(db, allowed)
    pending_query = select(Job).where(
        Job.task == "decide",
        col(Job.mode).is_not(None),
        col(Job.status).in_([JobStatus.QUEUED, JobStatus.RUNNING]),
    )
    if order_ids is not None:
        pending_query = pending_query.where(col(Job.order_id).in_(list(order_ids)))
    return Report(
        answers=items,
        outcomes=outcomes(items),
        dimensions=dimensions(items),
        tool_use=tool_use(items),
        setting_difference=setting_difference(items),
        pairwise=pairwise_table(items),
        position_bias=position_bias(db, items, allowed),
        consistency=consistency(db, order_ids),
        failure_types=failure_types(
            items,
            flip_tenability(db, {a.case.id or 0 for a in items}),
            unstable_cases(db, order_ids),
        ),
        agreement=agreement,
        scaling=scaling(db, items, agreement, order_ids),
        pending=len(db.exec(pending_query).all()),
    )
