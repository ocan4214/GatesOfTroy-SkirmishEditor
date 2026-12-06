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
- Problem found later: the code section of `Troy.exe` is encrypted by Steam's
  copy protection, so it cannot be read or patched directly. This item is
  blocked unless another way is found.
- Until then the editor caps "Squads per army" at 16.

## Men per squad: confirm levels 1-3 and above 5

- Tested 2026-12-06: level 0 gives 50% of `Men`, level 4 gives 90% (Eastern Shielded
  Archers 64 -> 57), level 5 gives 100%. This fits "(5 + level) tenths, rounded down",
  which the editor now uses for "men in game".
- Levels 1-3 were not checked one by one.
- Values above 5 do not work: at level 10 (tested 2026-12-06) the player's Eastern
  Shielded Archers (Men 64) had 1 man each and the enemy's Eastern Bowmen (Men 80)
  had 152 each. The game seems to read past the end of its 0-5 table, so the
  editor keeps the setting at 0-5. Bigger squads need a higher `Men` instead.

## Men per squad: limits

- The user found 232 men to be the most a squad will take (2026-12-06). An arena with
  four 1000-man squads crashed the game while loading. The editor now caps Men at 232.
- Most men in one battle (both sides, in-game numbers), tested 2026-12-06 with
  16 vs 16 squads at StartingArmySize 5:

  | Men per squad | Battle total | Result |
  |---|---|---|
  | 60 | 1920 | opened |
  | 70 | 2240 | opened |
  | 85 | 2720 | opened |
  | 93 | 2976 | opened |
  | 96 | 3072 | opened |
  | 97 | 3104 | opened |
  | 98 | 3136 | crashed opening the battle |
  | 99 | 3168 | crashed |
  | 100 | 3200 | crashed |
  | 115 | 3680 | crashed |
  | 232 | 3712 (8 vs 8) and 7424 | crashed |

  So the limit is between 3104 and 3135; the editor warns above 3104.
- `BATTLESIZE 8192` in Tweaks.txt did not stop the crash, so that setting does not
  control this limit (it is back to its original commented-out line).
- Not checked: whether the limit is on the total or per side (1552 per side passed,
  1568 crashed, with both sides equal), and whether squads over about 100 men work in
  battle when the total is small.
