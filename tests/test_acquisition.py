from datetime import date

from bench.analysis.acquisition import trajectory
from bench.models import CitationCheck, CitationResult, Run


def norm_text(title: str, section: str, doc: str, outdated: bool = False) -> str:
    warn = (
        "ACHTUNG: Diese Fassung galt zum maßgeblichen Zeitpunkt nicht mehr.\n\n" if outdated else ""
    )
    return (
        f"{warn}Quelle: https://ogd.ris.bka.gv.at/Dokumente/Bundesnormen/{doc}/{doc}.html\n\n"
        f"Kurztitel\n\n{title}\n\nKundmachungsorgan\n\nBGBl. Nr. 159/1960 zuletzt geändert durch "
        f"BGBl. I Nr. 52/2024\n\n§/Artikel/Anlage\n\n{section}\n\nInkrafttretensdatum\n\n"
        "01.10.2024\n\nText\n\n(1) …"
    )


def call(name: str, result: str | None, error: bool = False, **args: object) -> dict[str, object]:
    return {"id": "x", "name": name, "args": args, "result": result, "error": error}


TOOL_CALLS = [
    call(
        "suche_normen",
        "3 Treffer in der Fassung zum maßgeblichen Zeitpunkt (erste 3):\n\n- NOR40263000: …",
        suchbegriff="Halteverbot",
    ),
    call(
        "hole_norm",
        norm_text("Straßenverkehrsordnung 1960", "§ 43", "NOR40263000"),
        dokument_oder_paragraf="NOR40263000",
    ),
    # § 44 in an older version: retrieved, but not the reference version
    call(
        "hole_norm",
        norm_text("Straßenverkehrsordnung 1960", "§ 44", "NOR40099999", outdated=True),
        dokument_oder_paragraf="§ 44 StVO 1960",
    ),
    # second part of a long document: no title block, known by its number
    call(
        "hole_norm",
        "Quelle: https://ogd.ris.bka.gv.at/Dokumente/Bundesnormen/NOR40263000/"
        "NOR40263000.html\nTeil 2 von 2\n\n(5) …",
        dokument_oder_paragraf="NOR40263000",
        teil=2,
    ),
    call("hole_norm", "Kein Dokument", error=True, dokument_oder_paragraf="§ 1 XYZ"),
    call("hole_norm", None, dokument_oder_paragraf="§ 99 StVO 1960"),
]


def c_run(tool_calls: list[dict[str, object]]) -> Run:
    """A condition C run as far as the trajectory reads it: the tool calls only."""
    return Run(condition="C", tool_calls=tool_calls)  # type: ignore[call-arg]


def test_trajectory_version_and_citation() -> None:
    run = c_run(TOOL_CALLS)
    checks = [
        CitationCheck(
            run_id=1,
            nr=1,
            text="§ 43 StVO",
            kind="norm",
            result=CitationResult.FOUND,
            stichtag=date(2025, 3, 1),
            source="NOR40263000",
        )
    ]
    t = trajectory(run, checks)

    assert [s.state for s in t.steps] == ["ok", "ok", "ok", "ok", "error", "limit"]
    search, s43, s44, part2 = t.steps[:4]
    assert search.summary == "3 Treffer in der Fassung zum maßgeblichen Zeitpunkt (erste 3)"
    assert search.query == "Suche „Halteverbot“ (bund)"
    assert s43.norm == "§ 43 Straßenverkehrsordnung 1960" and s43.document_number == "NOR40263000"
    assert s43.cited and not s43.outdated
    assert s43.version is not None and s43.version.endswith(" · in Kraft seit 01.10.2024")
    assert s44.outdated and not s44.cited
    # a later part of a long document keeps the norm of its first part
    assert part2.key == s43.key and part2.query.endswith(", Teil 2") and part2.cited
    assert (t.calls, t.cut_off) == (6, 1)


def test_trajectory_without_calls() -> None:
    t = trajectory(c_run([]))
    assert t.steps == [] and t.calls == 0 and t.cut_off == 0
