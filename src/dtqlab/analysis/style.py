"""Makale şekillerinin ortak görünümü. Renk varlığa bağlıdır: F1 mavi, F2 turuncu."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

INK, MUTED, GRID, BASELINE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#8a8a8a"
FAULT_COLOR = {"F1": BLUE, "F2": ORANGE}
FAULT_MARKER = {"F1": "o", "F2": "s"}

COLUMN_IN = 3.45  # IEEE tek sütun
PAGE_IN = 7.1  # IEEE çift sütun

plt.rcParams.update(
    {
        "font.family": "Liberation Serif",
        "font.size": 8,
        "axes.titlesize": 8.5,
        "axes.labelsize": 8,
        "xtick.labelsize": 7.5,
        "ytick.labelsize": 7.5,
        "legend.fontsize": 7.5,
        "axes.edgecolor": BASELINE,
        "axes.linewidth": 0.6,
        "axes.labelcolor": INK,
        "text.color": INK,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "xtick.major.size": 0,
        "ytick.major.size": 0,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.grid.axis": "y",
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.5,
        "legend.frameon": False,
        "pdf.fonttype": 42,
        "figure.dpi": 150,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.02,
    }
)


def tr(value: float, digits: int = 1) -> str:
    """Türkçe ondalık virgülüyle biçimler."""
    return f"{value:.{digits}f}".replace(".", ",")


def comma_ticks(axis, digits: int = 0) -> None:
    axis.set_major_formatter(lambda v, _: tr(v, digits))
