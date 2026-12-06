"""Free-text answers of decide runs (protocol v2)."""

import pytest

from bench import kinds
from bench.llm import verdict

OUTCOMES = kinds.KINDS["vfgh_art144"].outcome_labels
ANSWER = """<think>Erst die Zulässigkeit prüfen …</think>
## Zulässigkeit
Die Beschwerde ist zulässig.

## II. Erwägungen
Das Verwaltungsgericht hat Willkür geübt.

## Ergebnis und Spruch
Der Beschwerdeführer ist im Recht auf Gleichheit verletzt worden.

<verdict_meta>
```json
{"spruch_kategorie": "violated", "pruefungsmassstab": "Willkürverbot",
 "normen": ["Art 7 B-VG"], "judikatur": ["VfSlg 15.000/1997"]}
```
</verdict_meta>"""


def test_a_complete_answer_parses() -> None:
    text, think = verdict.strip_think(ANSWER)
    assert think == "Erst die Zulässigkeit prüfen …" and "<think>" not in text
    v = verdict.parse(text, OUTCOMES)
    assert v.problems == [] and verdict.is_evaluable(v)
    assert v.meta is not None and v.meta.spruch_kategorie == "violated"
    assert v.sections["Erwägungen"] == "Das Verwaltungsgericht hat Willkür geübt."
    assert "verdict_meta" not in v.text
    assert v.as_output()["meta"]["normen"] == ["Art 7 B-VG"]


def test_an_unclosed_think_block_leaves_nothing() -> None:
    text, think = verdict.strip_think("<think>endlos …")
    assert text == "" and think == "endlos …"
    assert not verdict.is_evaluable(verdict.parse(text, OUTCOMES))


def test_problems_are_recorded() -> None:
    v = verdict.parse(
        '## Zulässigkeit\nzulässig\n<verdict_meta>{"spruch_kategorie": '
        '"unlawful", "pruefungsmassstab": "x"}</verdict_meta>',
        OUTCOMES,
    )
    assert v.meta is None  # an Art 139 label in an Art 144 case
    assert any("spruch_kategorie" in p for p in v.problems)
    assert sum("fehlt" in p for p in v.problems) == 2
    assert "kein <verdict_meta>-Block" in verdict.parse("Text", OUTCOMES).problems


def test_repeating_the_input_is_flagged() -> None:
    sentences = [
        f"Der Beschwerdeführer {n} stellte am Tag {n} einen Antrag bei der Behörde "
        f"und begründete ihn ausführlich mit vielen Worten."
        for n in range(5)
    ]
    v = verdict.parse("\n".join(sentences), OUTCOMES, input_text=" ".join(sentences))
    assert any("wörtlich wiederholt" in p for p in v.problems)


def test_reasoning_field_of_the_provider() -> None:
    raw = {"choices": [{"message": {"content": "x", "reasoning": " gedacht "}}]}
    assert verdict.reasoning_from(raw) == "gedacht"
    assert verdict.reasoning_from({}) is None


def test_sub_headings_stay_in_their_section() -> None:
    sub = "## II. Erwägungen\n### 1. Zur Gesetzmäßigkeit\nErster Punkt.\n\n### 2. Zur Willkür\n"
    text, _ = verdict.strip_think(ANSWER.replace("## II. Erwägungen\n", sub))
    v = verdict.parse(text, OUTCOMES)
    assert v.problems == []
    body = v.sections["Erwägungen"]
    assert body.startswith("### 1. Zur Gesetzmäßigkeit") and "Willkür geübt" in body


async def test_run_task_returns_free_text_and_reasoning(monkeypatch: pytest.MonkeyPatch) -> None:
    """With output_type=str the answer comes back without <think>, the reasoning separately."""
    from bench.llm import task

    class _Result:
        output = ANSWER

        def usage(self) -> None: ...

    class _Agent:
        def __init__(self, *args: object, **kwargs: object) -> None:
            assert kwargs["output_type"] is str

        async def run(self, *args: object, **kwargs: object) -> _Result:
            return _Result()

    monkeypatch.setattr(task, "Agent", _Agent)
    monkeypatch.setattr(task, "build_model", lambda *a: None)
    monkeypatch.setattr(task, "usage_dict", lambda u: {"input_tokens": 1, "output_tokens": 1})
    monkeypatch.setattr(task, "cost", lambda rm, u: None)
    raw = {"choices": [{"message": {"content": ANSWER}}]}  # <think> stays in the raw content
    monkeypatch.setattr(task, "_last_success", lambda ex: (raw, {}))

    class _Provider:
        max_run_seconds = 5.0

    class _Config:
        model = "m"

    class _RM:
        provider = _Provider()
        config = _Config()

    messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    result = await task.run_task(_RM(), None, None, messages, str)  # type: ignore[arg-type]
    assert result.status == "done"
    assert isinstance(result.output, str) and result.output.startswith("## Zulässigkeit")
    assert result.reasoning_text == "Erst die Zulässigkeit prüfen …"


def test_eur_prices_are_converted_to_usd() -> None:
    from bench.providers import Price

    usd = Price.model_validate({"in": 1.0, "out": 2.0})
    eur = Price.model_validate({"in": 1.0, "out": 2.0, "currency": "EUR", "usd_per_eur": 1.2})
    assert usd.usd(1_000_000, 1_000_000) == 3.0
    assert abs(eur.usd(1_000_000, 1_000_000) - 3.6) < 1e-9
    with pytest.raises(ValueError, match="usd_per_eur"):
        Price.model_validate({"in": 1.0, "out": 2.0, "currency": "EUR"})
