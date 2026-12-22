"""Makale şekilleri. Her fonksiyon ham veriden türetilen tabloyu alır ve bir Figure döndürür."""

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from dtqlab.analysis.load import Campaign
from dtqlab.analysis.style import (
    BASELINE,
    BLUE,
    COLUMN_IN,
    FAULT_COLOR,
    FAULT_MARKER,
    GRAY,
    INK,
    MUTED,
    ORANGE,
    PAGE_IN,
    comma_ticks,
    plt,
    tr,
)

CONFIGS = ["K0", "K1", "K2", "K3", "K4"]
FAULTS = ["S1F1", "S1F2", "S2F1", "S2F2"]
FAULT_TITLE = {
    "S1F1": "S1–F1\ncommit öncesi, çocuk süreç",
    "S1F2": "S1–F2\ncommit öncesi, konteyner",
    "S2F1": "S2–F1\ncommit sonrası, çocuk süreç",
    "S2F2": "S2–F2\ncommit sonrası, konteyner",
}


def outcomes(runs: pd.DataFrame) -> Figure:
    """Hedef işlerin tamamlanma ve çift iş etkisi oranları (havuzlanmış pay/payda etiketli)."""
    fig, axes = plt.subplots(2, 4, figsize=(PAGE_IN, 2.9), sharex=True, sharey=True)
    for row, (column, label) in enumerate([("completed", "Tamamlanan (%)"), ("duplicate", "Çift iş etkisi (%)")]):
        for ax, fault in zip(axes[row], FAULTS, strict=True):
            group = runs[runs["condition"] == fault].groupby("config")[[column, "targets"]].sum().loc[CONFIGS]
            percent = 100 * group[column] / group["targets"]
            ax.bar(CONFIGS, percent, width=0.62, color=BLUE)
            for x, (value, hit, total) in enumerate(zip(percent, group[column], group["targets"], strict=True)):
                ax.text(x, value + 3, f"{hit}/{total}", ha="center", va="bottom", fontsize=6.5, color=MUTED)
            if row == 0:
                ax.set_title(FAULT_TITLE[fault])
        axes[row][0].set_ylabel(label)
    axes[0][0].set_ylim(0, 118)
    axes[0][0].set_yticks([0, 50, 100])
    fig.tight_layout(h_pad=0.8, w_pad=0.6)
    return fig


def recovery(jobs: pd.DataFrame, visibility_timeout_s: float) -> Figure:
    """Yeniden yürütülen hedeflerin kurtarma süreleri; her nokta bir iş."""
    data = jobs[jobs["is_target"] & jobs["recovery_s"].notna()]
    fig, axes = plt.subplots(1, 2, figsize=(COLUMN_IN, 2.1), sharey=True)
    rng = np.random.default_rng(1)
    for ax, point, title in zip(axes, ("S1", "S2"), ("Commit öncesi (S1)", "Commit sonrası (S2)"), strict=True):
        for fault, offset in (("F1", -0.18), ("F2", 0.18)):
            part = data[data["condition"] == point + fault]
            x = part["config"].map(CONFIGS.index) + offset + rng.uniform(-0.09, 0.09, len(part))
            ax.scatter(
                x,
                part["recovery_s"],
                s=9,
                color=FAULT_COLOR[fault],
                marker=FAULT_MARKER[fault],
                alpha=0.75,
                linewidths=0,
                label=fault,
            )
        ax.axhline(visibility_timeout_s, color=MUTED, lw=0.7, ls=(0, (4, 3)))
        ax.set_yscale("log")
        ax.set_xticks(range(5), CONFIGS)
        ax.set_xlim(-0.6, 4.6)
        ax.set_title(title)
    axes[0].set_ylim(0.03, 40)
    axes[0].set_yticks([0.1, 1, 10], ["0,1", "1", "10"])
    axes[0].minorticks_off()
    axes[1].minorticks_off()
    axes[0].set_ylabel("Kurtarma süresi (s, log)")
    axes[1].text(4.55, visibility_timeout_s * 1.6, "visibility timeout", ha="right", fontsize=6.5, color=MUTED)
    axes[0].legend(loc="lower left", handletextpad=0.1, borderpad=0)
    fig.tight_layout(w_pad=0.6)
    return fig


def background_latency(runs: pd.DataFrame) -> Figure:
    """Arka plan işlerinin p95 ve en yüksek gecikmesi; her nokta bir yapılandırmanın koşu ortancası."""
    fig, axes = plt.subplots(1, 2, figsize=(COLUMN_IN, 2.2), sharey=True)
    order = ["S0", *FAULTS]
    for ax, column, title in zip(axes, ("bg_p95", "bg_max"), ("p95", "En yavaş iş"), strict=True):
        for index, condition in enumerate(order):
            values = runs[runs["condition"] == condition].groupby("config")[column].median().loc[CONFIGS]
            color = GRAY if condition == "S0" else FAULT_COLOR[condition[2:]]
            ax.scatter(values, np.full(5, len(order) - index), s=14, color=color, alpha=0.85, linewidths=0)
            for config, value in values.items():
                if config == "K0":
                    ax.annotate(
                        "K0",
                        (value, len(order) - index),
                        xytext=(0, 4),
                        textcoords="offset points",
                        ha="center",
                        fontsize=6,
                        color=MUTED,
                    )
        ax.set_yticks(range(len(order), 0, -1), order)
        ax.set_ylim(0.4, len(order) + 0.7)
        ax.grid(axis="x")
        ax.grid(axis="y", visible=False)
        ax.set_title(title)
        ax.set_xlabel("Gecikme (s)")
        ax.set_xlim(left=0)
        comma_ticks(ax.xaxis, 0)
    fig.tight_layout(w_pad=0.6)
    return fig


def write_cost(runs: pd.DataFrame) -> Figure:
    """Arızasız koşulda yazma süresi: aynı bloktaki korumasız ve korumalı yapılandırmalar."""
    control = runs[runs["condition"] == "S0"].pivot(index="repeat", columns="config", values="write_ms")
    fig, axes = plt.subplots(1, 2, figsize=(COLUMN_IN, 1.9), sharey=True)
    for ax, (plain, guarded) in zip(axes, (("K1", "K4"), ("K2", "K3")), strict=True):
        ax.plot([0, 1], control[[plain, guarded]].T, color=BASELINE, lw=0.8, zorder=1)
        for x, config in enumerate((plain, guarded)):
            ax.scatter(np.full(len(control), x), control[config], s=12, color=BLUE, linewidths=0, zorder=2)
            ax.plot([x - 0.13, x + 0.13], [control[config].median()] * 2, color=INK, lw=1.4, zorder=3)
        ax.set_xticks([0, 1], [f"{plain}\nkorumasız", f"{guarded}\natomik"])
        ax.set_xlim(-0.4, 1.4)
    axes[0].set_ylabel("Yazma süresi (ms)")
    axes[0].set_ylim(bottom=0)
    comma_ticks(axes[0].yaxis, 0)
    fig.tight_layout(w_pad=0.6)
    return fig


def visibility(jobs: pd.DataFrame) -> Figure:
    """Kurtarma süresinin visibility timeout değerine ve tarama periyoduna bağlılığı."""
    data = jobs[jobs["is_target"] & jobs["recovery_s"].notna()].copy()
    data["sweep"] = data["restore_interval_s"] * data["restore_throttle"]
    fast, default = data[data["sweep"] <= 1], data[data["sweep"] > 1]
    fig, axes = plt.subplots(1, 2, figsize=(COLUMN_IN, 2.1), width_ratios=[1.6, 1])
    line = np.array([0, 45])
    axes[0].plot(line, line, color=MUTED, lw=0.7, ls=(0, (4, 3)))
    axes[0].text(27, 21, "süre = timeout", fontsize=6.5, color=MUTED, rotation=38, ha="center", va="center")
    axes[0].scatter(fast["visibility_timeout_s"], fast["recovery_s"], s=12, color=ORANGE, alpha=0.7, linewidths=0)
    axes[0].set(
        xlabel="Visibility timeout (s)",
        ylabel="Kurtarma süresi (s)",
        xticks=[5, 10, 20, 40],
        xlim=(0, 45),
        ylim=(0, 48),
        title="Tarama ≈ 1 s",
    )
    rng = np.random.default_rng(1)
    for x, part in enumerate((fast[fast["visibility_timeout_s"] == 10], default)):
        axes[1].scatter(
            x + rng.uniform(-0.12, 0.12, len(part)),
            part["recovery_s"],
            s=12,
            color=ORANGE,
            alpha=0.7,
            linewidths=0,
        )
    axes[1].axhline(10, color=MUTED, lw=0.7, ls=(0, (4, 3)))
    axes[1].set(
        xticks=[0, 1],
        xticklabels=["1 s", "100 s\n(varsayılan)"],
        xlim=(-0.5, 1.5),
        ylim=(0, 130),
        xlabel="Tarama periyodu",
        title="Timeout = 10 s",
    )
    fig.tight_layout(w_pad=0.6)
    return fig


def backlog(jobs: pd.DataFrame) -> Figure:
    """Çocuk süreç kaybında kurtarma süresi, arıza anında kuyrukta bekleyen iş sayısına göre."""
    data = jobs[jobs["is_target"] & jobs["recovery_s"].notna()]
    fig, ax = plt.subplots(figsize=(COLUMN_IN, 1.9))
    ax.scatter(data["queued_at_fault"], data["recovery_s"], s=12, color=BLUE, alpha=0.6, linewidths=0)
    ax.set(xlabel="Arıza anında kuyrukta bekleyen iş", ylabel="Kurtarma süresi (s)")
    ax.set_xlim(left=-15)
    ax.set_ylim(bottom=0)
    comma_ticks(ax.yaxis, 0)
    fig.tight_layout()
    return fig


def retry(jobs: pd.DataFrame) -> Figure:
    """Geçici kesintiye uğrayan işlerde politika ve korumanın etkisi."""
    from dtqlab.analysis.stats import bootstrap_mean

    policies, names = ["none", "fixed", "exponential"], ["yok", "sabit\n1 s × 3", "üstel\n1, 2, 4 s"]
    faulty = jobs[jobs["params"].str.contains("outage_ms")]
    fig, axes = plt.subplots(1, 2, figsize=(COLUMN_IN, 2.1), sharey=True)
    panels = (("succeeded", "Başarıyla biten (%)"), ("duplicate_effect", "Çift iş etkisi (%)"))
    for ax, (column, title) in zip(axes, panels, strict=True):
        for guard, offset, color, label in (
            ("none", -0.19, GRAY, "korumasız"),
            ("atomic", 0.19, BLUE, "atomik"),
        ):
            part = faulty[faulty["guard"] == guard]
            shares = 100 * part.groupby(["retry_policy", "repeat"])[column].mean()
            for x, policy in enumerate(policies):
                values = shares.loc[policy]
                low, high = bootstrap_mean(values)
                ax.bar(x + offset, values.mean(), width=0.34, color=color, label=label if x == 0 else None)
                ax.plot([x + offset] * 2, [low, high], color=INK, lw=0.8)
                ax.text(x + offset, high + 3, tr(values.mean(), 0), ha="center", fontsize=6.5, color=MUTED)
        ax.set_xticks(range(3), names)
        ax.set_title(title)
    axes[0].set_ylim(0, 118)
    axes[0].set_yticks([0, 50, 100])
    axes[1].legend(loc="upper left", handlelength=1, borderpad=0)
    fig.tight_layout(w_pad=0.6)
    return fig


def timeline(data: Campaign, examples: list[tuple[str, str, str]]) -> Figure:
    """Seçilen işlerin iki worker üzerindeki gerçek olay dizisi. examples: (run_id, iş, başlık)."""
    fig, axes = plt.subplots(len(examples), 1, figsize=(PAGE_IN, 1.05 * len(examples)), sharex=True)
    for ax, (run_id, job, title) in zip(axes, examples, strict=True):
        _timeline_row(ax, data, run_id, job, title)
    axes[-1].set_xlabel("Arızaya göre süre (s)")
    comma_ticks(axes[-1].xaxis, 0)
    fig.tight_layout(h_pad=0.6)
    return fig


def _timeline_row(ax, data: Campaign, run_id: str, job: str, title: str) -> None:
    events = data.events[data.events["run_id"] == run_id]
    zero = events.loc[events["event"] == "fault_applied", "mono_ns"].iloc[0]
    own = events[events["logical_job_id"] == job]
    attempts = data.attempts[(data.attempts["run_id"] == run_id) & (data.attempts["logical_job_id"] == job)]
    lanes = {"A": 1, "B": 0}
    for attempt in attempts.itertuples():
        steps = own[own["attempt_id"] == attempt.attempt_id]
        begin = (attempt.started_mono - zero) / 1e9
        finished = steps[steps["event"] == "returning"]
        stop = (finished["mono_ns"].iloc[0] - zero) / 1e9 if len(finished) else 0.0
        y = lanes[attempt.worker]
        ax.plot([begin, stop], [y, y], color=BLUE, lw=5, solid_capstyle="butt")
        for step in steps[steps["event"] == "committed"].itertuples():
            wrote = step.details["inserted"]
            ax.plot((step.mono_ns - zero) / 1e9, y, "D", ms=5, mfc=INK if wrote else "white", mec=INK, mew=0.8)
        anchor = (stop, "left", 6) if stop > 0 else (begin, "right", -6)
        ax.annotate(
            f"{attempt.attempt_no}. deneme",
            (anchor[0], y),
            xytext=(anchor[2], 0),
            textcoords="offset points",
            ha=anchor[1],
            va="center",
            fontsize=7,
            color=MUTED,
        )
    ax.axvline(0, color=ORANGE, lw=1)
    ax.annotate("arıza", (0, 1.42), xytext=(3, 0), textcoords="offset points", fontsize=7, color=MUTED, va="center")
    ax.set_yticks([1, 0], ["Worker A", "Worker B"])
    ax.set_ylim(-0.6, 1.6)
    ax.set_xlim(-1.6, 14)
    ax.grid(visible=False)
    ax.set_title(title, loc="left")
