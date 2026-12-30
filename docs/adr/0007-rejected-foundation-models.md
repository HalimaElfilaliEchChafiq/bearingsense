# 7. Time-series foundation models were tried and not kept

Status: accepted, December 2026

## Context

Large pretrained forecasters can extend a health curve without training on it. Three were tried on the learning bearings, with one bearing left out at a time.

## Results

| Approach | Challenge score |
|---|---|
| Exponential wear curve | 0.040 |
| Chronos-2, no training | 0.002 |
| Chronos-2, fine-tuned on the other bearings | 0.002 |
| TimesFM 2.5, no training | 0.002 |

MOMENT was tested as a wear detector and did not beat the simple rule.

## Decision

None is used. A health curve that is flat for hours and then climbs in minutes gives a forecaster nothing to extend: the forecasts stay flat and predict lives that are far too long.

## Consequences

The product needs no GPU to serve predictions. The packages are not dependencies of the project, and the trial scripts are not part of the repository.
