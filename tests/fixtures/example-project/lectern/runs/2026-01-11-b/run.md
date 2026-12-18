---
title: Cover sweep, whole season at once
started: 2026-01-11T09:30
finished: 2026-01-11T09:52
exit: 1
series: cover-sweep
status: failed
author: AI
---

## Command

`python scripts/sweep.py --thr 0.80:0.95:0.05 --seed 17 --all`

## Config

- threshold: 0.80-0.95
- seed: 17

## Notes

Ran out of memory holding the whole image stack; the next run reads one week at a time.
