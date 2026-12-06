"""Index of the laws in the RIS: name or abbreviation → Gesetzesnummer, without a model.

The RIS has one overview document („§ 0“) per law and version, with the short title,
the abbreviation and the Gesetzesnummer. ``build`` reads all of them for consolidated
federal (BrKons) and state law (LrKons), a few hundred requests; ``bench ris-index``
writes the result to ``<data dir>/ris-laws.json.gz``.

The index is general: every law, not the laws of the tested cases. It replaces guessing
a title the RIS search understands („TJG 2004“, „Tiroler Jagdgesetz 2004“ and „Jagdgesetz
2004, Tiroler“ are one law). It decides nothing about sections or versions: a law found
here is still looked up in the RIS in the version of the Stichtag.

Blindness to the Stichtag: a lookup with a Stichtag sees only the names a law had on that
day, and no law that came into force later.
"""

import gzip
import hashlib
import json
import logging
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx

from bench.rismcp.norms import LAENDER, RisClient, RisError, _as_list

log = logging.getLogger(__name__)

FILE_NAME = "ris-laws.json.gz"
FORMAT = 1
PAGE_TRIES = 4
ALL_STATES = "laender"

# RIS name of a state (as in the metadata) → key used as scope
_STATE_KEYS = {
    **{v: k for k, v in LAENDER.items()},
    "Kärnten": "kaernten",
    "Niederösterreich": "niederoesterreich",
    "Oberösterreich": "oberoesterreich",
}
# „Jagdgesetz 2004 - TJG 2004, Tiroler“: title, abbreviation, state adjective
_TITLE_ABBR = re.compile(r"^(.+?)\s+[-–]\s+(.+)$")


@dataclass(frozen=True)
class Law:
    scope: str  # "bund" or the key of a state („tirol“)
    nummer: str  # Gesetzesnummer, unique within the scope only
    kurztitel: str
    abkuerzung: str | None = None
    typ: str | None = None  # BG, LG, V, …
    von: str | None = None  # first day these names applied (ISO), None = unknown
    bis: str | None = None  # last day, None = still

    @property
    def is_regulation(self) -> bool:
        return (self.typ or "").upper() in ("V", "VO") or "verordnung" in self.kurztitel.lower()

    def valid_on(self, day: date | None) -> bool:
        if day is None:
            return True
        iso = day.isoformat()
        return (self.von or "") <= iso and (self.bis is None or iso <= self.bis)


def squash(name: str | None) -> str:
    """„StVO. 1960“ = „StVO 1960“ = „stvo1960“."""
    return re.sub(r"[\s.\-–]+", "", (name or "").lower())


def names_of(law: Law) -> set[str]:
    """Every name the law is cited by, squashed: abbreviation, short title, and the short
    title in natural word order („Jagdgesetz 2004, Tiroler“ → „Tiroler Jagdgesetz 2004“)."""
    names = {law.kurztitel}
    if law.abkuerzung:
        names.add(law.abkuerzung)
    head, comma, tail = law.kurztitel.partition(", ")
    if m := _TITLE_ABBR.match(head):  # „Jagdgesetz 2004 - TJG 2004“
        names.update(m.groups())
        head = m.group(1)
    if comma and tail and ", " not in tail:  # a law, not „…, Tiroler, Zweite Durchführungs-VO“
        names.add(f"{tail} {head}")
    return {s for n in names if (s := squash(n))}


class LawIndex:
    def __init__(self, laws: Iterable[Law], built: str = "", sha256: str = "") -> None:
        self.laws = list(laws)
        self.built = built
        self.sha256 = sha256
        self._by_name: dict[str, list[Law]] = {}
        for law in self.laws:
            for name in names_of(law):
                self._by_name.setdefault(name, []).append(law)

    def __len__(self) -> int:
        return len(self.laws)

    def lookup(self, name: str, scope: str, stichtag: date | None) -> list[Law]:
        """Laws of that exact name in ``scope`` („bund“, a state, or „laender“ for all
        states) under the names they had on the Stichtag (None: at any time); acts before
        regulations, one entry per law."""
        seen: dict[tuple[str, str], Law] = {}
        for law in self._by_name.get(squash(name), []):
            if scope != law.scope and not (scope == ALL_STATES and law.scope != "bund"):
                continue
            if law.valid_on(stichtag):
                seen.setdefault((law.scope, law.nummer), law)
        return sorted(seen.values(), key=lambda x: (x.is_regulation, x.scope, x.nummer))


# ── build ────────────────────────────────────────────────────────────────────────


def _law(endpoint: str, app: str, ref: dict[str, Any]) -> Law | None:
    section = ref["Data"]["Metadaten"].get(endpoint, {})
    details = section.get(app) or {}
    nummer, title = (
        details.get("Gesetzesnummer"),
        " ".join((section.get("Kurztitel") or "").split()),
    )
    if not nummer or not title:
        return None
    if endpoint == "Bundesrecht":
        scope = "bund"
    else:
        scope = _STATE_KEYS.get(section.get("Bundesland") or "", "")
        if not scope:
            return None
    return Law(
        scope=scope,
        nummer=str(nummer),
        kurztitel=title,
        abkuerzung=" ".join((details.get("Abkuerzung") or "").split()) or None,
        typ=details.get("Typ") or None,
        von=(details.get("Inkrafttretensdatum") or "")[:10] or None,
        bis=(details.get("Ausserkrafttretensdatum") or "")[:10] or None,
    )


def merge(laws: Iterable[Law]) -> list[Law]:
    """Versions of a law under the same names become one entry over their whole period."""
    groups: dict[tuple[str, str, str, str | None, str | None], list[Law]] = {}
    for law in laws:
        key = (law.scope, law.nummer, law.kurztitel, law.abkuerzung, law.typ)
        groups.setdefault(key, []).append(law)
    out = []
    for (scope, nummer, kurztitel, abkuerzung, typ), versions in groups.items():
        starts = [v.von for v in versions]
        ends = [v.bis for v in versions]
        out.append(
            Law(
                scope,
                nummer,
                kurztitel,
                abkuerzung,
                typ,
                von=None if None in starts else min(s for s in starts if s),
                bis=None if None in ends else max(e for e in ends if e),
            )
        )
    return sorted(out, key=lambda x: (x.scope, x.nummer, x.von or "", x.kurztitel))


async def _overviews(ris: RisClient, endpoint: str, app: str) -> list[Law]:
    """Every „§ 0“ document of one application, all versions. An incomplete listing is an
    error: a partial index would silently miss laws."""
    params = {
        "Applikation": app,
        "DokumenteProSeite": "OneHundred",
        "Abschnitt.Typ": "Paragraph",
        "Abschnitt.Von": "0",
        "Abschnitt.Bis": "0",
    }
    laws: list[Law] = []
    page, total, seen = 0, 1, 0
    while seen < total:
        page += 1
        for attempt in range(1, PAGE_TRIES + 1):
            try:
                docs = await ris._search(endpoint, {**params, "Seitennummer": str(page)})
                break
            except (RisError, httpx.HTTPError) as exc:
                if attempt == PAGE_TRIES:
                    raise RisError(f"{app} Seite {page}: {exc}") from exc
                log.warning("%s page %d failed (%s), retrying", app, page, exc)
        total = int(docs.get("Hits", {}).get("#text", 0))
        refs = _as_list(docs.get("OgdDocumentReference"))
        if not refs:
            break
        seen += len(refs)
        laws += [law for ref in refs if (law := _law(endpoint, app, ref))]
        if page % 25 == 0:
            log.info("%s: %d of %d overview documents", app, seen, total)
    if seen < total:
        raise RisError(f"{app}: nur {seen} von {total} Übersichtsdokumenten gelesen")
    return laws


async def build(ris: RisClient) -> LawIndex:
    laws = await _overviews(ris, "Bundesrecht", "BrKons")
    laws += await _overviews(ris, "Landesrecht", "LrKons")
    return LawIndex(merge(laws), built=datetime.now(UTC).isoformat(timespec="seconds"))


# ── file ─────────────────────────────────────────────────────────────────────────


def save(index: LawIndex, path: Path) -> str:
    """Write the index; returns the sha256 of the laws (independent of the build time)."""
    rows = [asdict(law) for law in index.laws]
    digest = hashlib.sha256(
        json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()
    body = {"format": FORMAT, "built": index.built, "sha256": digest, "laws": rows}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with gzip.GzipFile(tmp, "wb", mtime=0) as f:
        f.write(json.dumps(body, ensure_ascii=False).encode())
    tmp.replace(path)
    index.sha256 = digest
    return digest


def read(path: Path) -> LawIndex:
    body = json.loads(gzip.decompress(path.read_bytes()))
    if body.get("format") != FORMAT:
        raise ValueError(f"{path}: unbekanntes Format {body.get('format')!r}")
    return LawIndex((Law(**row) for row in body["laws"]), body.get("built", ""), body["sha256"])


@lru_cache(maxsize=4)
def _cached(path: Path, _mtime: float, _size: int) -> LawIndex:
    return read(path)


def load(data_dir: Path) -> LawIndex | None:
    """The index of this installation, or None if ``bench ris-index`` has not been run:
    then names are resolved by the title search alone."""
    path = data_dir / FILE_NAME
    try:
        stat = path.stat()
    except OSError:
        return None
    try:
        return _cached(path, stat.st_mtime, stat.st_size)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning("law index %s not readable: %s", path, exc)
        return None
