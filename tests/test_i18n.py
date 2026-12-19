"""German/English pages: every German string has an English entry, every entry is used."""

import ast
from collections.abc import Iterator
from pathlib import Path

import sqlalchemy as sa
from jinja2 import Environment, FileSystemLoader

from bench.settings import Settings
from bench.web import i18n
from tests.test_dashboard import as_role, client_for
from tests.test_judges import settings as settings
from tests.test_runs import engine as engine

WEB = Path(i18n.__file__).parent
SRC = WEB.parent


def template_strings() -> Iterator[str]:
    env = Environment(loader=FileSystemLoader(WEB / "templates"))
    i18n.setup(env)
    extract = env.extract_translations  # type: ignore[attr-defined]  # added by the extension
    for path in sorted((WEB / "templates").rglob("*.html")):
        for _line, _func, message in extract(path.read_text(encoding="utf-8")):
            # None: _() of a variable (a label from Python, see label_strings)
            if isinstance(message, str):
                yield message
            elif isinstance(message, tuple):  # ngettext: singular and plural
                yield from (m for m in message if isinstance(m, str))


def python_strings() -> Iterator[str]:
    """String literals passed to ``_``/``gettext`` in the code."""
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            arg = node.args[0]
            if _name(node.func) in ("_", "gettext") and isinstance(arg, ast.Constant):
                yield from [arg.value] if isinstance(arg.value, str) else []


# modules whose messages are English (command line, configuration, internal errors)
ENGLISH = ("analysis/", "backup.py", "kinds/", "providers.py", "ris/client.py", "rismcp/")


def _name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else ""


def _placeholder(v: ast.expr) -> str:
    if isinstance(v, ast.Name):
        return v.id
    if isinstance(v, ast.Attribute):
        return v.attr
    if isinstance(v, ast.Subscript | ast.Call):
        return _placeholder(v.value if isinstance(v, ast.Subscript) else v.func)
    return "x"


def _text(node: ast.expr) -> str | None:
    """A string literal or f-string in the catalogue's form (``%(name)s``, ``%%``)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                parts.append(str(v.value).replace("%", "%%"))
            elif isinstance(v, ast.FormattedValue):
                parts.append(f"%({_placeholder(v.value)})s")
        return "".join(parts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        a, b = _text(node.left), _text(node.right)
        return a + b if a is not None and b is not None else None
    return None


REASON_LISTS = ("problems", "warnings", "notes", "reasons")
REASON_NAMES = ("reason", "status_reason")


def stored_reasons(tree: ast.AST) -> Iterator[ast.expr]:
    """Reasons stored on an order or job: ``reason = …``, ``order.status_reason = …``
    and what ``_over_cap`` returns."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                elts = target.elts if isinstance(target, ast.Tuple) else [target]
                values = node.value.elts if isinstance(node.value, ast.Tuple) else [node.value]
                for t, v in zip(elts, values, strict=False):
                    if _name(t) in REASON_NAMES:
                        yield v.body if isinstance(v, ast.IfExp) else v
        elif isinstance(node, ast.FunctionDef) and node.name == "_over_cap":
            yield from (r.value for r in ast.walk(node) if isinstance(r, ast.Return) and r.value)


def message_strings() -> Iterator[str]:
    """Messages the pages show through ``_()``: ValueError and HTTPException texts, parser
    and protocol problems, and ``problem=`` / ``notice=`` arguments."""
    for path in sorted(SRC.rglob("*.py")):
        if str(path.relative_to(SRC)).startswith(ENGLISH):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        # module-level string constants, e.g. ``NO_LAW = "…"`` appended as ``NO_LAW``
        consts = {
            t.id: node.value.value
            for node in tree.body
            if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
            for t in node.targets
            if isinstance(t, ast.Name)
        }
        for arg in stored_reasons(tree):
            if (t := _text(arg)) and any(c.isalpha() for c in t):
                yield t
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            name = _name(f)
            owner = _name(f.value) if isinstance(f, ast.Attribute) else ""
            args = []
            if node.args and (name == "ValueError" or (name == "append" and owner in REASON_LISTS)):
                args.append(node.args[0])
            if name == "HTTPException" and len(node.args) > 1:  # a refusal page shows it
                args.append(node.args[1])
            args += [kw.value for kw in node.keywords if kw.arg in ("problem", "notice", "detail")]
            for arg in args:
                t = consts.get(arg.id) if isinstance(arg, ast.Name) else _text(arg)
                if t and any(c.isalpha() for c in t):
                    yield t


def label_strings() -> Iterator[str]:
    """German labels kept in Python and translated where a template prints them."""
    yield from i18n.labels()


def used() -> set[str]:
    return {*template_strings(), *python_strings(), *label_strings(), *message_strings()}


def test_every_string_has_an_english_entry() -> None:
    missing = sorted(used() - set(i18n.CATALOG))
    assert not missing, "\n".join(missing)


def test_every_entry_is_used() -> None:
    unused = sorted(set(i18n.CATALOG) - used())
    assert not unused, "\n".join(unused)


def test_entries_keep_their_placeholders() -> None:
    import re

    for de, en in i18n.CATALOG.items():
        assert en.strip(), de
        assert sorted(re.findall(r"%\(\w+\)s", de)) == sorted(re.findall(r"%\(\w+\)s", en)), de


def test_messages_built_in_python_are_translated() -> None:
    with i18n.language("en"):
        assert i18n.gettext("Auswertung") == "Evaluation"
        assert i18n.gettext("konf-2026-protocol-v2 veröffentlicht") == (
            "konf-2026-protocol-v2 published"
        )
        assert i18n.gettext("etwas ganz anderes") == "etwas ganz anderes"
    assert i18n.gettext("konf-2026-protocol-v2 veröffentlicht") == (
        "konf-2026-protocol-v2 veröffentlicht"
    )


def test_language_switch(engine: sa.Engine, settings: Settings) -> None:
    from bench.models import UserRole

    with client_for(engine, settings) as client:
        as_role(client, engine, "viewer@example.org", UserRole.VIEWER)
        page = client.get("/dashboard").text
        assert '<html lang="de">' in page and "<h1>Auswertung</h1>" in page
        r = client.get("/dashboard?lang=en")
        assert '<html lang="en">' in r.text and "<h1>Evaluation</h1>" in r.text
        assert r.cookies.get("lang") == "en"
        page = client.get("/").text  # the cookie keeps the language
        assert '<html lang="en">' in page and "Sign out" in page
        assert '<html lang="de">' in client.get("/?lang=de").text
        assert '<html lang="de">' in client.get("/").text
        assert '<html lang="de">' in client.get("/?lang=fr").text  # unknown: stays
