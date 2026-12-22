"""Ham ZIP'ten tabloya zincir. Beklenen değerler bağımsız denetimde, pandas kullanılmadan hesaplandı."""

from pathlib import Path

import pytest

from dtqlab.analysis.load import load_campaign
from dtqlab.analysis.metrics import job_table, run_table
from dtqlab.analysis.stats import paired_mean_interval
from dtqlab.analysis.tables import broker_leftovers, fault_summary

PILOT = Path(__file__).parents[1] / "fixtures" / "pilot"


@pytest.fixture(scope="module")
def pilot():
    return load_campaign(PILOT)


def test_summary_matches_the_independent_recalculation(pilot):
    jobs = job_table(pilot)
    summary = fault_summary(run_table(jobs), jobs).set_index(["condition", "config"])
    row = summary.loc[("S1F1", "K2")]
    assert row["recovery_median"] == pytest.approx(0.376001, abs=5e-7)
    assert row["recovery_p95"] == pytest.approx(0.398286, abs=5e-7)
    assert (row["by_b"], row["targets"], row["completed"], row["duplicate"]) == (6, 12, 12, 0)


def test_no_target_message_is_left_in_the_broker(pilot):
    left = broker_leftovers(pilot)
    assert left["targets"].sum() == 12
    assert left[["unacked", "queued"]].sum().sum() == 0


def test_paired_interval_matches_the_textbook_formula():
    low, high = paired_mean_interval([1.0, 2.0, 3.0])
    assert (low, high) == pytest.approx((2 - 2.48414, 2 + 2.48414), abs=1e-4)
