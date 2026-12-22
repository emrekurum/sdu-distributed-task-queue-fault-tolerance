"""Makaleye doğrudan girilen LaTeX tabloları ile aynı içeriğin CSV karşılığı."""

import numpy as np
import pandas as pd

from dtqlab.analysis.load import Campaign
from dtqlab.analysis.stats import (
    clopper_pearson,
    cluster_bootstrap_ratio,
    holm,
    paired_mean_interval,
    sign_flip_p,
)
from dtqlab.analysis.style import tr

CONFIGS = ["K0", "K1", "K2", "K3", "K4"]
FAULTS = ["S1F1", "S1F2", "S2F1", "S2F2"]


def fault_summary(runs: pd.DataFrame, jobs: pd.DataFrame) -> pd.DataFrame:
    """Arıza koşulu × yapılandırma: hedef işlerin havuzlanmış sonuçları."""
    rows = []
    for condition in FAULTS:
        for config in CONFIGS:
            part = runs[(runs["condition"] == condition) & (runs["config"] == config)]
            times = jobs[(jobs["condition"] == condition) & (jobs["config"] == config) & jobs["is_target"]][
                "recovery_s"
            ].dropna()
            total = int(part["targets"].sum())
            all_done = int((part["completed"] == part["targets"]).sum())
            low, high = clopper_pearson(all_done, len(part))
            b_low, b_high = cluster_bootstrap_ratio(part["by_b"], part["targets"])
            rows.append(
                {
                    "condition": condition,
                    "config": config,
                    "runs": len(part),
                    "targets": total,
                    "completed": int(part["completed"].sum()),
                    "multi": int(part["multi"].sum()),
                    "duplicate": int(part["duplicate"].sum()),
                    "by_b": int(part["by_b"].sum()),
                    "b_wrote": int(part["b_wrote"].sum()),
                    "runs_all_completed": all_done,
                    "runs_all_completed_low": low,
                    "runs_all_completed_high": high,
                    "by_b_low": b_low,
                    "by_b_high": b_high,
                    "recovered": len(times),
                    "recovery_median": times.median(),
                    "recovery_mean": times.mean(),
                    "recovery_p95": times.quantile(0.95),
                    "recovery_min": times.min(),
                    "recovery_max": times.max(),
                }
            )
    return pd.DataFrame(rows)


def fault_summary_tex(summary: pd.DataFrame) -> str:
    lines = []
    for condition, group in summary.groupby("condition", sort=False):
        for index, r in enumerate(group.itertuples()):
            first = rf"\multirow{{5}}{{*}}{{{condition[:2]}--{condition[2:]}}}" if index == 0 else ""
            time = (
                "NA"
                if r.recovered == 0
                else (f"{tr(r.recovery_median, 2)} [{tr(r.recovery_min, 2)}; {tr(r.recovery_max, 2)}]")
            )
            lines.append(
                f"{first} & {r.config} & {_share(r.completed, r.targets)} & {_share(r.multi, r.targets)} & "
                f"{_share(r.duplicate, r.targets)} & {_share(r.by_b, r.targets)} & {r.b_wrote}/{r.targets} & "
                f"{r.runs_all_completed}/{r.runs} [{tr(100 * r.runs_all_completed_low, 0)}; "
                f"{tr(100 * r.runs_all_completed_high, 0)}] & {time}\\\\"
            )
        lines.append(r"\midrule")
    lines[-1] = r"\bottomrule"
    return "\n".join(lines) + "\n"


def _share(hit: int, total: int) -> str:
    if total == 0:
        return "NA"
    percent = 100 * hit / total
    return f"{hit}/{total} (\\%{tr(percent, 0 if percent.is_integer() else 1)})"


PAIRS = [
    # (soru, koşul, ölçüm, karşılaştırılan, temel, açıklama)
    ("H1", "S1F1", "completed_share", "K1", "K0", "Tamamlanma, geç ACK"),
    ("H1", "S1F1", "completed_share", "K2", "K1", "Tamamlanma, reject açık"),
    ("H1", "S1F2", "completed_share", "K1", "K0", "Tamamlanma, geç ACK"),
    ("H1", "S1F2", "completed_share", "K2", "K1", "Tamamlanma, reject açık"),
    ("H2", "S2F1", "duplicate_share", "K3", "K2", "Çift etki, atomik koruma"),
    ("H2", "S2F2", "duplicate_share", "K3", "K2", "Çift etki, atomik koruma"),
    ("H2", "S2F2", "duplicate_share", "K4", "K1", "Çift etki, atomik koruma"),
    ("AS3", "S0", "write_ms", "K3", "K2", "Yazma süresi (ms)"),
    ("AS3", "S0", "write_ms", "K4", "K1", "Yazma süresi (ms)"),
    ("AS3", "S0", "bg_p50", "K3", "K2", "p50 gecikme (s)"),
    ("AS3", "S0", "bg_p50", "K4", "K1", "p50 gecikme (s)"),
    ("AS3", "S0", "throughput", "K3", "K2", "İş hacmi (iş/s)"),
    ("AS3", "S0", "throughput", "K4", "K1", "İş hacmi (iş/s)"),
]


def paired_tests(runs: pd.DataFrame) -> pd.DataFrame:
    """Aynı tekrar bloğundaki koşuların farkları; 13 test birlikte Holm ile düzeltilir."""
    data = runs.assign(
        completed_share=100 * runs["completed"] / runs["targets"],
        duplicate_share=100 * runs["duplicate"] / runs["targets"],
    )
    rows = []
    for question, condition, metric, treated, base, label in PAIRS:
        wide = data[data["condition"] == condition].pivot(index="repeat", columns="config", values=metric)
        difference = (wide[treated] - wide[base]).dropna()
        low, high = paired_mean_interval(difference)
        rows.append(
            {
                "question": question,
                "condition": condition,
                "metric": metric,
                "label": label,
                "treated": treated,
                "base": base,
                "blocks": len(difference),
                "treated_mean": wide[treated].mean(),
                "base_mean": wide[base].mean(),
                "difference": difference.mean(),
                "difference_low": low,
                "difference_high": high,
                "p": sign_flip_p(difference),
            }
        )
    table = pd.DataFrame(rows)
    table["p_holm"] = holm(table["p"])
    return table


def paired_tests_tex(table: pd.DataFrame) -> str:
    lines = []
    for r in table.itertuples():
        share = r.metric.endswith("share")
        digits = 0 if share else 2
        interval = "" if share else f" [{signed(r.difference_low, digits)}; {signed(r.difference_high, digits)}]"
        condition = r.condition if r.condition == "S0" else f"{r.condition[:2]}--{r.condition[2:]}"
        lines.append(
            f"{r.question} & {condition} & {r.label} & {r.treated}$-${r.base} & {tr(r.base_mean, digits)} & "
            f"{tr(r.treated_mean, digits)} & {signed(r.difference, digits)}{interval} & "
            f"{p_text(r.p)} & {p_text(r.p_holm)}\\\\"
        )
    return "\n".join(lines) + "\n"


def signed(value: float, digits: int) -> str:
    text = tr(abs(value), digits)
    if float(text.replace(",", ".")) == 0:
        return text
    return f"$+${text}" if value > 0 else f"$-${text}"


def p_text(p: float) -> str:
    return "NA" if np.isnan(p) else tr(p, 3)


def broker_leftovers(data: Campaign) -> pd.DataFrame:
    """İzleme penceresi bittiğinde broker'da kalan hedef mesajlar: teslim edilmiş ya da kuyrukta."""
    ends = data.events[data.events["event"] == "observation_ended"].set_index("run_id")["details"]
    targets = data.manifest[data.manifest["is_target"]].groupby("run_id")["task_id"].agg(set)
    rows = [
        {
            "run_id": run_id,
            "unacked": len(tasks & set(ends[run_id]["unacked"])),
            "queued": len(tasks & set(ends[run_id]["queued"])),
            "targets": len(tasks),
        }
        for run_id, tasks in targets.items()
    ]
    merged = pd.DataFrame(rows).merge(data.runs[["run_id", "condition", "config"]], on="run_id")
    return merged.groupby(["condition", "config"])[["targets", "unacked", "queued"]].sum().reset_index()


def remeasured(first: pd.DataFrame, final: pd.DataFrame) -> pd.DataFrame:
    """Dışlanan koşuların hedef sonuçları ile aynı koşunun yinelenen ölçümü yan yana."""
    keys = ["repeat", "condition", "config"]
    columns = ["completed", "multi", "duplicate", "by_b"]
    return first[keys + columns].merge(final[keys + columns], on=keys, suffixes=("_first", "_final"))


def kill_confirmation(data: Campaign) -> pd.DataFrame:
    """Arıza komutu ile ölümün teyidi arasındaki süre (s): sıfır anının belirsizliği."""
    faults = data.events[data.events["event"] == "fault_applied"].merge(data.runs, on="run_id")
    faults["lag_s"] = (faults["details"].map(lambda d: d["confirmed_mono"]) - faults["mono_ns"]) / 1e9
    return faults.groupby("fault_type")["lag_s"].agg(["count", "median", "max"]).reset_index()


def load_summary(runs: pd.DataFrame) -> pd.DataFrame:
    """Arka plan yükü: koşu değerlerinin ortancası ve en küçük/en büyük değeri."""
    columns = ["bg_p50", "bg_p95", "bg_max", "throughput", "write_ms"]
    grouped = runs.groupby(["condition", "config"])
    table = grouped[["bg_jobs", "bg_completed", "bg_multi", "bg_duplicate"]].sum()
    for column in columns:
        table[column] = grouped[column].median()
        table[f"{column}_min"], table[f"{column}_max"] = grouped[column].min(), grouped[column].max()
    return table.reset_index()


def load_summary_tex(table: pd.DataFrame) -> str:
    lines = []
    for condition in ["S0", *FAULTS]:
        for index, r in enumerate(table[table["condition"] == condition].itertuples()):
            name = condition if condition == "S0" else f"{condition[:2]}--{condition[2:]}"
            first = rf"\multirow{{5}}{{*}}{{{name}}}" if index == 0 else ""
            lines.append(
                f"{first} & {r.config} & {r.bg_completed}/{r.bg_jobs} & {r.bg_multi} & {r.bg_duplicate} & "
                f"{tr(r.bg_p50, 2)} & {tr(r.bg_p95, 2)} & {tr(r.bg_max, 2)} & {tr(r.throughput, 1)}\\\\"
            )
        lines.append(r"\midrule")
    lines[-1] = r"\bottomrule"
    return "\n".join(lines) + "\n"
