---
title: Cover sweep, thresholds 0.70-0.85
started: 2026-01-09T10:12
finished: 2026-01-09T10:40
exit: 0
series: cover-sweep
status: superseded
superseded_by: 2026-01-12-b
author: AI
---

## Purpose

First pass at the full-ice threshold, over a low range.

## Command

`python scripts/sweep.py --thr 0.70:0.85:0.05 --seed 11`

## Inputs

- `project:data/stations.csv`

## Config

- threshold: 0.70-0.85
- seed: 11

## Metrics

- shift per step (days): 1.8
- unusable fraction: 0.21

## Conclusions

- Onset dates move too much in this range; look higher.
