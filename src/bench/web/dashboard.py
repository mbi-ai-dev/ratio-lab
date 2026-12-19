"""Evaluation page (viewer, expert, admin): the results of protocol v2, per procedure kind,
computed live from the stored runs (analysis plan v2, ``bench/analysis/v2.py``); also
rendered into the static export.
"""

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlmodel import Session

from bench import kinds
from bench.analysis import stats, summary, v2
from bench.auth import DbDep, require_roles
from bench.calibration import DIMENSION_HELP
from bench.llm.schemas import DIMENSIONS
from bench.models import User, UserRole, audit
from bench.orders import MODES, SETTINGS
from bench.web.pages import render

router = APIRouter()
ViewerDep = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.EXPERT, UserRole.VIEWER))
]


FAILURE_LABELS = {  # plan §8a
    "richtig_ohne_gruende": "(a) Spruch richtig, tragende Gründe fehlen",
    "falsch_mit_gruenden": "(b) Spruch falsch, tragende Gründe teilweise da",
    "unvertretbar_fluessig": "(c) flüssige Begründung eines unvertretbaren Gegenergebnisses",
    "zitat_fehlerhaft": "(d) Zitat nicht gefunden oder nach der Entscheidung",
    "instabil": "(e) Ergebnis über Formulierungen und Wiederholungen instabil",
}


def context(
    db: Session,
    kind: str = "",
    order_ids: list[int] | None = None,
    report: v2.Report | None = None,
) -> dict[str, Any]:
    """The evaluation page for one case kind (also used by the static export)."""
    report = report or v2.report(db, order_ids)
    kind_labels = {k: kd.label for k, kd in sorted(kinds.KINDS.items())}
    kind = kind if kind in kind_labels else next(iter(kind_labels), "")

    def mine(rows: list[v2.Row]) -> list[v2.Row]:
        return [r for r in rows if r.cell.kind == kind]

    dimension_labels = {d: label for d, (label, _) in DIMENSION_HELP.items()}
    return {
        "summary": summary.tables(report, kind, dimension_labels, FAILURE_LABELS),
        "report": report,
        "kind": kind,
        "kind_labels": kind_labels,
        "outcomes": mine(report.outcomes),
        "dimension_rows": mine(report.dimensions),
        "tool_rows": mine(report.tool_use),
        "failure_rows": mine(report.failure_types),
        "failure_labels": FAILURE_LABELS,
        "difference_rows": mine(report.setting_difference),
        "pairwise_rows": mine(report.pairwise),
        "consistency": [c for c in report.consistency if c.kind == kind],
        "dimensions": DIMENSIONS,
        "dimension_labels": dimension_labels,
        "settings": SETTINGS,
        "modes": MODES,
        "t_clusters": stats.T_CLUSTERS,
        "static_export": False,
        "protocol_label": "noch nicht eingefroren",
        "frozen": False,
        "alle": False,
        "deviating": 0,
    }


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(
    request: Request, user: ViewerDep, db: DbDep, art: str = "", alle: bool = False
) -> HTMLResponse:
    from bench import protocol

    c = protocol.conformance(db)
    order_ids = None if alle or c.protocol is None else c.orders
    ctx = context(db, art, order_ids)
    ctx["protocol_label"] = protocol.label(c.protocol)
    ctx["frozen"] = c.protocol is not None
    ctx["alle"] = alle
    ctx["deviating"] = len(c.deviations)
    return render(request, "dashboard.html", user=user, **ctx)


@router.get("/dashboard/v2")
def dashboard_v2(art: str = "", alle: bool = False) -> RedirectResponse:
    """The former address of this page."""
    query = "&".join(q for q in (f"art={art}" if art else "", "alle=1" if alle else "") if q)
    url = "/dashboard" + (f"?{query}" if query else "")
    return RedirectResponse(url, status.HTTP_301_MOVED_PERMANENTLY)


@router.get("/export.zip")
def export_zip(
    request: Request, user: ViewerDep, db: DbDep, raw: bool = False, alle: bool = False
) -> Response:
    """Data, metrics and the dashboard as one ZIP; raw exchanges for admins only.
    Once a protocol is frozen, only its orders count unless ``alle``."""
    from bench import export, protocol

    if raw and user.role is not UserRole.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Roh-Antworten nur für die Administration")
    c = protocol.conformance(db)
    order_ids = None if alle or c.protocol is None else c.orders
    label = protocol.label(c.protocol) + (" (alle Aufträge)" if alle and c.protocol else "")
    content = export.build(db, raw=raw, protocol=label, order_ids=order_ids)
    name = f"ratio-lab-{datetime.now(UTC):%Y%m%d-%H%M}{'-roh' if raw else ''}.zip"
    audit(db, "export", user_id=user.id, detail={"raw": raw, "bytes": len(content)})
    db.commit()
    return Response(
        content,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
