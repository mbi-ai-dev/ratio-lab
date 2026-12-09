"""German/English pages.

German is the source language: templates write German text inside ``_()`` or
``{% trans trimmed %}`` and ``locale/en.json`` maps it to English. A string without an
English entry stays German (``tests/test_i18n.py`` makes sure there is none). Legal content
(case texts, model answers, prompts, reference reasons) is never translated.

The language of a request comes from ``?lang=de|en`` (then kept in the cookie ``lang``) or the
cookie; the default is German, so raters always start in German.
"""

import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from jinja2 import Environment

LANGS = ("de", "en")
DEFAULT = "de"
COOKIE = "lang"
NAMES = {"de": "Deutsch", "en": "English"}
CATALOG_PATH = Path(__file__).parent / "locale" / "en.json"
CATALOG: dict[str, str] = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

_current: ContextVar[str] = ContextVar("lang", default=DEFAULT)
_PLACEHOLDER = re.compile(r"%\((\w+)\)s")


def _patterns() -> list[tuple[re.Pattern[str], list[str], str]]:
    """Keys with placeholders as patterns, for messages built in Python with f-strings
    (``f"{tag} veröffentlicht"`` matches ``"%(tag)s veröffentlicht"``)."""
    out = []
    for key in CATALOG:
        names = _PLACEHOLDER.findall(key)
        if not names:
            continue
        literals = [part.replace("%%", "%") for part in _PLACEHOLDER.split(key)[::2]]
        rx = "(.+?)".join(re.escape(part) for part in literals)
        out.append((re.compile(rx, re.S), names, key))
    # the most literal text first: "%(key)s: %(why)s" must not swallow a longer message
    out.sort(key=lambda p: -len(_PLACEHOLDER.sub("", p[2])))
    return out


PATTERNS = _patterns()


def current() -> str:
    return _current.get()


def pick(query: str | None, cookie: str | None) -> str:
    """The language of a request: the query parameter, else the cookie, else German."""
    for value in (query, cookie):
        if value in LANGS:
            return value
    return DEFAULT


@contextmanager
def language(lang: str) -> Iterator[None]:
    token = _current.set(lang if lang in LANGS else DEFAULT)
    try:
        yield
    finally:
        _current.reset(token)


def gettext(message: str) -> str:
    if _current.get() != "en":
        return message
    if (hit := CATALOG.get(message)) is not None:
        return hit
    for rx, names, key in PATTERNS:
        if m := rx.fullmatch(message):
            return CATALOG[key] % dict(zip(names, m.groups(), strict=True))
    return message


def ngettext(singular: str, plural: str, n: int) -> str:
    return gettext(singular if n == 1 else plural)


_ = gettext


def dec(value: Any) -> str:
    """A formatted number with the decimal sign of the language (0,73 or 0.73)."""
    text = str(value)
    return text.replace(".", ",") if _current.get() == "de" else text


def setup(env: Environment) -> None:
    """Install ``_``, ``{% trans %}``, ``lang()`` and the ``dec`` filter in an environment."""
    env.add_extension("jinja2.ext.i18n")
    env.install_gettext_callables(gettext, ngettext, newstyle=False)  # type: ignore[attr-defined]
    env.globals["lang"] = current
    env.globals["lang_names"] = NAMES
    env.filters["dec"] = dec
    env.filters["tr"] = lambda items: [gettext(str(i)) for i in items]


def labels() -> Iterator[str]:
    """German labels kept in Python dicts and printed through ``_()`` by the templates;
    the catalogue test checks that each has an English entry."""
    from bench import (
        calibration,
        checklists,
        citations,
        judges,
        kinds,
        normsets,
        opposing,
        orders,
        prompts,
        protocol,
    )
    from bench import cases as case_module
    from bench.calibration import DIMENSION_HELP
    from bench.tasks import TASK_LABELS
    from bench.web import cases as case_pages
    from bench.web import orders as order_pages
    from bench.web import pages
    from bench.web.app import ROLE_LABELS
    from bench.web.dashboard import FAILURE_LABELS

    yield from ROLE_LABELS.values()
    yield protocol.label(None)
    yield from orders.CONDITIONS.values()
    yield from orders.SETTINGS.values()
    yield from orders.MODES.values()
    yield from FAILURE_LABELS.values()
    for label, help_text in DIMENSION_HELP.values():
        yield from (label, help_text)
    yield from calibration.CATEGORIES.values()
    yield from calibration.REVIEWABILITY.values()
    yield calibration.REVIEWABILITY_QUESTION
    yield from judges.SUBSET_LABELS.values()
    yield from judges.VALUE_LABELS.values()
    yield from citations.KIND_LABELS.values()
    yield from citations.RESULT_LABELS.values()
    yield from prompts.TASKS.values()
    yield from case_pages.STATUS_LABELS.values()
    yield from (label for label, _statuses in case_pages.FILTERS.values())
    yield from case_module.FLAG_LABELS.values()
    yield from normsets.KIND_LABELS.values()
    yield from normsets.STATE_LABELS.values()
    yield from TASK_LABELS.values()
    for page_labels in (pages.OUTPUT_LABELS, pages.TOOL_LABELS, pages.ROLE_NAMES):
        yield from page_labels.values()
    for status_labels in (order_pages.ORDER_STATUS_LABELS, order_pages.JOB_STATUS_LABELS):
        yield from status_labels.values()
    for skipped in (order_pages.SKIPPED_LABELS, order_pages.ASSESS_SKIPPED_LABELS):
        yield from skipped.values()
    yield from opposing.SIDES.values()
    yield from opposing.VALUE_LABELS.values()
    for d in (
        checklists.STATUS_LABELS,
        checklists.RATING_LABELS,
        checklists.STEERING_LABELS,
        checklists.FLIP_LABELS,
    ):
        yield from d.values()
    for kind in kinds.KINDS.values():
        yield kind.label
        yield from kind.outcome_labels.values()
        yield from kind.item_labels.values()
        yield from kind.flag_labels.values()
