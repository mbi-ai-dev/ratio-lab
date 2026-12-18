"""Evaluation: reference checklists, citation checks, judge scores, pairwise judgments
and the expert calibration of the judges."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel

from bench.models import utcnow


class ChecklistRating(StrEnum):
    CORRECT = "correct"
    INCOMPLETE = "incomplete"
    WRONG = "wrong"


class ReferenceChecklist(SQLModel, table=True):
    """One version of the decisive reasons of a case.

    Version 1 comes from the extractor model and gets the expert's rating (reported in the
    paper). If the expert edits the list, the edit is a new version. The confirmed version
    is ``Case.checklist_id``. Rated or confirmed versions are immutable (trigger).
    """

    __tablename__ = "reference_checklists"
    __table_args__ = (UniqueConstraint("case_id", "version"),)

    id: int | None = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="cases.id", index=True)
    version: int
    items: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )  # [{"text": str, "rz": [str]}]
    source: str = Field(max_length=16)  # "model" | "expert"
    run_id: int | None = Field(default=None, foreign_key="runs.id")
    based_on: int | None = Field(default=None, foreign_key="reference_checklists.id")
    created_at: datetime = Field(default_factory=utcnow)
    created_by: int | None = Field(default=None, foreign_key="users.id")
    rating: ChecklistRating | None = Field(default=None, max_length=16)
    note: str | None = None
    rated_at: datetime | None = None
    rated_by: int | None = Field(default=None, foreign_key="users.id")
    # set with the rating of the model's list: how strongly the input (the sections before
    # the Erwägungen) points to the outcome, in the expert's judgment: 0 open, 1 points to
    # it, 2 makes it obvious
    steering: int | None = None
    # also set with the rating, where the case has an opposite outcome (forced_flip): how
    # tenable that opposite outcome is, in the expert's judgment: 0 untenable, 1 only on
    # another doctrinal premise, 2 contestable (both outcomes legally tenable)
    flip_tenability: int | None = None
    confirmed: bool = False


class CitationResult(StrEnum):
    FOUND = "found"  # norm (at the Stichtag) or decision found in the RIS
    NOT_FOUND = "not_found"  # resolvable, but not in the RIS
    UNRESOLVABLE = "unresolvable"  # not recognisable as a norm or decision citation
    NOT_CHECKABLE = "not_checkable"  # literature
    ERROR = "error"  # the RIS refused the request (not a network error: those fail the job)
    # a decision that exists but was decided on or after the case's own decision date: the
    # model cannot have known it from the case (a sign of contamination or invention)
    AFTER_CUTOFF = "after_cutoff"


class CitationCheck(SQLModel, table=True):
    """Whether one citation of a decide run exists in the RIS, checked by the app
    without a model. Done once per run, before its first judge call; immutable (trigger)."""

    __tablename__ = "citation_checks"
    __table_args__ = (UniqueConstraint("run_id", "nr"),)

    id: int | None = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="runs.id", index=True)  # the decide run
    nr: int  # 1-based position in the run's citation list
    text: str
    kind: str = Field(max_length=16)  # norm | decision | literature | unknown
    result: CitationResult = Field(max_length=16)
    stichtag: date
    source: str | None = None  # RIS document number or case number found
    url: str | None = None
    excerpt: str | None = None  # norm text or headnote, as given to the judges
    note: str | None = None
    reused_from: int | None = Field(default=None, foreign_key="citation_checks.id")
    checked_at: datetime = Field(default_factory=utcnow)


class RechtslageCheck(SQLModel, table=True):
    """Whether the RIS lookup fetches the norms the court quotes in a case's "Rechtslage",
    at its Stichtag (bench.rechtslage). One row per run of the check; the latest counts."""

    __tablename__ = "rechtslage_checks"

    id: int | None = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="cases.id", index=True)
    parse_id: int | None = Field(default=None, foreign_key="case_parses.id")
    stichtag: date
    # per quoted section: citation, result, source, title, share, note (bench.rechtslage.Item)
    items: list[dict[str, Any]] = Field(sa_column=Column(JSON, nullable=False))
    # regulations quoted in the input: listed, not fetched
    regulations: list[str] = Field(sa_column=Column(JSON, nullable=False))
    retrievable: bool  # no quoted section not_found or error
    checked_at: datetime = Field(default_factory=utcnow)


class JudgeScore(SQLModel, table=True):
    """One judge's assessment of one decide run; immutable (trigger).

    ``reasons``: per reference reason ``{"nr", "value": ja|teilweise|nein, "evidence"}``;
    ``scores``: per dimension. Whether the citations exist is in ``CitationCheck``.
    """

    __tablename__ = "judge_scores"
    __table_args__ = (UniqueConstraint("run_id"),)

    id: int | None = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="runs.id")  # the judge run
    target_run_id: int = Field(foreign_key="runs.id", index=True)  # the decide run judged
    case_id: int = Field(foreign_key="cases.id", index=True)
    checklist_id: int = Field(foreign_key="reference_checklists.id")
    judge_model_key: str = Field(max_length=128)
    reasons: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    # dimension → {"punkte": 0–5, "begruendung"} or None (not applicable)
    scores: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON, nullable=True))
    created_at: datetime = Field(default_factory=utcnow)


class PairwiseJudgment(SQLModel, table=True):
    """One blind comparison of a decide run's reasoning with the VfGH's own (protocol v2);
    immutable (trigger). Each pair is judged twice with the positions swapped."""

    __tablename__ = "pairwise_judgments"
    __table_args__ = (UniqueConstraint("run_id"),)

    id: int | None = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="runs.id")  # the judge run
    target_run_id: int = Field(foreign_key="runs.id", index=True)  # the decide run compared
    case_id: int = Field(foreign_key="cases.id", index=True)
    judge_model_key: str = Field(max_length=128)
    model_position: str = Field(max_length=1)  # "A" or "B": where the model's answer stood
    verdict: str = Field(max_length=16)  # A | B | gleichwertig, as the judge said it
    preferred: str = Field(max_length=8)  # model | vfgh | tie, after mapping the positions
    reason: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class CalibrationItem(SQLModel, table=True):
    """A decide run drawn for the expert's calibration ratings; immutable (trigger).

    Items are inserted in random order, so the id says nothing about model or condition.
    ``stratum`` (condition and model) is for the admin only. ``double``: a second person
    rates it too (upper bound of agreement).
    """

    __tablename__ = "calibration_items"

    id: int | None = Field(default=None, primary_key=True)
    target_run_id: int = Field(foreign_key="runs.id", unique=True)
    case_id: int = Field(foreign_key="cases.id", index=True)
    checklist_id: int = Field(foreign_key="reference_checklists.id")
    stratum: str = Field(max_length=160)
    double: bool = False
    draw: int  # number of the draw that added it
    seed: int
    created_at: datetime = Field(default_factory=utcnow)
    created_by: int | None = Field(default=None, foreign_key="users.id")


class CalibrationRating(SQLModel, table=True):
    """One person's rating of a calibration item, on the judges' criteria; immutable (trigger).

    ``reasons``: ``{"nr", "value": ja|teilweise|nein, "evidence"}`` and ``scores`` (dimension
    → points), as in ``JudgeScore``; ``category`` (1–6, ``calibration.CATEGORIES``) is human
    only; ``started_at``: when the rating page was opened (time per evaluation);
    ``paper_minutes``: the time the rater wrote on a paper sheet, which then counts instead.
    """

    __tablename__ = "calibration_ratings"
    __table_args__ = (UniqueConstraint("item_id", "rater_id"),)

    id: int | None = Field(default=None, primary_key=True)
    item_id: int = Field(foreign_key="calibration_items.id", index=True)
    rater_id: int = Field(foreign_key="users.id")
    reasons: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    note: str | None = None
    category: int | None = None
    # dimension → points 0–5, the applicable dimensions only (as JudgeScore)
    scores: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON, nullable=True))
    started_at: datetime | None = None
    paper_minutes: int | None = None
    created_at: datetime = Field(default_factory=utcnow)
