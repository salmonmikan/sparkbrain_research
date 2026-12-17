"""SparkBrain runtime: keep the field running and let input cut in at any time.

* ``LiveField``  one continuous timeline of the v0.4 field with the reverberation physics
  (fatigue, global inhibition, small noise, slow self-regulation). Deterministic.
* ``LiveLoop``   runs a ``LiveField`` in a background thread, paced to the wall clock or
  as fast as possible; ``inject`` from any thread, pause/resume, snapshots.
* ``CoFiringPlasticity``  the firing-and-wiring learning rule as a plug-in, with a gate
  that can be switched while running.

Try it: ``python -m sparkbrain.runtime`` (needs NumPy). Nothing here changes the existing
engines; ``scripts/`` and ``research/`` experiments run exactly as before.
"""

from .live import (
    DT_MS,
    AppliedInput,
    FieldPhysics,
    LiveField,
    Mechanism,
    Stimulus,
    build_field,
    poke,
    replay,
    stroke,
)
from .loop import LiveLoop, LoopStatus
from .plasticity import CoFiringPlasticity, CoFiringRule

__all__ = [
    "DT_MS",
    "AppliedInput",
    "CoFiringPlasticity",
    "CoFiringRule",
    "FieldPhysics",
    "LiveField",
    "LiveLoop",
    "LoopStatus",
    "Mechanism",
    "Stimulus",
    "build_field",
    "poke",
    "replay",
    "stroke",
]
