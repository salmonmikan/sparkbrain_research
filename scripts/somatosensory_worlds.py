"""Synthetic skin-like (touch / wind) input episodes for the v0.5 substrate.

EXPLORATORY / NON_EVIDENTIARY.  These are hand-written synthetic stimuli, not
recordings from real sensors, and they make no claim about biological touch.

The v0.5 field places its 16 receptor units on a line (``x = 0..15, y = 0``).
When a :class:`SignalPulse` carries ``location``, the v0.4 router sends it to
the nearest receptors, so that line can be read as a strip of "skin".  Every
stimulus here is only timing, magnitude and position on that strip: the
runtime never receives the stimulus name.  ``use_location=False`` is the
control that routes the same pulses by channel-name hash instead.

Paired design, as in ``worlds.MOTIF_X`` / ``MOTIF_Y``: ``stroke_forward`` and
``stroke_backward`` touch the same positions with the same timing mass and
differ only in direction, so they can be told apart only by temporal order.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from sparkbrain.v04.contracts import SignalPulse

SKIN_LENGTH = 16
STIMULI: tuple[str, ...] = (
    "tap_left",
    "tap_right",
    "press_left",
    "stroke_forward",
    "stroke_backward",
    "wind",
    "none",
)
TAP_LEFT_X = 4.0
TAP_RIGHT_X = 11.0
STROKE_POSITIONS: tuple[float, ...] = (3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0)


@dataclass(frozen=True, slots=True)
class SomatoWorldConfig:
    duration_ms: float = 28.0
    onset_ms: float = 8.0
    noise_events: int = 5
    noise_magnitude: float = 0.025
    touch_magnitude: float = 1.18
    press_repeats: int = 4
    press_interval_ms: float = 2.5
    stroke_step_ms: float = 1.5
    wind_events: int = 14
    wind_span_ms: float = 14.0
    wind_magnitude: float = 0.45
    wind_magnitude_spread: float = 0.4
    jitter_ms: float = 0.0
    position_jitter: float = 0.0
    use_location: bool = True

    def validate(self) -> None:
        if self.duration_ms <= 0 or self.onset_ms < 0:
            raise ValueError("duration_ms must be positive and onset_ms non-negative")
        if self.press_repeats < 1 or self.wind_events < 1:
            raise ValueError("press_repeats and wind_events must be at least 1")
        if not 0 <= self.wind_magnitude_spread < 1:
            raise ValueError("wind_magnitude_spread must be in [0, 1)")
        if self.jitter_ms < 0 or self.position_jitter < 0:
            raise ValueError("jitter values must be non-negative")


@dataclass(frozen=True, slots=True)
class SomatoEpisode:
    episode_id: str
    stimulus: str
    pulses: tuple[SignalPulse, ...]


def _touch(
    x: float,
    time_ms: float,
    magnitude: float,
    *,
    config: SomatoWorldConfig,
    rng: random.Random,
    source_id: str,
) -> SignalPulse:
    jittered_x = x + rng.uniform(-config.position_jitter, config.position_jitter)
    jittered_x = min(float(SKIN_LENGTH - 1), max(0.0, jittered_x))
    jittered_t = time_ms + rng.uniform(-config.jitter_ms, config.jitter_ms)
    # The channel name is a receptor path label only.  With use_location the
    # router ignores it; without, the router hashes it (no spatial layout).
    return SignalPulse(
        time_ms=max(0.0, jittered_t),
        channel=f"skin-{int(round(jittered_x)):02d}",
        magnitude=magnitude,
        location=(jittered_x, 0.0) if config.use_location else None,
        novelty=0.25,
        source_id=source_id,
    )


def stimulus_pulses(
    stimulus: str,
    *,
    start_ms: float,
    rng: random.Random,
    config: SomatoWorldConfig,
) -> list[SignalPulse]:
    if stimulus not in STIMULI:
        raise ValueError(f"unknown stimulus: {stimulus}")
    onset = start_ms + config.onset_ms
    mag = config.touch_magnitude
    if stimulus == "none":
        return []
    if stimulus in {"tap_left", "tap_right"}:
        x = TAP_LEFT_X if stimulus == "tap_left" else TAP_RIGHT_X
        return [_touch(x, onset, mag, config=config, rng=rng, source_id="touch")]
    if stimulus == "press_left":
        return [
            _touch(
                TAP_LEFT_X,
                onset + index * config.press_interval_ms,
                mag,
                config=config,
                rng=rng,
                source_id="touch",
            )
            for index in range(config.press_repeats)
        ]
    if stimulus in {"stroke_forward", "stroke_backward"}:
        positions = (
            STROKE_POSITIONS
            if stimulus == "stroke_forward"
            else tuple(reversed(STROKE_POSITIONS))
        )
        return [
            _touch(x, onset + index * config.stroke_step_ms, mag, config=config, rng=rng,
                   source_id="touch")
            for index, x in enumerate(positions)
        ]
    # wind: broad, weak, unordered, fluctuating pressure over the whole strip.
    pulses: list[SignalPulse] = []
    for _ in range(config.wind_events):
        spread = config.wind_magnitude_spread
        magnitude = config.wind_magnitude * rng.uniform(1.0 - spread, 1.0 + spread)
        pulses.append(
            _touch(
                rng.uniform(0.0, float(SKIN_LENGTH - 1)),
                onset + rng.uniform(0.0, config.wind_span_ms),
                magnitude,
                config=config,
                rng=rng,
                source_id="wind",
            )
        )
    return pulses


def make_somato_episode(
    *,
    seed: int,
    index: int,
    stimulus: str,
    start_ms: float = 0.0,
    config: SomatoWorldConfig | None = None,
) -> SomatoEpisode:
    cfg = config or SomatoWorldConfig()
    cfg.validate()
    rng = random.Random((seed + 1) * 100_019 + index * 991 + STIMULI.index(stimulus) * 31)
    pulses: list[SignalPulse] = []
    for noise_index in range(cfg.noise_events):
        x = rng.uniform(0.0, float(SKIN_LENGTH - 1))
        pulses.append(
            SignalPulse(
                time_ms=start_ms + rng.uniform(0.0, cfg.duration_ms),
                channel=f"skin-{int(round(x)):02d}",
                magnitude=cfg.noise_magnitude,
                location=(x, 0.0) if cfg.use_location else None,
                novelty=0.05,
                source_id="background-noise",
                metadata={"noise_index": noise_index},
            )
        )
    pulses.extend(stimulus_pulses(stimulus, start_ms=start_ms, rng=rng, config=cfg))
    return SomatoEpisode(
        episode_id=f"seed-{seed}-episode-{index}-{stimulus}",
        stimulus=stimulus,
        pulses=tuple(sorted(pulses, key=lambda row: (row.time_ms, row.channel))),
    )


def somato_schedule(
    *,
    seed: int,
    rounds: int,
    start_ms: float = 0.0,
    gap_ms: float = 220.0,
    start_index: int = 0,
    config: SomatoWorldConfig | None = None,
) -> tuple[SomatoEpisode, ...]:
    """Every stimulus once per round, in a seeded shuffled order."""

    rng = random.Random(seed * 7_919 + rounds)
    episodes: list[SomatoEpisode] = []
    cursor = start_ms
    index = start_index
    for _ in range(rounds):
        order = list(STIMULI)
        rng.shuffle(order)
        for stimulus in order:
            episodes.append(
                make_somato_episode(
                    seed=seed, index=index, stimulus=stimulus, start_ms=cursor, config=config
                )
            )
            cursor += gap_ms
            index += 1
    return tuple(episodes)
