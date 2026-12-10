"""Knowledge acquisition in setting C: what the model looked up in the RIS.

Per run, from the stored tool calls (``Run.tool_calls``): the steps in words, the norm and
version each fetch returned, whether the tool warned that a version was not in force on
the Stichtag, and whether the answer cites the fetched document (from its citation
checks). A norm is identified by short title and section as the RIS states them (blocks
"Kurztitel" and "§/Artikel/Anlage").
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from bench.models import CitationCheck, Run
from bench.rismcp.titles import version_of

_SOURCE = re.compile(r"^(?:ACHTUNG:[^\n]*\n\n)?Quelle: (\S+)", re.M)
_DOCNR = re.compile(r"/([A-Z]+\d+[A-Z0-9_]*)/[^/]+$")
_OUTDATED = re.compile(r"^ACHTUNG: Diese Fassung galt")
_TITLE = re.compile(r"(?:^|\n)Kurztitel\n\n([^\n]+)")
_SECTION = re.compile(r"(?:^|\n)§/Artikel/Anlage\n\n([^\n]+)")

Key = tuple[str, str]  # squashed short title, squashed section


def _squash(s: str | None) -> str:
    return re.sub(r"[\s.]+", "", (s or "").lower())


def key_of(title: str | None, section: str | None) -> Key | None:
    if not title:
        return None
    return _squash(title), _squash(section)


def label_of(title: str | None, section: str | None) -> str:
    return " ".join(p for p in (section, title) if p) or "?"


@dataclass
class Step:
    nr: int
    tool: str
    query: str  # what the model asked for, in words
    state: str  # ok | error | limit
    result: str | None
    document_number: str | None = None
    url: str | None = None
    norm: str | None = None  # "§ 43 Straßenverkehrsordnung 1960"
    version: str | None = None
    outdated: bool = False  # the tool warned: not in force on the Stichtag
    cited: bool = False  # the answer cites this document
    summary: str | None = None  # a search's first line: "12 Treffer …" / "Keine Treffer …"
    key: Key | None = None


@dataclass
class Trajectory:
    steps: list[Step]

    @property
    def calls(self) -> int:
        return len(self.steps)

    @property
    def cut_off(self) -> int:
        return sum(s.state == "limit" for s in self.steps)


def _query(call: dict[str, Any]) -> str:
    args = call.get("args") or {}
    if call.get("name") == "suche_normen":
        where = args.get("geltungsbereich") or "bund"
        return f"Suche „{args.get('suchbegriff', '')}“ ({where})"
    if call.get("name") == "hole_norm":
        teil = args.get("teil")
        part = f", Teil {teil}" if teil and teil != 1 else ""
        return f"Norm abrufen: {args.get('dokument_oder_paragraf', '')}{part}"
    return f"{call.get('name')}({', '.join(f'{k}={v!r}' for k, v in args.items())})"


def trajectory(run: Run, checks: Iterable[CitationCheck] = ()) -> Trajectory:
    """The run's tool calls as steps, matched against the answer's citations."""
    cited_docs = {c.source for c in checks if c.source}
    cited_keys = {
        k
        for c in checks
        if c.excerpt and (k := key_of(_first(_TITLE, c.excerpt), _first(_SECTION, c.excerpt)))
    }
    keys_by_doc: dict[str, Key] = {}
    steps = []
    for nr, call in enumerate(run.tool_calls or [], 1):
        result = call.get("result")
        state = "limit" if result is None else "error" if call.get("error") else "ok"
        step = Step(nr, str(call.get("name")), _query(call), state, result)
        if call.get("name") == "suche_normen" and state == "ok" and result:
            step.summary = result.split("\n", 1)[0].rstrip(":")
        if call.get("name") == "hole_norm" and state == "ok" and result:
            src = _SOURCE.search(result)
            if src:
                step.url = src.group(1)
                doc = _DOCNR.search(step.url)
                step.document_number = doc.group(1) if doc else None
            step.outdated = bool(_OUTDATED.match(result))
            title, section = _first(_TITLE, result), _first(_SECTION, result)
            key = step.key = key_of(title, section)
            if key is None and step.document_number:  # a later part of a long document
                key = step.key = keys_by_doc.get(step.document_number)
            elif key is not None and step.document_number:
                keys_by_doc[step.document_number] = key
            if title:
                step.norm = label_of(title, section)
            step.version = version_of(result)
            step.cited = step.document_number in cited_docs or (
                key is not None and key in cited_keys
            )
        steps.append(step)
    return Trajectory(steps)


def _first(pattern: re.Pattern[str], text: str) -> str | None:
    m = pattern.search(text)
    return m.group(1).strip() if m else None
