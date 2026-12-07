"""Statistics for the analysis plan, in plain Python (samples are small).

Small-sample rules (analysis plan v2, section 2): everything is aggregated to the case first;
a mean over fewer than ``T_CLUSTERS`` cases gets a t-interval (a percentile bootstrap over
5–10 clusters is too narrow), larger samples the cluster bootstrap; proportions get Wilson.
"""

import math
import random
from collections import Counter
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from statistics import fmean, variance

Z95 = 1.959963984540054
SEED = 20261106
RESAMPLES = 2000


@dataclass(frozen=True)
class Interval:
    estimate: float
    low: float
    high: float


def wilson(successes: int, n: int, z: float = Z95) -> Interval | None:
    """Wilson score interval for a proportion."""
    if n == 0:
        return None
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return Interval(p, max(0.0, centre - half), min(1.0, centre + half))


def newcombe_paired(e: int, f: int, g: int, h: int, z: float = Z95) -> Interval | None:
    """Difference of two paired proportions, (e + f)/n − (e + g)/n, with Newcombe's method 10
    (Statistics in Medicine 17:2635, 1998): Wilson intervals of the two margins combined
    through φ, its numerator continuity corrected to max(eh − fg − n/2, 0) when eh > fg.

    e: positive in both, f: positive in the first only, g: in the second only, h: in neither.
    """
    n = e + f + g + h
    if n == 0:
        return None
    w1, w2 = wilson(e + f, n, z), wilson(e + g, n, z)
    assert w1 is not None and w2 is not None
    p1, p2 = w1.estimate, w2.estimate
    denom = math.sqrt((e + f) * (g + h) * (e + g) * (f + h))
    num: float = e * h - f * g
    if num > 0:
        num = max(num - n / 2, 0.0)
    phi = num / denom if denom else 0.0
    dl1, du1 = p1 - w1.low, w1.high - p1
    dl2, du2 = p2 - w2.low, w2.high - p2
    delta = math.sqrt(max(dl1**2 - 2 * phi * dl1 * du2 + du2**2, 0.0))
    eps = math.sqrt(max(du1**2 - 2 * phi * du1 * dl2 + dl2**2, 0.0))
    diff = p1 - p2
    return Interval(diff, max(-1.0, diff - delta), min(1.0, diff + eps))


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact p-value on the discordant pairs (b: right only in the first, c: only
    in the second)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail: float = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def cohen_kappa(a: Sequence[Hashable], b: Sequence[Hashable]) -> float | None:
    """Unweighted κ for two raters over the same items."""
    if len(a) != len(b) or not a:
        return None
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[k] * cb[k] for k in ca) / (n * n)
    if expected == 1:
        return 1.0 if observed == 1 else None
    return (observed - expected) / (1 - expected)


def weighted_kappa(a: Sequence[float], b: Sequence[float], levels: Sequence[float]) -> float | None:
    """Linearly weighted κ for ordinal values on ``levels``."""
    if len(a) != len(b) or not a:
        return None
    k = len(levels)
    index = {v: i for i, v in enumerate(levels)}
    n = len(a)

    def w(i: int, j: int) -> float:
        return abs(i - j) / (k - 1)

    observed = sum(w(index[x], index[y]) for x, y in zip(a, b, strict=True)) / n
    pa = Counter(index[x] for x in a)
    pb = Counter(index[y] for y in b)
    expected = sum(w(i, j) * pa[i] * pb[j] for i in range(k) for j in range(k)) / (n * n)
    if expected == 0:
        return 1.0 if observed == 0 else None
    return 1 - observed / expected


def fleiss_kappa(items: Sequence[Sequence[Hashable]]) -> float | None:
    """Fleiss' κ; each item is the list of labels its raters gave (same number per item)."""
    items = [list(i) for i in items if i]
    if not items:
        return None
    m = len(items[0])
    if m < 2 or any(len(i) != m for i in items):
        return None
    n = len(items)
    totals: Counter[Hashable] = Counter()
    agreement = 0.0
    for labels in items:
        counts = Counter(labels)
        totals.update(counts)
        agreement += (sum(c * c for c in counts.values()) - m) / (m * (m - 1))
    p_bar = agreement / n
    p_e = sum((c / (n * m)) ** 2 for c in totals.values())
    if p_e == 1:
        return 1.0 if p_bar == 1 else None
    return (p_bar - p_e) / (1 - p_e)


def auc(positive: Sequence[float], negative: Sequence[float]) -> float | None:
    """Probability that a positive scores higher than a negative (ties ½)."""
    if not positive or not negative:
        return None
    wins = sum(1.0 if p > q else 0.5 if p == q else 0.0 for p in positive for q in negative)
    return wins / (len(positive) * len(negative))


def bootstrap[T](
    clusters: Sequence[T],
    statistic: Callable[[Sequence[T]], float | None],
    resamples: int = RESAMPLES,
    seed: int = SEED,
) -> Interval | None:
    """Percentile interval, resampling whole clusters (cases) with replacement."""
    estimate = statistic(clusters)
    if estimate is None or not clusters:
        return None
    rng = random.Random(seed)
    values = []
    for _ in range(resamples):
        sample = [clusters[rng.randrange(len(clusters))] for _ in clusters]
        value = statistic(sample)
        if value is not None:
            values.append(value)
    if not values:
        return None
    values.sort()
    low = values[int(0.025 * (len(values) - 1))]
    high = values[math.ceil(0.975 * (len(values) - 1))]
    return Interval(estimate, low, high)


def ppi_mean(
    judge_all: Sequence[float], judge_cal: Sequence[float], human_cal: Sequence[float]
) -> Interval | None:
    """Prediction-powered mean: judge mean over all items, corrected by the judge–human
    difference on the calibration items (Angelopoulos et al. 2023)."""
    n_all, n = len(judge_all), len(judge_cal)
    if n_all < 2 or n < 2 or n != len(human_cal):
        return None
    diff = [j - h for j, h in zip(judge_cal, human_cal, strict=True)]
    estimate = fmean(judge_all) - fmean(diff)
    se = math.sqrt(variance(judge_all) / n_all + variance(diff) / n)
    return Interval(estimate, estimate - Z95 * se, estimate + Z95 * se)


def majority(labels: Sequence[Hashable]) -> Hashable | None:
    """The most frequent label; None on a tie or without labels."""
    if not labels:
        return None
    top = Counter(labels).most_common()
    if len(top) > 1 and top[0][1] == top[1][1]:
        return None
    return top[0][0]


def mean_or_none(values: Sequence[float]) -> float | None:
    return fmean(values) if values else None


# two-sided 95 % quantiles of Student's t, df 1–30 (standard tables)
T975 = (
    12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
    2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
    2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042,
)  # fmt: skip
T_CLUSTERS = 20  # below this many cases a mean gets the t-interval, not the bootstrap


def t975(df: int) -> float:
    """The 97.5 % quantile of t with ``df`` degrees of freedom: the table up to 30, above it
    the Cornish–Fisher expansion around the normal quantile (error < 0.001)."""
    if df < 1:
        raise ValueError("df must be at least 1")
    if df <= len(T975):
        return T975[df - 1]
    z = Z95
    return z + (z**3 + z) / (4 * df) + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * df**2)


def t_interval(values: Sequence[float]) -> Interval | None:
    """Mean with a t-interval (n − 1 df); needs two values."""
    n = len(values)
    if n < 2:
        return None
    m = fmean(values)
    half = t975(n - 1) * math.sqrt(variance(values) / n)
    return Interval(m, m - half, m + half)


def mean_interval(values: Sequence[float]) -> Interval | None:
    """A mean over case-level values: t-interval below ``T_CLUSTERS`` cases, otherwise the
    percentile bootstrap over the cases. One value: the estimate without an interval."""
    if not values:
        return None
    if len(values) == 1:
        return Interval(values[0], math.nan, math.nan)
    if len(values) < T_CLUSTERS:
        return t_interval(values)
    return bootstrap(list(values), mean_or_none)


def round_half_up(value: float) -> int:
    """Integer score for agreement on the ordinal 0–5 scale (2.5 → 3, fixed in advance)."""
    return math.floor(value + 0.5)


def pairwise_agreement(labels: Sequence[Hashable]) -> float | None:
    """Share of agreeing pairs among the runs of one case (1 = all the same)."""
    n = len(labels)
    if n < 2:
        return None
    same = sum(c * (c - 1) for c in Counter(labels).values())
    return same / (n * (n - 1))


def jaccard(a: set[str], b: set[str]) -> float | None:
    if not a and not b:
        return None
    return len(a & b) / len(a | b)


def cases_for_proportion(p: float, half_width: float, z: float = Z95) -> int:
    """Cases needed for a proportion near ``p`` with a 95 % interval of ± ``half_width``
    (normal approximation; Wilson is close to it at these sizes)."""
    p = min(max(p, 0.05), 0.95)  # an extreme pilot estimate would promise too much
    return math.ceil(z * z * p * (1 - p) / (half_width * half_width))


def cases_for_mean(sd: float, half_width: float) -> int:
    """Cases needed for a mean (or a paired difference) with standard deviation ``sd`` and a
    95 % t-interval of ± ``half_width``; iterates because t depends on n."""
    if sd <= 0:
        return 2
    n = 2
    while t975(n - 1) * sd / math.sqrt(n) > half_width:
        n += 1
        if n > 100_000:
            break
    return n
