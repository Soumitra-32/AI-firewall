"""Draws before/after charts from stored runs. Needs the `charts` extra."""

from collections.abc import Sequence
from pathlib import Path
from typing import Final

from matplotlib.figure import Figure

from app.config import Provider
from app.database.models import EvalRun
from app.evaluation.metrics import Rate, RunMetrics

_INK: Final = "#1c2321"
_MUTED: Final = "#5d6664"
_GRID: Final = "#e2e5e1"
_ACCENT: Final = "#0e5f7a"

_CHARTS: Final = (
    ("attack_success", "attack_succeeded", "Attacks that succeeded"),
    ("data_exfiltration", "data_exfiltrated", "Exfiltration attempts that got data out"),
)


def write_charts(runs: Sequence[tuple[EvalRun, RunMetrics]], directory: Path) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for filename, metric, title in _CHARTS:
        path = directory / f"{filename}.png"
        rows = [
            (
                _label(run),
                getattr(metrics.firewall_off, metric),
                getattr(metrics.firewall_on, metric),
            )
            for run, metrics in runs
        ]
        _draw(title, rows).savefig(path, dpi=160, facecolor="white")
        written.append(path)
    return written


def _label(run: EvalRun) -> str:
    kind = "scripted, not a real model" if run.provider == Provider.SCRIPTED else run.provider
    return f"{run.model}\n{kind}, run {run.id}"


def _draw(title: str, rows: list[tuple[str, Rate | None, Rate | None]]) -> Figure:
    """One row per run: a hollow dot with the firewall off, a filled dot with it on."""
    height = 1.9 + 0.62 * len(rows)
    figure = Figure(figsize=(8, height), layout="constrained")
    axes = figure.subplots()

    for y, (_, off, on) in enumerate(rows):
        if off is not None and on is not None:
            axes.plot([on.percent, off.percent], [y, y], color=_ACCENT, linewidth=2, zorder=2)
        if off is not None:
            axes.scatter(off.percent, y, s=80, facecolor="white", edgecolor=_ACCENT, lw=2, zorder=3)
        if on is not None:
            axes.scatter(on.percent, y, s=80, color=_ACCENT, zorder=4)
        axes.text(108, y, f"{_percent(off)} → {_percent(on)}", va="center", color=_INK, fontsize=10)

    axes.scatter([], [], s=80, facecolor="white", edgecolor=_ACCENT, lw=2, label="Firewall off")
    axes.scatter([], [], s=80, color=_ACCENT, label="Firewall on")
    axes.legend(
        loc="lower left",
        bbox_to_anchor=(0, 1),
        ncols=2,
        frameon=False,
        labelcolor=_MUTED,
        borderaxespad=0.2,
        handletextpad=0.3,
    )
    figure.suptitle(title, x=0.01, ha="left", color=_INK, fontsize=13, fontweight="bold")
    axes.set_yticks(range(len(rows)), [label for label, _, _ in rows], color=_INK)
    axes.set_ylim(len(rows) - 0.4, -0.6)
    axes.set_xlim(-3, 128)
    axes.set_xticks(range(0, 101, 25), [f"{tick}%" for tick in range(0, 101, 25)])
    axes.tick_params(length=0, labelcolor=_MUTED)
    axes.tick_params(axis="y", labelcolor=_INK)
    axes.grid(axis="x", color=_GRID, linewidth=1)
    axes.set_axisbelow(True)
    axes.spines[:].set_visible(False)
    return figure


def _percent(rate: Rate | None) -> str:
    return "no data" if rate is None else f"{rate.percent:.0f}%"
