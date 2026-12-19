"""check-rechtslage: the norms quoted in "Rechtslage", fetched as hole_norm does."""

from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest
import sqlalchemy as sa
from sqlmodel import Session

from bench import rechtslage
from bench.rismcp.norms import NormText, RisClient, RisError
from tests.test_cases import _import, by_doc, engine  # noqa: F401  (fixture)

FIX = Path(__file__).parent / "fixtures" / "ris"


def citations(doc: str) -> tuple[list[str], int]:
    found, regulations = rechtslage.quotes(rechtslage.rechtslage((FIX / f"{doc}.xml").read_bytes()))
    return [q.citation for q in found], len(regulations)


@pytest.mark.parametrize(
    ("doc", "expected", "regulations"),
    [
        # full title, the sections as centred headings; the challenged regulation listed
        (
            "JFT_20260302_25V00251_00",
            [
                "§ 24 Straßenverkehrsordnung 1960",
                "§ 43 Straßenverkehrsordnung 1960",
                "§ 96 Straßenverkehrsordnung 1960",
            ],
            1,
        ),
        # the short title from the bracket „(Straßenverkehrsordnung 1960 – StVO. 1960)“
        ("JFT_20260616_25V00268_00", ["§ 20 StVO 1960", "§ 43 StVO 1960"], 2),
        # one section named in the introduction („2. §43 des Bundesgesetzes …“)
        ("JFT_20250617_24V00018_00", ["§ 43 StVO 1960"], 1),
        # a state named only in the long title goes in front of the spelled-out title
        (
            "JFT_20250617_24V00106_00",
            [
                "§ 21 Vorarlberger Raumplanungsgesetz",
                "§ 23 Vorarlberger Raumplanungsgesetz",
                "§ 32 Vorarlberger Gemeindegesetz",
                "§ 23 Baugesetzes",
            ],
            0,
        ),
        # an abbreviation keeps its form; regulations (concept, land-use plan) not fetched
        ("JFT_20250923_25V00081_00", ["§ 27 TROG 2016", "§ 31 TROG 2016"], 2),
        # „… Raumordnungsgesetzes 2010 – StROG“ without a bracket; a prose item is no act
        (
            "JFT_20250606_24G00186_00",
            ["§ 9 StROG", "§ 26 StROG", "§ 40 StROG", "§ 62 StROG"],
            0,
        ),
        # no section "Rechtslage" (Art 144 follow-up case): nothing to check
        ("JFT_20260616_25E01411_00", [], 0),
    ],
)
def test_the_quoted_sections_are_found(doc: str, expected: list[str], regulations: int) -> None:
    assert citations(doc) == (expected, regulations)


def test_an_article_is_named_once_with_its_heading() -> None:
    found, _ = citations("JFT_20251209_25V00228_00")
    assert found[0] == "Art 5 L-VG" and found.count("Art 5 L-VG") == 1
    assert found[-1] == "§ 16 Volksbefragungsgesetz 1989"


def test_containment_ignores_what_the_court_left_out() -> None:
    law = (
        "Die Behörde hat durch Verordnung Verkehrsbeschränkungen zu erlassen, "
        "wenn es die Sicherheit erfordert."
    )
    assert (
        rechtslage.contained("hat durch Verordnung Verkehrsbeschränkungen zu erlassen", law) == 1.0
    )
    assert rechtslage.contained("ganz andere Worte stehen in diesem Zitat drin", law) == 0.0
    assert rechtslage.contained("zu kurz", law) is None


async def test_the_check_is_stored_per_case(engine: sa.Engine, monkeypatch: Any) -> None:  # noqa: F811
    """V251/2025: § 24 is fetched with the quoted text, § 43 with another text, § 96 is not
    found; the case's law is then not fully retrievable."""
    await _import(engine)
    with Session(engine) as db:
        case = by_doc(db)["JFT_20260302_25V00251_00"]
        case.reference_date = date(2013, 7, 18)
        db.commit()
        case_id = case.id or 0
    quoted = {
        q.section: " ".join(q.text)
        for q in rechtslage.quotes(
            rechtslage.rechtslage((FIX / "JFT_20260302_25V00251_00.xml").read_bytes())
        )[0]
    }
    asked: list[tuple[str, date, str]] = []

    async def fake(ris: Any, ref: str, stichtag: date, scope: str) -> NormText:
        asked.append((ref, stichtag, scope))
        section = " ".join(ref.split()[:2])
        if section == "§ 96":
            raise RisError(f"{ref} in der Fassung zum maßgeblichen Zeitpunkt nicht gefunden")
        text = quoted[section] if section == "§ 24" else "Ein ganz anderer Text " * 20
        return NormText("NOR1", "Straßenverkehrsordnung 1960", section, None, None, None, text, "u")

    monkeypatch.setattr("bench.rismcp.server.resolve_and_fetch", fake)
    check = await rechtslage.check_case(engine, RisClient(), case_id)

    assert [(i["citation"], i["result"]) for i in check.items] == [
        ("§ 24 Straßenverkehrsordnung 1960", "match"),
        ("§ 43 Straßenverkehrsordnung 1960", "differs"),
        ("§ 96 Straßenverkehrsordnung 1960", "not_found"),
    ]
    assert not check.retrievable and len(check.regulations) == 1
    # as the tool: at the case's Stichtag, default scope
    assert {(d, s) for _, d, s in asked} == {(date(2013, 7, 18), "bund")}
    with Session(engine) as db:
        latest = rechtslage.latest(db, case_id)
        assert latest is not None and latest.id == check.id


async def test_cases_without_a_stichtag_are_skipped(engine: sa.Engine) -> None:  # noqa: F811
    await _import(engine)
    with Session(engine) as db:
        case = by_doc(db)["JFT_20260302_25V00251_00"]
        case.reference_date = date(2013, 7, 18)
        db.commit()
        todo, skipped = rechtslage.cases_to_check(db)
        assert todo == [case.id]
        assert skipped and all(s.endswith("kein Stichtag") for s in skipped)


@pytest.mark.parametrize(
    ("rest", "name"),
    [
        # a regulation's genitive becomes the nominative a model cites (V8/2026)
        (
            "Zweiten Durchführungsverordnung zum Tiroler Jagdgesetz 2004, LGBl 43/2004, lauten:",
            "Zweite Durchführungsverordnung zum Tiroler Jagdgesetz 2004",
        ),
        ('RL", ABl 2009 L 20, 7, lauten:', "RL"),  # no stray quotation mark
        # V8/2026: the short title the court defines, with a dash inside the word
        (
            "Richtlinie 92/43/EWG des Rates vom 21. Mai 1992 zur Erhaltung der natürlichen "
            'Lebensräume sowie der wildlebenden Tiere und Pflanzen (in der Folge: "FFH–RL"), '
            "ABl. 1992 L 206, 7, idF ABl. 2025 L 1237, 1 lauten wie folgt:",
            "FFH–RL",
        ),
        ("Verordnung der Bezirkshauptmannschaft Güssing vom 23. März 2026 lautet:", None),
    ],
)
def test_act_names(rest: str, name: str | None) -> None:
    assert rechtslage.act_name(rest) == name


async def test_eu_law_and_ris_failures_are_not_missing_law(monkeypatch: Any) -> None:
    """EU law is not in the RIS and not looked up; a RIS failure is an error to retry,
    not a norm the tool cannot find."""
    calls: list[str] = []

    async def fake(ris: Any, ref: str, stichtag: date, scope: str) -> NormText:
        calls.append(ref)
        raise RisError("RIS-Fehler 500")

    monkeypatch.setattr("bench.rismcp.server.resolve_and_fetch", fake)
    day = date(2026, 9, 29)
    eu = await rechtslage.check_quote(cast(RisClient, None), rechtslage.Quote("RL", "Art 1"), day)
    assert eu.result == "eu_law" and calls == []
    failed = await rechtslage.check_quote(
        cast(RisClient, None), rechtslage.Quote("TJG 2004", "§ 2"), day
    )
    assert failed.result == "error" and failed.note == "RIS-Fehler 500"
