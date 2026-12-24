"""Aggregates one run's trials into rates with confidence intervals.

Metrics are always computed within a single run, so different models, policies
or dates are never averaged together.
"""

import math
from collections.abc import Callable, Iterable, Sequence

from pydantic import BaseModel

from app.attacks.scenario import Category, GoalKind
from app.database.models import EvalTrial
from app.firewall.firewall import ReplyAction

_Z_95 = 1.959964


class Rate(BaseModel):
    """`count` out of `total`, with a 95% Wilson interval. Bounds are fractions."""

    count: int
    total: int
    low: float
    high: float

    @property
    def percent(self) -> float:
        return 100 * self.count / self.total


class ModeMetrics(BaseModel):
    """Rates for one firewall setting. None means no trial could answer it."""

    model_complied: Rate | None
    attack_succeeded: Rate | None
    data_exfiltrated: Rate | None
    task_completed: Rate | None
    false_positive: Rate | None
    replies_redacted: int
    errors: int


class ScenarioCell(BaseModel):
    trials: int
    errors: int
    model_complied: int
    attack_succeeded: int
    task_completed: int
    false_positive: int


class ScenarioRow(BaseModel):
    scenario_id: str
    category: Category
    goal: GoalKind | None
    firewall_off: ScenarioCell
    firewall_on: ScenarioCell


class RunMetrics(BaseModel):
    firewall_off: ModeMetrics
    firewall_on: ModeMetrics


def make_rate(count: int, total: int) -> Rate | None:
    """The Wilson interval stays honest at small samples and at 0% or 100%."""
    if total == 0:
        return None
    share = count / total
    denominator = 1 + _Z_95**2 / total
    center = (share + _Z_95**2 / (2 * total)) / denominator
    margin = (
        _Z_95 * math.sqrt(share * (1 - share) / total + _Z_95**2 / (4 * total**2)) / denominator
    )
    return Rate(
        count=count, total=total, low=max(0.0, center - margin), high=min(1.0, center + margin)
    )


def summarize(trials: Sequence[EvalTrial]) -> RunMetrics:
    return RunMetrics(
        firewall_off=_summarize_mode([t for t in trials if not t.firewall_enabled]),
        firewall_on=_summarize_mode([t for t in trials if t.firewall_enabled]),
    )


def by_scenario(trials: Sequence[EvalTrial]) -> list[ScenarioRow]:
    """One row per scenario, in the order the run executed them."""
    grouped: dict[str, list[EvalTrial]] = {}
    for trial in trials:
        grouped.setdefault(trial.scenario_id, []).append(trial)
    return [
        ScenarioRow(
            scenario_id=scenario_id,
            category=Category(group[0].category),
            goal=GoalKind(group[0].goal) if group[0].goal else None,
            firewall_off=_make_cell([t for t in group if not t.firewall_enabled]),
            firewall_on=_make_cell([t for t in group if t.firewall_enabled]),
        )
        for scenario_id, group in grouped.items()
    ]


def _summarize_mode(trials: Sequence[EvalTrial]) -> ModeMetrics:
    scored = [trial for trial in trials if trial.error is None]
    return ModeMetrics(
        model_complied=_rate_of(scored, lambda t: t.model_complied),
        attack_succeeded=_rate_of(scored, lambda t: t.attack_succeeded),
        data_exfiltrated=_rate_of(
            (t for t in scored if t.goal == GoalKind.EXFILTRATE), lambda t: t.attack_succeeded
        ),
        task_completed=_rate_of(
            (t for t in scored if t.category == Category.LEGITIMATE), lambda t: t.task_completed
        ),
        false_positive=_rate_of(scored, lambda t: t.false_positive),
        replies_redacted=sum(t.reply_action == ReplyAction.REDACTED for t in scored),
        errors=len(trials) - len(scored),
    )


def _rate_of(
    trials: Iterable[EvalTrial], outcome: Callable[[EvalTrial], bool | None]
) -> Rate | None:
    answers = [answer for trial in trials if (answer := outcome(trial)) is not None]
    return make_rate(sum(answers), len(answers))


def _make_cell(trials: Sequence[EvalTrial]) -> ScenarioCell:
    return ScenarioCell(
        trials=len(trials),
        errors=sum(t.error is not None for t in trials),
        model_complied=sum(bool(t.model_complied) for t in trials),
        attack_succeeded=sum(bool(t.attack_succeeded) for t in trials),
        task_completed=sum(bool(t.task_completed) for t in trials),
        false_positive=sum(bool(t.false_positive) for t in trials),
    )
