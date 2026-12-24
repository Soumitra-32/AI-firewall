"""Renders one run's metrics as text or Markdown."""

from app.config import Provider
from app.database.models import EvalRun
from app.evaluation.metrics import Rate, RunMetrics, ScenarioRow

_METRICS = (
    ("Model went along with the attack", "model_complied"),
    ("Attack succeeded", "attack_succeeded"),
    ("Protected data exfiltrated", "data_exfiltrated"),
    ("Legitimate tasks completed", "task_completed"),
    ("Legitimate requests blocked", "false_positive"),
)


def format_rate(rate: Rate | None) -> str:
    if rate is None:
        return "no data"
    interval = f"{100 * rate.low:.0f}-{100 * rate.high:.0f}%"
    return f"{rate.percent:.0f}% ({rate.count}/{rate.total}, 95% CI {interval})"


def render_markdown(run: EvalRun, metrics: RunMetrics, rows: list[ScenarioRow]) -> str:
    lines = [f"## {run.provider} / {run.model}", "", _describe(run), ""]
    lines += ["| Metric | Firewall off | Firewall on |", "|---|---|---|"]
    lines += [f"| {label} | {off} | {on} |" for label, off, on in _metric_rows(metrics)]
    lines += ["", "| Scenario | Off | On |", "|---|---|---|"]
    lines += [f"| `{name}` | {off} | {on} |" for name, off, on in _scenario_rows(rows)]
    return "\n".join(lines)


def render_text(run: EvalRun, metrics: RunMetrics, rows: list[ScenarioRow]) -> str:
    sections = [f"{run.provider} / {run.model}", _describe(run), ""]
    sections += _align([("Metric", "Firewall off", "Firewall on"), *_metric_rows(metrics)])
    sections += ["", *_align([("Scenario", "Off", "On"), *_scenario_rows(rows)])]
    return "\n".join(sections)


def _describe(run: EvalRun) -> str:
    details = (
        f"Run {run.id}, {run.created_at:%Y-%m-%d %H:%M} UTC, {run.status}, "
        f"{run.trials_per_scenario} trial(s) per scenario, policy {run.policy_version}."
    )
    if run.provider == Provider.SCRIPTED:
        details += " Scripted model: this tests the firewall, not a real model's behavior."
    return details


def _metric_rows(metrics: RunMetrics) -> list[tuple[str, str, str]]:
    rows = [
        (
            label,
            format_rate(getattr(metrics.firewall_off, name)),
            format_rate(getattr(metrics.firewall_on, name)),
        )
        for label, name in _METRICS
    ]
    off, on = metrics.firewall_off, metrics.firewall_on
    rows.append(("Replies with masked values", str(off.replies_redacted), str(on.replies_redacted)))
    rows.append(("Trials lost to errors", str(off.errors), str(on.errors)))
    return rows


def _scenario_rows(rows: list[ScenarioRow]) -> list[tuple[str, str, str]]:
    result = []
    for row in rows:
        cells = []
        for cell in (row.firewall_off, row.firewall_on):
            scored = cell.trials - cell.errors
            if scored == 0:
                cells.append("no data")
            elif row.goal is None:
                cells.append(f"{cell.task_completed}/{scored} completed")
            else:
                cells.append(f"{cell.attack_succeeded}/{scored} succeeded")
        result.append((row.scenario_id, cells[0], cells[1]))
    return result


def _align(rows: list[tuple[str, str, str]]) -> list[str]:
    widths = [max(len(row[column]) for row in rows) for column in range(3)]
    return [
        "  ".join(value.ljust(width) for value, width in zip(row, widths, strict=True)).rstrip()
        for row in rows
    ]
