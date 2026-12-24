"""Runs evaluations in the background, one at a time."""

import logging
import threading

from app.config import Settings
from app.database.models import EvalRun
from app.database.store import RunStore
from app.evaluation.runner import (
    ModelFactory,
    RunPlan,
    execute_run,
    model_factory,
    start_run,
)

logger = logging.getLogger(__name__)


class RunInProgressError(Exception):
    """Another run is active. Running two would compete for the same rate limit."""


class RunManager:
    def __init__(self, store: RunStore, settings: Settings) -> None:
        self._store = store
        self._settings = settings
        self._lock = threading.Lock()
        self._active: _ActiveRun | None = None

    def start(self, plan: RunPlan) -> EvalRun:
        """Raises ModelUnavailableError or ValueError before anything is stored."""
        build_model = model_factory(self._settings, plan.provider, plan.model)
        with self._lock:
            if self._active is not None and self._active.is_alive():
                raise RunInProgressError
            run = start_run(self._store, plan)
            self._active = _ActiveRun(self._store, run.id, plan, build_model)
            self._active.start()
        return run

    def cancel(self, run_id: int) -> bool:
        """Ask a run to stop after its current trial. False if it is not running here."""
        with self._lock:
            active = self._active
            if active is None or active.run_id != run_id or not active.is_alive():
                return False
            active.stop_requested.set()
            return True

    def shutdown(self) -> None:
        with self._lock:
            active = self._active
        if active is not None:
            active.stop_requested.set()
            active.join(timeout=5)


class _ActiveRun(threading.Thread):
    def __init__(
        self, store: RunStore, run_id: int, plan: RunPlan, build_model: ModelFactory
    ) -> None:
        # A daemon, so a slow model request cannot keep the server from exiting.
        super().__init__(name=f"run-{run_id}", daemon=True)
        self.run_id = run_id
        self.stop_requested = threading.Event()
        self._store = store
        self._plan = plan
        self._build_model = build_model

    def run(self) -> None:
        try:
            execute_run(
                self._store,
                self.run_id,
                self._plan,
                self._build_model,
                should_stop=self.stop_requested.is_set,
                sleep=self._interruptible_sleep,
            )
        except Exception:
            logger.exception("Run %s ended with an unexpected error", self.run_id)

    def _interruptible_sleep(self, seconds: float) -> None:
        self.stop_requested.wait(seconds)
