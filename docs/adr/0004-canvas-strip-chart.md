# 4. A purpose-built strip chart

Status: accepted, December 2026

## Context

The main screen shows a spectrogram, a health level and a remaining-life band under one moving pen, updated 40 times per second. ECharts was the first candidate.

## Decision

One small canvas component draws the three aligned strips. The other charts are SVG components.

## Consequences

The strips share one time axis exactly, only the part that changes is drawn, and the console ships about 158 kB of compressed JavaScript. The cost is that keyboard access, labels and tooltips are our own code, covered by tests.
