# 3. Conformal bands instead of dropout

Status: accepted, December 2026

## Context

A single number hides how little the data supports. Two methods were compared on the GRU: Monte-Carlo dropout, and conformal prediction calibrated on held-out bearings.

## Decision

Cross-conformal bands on the logarithm of the remaining life, with every bearing carrying the same weight, and separate widths before and after wear is detected. To measure the coverage on one learning bearing, the errors that set its band come from models trained without that bearing, so each pair of bearings needs its own model.

## Consequences

- On held-out learning bearings, dropout bands contained the truth 17 % of the time and conformal bands 81 %, for a nominal 90 %.
- The selected model reaches 87 % on learning bearings and 59 % on test bearings (95 % interval 38 % to 78 %). The guarantee assumes that new bearings resemble the calibration bearings, and six bearings are too few for that. The console therefore shows the measured rate next to every estimate.
