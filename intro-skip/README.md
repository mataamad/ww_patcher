# Skip the Gareth's Dream speech

A 3-byte change to your own `GMDATA.PAK` (offset `0x80f4`: `08 01 00` -> `07 6e 00`). It jumps past the 27 lines of
speech at the start of a new game and keeps the journal and quest setup. Saves are not affected.

```powershell
python scripts/apply-intro-skip.py "C:/Games/Wizards and Warriors/GMDATA.PAK"
python scripts/apply-intro-skip.py "C:/Games/Wizards and Warriors/GMDATA.PAK" --apply --in-place
python scripts/apply-intro-skip.py "C:/Games/Wizards and Warriors/GMDATA.PAK" --restore --in-place
```

The first command only checks the file. The second changes it and keeps a `.bak`. The third undoes it.

Analysis: [../23-gareth-cutscene-skip.md](../23-gareth-cutscene-skip.md).
