"""Reference checklist pages: overview, extraction order (admin), review (legal expert)."""

from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlmodel import Session, col, select

from bench import checklists, orders
from bench.auth import AdminDep, DbDep, StaffDep
from bench.models import Case, CaseParse, CaseStatus, ChecklistRating, ReferenceChecklist
from bench.providers import Role
from bench.web import pdf
from bench.web.cases import OUTCOME_LABELS
from bench.web.pages import render, resolved_models

router = APIRouter(prefix="/checklists")
TASK = "extract_reasons"


def _case(db: Session, case_id: int) -> Case:
    case = db.get(Case, case_id)
    if case is None or case.status != CaseStatus.RELEASED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unbekannter oder nicht freigegebener Fall")
    return case


@router.get("", response_class=HTMLResponse)
def overview(request: Request, user: StaffDep, db: DbDep) -> HTMLResponse:
    cases = db.exec(
        select(Case)
        .where(Case.status == CaseStatus.RELEASED)
        .order_by(col(Case.decision_date).desc())
    ).all()
    latest: dict[int, ReferenceChecklist] = {}
    ratings: dict[int, str] = {}  # rating of the model's list
    for c in db.exec(select(ReferenceChecklist).order_by(col(ReferenceChecklist.version))).all():
        latest[c.case_id] = c
        if c.source == "model" and c.rating:
            ratings[c.case_id] = c.rating.value
    states = {c.id: checklists.status(c, latest.get(c.id or 0)) for c in cases}
    extractors = [
        rm for rm in resolved_models(request).values() if Role.EXTRACTOR in rm.config.roles
    ]
    return render(
        request,
        "checklists.html",
        user=user,
        cases=cases,
        states=states,
        ratings=ratings,
        missing=len(checklists.cases_without(db)),
        extractors=extractors,
        status_labels=checklists.STATUS_LABELS,
        rating_labels=checklists.RATING_LABELS,
        parts=parts(len(cases)),
        part_size=PART_SIZE,
    )


@router.post("/extract")
def extract(
    request: Request, user: AdminDep, db: DbDep, model_key: Annotated[str, Form()]
) -> Response:
    """An order: the extractor model reads every released case that has no list yet."""
    rm = resolved_models(request).get(model_key)
    if rm is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unbekanntes Modell")
    try:
        order = orders.create_helper(db, TASK, checklists.cases_without(db), rm, user.id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    db.commit()
    return RedirectResponse(f"/orders/{order.id}", status.HTTP_303_SEE_OTHER)


def _released(db: Session) -> list[Case]:
    return list(
        db.exec(
            select(Case)
            .where(Case.status == CaseStatus.RELEASED)
            .order_by(col(Case.decision_date), col(Case.case_number))
        ).all()
    )


def _sheet(db: Session, case: Case) -> dict[str, object]:
    """One case on paper: the input and the steering question first, then the
    considerations with the proposed list (or, once rated, the confirmed one)."""
    all_versions = checklists.versions(db, case.id or 0)
    return {
        "case": case,
        "parse": db.get(CaseParse, case.released_parse_id),
        "proposal": next((v for v in all_versions if v.source == "model"), None),
        "current": db.get(ReferenceChecklist, case.checklist_id) if case.checklist_id else None,
        "opposite": orders.flipped(case),
    }


def _pdf(request: Request, db: Session, template: str, cases: list[Case], name: str) -> Response:
    return pdf.respond(
        request,
        db,
        template,
        name,
        sheets=[_sheet(db, c) for c in cases],
        steering_labels=checklists.STEERING_LABELS,
        flip_labels=checklists.FLIP_LABELS,
        rating_labels=checklists.RATING_LABELS,
        outcome_labels=OUTCOME_LABELS,
    )


# cases per combined PDF: one request renders a bounded amount (15–30 pages a decision)
# and finishes well within a proxy timeout; several smaller files also print more easily
PART_SIZE = 25


def parts(n: int) -> list[tuple[int, int, int]]:
    """(part, first, last) with 1-based case positions, in the order of ``_released``."""
    return [(i // PART_SIZE + 1, i + 1, min(i + PART_SIZE, n)) for i in range(0, n, PART_SIZE)]


def _part(db: Session, teil: int) -> list[Case]:
    cases = _released(db)
    chunk = cases[(teil - 1) * PART_SIZE : teil * PART_SIZE] if teil >= 1 else []
    if not chunk:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Diesen Teil gibt es nicht")
    return chunk


@router.get("/all.pdf")
def all_sheets(request: Request, user: StaffDep, db: DbDep, teil: int = 1) -> Response:
    name = pdf.filename("referenzgruende", f"teil {teil}")
    return _pdf(request, db, "pdf/checklist.html", _part(db, teil), name)


@router.get("/second.pdf")
def all_second_sheets(request: Request, user: StaffDep, db: DbDep, teil: int = 1) -> Response:
    name = pdf.filename("zweitannotation", f"teil {teil}")
    return _pdf(request, db, "pdf/second.html", _part(db, teil), name)


@router.get("/{case_id}.pdf")
def sheet(request: Request, case_id: int, user: StaffDep, db: DbDep) -> Response:
    case = _case(db, case_id)
    name = pdf.filename("referenzgruende", case.case_number)
    return _pdf(request, db, "pdf/checklist.html", [case], name)


@router.get("/{case_id}/second.pdf")
def second_sheet(request: Request, case_id: int, user: StaffDep, db: DbDep) -> Response:
    case = _case(db, case_id)
    name = pdf.filename("zweitannotation", case.case_number)
    return _pdf(request, db, "pdf/second.html", [case], name)


@router.get("/{case_id}", response_class=HTMLResponse)
def review_page(
    request: Request, case_id: int, user: StaffDep, db: DbDep, problem: str = ""
) -> HTMLResponse:
    case = _case(db, case_id)
    parse = db.get(CaseParse, case.released_parse_id)
    all_versions = checklists.versions(db, case_id)
    model_list = next((v for v in all_versions if v.source == "model"), None)
    current = db.get(ReferenceChecklist, case.checklist_id) if case.checklist_id else None
    # step one: steering from the input alone; the considerations are not in the page yet
    input_only = current is None and (
        model_list is None or (model_list.rating is None and model_list.steering is None)
    )
    return render(
        request,
        "checklist.html",
        input_only=input_only,
        user=user,
        case=case,
        parse=parse,
        versions=all_versions,
        proposal=model_list,
        current=current,
        problem=problem,
        as_text=checklists.as_text,
        status=checklists.status(case, all_versions[0] if all_versions else None),
        status_labels=checklists.STATUS_LABELS,
        rating_labels=checklists.RATING_LABELS,
        steering_labels=checklists.STEERING_LABELS,
        flip_labels=checklists.FLIP_LABELS,
        opposite=orders.flipped(case),
        outcome_labels=OUTCOME_LABELS,
    )


def _back(case_id: int, problem: str = "") -> Response:
    url = f"/checklists/{case_id}"
    if problem:
        from urllib.parse import quote

        url += f"?problem={quote(problem)}"
    return RedirectResponse(url, status.HTTP_303_SEE_OTHER)


@router.post("/{case_id}/review")
def review(
    case_id: int,
    user: StaffDep,
    db: DbDep,
    checklist_id: Annotated[int, Form()],
    rating: Annotated[ChecklistRating, Form()],
    text: Annotated[str, Form()] = "",
    note: Annotated[str, Form()] = "",
    flip_tenability: Annotated[int | None, Form()] = None,
) -> Response:
    case = _case(db, case_id)
    checklist = db.get(ReferenceChecklist, checklist_id)
    if checklist is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    try:
        checklists.review(
            db,
            case,
            checklist,
            rating,
            text,
            note,
            user.id,
            flip_tenability=flip_tenability,
        )
    except ValueError as exc:
        db.rollback()
        return _back(case_id, str(exc))
    db.commit()
    return _back(case_id)


@router.post("/{case_id}/steering")
def steering(
    case_id: int,
    user: StaffDep,
    db: DbDep,
    checklist_id: Annotated[int, Form()],
    steering: Annotated[int | None, Form()] = None,
) -> Response:
    """Step one of the review, before the considerations are shown."""
    case = _case(db, case_id)
    checklist = db.get(ReferenceChecklist, checklist_id)
    if checklist is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    try:
        checklists.rate_steering(db, case, checklist, steering, user.id)
    except ValueError as exc:
        db.rollback()
        return _back(case_id, str(exc))
    db.commit()
    return _back(case_id)


@router.post("/{case_id}/revise")
def revise(case_id: int, user: StaffDep, db: DbDep, text: Annotated[str, Form()] = "") -> Response:
    case = _case(db, case_id)
    try:
        checklists.revise(db, case, text, user.id)
    except ValueError as exc:
        db.rollback()
        return _back(case_id, str(exc))
    db.commit()
    return _back(case_id)
