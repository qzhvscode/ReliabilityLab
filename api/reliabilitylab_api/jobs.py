"""Background experiment runs: one worker, in-memory state, cooperative cancellation.

Jobs live in this process only. A restart forgets them, and nothing half-finished is
ever stored: an experiment is written once, after it has completed.
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from threading import Event, Lock
from uuid import uuid4

from reliabilitylab.experiment import Progress
from reliabilitylab.validation.rolling import RunCancelled

MAX_WAITING = 10
MAX_KEPT = 50
ACTIVE = ("queued", "running", "saving")

logger = logging.getLogger(__name__)


class TooManyJobs(Exception):
    """The waiting queue is full."""


class JobFailed(Exception):
    """A failure whose message is meant for the user."""


@dataclass(frozen=True)
class JobState:
    """Immutable snapshot of one job."""

    id: str
    dataset: str
    mode: str
    models: tuple[str, ...]
    created_at: datetime
    status: str = "queued"
    done: int = 0
    total: int | None = None
    model: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    experiment_id: int | None = None
    error: str | None = None
    advice: dict | None = None
    cancel_requested: bool = False


Work = Callable[[Callable[[Progress], None], Callable[[], None]], int | dict]
"""Run with ``(on_progress, before_save)`` and return the stored experiment id."""


@dataclass
class _Entry:
    state: JobState
    cancel: Event = field(default_factory=Event)


class JobManager:
    """Runs jobs one at a time in submission order."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._jobs: OrderedDict[str, _Entry] = OrderedDict()
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="experiment")

    def submit(
        self, dataset: str, mode: str, models: tuple[str, ...], work: Work
    ) -> JobState:
        with self._lock:
            active = sum(e.state.status in ACTIVE for e in self._jobs.values())
            if active >= MAX_WAITING:
                raise TooManyJobs
            state = JobState(uuid4().hex, dataset, mode, models, datetime.now(UTC))
            self._jobs[state.id] = _Entry(state)
            for key in [
                k for k, e in self._jobs.items() if e.state.status not in ACTIVE
            ]:
                if len(self._jobs) <= MAX_KEPT:
                    break
                del self._jobs[key]
            # Submitted under the lock, so that close() cannot slip in between.
            self._pool.submit(self._run, state.id, work)
        return state

    def get(self, job_id: str) -> JobState | None:
        with self._lock:
            entry = self._jobs.get(job_id)
            return None if entry is None else entry.state

    def all(self) -> list[JobState]:
        """Newest first."""
        with self._lock:
            return [
                entry.state
                for entry in reversed(self._jobs.values())
                if entry.state.mode != "model_advice"
            ]

    def cancel(self, job_id: str) -> JobState | None:
        """Ask a job to stop; a finished job, or one being stored, is left alone."""
        with self._lock:
            entry = self._jobs.get(job_id)
            if entry is None:
                return None
            if entry.state.status in ("queued", "running"):
                entry.cancel.set()
                entry.state = replace(entry.state, cancel_requested=True)
                if entry.state.status == "queued":
                    entry.state = replace(
                        entry.state, status="cancelled", finished_at=datetime.now(UTC)
                    )
            return entry.state

    def close(self) -> None:
        """Cancel everything and wait for the running step to end."""
        with self._lock:
            for entry in self._jobs.values():
                entry.cancel.set()
        self._pool.shutdown(wait=True, cancel_futures=True)

    def _update(self, job_id: str, **changes) -> None:
        with self._lock:
            entry = self._jobs[job_id]
            entry.state = replace(entry.state, **changes)

    def _run(self, job_id: str, work: Work) -> None:
        with self._lock:
            entry = self._jobs[job_id]
            if entry.cancel.is_set():
                if entry.state.status == "queued":
                    entry.state = replace(
                        entry.state, status="cancelled", finished_at=datetime.now(UTC)
                    )
                return
            entry.state = replace(
                entry.state, status="running", started_at=datetime.now(UTC)
            )

        def on_progress(progress: Progress) -> None:
            if entry.cancel.is_set():
                raise RunCancelled
            self._update(
                job_id, done=progress.done, total=progress.total, model=progress.model
            )

        def before_save() -> None:
            with self._lock:
                if entry.cancel.is_set():
                    raise RunCancelled
                entry.state = replace(entry.state, status="saving", model=None)

        changes: dict[str, object]
        try:
            result = work(on_progress, before_save)
            changes = {"status": "done"}
            if isinstance(result, dict):
                changes["advice"] = result
            else:
                changes["experiment_id"] = result
        except RunCancelled:
            changes = {"status": "cancelled"}
        except JobFailed as exc:
            changes = {"status": "failed", "error": str(exc)}
        except Exception as exc:  # any failure must end up visible to the user
            logger.exception("experiment job %s failed", job_id)
            changes = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
        self._update(job_id, finished_at=datetime.now(UTC), **changes)
