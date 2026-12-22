# Guild quest analysis

Start with [quest-order-fix.md](quest-order-fix.md): the cause and fix of the Talon's Fang and Shrine of Anephas
bugs. `scripts/apply-quest-fix.py` writes the corrected `GMDATA.PAK`; `python tests/quest_sim.py` runs the real
script bytes before and after.

- `quest-graph.md`: every quest flag and who reads and writes it (`python scripts/quest-graph.py --md ...`).
- `quest-audit-findings.md`: what stands out in that list.

`scripts/dump-scripts.py` writes the scripts to `analysis/scripts-dump/gmdata/` (not in the repo): `dir015.txt` is Miruth (Rogue), `dir019.txt` is
Sabastio (Wizard). Name a script by its directory number. The older "town N" is `dir[N+3]`.

```
python scripts/dump-scripts.py --pak GMDATA --block 15     # the script
python scripts/quest-graph.py --block 15                   # only its quest reads, writes and journal lines
```

Quest state is two arrays per character, journal bytes at `0x660f06` (PC+0x1ce6) and flag bits at `0x6610c8`,
written only by the script VM and by saving and loading. Offer, accept and completion are all in the scripts.
