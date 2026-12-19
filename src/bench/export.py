"""Export of the study data and metrics as one ZIP (stage 6c; the base of Publish results).

Layout (see docs/publication.md, ``results/``):

- ``README.md``, ``manifest.json`` (time, app version, files with rows and sha256)
- ``data/*.jsonl.gz``: one JSON object per row; cases with their released parse,
  orders, prompts, runs (parsed output, usage, cost; raw HTTP exchanges only on request,
  in ``data/raw_exchanges.jsonl.gz``), checklists, citation checks, judge scores,
  calibration items and ratings, pairwise judgments
- ``metrics/*.csv``: the tables of the analysis report (protocol v2, ``bench/analysis/v2.py``)
- ``dashboard/index.html``: language chooser; ``dashboard/de/<kind>.html`` and
  ``dashboard/en/<kind>.html``: the evaluation page per procedure kind in German and
  English, readable offline; the CSVs exist once, with language-neutral codes
- ``casefiles/<case>.pdf``: the case file of every case with answers (``bench.casefile``),
  in German, with excerpts of the answers

People are pseudonymised: every user id becomes "Person n" (numbered in order of first
appearance); names and e-mail addresses are never exported. Users, sessions, the audit
log and provider checks are not exported.
"""

import csv
import gzip
import hashlib
import io
import json
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import fields, is_dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlmodel import Session, SQLModel, col, select

from bench import __version__, kinds
from bench.analysis import summary, v2
from bench.analysis.stats import Interval
from bench.models import (
    CalibrationItem,
    CalibrationRating,
    Case,
    CaseParse,
    CitationCheck,
    JudgeScore,
    Order,
    PairwiseJudgment,
    PromptVersion,
    ReferenceChecklist,
    Run,
)

WEB = Path(__file__).parent / "web"
PERSON_FIELDS = {"created_by", "rated_by", "rater_id", "approved_by", "released_by", "imported_by"}
CASE_FIELDS = (
    "id",
    "doc_number",
    "case_number",
    "kind",  # procedure kind (Art 139 / Art 144): every v2 metric is split by it
    "parallel_of",
    "decision_date",
    "decision_type",
    "ecli",
    "areas",
    "norms",
    "status",
    "flags",
    "outcome",
    "reference_date",
    "released_parse_id",
    "checklist_id",
)
PARSE_FIELDS = (
    "id",
    "case_id",
    "parser_version",
    "xml_sha256",
    "input_text",
    "input_sha256",
    "reference_text",
)
# table, and the column that ties a row to a run (None: reference data, always exported)
TABLES: list[tuple[str, type[SQLModel], str | None]] = [
    ("orders", Order, None),
    ("prompts", PromptVersion, None),
    ("reference_checklists", ReferenceChecklist, None),
    ("citation_checks", CitationCheck, "run_id"),
    ("judge_scores", JudgeScore, "run_id"),
    ("pairwise_judgments", PairwiseJudgment, "run_id"),
    ("calibration_items", CalibrationItem, "target_run_id"),
    ("calibration_ratings", CalibrationRating, None),
]
README = """# ratio-lab: data and metrics

Generated on {generated_at} with bench {version}. Protocol: {protocol}.

- `data/`: the stored data, one JSON object per line (gzip). People are pseudonymised
  ("Person 1" …). {raw_en}
- `metrics/`: the metrics of the analysis plan (docs/analysis-plan.md) as CSV; shares as
  numbers between 0 and 1 with a decimal point, intervals as `_low` / `_high`; aggregated
  per case, with the number of cases `n`. Codes (conditions, modes, kinds) are the same in
  both languages. `metrics/summary.csv`: the summary tables of the evaluation page, one
  line per value (`low` / `high`, cases `n`). `metrics/scaling.csv`: cost and expert time
  per case, case numbers needed for a benchmark.
- `dashboard/index.html`: the evaluation per procedure kind, to open in a browser, in
  German (`dashboard/de/`) and English (`dashboard/en/`).
- `casefiles/`: one PDF per case (in German): the case, the legal expert's decisions,
  all answers at a glance, then per answer the judges' points and an excerpt.
- `manifest.json`: row count and sha256 of every file.

## Deutsch

Erzeugt am {generated_at} mit bench {version}. Protokoll: {protocol}.

- `data/`: die gespeicherten Daten, je Zeile ein JSON-Objekt (gzip). Personen sind
  pseudonymisiert („Person 1“ …). {raw}
- `metrics/`: die Kennzahlen nach dem Auswertungsplan (docs/analysis-plan.md) als CSV;
  Anteile als Zahl zwischen 0 und 1 mit Dezimalpunkt, Intervalle als `_low` / `_high`;
  je Fall aggregiert, mit Fallzahl `n`. Codes (Bedingungen, Modi, Verfahrensarten) sind in
  beiden Sprachen gleich. `metrics/summary.csv`: die Übersichtstabellen der Auswertung, je
  Wert eine Zeile (`low` / `high`, Fälle `n`). `metrics/scaling.csv`: Kosten und
  Expertenzeit je Fall, nötige Fallzahlen für einen Benchmark.
- `dashboard/index.html`: die Auswertung je Verfahrensart zum Öffnen im Browser, deutsch
  (`dashboard/de/`) und englisch (`dashboard/en/`).
- `casefiles/`: je Fall ein PDF, die Fallakte: der Fall, die Entscheidungen der Juristin,
  alle Antworten im Überblick, dann je Antwort die Punkte der Richter und ein Auszug.
- `manifest.json`: Zeilenzahl und sha256 jeder Datei.
"""


class Pseudonyms:
    def __init__(self) -> None:
        self.ids: dict[int, str] = {}

    def __call__(self, user_id: int | None) -> str | None:
        if user_id is None:
            return None
        if user_id not in self.ids:
            self.ids[user_id] = f"Person {len(self.ids) + 1}"
        return self.ids[user_id]


def _row(obj: SQLModel, people: Pseudonyms, drop: Iterable[str] = ()) -> dict[str, Any]:
    data: dict[str, Any] = obj.model_dump(mode="json")
    for key in drop:
        data.pop(key, None)
    for key in PERSON_FIELDS & data.keys():
        data[key] = people(data[key])
    return data


def jsonl_gz(rows: Iterable[dict[str, Any]]) -> tuple[bytes, int]:
    buf = io.BytesIO()
    n = 0
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        for row in rows:
            gz.write(json.dumps(row, ensure_ascii=False, sort_keys=True).encode() + b"\n")
            n += 1
    return buf.getvalue(), n


def _flat(value: Any, prefix: str, out: dict[str, Any]) -> None:
    if isinstance(value, Interval):
        out[prefix] = value.estimate
        out[f"{prefix}_low"] = value.low
        out[f"{prefix}_high"] = value.high
    elif isinstance(value, dict):
        out[prefix] = json.dumps(
            {str(k): v for k, v in value.items()}, ensure_ascii=False, default=list
        )
    elif isinstance(value, set | list | tuple):
        out[prefix] = json.dumps(sorted(value) if isinstance(value, set) else list(value))
    else:
        out[prefix] = value


def csv_bytes(items: Iterable[Any], skip: Iterable[str] = ()) -> tuple[bytes, int]:
    """Dataclass rows as CSV; intervals become three columns."""
    rows = []
    for item in items:
        flat: dict[str, Any] = {}
        if is_dataclass(item) and not isinstance(item, type):
            values = {f.name: getattr(item, f.name) for f in fields(item)}
        else:
            values = dict(item)
        for key, value in values.items():
            if key not in skip:
                _flat(value, key, flat)
        rows.append(flat)
    buf = io.StringIO()
    if rows:
        writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return buf.getvalue().encode(), len(rows)


def data_files(
    db: Session, raw: bool = False, order_ids: list[int] | None = None
) -> Iterator[tuple[str, bytes, int]]:
    """With ``order_ids`` only these orders, their runs and the rows built on them."""
    people = Pseudonyms()
    allowed = v2.allowed_runs(db, order_ids)
    items: set[int] = set()
    cases = db.exec(select(Case).order_by(col(Case.id))).all()
    yield (
        "data/cases.jsonl.gz",
        *jsonl_gz({k: v for k, v in _row(c, people).items() if k in CASE_FIELDS} for c in cases),
    )
    parse_ids = [c.released_parse_id for c in cases if c.released_parse_id]
    parses = db.exec(select(CaseParse).where(col(CaseParse.id).in_(parse_ids))).all()
    yield (
        "data/case_parses.jsonl.gz",
        *jsonl_gz(
            {k: v for k, v in p.model_dump(mode="json").items() if k in PARSE_FIELDS}
            for p in parses
        ),
    )
    runs = [
        r
        for r in db.exec(select(Run).order_by(col(Run.id))).all()
        if allowed is None or r.id in allowed
    ]
    yield (
        "data/runs.jsonl.gz",
        *jsonl_gz(_row(r, people, drop=["exchanges", "reasoning_text"]) for r in runs),
    )
    if raw:
        yield (
            "data/raw_exchanges.jsonl.gz",
            *jsonl_gz({"run_id": r.id, "exchanges": r.exchanges} for r in runs),
        )
        # the models' reasoning (v2): like the raw exchanges, only on request
        yield (
            "data/reasoning.jsonl.gz",
            *jsonl_gz(
                {"run_id": r.id, "reasoning_text": r.reasoning_text}
                for r in runs
                if r.reasoning_text
            ),
        )
    for name, table, run_column in TABLES:
        rows: list[Any] = list(db.exec(select(table).order_by(table.id)).all())  # type: ignore[attr-defined]
        if allowed is not None:
            if table is Order:
                rows = [r for r in rows if r.id in set(order_ids or [])]
            elif run_column:
                rows = [r for r in rows if getattr(r, run_column) in allowed]
            elif table is CalibrationRating:
                rows = [r for r in rows if r.item_id in items]
        if table is CalibrationItem:
            items = {r.id for r in rows}
        yield f"data/{name}.jsonl.gz", *jsonl_gz(_row(r, people) for r in rows)


def _rows(rows: Iterable[v2.Row]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        row: dict[str, Any] = {
            "kind": r.cell.kind,
            "setting": r.cell.setting,
            "mode": r.cell.mode,
            "model": r.cell.model,
            "n": r.n,
        }
        for key, value in {**r.extra, **r.values}.items():
            _flat(value, key, row)
        out.append(row)
    return out


def metric_files(report: v2.Report) -> Iterator[tuple[str, bytes, int]]:
    yield "metrics/outcomes.csv", *csv_bytes(_rows(report.outcomes))
    yield "metrics/dimensions.csv", *csv_bytes(_rows(report.dimensions))
    yield "metrics/tool_use.csv", *csv_bytes(_rows(report.tool_use))
    yield "metrics/failure_types.csv", *csv_bytes(_rows(report.failure_types))
    yield "metrics/setting_difference.csv", *csv_bytes(_rows(report.setting_difference))
    yield "metrics/pairwise.csv", *csv_bytes(_rows(report.pairwise))
    yield (
        "metrics/position_bias.csv",
        *csv_bytes({"judge": k, "by_position": v} for k, v in report.position_bias.items()),
    )
    consistency = [
        {**{f.name: getattr(c, f.name) for f in fields(c)}, "wording_effect": c.wording_effect}
        for c in report.consistency
    ]
    yield "metrics/consistency.csv", *csv_bytes(consistency)
    yield "metrics/agreement.csv", *csv_bytes(report.agreement)
    yield "metrics/scaling.csv", *csv_bytes(report.scaling)
    from bench.calibration import DIMENSION_HELP
    from bench.web.dashboard import FAILURE_LABELS

    dimension_labels = {d: label for d, (label, _) in DIMENSION_HELP.items()}
    rows = [
        line
        for kind in sorted(kinds.KINDS)
        for table in summary.tables(report, kind, dimension_labels, FAILURE_LABELS)
        for line in summary.csv_rows(kind, table)
    ]
    yield "metrics/summary.csv", *csv_bytes(rows)


def dashboard_files(
    db: Session,
    report: v2.Report,
    generated_at: str,
    protocol: str = "",
) -> Iterator[tuple[str, bytes, int]]:
    """``dashboard/index.html`` (language chooser), the evaluation page per procedure
    kind in German and English (``dashboard/de/<kind>.html``, ``dashboard/en/<kind>.html``)
    and the shared ``dashboard/static/``."""
    from bench.web import dashboard, i18n
    from bench.web.app import ROLE_LABELS

    env = Environment(
        loader=FileSystemLoader(WEB / "templates"), autoescape=select_autoescape(["html"])
    )
    i18n.setup(env)
    env.globals["url_for"] = lambda _name, path: f"../static/{path}"
    env.globals["role_labels"] = ROLE_LABELS
    env.globals["app_version"] = __version__
    template = env.get_template("dashboard.html")
    names = sorted(kinds.KINDS)
    for kind in names:
        context = dashboard.context(db, kind, report=report)
        context.update(
            static_export=True,
            generated_at=generated_at,
            user=None,
            lang_href={lang: f"../{lang}/{kind}.html" for lang in i18n.LANGS},
        )
        if protocol:
            context["protocol_label"] = protocol
        for lang in i18n.LANGS:
            with i18n.language(lang):
                yield f"dashboard/{lang}/{kind}.html", template.render(**context).encode(), 1
    labels = {k: kinds.KINDS[k].label for k in names}
    index = env.get_template("dashboard_index.html")
    pages: dict[str, list[tuple[str, str]]] = {}
    for lang in i18n.LANGS:
        with i18n.language(lang):
            pages[lang] = [(f"{lang}/{k}.html", i18n.gettext(labels[k])) for k in names]
    html = index.render(
        pages=pages, names=i18n.NAMES, generated_at=generated_at, version=__version__
    )
    yield "dashboard/index.html", html.encode(), 1
    for name in ("app.css", "mark.svg", "favicon.svg"):
        yield f"dashboard/static/{name}", (WEB / "static" / name).read_bytes(), 1


def casefile_files(
    db: Session,
    report: v2.Report,
    order_ids: list[int] | None,
    protocol: str,
    now: datetime,
) -> Iterator[tuple[str, bytes, int]]:
    """``casefiles/<case>.pdf`` for every case with an answer in the report."""
    from weasyprint import HTML  # imported late: loads Pango

    from bench import casefile
    from bench.web import i18n

    env = Environment(
        loader=FileSystemLoader(WEB / "templates"), autoescape=select_autoescape(["html"])
    )
    i18n.setup(env)
    template = env.get_template("pdf/casefile.html")
    cases = {a.case.id: a.case for a in report.answers}
    with casefile.reproducible(now), i18n.language("de"):
        for case in sorted(cases.values(), key=lambda c: (c.decision_date, c.id or 0)):
            items = [a for a in report.answers if a.case.id == case.id]
            context = casefile.casefile_context(db, case, order_ids, items)
            html = template.render(protocol_note=f"Protokoll: {protocol}", **context)
            yield f"casefiles/{casefile.slug(case)}.pdf", HTML(string=html).write_pdf(), 1


def build(
    db: Session,
    raw: bool = False,
    protocol: str = "noch nicht eingefroren",
    now: datetime | None = None,
    order_ids: list[int] | None = None,
) -> bytes:
    """The ZIP as bytes; deterministic for the same data and time. With ``order_ids``
    only these orders count (the study protocol)."""
    now = now or datetime.now(UTC)
    generated_at = now.strftime("%Y-%m-%d %H:%M UTC")
    report = v2.report(db, order_ids)
    files = [
        *data_files(db, raw, order_ids),
        *metric_files(report),
        *dashboard_files(db, report, generated_at, protocol),
        *casefile_files(db, report, order_ids, protocol, now),
    ]
    raw_note = (
        "Die Roh-Antworten (HTTP-Austausch) sind in `data/raw_exchanges.jsonl.gz`."
        if raw
        else "Ohne Roh-Antworten (HTTP-Austausch)."
    )
    raw_en = (
        "The raw answers (HTTP exchanges) are in `data/raw_exchanges.jsonl.gz`."
        if raw
        else "Without raw answers (HTTP exchanges)."
    )
    readme = README.format(
        generated_at=generated_at,
        version=__version__,
        protocol=protocol,
        raw=raw_note,
        raw_en=raw_en,
    ).encode()
    manifest = {
        "generated_at": now.isoformat(),
        "bench_version": __version__,
        "protocol": protocol,
        "orders": order_ids,
        "raw_exchanges": raw,
        "files": {
            name: {"rows": n, "sha256": hashlib.sha256(content).hexdigest()}
            for name, content, n in files
        },
    }
    buf = io.BytesIO()
    stamp = now.timetuple()[:6]
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in [
            ("README.md", readme),
            ("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False).encode()),
            *((n, c) for n, c, _ in files),
        ]:
            info = zipfile.ZipInfo(name, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, content)
    return buf.getvalue()
