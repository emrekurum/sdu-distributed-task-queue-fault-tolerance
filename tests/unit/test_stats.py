import math

import pytest

from dtqlab.analysis.metrics import outcome_class, rate
from dtqlab.analysis.stats import bootstrap_mean, clopper_pearson, cluster_bootstrap_ratio, holm, sign_flip_p


def test_clopper_pearson_known_values():
    assert clopper_pearson(10, 10) == (pytest.approx(0.6915, abs=1e-4), 1.0)
    assert clopper_pearson(0, 10) == (0.0, pytest.approx(0.3085, abs=1e-4))
    assert clopper_pearson(5, 10) == (pytest.approx(0.1871, abs=1e-4), pytest.approx(0.8129, abs=1e-4))
    assert all(math.isnan(x) for x in clopper_pearson(0, 0))


def test_sign_flip_is_exact():
    assert sign_flip_p([1.0] * 10) == pytest.approx(2 / 1024)
    assert sign_flip_p([0.0] * 10) == 1.0
    assert sign_flip_p([1, -1]) == 1.0


def test_holm_matches_hand_calculation():
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_bootstrap_resamples_runs():
    low, high = cluster_bootstrap_ratio([4, 0, 4, 0], [4, 4, 4, 4])
    assert low == 0.0 and high == 1.0
    assert cluster_bootstrap_ratio([2, 2], [4, 4]) == (0.5, 0.5)
    assert bootstrap_mean([3, 3, 3]) == (3, 3)


@pytest.mark.parametrize(
    ("attempts", "rows", "expected"),
    [
        (1, 0, "tamamlanmadı"),
        (3, 0, "tamamlanmadı"),
        (1, 1, "tek denemede tamamlandı"),
        (2, 1, "yeniden yürütme, tek etki"),
        (2, 2, "çift iş etkisi"),
    ],
)
def test_outcome_classes_follow_the_decision_table(attempts, rows, expected):
    assert outcome_class(attempts, rows) == expected


def test_zero_denominator_is_not_zero_percent():
    assert math.isnan(rate(0, 0))
