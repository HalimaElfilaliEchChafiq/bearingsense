# 6. Publish results, never recordings

Status: accepted, December 2026

## Context

The dataset page states no right to redistribute the recordings. A first look at the console should not need a download of about 1 GB either.

## Decision

`published/` (under 3 MB) holds the evaluation report, the trained model, the predictions for the eleven test bearings and coarse spectra for display. It holds no waveform. `bearingsense publish` recreates it.

## Consequences

The console opens on real results within seconds. The panel that draws the raw vibration asks for the recordings until they are downloaded.
