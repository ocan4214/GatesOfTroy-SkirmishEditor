# Arena Editor for Gates of Troy

A small fan-made tool for the PC game **Gates of Troy**. It lets you pick two armies and
start a battle between them right away, change unit stats, and set up siege and terrain
battles. You do not have to play a campaign to reach the fight.

It works by writing the game's own plain-text data files. The game itself is not changed.

![Arena tab: two armies, walls level 3 and forest terrain](docs/screenshots/arena_tab.png)

## Requirements

- Gates of Troy (Steam version, Windows), installed and owned by you
- Python 3 with tkinter (included in the standard Windows installer)
- [Pillow](https://pypi.org/project/Pillow/) (`pip install pillow`), used to read the unit icons

## Install and run

1. Put the `ArenaEditor` folder inside the game folder, next to `data`:
   `...\steamapps\common\Gates of Troy\ArenaEditor`
2. Double-click `ArenaEditor.bat`, or run `python arena_editor.py`.

On first start the editor reads the unit icons from the game's own `Data.REZ` file and
keeps them in `icons/`. This takes a few seconds and only happens once.

## Features

### Arena tab: build a battle

- **Unit catalog** showing the game's own unit icons, with search and a type filter.
  Click a unit to add it, and use *Count* to add several at once.
- **Two army strips** (*My army* and *Enemy*) drawn as unit cards, like the army panel
  in the game. Click a card to remove that squad.
- **Culture for each side** (Spartan, Persian, Greek, and so on). Squad names follow
  each culture's own unit list.
- **Squads per army**: 1 to 16. The game ignores any squad past the 16th.
- **Starting squad size** (`StartingArmySize` in `Tweaks.txt`), from 0 to 5. The game
  fields `(5 + level) / 10` of each unit's `Men`: level 0 gives 50%, level 5 gives 100%.
- **Enemy holds position**: makes the enemy side passive, so it waits for your attack.
- **Enemy city (siege)**: *No walls* or *Walls 1-3*. This puts a walled enemy city
  (`WallFort` + `Fort`) on the enemy's tile, so your attack opens a siege battle.
- **Terrain**: *Map default*, *Grass*, *Forest*, *Desert*, *Swamp*, *Hills* or *Dunes*.
  This repaints the land around both armies, so the battle is fought on that ground.
  Water, mountains and rivers are left alone.
- **Men count** under each strip: men listed in the file and men you will see in game.
- **Crash warnings**: a warning when a squad has more than 232 men, or when the battle
  holds more than about 3104 men in total. Both limits were found by testing in game.
- **Random battle**: fills both armies with random units of their cultures. The two sides'
  total battle ratings come out within about 1% of each other, and the battle stays under
  the men limit. Click again for a new draw.
- **Save / Load** army setups as JSON presets in `presets/`.
- **Create arena** writes the scenario. **Remove arena** deletes it again.

### Unit stats tab: edit units

Edits `data/Squads.txt`, the file that holds every unit's stats.

![Unit stats tab: the Spartan Hoplite's stats](docs/screenshots/unit_stats_tab.png)

- **General**: type, men, rating, battle rating, speed, scouting, training.
- **Melee**: chance to hit, damage, agility, armour, shot armour, disorder penalty, trample.
- **Missile**: can shoot, fire rate, shots, range, shot damage.
- **Morale**: discipline, panic, kill equaliser, run and rout factors, retreating.
- **Leader**: leader radius and bonus.
- **Cost and upkeep** for all nine resources.
- **Buildings**: the building a unit requires, plus the upgrade buildings for armour, shot
  armour, damage and morale, with their level 1-4 bonuses.
- Changed values are shown in gold, and edited units are marked in the list.
- **Scale men...** multiplies `Men` for many units at once, capped at 232.
- **Save to game**, **Discard unsaved changes**, **Reset this unit**, and
  **Restore original Squads.txt**.

### Buildings tab

Every value of every building in `data/Buildings.txt`: cost, upkeep, sell price, build time,
building slots, workers and output, required and replaced buildings, cultures that can build
it, garrison, wall level, upgrade levels and more. Lists of nine numbers are labelled with the
resources, and short notes explain the common keys. Search by name; changed buildings are
marked with ●.

### Combat modifiers tab

`data/CombatModifiers.csv`: one table per unit type (Psiloi, Spears, Cavalry and so on),
with a column for each unit type it faces. The game does not document what the 13 rows are.
The file declares 13 rows, the same number as the terrain types, so the editor labels them
with the terrain types. Treat that as a likely reading, not a fact.

### Unit speeds tab

`data/UnitSpds.txt`: the movement points each unit type needs to cross each terrain type on
the campaign map. Lower is faster, and 1000 means the unit cannot cross that terrain.

### Formations tab

`data/formations.csv`: the depth bonus of each formation and its grid of places. Each number
is a place for one man, filled in order from 0, and -1 is an empty spot. The editor will not
save a formation you changed if a place number is used twice or skipped.

### Tweaks tab

Every setting in `data/Tweaks.txt`, shown with the comment the developers wrote above it.
A tick box turns a commented-out setting (such as `BATTLESIZE`) on, or turns a setting off.
Search by name or description.

### Mod profiles tab

- Shows which game files are changed and which are still the originals.
- **Save current files as profile** copies the changed files into `profiles/<name>/`, with
  a short note.
- **Apply profile** puts a profile's files into the game. Files the profile does not have
  go back to the original.
- **Back to the original game** restores every file the editor has changed.
- **Export .zip** / **Import .zip** share profiles. A zip holds only the text data files
  (never game graphics), and only known file names are taken out of an imported zip.

Every data tab has **Save to game**, **Discard unsaved changes** and **Restore original**.
Changed values are shown in gold. Only the values you edit are rewritten, and the rest of
each file stays byte for byte as it was.

### Resource order

The nine resource columns are, in the order the game really uses: Gold, Food, Iron,
Building materials, Horses, Marble, Copper, Wood, Silver. The comment header in
`Squads.txt` gives a different, out-of-date order. The real order comes from what each
resource building produces in `Buildings.txt`.

## Playing the arena

1. Click **Create arena**.
2. In the game, start the scenario called **0. Battle Test**.
3. Your army stands on tile (18, 8) and the enemy is next to it on (19, 8). Select your
   army and right-click the enemy to attack.

## Files the editor changes

| File | What changes | Backup |
|---|---|---|
| `data/maps/Arena/` | New scenario folder, copied from the Tutorial map | Deleted by *Remove arena* |
| `data/MapNames.txt` | One line, `@Arena 0` | `MapNames.txt.arena_backup` |
| `data/Squads.txt` | Unit stats (only when you save stats) | `Squads.txt.arena_backup` |
| `data/Tweaks.txt` | `StartingArmySize`, and any setting on the Tweaks tab | `Tweaks.txt.arena_backup` |
| `data/Buildings.txt` | Building values | `Buildings.txt.arena_backup` |
| `data/CombatModifiers.csv` | Combat modifiers | `CombatModifiers.csv.arena_backup` |
| `data/UnitSpds.txt` | Unit speeds | `UnitSpds.txt.arena_backup` |
| `data/formations.csv` | Formations | `formations.csv.arena_backup` |

Each backup is made once, before the editor first changes that file. Steam's
*Verify integrity of game files* also restores the original files.

## Known limits

- At most 16 squads per army. The limit is inside `Troy.exe` and is not changed.
- At most about 232 men per squad, and about 3104 men per battle. Larger battles crashed
  the game in testing.
- Starting squad size above 5 gives broken squad sizes.
- *Desert*, *Swamp*, *Hills* and *Dunes* terrain, and walls levels 1-2, have not been
  tested in game yet. *Forest* and *Walls 3* have.
- The Buildings, Combat modifiers, Unit speeds, Formations and Tweaks tabs write the files
  correctly (each save changes only the edited values). The in-game effect of each kind of
  change has not been tested one by one yet.

See [TODO.md](TODO.md) for test notes and open questions.

## Legal notice

- This is an **unofficial fan project**. It is not made, endorsed or supported by the
  developers or publishers of Gates of Troy (Slitherine) or by Valve/Steam.
  *Gates of Troy* and all related names and trademarks belong to their owners.
- **No game files are included or distributed.** The repository has the editor's own
  source code and two screenshots of it. Unit icons are read from your own installed copy
  at run time and kept on your computer only. The `icons/` folder is excluded from the
  repository and must not be shared.
- The screenshots in `docs/screenshots/` show the editor with unit artwork from the game.
  They are only there to show what the tool looks like. The artwork belongs to its owners,
  and the screenshots will be removed on request.
- **You need your own legal copy of the game** to use the editor.
- **No copy protection is bypassed.** The editor does not change, patch, unpack or
  decrypt `Troy.exe` or any other program file. It only edits the plain-text data files
  and map files that the game reads from its `data` folder, the same files the game's own
  modding tools edit.
- The editor is for **single-player, personal use**. It is not meant for online play or
  for cheating against other players.
- Use it at your own risk. Back up your game folder before making changes.
