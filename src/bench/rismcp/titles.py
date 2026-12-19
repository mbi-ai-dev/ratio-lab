"""How the VfGH cites a law, resolved to RIS documents: state prefixes, short forms
(„JagdG“), the genitive, and the pick among hits. Used by ris-mcp (``hole_norm``) and the
citation check; the law index narrows a name to its laws.
"""

import re
from collections.abc import Callable
from datetime import date

from bench.rismcp.lawindex import Law, LawIndex
from bench.rismcp.norms import NormHit, RisClient

STATE_PREFIX = {
    "Bgld": "burgenland",
    "Ktn": "kaernten",
    "NÖ": "niederoesterreich",
    "Nö": "niederoesterreich",
    "OÖ": "oberoesterreich",
    "Oö": "oberoesterreich",
    "Sbg": "salzburg",
    "Stmk": "steiermark",
    "Tir": "tirol",
    "Vlbg": "vorarlberg",
    "Wr": "wien",
    "W": "wien",
}
STATES = frozenset(STATE_PREFIX.values())  # the scopes of state law, as normalize_scope gives them
# VfGH short forms that are not RIS titles or abbreviations
SHORT_FORMS = {
    "GdO": "Gemeindeordnung",
    "GemO": "Gemeindeordnung",
    "RaumOG": "Raumordnungsgesetz",
    "ROG": "Raumordnungsgesetz",
    "BauO": "Bauordnung",
}
_REGULATION = re.compile(
    r"\b\w*[a-zäöüß]{3}(?:V|VO)\b|Verordnung|verordnung\b|plan\b|Plan\b|Entwicklungskonzept|"
    r"\s(?:des|der|vom)\s|kundgemacht|\bidF\b"
)
# a state's adjective in front of the title („Vorarlberger Raumplanungsgesetz“), which the
# RIS title often lacks („Raumplanungsgesetz“ among the laws of Vorarlberg)
_STATE_ADJECTIVE = re.compile(
    r"^(?:Burgenländisch|Kärntner|Niederösterreichisch|Oberösterreichisch|Salzburger|"
    r"Steiermärkisch|Tiroler|Vorarlberger|Wiener)(?:e|es|en|er)?\s+(?=\S)"
)
_STATUTE_WORD = re.compile(r"^(.*[a-zäöüß]{3})(OG|G|O)$")  # „Landes-StraßenverwaltungsG“

_GENITIVE_NOUN = re.compile(r"(gesetz|gesetzbuch|recht|vertrag|statut|abkommen)es\b", re.I)
_GENITIVE_ADJ = re.compile(r"\b([A-ZÄÖÜ][a-zäöüß]+)en\b")  # „Allgemeinen“ → „Allgemeines“


def nominative(statute: str) -> str:
    """„Tiroler Jagdgesetzes 2004“ → „Tiroler Jagdgesetz 2004“; unchanged if not genitive."""
    noun = _GENITIVE_NOUN.sub(r"\1", statute)
    if noun == statute:
        return statute
    return _GENITIVE_ADJ.sub(r"\1es", noun)


_ORDINALS = (
    "Erste", "Zweite", "Dritte", "Vierte", "Fünfte",
    "Sechste", "Siebente", "Achte", "Neunte", "Zehnte",
)  # fmt: skip
# „2. DV zum TJG 2004“, „Zweite DVO zum …“, „2. Durchführungsverordnung zum …“
_NUMBERED_REGULATION = re.compile(
    r"^(?:(?P<num>10|[1-9])\.|(?P<word>Erste|Zweite|Dritte|Vierte|Fünfte|Sechste|Siebente|"
    r"Siebte|Achte|Neunte|Zehnte)n?)\s*(?:DVO?|DurchführungsVO|Durchführungsverordnung)\b"
)


def spell_out_regulation(statute: str) -> str:
    """„2. DV zum TJG 2004“ → „Zweite Durchführungsverordnung zum TJG 2004“, the form of the
    RIS title („…, Zweite Durchführungsverordnung“); unchanged otherwise."""
    m = _NUMBERED_REGULATION.match(statute)
    if m is None:
        return statute
    word = _ORDINALS[int(m["num"]) - 1] if m["num"] else m["word"]
    word = "Siebente" if word == "Siebte" else word
    return f"{word} Durchführungsverordnung{statute[m.end() :]}"


def without_state_adjective(statute: str) -> str | None:
    """„Vorarlberger Raumplanungsgesetz“ → „Raumplanungsgesetz“; None without the adjective.

    Only for a search among the laws of that state: the name without the adjective could
    match another state's law or a federal one.
    """
    stripped = _STATE_ADJECTIVE.sub("", statute, count=1)
    return stripped if stripped != statute else None


def title_candidates(statute: str) -> list[str]:
    """The statute as cited, then with VfGH short forms spelled out („JagdG“ → „Jagdgesetz“),
    then in the nominative if it was cited in the genitive („des Tiroler Jagdgesetzes“)."""
    words = []
    for word in statute.split():
        if word in SHORT_FORMS:
            word = SHORT_FORMS[word]
        elif m := _STATUTE_WORD.match(word):
            stem, suffix = m.groups()
            word = stem + {"G": "gesetz", "OG": "ordnungsgesetz", "O": "ordnung"}[suffix]
        words.append(word)
    expanded = " ".join(words)
    out = [statute] if expanded == statute else [statute, expanded]
    return out + [n for n in (nominative(t) for t in out) if n not in out]


def _squash(s: str | None) -> str:
    return re.sub(r"[\s.]+", "", (s or "").lower())


def pick(hits: list[NormHit], title: str, label: str) -> list[NormHit]:
    """Hits of the cited section, narrowed to one statute where the choice is clear."""
    exact = [h for h in hits if _squash(h.paragraf) == _squash(label)]
    by_law: dict[str, NormHit] = {}
    for h in exact:
        by_law.setdefault(h.gesetzesnummer or h.dokumentnummer, h)
    found = list(by_law.values())
    if len(found) <= 1:
        return found
    same = [h for h in found if _squash(h.abkuerzung) == _squash(title)]
    if same:
        return same
    statutes = [h for h in found if "verordnung" not in h.kurztitel.lower()]
    return statutes or found


MAX_INDEXED_LAWS = 9  # laws of one name looked up (an abbreviation shared by the states)


async def indexed(
    ris: RisClient,
    statute: str,
    scope: str,
    stichtag: date | None,
    *,
    paragraf: str,
    typ: str,
    label: str,
    order: Callable[[list[NormHit]], list[NormHit]] | None = None,
) -> list[NormHit]:
    """The cited section in the laws the index knows under that name, one hit per law;
    empty without an index or if it does not know the name (then the title search decides).

    ``scope``: „bund“, a state, or „laender“. ``stichtag`` None: every version (``order``
    then puts the wanted version first).
    """
    index: LawIndex | None = getattr(ris, "law_index", None)  # test doubles have none
    if index is None:
        return []
    laws: list[Law] = next(
        (
            found
            for name in title_candidates(statute)
            if (found := index.lookup(name, scope, stichtag))
        ),
        [],
    )
    out: list[NormHit] = []
    for law in laws[:MAX_INDEXED_LAWS]:
        _, hits = await ris.search_sections(
            law.scope, stichtag, paragraf=paragraf, abschnitt_typ=typ, gesetzesnummer=law.nummer
        )
        out += pick(order(hits) if order else hits, law.nummer, label)[:1]
    return out


_VERSION_BLOCK = re.compile(r"(?:^|\n)Kundmachungsorgan\n\n([^\n]+)")
_IN_FORCE_BLOCK = re.compile(r"(?:^|\n)Inkrafttretensdatum\n\n([^\n]+)")


def version_of(text: str | None) -> str | None:
    """The version of a fetched norm, as the RIS states it, e.g. "LGBl.Nr. 41/2004 zuletzt
    geändert durch LGBl.Nr. 17/2026 · in Kraft seit 01.04.2026". For the review: compare
    with the "idF" in the decision's Rechtslage. None if the text has no such blocks."""
    if not text:
        return None
    version = _VERSION_BLOCK.search(text)
    in_force = _IN_FORCE_BLOCK.search(text)
    parts = [version.group(1).strip()] if version else []
    if in_force:
        parts.append(f"in Kraft seit {in_force.group(1).strip()}")
    return " · ".join(parts) or None
