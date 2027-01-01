"""SparkBrain runtime: keep the field running and let input cut in at any time.

* ``LiveField``  one continuous timeline of the v0.4 field with the reverberation physics
  (fatigue, global inhibition, small noise, slow self-regulation). Deterministic.
* ``LiveLoop``   runs a ``LiveField`` in a background thread, paced to the wall clock or
  as fast as possible; ``inject`` from any thread, pause/resume, snapshots.
* ``CoFiringPlasticity``  the firing-and-wiring learning rule as a plug-in, with a gate
  that can be switched while running.
* ``UsePlasticity``  much-used connections stay, unused ones are forgotten; learning is
  weaker (``idle``) while no input arrives, and the speed of forgetting can be set
  (``forget``), as can which use counts (``count``) and whether units that fall quiet get
  their remaining inputs strengthened (``refill``), all also while running. Two more are off
  unless set: the field's own firing makes used connections fade more slowly (``own``), and
  new connections appear between units that keep firing in order (``grow``). Off unless
  attached.
* ``SurpriseBirth``  a touch that nothing announced makes a new unit (a Spark) that joins
  what was touched just before to what is touched now; Sparks that stop being right fade
  away. While running, births can be switched (``birth``), and so can using the Spark that is
  there when its stimulus comes again (``reuse``). Off unless attached.

Try it: ``python -m sparkbrain.runtime`` (needs NumPy). Nothing here changes the existing
engines; ``scripts/`` and ``research/`` experiments run exactly as before.
"""

from .birth import BirthRule, SurpriseBirth, pair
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
from .use import RECOMMENDED, UsePlasticity, UseRule

__all__ = [
    "DT_MS",
    "RECOMMENDED",
    "AppliedInput",
    "BirthRule",
    "CoFiringPlasticity",
    "CoFiringRule",
    "FieldPhysics",
    "LiveField",
    "LiveLoop",
    "LoopStatus",
    "Mechanism",
    "Stimulus",
    "SurpriseBirth",
    "UsePlasticity",
    "UseRule",
    "build_field",
    "pair",
    "poke",
    "replay",
    "stroke",
]
