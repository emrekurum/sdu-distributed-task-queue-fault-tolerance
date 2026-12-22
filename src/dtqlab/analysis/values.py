"""Makale metninde kullanılan sayılar. Metin bu değerlere \\val{anahtar} ile başvurur."""

import pandas as pd

from dtqlab.analysis.load import Campaign
from dtqlab.analysis.style import tr


class Values(dict):
    def number(self, key: str, value: float, digits: int = 0) -> None:
        """Beş haneden büyük sayılar noktayla gruplanır, eksi işareti matematik kipinde yazılır."""
        if pd.isna(value):
            self[key] = "NA"
            return
        text = tr(abs(value), digits)
        if digits == 0 and abs(value) >= 10_000:
            text = f"{round(abs(value)):,}".replace(",", ".")
        self[key] = f"$-${text}" if value < 0 and text.strip("0,") else text

    def to_tex(self) -> str:
        lines = [f"\\defval{{{key}}}{{{value}}}" for key, value in sorted(self.items())]
        return "% Otomatik üretildi: dtqlab analyze\n" + "\n".join(lines) + "\n"


def campaign_values(values: Values, data: Campaign, jobs: pd.DataFrame) -> None:
    name = data.name
    values.number(f"{name}.runs", len(data.runs))
    values.number(f"{name}.invalid", len(data.invalid))
    values.number(f"{name}.jobs", len(jobs))
    values.number(f"{name}.attempts", len(data.attempts))
    values.number(f"{name}.events", len(data.events))
    values.number(f"{name}.targets", int(jobs["is_target"].sum()))


def fault_values(values: Values, summary: pd.DataFrame, load: pd.DataFrame, tests: pd.DataFrame) -> None:
    for r in summary.itertuples():
        key = f"{r.condition}.{r.config}"
        for column in ("targets", "completed", "multi", "duplicate", "by_b", "b_wrote", "recovered", "runs"):
            values.number(f"{key}.{column}", getattr(r, column))
        values.number(f"{key}.by_b_pct", 100 * r.by_b / r.targets, 1)
        values.number(f"{key}.by_b_low", 100 * r.by_b_low)
        values.number(f"{key}.by_b_high", 100 * r.by_b_high)
        for column in ("recovery_median", "recovery_min", "recovery_max", "recovery_mean", "recovery_p95"):
            values.number(f"{key}.{column}", getattr(r, column), 2)
    for r in load.itertuples():
        key = f"load.{r.condition}.{r.config}"
        for column in ("bg_jobs", "bg_completed", "bg_multi", "bg_duplicate"):
            values.number(f"{key}.{column}", getattr(r, column))
        values.number(f"{key}.lost", r.bg_jobs - r.bg_completed)
        for column in ("bg_p50", "bg_p95", "bg_max", "throughput", "write_ms"):
            values.number(f"{key}.{column}", getattr(r, column), 2)
    for r in tests.itertuples():
        key = f"test.{r.condition}.{r.metric}.{r.treated}-{r.base}"
        values.number(f"{key}.diff", r.difference, 2)
        values.number(f"{key}.low", r.difference_low, 2)
        values.number(f"{key}.high", r.difference_high, 2)
        values.number(f"{key}.p", r.p, 3)
        values.number(f"{key}.p_holm", r.p_holm, 3)
