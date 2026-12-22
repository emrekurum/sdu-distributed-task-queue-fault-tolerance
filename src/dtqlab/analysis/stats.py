"""Güven aralıkları ve eşleştirilmiş testler. Bağımsız birim her yerde koşudur."""

from itertools import product

import numpy as np
from scipy.stats import beta, t


def clopper_pearson(successes: int, trials: int, level: float = 0.95) -> tuple[float, float]:
    if trials == 0:
        return (np.nan, np.nan)
    tail = (1 - level) / 2
    low = 0.0 if successes == 0 else float(beta.ppf(tail, successes, trials - successes + 1))
    high = 1.0 if successes == trials else float(beta.ppf(1 - tail, successes + 1, trials - successes))
    return (low, high)


def cluster_bootstrap_ratio(
    numerators, denominators, *, level: float = 0.95, draws: int = 10_000, seed: int = 1
) -> tuple[float, float]:
    """Havuzlanmış oranın aralığı; yeniden örnekleme iş değil koşu düzeyinde yapılır."""
    num, den = np.asarray(numerators, float), np.asarray(denominators, float)
    if den.sum() == 0:
        return (np.nan, np.nan)
    index = np.random.default_rng(seed).integers(0, len(num), size=(draws, len(num)))
    totals = den[index].sum(axis=1)
    ratios = num[index].sum(axis=1)[totals > 0] / totals[totals > 0]
    tail = (1 - level) / 2
    return tuple(float(q) for q in np.quantile(ratios, [tail, 1 - tail]))


def bootstrap_mean(values, *, level: float = 0.95, draws: int = 10_000, seed: int = 1) -> tuple[float, float]:
    data = np.asarray(values, float)
    index = np.random.default_rng(seed).integers(0, len(data), size=(draws, len(data)))
    tail = (1 - level) / 2
    return tuple(float(q) for q in np.quantile(data[index].mean(axis=1), [tail, 1 - tail]))


def paired_mean_interval(differences, level: float = 0.95) -> tuple[float, float]:
    """Eşleştirilmiş farkların ortalaması için t aralığı; sürekli ölçümlerde kullanılır."""
    d = np.asarray(differences, float)
    d = d[~np.isnan(d)]
    if len(d) < 2:
        return (np.nan, np.nan)
    half = float(t.ppf((1 + level) / 2, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d)))
    return (float(d.mean()) - half, float(d.mean()) + half)


def sign_flip_p(differences) -> float:
    """Eşleştirilmiş farklar için iki yönlü, tam (exact) işaret değiştirme testi."""
    d = np.asarray(differences, float)
    d = d[~np.isnan(d)]
    if len(d) == 0:
        return np.nan
    if len(d) > 20:
        raise ValueError("tam test için en çok 20 çift desteklenir")
    signs = np.array(list(product([1, -1], repeat=len(d))))
    means = np.abs(signs @ d) / len(d)
    return float(np.mean(means >= abs(d.mean()) - 1e-12))


def holm(p_values) -> list[float]:
    p = np.asarray(p_values, float)
    order = np.argsort(p)
    adjusted = np.empty(len(p))
    running = 0.0
    for rank, index in enumerate(order):
        running = max(running, (len(p) - rank) * p[index])
        adjusted[index] = min(1.0, running)
    return adjusted.tolist()
