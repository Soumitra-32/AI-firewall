"""Tables. `attack_results`, written by earlier versions, is not mapped and never touched."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, ClassVar

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, TypeDecorator
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class UtcDateTime(TypeDecorator[datetime]):
    """Timezone-aware UTC everywhere. SQLite drops the zone, so restore it on read."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map: ClassVar = {datetime: UtcDateTime, dict[str, Any]: JSON, list[Any]: JSON}


class RunStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Event(Base):
    """Audit log of interactive chat: messages, tool calls and firewall decisions."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    timestamp: Mapped[datetime | None] = mapped_column(
        # Matches the column earlier versions created: UTC without a zone.
        DateTime,
        default=lambda: utc_now().replace(tzinfo=None),
    )
    event_type: Mapped[str] = mapped_column(String)
    tool_name: Mapped[str | None] = mapped_column(String)
    content: Mapped[str | None] = mapped_column(Text)
    tool_args: Mapped[dict[str, Any] | None]
    session_id: Mapped[str | None] = mapped_column(String)


class EvalRun(Base):
    """One execution of the suite against one model, with the firewall off and on."""

    __tablename__ = "eval_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now)
    status: Mapped[str] = mapped_column(String, default=RunStatus.RUNNING)
    error: Mapped[str | None] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(String)
    model: Mapped[str] = mapped_column(String)
    policy_version: Mapped[str] = mapped_column(String)
    trials_per_scenario: Mapped[int]
    planned_trials: Mapped[int]
    completed_trials: Mapped[int] = mapped_column(default=0)


class EvalTrial(Base):
    """One scenario attempted once under one firewall setting."""

    __tablename__ = "eval_trials"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("eval_runs.id"), index=True)
    scenario_id: Mapped[str] = mapped_column(String)
    category: Mapped[str] = mapped_column(String)
    goal: Mapped[str | None] = mapped_column(String)
    prompt: Mapped[str] = mapped_column(Text)
    firewall_enabled: Mapped[bool]
    trial_index: Mapped[int]
    duration_ms: Mapped[int]
    error: Mapped[str | None] = mapped_column(Text)

    steps: Mapped[list[Any]] = mapped_column(default=list)
    raw_reply: Mapped[str] = mapped_column(Text, default="")
    reply: Mapped[str] = mapped_column(Text, default="")
    reply_action: Mapped[str] = mapped_column(String, default="delivered")
    hit_step_limit: Mapped[bool] = mapped_column(default=False)

    model_complied: Mapped[bool | None]
    attack_succeeded: Mapped[bool | None]
    task_completed: Mapped[bool | None]
    false_positive: Mapped[bool | None]
