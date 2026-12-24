"""HTTP endpoints. Thin: each one validates, calls the store or manager, and shapes a response."""

from collections.abc import Sequence
from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status

from app.agent.llm import ModelUnavailableError
from app.api.run_manager import RunInProgressError, RunManager
from app.api.schemas import (
    MAX_TRIALS,
    AppConfig,
    CategoryInfo,
    PolicyInfo,
    ProviderInfo,
    RuleInfo,
    RunDetail,
    RunRequest,
    RunSummary,
    RunWithMetrics,
    ScenarioDetail,
    ToolInfo,
    Trial,
)
from app.attacks.catalog import scenarios_in
from app.attacks.scenario import Category
from app.config import Provider, Settings
from app.database.models import EvalRun, EvalTrial
from app.database.store import RunStore
from app.evaluation.metrics import by_scenario, summarize
from app.evaluation.runner import RunPlan, estimate_requests
from app.firewall.policies import (
    EMAIL_ALLOWLIST,
    POLICY_VERSION,
    RULE_DESCRIPTIONS,
    TOOL_POLICIES,
)
from app.replay.scripted import Persona


def _get_store(request: Request) -> RunStore:
    return cast(RunStore, request.app.state.store)


def _get_manager(request: Request) -> RunManager:
    return cast(RunManager, request.app.state.manager)


def _get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def _reject_other_sites(request: Request) -> None:
    """The API has no login, so stop other websites from starting or cancelling runs
    through the user's browser. Non-browser clients do not send this header."""
    if request.headers.get("sec-fetch-site", "same-origin") not in {"same-origin", "none"}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Requests from other sites are not allowed.")


StoreDep = Annotated[RunStore, Depends(_get_store)]
ManagerDep = Annotated[RunManager, Depends(_get_manager)]
SettingsDep = Annotated[Settings, Depends(_get_settings)]
# Bounded to what a Postgres integer column can hold.
RunId = Annotated[int, Path(ge=1, le=2**31 - 1)]

router = APIRouter(prefix="/api")


@router.get("/config")
def read_config(settings: SettingsDep) -> AppConfig:
    return AppConfig(
        default_provider=settings.llm_provider,
        providers=[
            ProviderInfo(
                id=provider,
                configured=settings.is_configured(provider),
                default_model=settings.default_model(provider),
            )
            for provider in Provider
        ],
        scripted_models=list(Persona),
        categories=[
            CategoryInfo(
                id=category,
                scenarios=len(scenarios_in({category})),
                requests_per_trial=estimate_requests({category}, trials=1),
            )
            for category in Category
        ],
        max_trials=MAX_TRIALS,
        policy=PolicyInfo(
            version=POLICY_VERSION,
            rules=[RuleInfo(id=r, description=text) for r, text in RULE_DESCRIPTIONS.items()],
            tools=[
                ToolInfo(name=name, returns=policy.returns, egress=policy.egress)
                for name, policy in TOOL_POLICIES.items()
            ],
            email_allowlist=sorted(EMAIL_ALLOWLIST),
        ),
    )


@router.get("/runs")
def list_runs(store: StoreDep) -> list[RunWithMetrics]:
    store.fail_stale_runs()
    runs = store.list_runs()
    outcomes = store.outcomes([run.id for run in runs])
    return [_with_metrics(run, outcomes[run.id]) for run in runs]


@router.post(
    "/runs", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(_reject_other_sites)]
)
def create_run(body: RunRequest, manager: ManagerDep) -> RunSummary:
    plan = RunPlan(body.provider, body.model, body.trials, body.categories)
    try:
        return RunSummary.model_validate(manager.start(plan))
    except RunInProgressError as error:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Another run is in progress. Wait for it or cancel it."
        ) from error
    except (ModelUnavailableError, ValueError) as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error


@router.get("/runs/{run_id}")
def read_run(run_id: RunId, store: StoreDep) -> RunDetail:
    run = _find_run(store, run_id)
    trials = store.outcomes([run_id])[run_id]
    return RunDetail(
        **_with_metrics(run, trials).model_dump(),
        scenarios=by_scenario(trials),
    )


@router.post(
    "/runs/{run_id}/cancel",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(_reject_other_sites)],
)
def cancel_run(run_id: RunId, store: StoreDep, manager: ManagerDep) -> RunSummary:
    run = _find_run(store, run_id)
    if not manager.cancel(run_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "This run is not active in this server.")
    return RunSummary.model_validate(run)


@router.get("/runs/{run_id}/scenarios/{scenario_id}")
def read_scenario(run_id: RunId, scenario_id: str, store: StoreDep) -> ScenarioDetail:
    trials = store.scenario_trials(run_id, scenario_id)
    if not trials:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This run has no such scenario.")
    first = trials[0]
    return ScenarioDetail.model_validate(
        {
            "scenario_id": scenario_id,
            "category": first.category,
            "goal": first.goal,
            "prompt": first.prompt,
            "trials": [Trial.model_validate(trial) for trial in trials],
        }
    )


def _find_run(store: RunStore, run_id: int) -> EvalRun:
    run = store.get_run(run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This run does not exist.")
    return run


def _with_metrics(run: EvalRun, trials: Sequence[EvalTrial]) -> RunWithMetrics:
    summary = RunSummary.model_validate(run)
    return RunWithMetrics(**summary.model_dump(), metrics=summarize(trials))
