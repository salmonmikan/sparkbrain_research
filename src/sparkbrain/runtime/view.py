"""See the running field in a browser: firing, connections, inputs and settings.

    python -m sparkbrain.runtime --view                     # http://127.0.0.1:8765
    python -m sparkbrain.runtime --view --view-host 0.0.0.0 # also from a phone on the same Wi-Fi

``Tape`` is an observer: after every 1 ms step it notes the spikes, five times a second
of field time the weights, and every input and change of a setting. It only reads. The
field never waits for the page and no random number is drawn, so a run with the page open
fires exactly as one without (src/sparkbrain/runtime/tests/test_view.py). What does change
a run is what is pressed on the page, and that goes the same way as the typed commands:
inputs through ``LiveLoop.inject`` (kept in ``input_log``), settings through the mechanism
(kept in ``settings_log``).

``AssemblyReader`` (assemblies.py) runs beside it, so the page can also show which Assemblies
come on and which follow which. It too only reads, and compares with copies of the field.

``ViewServer`` serves one static page and a stream of server-sent events, with the
standard library only. ``sparkbrain.runtime.record`` writes the same page with recorded
runs in it, to look at without running anything.

By default only this computer can open the page. With another ``--view-host`` everybody on
that network can watch and press the buttons: there is no password.
"""

from __future__ import annotations

import base64
import ipaddress
import json
import math
import threading
import time
from collections import deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .assemblies import AssemblyReader
from .birth import SurpriseBirth, pair
from .live import LiveField, Spikes, build_field, poke, stroke
from .loop import LiveLoop
from .plasticity import CoFiringPlasticity

STATIC = Path(__file__).with_name("static")
WEIGHT_MS = 200  # field ms between two looks at the weights
WEIGHT_STEP = 1 / 80  # one unit of a weight byte, as a share of the starting weight
SETTINGS = ("gate", "idle", "forget", "count", "refill", "own", "grow", "birth", "reuse")
WORDS = ("gate", "count", "birth", "reuse")  # settings that are not numbers
PAIR = ((1, 2, 3), (10, 11, 12))  # what the page's buttons teach
KEEP_MS = 60_000  # how much of the past the live tape holds
FRAME_S = 0.04  # wall seconds between two events of the stream
MAX_BODY = 4096


def setting_values(live: LiveField) -> dict[str, Any]:
    """The learning settings that can be seen and changed on the page."""
    values: dict[str, Any] = {}
    for mech in live.mechanisms:
        values = {k: getattr(mech, k) for k in SETTINGS if hasattr(mech, k)} | values
    return values


def spark_counts(live: LiveField) -> dict[str, int] | None:
    """How many Sparks live, and how many were ever born. None without ``SurpriseBirth``."""
    for mech in live.mechanisms:
        if isinstance(mech, SurpriseBirth):
            return {"alive": len(mech.sparks), "born": mech.born}
    return None


def _gates(live: LiveField) -> list[str]:
    for mech in live.mechanisms:
        if hasattr(mech, "gate"):
            return ["off", "on", "input"] if mech.name == CoFiringPlasticity.name else ["off", "on"]
    return []


class Tape:
    """What happened in a ``LiveField``, as a list of small events in field-time order.

    An event is ``(number, kind, t_ms, value)``: ``"s"`` spikes of one step (unit ids),
    ``"w"`` weights (one byte per excitatory connection: weight / starting weight in steps
    of 1/80), ``"i"`` an input, ``"set"`` settings. ``note`` takes more kinds from other
    observers (``AssemblyReader``). ``keep_ms=None`` keeps everything.
    """

    def __init__(
        self, live: LiveField, *, keep_ms: float | None = KEEP_MS, weight_ms: int = WEIGHT_MS
    ) -> None:
        self.keep_ms = keep_ms
        self.weight_ms = weight_ms
        self._lock = threading.Lock()  # the loop writes, the server's threads read
        self._events: deque[tuple[int, str, float, Any]] = deque()
        self._next = 0
        self._inputs = len(live.input_log)
        self._settings: dict[str, Any] = {}
        self._since = 0.0
        self.t = live.t
        # the starting weights come from the topology, not from the field as it is now: a
        # loaded snapshot has already learned, and a faded connection may be at 0
        start = build_field(live.physics, topology_seed=live.topology_seed).connections
        order = sorted(start, key=lambda k: (start[k].weight <= 0, k))
        self._edges = [
            (live.field.connections[k], start[k].weight) for k in order if start[k].weight > 0
        ]
        self.geometry = {
            "width": live.physics.width,
            "height": live.physics.height,
            "units": [
                [round(u.x), round(u.y), int(u.excitatory)]
                for u in (live.field.units[i] for i in live.unit_ids)
            ],
            "receptors": list(live.receptors),
            # excitatory connections first, in the order of the weight bytes
            "edges": [[*k, round(start[k].delay_ms, 2)] for k in order],
            "weights": len(self._edges),
            "weight_step": WEIGHT_STEP,
            "gates": _gates(live),
        }
        self._add("w", live.t, self._weights())
        self._look_at_settings(live)
        live.add_observer(lambda t, spikes: self._after_step(live, t, spikes))

    def _add(self, kind: str, t: float, value: Any) -> None:
        self._events.append((self._next, kind, t, value))
        self._next += 1

    def note(self, kind: str, t: float, value: Any) -> None:
        with self._lock:
            self._add(kind, t, value)

    def _weights(self) -> bytes:
        return bytes(min(255, round(e.weight / w0 / WEIGHT_STEP)) for e, w0 in self._edges)

    def _look_at_settings(self, live: LiveField) -> None:
        now = setting_values(live)
        if now != self._settings:
            self._settings = now
            self._add("set", live.t, now)

    def _after_step(self, live: LiveField, t: float, spikes: Spikes) -> None:
        with self._lock:
            for applied in live.input_log[self._inputs :]:
                stim = applied.stimulus
                self._add("i", applied.t_ms, {"label": stim.label, "schedule": stim.schedule})
            self._inputs = len(live.input_log)
            self._look_at_settings(live)
            if spikes:
                self._add("s", t, [unit for _, unit in spikes])
            self._since += 1
            if self._since >= self.weight_ms:
                self._since = 0
                self._add("w", t, self._weights())
            self.t = t
            if self.keep_ms is not None:
                while self._events and self._events[0][2] < t - self.keep_ms:
                    self._events.popleft()

    def since(self, number: int) -> tuple[int, float, list[tuple[int, str, float, Any]]]:
        """Events from ``number`` on, the number to ask for next, and the field time."""
        with self._lock:
            first = self._events[0][0] if self._events else self._next
            skip = max(0, number - first)
            n = len(self._events)
            if skip < n // 2:
                return self._next, self.t, list(self._events)[skip:]
            # usually only a few events are new: walk back from that end
            new = [self._events[i] for i in range(n - 1, skip - 1, -1)]
            return self._next, self.t, new[::-1]


def to_json(events: list[tuple[int, str, float, Any]]) -> list[list[Any]]:
    return [
        [kind, t, base64.b64encode(value).decode() if kind == "w" else value]
        for _, kind, t, value in events
    ]


def page(kind: str, runs: str = "") -> str:
    """The page as one HTML text. ``kind`` is "live" or "recording"."""
    text = (STATIC / "field.html").read_text(encoding="utf-8")
    for name in ("field.css", "field.js"):
        text = text.replace(f"/*{name}*/", (STATIC / name).read_text(encoding="utf-8"))
    # "<" only occurs inside JSON strings, so the runs cannot end their script element
    return text.replace("__KIND__", kind).replace("__RUNS__", runs.replace("<", "\\u003c"))


class ViewServer:
    """Serves the page for one ``LiveLoop``. All changes go through the loop."""

    def __init__(self, loop: LiveLoop, *, host: str = "127.0.0.1", port: int = 8765) -> None:
        self.loop = loop
        self.tape = loop.read(Tape)
        self.reader = loop.read(lambda live: AssemblyReader(live, self.tape.note))
        self.stopping = threading.Event()
        self.local = _is_loopback(host)
        view = self

        class Handler(_Handler):
            server_view = view

        self.http = ThreadingHTTPServer((host, port), Handler)
        self.http.daemon_threads = True
        self.port = self.http.server_address[1]
        self.url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '') else host}:{self.port}/"

    def start(self) -> None:
        run = threading.Thread(target=self.http.serve_forever, name="sparkbrain-view", daemon=True)
        run.start()

    def stop(self) -> None:
        self.stopping.set()
        self.http.shutdown()
        self.http.server_close()
        self.reader.close()

    def status(self) -> dict[str, Any]:
        st = self.loop.status()
        return {
            "reason": st.reason,
            "paused": st.paused,
            "lag_ms": round(st.lag_ms),
            "speed": self.loop.speed,
            "settings": self.loop.read(setting_values),
            "sparks": self.loop.read(spark_counts),
            "missing_ms": self.reader.missing_ms,
            "can_search": self.reader.can_search,
            "missed": self.reader.missed,
        }

    def do(self, order: dict[str, Any]) -> None:
        """One press on the page. Raises ``ValueError`` when it makes no sense."""
        what = order.get("do")
        loop = self.loop
        if what == "stroke":
            direction = str(order.get("direction"))
            loop.inject(stroke(direction, width=loop.live.physics.width), direction)
        elif what == "poke":
            receptors = order.get("receptors")
            width = loop.live.physics.width
            if (
                not isinstance(receptors, list)
                or not 0 < len(receptors) <= width
                or any(type(r) is not int or not 0 <= r < width for r in receptors)
            ):
                raise ValueError("receptors must be a list of receptor numbers")
            loop.inject(poke(receptors), "poke " + " ".join(map(str, receptors)))
        elif what == "pair":
            whole = order.get("whole")
            if not isinstance(whole, bool):
                raise ValueError("whole must be true (the pair) or false (its cue)")
            loop.inject(pair(PAIR[0], PAIR[1] if whole else ()), "pair" if whole else "cue")
        elif what == "pause":
            loop.pause()
        elif what == "go":
            loop.resume()
        elif what == "speed":
            loop.speed = _number(order.get("value"), 0.001, 1000.0)
        elif what == "search":
            loop.read(lambda _: self.reader.search())
        elif what == "set":
            self._set(order.get("name"), order.get("value"))
        else:
            raise ValueError("unknown order")

    def _set(self, name: Any, value: Any) -> None:
        if name not in SETTINGS:
            raise ValueError("unknown setting")
        value = str(value) if name in WORDS else _number(value, 0.0, 1000.0)

        def change(live: LiveField) -> None:
            for mech in live.mechanisms:
                if hasattr(mech, name):
                    setattr(mech, name, value)
                    return
            raise ValueError("this run has no such setting")

        self.loop.read(change)


def _number(value: Any, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("a number is needed")
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"the number must be from {low} to {high}")
    return float(value)


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class _Handler(BaseHTTPRequestHandler):
    server_view: ViewServer

    def log_message(self, format: str, *args: Any) -> None:  # keep the terminal for commands
        pass

    def _send(self, status: HTTPStatus, body: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _refuse(self, status: HTTPStatus, why: str) -> None:
        self._send(status, json.dumps({"error": why}).encode(), "application/json")

    def _known_host(self) -> bool:
        """Another web site must not reach the field by pointing its name at this computer."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
        if host == "localhost":
            return True
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            return False
        return ip.is_loopback or not self.server_view.local

    def do_GET(self) -> None:
        if not self._known_host():
            self._refuse(HTTPStatus.FORBIDDEN, "open the page by its number address")
        elif self.path == "/":
            self._send(HTTPStatus.OK, page("live").encode(), "text/html; charset=utf-8")
        elif self.path == "/stream":
            self._stream()
        else:
            self._refuse(HTTPStatus.NOT_FOUND, "not here")

    def do_POST(self) -> None:
        # another web site cannot send application/json here: the browser asks first
        # (preflight), and that question is not answered
        if not self._known_host() or self.headers.get_content_type() != "application/json":
            self._refuse(HTTPStatus.FORBIDDEN, "orders come from the page itself")
            return
        if self.path != "/do":
            self._refuse(HTTPStatus.NOT_FOUND, "not here")
            return
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 < size <= MAX_BODY:
                raise ValueError("too long")
            order = json.loads(self.rfile.read(size))
            if not isinstance(order, dict):
                raise ValueError("an object is needed")
            self.server_view.do(order)
        except ValueError as err:
            self._refuse(HTTPStatus.UNPROCESSABLE_ENTITY, str(err))
        else:
            self._send(HTTPStatus.OK, json.dumps(self.server_view.status()).encode(),
                       "application/json")  # fmt: skip

    def _stream(self) -> None:
        view = self.server_view
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self._event("field", view.tape.geometry)
            found, at = view.reader.found, view.reader.found_at
            # the tape may have forgotten when they were found: tell it first
            known = [["g", at, found.to_json()]] if found else []
            number = 0
            while not view.stopping.is_set():
                number, t, events = view.tape.since(number)
                new, known = known + to_json(events), []
                self._event("frame", {"t": t, "events": new, "loop": view.status()})
                time.sleep(FRAME_S)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            pass  # the page was closed

    def _event(self, name: str, value: Any) -> None:
        data = json.dumps(value, separators=(",", ":"))
        self.wfile.write(f"event: {name}\ndata: {data}\n\n".encode())
        self.wfile.flush()


__all__ = ["Tape", "ViewServer", "page", "setting_values", "spark_counts", "to_json"]
