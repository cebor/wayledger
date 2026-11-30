# Data output: `data/`

What `wayledger sync` writes for agents. Agents read only this folder, never the WoW folder.
`data/` is gitignored because it holds private character data. All examples use synthetic data.

Format version: `dataFormatVersion = 1` (in every JSON file). It changes when this layout changes in a way
readers have to adapt to. Input: data contract schemaVersion 2, 3 or 4 (`docs/data-contract.md`).

## Layout
```
data/
  dashboard.html                 -- only after `wayledger dashboard`; for people, not agents
  index.json
  characters/
    Testchar-Example_00000001/     -- first name, last name, last part of the GUID
      character.json
      events.json
      summary.md
```
The folder name is fixed on the first sync and kept in `index.json`, so it stays the same when a character is
renamed. Characters that are no longer in the SavedVariables keep their folder.

## `index.json`
```json
{
  "dataFormatVersion": 1,
  "syncedAt": 1764500000, "syncedAtIso": "2025-11-30T12:13:20+01:00",
  "characters": {
    "Player-0000-00000001": {
      "directory": "Testchar-Example_00000001", "name": "Testchar Example",
      "class": "Mage", "race": "Orc", "faction": "Horde", "level": 12,
      "syncedAt": 1764500000, "syncedAtIso": "..."
    }
  }
}
```

## `character.json`
The latest state from the SavedVariables, validated and normalized:
- `guid`, `name`, `syncedAt`/`syncedAtIso`, `source` (`schemaVersion`, `addonVersion`, `client`).
- `snapshot`: the sections of the data contract with the same field names. Additions:
  - every section with `capturedAt` also has `capturedAtIso` (local time with offset);
  - items in `equipment` and `bags` have `name`, read from the item link.
  - Sections the addon could not collect stay `{ "available": false, "reason", "error", "capturedAt" }`.
- `completedQuests`: `{ capturedAt, capturedAtIso, count, ids }` (ids sorted, without duplicates).
- `stats`: figures from the event log archive (see below).
- `warnings`: what validation dropped (wrong types, unknown fields, broken entries).

Rules from the data contract still apply: **an absent field means unknown**; nothing is filled in.

## `events.json`: event log archive
```json
{
  "dataFormatVersion": 1, "guid": "Player-0000-00000001", "updatedAt": 1764500000,
  "addonDropped": 0,
  "xpMaxByLevel": { "12": 8800 },
  "mapNames": { "1411": "Durotar" },
  "entries": [ { "t": 1764400000, "tIso": "...", "type": "session_start", "level": 11, "xp": 6000 } ]
}
```
- Every sync merges the addon's event log into `entries` (sorted by `t`). Entries the addon's ring buffer drops later
  stay here, so the archive grows beyond the addon's 5000 entries. Matching ignores `tIso` and counts identical
  entries, so a sync never adds an entry twice.
- `addonDropped`: highest `eventLog.dropped` seen. Entries dropped before the first sync are lost.
- `xpMaxByLevel`: XP needed per level, collected from `snapshot.progress` over time (events carry no `xpMax`).
- `mapNames`: names for map IDs, from `zone` entries and `snapshot.location`.
- Entry fields are those of the data contract plus `tIso`.

## `stats`
Data preparation only, no strategy. Rules:
- An addon session runs from `session_start` to `session_end`. Sessions less than 5 minutes apart (a `/reload`, a quick
  reconnect) form one **play session** (`segments` counts them).
- Time between two consecutive entries of an addon session counts as play time for the level and map at the earlier
  entry. The gap between sessions is not play time. Idle time inside a session counts.
- Maps coarser than a zone (Cosmic 946, Azeroth 947, Kalimdor 1414, Eastern Kingdoms 1415) count as unknown map.
  Addon versions before 0.2.1 logged them right after login; `events.json` keeps those entries unchanged.
- XP is the sum of the differences between consecutive entries with `level` and `xp`, including across session gaps.
  Values that would make XP go down are skipped (e.g. a torn-down client on logout). Across a level-up, XP is exact
  only if `xpMaxByLevel` knows the old level; otherwise it is a lower bound and `xpExact` is `false`.
- Gold is the sum of the differences of `moneyEarned`/`moneySpent` between consecutive entries that have them,
  including across session gaps, attributed like XP (map at the earlier entry, level of the earlier entry). A drop
  (reset ledger) is skipped. `null` = not measured (addon before 0.3.0).
- `moneyEarnedBy`/`moneySpentBy` (category → copper, categories in `docs/data-contract.md`, "Money categories") sum
  the entries' `moneyIn`/`moneyOut` with the same attribution. `moneyEarned` minus the sum of `moneyEarnedBy` is not
  categorized (logged by an addon before 0.6.0); the same for spending. `{}` = nothing categorized.
- A play session without `session_end` (client crash) has `endedBy = "unknown"` and ends at its last entry.

```json
{
  "totals": { "activeTimeSec": 5180, "xp": 3100, "xpExact": false, "xpPerHour": 2154, "sessions": 1,
              "questsTurnedIn": 1, "questXp": 700, "questMoney": 1500, "deaths": 1, "levelUps": 1,
              "moneyEarned": null, "moneySpent": null, "moneyEarnedBy": {}, "moneySpentBy": {},
              "firstEvent": 1764400000, "lastEvent": 1764405200 },
  "sessions": [ { "start": 1764400000, "end": 1764405200, "startIso": "...", "endIso": "...", "activeTimeSec": 5180,
                  "segments": 2, "endedBy": "logout", "startLevel": 11, "endLevel": 12, "xp": 3100,
                  "xpExact": false, "xpPerHour": 2154, "questsTurnedIn": 1, "deaths": 1,
                  "moneyEarned": null, "moneySpent": null, "moneyEarnedBy": {}, "moneySpentBy": {} } ],
  "zones": [ { "mapID": 1411, "name": "Durotar", "timeSec": 5176, "xp": 3100, "xpExact": false, "xpPerHour": 2156,
               "questsTurnedIn": 1, "deaths": 1, "moneyEarned": null, "moneySpent": null, "moneyEarnedBy": {},
               "moneySpentBy": {} } ],
  "levels": [ { "level": 11, "timeSec": 1200, "xp": 1400, "xpExact": false, "xpPerHour": 4200,
                "questsTurnedIn": 1, "deaths": 0, "moneyEarned": null, "moneySpent": null, "moneyEarnedBy": {},
                "moneySpentBy": {} },
              { "level": 12, "reachedAt": 1764401200, "timeSec": 3980, "xp": 1700, "xpExact": true,
                "xpPerHour": 1538, "questsTurnedIn": 0, "deaths": 1, "moneyEarned": null, "moneySpent": null,
                "moneyEarnedBy": {}, "moneySpentBy": {} } ]
}
```
The example is `compute` on the test fixture with `xpMaxByLevel = { 12: 8800 }`. `xpPerHour` is `null` below one
minute of play time. `zones` are sorted by time spent, `levels` by level.

## `summary.md`
A readable overview for agents and the player: progress, location, play statistics (last 10 sessions, by zone, by
level), quest log with objectives, completed quest count, talents with import string, professions, skills (rows
that only differ by `skillID` shown once), equipment, bags (quest items), and data issues (unavailable sections,
warnings). It is generated from `character.json` and `events.json`; for exact values, read the JSON.

## `dashboard.html`
Written by `wayledger dashboard` from `index.json` and `events.json`: one static HTML page with inline SVG charts per
character (level over play time, XP/h per session, zones, days, deaths). It has no JavaScript and loads nothing from
the network. Agents read the JSON, not this file.

## Known limits
- A map gets its name from `zone` entries and `snapshot.location`. A map the character only logged in or out at,
  without a zone change, shows as `map <mapID>` until a later sync sees its name; `mapNames` keeps it from then on.
- In a recap, the money categories of the first entry after midnight can include up to about 5 minutes from the
  previous day (an entry's `moneyIn`/`moneyOut` cover the time since the previous entry).
