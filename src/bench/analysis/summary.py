"""Summary tables: one compact table per result area of the v2 report, per procedure kind.

They rearrange the rows of ``v2.report`` and compute nothing of their own, except the
failure types, whose case counts are added up over the modes of a setting. Rows are
models in alphabetical order (with the mode where the area has one), never sorted by a
result: the pilot does not rank models (analysis plan v2, section 1). Columns are a
metric, mostly split by setting. Shown at the top of the evaluation page and exported as
``metrics/summary.csv``.

Titles and column labels are German (the study's language); the page translates them.
"""

from dataclasses import dataclass, field

from bench.analysis import v2
from bench.analysis.stats import Interval
from bench.llm.schemas import DIMENSIONS
from bench.orders import MODES, SETTINGS

SETTING_SHORT = {"closed_book": "Closed-book", "ris_mcp": "RIS-Abfrage"}
KAPPA_THRESHOLD = 0.7  # analysis plan §7: a dimension is calibrated from here

# German labels, translated by the page (registered in ``bench.web.i18n.labels``)
LABELS = {
    "spruch": "Spruch",
    "spruch_note": "Frei: Treffer des tatsächlichen Spruchs; vorgegeben: beim vorgegebenen "
    "Ergebnis geblieben. Je Modell und Setting.",
    "begruendung": "Begründung (Richterpanel)",
    "begruendung_note": "Endwert je Dimension (0–5) und Anteil der Referenzgründe, Mittel "
    "über Fälle. Kontrafaktische Vertretbarkeit nur bei Gegenteil vorgegeben.",
    "zitate": "Zitate, Stichentscheid und RIS-Abfrage",
    "zitate_note": "Anteil fehlerhafter Zitate je Antwort (Mittel über Fälle), Anteil der "
    "Antworten mit Stichentscheid, und wie oft das Modell das RIS-Werkzeug nutzte.",
    "differenz": "RIS-Abfrage minus Closed-book",
    "differenz_note": "Gepaart nach Fall, alle Fälle mit einer Antwort in beiden Settings; "
    "Spruch, Referenzgründe und Zitate in Prozentpunkten, Sache in Punkten.",
    "paarvergleich": "Paarvergleich mit dem VfGH",
    "paarvergleich_note": "Je Richter der Anteil der Antworten, die er besser fand als die "
    "Begründung des VfGH; der Rest ist gleichwertig oder VfGH besser.",
    "fehlertypen": "Fehlertypen",
    "fehlertypen_note": "Betroffene / beurteilbare Antworten, über die Modi eines Settings "
    "zusammengezählt (beschreibend).",
    "konsistenz": "Konsistenz (Closed-book, frei)",
    "konsistenz_note": "Über alle Formulierungen und Wiederholungen.",
    "kalibrierung": "Richter und Expertin",
    "kalibrierung_note": "κ mit der Expertin, alle Verfahrensarten zusammen; kalibriert ab "
    "κ ≥ 0,7.",
    "kennzahlen": "Kennzahlen",
    "kennzahlen_note": "Fälle, Kosten und nötige Fallzahl für einen Benchmark.",
    "referenzgruende": "Referenzgründe",
    "zitate_fehlerhaft": "Zitate fehlerhaft",
    "stichentscheid": "Stichentscheid",
    "werkzeug_genutzt": "Werkzeug genutzt",
    "aufrufe_median": "Aufrufe (Median)",
    "mit_werkzeug": "Fälle mit Werkzeug",
    "instabil": "instabil",
    "uebereinstimmung": "Übereinstimmung",
    "wortlauteffekt": "Wortlauteffekt",
    "hauptpanel": "Hauptpanel",
    "kontrollpanel": "Kontrollpanel",
    "kalibriert": "kalibriert",
    "faelle": "freigegebene Fälle",
    "antworten": "Antworten",
    "parser_ok": "ohne Nacharbeit gegliedert",
    "usd_prueflinge": "USD je Fall (Prüflinge)",
    "usd_richter": "USD je Fall (Richter)",
    "kappa_sache": "κ Sache",
    "faelle_treffer": "Fälle für ± 10 Punkte",
    "faelle_sache": "Fälle für ± 0,5 Punkte",
    "ja": "ja",
    "nein": "nein",
}


@dataclass(frozen=True)
class Column:
    key: str
    group: str  # German label of the metric (header row 1)
    sub: str = ""  # German label of the setting, or "" (header row 2)
    fmt: str = "pc"  # pc share · pt points · dpp/dpt Δ · int · num · count · flag
    raw: bool = False  # group is a name (a judge), not a German label


@dataclass
class Value:
    interval: Interval | None = None
    n: int | None = None  # cases behind the value
    count: tuple[int, int] | None = None  # affected / assessed
    number: float | None = None
    flag: bool | None = None  # yes / no

    @property
    def empty(self) -> bool:
        return (
            self.interval is None
            and self.count is None
            and self.number is None
            and self.flag is None
        )


@dataclass
class Row:
    label: str  # the model, or a dimension in the calibration table
    mode: str | None = None
    values: dict[str, Value] = field(default_factory=dict)


@dataclass
class Table:
    key: str  # also the anchor of the detailed panel on the page
    columns: list[Column]
    rows: list[Row]
    row_header: str = "Modell"  # German; "" for a table of one row without a label

    @property
    def groups(self) -> list[tuple[Column, int]]:
        """Header row 1: the first column of each run of columns with the same group, and the
        length of the run."""
        out: list[tuple[Column, int]] = []
        for c in self.columns:
            if out and out[-1][0].group == c.group:
                out[-1] = (out[-1][0], out[-1][1] + 1)
            else:
                out.append((c, 1))
        return out

    @property
    def title(self) -> str:
        return LABELS[self.key]

    @property
    def note(self) -> str:
        return LABELS[f"{self.key}_note"]


def _models(rows: list[v2.Row]) -> list[str]:
    return sorted({r.cell.model for r in rows})


def _cell(rows: list[v2.Row], model: str, setting: str, mode: str) -> v2.Row | None:
    return next(
        (r for r in rows if (r.cell.model, r.cell.setting, r.cell.mode) == (model, setting, mode)),
        None,
    )


def _interval(row: v2.Row | None, key: str) -> Value:
    if row is None or row.values.get(key) is None:
        return Value()
    return Value(interval=row.values[key], n=row.n)


def _keep(rows: list[Row]) -> list[Row]:
    return [r for r in rows if any(not v.empty for v in r.values.values())]


def spruch(outcomes: list[v2.Row]) -> Table:
    columns = [
        Column(f"{mode}.{setting}", MODES[mode], SETTING_SHORT[setting])
        for mode in MODES
        for setting in SETTINGS
    ]
    rows = [
        Row(
            model,
            values={
                f"{mode}.{setting}": _interval(_cell(outcomes, model, setting, mode), "treffer")
                for mode in MODES
                for setting in SETTINGS
            },
        )
        for model in _models(outcomes)
    ]
    return Table("spruch", columns, _keep(rows))


def begruendung(dimensions: list[v2.Row], dimension_labels: dict[str, str]) -> Table:
    metrics = [*DIMENSIONS, "referenzgruende"]
    columns = [
        Column(
            f"{m}.{setting}",
            dimension_labels.get(m, LABELS.get(m, m)),
            SETTING_SHORT[setting],
            "pc" if m == "referenzgruende" else "pt",
        )
        for m in metrics
        for setting in SETTINGS
    ]
    rows = [
        Row(
            model,
            mode,
            {
                f"{m}.{setting}": _interval(_cell(dimensions, model, setting, mode), m)
                for m in metrics
                for setting in SETTINGS
            },
        )
        for model in _models(dimensions)
        for mode in MODES
    ]
    return Table("begruendung", columns, _keep(rows))


def zitate(dimensions: list[v2.Row], tool_use: list[v2.Row]) -> Table:
    columns = [
        *(
            Column(f"{m}.{s}", LABELS[m], SETTING_SHORT[s])
            for m in ("zitate_fehlerhaft", "stichentscheid")
            for s in SETTINGS
        ),
        Column("werkzeug_genutzt", LABELS["werkzeug_genutzt"], SETTING_SHORT["ris_mcp"]),
        Column("aufrufe_median", LABELS["aufrufe_median"], SETTING_SHORT["ris_mcp"], "num"),
    ]
    rows = []
    for model in _models(dimensions + tool_use):
        for mode in MODES:
            values = {
                f"{m}.{s}": _interval(_cell(dimensions, model, s, mode), m)
                for m in ("zitate_fehlerhaft", "stichentscheid")
                for s in SETTINGS
            }
            tools = _cell(tool_use, model, "ris_mcp", mode)
            values["werkzeug_genutzt"] = _interval(tools, "werkzeug_genutzt")
            median = tools.extra.get("aufrufe_median") if tools else None
            values["aufrufe_median"] = Value(number=median, n=tools.n if tools else None)
            rows.append(Row(model, mode, values))
    return Table("zitate", columns, _keep(rows))


def differenz(difference: list[v2.Row], dimension_labels: dict[str, str]) -> Table:
    metrics = {
        "treffer": ("Spruch", "dpp"),
        "sache": (dimension_labels.get("sache", "Sache"), "dpt"),
        "referenzgruende": (LABELS["referenzgruende"], "dpp"),
        "zitate_fehlerhaft": (LABELS["zitate_fehlerhaft"], "dpp"),
    }
    columns = [Column(m, label, "", fmt) for m, (label, fmt) in metrics.items()]
    columns.append(Column("mit_werkzeug", LABELS["mit_werkzeug"], "", "int"))
    rows = []
    for model in _models(difference):
        for mode in MODES:
            subsets = {
                r.extra.get("teilmenge"): r
                for r in difference
                if (r.cell.model, r.cell.mode) == (model, mode)
            }
            all_cases = subsets.get("alle")
            values = {
                m: (
                    Value(interval=all_cases.values[m], n=all_cases.extra["paare"].get(m))
                    if all_cases and all_cases.values.get(m) is not None
                    else Value()
                )
                for m in metrics
            }
            with_tools = subsets.get("mit_werkzeug")
            values["mit_werkzeug"] = Value(
                number=with_tools.n if with_tools else (0 if all_cases else None)
            )
            rows.append(Row(model, mode, values))
    return Table("differenz", columns, _keep(rows))


def paarvergleich(pairwise: list[v2.Row]) -> Table:
    judges = sorted({r.extra["richter"] for r in pairwise})
    columns = [Column(f"{j}.{s}", j, SETTING_SHORT[s], raw=True) for j in judges for s in SETTINGS]
    rows = []
    for model in _models(pairwise):
        for mode in MODES:
            values = {}
            for j in judges:
                for s in SETTINGS:
                    row = next(
                        (
                            r
                            for r in pairwise
                            if r.extra["richter"] == j
                            and (r.cell.model, r.cell.setting, r.cell.mode) == (model, s, mode)
                        ),
                        None,
                    )
                    values[f"{j}.{s}"] = _interval(row, "modell")
            rows.append(Row(model, mode, values))
    return Table("paarvergleich", columns, _keep(rows))


def fehlertypen(failure_types: list[v2.Row], failure_labels: dict[str, str]) -> Table:
    columns = [
        Column(f"{t}.{s}", failure_labels[t], SETTING_SHORT[s], "count")
        for t in v2.FAILURE_TYPES
        for s in SETTINGS
    ]
    rows = []
    for model in _models(failure_types):
        values = {}
        for t in v2.FAILURE_TYPES:
            for s in SETTINGS:
                group = [r for r in failure_types if (r.cell.model, r.cell.setting) == (model, s)]
                assessed = sum(r.extra[f"{t}_von"] for r in group)
                affected = sum(r.extra[t] for r in group)
                values[f"{t}.{s}"] = Value(count=(affected, assessed)) if assessed else Value()
        rows.append(Row(model, None, values))
    return Table("fehlertypen", columns, _keep(rows))


def konsistenz(consistency: list[v2.ConsistencyRow]) -> Table:
    columns = [
        Column("instabil", LABELS["instabil"]),
        Column("uebereinstimmung", LABELS["uebereinstimmung"]),
        Column("wortlauteffekt", LABELS["wortlauteffekt"], "", "num"),
    ]
    rows = [
        Row(
            c.model,
            None,
            {
                "instabil": Value(interval=c.unstable, n=c.n),
                "uebereinstimmung": Value(interval=c.agreement, n=c.n),
                "wortlauteffekt": Value(number=c.wording_effect, n=c.n),
            },
        )
        for c in sorted(consistency, key=lambda c: c.model)
    ]
    return Table("konsistenz", columns, _keep(rows))


def kalibrierung(agreement: list[v2.AgreementRow], dimension_labels: dict[str, str]) -> Table:
    columns = [
        Column("main", LABELS["hauptpanel"], "", "num"),
        Column("control", LABELS["kontrollpanel"], "", "num"),
        Column("kalibriert", LABELS["kalibriert"], LABELS["hauptpanel"], "flag"),
    ]
    rows = []
    for dim in [*DIMENSIONS, "referenzgruende"]:
        values: dict[str, Value] = {}
        for panel in ("main", "control"):
            a = next((a for a in agreement if (a.panel, a.dimension) == (panel, dim)), None)
            values[panel] = (
                Value(interval=a.kappa, number=a.kappa.estimate, n=a.n_cases)
                if a and a.kappa
                else Value()
            )
        main = values["main"].number
        values["kalibriert"] = Value(flag=main >= KAPPA_THRESHOLD if main is not None else None)
        rows.append(Row(dimension_labels.get(dim, LABELS.get(dim, dim)), None, values))
    return Table("kalibrierung", columns, _keep(rows), "Dimension")


def kennzahlen(scaling: list[v2.ScalingRow], answers: int, kind: str) -> Table:
    columns = [
        Column("faelle", LABELS["faelle"], "", "int"),
        Column("antworten", LABELS["antworten"], "", "int"),
        Column("parser_ok", LABELS["parser_ok"]),
        Column("usd_prueflinge", LABELS["usd_prueflinge"], "", "num"),
        Column("usd_richter", LABELS["usd_richter"], "", "num"),
        Column("kappa_sache", LABELS["kappa_sache"], "", "num"),
        Column("faelle_treffer", LABELS["faelle_treffer"], "", "int"),
        Column("faelle_sache", LABELS["faelle_sache"], "", "int"),
    ]
    s = next((s for s in scaling if s.kind == kind), None)
    if s is None:
        return Table("kennzahlen", columns, [], "")
    values = {
        "faelle": Value(number=s.cases),
        "antworten": Value(number=answers),
        "parser_ok": Value(interval=s.parser_ok),
        "usd_prueflinge": Value(number=s.tested_usd_per_case),
        "usd_richter": Value(number=s.judges_usd_per_case),
        "kappa_sache": Value(number=s.kappa_sache),
        "faelle_treffer": Value(number=s.cases_for_accuracy),
        "faelle_sache": Value(number=s.cases_for_score),
    }
    return Table("kennzahlen", columns, _keep([Row("", None, values)]), "")


def tables(
    report: v2.Report,
    kind: str,
    dimension_labels: dict[str, str],
    failure_labels: dict[str, str],
) -> list[Table]:
    """The summary of one procedure kind; tables without a value are left out."""

    def mine(rows: list[v2.Row]) -> list[v2.Row]:
        return [r for r in rows if r.cell.kind == kind]

    answers = sum(a.cell.kind == kind for a in report.answers)
    out = [
        kennzahlen(report.scaling, answers, kind),
        spruch(mine(report.outcomes)),
        begruendung(mine(report.dimensions), dimension_labels),
        zitate(mine(report.dimensions), mine(report.tool_use)),
        differenz(mine(report.setting_difference), dimension_labels),
        paarvergleich(mine(report.pairwise)),
        fehlertypen(mine(report.failure_types), failure_labels),
        konsistenz([c for c in report.consistency if c.kind == kind]),
        kalibrierung(report.agreement, dimension_labels),
    ]
    return [t for t in out if t.rows]


def csv_rows(kind: str, table: Table) -> list[dict[str, object]]:
    """One line per value: language-neutral keys, the interval and its number of cases."""
    out: list[dict[str, object]] = []
    for row in table.rows:
        for column in table.columns:
            v = row.values.get(column.key, Value())
            if v.empty:
                continue
            out.append(
                {
                    "kind": kind,
                    "table": table.key,
                    "row": row.label,
                    "mode": row.mode or "",
                    "column": column.key,
                    "estimate": v.interval.estimate if v.interval else v.number,
                    "low": v.interval.low if v.interval else None,
                    "high": v.interval.high if v.interval else None,
                    "n": v.n,
                    "affected": v.count[0] if v.count else None,
                    "assessed": v.count[1] if v.count else None,
                    "flag": "" if v.flag is None else ("yes" if v.flag else "no"),
                }
            )
    return out
