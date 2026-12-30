"""Measured facts given to the assistant. The language model never computes a number."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from bearingsense.labels.targets import Stage

ChartName = Literal["remaining_life", "health", "signal", "spectrogram", "alerts"]


class Fact(BaseModel):
    """One measured value, already rounded for display."""

    model_config = ConfigDict(frozen=True)

    id: str
    label: str
    value: str
    chart: ChartName


class AlertFacts(BaseModel):
    """Everything the assistant may state about one bearing at one moment."""

    model_config = ConfigDict(frozen=True)

    bearing_id: str
    stage: Stage
    facts: list[Fact]

    @property
    def advice(self) -> str:
        """What to do next, decided by rules and never by a language model."""
        low = f"The lower end of the band is {self.value('life_low')}."
        if self.stage == "healthy":
            return "Keep monitoring. No replacement is needed now."
        if self.stage == "critical":
            return f"Stop the machine at the next safe moment and replace the bearing. {low}"
        return f"Order the part and book the replacement now. {low}"

    def by_id(self) -> dict[str, Fact]:
        """Index the facts."""
        return {fact.id: fact for fact in self.facts}

    def value(self, fact_id: str, default: str = "not available") -> str:
        """Return a displayed value."""
        fact = self.by_id().get(fact_id)
        return fact.value if fact else default
