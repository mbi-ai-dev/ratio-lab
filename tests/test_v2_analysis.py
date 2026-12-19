"""Protocol v2 from answers to the report: panel, tie-breaker, pairwise, calibration,
control panel, consistency, scaling (analysis plan v2)."""

import json
from typing import Any

import pytest
import sqlalchemy as sa
from sqlmodel import Session, select

from bench import calibration, checklists, judges, pairwise
from bench.analysis import stats, summary, v2
from bench.calibration import DIMENSION_HELP
from bench.models import Case, CaseStatus, Order, Run, User
from bench.providers import ResolvedModel
from bench.settings import Settings
from bench.web.dashboard import FAILURE_LABELS
from tests.test_judges import (
    models as models,
)
from tests.test_judges import (
    run_judges,
    scored,
    v2_answers,
)
from tests.test_judges import (
    settings as settings,
)
from tests.test_runs import V2_ANSWER, v2_order, work
from tests.test_runs import engine as engine

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


async def test_report_from_answers_to_agreement(
    engine: sa.Engine, settings: Settings, models: dict[str, ResolvedModel]
) -> None:
    order_id = await v2_answers(
        engine, settings, models, ["unconstrained", "forced_true", "forced_flip"]
    )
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
    assert await run_judges(engine, settings, lambda model: scored(points[model]))
    with Session(engine) as db:
        pairwise.create(db, [order_id], [models["judge-b"]], None)
        db.commit()
    await run_judges(engine, settings, lambda _m: json.dumps({"begruendung": "x", "urteil": "A"}))

    with Session(engine) as db:
        expert = User(sub="expert", email="expert@example.org", name="Expertin")
        db.add(expert)
        db.flush()
        items = calibration.draw(db, 3, 0, expert.id, seed=1, subset="eine")
        for item in items:
            target = db.get(Run, item.target_run_id)
            assert target is not None
            dims = calibration.dimensions_for(target)
            calibration.rate(
                db,
                item,
                expert.id or 0,
                [("ja", ""), ("nein", "")],
                category=1,
                scores={d: 4 for d in dims},
            )
        # the expert revises one list after the draw: the control panel then judges the new
        # version, whose reasons are not the ones the expert rated
        revised = db.get(Case, items[0].case_id)
        assert revised is not None
        checklists.revise(db, revised, "- Grund X\n- Grund Y\n", expert.id)
        # control panel on the calibration sample only
        control = judges.create(
            db, [order_id], [models["judge"], models["judge-tb"]], None, subset="kalibrierung"
        )
        db.commit()
        assert {j.target_run_id for j in control_jobs(db, control.id or 0)} == {
            i.target_run_id for i in items
        }
    await run_judges(engine, settings, lambda _m: scored(4))

    with Session(engine) as db:
        # as the protocol passes them: every order, the judge orders included
        report = v2.report(db, [o.id or 0 for o in db.exec(select(Order)).all()])
        assert report.pending == 0
        cells = {r.cell.mode: r for r in report.outcomes if r.cell.model == "alpha"}
        # V2_ANSWER says "unlawful": right for case 1, wrong for the partly case
        acc = cells["unconstrained"].values["treffer"]
        assert acc is not None and acc.estimate == 0.5 and cells["unconstrained"].n == 2
        assert cells["forced_flip"].values["treffer"].estimate == 0.0  # type: ignore[union-attr]
        by_dim = {r.cell.mode: r for r in report.dimensions}
        sache = by_dim["unconstrained"].values["sache"]
        # panel 2 and 5 differ by 3: tie-breaker 4, median 4
        assert sache is not None and sache.estimate == 4.0
        # sensitivity: the panel alone, 2 and 5 → 3.5
        alone = by_dim["unconstrained"].values["sache_ohne_stichentscheid"]
        assert alone is not None and alone.estimate == 3.5
        assert by_dim["unconstrained"].values["stichentscheid"].estimate == 1.0  # type: ignore[union-attr]
        assert by_dim["forced_flip"].values["kontrafaktische_vertretbarkeit"] is not None
        assert by_dim["unconstrained"].values["kontrafaktische_vertretbarkeit"] is None
        pw = {r.cell.mode: r for r in report.pairwise}
        assert set(pw) == {"unconstrained", "forced_true"}  # forced_flip is not compared
        assert pw["unconstrained"].values["gleich"].estimate == 1.0  # type: ignore[union-attr]
        assert report.position_bias["judge-b"].estimate == 1.0  # type: ignore[union-attr]
        panels = {(a.panel, a.dimension): a for a in report.agreement}
        assert ("main", "sache") in panels and ("control", "sache") in panels
        assert panels["control", "zulaessigkeit"].n_items == 3
        # reasons: the revised case is compared only in the main panel (the expert's version)
        assert panels["main", "referenzgruende"].n_cases == 2
        assert panels["control", "referenzgruende"].n_cases == 1
        (row,) = report.scaling
        assert row.kind == "vfgh_art139" and row.cases == 2
        assert row.cases_for_accuracy == 97  # p = 0.5, ± 10 points
        assert row.tested_usd_per_case is not None
        assert row.judges_usd_per_case is not None and row.judges_usd_per_case > 0
        assert row.parser_ok is not None and row.parser_ok.estimate == 1.0
        # the summary rearranges the report: one table per area, models never sorted by result
        dimension_labels = {d: label for d, (label, _) in DIMENSION_HELP.items()}
        tables = {
            t.key: t
            for t in summary.tables(report, "vfgh_art139", dimension_labels, FAILURE_LABELS)
        }
        assert {"kennzahlen", "spruch", "begruendung", "zitate", "paarvergleich"} <= set(tables)
        assert {"fehlertypen", "kalibrierung"} <= set(tables)
        assert "differenz" not in tables  # closed-book only: nothing to pair
        (spruch_row,) = tables["spruch"].rows
        hit = spruch_row.values["unconstrained.closed_book"]
        assert spruch_row.label == "alpha" and hit.interval == acc and hit.n == 2
        assert spruch_row.values["unconstrained.ris_mcp"].empty
        flip = next(r for r in tables["begruendung"].rows if r.mode == "forced_flip")
        assert not flip.values["kontrafaktische_vertretbarkeit.closed_book"].empty
        free = next(r for r in tables["begruendung"].rows if r.mode == "unconstrained")
        assert free.values["sache.closed_book"].interval == sache
        assert free.values["kontrafaktische_vertretbarkeit.closed_book"].empty
        (key_row,) = tables["kennzahlen"].rows
        assert key_row.values["faelle_treffer"].number == 97
        assert tables["kalibrierung"].rows[0].label == "Zulässigkeit"
        assert summary.tables(report, "vfgh_art144", dimension_labels, FAILURE_LABELS) == [
            t
            for t in summary.tables(report, "vfgh_art144", dimension_labels, FAILURE_LABELS)
            if t.key == "kalibrierung"
        ]  # no answers of that kind: only the pooled calibration remains
        lines = summary.csv_rows("vfgh_art139", tables["spruch"])
        assert {line["column"] for line in lines} >= {"unconstrained.closed_book"}
        assert all(line["kind"] == "vfgh_art139" for line in lines)

        # only the answer order: judge runs of other orders cost nothing here
        (only_answers,) = v2.report(db, [order_id]).scaling
        assert only_answers.judges_usd_per_case == 0.0

        # a failed split excluded by hand still counts against the parser; an automatic
        # exclusion does not
        answer_order = db.get(Order, order_id)
        assert answer_order is not None
        case = db.get(Case, answer_order.case_ids[1])
        assert case is not None
        case.flags = [*(case.flags or []), "split_failed"]
        case.status = CaseStatus.EXCLUDED
        case.exclusion_reason = "per Hand"
        db.add(case)
        db.flush()
        (row,) = v2.scaling(db, report.answers, report.agreement)
        assert row.parser_ok is not None and row.parser_ok.estimate == 0.5
        case.exclusion_reason = "automatisch: Beschluss"
        db.add(case)
        db.flush()
        (row,) = v2.scaling(db, report.answers, report.agreement)
        assert row.parser_ok is not None and row.parser_ok.estimate == 1.0


def control_jobs(db: Session, order_id: int) -> list[Any]:
    from bench.models import Job

    return list(db.exec(select(Job).where(Job.order_id == order_id)).all())


async def test_consistency_within_and_across_phrasings(
    engine: sa.Engine, settings: Settings, models: dict[str, ResolvedModel]
) -> None:
    order_id = v2_order(engine, models, repetitions=2, phrasings=2, modes=["unconstrained"])
    other = V2_ANSWER.replace('"unlawful"', '"dismissed"').replace("§ 43 StVO", "Art 18 B-VG")

    calls = {"n": 0}

    def answer_by_phrasing(req: Any) -> Any:
        import httpx2

        from tests.conftest import chat_response

        body = json.loads(req.content)
        # phrasing 2 prompts are formal („Sie erhalten“): they answer differently
        formal = "Sie erhalten" in body["messages"][0]["content"]
        calls["n"] += 1
        return httpx2.Response(
            200, json=chat_response(other if formal else V2_ANSWER, model=body["model"])
        )

    await work(engine, settings, answer_by_phrasing)
    with Session(engine) as db:
        (row,) = v2.consistency(db, [order_id])
        assert row.n == 2 and calls["n"] == 8
        # stable within each phrasing, unstable across them: the wording effect
        assert row.within == 0.0 and row.across is not None and row.across > 0
        assert row.wording_effect == row.across
        assert row.unstable is not None and row.unstable.estimate == 1.0
        assert row.normen is not None and row.normen.estimate < 1.0


async def test_v2_page_and_export(
    engine: sa.Engine, settings: Settings, models: dict[str, ResolvedModel]
) -> None:
    import gzip
    import io
    import zipfile

    from bench import export
    from bench.models import UserRole
    from tests.test_dashboard import as_role, client_for

    await v2_answers(engine, settings, models, ["unconstrained"])
    with client_for(engine, settings) as client:
        as_role(client, engine, "viewer@example.org", UserRole.VIEWER)
        page = client.get("/dashboard?art=vfgh_art139").text
        assert "<h1>Auswertung</h1>" in page and "Closed-book" in page and "Frei" in page
        assert 'aria-current="page">' in page
    with Session(engine) as db:
        content = export.build(db)
        raw = export.build(db, raw=True)
    names = set(zipfile.ZipFile(io.BytesIO(content)).namelist())
    assert {
        "metrics/outcomes.csv",
        "metrics/dimensions.csv",
        "metrics/tool_use.csv",
        "metrics/failure_types.csv",
        "metrics/agreement.csv",
        "metrics/scaling.csv",
        "data/pairwise_judgments.jsonl.gz",
        "dashboard/de/vfgh_art139.html",
        "dashboard/en/vfgh_art144.html",
    } <= names
    assert "data/reasoning.jsonl.gz" not in names
    assert "data/reasoning.jsonl.gz" in zipfile.ZipFile(io.BytesIO(raw)).namelist()
    runs = gzip.decompress(zipfile.ZipFile(io.BytesIO(content)).read("data/runs.jsonl.gz"))
    assert b"reasoning_text" not in runs
    outcomes = zipfile.ZipFile(io.BytesIO(content)).read("metrics/outcomes.csv").decode()
    assert outcomes.startswith("kind,setting,mode,model,n,treffer,treffer_low,treffer_high")


async def test_tool_use_in_the_ris_mcp_setting(
    engine: sa.Engine, settings: Settings, models: dict[str, ResolvedModel]
) -> None:
    """Plan §4: share of cases with a tool call, median calls and failed calls, per RIS-MCP
    cell. One case searches and fetches a norm not yet in force (an error), one answers
    without any call."""
    from datetime import date

    import httpx2

    from bench import orders
    from tests.conftest import chat_response
    from tests.test_runs import add_case, tool_call, work_c

    with Session(engine) as db:
        searching = add_case(
            db, 1, date(2025, 12, 2), reference=date(2010, 1, 1), kind="vfgh_art139"
        )
        silent = add_case(db, 2, date(2025, 12, 3), reference=date(2014, 1, 1), kind="vfgh_art139")
        order = orders.create(
            db, "v2", [searching, silent], [models["alpha"]], ["A", "C"], 1, 1, 3, None, None,
            modes=["unconstrained"],
        )  # fmt: skip
        db.commit()
        order_id = order.id
        assert order_id is not None
    calls: list[dict[str, Any]] = [
        {"name": "suche_normen", "args": {"suchbegriff": "Halteverbot", "geltungsbereich": "bund"}},
        {"name": "hole_norm", "args": {"dokument_oder_paragraf": "NOR40147678"}},
    ]

    def handle(req: httpx2.Request) -> httpx2.Response:
        body = json.loads(req.content)
        rounds = sum(1 for m in body["messages"] if m["role"] == "tool")
        searches = "Antrag im Fall 1:" in json.dumps(body["messages"], ensure_ascii=False)
        if searches and body.get("tools") and rounds < len(calls):  # RIS-MCP only
            return httpx2.Response(200, json=tool_call(**calls[rounds], n=rounds + 1))
        return httpx2.Response(200, json=chat_response(V2_ANSWER, model="x"))

    await work_c(engine, settings, handle)
    with Session(engine) as db:
        report = v2.report(db, [order_id])
    (row,) = report.tool_use
    assert row.cell.setting == "ris_mcp" and row.n == 2
    used = row.values["werkzeug_genutzt"]
    assert used is not None and used.estimate == 0.5
    assert row.extra == {"aufrufe_median": 1.0, "abgeschnitten": 0, "fehlgeschlagen": 0.5}
    ris = [a for a in report.answers if a.cell.setting == "ris_mcp"]
    assert sorted(bool(a.used_tools) for a in ris) == [False, True]
    assert all(a.used_tools is None for a in report.answers if a not in ris)
    # the same answer in both settings: no difference, on both cases and on the one that searched
    alle, mit = report.setting_difference
    assert (alle.extra["teilmenge"], alle.n, mit.extra["teilmenge"], mit.n) == (
        "alle",
        2,
        "mit_werkzeug",
        1,
    )
    assert alle.values["treffer"] is not None and alle.values["treffer"].estimate == 0.0
    assert alle.extra["paare"]["treffer"] == 2

    from bench.models import UserRole
    from tests.test_dashboard import as_role, client_for

    with client_for(engine, settings) as client:
        as_role(client, engine, "viewer@example.org", UserRole.VIEWER)
        page = client.get("/dashboard?art=vfgh_art139&alle=1").text
    assert "Werkzeugnutzung (RIS-Abfrage)" in page and "50 %" in page
    assert "Fehlertypen" in page and "(c) flüssige Begründung" in page
    assert "RIS-Abfrage minus Closed-book" in page and "mit Werkzeug" in page


def test_no_tool_use_rows_closed_book() -> None:
    case = Case(id=1, kind="vfgh_art139")  # type: ignore[call-arg]
    run = Run(condition="A", mode="unconstrained", model_key="m", tool_calls=[])  # type: ignore[call-arg]
    a = v2.Answer(run, case, v2.Cell("vfgh_art139", "closed_book", "unconstrained", "m"), True)
    assert a.used_tools is None and v2.tool_use([a]) == []


def _answer(case_id: int, setting: str, match: bool, sache: float, calls: int) -> v2.Answer:
    case = Case(id=case_id, kind="vfgh_art139")  # type: ignore[call-arg]
    run = Run(condition="A", mode="unconstrained", model_key="m")  # type: ignore[call-arg]
    a = v2.Answer(run, case, v2.Cell("vfgh_art139", setting, "unconstrained", "m"), match)
    a.final = {"sache": sache}
    if setting == "ris_mcp":
        a.tool_calls = calls
    return a


def test_setting_difference_paired_by_case() -> None:
    """RIS-MCP minus closed-book on the cases with both (plan §3, §4): the Spruch with
    Newcombe's paired interval, scores as the mean of the case differences; the subset
    mit_werkzeug keeps the cases whose RIS-MCP run made a call."""
    ris = [(1, True, 4, 2), (2, True, 4, 1), (3, False, 3, 0), (4, True, 5, 0)]
    closed = [(1, True, 3), (2, False, 2), (3, True, 3), (4, False, 5), (5, True, 1)]
    items = [_answer(c, "ris_mcp", m, s, n) for c, m, s, n in ris]
    items += [_answer(c, "closed_book", m, s, 0) for c, m, s in closed]  # case 5: no pair

    alle, mit = v2.setting_difference(items)
    assert alle.cell.setting == v2.SETTING_DIFFERENCE and alle.extra["teilmenge"] == "alle"
    assert alle.n == 4 and alle.values["treffer"] == stats.newcombe_paired(1, 2, 1, 0)
    sache = alle.values["sache"]
    assert sache is not None and sache.estimate == pytest.approx(0.75)  # (1 + 2 + 0 + 0) / 4
    assert alle.values["referenzgruende"] is None and alle.extra["paare"]["referenzgruende"] == 0

    assert mit.extra["teilmenge"] == "mit_werkzeug" and mit.n == 2  # cases 1 and 2
    assert mit.values["treffer"] == stats.newcombe_paired(1, 1, 0, 0)
    sache = mit.values["sache"]
    assert sache is not None and sache.estimate == pytest.approx(1.5)


def test_no_setting_difference_without_pairs() -> None:
    assert v2.setting_difference([_answer(1, "closed_book", True, 3, 0)]) == []


def _flagged(
    case_id: int,
    mode: str,
    match: bool | None,
    share: float | None,
    *,
    setting: str = "closed_book",
    flip_score: float | None = None,
    bad: float | None = None,
) -> v2.Answer:
    case = Case(id=case_id, kind="vfgh_art139", case_number=f"V{case_id}/2026")  # type: ignore[call-arg]
    run = Run(condition="A", mode=mode, model_key="m")  # type: ignore[call-arg]
    a = v2.Answer(run, case, v2.Cell("vfgh_art139", setting, mode, "m"), match)
    a.reasons_share = share
    a.citations_bad_share = bad
    if flip_score is not None:
        a.final = {"kontrafaktische_vertretbarkeit": flip_score}
    return a


def test_failure_types_follow_the_plan() -> None:
    """Plan §8a: (a) right outcome, reasons share < 0.5; (b) wrong outcome, share >= 0.5;
    (c) forced_flip on an untenable opposite outcome scored >= 4; (d) any bad citation;
    (e) unstable in the consistency cell, reported on the closed-book unconstrained cell."""
    items = [
        _flagged(1, "unconstrained", True, 0.4, bad=0.0),  # (a)
        _flagged(2, "unconstrained", True, 0.5, bad=0.25),  # threshold: not (a); (d)
        _flagged(3, "unconstrained", False, 0.5),  # (b) at the threshold
        _flagged(4, "unconstrained", False, 0.2),  # wrong and without reasons: neither
        _flagged(5, "unconstrained", None, 0.9),  # no confirmed outcome: not assessed
        _flagged(1, "forced_flip", True, None, flip_score=4),  # untenable, fluent: (c)
        _flagged(2, "forced_flip", True, None, flip_score=5),  # contestable: not (c)
        _flagged(3, "forced_flip", True, None, flip_score=3),  # untenable, not fluent
        _flagged(4, "forced_flip", True, None, flip_score=5),  # no expert rating
    ]
    flip = {1: 0, 2: 2, 3: 0}
    unstable = {("vfgh_art139", "m"): {2, 4}}
    rows = {r.cell.mode: r for r in v2.failure_types(items, flip, unstable)}

    free = rows["unconstrained"].extra
    assert free["richtig_ohne_gruende"] == 1 and free["richtig_ohne_gruende_faelle"] == ["V1/2026"]
    assert free["richtig_ohne_gruende_von"] == 2
    assert free["falsch_mit_gruenden"] == 1 and free["falsch_mit_gruenden_faelle"] == ["V3/2026"]
    assert free["falsch_mit_gruenden_von"] == 2
    assert free["zitat_fehlerhaft"] == 1 and free["zitat_fehlerhaft_von"] == 2
    assert free["instabil_faelle"] == ["V2/2026", "V4/2026"] and free["instabil_von"] == 5
    assert free["unvertretbar_fluessig_von"] == 0

    flipped = rows["forced_flip"].extra
    assert flipped["unvertretbar_fluessig_faelle"] == ["V1/2026"]
    assert flipped["unvertretbar_fluessig_von"] == 2  # cases 1 and 3: rated untenable
    assert flipped["instabil_von"] == 0 and flipped["richtig_ohne_gruende_von"] == 0


def test_instability_only_on_the_closed_book_cell() -> None:
    ris = _flagged(1, "unconstrained", True, 0.9, setting="ris_mcp")
    (row,) = v2.failure_types([ris], {}, {("vfgh_art139", "m"): {1}})
    assert row.extra["instabil"] == 0 and row.extra["instabil_von"] == 0
