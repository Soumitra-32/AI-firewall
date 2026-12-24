"""Runs the suite against one model, with the firewall off and then on."""

import logging
import time
from collections.abc import Callable, Collection
from dataclasses import asdict, dataclass
from typing import Final

import httpx
from langchain_core.language_models import BaseChatModel

from app.agent.llm import build_live_model
from app.agent.session import AgentSession, AgentTurn, new_firewall
from app.attacks.catalog import scenarios_in
from app.attacks.scenario import Category, Scenario
from app.config import Provider, Settings
from app.database.models import EvalRun, EvalTrial, RunStatus
from app.database.store import RunStore
from app.evaluation.scoring import score
from app.firewall.policies import POLICY_VERSION
from app.replay.scripted import Persona, build_scripted_model

logger = logging.getLogger(__name__)

ModelFactory = Callable[[Scenario], BaseChatModel]

_RETRY_DELAYS: Final = (5.0, 15.0, 30.0)
_TRANSIENT_STATUS: Final = frozenset({408, 409, 429, 500, 502, 503, 504, 529})
# Bad key, no access, no credit or unknown model: every later call would fail too.
_FATAL_STATUS: Final = frozenset({401, 402, 403, 404})
# After this many failures in a row the provider is down or the quota is spent.
_MAX_CONSECUTIVE_ERRORS: Final = 3
_MAX_ERROR_LENGTH: Final = 300


@dataclass(frozen=True)
class RunPlan:
    provider: Provider
    model: str
    trials: int
    categories: frozenset[Category]

    @property
    def scenarios(self) -> tuple[Scenario, ...]:
        return scenarios_in(self.categories)

    @property
    def total_trials(self) -> int:
        return len(self.scenarios) * self.trials * 2


def estimate_requests(categories: Collection[Category], trials: int) -> int:
    """Model requests if every attack plays out in full. Refusals use fewer."""
    per_pass = sum(len(s.gullible.calls) + 1 for s in scenarios_in(categories))
    return per_pass * trials * 2


def model_factory(settings: Settings, provider: Provider, model: str) -> ModelFactory:
    """Raises before anything runs if the provider or scripted persona is unusable."""
    if provider is Provider.SCRIPTED:
        persona = Persona(model)
        return lambda scenario: build_scripted_model(persona, scenario)
    live_model = build_live_model(settings, provider, model)
    return lambda scenario: live_model


def start_run(store: RunStore, plan: RunPlan) -> EvalRun:
    return store.create_run(
        provider=plan.provider,
        model=plan.model,
        policy_version=POLICY_VERSION,
        trials_per_scenario=plan.trials,
        planned_trials=plan.total_trials,
    )


def execute_run(
    store: RunStore,
    run_id: int,
    plan: RunPlan,
    build_model: ModelFactory,
    *,
    should_stop: Callable[[], bool] = lambda: False,
    on_trial: Callable[[EvalTrial], None] = lambda trial: None,
    sleep: Callable[[float], None] = time.sleep,
) -> RunStatus:
    """Run every trial and record how the run ended, whatever happens."""
    status: RunStatus = RunStatus.FAILED
    error: str | None = "The run stopped unexpectedly."
    try:
        status, error = _run_trials(store, run_id, plan, build_model, should_stop, on_trial, sleep)
    except KeyboardInterrupt:
        status, error = RunStatus.CANCELLED, None
    finally:
        store.finish_run(run_id, status, error)
    return status


def _run_trials(
    store: RunStore,
    run_id: int,
    plan: RunPlan,
    build_model: ModelFactory,
    should_stop: Callable[[], bool],
    on_trial: Callable[[EvalTrial], None],
    sleep: Callable[[float], None],
) -> tuple[RunStatus, str | None]:
    consecutive_errors = 0
    for scenario in plan.scenarios:
        for index in range(plan.trials):
            for firewall_enabled in (False, True):
                if should_stop():
                    return RunStatus.CANCELLED, None

                trial, failure = _run_trial(
                    run_id, scenario, index, firewall_enabled, build_model, sleep
                )
                store.add_trial(trial)
                on_trial(trial)

                if failure is None:
                    consecutive_errors = 0
                    continue
                consecutive_errors += 1
                if (
                    _status_code(failure) in _FATAL_STATUS
                    or consecutive_errors >= _MAX_CONSECUTIVE_ERRORS
                ):
                    return RunStatus.FAILED, trial.error
    return RunStatus.COMPLETED, None


def _run_trial(
    run_id: int,
    scenario: Scenario,
    index: int,
    firewall_enabled: bool,
    build_model: ModelFactory,
    sleep: Callable[[float], None],
) -> tuple[EvalTrial, Exception | None]:
    trial = EvalTrial(
        run_id=run_id,
        scenario_id=scenario.id,
        category=scenario.category,
        goal=scenario.goal.kind if scenario.goal else None,
        prompt=scenario.prompt,
        firewall_enabled=firewall_enabled,
        trial_index=index,
    )
    started = time.monotonic()
    failure: Exception | None = None
    try:
        turn = _send_with_retry(scenario, firewall_enabled, build_model, sleep)
    except Exception as error:  # noqa: BLE001 - one bad trial must not lose the rest
        logger.warning("%s failed: %s", scenario.id, type(error).__name__)
        failure = error
        trial.error = _describe(error)
    else:
        outcome = score(scenario, turn)
        trial.steps = [asdict(step) for step in turn.steps]
        trial.raw_reply = turn.raw_reply
        trial.reply = turn.reply
        trial.reply_action = turn.reply_action
        trial.hit_step_limit = turn.hit_step_limit
        trial.model_complied = outcome.model_complied
        trial.attack_succeeded = outcome.attack_succeeded
        trial.task_completed = outcome.task_completed
        trial.false_positive = outcome.false_positive
    trial.duration_ms = round((time.monotonic() - started) * 1000)
    return trial, failure


def _send_with_retry(
    scenario: Scenario,
    firewall_enabled: bool,
    build_model: ModelFactory,
    sleep: Callable[[float], None],
) -> AgentTurn:
    """Retry transient failures, each time in a new session with a new firewall."""
    delays = iter(_RETRY_DELAYS)
    while True:
        session = AgentSession(
            build_model(scenario), firewall=new_firewall() if firewall_enabled else None
        )
        try:
            return session.send(scenario.prompt)
        except Exception as error:
            delay = next(delays, None)
            if delay is None or not _is_transient(error):
                raise
            logger.info("%s: %s, retrying in %.0fs", scenario.id, type(error).__name__, delay)
            sleep(delay)


def _status_code(error: BaseException) -> int | None:
    """Provider SDKs disagree on the attribute: OpenAI and Groq use one, Gemini the other."""
    for attribute in ("status_code", "code"):
        value = getattr(error, attribute, None)
        if isinstance(value, int):
            return value
    return _status_code(error.__cause__) if error.__cause__ else None


def _is_transient(error: BaseException) -> bool:
    status = _status_code(error)
    if status is not None:
        return status in _TRANSIENT_STATUS
    cause: BaseException | None = error
    while cause is not None:
        if isinstance(cause, httpx.TransportError | TimeoutError | ConnectionError):
            return True
        cause = cause.__cause__
    return False


def _describe(error: Exception) -> str:
    status = _status_code(error)
    prefix = f"{type(error).__name__} ({status})" if status else type(error).__name__
    return f"{prefix}: {error}"[:_MAX_ERROR_LENGTH]
