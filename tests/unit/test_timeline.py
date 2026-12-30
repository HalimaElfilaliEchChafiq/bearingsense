import numpy as np
import pytest

from bearingsense.copilot.assistant import template
from bearingsense.copilot.guard import unsupported_numbers
from bearingsense.labels.alerts import (
    AlertConfig,
    first_sustained,
    fixed_threshold_alert,
    life_alert,
)
from bearingsense.serving.timeline import Driver, Timeline, facts_at, format_duration


def make(n=20, onset=8, alert=12) -> Timeline:
    column = [1.0 + i for i in range(n)]
    return Timeline(
        bearing_id="Bearing1_3", condition_id=1, speed_rpm=1800, load_n=4000,
        level_ratio=column, indicator=column, threshold=column, kurtosis=column, rms_g=column,
        life_s=[600.0] * n, low_s=[300.0] * n, high_s=[7500.0] * n,
        stage=["healthy"] * 8 + ["degrading"] * (n - 8),
        drivers=[[Driver(sign=f"Sign {i}", direction="shorter", share=0.5)] for i in range(4)],
        driver_stride=5, onset=onset, alert=alert, actual_s=None,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(10, "under 1 min"), (150, "3 min"), (60, "1 min"), (3540, "59 min"), (3590, "1 h"),
     (5400, "1 h 30 min"), (3900, "1 h 05 min")],
)  # fmt: skip
def test_durations(seconds, text):
    assert format_duration(seconds) == text


def test_events_appear_only_once_they_happened():
    timeline = make()
    assert timeline.events_until(7) == []
    assert [e.kind for e in timeline.events_until(8)] == ["wear"]
    assert [e.kind for e in timeline.events_until(12)] == ["wear", "alert"]


def test_facts_before_and_after_wear():
    timeline = make()
    assert "since_onset" not in facts_at(timeline, 7).by_id()
    facts = facts_at(timeline, 14)
    assert facts.value("since_onset") == "1 min"
    assert facts.value("life_high") == "2 h 05 min"
    assert facts.value("signs") == "sign 2"
    assert facts.value("unknown") == "not available"
    with pytest.raises(IndexError):
        facts_at(timeline, 20)


def test_template_is_supported_by_real_facts():
    facts = facts_at(make(), 14)
    for sentence in template(facts).sentences:
        assert unsupported_numbers(sentence.text, [f.value for f in facts.facts]) == []


def test_drivers_follow_the_stride():
    assert make().drivers_at(4)[0].sign == "Sign 0"
    assert make().drivers_at(19)[0].sign == "Sign 3"


def test_alert_rules():
    assert first_sustained(np.array([1, 1, 0, 1, 1, 1], bool), 3) == 5
    assert first_sustained(np.zeros(5, bool), 1) is None
    life = np.array([9000.0, 3000, 3000, 3000, 3000])
    worn = np.array([True, False, True, True, True])
    assert life_alert(life, worn, AlertConfig(3600, 2)) == 3
    assert fixed_threshold_alert(np.array([0.0] * 5 + [50.0] * 5), 1.0, 2) == 6
