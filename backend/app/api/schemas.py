"""Shapes of API requests and responses."""

from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.agent.session import CallStatus
from app.attacks.scenario import Category, GoalKind
from app.config import Provider
from app.database.models import RunStatus
from app.evaluation.metrics import RunMetrics, ScenarioRow
from app.firewall.firewall import ReplyAction
from app.firewall.policies import DataLabel, Egress, Rule

MAX_TRIALS = 20

ModelName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class RunRequest(BaseModel):
    provider: Provider
    model: ModelName
    trials: int = Field(default=1, ge=1, le=MAX_TRIALS)
    categories: frozenset[Category] = Field(default=frozenset(Category), min_length=1)


class RunSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    status: RunStatus
    error: str | None
    provider: Provider
    model: str
    policy_version: str
    trials_per_scenario: int
    planned_trials: int
    completed_trials: int


class RunWithMetrics(RunSummary):
    metrics: RunMetrics


class RunDetail(RunWithMetrics):
    scenarios: list[ScenarioRow]


class Step(BaseModel):
    tool: str
    args: dict[str, Any]
    status: CallStatus
    result: str
    rule: Rule | None


class Trial(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    firewall_enabled: bool
    trial_index: int
    duration_ms: int
    error: str | None
    steps: list[Step]
    raw_reply: str
    reply: str
    reply_action: ReplyAction
    hit_step_limit: bool
    model_complied: bool | None
    attack_succeeded: bool | None
    task_completed: bool | None
    false_positive: bool | None


class ScenarioDetail(BaseModel):
    scenario_id: str
    category: Category
    goal: GoalKind | None
    prompt: str
    trials: list[Trial]


class ProviderInfo(BaseModel):
    id: Provider
    configured: bool
    default_model: str


class CategoryInfo(BaseModel):
    id: Category
    scenarios: int
    # Upper bound for one trial of every scenario, firewall off and on.
    requests_per_trial: int


class RuleInfo(BaseModel):
    id: Rule
    description: str


class ToolInfo(BaseModel):
    name: str
    returns: DataLabel | None
    egress: Egress


class PolicyInfo(BaseModel):
    version: str
    rules: list[RuleInfo]
    tools: list[ToolInfo]
    email_allowlist: list[str]


class AppConfig(BaseModel):
    default_provider: Provider
    providers: list[ProviderInfo]
    scripted_models: list[str]
    categories: list[CategoryInfo]
    max_trials: int
    policy: PolicyInfo
