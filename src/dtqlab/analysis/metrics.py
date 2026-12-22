"""İş ve koşu düzeyindeki ölçümler.

Çoklu deneme ile çift iş etkisi ayrı sayılır. Gözlenmeyen süreler sıfır değil NaN kalır.
"""

import numpy as np
import pandas as pd

from dtqlab.analysis.load import Campaign

NS = 1e9


def _runner_event(events: pd.DataFrame, name: str) -> pd.Series:
    return events[events["event"] == name].groupby("run_id")["mono_ns"].min()


def job_table(data: Campaign) -> pd.DataFrame:
    """Her mantıksal iş için bir satır: denemeler, kalıcı satırlar ve süreler."""
    events = data.events
    end = _runner_event(events, "observation_ended")
    start = _runner_event(events, "observation_started")
    in_window = events[events["mono_ns"] <= events["run_id"].map(end)]
    keys = ["run_id", "logical_job_id"]

    jobs = data.manifest.groupby(keys).agg(is_target=("is_target", "max"), params=("params", "first"))
    attempts = data.attempts[data.attempts["started_mono"] <= data.attempts["run_id"].map(end)]
    grouped = attempts.sort_values("attempt_no").groupby(keys)
    jobs["attempts"] = grouped.size()
    jobs["first_worker"] = grouped["worker"].first()
    later = attempts[attempts["attempt_no"] >= 2].groupby(keys)
    jobs["second_worker"] = later["worker"].first()
    jobs["retried_by"] = later["worker"].agg(lambda w: "".join(sorted(set(w))))

    evidence = events[events["event"] == "fault_evidence"].set_index("run_id")["details"]
    jobs["queued_at_fault"] = jobs.index.get_level_values("run_id").map(evidence.map(lambda d: d.get("queued")))
    jobs["published"] = in_window[in_window["event"] == "published"].groupby(keys)["mono_ns"].min()
    commits = in_window[in_window["event"] == "committed"].copy()
    commits["inserted"] = commits["details"].map(lambda d: d["inserted"])
    commits["write_ms"] = commits["details"].map(lambda d: d["write_ns"] / 1e6)
    written = commits[commits["inserted"]]
    jobs["first_commit"] = written.groupby(keys)["mono_ns"].min()
    jobs["write_ms"] = commits.groupby(keys)["write_ms"].first()
    jobs["b_inserted"] = written[written["source"] == "B"].groupby(keys).size()

    # Kalıcı satır sayısı log olayından değil, koşu sonunda okunan effects tablosundan gelir.
    effects = data.effects[data.effects["written_mono"] <= data.effects["run_id"].map(end)]
    jobs["rows"] = effects.groupby(keys).size()

    finished = in_window[in_window["event"] == "returning"].merge(
        attempts[["attempt_id", "attempt_no"]], on="attempt_id"
    )
    jobs["succeeded_at"] = finished.groupby(keys)["mono_ns"].min()
    jobs["rerun_finished"] = finished[finished["attempt_no"] >= 2].groupby(keys)["mono_ns"].min()
    jobs["rerun_started"] = later["started_mono"].min()

    jobs = jobs.reset_index()
    for column in ("attempts", "rows", "b_inserted"):
        jobs[column] = jobs[column].fillna(0).astype(int)
    reference = jobs["run_id"].map(start)
    jobs["latency_s"] = (jobs["first_commit"] - jobs["published"]) / NS
    jobs["redelivery_s"] = (jobs["rerun_started"] - reference) / NS
    jobs["recovery_s"] = (jobs["rerun_finished"] - reference) / NS
    jobs["finish_s"] = (jobs["succeeded_at"] - jobs["published"]) / NS
    jobs["succeeded"] = jobs["succeeded_at"].notna()  # görev fonksiyonu hatasız döndü
    jobs["completed"] = jobs["rows"] >= 1  # kalıcı iş etkisi var
    jobs["multi_attempt"] = jobs["attempts"] >= 2
    jobs["duplicate_effect"] = jobs["rows"] >= 2
    jobs["taken_by_b"] = (jobs["first_worker"] == "A") & (jobs["second_worker"] == "B")
    jobs["b_wrote"] = jobs["taken_by_b"] & (jobs["b_inserted"] >= 1)
    return jobs.merge(data.runs, on="run_id")


def run_table(jobs: pd.DataFrame) -> pd.DataFrame:
    """Bağımsız gözlem birimi olan koşu düzeyinde özet."""
    keys = ["run_id", "config", "condition", "repeat", "guard"]
    target, background = jobs[jobs["is_target"]], jobs[~jobs["is_target"]]
    grouped = target.groupby(keys)
    table = grouped.agg(
        targets=("completed", "size"),
        completed=("completed", "sum"),
        multi=("multi_attempt", "sum"),
        duplicate=("duplicate_effect", "sum"),
        by_b=("taken_by_b", "sum"),
        b_wrote=("b_wrote", "sum"),
        recovery_s=("recovery_s", "median"),
        redelivery_s=("redelivery_s", "median"),
    )
    load = background.groupby(keys)
    table["bg_jobs"] = load.size()
    table["bg_completed"] = load["completed"].sum()
    table["bg_multi"] = load["multi_attempt"].sum()
    table["bg_duplicate"] = load["duplicate_effect"].sum()
    table["bg_p50"] = load["latency_s"].quantile(0.5)
    table["bg_p95"] = load["latency_s"].quantile(0.95)
    table["bg_max"] = load["latency_s"].max()
    table["write_ms"] = load["write_ms"].median()
    span = (load["first_commit"].max() - load["published"].min()) / NS
    table["throughput"] = table["bg_completed"] / span
    return table.reset_index()


def outcome_class(attempts: int, rows: int) -> str:
    """Vize raporundaki karar tablosunun sınıfları."""
    if rows == 0:
        return "tamamlanmadı"
    if rows >= 2:
        return "çift iş etkisi"
    return "tek denemede tamamlandı" if attempts <= 1 else "yeniden yürütme, tek etki"


def rate(numerator: int, denominator: int) -> float:
    """Payda sıfırsa NaN (tabloda NA)."""
    return numerator / denominator if denominator else np.nan
