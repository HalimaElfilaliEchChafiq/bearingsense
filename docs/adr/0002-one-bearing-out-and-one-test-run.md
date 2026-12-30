# 2. Leave one bearing out, and open the test set once

Status: accepted, December 2026

## Context

There are 17 bearings. Windows of one bearing are nearly copies of each other, so a random split would report how well a model remembers, not how well it predicts.

## Decision

- Features, models, limits and the calibration are chosen by leaving out one of the six learning bearings at a time. Code raises an error when a bearing is on both sides.
- Every interval and average is computed per bearing, never per window.
- The eleven official test bearings are evaluated once, after the choices are written down.

## Consequences

Five models scored higher on the test bearings than the selected model: the GRU, similar lives, CatBoost with the capped target, LightGBM and the spectrogram CNN. They are reported, but the selection was not changed: choosing after seeing the test results would turn the test set into a training set. The evaluation command was run again later, with the same models and settings, to renew the published files. Every number stayed the same.

With eleven bearings the intervals overlap widely, so this ranking is uncertain.
