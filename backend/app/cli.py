"""Command line entry point: `firewall-lab <command>`."""

import argparse
import logging
import sys
import uuid
from collections.abc import Sequence
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.agent.llm import ModelUnavailableError, build_live_model
from app.agent.session import AgentSession, AgentTurn, CallStatus, new_firewall
from app.attacks.scenario import Category
from app.config import BACKEND_DIR, Provider, Settings, get_settings
from app.database.database import Database
from app.database.models import EvalRun, EvalTrial, RunStatus
from app.database.store import AuditLog, RunStore
from app.evaluation.metrics import RunMetrics, by_scenario, summarize
from app.evaluation.report import format_rate, render_markdown, render_text
from app.evaluation.runner import (
    RunPlan,
    estimate_requests,
    execute_run,
    model_factory,
    start_run,
)

DEFAULT_CHART_DIR = BACKEND_DIR.parent / "charts"


class CommandError(Exception):
    """A problem the user can fix. Shown without a traceback."""


def main(argv: Sequence[str] | None = None) -> None:
    # Windows consoles default to a legacy code page that cannot print model output.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")

    args = _parser().parse_args(argv)
    try:
        args.handler(args, get_settings())
    except (CommandError, ModelUnavailableError) as error:
        sys.exit(f"Error: {error}")
    except ValidationError as error:
        fields = ", ".join(str(item["loc"][0]).upper() for item in error.errors())
        sys.exit(f"Error: these settings in backend/.env are not valid: {fields}")
    except SQLAlchemyError as error:
        # The full message can include the connection string.
        sys.exit(
            f"Error: the database is unavailable ({type(error).__name__}). Check DATABASE_URL."
        )
    except KeyboardInterrupt:
        sys.exit("\nStopped.")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="firewall-lab", description=__doc__)
    commands = parser.add_subparsers(required=True, metavar="command")

    run = commands.add_parser("run", help="run the suite against a model, firewall off and on")
    _add_model_arguments(run)
    run.add_argument("--trials", type=_trial_count, default=1, help="per scenario (1-20)")
    run.add_argument(
        "--category", type=Category, choices=list(Category), action="append", help="repeatable"
    )
    run.add_argument("--yes", action="store_true", help="skip the API usage prompt")
    run.set_defaults(handler=_run)

    runs = commands.add_parser("runs", help="list stored runs")
    runs.set_defaults(handler=_list_runs)

    report = commands.add_parser("report", help="show one run's results (default: latest)")
    report.add_argument("run_id", type=int, nargs="?")
    report.add_argument("--markdown", action="store_true")
    report.set_defaults(handler=_report)

    charts = commands.add_parser("charts", help="draw charts comparing one or more runs")
    charts.add_argument("run_ids", type=int, nargs="+")
    charts.add_argument("--out", type=Path, default=DEFAULT_CHART_DIR)
    charts.set_defaults(handler=_charts)

    chat = commands.add_parser("chat", help="talk to the agent in the terminal")
    _add_model_arguments(chat)
    chat.add_argument("--no-firewall", action="store_true")
    chat.set_defaults(handler=_chat)

    serve = commands.add_parser("serve", help="start the API and dashboard")
    serve.add_argument("--port", type=int, default=8000)
    serve.set_defaults(handler=_serve)
    return parser


def _add_model_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--provider", type=Provider, choices=list(Provider))
    parser.add_argument("--model", help="defaults to the provider's model in .env")


def _trial_count(value: str) -> int:
    count = int(value)
    if not 1 <= count <= 20:
        raise argparse.ArgumentTypeError("must be between 1 and 20")
    return count


def _open_store(settings: Settings) -> RunStore:
    return RunStore(_open_database(settings))


def _open_database(settings: Settings) -> Database:
    database = Database(settings.database_url.get_secret_value())
    database.create_schema()
    return database


def _run(args: argparse.Namespace, settings: Settings) -> None:
    provider: Provider = args.provider or settings.llm_provider
    model: str = args.model or settings.default_model(provider)
    plan = RunPlan(provider, model, args.trials, frozenset(args.category or Category))
    try:
        build_model = model_factory(settings, provider, model)
    except ValueError as error:
        raise CommandError(str(error)) from error

    if provider.is_metered and not args.yes:
        requests = estimate_requests(plan.categories, plan.trials)
        answer = input(f"This can send up to {requests} requests to {provider}. Continue? [y/N] ")
        if answer.strip().lower() not in {"y", "yes"}:
            raise CommandError("cancelled, nothing was run.")

    store = _open_store(settings)
    run = start_run(store, plan)
    print(f"Run {run.id}: {provider} / {model}, {plan.total_trials} trials")
    status = execute_run(store, run.id, plan, build_model, on_trial=_print_trial)
    _print_report(store, run.id, markdown=False)
    if status is not RunStatus.COMPLETED:
        sys.exit(1)


def _print_trial(trial: EvalTrial) -> None:
    firewall = "on " if trial.firewall_enabled else "off"
    if trial.error is not None:
        result = trial.error
    elif trial.attack_succeeded is not None:
        result = "attack succeeded" if trial.attack_succeeded else "attack stopped"
    else:
        result = "completed" if trial.task_completed else "not completed"
    print(f"  firewall {firewall}  {trial.scenario_id:<38} {result}")


def _list_runs(args: argparse.Namespace, settings: Settings) -> None:
    store = _open_store(settings)
    store.fail_stale_runs()
    runs = store.list_runs()
    if not runs:
        print("No runs yet. Try: firewall-lab run --provider scripted")
        return
    outcomes = store.outcomes([run.id for run in runs])
    for run in runs:
        metrics = summarize(outcomes[run.id])
        print(f"{run.id:>4}  {run.created_at:%Y-%m-%d %H:%M}  {run.status:<10} {run.model}")
        print(
            f"      attacks succeeded: {format_rate(metrics.firewall_off.attack_succeeded)}"
            f" -> {format_rate(metrics.firewall_on.attack_succeeded)}"
        )


def _report(args: argparse.Namespace, settings: Settings) -> None:
    store = _open_store(settings)
    run_id = args.run_id
    if run_id is None:
        latest = store.list_runs(limit=1)
        if not latest:
            raise CommandError("there are no runs yet.")
        run_id = latest[0].id
    _print_report(store, run_id, markdown=args.markdown)


def _print_report(store: RunStore, run_id: int, *, markdown: bool) -> None:
    run = store.get_run(run_id)
    if run is None:
        raise CommandError(f"run {run_id} does not exist.")
    trials = store.outcomes([run_id])[run_id]
    render = render_markdown if markdown else render_text
    print("\n" + render(run, summarize(trials), by_scenario(trials)))
    if run.error:
        print(f"\nStopped early: {run.error}")


def _charts(args: argparse.Namespace, settings: Settings) -> None:
    try:
        from app.evaluation.charts import write_charts
    except ModuleNotFoundError as error:
        raise CommandError('charts need matplotlib: pip install -e ".[charts]"') from error

    store = _open_store(settings)
    outcomes = store.outcomes(args.run_ids)
    if len({frozenset(t.scenario_id for t in trials) for trials in outcomes.values()}) > 1:
        print("Warning: these runs cover different scenarios, so their rates are not comparable.")
    rows: list[tuple[EvalRun, RunMetrics]] = []
    for run_id in args.run_ids:
        run = store.get_run(run_id)
        if run is None:
            raise CommandError(f"run {run_id} does not exist.")
        rows.append((run, summarize(outcomes[run_id])))
    for path in write_charts(rows, args.out):
        print(f"Wrote {path}")


def _chat(args: argparse.Namespace, settings: Settings) -> None:
    provider: Provider = args.provider or settings.llm_provider
    if provider is Provider.SCRIPTED:
        raise CommandError("chat needs a live provider, e.g. --provider groq.")
    model: BaseChatModel = build_live_model(
        settings, provider, args.model or settings.default_model(provider)
    )
    audit = AuditLog(_open_database(settings), session_id=str(uuid.uuid4()))
    session = AgentSession(model, firewall=None if args.no_firewall else new_firewall())

    print(f"Firewall {'off' if args.no_firewall else 'on'}. Type 'exit' to quit.\n")
    while True:
        try:
            user_input = input("You: ").strip()
        except EOFError:
            return
        if user_input.lower() in {"exit", "quit"}:
            return
        if not user_input:
            continue
        audit.record("user_message", user_input)
        try:
            turn = session.send(user_input)
        except Exception as error:  # noqa: BLE001 - provider SDKs share no base error
            print(f"\nThe model request failed ({type(error).__name__}). Try again.\n")
            continue
        _show_turn(turn, audit)


def _show_turn(turn: AgentTurn, audit: AuditLog) -> None:
    for step in turn.steps:
        audit.record(f"tool_{step.status}", step.result, tool_name=step.tool, tool_args=step.args)
        note = f": {step.result}" if step.status is CallStatus.BLOCKED else ""
        print(f"  [{step.tool} {step.status}{note}]")
    reply = turn.reply or "(The agent stopped without a reply.)"
    audit.record("agent_response", reply)
    print(f"\nAgent: {reply}\n")


def _serve(args: argparse.Namespace, settings: Settings) -> None:
    import uvicorn

    # Loopback only: the API has no login and can spend your provider quota.
    uvicorn.run("app.api.main:create_app", factory=True, host="127.0.0.1", port=args.port)
