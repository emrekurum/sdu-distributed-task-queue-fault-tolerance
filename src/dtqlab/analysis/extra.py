"""Ek deneylerin tabloları: visibility timeout, uygulama retry'ı ve eşzamanlı yazma."""

import pandas as pd

from dtqlab.analysis.load import Campaign
from dtqlab.analysis.stats import clopper_pearson
from dtqlab.analysis.style import tr

POLICIES = {"none": "yok", "fixed": "sabit 1 s, en çok 3", "exponential": "üstel 1, 2, 4 s"}
GUARDS = {"none": "yok", "check_then_insert": "SELECT, sonra INSERT", "atomic": r"\code{ON CONFLICT}"}


def visibility_table(jobs: pd.DataFrame) -> pd.DataFrame:
    target = jobs[jobs["is_target"]].copy()
    target["sweep_s"] = target["restore_interval_s"] * target["restore_throttle"]
    rows = []
    for (sweep, timeout), part in target.groupby(["sweep_s", "visibility_timeout_s"]):
        times = part["recovery_s"].dropna()
        rows.append(
            {
                "sweep_s": sweep,
                "visibility_timeout_s": timeout,
                "window_s": part["observation_s"].iloc[0],
                "runs": part["run_id"].nunique(),
                "targets": len(part),
                "recovered": len(times),
                "median": times.median(),
                "min": times.min(),
                "max": times.max(),
                "median_excess": (times - timeout).median(),
                "run_medians": sorted(part.groupby("run_id")["recovery_s"].median().round(1)),
            }
        )
    return pd.DataFrame(rows)


def visibility_tex(table: pd.DataFrame) -> str:
    return (
        "\n".join(
            f"{r.visibility_timeout_s} & {tr(r.sweep_s, 0)} & {tr(r.window_s, 0)} & {r.runs} & {r.recovered}/{r.targets} & "
            f"{tr(r.median, 1)} & {tr(r.min, 1)}--{tr(r.max, 1)}\\\\"
            for r in table.itertuples()
        )
        + "\n"
    )


def backlog_table(jobs: pd.DataFrame) -> pd.DataFrame:
    target = jobs[jobs["is_target"]].assign(waiting=jobs["jobs"] - jobs["targets"])
    rows = []
    for waiting, part in target.groupby("waiting"):
        times = part["recovery_s"].dropna()
        rows.append(
            {
                "waiting": waiting,
                "runs": part["run_id"].nunique(),
                "targets": len(part),
                "recovered": len(times),
                "queued_median": part.groupby("run_id")["queued_at_fault"].first().median(),
                "median": times.median(),
                "min": times.min(),
                "max": times.max(),
            }
        )
    return pd.DataFrame(rows)


def backlog_tex(table: pd.DataFrame) -> str:
    return (
        "\n".join(
            f"{r.waiting} & {tr(r.queued_median, 0)} & {r.recovered}/{r.targets} & {tr(r.median, 2)} & "
            f"{tr(r.min, 2)}--{tr(r.max, 2)}\\\\"
            for r in table.itertuples()
        )
        + "\n"
    )


def retry_table(jobs: pd.DataFrame) -> pd.DataFrame:
    faulty = jobs[jobs["params"].str.contains("outage_ms")]
    rows = []
    for policy in POLICIES:
        for guard in ("none", "atomic"):
            part = faulty[(faulty["retry_policy"] == policy) & (faulty["guard"] == guard)]
            finish = part.loc[part["succeeded"], "finish_s"]
            rows.append(
                {
                    "policy": policy,
                    "guard": guard,
                    "runs": part["run_id"].nunique(),
                    "jobs": len(part),
                    "succeeded": int(part["succeeded"].sum()),
                    "with_effect": int(part["completed"].sum()),
                    "duplicate": int(part["duplicate_effect"].sum()),
                    "attempts_mean": part["attempts"].mean(),
                    "finish_p50": finish.median(),
                    "finish_p95": finish.quantile(0.95),
                }
            )
    return pd.DataFrame(rows)


def retry_tex(table: pd.DataFrame) -> str:
    def time(value: float) -> str:
        return "NA" if pd.isna(value) else tr(value, 1)

    return (
        "\n".join(
            f"{POLICIES[r.policy]} & {'atomik' if r.guard == 'atomic' else 'yok'} & {r.succeeded}/{r.jobs} & "
            f"{r.with_effect}/{r.jobs} & {r.duplicate}/{r.jobs} & {time(r.finish_p50)} / {time(r.finish_p95)}\\\\"
            for r in table.itertuples()
        )
        + "\n"
    )


def race_table(data: Campaign, jobs: pd.DataFrame) -> pd.DataFrame:
    released = data.events[data.events["event"] == "race_released"]
    met = (
        released.groupby(["run_id", "logical_job_id"])["details"]
        .agg(lambda d: len(d) == 2 and all(x["met"] for x in d))
        .rename("met")
    )
    merged = jobs.merge(met, on=["run_id", "logical_job_id"], how="left")
    cross = data.attempts.groupby(["run_id", "logical_job_id"])["worker"].nunique().rename("workers")
    merged = merged.merge(cross, on=["run_id", "logical_job_id"], how="left")
    rows = []
    for guard in GUARDS:
        part = merged[(merged["guard"] == guard) & (merged["met"] == True)]  # noqa: E712
        duplicate = int(part["duplicate_effect"].sum())
        dup_runs = int(part.groupby("run_id")["duplicate_effect"].any().sum())
        low, high = clopper_pearson(dup_runs, part["run_id"].nunique())
        rows.append(
            {
                "guard": guard,
                "runs": part["run_id"].nunique(),
                "pairs": len(part),
                "pairs_across_workers": int((part["workers"] == 2).sum()),
                "duplicate": duplicate,
                "missing": int((part["rows"] == 0).sum()),
                "runs_with_duplicate": dup_runs,
                "runs_low": low,
                "runs_high": high,
            }
        )
    return pd.DataFrame(rows)


def race_tex(table: pd.DataFrame) -> str:
    return (
        "\n".join(
            f"{GUARDS[r.guard]} & {r.pairs} & {r.pairs_across_workers} & {r.duplicate} "
            f"(\\%{tr(100 * r.duplicate / r.pairs, 1)}) & {r.runs_with_duplicate}/{r.runs}\\\\"
            for r in table.itertuples()
        )
        + "\n"
    )
