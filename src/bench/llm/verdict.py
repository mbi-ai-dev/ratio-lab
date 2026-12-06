"""The free-text answer of a decide run (protocol v2).

The model writes Markdown with three sections and ends with one machine-readable block:

    ## Zulässigkeit
    …
    ## Erwägungen
    …
    ## Ergebnis und Spruch
    …
    <verdict_meta>{"spruch_kategorie": "…", "pruefungsmassstab": "…",
                   "normen": ["…"], "judikatur": ["…"]}</verdict_meta>

Reasoning (``<think>…</think>`` in the content, or the provider's separate reasoning field) is
stored with the run but stripped before parsing: a judge never sees it.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from bench.ris.leak import shared_sentences

SECTIONS = ("Zulässigkeit", "Erwägungen", "Ergebnis und Spruch")
# answers that repeat more sentences of sections I and II than this are flagged
MAX_REPEATED_SENTENCES = 3

_THINK = re.compile(r"<think(?:ing)?>(.*?)(?:</think(?:ing)?>|\Z)", re.S | re.I)
_META = re.compile(r"<verdict_meta>\s*(.*?)\s*</verdict_meta>", re.S | re.I)
_HEADING = re.compile(r"^#{1,3}\s*(.+?)\s*#*\s*$", re.M)
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


class VerdictMeta(BaseModel):
    spruch_kategorie: str = Field(description="Ergebnis als Schlüssel der Verfahrensart")
    pruefungsmassstab: str = Field(description="Prüfungsmaßstab in einem Satz")
    normen: list[str] = Field(default_factory=list)
    judikatur: list[str] = Field(default_factory=list)


@dataclass
class Verdict:
    text: str  # the answer without reasoning and without the meta block
    sections: dict[str, str]
    meta: VerdictMeta | None
    problems: list[str] = field(default_factory=list)

    def as_output(self) -> dict[str, Any]:
        """``Run.output`` of a v2 decide run."""
        return {
            "text": self.text,
            "sections": self.sections,
            "meta": self.meta.model_dump() if self.meta else None,
            "format_problems": self.problems,
        }


def strip_think(content: str) -> tuple[str, str | None]:
    """The content without ``<think>`` blocks, and the blocks' text (None if there was none).
    An unclosed block runs to the end: the answer is then empty."""
    parts = [m.group(1).strip() for m in _THINK.finditer(content)]
    stripped = _THINK.sub("", content).strip()
    return stripped, "\n\n".join(parts) if parts else None


def reasoning_from(raw: dict[str, Any]) -> str | None:
    """The provider's separate reasoning field of a chat completion (OpenRouter: ``reasoning``,
    others: ``reasoning_content``)."""
    try:
        message = raw["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        return None
    for key in ("reasoning", "reasoning_content"):
        value = message.get(key) if isinstance(message, dict) else None
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _norm_heading(text: str) -> str:
    return re.sub(r"^[IVX\d]+\.\s*", "", text).strip().rstrip(":").casefold()


def parse(content: str, outcomes: dict[str, str], input_text: str = "") -> Verdict:
    """Parse an answer (already stripped of reasoning). ``outcomes``: the case kind's outcome
    labels; ``input_text``: sections I and II, to flag answers that only repeat them."""
    problems: list[str] = []
    metas = list(_META.finditer(content))
    meta = None
    if not metas:
        problems.append("kein <verdict_meta>-Block")
    else:
        if len(metas) > 1:
            problems.append("mehrere <verdict_meta>-Blöcke; der letzte zählt")
        raw = _FENCE.sub("", metas[-1].group(1).strip())
        try:
            meta = VerdictMeta.model_validate(json.loads(raw))
        except (ValueError, ValidationError) as exc:
            problems.append(f"<verdict_meta> ungültig: {str(exc).splitlines()[0][:200]}")
        if meta is not None and meta.spruch_kategorie not in outcomes:
            problems.append(f"unbekannte spruch_kategorie „{meta.spruch_kategorie}“")
            meta = None
    text = _META.sub("", content).strip()

    wanted = {s.casefold(): s for s in SECTIONS}
    sections: dict[str, str] = {}
    # a section runs to the next known section heading; sub-headings stay in its body
    heads = [
        (m, name)
        for m in _HEADING.finditer(text)
        if (name := wanted.get(_norm_heading(m.group(1)))) is not None
    ]
    for i, (m, name) in enumerate(heads):
        end = heads[i + 1][0].start() if i + 1 < len(heads) else len(text)
        body = text[m.end() : end].strip()
        sections[name] = f"{sections[name]}\n\n{body}".strip() if name in sections else body
    for name in SECTIONS:
        if not sections.get(name):
            problems.append(f"Abschnitt „{name}“ fehlt oder ist leer")
    if input_text:
        repeated = shared_sentences(input_text, text)
        if len(repeated) > MAX_REPEATED_SENTENCES:
            problems.append(f"{len(repeated)} Sätze aus I/II wörtlich wiederholt")
    return Verdict(text, sections, meta, problems)


def is_evaluable(verdict: Verdict) -> bool:
    """Evaluable if the outcome is readable: a valid meta block. Missing sections are
    recorded but judged (a weak answer, not a broken one)."""
    return verdict.meta is not None
