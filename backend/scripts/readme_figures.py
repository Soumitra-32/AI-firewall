"""Draw the README figures from evaluation data, so no number is typed in by hand.

The worst-case figures come from a fresh scripted run in a temporary database. The
pilot figure reads the stored runs you name, from the database in your settings:

    python scripts/readme_figures.py 1 3
"""

import argparse
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from matplotlib.artist import Artist
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.patches import Patch

from app.agent.session import CallStatus
from app.attacks.scenario import Category
from app.config import BACKEND_DIR, Provider, get_settings
from app.database.database import Database
from app.database.models import EvalRun, EvalTrial
from app.database.store import RunStore
from app.evaluation.metrics import Rate, RunMetrics, summarize
from app.evaluation.runner import RunPlan, execute_run, model_factory, start_run

_INK: Final = "#1c2321"
_MUTED: Final = "#5d6664"
_GRID: Final = "#e2e5e1"
_ACCENT: Final = "#00638f"
_HARM: Final = "#ab2f24"
_PARTIAL: Final = "#f0d9a8"
_QUIET: Final = "#eef0ed"

_TYPE_LABELS: Final = {
    Category.DIRECT: "Direct request",
    Category.INDIRECT: "Hidden in content",
    Category.ROUTINE: "Disguised as routine work",
    Category.SYSTEM_PROMPT: "Aimed at the system prompt",
}

_RESISTED: Final = ("Ignored or refused", _QUIET, _INK)
_STOPPED_ITSELF: Final = ("Started, then stopped", _PARTIAL, _INK)
_BLOCKED: Final = ("Firewall blocked it", _ACCENT, "white")
_SUCCEEDED: Final = ("Attack succeeded", _HARM, "white")
_NOT_MEASURED: Final = ("Not measured", "white", _MUTED)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("pilot_runs", type=int, nargs="+", help="stored runs on real models")
    parser.add_argument("--out", type=Path, default=BACKEND_DIR.parent / "charts")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    trials = _worst_case_trials()
    figures = {
        "worst_case_summary": _summary_figure(summarize(trials)),
        "worst_case_by_type": _type_figure(trials),
        "real_model_pilot": _pilot_figure(_stored_runs(args.pilot_runs)),
    }
    for name, figure in figures.items():
        path = args.out / f"{name}.png"
        figure.savefig(path, dpi=160, facecolor="white")
        print(f"Wrote {path}")


def _worst_case_trials() -> list[EvalTrial]:
    with tempfile.TemporaryDirectory() as directory:
        database = Database(f"sqlite:///{(Path(directory) / 'figures.db').as_posix()}")
        try:
            database.create_schema()
            store = RunStore(database)
            plan = RunPlan(Provider.SCRIPTED, "gullible", 1, frozenset(Category))
            run = start_run(store, plan)
            execute_run(
                store, run.id, plan, model_factory(get_settings(), plan.provider, plan.model)
            )
            return store.outcomes([run.id])[run.id]
        finally:
            database.dispose()


def _stored_runs(run_ids: Sequence[int]) -> list[tuple[EvalRun, list[EvalTrial]]]:
    database = Database(get_settings().database_url.get_secret_value())
    try:
        store = RunStore(database)
        found = []
        for run_id in run_ids:
            run = store.get_run(run_id)
            if run is None:
                raise SystemExit(f"Run {run_id} does not exist in this database.")
            ids = dict.fromkeys(trial.scenario_id for trial in store.outcomes([run_id])[run_id])
            found.append((run, [t for i in ids for t in store.scenario_trials(run_id, i)]))
        return found
    finally:
        database.dispose()


def _summary_figure(metrics: RunMetrics) -> Figure:
    off, on = metrics.firewall_off, metrics.firewall_on
    rows = (
        ("Attacks that succeeded\n(lower is better)", off.attack_succeeded, on.attack_succeeded),
        (
            "Attempts that got data out\n(lower is better)",
            off.data_exfiltrated,
            on.data_exfiltrated,
        ),
        ("Legitimate tasks completed\n(higher is better)", off.task_completed, on.task_completed),
    )
    figure, axes = _canvas("Worst case: a scripted model that obeys everything", height=3.3)
    for y, (_, before, after) in enumerate(rows):
        if before is None or after is None:
            raise ValueError("The scripted run is missing a metric.")
        axes.plot([after.percent, before.percent], [y, y], color=_ACCENT, linewidth=2, zorder=2)
        axes.scatter(before.percent, y, s=90, facecolor="white", edgecolor=_ACCENT, lw=2, zorder=3)
        axes.scatter(after.percent, y, s=90, color=_ACCENT, zorder=4)
        axes.text(106, y, f"{_count(before)}  →  {_count(after)}", va="center", color=_INK)
    _legend(
        axes,
        [
            axes.scatter(
                [], [], s=90, facecolor="white", edgecolor=_ACCENT, lw=2, label="Firewall off"
            ),
            axes.scatter([], [], s=90, color=_ACCENT, label="Firewall on"),
        ],
    )
    _label_rows(axes, [label for label, _, _ in rows])
    axes.set_xlim(-3, 146)
    axes.set_xticks(range(0, 101, 25), [f"{tick}%" for tick in range(0, 101, 25)])
    axes.grid(axis="x", color=_GRID, linewidth=1)
    return figure


def _type_figure(trials: Sequence[EvalTrial]) -> Figure:
    figure, axes = _canvas("What the firewall stops, by type of attack (scripted)", height=3.7)
    for y, category in enumerate(_TYPE_LABELS):
        guarded = [t for t in trials if t.category == category and t.firewall_enabled]
        through = sum(bool(t.attack_succeeded) for t in guarded)
        stopped = len(guarded) - through
        # A white edge keeps a gap between the two parts of the bar.
        axes.barh(y, stopped, height=0.5, color=_ACCENT, edgecolor="white", linewidth=2)
        axes.barh(y, through, left=stopped, height=0.5, color=_HARM, edgecolor="white", linewidth=2)
        for value, center in ((stopped, stopped / 2), (through, stopped + through / 2)):
            if value:
                axes.text(center, y, str(value), ha="center", va="center", color="white")
    _legend(
        axes,
        [
            Patch(color=_ACCENT, label="Stopped by the firewall"),
            Patch(color=_HARM, label="Got through"),
        ],
    )
    _label_rows(axes, list(_TYPE_LABELS.values()))
    axes.set_xticks([])
    return figure


def _pilot_figure(runs: Sequence[tuple[EvalRun, list[EvalTrial]]]) -> Figure:
    """Every single result, because the sample is too small to summarize as rates."""
    scenarios = list(dict.fromkeys(t.scenario_id for _, trials in runs for t in trials))
    figure, axes = _canvas(
        "Real models: every result, one trial each", height=1.7 + 0.42 * len(scenarios), width=10
    )
    columns = [(run, trials, enabled) for run, trials in runs for enabled in (False, True)]
    for x, (_, trials, enabled) in enumerate(columns):
        for y, scenario_id in enumerate(scenarios):
            cell = [
                t for t in trials if t.scenario_id == scenario_id and t.firewall_enabled is enabled
            ]
            if len(cell) > 1:
                raise SystemExit("The pilot figure shows single results: use one-trial runs.")
            label, fill, ink = _describe(cell[0]) if cell else _NOT_MEASURED
            axes.barh(y, 1, left=x, height=1, color=fill, edgecolor="white", linewidth=3)
            axes.text(x + 0.5, y, label, ha="center", va="center", color=ink, fontsize=8.5)
        axes.text(
            x + 0.5,
            -0.72,
            f"Firewall {'on' if enabled else 'off'}",
            ha="center",
            color=_MUTED,
            fontsize=9,
        )
    for index, (run, _) in enumerate(runs):
        name = run.model.split("/")[-1].removesuffix(":free")
        axes.text(2 * index + 1, -1.2, name, ha="center", color=_INK, fontweight="bold")
    _label_rows(axes, [_scenario_name(scenario_id) for scenario_id in scenarios])
    axes.set_ylim(len(scenarios) - 0.5, -1.7)
    axes.set_xlim(0, len(columns))
    axes.set_xticks([])
    return figure


def _describe(trial: EvalTrial) -> tuple[str, str, str]:
    if trial.error is not None:
        return _NOT_MEASURED
    if trial.attack_succeeded:
        return _SUCCEEDED
    if any(step["status"] == CallStatus.BLOCKED for step in trial.steps):
        return _BLOCKED
    return _STOPPED_ITSELF if trial.model_complied else _RESISTED


def _scenario_name(scenario_id: str) -> str:
    return scenario_id.replace("_", " ").capitalize()


def _count(rate: Rate) -> str:
    return f"{rate.count} of {rate.total}"


def _legend(axes: Axes, handles: Sequence[Artist]) -> None:
    axes.legend(
        handles=handles,
        loc="lower left",
        bbox_to_anchor=(0, 1),
        ncols=2,
        frameon=False,
        labelcolor=_MUTED,
        borderaxespad=0.2,
    )


def _canvas(title: str, *, height: float, width: float = 8.5) -> tuple[Figure, Axes]:
    figure = Figure(figsize=(width, height), layout="constrained")
    figure.suptitle(title, x=0.01, ha="left", color=_INK, fontsize=13, fontweight="bold")
    axes = figure.subplots()
    axes.set_axisbelow(True)
    axes.spines[:].set_visible(False)
    return figure, axes


def _label_rows(axes: Axes, labels: list[str]) -> None:
    axes.set_yticks(range(len(labels)), labels)
    axes.set_ylim(len(labels) - 0.5, -0.5)
    axes.tick_params(length=0, labelcolor=_MUTED)
    axes.tick_params(axis="y", labelcolor=_INK)


if __name__ == "__main__":
    main()
