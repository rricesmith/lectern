# Figure manifest

One entry per figure; documents cite an entry by its id. An agent keeps this file up to date;
nothing else writes it. An entry looks like this (inside a comment, so it is not read):

<!--
### onset-map: Onset date by station
- **Status:** to-make | candidate | final
- **Key:** yes
- **Reference:** `project:reference/old-map.png` (where the figure comes from)
- **Candidates:**
  - `project:plots/sweep/` (a folder of options)
- **Final:** `project:plots/onset-map.png`
- **Made by:** `scripts/map.py`
- **Notes:** anything the reviewer should know
-->
