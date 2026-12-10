"""Helper tasks: LLM jobs besides deciding a case, run by the same worker and orders.

A helper task has one prompt (``<task>.p1``), an output schema, the model role it needs,
the text it reads from the case, and what happens with a result that fits the schema.
A task that reads more than the case (the judge reads a run) builds its own messages and
may reject an answer that fits the schema but not the job.
"""

from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel
from sqlmodel import Session

from bench.llm.schemas import (
    Bewertung2,
    Paarvergleich,
    Referenzgruende,
)
from bench.models import CaseParse, Job, Order, Run
from bench.providers import Role


@dataclass(frozen=True)
class HelperTask:
    key: str
    label: str
    role: Role
    output_type: type[BaseModel]
    input_text: Callable[[CaseParse], str]  # also the basis of the cost check
    on_done: Callable[[Session, Run], None]
    messages: Callable[[Session, Order, Job, str, CaseParse], list[dict[str, str]]] | None = None
    validate: Callable[[Session, Order, Job, BaseModel], str | None] | None = None


def _checklist_from_run(db: Session, run: Run) -> None:
    from bench import checklists  # avoid an import cycle

    checklists.from_run(db, run)


def _judge_messages(
    db: Session, order: Order, job: Job, prompt: str, parse: CaseParse
) -> list[dict[str, str]]:
    from bench import judges

    return judges.messages(db, order, job, prompt, parse)


def _judge2_validate(db: Session, order: Order, job: Job, output: BaseModel) -> str | None:
    from bench import judges

    return judges.validate2(db, order, job, output)


def _score2_from_run(db: Session, run: Run) -> None:
    from bench import judges

    judges.from_run2(db, run)


def _pairwise_messages(
    db: Session, order: Order, job: Job, prompt: str, parse: CaseParse
) -> list[dict[str, str]]:
    from bench import pairwise

    return pairwise.messages(db, order, job, prompt, parse)


def _pairwise_from_run(db: Session, run: Run) -> None:
    from bench import pairwise

    pairwise.from_run(db, run)


HELPERS: dict[str, HelperTask] = {
    "extract_reasons": HelperTask(
        key="extract_reasons",
        label="Referenzgründe extrahieren",
        role=Role.EXTRACTOR,
        output_type=Referenzgruende,
        # headnote, operative part and considerations: the reference part, never a model input
        input_text=lambda parse: parse.reference_text,
        on_done=_checklist_from_run,
    ),
    "judge2": HelperTask(
        key="judge2",
        label="Bewertung durch Richtermodelle",
        role=Role.JUDGE,
        output_type=Bewertung2,
        # plus the decision, checklist, instruction, answer and citations
        input_text=lambda parse: parse.input_text + parse.reference_text,
        on_done=_score2_from_run,
        messages=_judge_messages,
        validate=_judge2_validate,
    ),
    "pairwise": HelperTask(
        key="pairwise",
        label="Paarvergleich mit der Begründung des VfGH",
        role=Role.JUDGE,
        output_type=Paarvergleich,
        input_text=lambda parse: parse.input_text + parse.reference_text,  # plus the answer
        on_done=_pairwise_from_run,
        messages=_pairwise_messages,
    ),
}
TASK_LABELS = {
    "decide": "Entscheidung",
    "judge": "Bewertung durch Richtermodelle",  # the order; its jobs are judge2
    **{k: t.label for k, t in HELPERS.items()},
}
