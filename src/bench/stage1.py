"""Stage 1 of protocol v2: what is checked without a model, per decide run.

- format: the answer has the three sections and a valid ``<verdict_meta>`` block
  (``llm.verdict``; problems are stored with the run's output);
- outcome: unconstrained runs against the confirmed outcome (Spruch accuracy); forced runs
  against the outcome they were told to argue (whether the model kept to it);
- citations: every norm and decision of ``verdict_meta`` checked in the RIS
  (``citations.check_run``, with nothing dated on or after the decision counting).

Derived on demand from immutable records (run, case outcome, citation checks), so there is
no table of its own: a later fix of this module applies to every run alike.
"""

from collections import Counter
from dataclasses import dataclass, field

from sqlmodel import Session

from bench import citations, orders
from bench.models import Case, CitationResult, JobStatus, Run


@dataclass
class Stage1:
    run_id: int
    evaluable: bool  # a valid verdict_meta (otherwise the run is not_evaluable)
    format_problems: list[str]
    mode: str | None
    expected_outcome: str | None  # confirmed (unconstrained, forced_true) or flipped
    outcome: str | None  # from verdict_meta
    outcome_match: bool | None  # None: nothing to compare
    citations: dict[str, int] = field(default_factory=dict)  # result → count
    checked: bool = False  # every citation has a check

    @property
    def not_found_share(self) -> float | None:
        """Share of checkable citations (found, not found, after the cutoff) that fail."""
        found = self.citations.get(CitationResult.FOUND.value, 0)
        bad = self.citations.get(CitationResult.NOT_FOUND.value, 0) + self.citations.get(
            CitationResult.AFTER_CUTOFF.value, 0
        )
        return bad / (found + bad) if found + bad else None


def expected(case: Case, mode: str | None) -> str | None:
    if mode == "forced_flip":
        return orders.flipped(case)
    return orders.confirmed_outcome(case)


def of_run(db: Session, run: Run) -> Stage1:
    case = db.get(Case, run.case_id)
    assert case is not None
    output = run.output or {}
    want = expected(case, run.mode)
    evaluable = run.status is JobStatus.DONE
    checks = citations.checks_for(db, run.id or 0)
    n = len(citations.citations_of(run))
    return Stage1(
        run_id=run.id or 0,
        evaluable=evaluable,
        format_problems=list(output.get("format_problems", [])),
        mode=run.mode,
        expected_outcome=want,
        outcome=run.case_outcome,
        # not evaluable counts as wrong (analysis plan); nothing to compare without a target
        outcome_match=None if want is None else evaluable and run.case_outcome == want,
        citations=dict(Counter(c.result.value for c in checks.values())),
        checked=len(checks) == n,
    )
