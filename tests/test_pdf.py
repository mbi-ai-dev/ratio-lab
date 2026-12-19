"""Sheets to print and fill in by hand: what is on them, in which order, and the PDF itself."""

from datetime import date

import pytest
import sqlalchemy as sa
from sqlmodel import Session

from bench import calibration, checklists, judges, protocol
from bench.models import Case, User, UserRole
from bench.providers import ResolvedModel
from bench.settings import Settings
from bench.web import pdf
from tests.test_checklists import _proposal
from tests.test_dashboard import as_role, client_for
from tests.test_judges import CHECKLIST, run_judges, scored, v2_answers, verdict2
from tests.test_judges import models as models
from tests.test_judges import settings as settings
from tests.test_runs import add_case
from tests.test_runs import engine as engine

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


def test_filename_is_ascii() -> None:
    assert pdf.filename("referenzgruende", "V 12/2024-15") == "referenzgruende-v-12-2024-15.pdf"
    assert pdf.filename("prompts") == "prompts.pdf"


def test_combined_sheets_come_in_parts() -> None:
    from bench.web.checklists import PART_SIZE, parts

    assert parts(0) == []
    assert parts(PART_SIZE) == [(1, 1, PART_SIZE)]
    assert parts(2 * PART_SIZE + 3) == [
        (1, 1, PART_SIZE),
        (2, PART_SIZE + 1, 2 * PART_SIZE),
        (3, 2 * PART_SIZE + 1, 2 * PART_SIZE + 3),
    ]


def test_reference_reason_sheets(engine: sa.Engine, settings: Settings) -> None:
    with Session(engine) as db:
        case = add_case(db, 1, date(2025, 12, 1))
        add_case(db, 2, date(2025, 12, 2))
        _proposal(db, case)
        db.commit()
        case_id = case.id
    with client_for(engine, settings) as client:
        as_role(client, engine, "jurist@example.org", UserRole.EXPERT)
        sheet = client.get(f"/checklists/{case_id}.pdf?html=1").text
        # the input and the steering question come before the considerations
        assert sheet.index("Antrag im Fall 1") < sheet.index("Wie stark weist der Input")
        assert sheet.index("Wie stark weist der Input") < sheet.index("geheim")
        assert sheet.index("geheim") < sheet.index("Grund A")
        assert "Protokoll noch nicht eingefroren" in sheet and 'data-case="VfGH 01.12.2025' in sheet

        second = client.get(f"/checklists/{case_id}/second.pdf?html=1").text
        assert "Antrag im Fall 1" in second and "geheim" in second
        assert "Grund A" not in second  # no list, neither proposed nor confirmed

        both = client.get("/checklists/all.pdf?html=1").text
        assert both.count('<section class="sheet">') == 2
        overview = client.get("/checklists").text
        assert 'href="/checklists/all.pdf?teil=1">1–2</a>' in overview
        assert 'href="/checklists/second.pdf?teil=1">1–2</a>' in overview
        assert client.get("/checklists/all.pdf?teil=2").status_code == 404
        assert client.get("/checklists/second.pdf?teil=0").status_code == 404
        r = client.get("/checklists/all.pdf?teil=1")
        assert 'filename="referenzgruende-teil-1.pdf"' in r.headers["content-disposition"]

        r = client.get(f"/checklists/{case_id}.pdf?html=0")  # only 1/true/yes give HTML
        assert r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
        assert 'filename="referenzgruende-v-1-2025.pdf"' in r.headers["content-disposition"]

        english = client.get(f"/checklists/{case_id}.pdf?html=1&lang=en").text
        assert "How strongly does the input point to the outcome?" in english
        assert "Protocol not frozen yet" in english

        # once steering is rated, the sheet shows it ticked
        with Session(engine) as db:
            stored = db.get(Case, case_id)
            assert stored is not None
            proposal = checklists.versions(db, case_id or 0)[0]
            checklists.rate_steering(db, stored, proposal, 2, None)
            db.commit()
        sheet = client.get(f"/checklists/{case_id}.pdf?html=1&lang=de").text
        assert sheet.count("box ticked") == 1


async def test_calibration_sheet_is_blind(
    engine: sa.Engine, settings: Settings, models: dict[str, ResolvedModel]
) -> None:
    order_id = await v2_answers(engine, settings, models, ["unconstrained"])
    with Session(engine) as db:
        judges.create(db, [order_id], [models["judge"]], None, subset="eine")
        db.commit()
    assert await run_judges(engine, settings, lambda _m: scored(3))
    with Session(engine) as db:
        expert = User(sub="x", email="drawer@example.org", name="Admin")
        db.add(expert)
        db.flush()
        (item,) = calibration.draw(db, 1, 0, expert.id, seed=1, subset="eine")
        db.commit()
        item_id = item.id
    with client_for(engine, settings) as client:
        as_role(client, engine, "jurist@example.org", UserRole.EXPERT)
        sheet = client.get(f"/calibration/{item_id}.pdf?html=1").text
        assert "Antwort" in sheet and "Dimensionen" in sheet and str(CHECKLIST[0]["text"]) in sheet
        for rm in models.values():
            assert rm.key not in sheet and rm.config.model not in sheet
        assert client.get("/calibration/open.pdf?html=1").text.count('class="sheet"') == 1
        r = client.get(f"/calibration/{item_id}.pdf")
        assert r.content.startswith(b"%PDF")
        assert f'filename="kalibrierung-{item_id}.pdf"' in r.headers["content-disposition"]


def test_prompts_pdf(engine: sa.Engine, settings: Settings) -> None:
    with client_for(engine, settings) as client:
        as_role(client, engine, "jurist@example.org", UserRole.EXPERT)
        assert 'href="/prompts/all.pdf"' in client.get("/prompts").text
        sheet = client.get("/prompts/all.pdf?html=1").text
        assert "decide2.vfgh_art139.closed_book.unconstrained" in sheet and "{input}" in sheet
        assert client.get("/prompts/all.pdf").content.startswith(b"%PDF")


async def test_case_file_and_decisions_sheet(
    engine: sa.Engine, settings: Settings, models: dict[str, ResolvedModel]
) -> None:
    """The case file: the expert's decisions with the fingerprint, every answer at a glance,
    then per answer the judges' points, their flaws where they differ by the tie-break
    margin, and an excerpt. The decisions sheet: the same fingerprint, two signatures."""
    import json

    order_id = await v2_answers(engine, settings, models, ["unconstrained"])
    with Session(engine) as db:
        judges.create(
            db,
            [order_id],
            [models["judge"], models["judge-b"]],
            None,
            subset="eine",
            tiebreak=models["judge-tb"],
        )
        db.commit()
    points = {"claude-opus-4-8": 2, "vendor/judge-b": 5, "vendor/judge-tb": 4}

    def verdict(model: str) -> str:
        flaw = f"Mangel laut {model}"
        return json.dumps(
            verdict2(False) | {"sache": {"punkte": points[model], "begruendung": flaw}}
        )

    await run_judges(engine, settings, verdict)
    with Session(engine) as db:
        case = db.get(Case, 1)
        assert case is not None
        fingerprint = protocol.fingerprint(protocol.case_entries(db, [1])[1])
    with client_for(engine, settings) as client:
        as_role(client, engine, "admin@example.org", UserRole.ADMIN)
        assert 'href="/cases/1/fallakte.pdf"' in client.get("/cases/1").text
        sheet = client.get("/cases/1/fallakte.pdf?html=1").text
        order = [
            "Entscheidungen der Juristin",
            fingerprint,
            str(CHECKLIST[0]["text"]),
            "Antworten im Überblick",
            "Antwort 1:",
            "Stichentscheid",
            "Mangel laut vendor/judge-tb",
            "Auszug aus der Antwort",
        ]
        assert [sheet.index(x) for x in order] == sorted(sheet.index(x) for x in order)
        assert "Protokoll noch nicht eingefroren" in sheet
        r = client.get("/cases/1/fallakte.pdf")
        assert r.content.startswith(b"%PDF")
        assert 'filename="fallakte-v-1-2025.pdf"' in r.headers["content-disposition"]

        as_role(client, engine, "jurist@example.org", UserRole.EXPERT)
        assert client.get("/cases/1/fallakte.pdf?html=1").status_code == 403  # names models
        decisions = client.get("/study/entscheidungen.pdf?html=1").text
        assert fingerprint in decisions and "Juristin: Name" in decisions
        assert "Studienleitung: Name" in decisions and str(CHECKLIST[0]["text"]) in decisions
        assert 'href="/study/entscheidungen.pdf"' in client.get("/checklists").text
        assert client.get("/study/entscheidungen.pdf").content.startswith(b"%PDF")


def test_excerpts_end_at_a_paragraph_or_sentence() -> None:
    from bench.casefile import excerpt

    assert excerpt("kurz") == ("kurz", False)
    text = "Erster Satz. " * 50 + "\n\n" + "Zweiter Absatz. " * 100
    short, cut = excerpt(text, 800)
    assert cut and short.endswith(".") and len(short) <= 800
