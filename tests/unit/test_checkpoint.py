import json

import pytest

from dtqlab.harness import campaign
from dtqlab.harness.campaign import Checkpoint
from dtqlab.harness.plans import main


def test_resume_skips_valid_and_retries_invalid(tmp_path):
    path = tmp_path / "checkpoint.jsonl"
    first = Checkpoint(path)
    first.add(key="a", run_id="a-t1", valid=True, problems=[])
    first.add(key="b", run_id="b-t1", valid=False, problems=["pencere kaçırıldı"])

    resumed = Checkpoint(path)
    assert resumed.is_done("a") and not resumed.is_done("b")
    assert resumed.next_try("b", tmp_path) == 2
    assert [json.loads(x)["run_id"] for x in path.read_text(encoding="utf-8").splitlines()] == [
        "a-t1",
        "b-t1",
    ]


def test_half_finished_output_is_never_overwritten(tmp_path):
    (tmp_path / "c-t1.zip").write_bytes(b"")
    assert Checkpoint(tmp_path / "checkpoint.jsonl").next_try("c", tmp_path) == 2


def test_unexpected_error_is_recorded_before_the_plan_stops(tmp_path, monkeypatch):
    class BrokenRunner:
        def __init__(self, run):
            pass

        def execute(self):
            raise RuntimeError("docker yanıt vermedi")

    monkeypatch.setattr(campaign, "Runner", BrokenRunner)
    for name in ("_require_exclusive_database", "remove_stale_workers", "clear_tables"):
        monkeypatch.setattr(campaign, name, lambda: None)
    with pytest.raises(RuntimeError):
        campaign.run_plan(main()[:1], tmp_path)
    (entry,) = Checkpoint(tmp_path / "checkpoint.jsonl").entries
    assert not entry["valid"] and "docker yanıt vermedi" in entry["problems"][0]
