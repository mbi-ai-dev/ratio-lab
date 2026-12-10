"""Sheets to print and fill in by hand, as PDF (WeasyPrint).

Every page a person rates or reads for an overview has one: reference reasons (input and
steering first, the considerations after), the second annotator's sheet, a calibration
answer, the prompts. Several items give one combined PDF. The footer carries the case
number, the protocol version with the start of its hash, and the page number.

``?html=1`` returns the HTML that goes into the PDF (preview, tests).
"""

import re
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse, Response
from sqlmodel import Session

from bench import protocol
from bench.web.i18n import _


def filename(prefix: str, case_number: str = "") -> str:
    """``prefix-v-12-2024.pdf``: ASCII only, safe in a header and on any disk."""
    slug = re.sub(r"[^a-z0-9]+", "-", case_number.lower()).strip("-")
    return f"{prefix}-{slug}.pdf" if slug else f"{prefix}.pdf"


def protocol_note(db: Session) -> str:
    _study, version = protocol.latest(db)
    if version is None:
        return _("Protokoll noch nicht eingefroren")
    return f"{_('Protokoll')} {version.tag} · {version.sha256[:12]}"


def respond(
    request: Request, db: Session, template: str, filename: str, **context: Any
) -> Response:
    templates = request.app.state.templates
    html = templates.get_template(template).render(
        request=request, protocol_note=protocol_note(db), **context
    )
    if request.query_params.get("html", "").lower() in {"1", "true", "yes"}:
        return HTMLResponse(html)
    from weasyprint import HTML  # imported late: loads Pango

    pdf = HTML(string=html).write_pdf()  # all styles inline: nothing is fetched
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )
