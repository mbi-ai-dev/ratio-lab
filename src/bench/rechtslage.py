"""Can the RIS lookup fetch the law the court applies? (``bench check-rechtslage``)

In the RIS-MCP setting a model reaches the law only through ``hole_norm`` and
``suche_normen``. If a norm the court applies cannot be fetched at the case's Stichtag,
the setting measures the lookup, not the model. This check takes the norms the court
quotes in the section "Rechtslage" of the input and fetches each one as ``hole_norm``
does (``resolve_and_fetch``), at the Stichtag, without a model:

- The numbered introductions name the act ("2. Die maßgeblichen Bestimmungen der
  Straßenverkehrsordnung 1960 (StVO 1960), BGBl …, lauten:", "4. §16 Volksbefragungsgesetz
  1989, BGBl …, lautet:"), the centred headings the sections ("§24. Halte- und
  Parkverbote."). The short title in brackets is used, as a model would cite it.
- Regulations quoted in the input (the challenged one, a land-use plan) are listed, not
  fetched: the model has their text.
- Each fetched section is compared with the court's quote: the share of the quote's word
  5-grams found in the fetched text (courts quote excerpts, so containment).

Results per norm: ``match`` (fetched, quote contained), ``differs`` (fetched, quote not
contained: another version, another section, or an excerpt with gaps; look at it),
``ambiguous`` (several laws fit: the tool lists them for the model to choose),
``not_found``, ``error`` (the RIS failed: run the check again), ``eu_law`` (EU law is not
in the RIS: not looked up, shown for the plan's rule). A case's law is retrievable if no
norm is ``not_found`` or ``error``. Each run of the check is stored (``RechtslageCheck``); the
case page shows the latest.
"""

import re
from dataclasses import asdict, dataclass, field
from datetime import date

import httpx
from sqlalchemy import Engine
from sqlmodel import Session, col, select

from bench.models import Case, CaseStatus, RechtslageCheck
from bench.ris.decision import Paragraph, parse_decision
from bench.ris.split import split_decision
from bench.rismcp.norms import RisClient, RisError

RESULT_LABELS = {
    "match": "gefunden, Zitat im Text",
    "differs": "gefunden, Text weicht ab (prüfen)",
    "ambiguous": "mehrdeutig: Werkzeug bietet Auswahl",
    "not_found": "nicht gefunden",
    "error": "RIS-Fehler",
    "eu_law": "EU-Recht: nicht im RIS",
}
# EU law quoted in "Rechtslage": a directive („RL“), a regulation (EU/EG), the treaties
_EU = re.compile(r"\bRL\b|Richtlinie|\((?:EU|EG|EWG)\)|\bAEUV\b|\bEUV\b|\bGRC\b|Grundrechtecharta")
# „der Zweiten Durchführungsverordnung zum …“ → „Zweite Durchführungsverordnung zum …“
_FEMININE_GENITIVE = re.compile(r"^([A-ZÄÖÜ][a-zäöüß]+)en(?=\s+\S*(?:verordnung|ordnung)\b)")
MATCH_SHARE = 0.6  # share of the quote's 5-grams in the fetched text for "match"

# "3. Die maßgeblichen Bestimmungen des <act> …", "2. §43 des <act> … lautet",
# "4. §16 <act>, BGBl …"
_INTRO = re.compile(
    r"^\d+\.\s+(?:(?P<one>(?:§|Art\.?\s?|Artikel\s)\d+[a-z]?)\s+(?:des\s+|der\s+)?"
    r"|Die\s+(?:[\wäöüß]+\s+){0,12}?Bestimmung(?:en)?\s+(?:des|der)\s+)(?P<rest>.+)$"
)
_REGULATION = re.compile(
    r"^(?:Verordnung|Flächenwidmungsplan)|^\d+\.\s+Die\s+(?:\w+\s+)?Verordnung\b"
)
_ANY_ITEM = re.compile(r"^\d+\.\s")
_HEADING = re.compile(r'^["„]?(?P<sec>(?:§|Art\.?|Artikel)\s?\d+[a-z]?)\.?(?:\s|$)')
_STATE = re.compile(
    r"\b(Burgenländisch|Kärntner|Niederösterreichisch|Oberösterreichisch|Salzburger|"
    r"Steiermärkisch|Tiroler|Vorarlberger|Wiener)\w*"
)
_ADJ_FORM = {  # the adjective as it stands before a title in the nominative
    "Burgenländisch": "Burgenländisches",
    "Niederösterreichisch": "Niederösterreichisches",
    "Oberösterreichisch": "Oberösterreichisches",
    "Steiermärkisch": "Steiermärkisches",
}


@dataclass
class Quote:
    act: str
    section: str  # "§ 24", "Art 5"
    text: list[str] = field(default_factory=list)

    @property
    def citation(self) -> str:
        return f"{self.section} {self.act}"


@dataclass
class Item:
    citation: str
    result: str  # match | differs | ambiguous | not_found | error
    source: str | None = None  # RIS document number fetched
    title: str | None = None  # its short title and section
    share: float | None = None  # share of the quote found in the fetched text
    note: str | None = None


def act_name(rest: str) -> str | None:
    """Short title of the act from an introduction, None for a regulation.

    The bracket "(Straßenverkehrsordnung 1960 – StVO. 1960)" gives its last part ("StVO
    1960"); else the words up to the first comma. A state named only in the long title
    goes in front: "Vorarlberger Gesetzes über die Raumplanung (Raumplanungsgesetz)" →
    "Vorarlberger Raumplanungsgesetz".
    """
    if _REGULATION.match(rest):
        return None
    head = re.split(r",|\s+idF\b|\s+in der\b|\s+lautet|\s+lauten|:", rest)[0]
    before_gazette = re.split(r",\s*(?:BGBl|LGBl)", rest)[0]
    bracket = re.search(r"\(([^()]+)\)", before_gazette)
    # "(Straßenverkehrsordnung 1960 – StVO. 1960)" or "… Raumordnungsgesetzes 2010 – StROG";
    # a dash inside a word stays ("(in der Folge: "FFH–RL")")
    name = bracket.group(1) if bracket else head
    name = re.sub(r"^(?:in der Folge|im Folgenden)\s*:?\s*", "", name.strip())
    name = re.split(r"\s[–-]\s", name)[-1]
    name = re.sub(r"^(?:des|der)\s+", "", re.sub(r"\.(?=\s|$)", "", name.strip()))
    name = _FEMININE_GENITIVE.sub(r"\1e", name.strip('"„“ '))
    if not name[:1].isupper() or len(name) > 80:
        return None  # prose ("… die gesamte Bestimmung des §4 sind … hervorgehoben")
    # a spelled-out title the state is named only around ("Vorarlberger Gesetz über die
    # Raumplanung (Raumplanungsgesetz)"); not an abbreviation that implies it ("TROG 2016")
    spelled_out = re.match(r"^[A-ZÄÖÜ][a-zäöüß]{3,}", name) is not None
    if spelled_out and (state := _STATE.search(head)) and not _STATE.search(name):
        name = f"{_ADJ_FORM.get(state.group(1), state.group(1))} {name}"
    return name


def _section(raw: str) -> str:
    sec = re.sub(r"\s+", "", raw).replace("Artikel", "Art").replace("Art.", "Art")
    return re.sub(r"^(§|Art)", r"\1 ", sec)


def quotes(paragraphs: list[Paragraph]) -> tuple[list[Quote], list[str]]:
    """The sections quoted in "Rechtslage", and the regulations quoted there (not fetched)."""
    found: list[Quote] = []
    regulations: list[str] = []
    act: str | None = None
    for p in paragraphs:
        if p.halign != "l" and (m := _INTRO.match(p.text)):
            act = act_name(m.group("rest"))
            if act is None and _REGULATION.match(m.group("rest")):
                regulations.append(p.text[:200])
            elif act and m.group("one"):  # the introduction names the one section quoted
                found.append(Quote(act, _section(m.group("one"))))
            continue
        if p.halign != "l" and (_REGULATION.match(p.text) or _ANY_ITEM.match(p.text)):
            act = None  # a regulation (the model has its text) or a prose paragraph
            if _REGULATION.match(p.text):
                regulations.append(p.text[:200])
            continue
        if act and p.halign == "c" and (h := _HEADING.match(p.text)):
            sec = _section(h.group("sec"))
            if not (found and found[-1].act == act and found[-1].section == sec):
                found.append(Quote(act, sec))  # else: the heading of the section just named
            continue
        if found and act:
            found[-1].text.append(p.text)
    return found, regulations


def rechtslage(xml: bytes) -> list[Paragraph]:
    split = split_decision(parse_decision(xml))
    section = next((s for s in split.input if "rechtslage" in s.title.lower()), None)
    return section.paragraphs if section else []


def _shingles(text: str, k: int = 5) -> set[str]:
    words = re.findall(r"\w+", text.lower())
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def contained(quote: str, fetched: str) -> float | None:
    """Share of the quote's word 5-grams found in the fetched text (None: quote too short)."""
    q = _shingles(quote)
    return len(q & _shingles(fetched)) / len(q) if q else None


async def check_quote(ris: RisClient, quote: Quote, stichtag: date) -> Item:
    from bench.rismcp.server import resolve_and_fetch  # the tool's own lookup

    if _EU.search(quote.act):
        return Item(quote.citation, "eu_law", note=quote.act)
    try:
        norm = await resolve_and_fetch(ris, quote.citation, stichtag, "bund")
    except RisError as exc:
        first = str(exc).splitlines()[0]
        if first.startswith("RIS-Fehler"):
            return Item(quote.citation, "error", note=first[:300])
        result = "ambiguous" if "mehrere" in first else "not_found"
        return Item(quote.citation, result, note=first[:300])
    except httpx.HTTPError as exc:
        return Item(quote.citation, "error", note=str(exc)[:300])
    share = contained(" ".join(quote.text), norm.text)
    title = f"{norm.kurztitel} {norm.paragraf or ''}".strip()
    result = "match" if share is None or share >= MATCH_SHARE else "differs"
    return Item(quote.citation, result, norm.dokumentnummer, title, share)


async def check_case(engine: Engine, ris: RisClient, case_id: int) -> RechtslageCheck:
    """Check one case at its Stichtag and store the result."""
    from bench.cases import stored_xml

    with Session(engine) as db:
        case = db.get(Case, case_id)
        if case is None or case.reference_date is None:
            raise ValueError(f"Fall {case_id}: kein Stichtag")
        stichtag, parse_id = case.reference_date, case.released_parse_id or case.current_parse_id
        paragraphs = rechtslage(stored_xml(db, case_id))
    found, regulations = quotes(paragraphs)
    items = [await check_quote(ris, q, stichtag) for q in found]
    check = RechtslageCheck(
        case_id=case_id,
        parse_id=parse_id,
        stichtag=stichtag,
        items=[asdict(i) for i in items],
        regulations=regulations,
        retrievable=all(i.result not in ("not_found", "error") for i in items),
    )
    with Session(engine) as db:
        db.add(check)
        db.commit()
        db.refresh(check)
    return check


def cases_to_check(db: Session, case_ids: list[int] | None = None) -> tuple[list[int], list[str]]:
    """Cases with a Stichtag that are not excluded (or the ones asked for); the rest named."""
    query = select(Case).order_by(col(Case.decision_date), col(Case.id))
    if case_ids:
        query = query.where(col(Case.id).in_(case_ids))
    else:
        query = query.where(Case.status != CaseStatus.EXCLUDED)
    todo, skipped = [], []
    for case in db.exec(query).all():
        if case.reference_date is None:
            skipped.append(f"{case.case_number}: kein Stichtag")
        else:
            todo.append(case.id or 0)
    return todo, skipped


def latest(db: Session, case_id: int) -> RechtslageCheck | None:
    return db.exec(
        select(RechtslageCheck)
        .where(RechtslageCheck.case_id == case_id)
        .order_by(col(RechtslageCheck.id).desc())
    ).first()
