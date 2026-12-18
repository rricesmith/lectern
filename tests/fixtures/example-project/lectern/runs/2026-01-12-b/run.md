---
title: Cover sweep, thresholds 0.80-0.95
started: 2026-01-12T14:03
finished: 2026-01-12T14:41
exit: 0
series: cover-sweep
status: kept
author: AI
---

## Purpose

Find the full-ice threshold that onset dates are least sensitive to.

## Command

`python scripts/sweep.py --thr 0.80:0.95:0.05 --seed 17`

## Code

- `analysis@3f2a9c1` (clean)
- tracked: `scripts/sweep.py`, `src/classify/`

## Inputs

- `project:data/stations.csv` sha256 fedcba9876543210

## Config

- threshold: 0.80-0.95
- seed: 17

## Outputs

- `figures:sweep/a-cover.png`
- `figures:sweep/b-cover.png`

## Metrics

- shift per step (days): 0.6
- unusable fraction: 0.21

## Assumptions

- Unusable images are dropped, not filled.
- The 2025 season is representative of the thresholds' behaviour.

## Conclusions

- Onset dates move by under one day across 0.85-0.95; 0.9 is safe.

## Checks

- [AI 2026-01-15] The station list gained two rows after this run; the sweep reads
  neither of them. Basis: `project:data/stations.csv` sha256 6147d0d87d5e1320.
