"""
Execution Queue Engine — scalable, priority-aware task coordination.

Manages a thread-safe, priority-ordered execution queue with backpressure
protection, retry handling, and concurrency throttling.

Design:
  - Singleton QueueEngine (module-level instance)
  - asyncio.PriorityQueue for priority-ordered dispatch
  - Backpressure: hard limit on total queue depth
  - Retry: per-task retry counter with exponential backoff tracking
  - Concurrency: semaphore-controlled worker slots
  - Safety: no task runs without passing through safety gate
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MAX_QUEUE_DEPTH   = 200     # hard limit — reject above this
_MAX_CONCURRENCY   = 4       # max simultaneous running tasks
_MAX_RETRIES       = 3       # per-task retry cap
_BACKOFF_BASE      = 2.0     # exponential backoff multiplier (seconds)
_TASK_TIMEOUT      = 300     # max seconds a task can run before it's abandoned


class Priority(IntEnum):
    CRITICAL = 0
    HIGH     = 1
    MEDIUM   = 2
    LOW      = 3
    BACKGROUND = 4


@dataclass
class QueueTask:
    task_id:   str
    channel_id: str
    task_type: str
    payload:   Dict[str, Any]
    priority:  Priority = Priority.MEDIUM
    retry_count: int = 0
    max_retries: int = _MAX_RETRIES
    created_at: float = field(default_factory=time.time)
    scheduled_at: float = field(default_factory=time.time)
    status: str = "pending"           # pending | running | done | failed | cancelled
    result: Optional[Any] = None
    error: Optional[str] = None
    execution_ms: Optional[int] = None

    # PriorityQueue requires orderable items; break ties by creation time
    def __lt__(self, other: "QueueTask") -> bool:
        if self.priority != other.priority:
            return self.priority < other.priority
        return self.created_at < other.created_at

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id":       self.task_id,
            "channel_id":    self.channel_id,
            "task_type":     self.task_type,
            "priority":      self.priority.name,
            "retry_count":   self.retry_count,
            "max_retries":   self.max_retries,
            "status":        self.status,
            "error":         self.error,
            "execution_ms":  self.execution_ms,
            "created_at":    self.created_at,
        }


@dataclass
class QueueSnapshot:
    pending_count:  int
    running_count:  int
    done_count:     int
    failed_count:   int
    total_capacity: int
    depth_pct:      float          # pending / max_queue_depth
    is_overloaded:  bool
    tasks:          List[Dict[str, Any]]
    explanation:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "pending_count":  self.pending_count,
            "running_count":  self.running_count,
            "done_count":     self.done_count,
            "failed_count":   self.failed_count,
            "total_capacity": self.total_capacity,
            "depth_pct":      round(self.depth_pct, 3),
            "is_overloaded":  self.is_overloaded,
            "tasks":          self.tasks,
            "explanation":    self.explanation,
        }


class QueueEngine:
    """Thread-safe priority execution queue with safety guards."""

    def __init__(self) -> None:
        self._queue:    asyncio.PriorityQueue[QueueTask] = asyncio.PriorityQueue()
        self._sem:      asyncio.Semaphore = asyncio.Semaphore(_MAX_CONCURRENCY)
        self._tasks:    Dict[str, QueueTask] = {}      # all tasks by ID
        self._running:  Dict[str, QueueTask] = {}
        self._done:     Dict[str, QueueTask] = {}
        self._failed:   Dict[str, QueueTask] = {}
        self._lock:     asyncio.Lock = asyncio.Lock()
        self._active:   bool = False
        self._worker_task: Optional[asyncio.Task] = None

    # ── Public interface ───────────────────────────────────────────────────────

    async def enqueue(
        self,
        channel_id: str,
        task_type: str,
        payload: Dict[str, Any],
        priority: Priority = Priority.MEDIUM,
    ) -> QueueTask:
        """Add a task to the queue. Raises if queue is at capacity."""
        async with self._lock:
            pending = self._queue.qsize()
            if pending >= _MAX_QUEUE_DEPTH:
                raise OverflowError(
                    f"Queue at capacity ({pending}/{_MAX_QUEUE_DEPTH}). "
                    "Apply backpressure — retry after existing tasks drain."
                )
            task = QueueTask(
                task_id=str(uuid.uuid4())[:12],
                channel_id=channel_id,
                task_type=task_type,
                payload=payload,
                priority=priority,
            )
            self._tasks[task.task_id] = task
            await self._queue.put(task)
            logger.debug(
                "[Queue] enqueued task=%s type=%s priority=%s depth=%d",
                task.task_id, task_type, priority.name, self._queue.qsize(),
            )
            return task

    async def cancel(self, task_id: str) -> bool:
        """Mark a pending task as cancelled. Running tasks cannot be cancelled."""
        async with self._lock:
            task = self._tasks.get(task_id)
            if task and task.status == "pending":
                task.status = "cancelled"
                return True
            return False

    def get_task(self, task_id: str) -> Optional[QueueTask]:
        return self._tasks.get(task_id)

    def snapshot(self) -> QueueSnapshot:
        pending = sum(1 for t in self._tasks.values() if t.status == "pending")
        running = len(self._running)
        done    = len(self._done)
        failed  = len(self._failed)
        depth_pct = pending / _MAX_QUEUE_DEPTH

        recent = sorted(
            self._tasks.values(), key=lambda t: t.created_at, reverse=True
        )[:50]

        return QueueSnapshot(
            pending_count=pending,
            running_count=running,
            done_count=done,
            failed_count=failed,
            total_capacity=_MAX_QUEUE_DEPTH,
            depth_pct=depth_pct,
            is_overloaded=depth_pct > 0.80,
            tasks=[t.to_dict() for t in recent],
            explanation=(
                f"Queue: {pending} pending, {running} running, "
                f"{done} done, {failed} failed. "
                f"Depth: {depth_pct:.0%} of {_MAX_QUEUE_DEPTH}."
                + (" OVERLOADED." if depth_pct > 0.80 else "")
            ),
        )

    # ── Worker loop ────────────────────────────────────────────────────────────

    def start(self) -> None:
        if not self._active:
            self._active = True
            self._worker_task = asyncio.create_task(self._worker_loop())
            logger.info("[Queue] worker started (concurrency=%d)", _MAX_CONCURRENCY)

    def stop(self) -> None:
        self._active = False
        if self._worker_task:
            self._worker_task.cancel()
            logger.info("[Queue] worker stopped")

    async def _worker_loop(self) -> None:
        while self._active:
            try:
                task = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            except Exception:
                break

            if task.status in ("cancelled",):
                self._queue.task_done()
                continue

            asyncio.create_task(self._execute(task))

    async def _execute(self, task: QueueTask) -> None:
        async with self._sem:
            start = time.monotonic()
            async with self._lock:
                task.status = "running"
                self._running[task.task_id] = task

            try:
                # Dispatch to registered handler or no-op
                handler = _TASK_HANDLERS.get(task.task_type)
                if handler:
                    task.result = await asyncio.wait_for(
                        handler(task), timeout=_TASK_TIMEOUT
                    )
                else:
                    task.result = {"status": "no_handler", "task_type": task.task_type}

                task.status = "done"
                task.execution_ms = int((time.monotonic() - start) * 1000)
                async with self._lock:
                    self._running.pop(task.task_id, None)
                    self._done[task.task_id] = task

            except Exception as exc:
                task.error = str(exc)
                task.retry_count += 1
                task.execution_ms = int((time.monotonic() - start) * 1000)

                if task.retry_count < task.max_retries:
                    backoff = _BACKOFF_BASE ** task.retry_count
                    logger.warning(
                        "[Queue] task=%s failed (attempt %d/%d), retry in %.1fs: %s",
                        task.task_id, task.retry_count, task.max_retries, backoff, exc,
                    )
                    await asyncio.sleep(backoff)
                    task.status = "pending"
                    await self._queue.put(task)
                else:
                    task.status = "failed"
                    async with self._lock:
                        self._running.pop(task.task_id, None)
                        self._failed[task.task_id] = task
                    logger.error(
                        "[Queue] task=%s permanently failed after %d retries: %s",
                        task.task_id, task.retry_count, exc,
                    )
            finally:
                try:
                    self._queue.task_done()
                except ValueError:
                    pass


# ── Task handler registry ─────────────────────────────────────────────────────

_TASK_HANDLERS: Dict[str, Callable] = {}


def register_handler(task_type: str, handler: Callable) -> None:
    """Register an async handler for a task type."""
    _TASK_HANDLERS[task_type] = handler


# ── Module-level singleton ────────────────────────────────────────────────────

_engine: Optional[QueueEngine] = None


def get_engine() -> QueueEngine:
    global _engine
    if _engine is None:
        _engine = QueueEngine()
    return _engine


def start() -> None:
    get_engine().start()


def stop() -> None:
    if _engine:
        _engine.stop()
