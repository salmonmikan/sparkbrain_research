"""Keep a ``LiveField`` running in the background and let input cut in at any time.

    from sparkbrain.runtime import LiveField, LiveLoop, stroke

    loop = LiveLoop(LiveField(), speed=1.0)   # 1 ms of field time per 1 ms of wall time
    loop.start()
    ...
    loop.inject(stroke("forward"))            # from any thread, whenever
    loop.pause(); snap = loop.snapshot(); loop.resume()
    loop.stop()

Field time is the time that counts: every result is in field ms, and an input is applied
at the start of the next 1 ms step after it arrives (the applied field time is written to
``live.input_log``, so the run can be replayed exactly with ``replay``). ``speed`` only
paces the loop against the wall clock: ``1.0`` is real time, ``None`` runs as fast as the
CPU allows, and it can be set while the loop runs. If the CPU cannot keep up, the loop runs
as fast as it can and ``lag_ms`` grows; it does not skip field time.

A guard pauses the loop when the field runs away (mean population rate over the last
``runaway_ms`` above ``runaway_rate_hz``), so an unattended run does not burn the CPU on a
saturated field. The defaults (100 Hz over 200 ms) are looser than reverberation's
runaway test (50 Hz over 50 ms, judged against a matched control): in the edge band the
first second has bursts of up to about 70 Hz over 50 ms (about 55 Hz over 200 ms), while
fields that do run away (gain 4-6 without inhibition) sit at 175-215 Hz over 200 ms. The
guard is off when ``runaway_rate_hz`` is None.
"""

from __future__ import annotations

import queue
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from .live import AppliedInput, LiveField, Schedule, Stimulus

CHUNK_MS = 10  # steps taken between checks of the pause flag and the wall clock


@dataclass(frozen=True)
class LoopStatus:
    running: bool
    paused: bool
    reason: str  # "", "paused", "runaway", "stopped", "error: ..."
    t_ms: float
    rate_hz: float
    lag_ms: float
    inputs_waiting: int
    inputs_applied: int


class LiveLoop:
    """Runs one ``LiveField`` in its own thread. All field access goes through the loop."""

    def __init__(
        self,
        live: LiveField,
        *,
        speed: float | None = 1.0,
        runaway_rate_hz: float | None = 100.0,
        runaway_ms: float = 200.0,
        on_applied: Callable[[AppliedInput], None] | None = None,
    ) -> None:
        if speed is not None and speed <= 0:
            raise ValueError("speed must be positive or None")
        self.live = live
        self.speed = speed
        self.runaway_rate_hz = runaway_rate_hz
        self.runaway_ms = runaway_ms
        self.on_applied = on_applied
        self._inbox: queue.Queue[Stimulus] = queue.Queue()
        self._lock = threading.RLock()  # held while the field is stepped or read
        self._waiters: deque[None] = deque()  # one entry per thread asking for the lock
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._paused = False
        self._reason = ""
        self._thread: threading.Thread | None = None
        self._applied = 0
        self._lag_ms = 0.0
        self._over_ms = 0.0  # ms watched since start or resume
        self.error: BaseException | None = None

    @contextmanager
    def _access(self) -> Iterator[None]:
        """The lock, for every thread but the loop's own. It tells the loop that somebody is
        waiting: at full speed the loop would otherwise take the lock again right away."""
        self._waiters.append(None)
        try:
            self._lock.acquire()
        finally:
            self._waiters.pop()
        try:
            yield
        finally:
            self._lock.release()

    # -- control -----------------------------------------------------------

    def start(self) -> None:
        if self._thread is not None:
            raise RuntimeError("already started")
        self._thread = threading.Thread(target=self._run, name="sparkbrain-live", daemon=True)
        self._thread.start()

    def pause(self) -> None:
        with self._access():
            self._paused = True
            self._reason = "paused"

    def resume(self) -> None:
        with self._access():
            self._paused = False
            self._reason = ""
            self._over_ms = 0.0
        self._wake.set()

    def stop(self, timeout: float | None = 5.0) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout)
        if self._reason in ("", "paused"):
            self._reason = "stopped"

    # -- input -------------------------------------------------------------

    def inject(self, stimulus: Stimulus | Schedule, label: str = "") -> None:
        """Queue an input from any thread; it goes in at the next step boundary.

        While the loop is paused, inputs wait and go in when it resumes or when a snapshot
        is taken. Field time stands still meanwhile, so their field time is the same."""
        stim = stimulus if isinstance(stimulus, Stimulus) else Stimulus.of(stimulus, label)
        self._inbox.put(stim)
        self._wake.set()

    def _drain_inbox(self) -> None:
        while True:
            try:
                stim = self._inbox.get_nowait()
            except queue.Empty:
                return
            applied = self.live.inject(stim)
            self._applied += 1
            if self.on_applied is not None:
                self.on_applied(applied)

    # -- reading -----------------------------------------------------------

    def status(self) -> LoopStatus:
        with self._access():
            return LoopStatus(
                running=self._thread is not None and self._thread.is_alive(),
                paused=self._paused,
                reason=self._reason,
                t_ms=self.live.t,
                rate_hz=self.live.population_rate_hz(),
                lag_ms=self._lag_ms,
                inputs_waiting=self._inbox.qsize(),
                inputs_applied=self._applied,
            )

    def read(self, fn: Callable[[LiveField], Any]) -> Any:
        """Run ``fn(live)`` between steps, so it sees a consistent field."""
        with self._access():
            return fn(self.live)

    def snapshot(self) -> dict[str, Any]:
        """The field's state, with every input given before this call in it.

        Inputs still waiting for the next step go in first, at the field time they would have
        got anyway; without this they would be missing from what is saved."""
        with self._access():
            try:
                self._drain_inbox()
            except Exception as exc:  # an input the field refuses stops the loop, as in _run
                self._fail(exc)
            return self.live.state_dict()

    # -- the loop ----------------------------------------------------------

    def _run(self) -> None:
        wall0 = time.monotonic()
        field0 = self.live.t
        pace = self.speed
        try:
            while not self._stop.is_set():
                if self.speed != pace:  # a new speed counts from here, not from the start
                    pace = self.speed
                    wall0 = time.monotonic()
                    field0 = self.live.t
                with self._lock:
                    paused = self._paused
                if paused:
                    self._wake.wait(0.05)
                    self._wake.clear()
                    # pacing restarts from here after a pause
                    wall0 = time.monotonic()
                    field0 = self.live.t
                    continue
                if pace is not None:
                    # wait until the wall clock has caught up with field time. An input
                    # wakes the wait early; the deadline is checked again, so inputs
                    # cannot speed the field up (#230 review).
                    target_wall = (self.live.t - field0) / pace / 1000.0
                    ahead = target_wall - (time.monotonic() - wall0)
                    self._lag_ms = max(0.0, -ahead * 1000.0 * pace)
                    if ahead > 0:
                        self._wake.wait(ahead)
                        self._wake.clear()
                        continue
                if self._waiters:
                    time.sleep(0.001)  # the lock is free: let the waiting thread have it
                with self._lock:
                    if self._paused:  # paused since the check above
                        continue
                    for _ in range(CHUNK_MS):
                        self._drain_inbox()
                        self.live.step()
                        if self._check_runaway():
                            break
        except BaseException as exc:  # keep the reason; the thread must not die silently
            self._fail(exc)

    def _fail(self, exc: BaseException) -> None:
        self.error = exc
        self._reason = f"error: {exc!r}"
        self._stop.set()

    def _check_runaway(self) -> bool:
        """Mean population rate over the last ``runaway_ms`` above ``runaway_rate_hz``."""
        if self.runaway_rate_hz is None:
            return False
        self._over_ms += 1.0
        if self._over_ms < self.runaway_ms:
            return False
        if self.live.population_rate_hz(self.runaway_ms) > self.runaway_rate_hz:
            self._paused = True
            self._reason = "runaway"
            return True
        return False
