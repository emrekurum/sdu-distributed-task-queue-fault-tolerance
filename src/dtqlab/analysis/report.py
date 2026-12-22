"""Ham verilerden bütün tablo, şekil ve metin değerlerinin yeniden üretilmesi."""

from collections.abc import Callable
from pathlib import Path

import pandas as pd

from dtqlab.analysis import extra, figures, tables
from dtqlab.analysis.claims import (
    Claim,
    backlog_claims,
    main_claims,
    race_claims,
    remeasured_claims,
    retry_claims,
    visibility_claims,
)
from dtqlab.analysis.load import Campaign, load_campaign
from dtqlab.analysis.metrics import job_table, outcome_class, run_table
from dtqlab.analysis.style import plt, tr
from dtqlab.analysis.values import Values, campaign_values, fault_values


class Output:
    """CSV'ler results/tables altına, LaTeX girdileri makale/generated altına yazılır."""

    def __init__(self, results: Path, paper: Path):
        self.csv = results / "tables"
        self.figures = results / "figures"
        self.tex = paper / "generated"
        self.claims: list[Claim] = []
        for folder in (self.csv, self.figures, self.tex):
            folder.mkdir(parents=True, exist_ok=True)

    def table(self, name: str, frame: pd.DataFrame, tex: str | None = None) -> None:
        frame.to_csv(self.csv / f"{name}.csv", index=False, float_format="%.6g", lineterminator="\n")
        if tex is not None:
            self.text(name, tex)

    def text(self, name: str, tex: str) -> None:
        (self.tex / f"{name}.tex").write_text(tex, encoding="utf-8", newline="\n")

    def figure(self, name: str, figure) -> None:
        figure.savefig(self.tex / f"{name}.pdf", metadata={"CreationDate": None})
        figure.savefig(self.figures / f"{name}.png", dpi=200)
        plt.close(figure)


def _remeasured(out: Output, values: Values, folder: Path, runs: pd.DataFrame) -> None:
    table = tables.remeasured(run_table(job_table(load_campaign(folder, valid=False))), runs)
    out.table("main_remeasured", table)
    values.number("remeasure.runs", len(table))
    values.number("remeasure.takeover_changed", (table["by_b_first"] != table["by_b_final"]).sum())
    out.claims += remeasured_claims(table)


def build_report(results: Path, paper: Path) -> None:
    out, values = Output(results, paper), Values()
    builders: dict[str, Callable[[Output, Values, Campaign, pd.DataFrame], None]] = {
        "pilot": _pilot,
        "main": _main,
        "visibility": _visibility,
        "backlog": _backlog,
        "retry": _retry,
        "race": _race,
    }
    for name, build in builders.items():
        if not (results / name / "checkpoint.jsonl").exists():
            print(f"{name}: veri yok, atlandı")
            continue
        data = load_campaign(results / name)
        jobs = job_table(data)
        campaign_values(values, data, jobs)
        build(out, values, data, jobs)
        if name == "main" and data.invalid:
            _remeasured(out, values, results / name, run_table(jobs))
        print(f"{name}: {len(data.runs)} geçerli koşu işlendi")
    out.text("values", values.to_tex())
    out.table("claims", pd.DataFrame(out.claims))
    failed = [c.text for c in out.claims if not c.holds]
    print(f"iddia denetimi: {len(out.claims) - len(failed)}/{len(out.claims)} tuttu")
    if failed:
        raise SystemExit("Makaledeki şu yargılar veriyle uyuşmuyor:\n  " + "\n  ".join(failed))


def _pilot(out: Output, _: Values, __: Campaign, jobs: pd.DataFrame) -> None:
    out.table("pilot_fault_summary", tables.fault_summary(run_table(jobs), jobs))


def _main(out: Output, values: Values, data: Campaign, jobs: pd.DataFrame) -> None:
    runs = run_table(jobs)
    summary, load, tests = (
        tables.fault_summary(runs, jobs),
        tables.load_summary(runs),
        tables.paired_tests(runs),
    )
    out.table("main_runs", runs)
    out.table("main_fault_summary", summary, tables.fault_summary_tex(summary))
    out.table("main_load_summary", load, tables.load_summary_tex(load))
    out.table("main_paired_tests", tests, tables.paired_tests_tex(tests))
    out.table("main_outcome_classes", _outcome_classes(jobs))
    out.table("main_workers", _worker_shares(data))
    fault_values(values, summary, load, tests)
    leftovers, lag = tables.broker_leftovers(data), tables.kill_confirmation(data)
    out.table("main_broker_leftovers", leftovers)
    out.table("main_kill_confirmation", lag)
    values.number("leftover.total", leftovers["unacked"].sum() + leftovers["queued"].sum())
    for r in lag.itertuples():
        values.number(f"lag.{r.fault_type}.median", r.median, 2)
        values.number(f"lag.{r.fault_type}.max", r.max, 2)
    out.claims += main_claims(summary, load, leftovers)
    out.figure("fig_outcomes", figures.outcomes(runs))
    out.figure("fig_recovery", figures.recovery(jobs, data.runs["visibility_timeout_s"].iloc[0]))
    out.figure("fig_latency", figures.background_latency(runs))
    out.figure("fig_write_cost", figures.write_cost(runs))
    out.figure("fig_timeline", figures.timeline(data, _timeline_examples(jobs)))


def _outcome_classes(jobs: pd.DataFrame) -> pd.DataFrame:
    target = jobs[jobs["is_target"]].copy()
    target["class"] = [outcome_class(a, r) for a, r in zip(target["attempts"], target["rows"], strict=True)]
    return target.groupby(["condition", "config", "class"]).size().rename("jobs").reset_index()


def _worker_shares(data: Campaign) -> pd.DataFrame:
    merged = data.attempts.merge(data.runs, on="run_id")
    table = merged.pivot_table(index=["condition", "config"], columns="worker", values="attempt_id", aggfunc="count")
    return table.fillna(0).astype(int).reset_index()


def _timeline_examples(jobs: pd.DataFrame) -> list[tuple[str, str, str]]:
    """Örnekler elle seçilmez: koşulu sağlayan ilk tekrarın ilk hedefi alınır."""
    wanted = [
        ("K2", "S1F2", "S1–F2, K2: commit öncesi konteyner kaybı; iş ilk kez B'de yazılır"),
        ("K2", "S2F2", "S2–F2, K2: commit sonrası konteyner kaybı; B ikinci satırı ekler"),
        ("K3", "S2F2", "S2–F2, K3: aynı arıza; B yeniden yürütür, atomik koruma yeni satır eklemez"),
    ]
    examples = []
    for config, condition, title in wanted:
        part = jobs[(jobs["config"] == config) & (jobs["condition"] == condition) & jobs["taken_by_b"]]
        if len(part):
            first = part.sort_values(["repeat", "logical_job_id"]).iloc[0]
            examples.append((first["run_id"], first["logical_job_id"], title))
    return examples


def _visibility(out: Output, values: Values, _: Campaign, jobs: pd.DataFrame) -> None:
    table = extra.visibility_table(jobs)
    out.table("visibility", table, extra.visibility_tex(table))
    for r in table.itertuples():
        key = f"visibility.vt{r.visibility_timeout_s}.sweep{r.sweep_s:.0f}"
        for column in ("median", "min", "max", "median_excess"):
            values.number(f"{key}.{column}", getattr(r, column), 1)
        values[f"{key}.run_medians"] = "; ".join(tr(m, 1) for m in r.run_medians)
    out.claims += visibility_claims(table)
    out.figure("fig_visibility", figures.visibility(jobs))


def _backlog(out: Output, values: Values, _: Campaign, jobs: pd.DataFrame) -> None:
    table = extra.backlog_table(jobs)
    out.table("backlog", table, extra.backlog_tex(table))
    for r in table.itertuples():
        values.number(f"backlog.n{r.waiting}.queued", r.queued_median)
        for column in ("median", "min", "max"):
            values.number(f"backlog.n{r.waiting}.{column}", getattr(r, column), 2)
    out.claims += backlog_claims(table)
    out.figure("fig_backlog", figures.backlog(jobs))


def _retry(out: Output, values: Values, _: Campaign, jobs: pd.DataFrame) -> None:
    table = extra.retry_table(jobs)
    out.table("retry", table, extra.retry_tex(table))
    for r in table.itertuples():
        key = f"retry.{r.policy}.{r.guard}"
        for column in ("jobs", "succeeded", "with_effect", "duplicate"):
            values.number(f"{key}.{column}", getattr(r, column))
        values.number(f"{key}.succeeded_pct", 100 * r.succeeded / r.jobs, 1)
        values.number(f"{key}.duplicate_pct", 100 * r.duplicate / r.jobs, 1)
        values.number(f"{key}.finish_p50", r.finish_p50, 1)
        values.number(f"{key}.finish_p95", r.finish_p95, 1)
    out.claims += retry_claims(table)
    out.figure("fig_retry", figures.retry(jobs))


def _race(out: Output, values: Values, data: Campaign, jobs: pd.DataFrame) -> None:
    table = extra.race_table(data, jobs)
    out.table("race", table, extra.race_tex(table))
    out.claims += race_claims(table)
    for r in table.itertuples():
        for column in (
            "pairs",
            "pairs_across_workers",
            "duplicate",
            "missing",
            "runs",
            "runs_with_duplicate",
        ):
            values.number(f"race.{r.guard}.{column}", getattr(r, column))
        values.number(f"race.{r.guard}.duplicate_pct", 100 * r.duplicate / r.pairs, 1)
