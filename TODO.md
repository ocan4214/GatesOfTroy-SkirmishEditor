# TODO

## Raise the 16 squads per army limit (needs a Troy.exe patch)

- Tested on 2026-12-06: an arena with 20 squads per army was written to
  `data/maps/Arena/armies.txt` (16 hoplites + 4 archers vs 16 Immortals + 4 Sparabara).
  In the game only the first 16 squads of each army appeared; squads 17-20 were
  dropped silently, without a crash.
- So the limit is built into `Troy.exe`; no setting in `Tweaks.txt` changes it.
- Next step: find the code that loads armies (`armies.txt`, `CREATEARMY`, `LOADARMY`)
  and see where the 16 comes from. The army panel, the battle screen and save
  games may also assume 16, so a patch may need more than one change.
  Back up `Troy.exe` before any patch.
- Until then the editor caps "Squads per army" at 16.
