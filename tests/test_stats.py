"""The statistics helpers (``bench.analysis.stats``), by hand and against published examples."""

import pytest

from bench.analysis import stats

# ── statistics, against values computed by hand ────────────────────────────────


def test_wilson() -> None:
    w = stats.wilson(8, 10)
    assert w is not None and w.estimate == 0.8
    assert (round(w.low, 3), round(w.high, 3)) == (0.490, 0.943)
    assert stats.wilson(0, 0) is None
    zero = stats.wilson(0, 5)
    assert zero is not None and zero.low == 0.0


def test_kappas() -> None:
    assert stats.cohen_kappa([1, 1, 0, 0], [1, 0, 0, 0]) == pytest.approx(0.5)
    levels = (0.0, 0.5, 1.0)
    assert stats.weighted_kappa([0, 0.5, 1], [0, 1, 1], levels) == pytest.approx(2 / 3)
    assert stats.weighted_kappa([0, 1], [0, 1], levels) == 1.0
    assert stats.fleiss_kappa([["a", "a"], ["b", "b"]]) == 1.0
    assert stats.fleiss_kappa([["a", "b"], ["a", "b"]]) == pytest.approx(-1.0)
    assert stats.fleiss_kappa([["a", "a"], ["a"]]) is None  # unequal raters


def test_bootstrap() -> None:
    values = [0.0, 0.5, 1.0, 1.0]
    b1 = stats.bootstrap(values, stats.mean_or_none)
    b2 = stats.bootstrap(values, stats.mean_or_none)
    assert b1 == b2 and b1 is not None  # fixed seed
    assert b1.estimate == pytest.approx(0.625) and b1.low <= b1.estimate <= b1.high


# ── statistics against published worked examples (analysis plan v2, section 2) ──


def test_wilson_newcombe_1998() -> None:
    """Newcombe (1998), Statistics in Medicine 17:857, table I, example 81/263."""
    w = stats.wilson(81, 263)
    assert w is not None
    assert (round(w.low, 4), round(w.high, 4)) == (0.2553, 0.3662)


@pytest.mark.parametrize(
    ("cells", "limits"),
    [
        ((36, 12, 2, 0), (0.0569, 0.3404)),
        ((20, 12, 2, 16), (0.0562, 0.3292)),
        ((18, 12, 2, 18), (0.0562, 0.3290)),
        ((35, 14, 0, 1), (0.1461, 0.4175)),
        ((18, 14, 0, 18), (0.1441, 0.3963)),
        # eh < fg: method 10 is method 8; the table prints 0.8737 (8) and 0.8736 (10) for the
        # same limit, which is 0.87367
        ((1, 97, 1, 1), (0.8737, 0.9850)),
        ((0, 30, 0, 0), (0.8395, 1.0)),
        ((53, 0, 0, 1), (-0.0729, 0.0729)),
        ((27, 0, 0, 27), (-0.0351, 0.0351)),
    ],
)
def test_newcombe_paired_1998(
    cells: tuple[int, int, int, int], limits: tuple[float, float]
) -> None:
    """Newcombe (1998), Statistics in Medicine 17:2635, table III, method 10 (e, f, g, h)."""
    i = stats.newcombe_paired(*cells)
    assert i is not None
    e, f, g, h = cells
    assert i.estimate == pytest.approx((f - g) / (e + f + g + h))
    assert (round(i.low, 4), round(i.high, 4)) == limits


def test_newcombe_paired_empty() -> None:
    assert stats.newcombe_paired(0, 0, 0, 0) is None


def test_cohen_kappa_textbook() -> None:
    """2 × 2 example: yes/yes 20, yes/no 5, no/yes 10, no/no 15 → κ = 0.4."""
    a = ["y"] * 20 + ["y"] * 5 + ["n"] * 10 + ["n"] * 15
    b = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    assert stats.cohen_kappa(a, b) == pytest.approx(0.4)


def test_fleiss_1971_example() -> None:
    """Fleiss (1971), 10 subjects, 14 raters, 5 categories: κ = 0.210."""
    table = [
        (0, 0, 0, 0, 14),
        (0, 2, 6, 4, 2),
        (0, 0, 3, 5, 6),
        (0, 3, 9, 2, 0),
        (2, 2, 8, 1, 1),
        (7, 7, 0, 0, 0),
        (3, 2, 6, 3, 0),
        (2, 5, 3, 2, 2),
        (6, 5, 2, 1, 0),
        (0, 2, 2, 3, 7),
    ]
    items = [[k for k, n in enumerate(row) for _ in range(n)] for row in table]
    assert stats.fleiss_kappa(items) == pytest.approx(0.210, abs=5e-4)


def test_t_quantiles_and_interval() -> None:
    assert stats.t975(4) == 2.776 and stats.t975(9) == 2.262
    assert stats.t975(60) == pytest.approx(2.000, abs=1e-3)
    assert stats.t975(120) == pytest.approx(1.980, abs=1e-3)
    t = stats.t_interval([1.0, 2.0, 3.0, 4.0, 5.0])  # mean 3, sd √2.5, t(4) = 2.776
    assert t is not None and t.estimate == 3.0
    assert t.high - 3.0 == pytest.approx(2.776 * (2.5 / 5) ** 0.5)
    # few cases: the t-interval, wider than the percentile bootstrap would be
    few = [0.0, 1.0, 1.0, 0.0, 1.0]
    assert stats.mean_interval(few) == stats.t_interval(few)
    many = [float(i % 2) for i in range(30)]
    assert stats.mean_interval(many) == stats.bootstrap(many, stats.mean_or_none)


def test_small_sample_helpers() -> None:
    assert [stats.round_half_up(x) for x in (2.5, 2.49, 3.0, 0.5)] == [3, 2, 3, 1]
    assert stats.pairwise_agreement(["a", "a", "a"]) == 1.0
    assert stats.pairwise_agreement(["a", "a", "b"]) == pytest.approx(1 / 3)
    assert stats.jaccard({"a", "b"}, {"b", "c"}) == pytest.approx(1 / 3)
    # ± 10 points around 50 %: the familiar 97 cases
    assert stats.cases_for_proportion(0.5, 0.10) == 97
    n = stats.cases_for_mean(1.0, 0.5)
    assert stats.t975(n - 1) / n**0.5 <= 0.5 < stats.t975(n - 2) / (n - 1) ** 0.5
