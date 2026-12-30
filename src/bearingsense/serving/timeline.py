"""Everything the console shows about one bearing, moment by moment."""

from __future__ import annotations

import math
from typing import Final

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict

from bearingsense.copilot.facts import AlertFacts, Fact
from bearingsense.data.catalog import WINDOW_PERIOD_S
from bearingsense.labels.targets import Stage

Array = NDArray[np.float64]

MINUTE: Final = 60
HOUR: Final = 3600


class Driver(BaseModel):
    """One sign and its weight in a prediction."""

    model_config = ConfigDict(frozen=True)

    sign: str
    direction: str
    share: float


class Event(BaseModel):
    """One entry of the alert history."""

    model_config = ConfigDict(frozen=True)

    window: int
    kind: str
    text: str


class Timeline(BaseModel):
    """Columnar history of one bearing. Row ``t`` was computed from data up to ``t``."""

    model_config = ConfigDict(frozen=True)

    bearing_id: str
    condition_id: int
    speed_rpm: float
    load_n: float
    period_s: int = WINDOW_PERIOD_S
    level_ratio: list[float]
    indicator: list[float]
    threshold: list[float]
    kurtosis: list[float]
    rms_g: list[float]
    life_s: list[float]
    low_s: list[float]
    high_s: list[float]
    stage: list[Stage]
    drivers: list[list[Driver]]
    driver_stride: int
    onset: int | None
    alert: int | None
    actual_s: list[float] | None

    @property
    def length(self) -> int:
        """Number of windows."""
        return len(self.life_s)

    def drivers_at(self, window: int) -> list[Driver]:
        """Return the latest drivers known at a window."""
        if not self.drivers:
            return []
        return self.drivers[min(window // self.driver_stride, len(self.drivers) - 1)]

    def events_until(self, window: int) -> list[Event]:
        """Return what had happened by a window."""
        events = []
        if self.onset is not None and self.onset <= window:
            events.append(Event(window=self.onset, kind="wear", text="Wear detected"))
        if self.alert is not None and self.alert <= window:
            events.append(Event(window=self.alert, kind="alert", text="Alert: plan a replacement"))
        return events


def format_duration(seconds: float) -> str:
    """Format a duration for people: minutes, then hours and minutes."""
    total_minutes = math.floor(seconds / MINUTE + 0.5)  # halves go up, as in the console
    if total_minutes < 1:
        return "under 1 min"
    hours, minutes = divmod(total_minutes, MINUTE)
    if hours == 0:
        return f"{minutes} min"
    return f"{hours} h {minutes:02d} min" if minutes else f"{hours} h"


def facts_at(timeline: Timeline, window: int) -> AlertFacts:
    """Collect the measured values the assistant may use at a moment."""
    if not 0 <= window < timeline.length:
        raise IndexError(f"Window {window} is outside the recording")
    facts = [
        Fact(id="level_ratio", label="Vibration level compared with the start",
             value=f"{timeline.level_ratio[window]:.1f} times", chart="health"),
        Fact(id="kurtosis", label="Kurtosis (rises with impulses)",
             value=f"{timeline.kurtosis[window]:.1f}", chart="signal"),
        Fact(id="life", label="Most likely remaining life",
             value=format_duration(timeline.life_s[window]), chart="remaining_life"),
        Fact(id="life_low", label="Lower end of the band",
             value=format_duration(timeline.low_s[window]), chart="remaining_life"),
        Fact(id="life_high", label="Upper end of the band",
             value=format_duration(timeline.high_s[window]), chart="remaining_life"),
        Fact(id="running_time", label="Running time",
             value=format_duration(window * timeline.period_s), chart="health"),
    ]  # fmt: skip
    if timeline.onset is not None and timeline.onset <= window:
        since = (window - timeline.onset) * timeline.period_s
        facts.append(
            Fact(id="since_onset", label="Time since wear was detected",
                 value=format_duration(since), chart="alerts")
        )  # fmt: skip
    drivers = ", ".join(driver.sign.lower() for driver in timeline.drivers_at(window))
    if drivers:
        facts.append(
            Fact(id="signs", label="Signs that weighed most", value=drivers, chart="health")
        )
    return AlertFacts(
        bearing_id=timeline.bearing_id,
        stage=timeline.stage[window],
        facts=facts,
    )
