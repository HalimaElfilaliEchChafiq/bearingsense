# 1. A causal wear detector and two training targets

Status: accepted, December 2026

## Context

A bearing on this test rig stays healthy for most of its life. A target that falls in a straight line from the first minute tells a model that wear starts at once, which is not true. A detector or a scaler that looks at the whole recording would leak the future.

## Options

1. A straight line from the first window.
2. A line that starts when wear is detected (a first predicting time).
3. Both, in one averaged model.

## Decision

The vibration level is compared with the bearing's own early level. Wear is declared when a smoothed level stays above a limit derived from that early period, using past values only. Two sets of boosted trees are trained: one on the plain logarithm of the remaining life, one on the same target capped before wear is detected. Their geometric mean is the prediction.

## Consequences

- With one learning bearing left out at a time, the pair scores 0.293, against 0.241 and 0.225 for each target alone.
- Cutting a recording at any moment never changes an earlier prediction. A test checks this for every feature, detector and model.
- A bearing whose vibration rises only at the very end is missed. On two test bearings wear was detected less than one minute before the end, too late for an alert.
