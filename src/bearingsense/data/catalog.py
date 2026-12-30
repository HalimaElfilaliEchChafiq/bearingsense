"""Facts about the PRONOSTIA recordings, taken from the official challenge document.

Source: "IEEE PHM 2012 Prognostic Challenge: Outline, Experiments, Scoring of results,
Winners", FEMTO-ST Institute, sections 3.2, 4.1, 5.2 and appendix A.1.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Final, Literal

Split = Literal["learning", "test"]

SAMPLE_RATE_HZ: Final = 25_600
WINDOW_SAMPLES: Final = 2_560
WINDOW_PERIOD_S: Final = 10
FAILURE_ACCELERATION_G: Final = 20.0


@dataclass(frozen=True, slots=True)
class Condition:
    """Operating condition of one test rig setting."""

    id: int
    speed_rpm: float
    load_n: float

    @property
    def shaft_hz(self) -> float:
        """Shaft rotation frequency in hertz."""
        return self.speed_rpm / 60.0


@dataclass(frozen=True, slots=True)
class Geometry:
    """Rolling-element bearing geometry (contact angle zero)."""

    n_elements: int = 13
    element_diameter_mm: float = 3.5
    pitch_diameter_mm: float = 25.6

    def characteristic_frequencies(self, shaft_hz: float) -> dict[str, float]:
        """Return the theoretical defect frequencies in hertz.

        They locate energy in the spectrum. They do not identify a damaged part: the
        challenge document states that several defects can be present at once.
        """
        ratio = self.element_diameter_mm / self.pitch_diameter_mm
        return {
            "bpfo": self.n_elements / 2 * shaft_hz * (1 - ratio),
            "bpfi": self.n_elements / 2 * shaft_hz * (1 + ratio),
            "bsf": shaft_hz / (2 * ratio) * (1 - ratio**2),
            "ftf": shaft_hz / 2 * (1 - ratio),
        }


GEOMETRY: Final = Geometry()

CONDITIONS: Final[dict[int, Condition]] = {
    1: Condition(1, 1800.0, 4000.0),
    2: Condition(2, 1650.0, 4200.0),
    3: Condition(3, 1500.0, 5000.0),
}

LEARNING_BEARINGS: Final = (
    "Bearing1_1",
    "Bearing1_2",
    "Bearing2_1",
    "Bearing2_2",
    "Bearing3_1",
    "Bearing3_2",
)

OFFICIAL_RUL_S: Final[dict[str, float]] = {
    "Bearing1_3": 5730.0,
    "Bearing1_4": 339.0,
    "Bearing1_5": 1610.0,
    "Bearing1_6": 1460.0,
    "Bearing1_7": 7570.0,
    "Bearing2_3": 7530.0,
    "Bearing2_4": 1390.0,
    "Bearing2_5": 3090.0,
    "Bearing2_6": 1290.0,
    "Bearing2_7": 580.0,
    "Bearing3_3": 820.0,
}

# Windows given to the challenge participants before the recording was cut.
CUT_WINDOWS: Final[dict[str, int]] = {
    "Bearing1_3": 1802,
    "Bearing1_4": 1139,
    "Bearing1_5": 2302,
    "Bearing1_6": 2302,
    "Bearing1_7": 1502,
    "Bearing2_3": 1202,
    "Bearing2_4": 612,
    "Bearing2_5": 2002,
    "Bearing2_6": 572,
    "Bearing2_7": 172,
    "Bearing3_3": 352,
}

TEST_BEARINGS: Final = tuple(OFFICIAL_RUL_S)
ALL_BEARINGS: Final = LEARNING_BEARINGS + TEST_BEARINGS


def condition_of(bearing_id: str) -> Condition:
    """Return the operating condition encoded in an identifier such as ``Bearing1_3``."""
    prefix = bearing_id.removeprefix("Bearing").split("_")[0]
    if not bearing_id.startswith("Bearing") or not prefix.isdigit():
        raise ValueError(f"Not a bearing identifier: {bearing_id!r}")
    condition = CONDITIONS.get(int(prefix))
    if condition is None:
        raise ValueError(f"Unknown operating condition in {bearing_id!r}")
    return condition


def life_windows(bearing_id: str) -> int:
    """Windows from the start to the official failure of a test bearing.

    The rig kept recording Bearing1_4 for 2,551 s after its official failure, so the length
    of a file is not the life of the bearing.
    """
    return CUT_WINDOWS[bearing_id] + math.ceil(OFFICIAL_RUL_S[bearing_id] / WINDOW_PERIOD_S)


def split_of(bearing_id: str) -> Split:
    """Return whether a bearing belongs to the learning or the test set."""
    if bearing_id in LEARNING_BEARINGS:
        return "learning"
    if bearing_id in OFFICIAL_RUL_S:
        return "test"
    raise ValueError(f"Unknown bearing: {bearing_id!r}")
