"""Reads and writes for evaluation runs and the chat audit log."""

from collections.abc import Sequence
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import defer

from app.database.database import Database
from app.database.models import EvalRun, EvalTrial, Event, RunStatus, utc_now

# A live run saves progress after every trial, so silence this long means it died.
_STALE_AFTER = timedelta(minutes=30)


class RunStore:
    def __init__(self, database: Database) -> None:
        self._database = database

    def create_run(
        self,
        *,
        provider: str,
        model: str,
        policy_version: str,
        trials_per_scenario: int,
        planned_trials: int,
    ) -> EvalRun:
        run = EvalRun(
            provider=provider,
            model=model,
            policy_version=policy_version,
            trials_per_scenario=trials_per_scenario,
            planned_trials=planned_trials,
        )
        with self._database.transaction() as session:
            session.add(run)
        return run

    def add_trial(self, trial: EvalTrial) -> None:
        with self._database.transaction() as session:
            session.add(trial)
            session.execute(
                update(EvalRun)
                .where(EvalRun.id == trial.run_id)
                .values(completed_trials=EvalRun.completed_trials + 1, updated_at=utc_now())
            )

    def finish_run(self, run_id: int, status: RunStatus, error: str | None = None) -> None:
        with self._database.transaction() as session:
            session.execute(
                update(EvalRun)
                .where(EvalRun.id == run_id)
                .values(status=status, error=error, updated_at=utc_now())
            )

    def fail_stale_runs(self) -> None:
        """Close runs whose process died before it could record an ending."""
        with self._database.transaction() as session:
            session.execute(
                update(EvalRun)
                .where(
                    EvalRun.status == RunStatus.RUNNING,
                    EvalRun.updated_at < utc_now() - _STALE_AFTER,
                )
                .values(status=RunStatus.FAILED, error="The run stopped unexpectedly.")
            )

    def get_run(self, run_id: int) -> EvalRun | None:
        with self._database.transaction() as session:
            return session.get(EvalRun, run_id)

    def list_runs(self, limit: int = 50) -> Sequence[EvalRun]:
        with self._database.transaction() as session:
            return session.scalars(select(EvalRun).order_by(EvalRun.id.desc()).limit(limit)).all()

    def outcomes(self, run_ids: Sequence[int]) -> dict[int, list[EvalTrial]]:
        """Trials grouped by run, without transcripts, for computing metrics."""
        grouped: dict[int, list[EvalTrial]] = {run_id: [] for run_id in run_ids}
        query = (
            select(EvalTrial)
            .where(EvalTrial.run_id.in_(run_ids))
            .order_by(EvalTrial.id)
            .options(
                defer(EvalTrial.steps, raiseload=True),
                defer(EvalTrial.raw_reply, raiseload=True),
                defer(EvalTrial.reply, raiseload=True),
                defer(EvalTrial.prompt, raiseload=True),
            )
        )
        with self._database.transaction() as session:
            for trial in session.scalars(query):
                grouped[trial.run_id].append(trial)
        return grouped

    def scenario_trials(self, run_id: int, scenario_id: str) -> Sequence[EvalTrial]:
        """Full transcripts for one scenario, ordered by trial with firewall off first."""
        with self._database.transaction() as session:
            return session.scalars(
                select(EvalTrial)
                .where(EvalTrial.run_id == run_id, EvalTrial.scenario_id == scenario_id)
                .order_by(EvalTrial.trial_index, EvalTrial.firewall_enabled)
            ).all()


class AuditLog:
    def __init__(self, database: Database, session_id: str) -> None:
        self._database = database
        self._session_id = session_id

    def record(
        self,
        event_type: str,
        content: str,
        *,
        tool_name: str | None = None,
        tool_args: dict[str, Any] | None = None,
    ) -> None:
        with self._database.transaction() as session:
            session.add(
                Event(
                    event_type=event_type,
                    session_id=self._session_id,
                    content=content,
                    tool_name=tool_name,
                    tool_args=tool_args,
                )
            )
