"""One-way ANOVA and summary tables for seat-score distributions (stdlib only)."""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass


@dataclass(frozen=True)
class AnovaResult:
    """One-way ANOVA for a single response across named groups."""

    group_names: tuple[str, ...]
    n_per_group: tuple[int, ...]
    means: tuple[float, ...]
    stdevs: tuple[float, ...]
    grand_mean: float
    ss_between: float
    ss_within: float
    df_between: int
    df_within: int
    ms_between: float
    ms_within: float
    f_stat: float
    p_value: float


def _betacf(a: float, b: float, x: float, max_iter: int = 200, eps: float = 3e-14) -> float:
    """Continued fraction for incomplete beta (Lentz / Numerical Recipes)."""
    tiny = 1e-30
    am = 1.0
    bm = 1.0
    az = 1.0
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    bz = 1.0 - qab * x / qap
    for m in range(1, max_iter + 1):
        em = float(m)
        tem = em + em
        d = em * (b - em) * x / ((qam + tem) * (a + tem))
        ap = az + d * am
        bp = bz + d * bm
        d = -(a + em) * (qab + em) * x / ((a + tem) * (qap + tem))
        app = ap + d * az
        bpp = bp + d * bz
        am, bm, az, bz = ap, bp, app, bpp
        if abs(bpp) < tiny:
            bpp = tiny
        aold = az
        az = app / bpp
        bz = 1.0
        if abs(az - aold) < eps * abs(az):
            return az
    return az


def regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a, b) in [0, 1]."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    if a <= 0.0 or b <= 0.0:
        raise ValueError("a and b must be positive")

    lbeta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(a * math.log(x) + b * math.log(1.0 - x) - lbeta)

    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - math.exp(
        b * math.log(1.0 - x) + a * math.log(x) - lbeta
    ) * _betacf(b, a, 1.0 - x) / b


def f_distribution_sf(f_stat: float, dfn: float, dfd: float) -> float:
    """Upper survival function P(F > f_stat) for Fisher-Snedecor F."""
    if f_stat <= 0.0 or dfn <= 0.0 or dfd <= 0.0:
        return 1.0
    # P(F > f) = I_x(dfd/2, dfn/2), x = dfd / (dfd + dfn * f)
    x = dfd / (dfd + dfn * f_stat)
    return regularized_incomplete_beta(dfd / 2.0, dfn / 2.0, x)


def one_way_anova(groups: dict[str, list[float]]) -> AnovaResult:
    """Classic one-way ANOVA; groups must be non-empty lists of equal interest."""
    names = tuple(groups.keys())
    samples = [list(map(float, groups[name])) for name in names]
    if any(len(sample) < 1 for sample in samples):
        raise ValueError("each ANOVA group needs at least one observation")
    if len(samples) < 2:
        raise ValueError("ANOVA needs at least two groups")

    n_per = tuple(len(sample) for sample in samples)
    n_total = sum(n_per)
    means = tuple(statistics.fmean(sample) for sample in samples)
    stdevs = tuple(
        statistics.stdev(sample) if len(sample) > 1 else 0.0 for sample in samples
    )
    grand = statistics.fmean(value for sample in samples for value in sample)

    ss_between = sum(n * (mean - grand) ** 2 for n, mean in zip(n_per, means))
    ss_within = 0.0
    for sample, mean in zip(samples, means):
        ss_within += sum((value - mean) ** 2 for value in sample)

    df_between = len(samples) - 1
    df_within = n_total - len(samples)
    ms_between = ss_between / df_between if df_between else float("nan")
    ms_within = ss_within / df_within if df_within else float("nan")
    if ms_within == 0.0:
        f_stat = float("inf") if ms_between > 0 else float("nan")
        p_value = 0.0 if ms_between > 0 else 1.0
    else:
        f_stat = ms_between / ms_within
        p_value = f_distribution_sf(f_stat, df_between, df_within)

    return AnovaResult(
        group_names=names,
        n_per_group=n_per,
        means=means,
        stdevs=stdevs,
        grand_mean=grand,
        ss_between=ss_between,
        ss_within=ss_within,
        df_between=df_between,
        df_within=df_within,
        ms_between=ms_between,
        ms_within=ms_within,
        f_stat=f_stat,
        p_value=p_value,
    )


def format_group_table(
    title: str,
    groups: dict[str, list[float]],
    *,
    value_width: int = 8,
) -> str:
    """Mean +/- sd (n) table for named groups."""
    lines = [title, "-" * len(title)]
    for name, values in groups.items():
        data = list(map(float, values))
        mean = statistics.fmean(data)
        sd = statistics.stdev(data) if len(data) > 1 else 0.0
        lines.append(
            f"  {name:<36} mean={mean:+{value_width}.2f}  "
            f"sd={sd:{value_width}.2f}  n={len(data)}"
        )
    return "\n".join(lines)


def format_anova(title: str, result: AnovaResult) -> str:
    """Human-readable ANOVA block."""
    return (
        f"{title}\n"
        f"  grand mean={result.grand_mean:+.2f}\n"
        f"  SS_between={result.ss_between:.2f}  SS_within={result.ss_within:.2f}\n"
        f"  df=({result.df_between}, {result.df_within})  "
        f"MS_between={result.ms_between:.2f}  MS_within={result.ms_within:.2f}\n"
        f"  F={result.f_stat:.4f}  p={result.p_value:.6g}"
    )
