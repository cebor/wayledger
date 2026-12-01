# Data contract: `WayledgerDB`

This document is the only source of truth for the format the addon writes and the syncer reads.
Any change starts here and comes with a `schemaVersion` bump.

Status: **schemaVersion 4 is agreed (2026-11-30) and written by addon 0.6.0 and later.** schemaVersion 3 was written by addon
0.3.0–0.5.0 and is migrated on load (nothing to convert, see "Changes from schemaVersion 3"). schemaVersion 2 was
written by addon 0.2.0–0.2.1 and is migrated on load (see "Changes from schemaVersion 2"). schemaVersion 1 was
written by addon 0.1.0 and is migrated on load (see "Changes from schemaVersion 1"). schemaVersion 0 (probe) was
written by addon 0.0.2–0.0.3. The syncer reads schemaVersion 2, 3 and 4 (output: `docs/data-output.md`).
The fields are based on two probe runs and one test round in Forever (client 1.60.1, build 71139) and on the
[ForeverAPI](https://github.com/zmarotrix/ForeverAPI) reference (read only, nothing copied).

All examples below use synthetic data.

## General rules
- Storage format: plain Lua tables (decided 2026-11-29). The syncer parses the Lua table syntax that WoW writes
  and never executes it.
- **Absent field = unknown.** Lua drops `nil`, so a value the addon could not read is simply not there.
  The addon never writes placeholder values (`""`, `0`, `"Unknown"`) for unknown data.
  Exception: where an API documents `nil` as a real value, the contract says so (e.g. `GetXPExhaustion() == nil`
  means "no rested XP", stored as `restedXp = 0`).
- **Whole sections can fail.** Every snapshot section is a table with `capturedAt`. If the addon could not collect
  it, the section is `{ available = false, reason = "missing" | "error", error = "...", capturedAt = ... }`.
  `reason = "missing"`: the API does not exist; `"error"`: a call raised (shortened message in `error`).
- Timestamps are `time()` (Unix seconds, from the client's clock).
- Strings are UTF-8 as the client delivers them. Item links are stored raw (`|cnIQ2:|Hitem:...|h[Name]|h|r`);
  the syncer parses them.
- Forever has no realms. Every character has a first and a last name, and `UnitName("player")` returns
  `(firstName, lastName)`. `GetRealmName()` returns `""`. Never derive keys or labels from realm APIs.
- Nothing is collected in combat (`InCombatLockdown()`); pending updates run after combat ends. None of the APIs below
  return secret values in combat according to ForeverAPI, but staying out of combat keeps the game smooth.
- **`mapID` is zone level or finer.** Right after login `C_Map.GetBestMapForUnit` can return the continent until the
  position is known. Maps with `mapType` below `Zone` (3: Cosmic, World, Continent) count as unknown, so `mapID` and
  the map fields are absent. This applies to `location` and to every event log entry.

## schemaVersion 4

### Envelope
```lua
WayledgerDB = {
  schemaVersion = 4,
  addonVersion = "0.6.0",
  client = { version = "1.60.1", build = "71139", buildDate = "...", tocVersion = 16001 },
  characters = {
    ["Player-0000-00000001"] = {          -- UnitGUID("player")
      snapshot = { ... },                 -- latest state, sections overwritten in place
      completedQuests = { ... },
      moneyLedger = { earned = 0, spent = 0 },  -- lifetime money counters
      eventLog = { ... },                 -- ring buffer
    },
  },
}
```
The addon also writes a second SavedVariable, `WayledgerSettings` (UI preferences, e.g.
`minimap = { minimapPos = 225, hide = false }`), to the same file. It is not part of this contract; the syncer ignores it.

### `snapshot`
Each section is replaced as a whole when it is collected again. Sections carry their own `capturedAt`
because they are updated at different times (see *Collection timing*).

#### `identity`
| Field | Type | Source |
|---|---|---|
| `guid` | string | `UnitGUID("player")` |
| `firstName`, `lastName` | string | `UnitName("player")` |
| `race` | `{ name, file, id }` | `UnitRace("player")`, e.g. `{ "Orc", "Orc", 2 }` |
| `class` | `{ name, file, id }` | `UnitClass("player")`, e.g. `{ "Mage", "MAGE", 8 }` |
| `sex` | number | `UnitSex("player")` (2 = male, 3 = female) |
| `faction` | string | `UnitFactionGroup("player")`, `"Horde"` / `"Alliance"` |

#### `gameMode`
| Field | Type | Source |
|---|---|---|
| `experiencePreset` | number | `C_GameRules.GetForeverExperiencePreset()`: 0 = Classic, 1 = Enhanced |
| `gameMode` | number | `C_GameRules.GetActiveGameMode()`: 1 = Standard |
| `hardcore` | boolean | `C_GameRules.IsHardcoreActive()` |
| `selfFound` | boolean | `C_GameRules.IsSelfFoundAllowed()` |
| `warMode` | boolean | `C_PvP.IsWarModeActive()` |
| `pvpFlagged` | boolean | `UnitIsPVP("player")` |

Whether a character plays on PvE or PvP is not known yet. If no API delivers it, it stays absent.

#### `progress`
| Field | Type | Source |
|---|---|---|
| `level` | number | `UnitLevel("player")` |
| `xp`, `xpMax` | number | `UnitXP`, `UnitXPMax` |
| `restedXp` | number | `GetXPExhaustion()`, `nil` → 0 |
| `restState` | number | `GetRestState()`, 1 = rested, 2 = normal |
| `xpDisabled` | boolean | `IsXPUserDisabled()` |
| `money` | number | `GetMoney()`, in copper |

#### `location`
| Field | Type | Source |
|---|---|---|
| `mapID` | number | `C_Map.GetBestMapForUnit("player")` |
| `mapName`, `mapType`, `parentMapID` | | `C_Map.GetMapInfo(mapID)` |
| `zone`, `subZone` | string | `GetZoneText()`, `GetSubZoneText()` (absent if `""`) |
| `x`, `y` | number | `C_Map.GetPlayerMapPosition(mapID, "player")`, 0..1, rounded to 4 decimals; absent in instances |

#### `questLog`
```lua
questLog = {
  capturedAt = 1764400000,
  numEntries = 45, numQuests = 34,          -- C_QuestLog.GetNumQuestLogEntries()
  quests = {
    {
      questID = 1234,
      title = "Example Quest",              -- C_QuestLog.GetTitleForQuestID / GetInfo().title
      header = "Example Zone",              -- title of the header entry above it in the log
      level = 37, difficultyLevel = 37,
      questClassification = 7,              -- Enum.QuestClassification
      isComplete = false,                   -- C_QuestLog.IsComplete
      isFailed = false,                     -- C_QuestLog.IsFailed (absent if unknown)
      isTask = false,
      frequency = 0,                        -- GetInfo().frequency (daily/weekly)
      objectives = {                        -- C_QuestLog.GetQuestObjectives(questID)
        { text = "0/1 Example Item", type = "item", finished = false, numFulfilled = 0, numRequired = 1 },
      },
    },
  },
}
```
Header entries are not stored as quests; their title becomes the `header` of the quests below them.

#### `equipment`
List of occupied slots 1–19 (`INVSLOT_HEAD` … `INVSLOT_TABARD`):
`{ slot = 16, itemID = 12345, link = "...", quality = 3 }` from `GetInventoryItemID`, `GetInventoryItemLink`,
`GetInventoryItemQuality`. `itemLevel` is added when `C_Item.GetCurrentItemLevel` delivers it.

#### `bags`
Bags 0–4 (backpack and equipped bags), each `{ bag = 0, numSlots = 20, items = { ... } }` with items
`{ slot = 1, itemID = 6948, count = 1, link = "...", quality = 1, isQuestItem = false, questID = nil }`
from `C_Container.GetContainerNumSlots`, `GetContainerItemInfo`, `GetContainerItemQuestInfo`.
The bank is out of scope for v1.

#### `talents`
```lua
talents = {
  capturedAt = 1764400000,
  spec = { index = 1, id = 1482, name = "Mage", role = "DAMAGER" },   -- C_SpecializationInfo
  configID = 1000001, treeID = 1112,                                  -- C_ClassTalents / C_Traits.GetConfigInfo
  points = { spent = 37, max = 37, unspent = 0 },                     -- C_Traits.GetTreeCurrencyInfo
  importString = "...",                                               -- C_Traits.GenerateImportString(configID)
  nodes = {                                                           -- only nodes with ranks > 0
    { nodeID = 105762, rank = 1, maxRank = 1, entryID = 130491, definitionID = 1, spellID = 11426, name = "Ice Barrier" },
  },
}
```
`name` comes from `C_Spell.GetSpellInfo(spellID).name`. The import string lets agents and players load a build.

#### `professions`
From `GetProfessions()` and `GetProfessionInfo(index)`:
`{ slot = "primary1" | "primary2" | "firstAid" | "fishing" | "cooking", name, skillLine, skillLevel, maxSkillLevel, skillModifier }`.
The slots follow the return order of `GetProfessions()`. Its third value is Archaeology in Retail but First Aid in
Forever, hence `firstAid`. Empty slots are left out.
`C_TradeSkillUI.GetProfessionInfoBySkillLineID` returned 0 for skill levels in the probe and is not used.

#### `skills`
All skill lines from `C_SkillInfo.GetNumSkillLines()` / `GetSkillLineInfo(index)` (weapon skills, languages,
professions, …): `{ skillID, name, header, rank, maxRank, modifier }`. Header lines are not stored; their name becomes
`header`. Collapsed headers hide their lines, so the addon expands nothing and stores `complete = false` if any header
is collapsed.

### `completedQuests`
```lua
completedQuests = { capturedAt = 1764400000, count = 524, ids = { 2, 24, 25, ... } }  -- sorted ascending
```
From `C_QuestLog.GetAllCompletedQuestIDs()`. Read once per login (deferred) and kept up to date on `QUEST_TURNED_IN`.

### `moneyLedger`
```lua
moneyLedger = { earned = 152340, spent = 80210 }   -- copper
```
- On every `PLAYER_MONEY`, the addon compares `GetMoney()` with the last balance it saw in this UI session. A rise adds
  to `earned`, a drop adds to `spent`. Counting happens immediately, also in combat (one API call).
- At `session_start` (login or `/reload`) the balance is taken as the new baseline without counting, so money changed
  while the addon was not running is not counted. Nothing is counted after `PLAYER_LOGOUT` because the client is
  tearing down. If `GetMoney()` gives no number at login, counting starts at the first `PLAYER_MONEY` that does.
- The counters only grow. They start at 0 when the ledger is created (first use with addon 0.3.0, or after a reset).

#### Money categories
Each `PLAYER_MONEY` change gets the category of the interaction window open at that moment. A window still counts
2 seconds after it closed; an open window counts at most 600 seconds (in case its close event was missed).

|Category|Window / trigger|
|---|---|
|`quest`|`QUEST_COMPLETE` … `QUEST_FINISHED`, and 2 s after `QUEST_TURNED_IN`|
|`loot`|`LOOT_READY`/`LOOT_OPENED` … `LOOT_CLOSED`|
|`vendor`|`PLAYER_INTERACTION_MANAGER_FRAME_SHOW/HIDE` with `Enum.PlayerInteractionType.Merchant` (purchases, sales, buyback, single-item repairs)|
|`repair`|money drop at an open merchant within 2 s after `RepairAllItems()` (post-hook)|
|`training`|interaction `Trainer`|
|`flight`|interaction `TaxiNode`|
|`mail`|interaction `MailInfo` (taking money, postage, sending money, COD)|
|`auction`|interaction `Auctioneer`|
|`trade`|interaction `TradePartner`|
|`other`|no window known (e.g. guild bank, barber, money without loot window)|

`MAIL_CLOSED` never fired in the ForeverAPI live data, hence the interaction-manager events.

### `eventLog`
Ring buffer of what happened while playing, for XP/h, time per level and XP per zone.
```lua
eventLog = {
  dropped = 0,          -- entries removed because the buffer was full
  entries = {           -- oldest first
    { t = 1764400000, type = "session_start", level = 46, xp = 14694, mapID = 1454 },
    { t = 1764400300, type = "progress", level = 46, xp = 16100, restedXp = 5800, mapID = 1454, moneyEarned = 2400, moneySpent = 300, moneyIn = { loot = 2100 }, moneyOut = { repair = 300 } },
    { t = 1764400410, type = "quest_accepted", questID = 1234, level = 46, xp = 16200 },
    { t = 1764400900, type = "quest_turned_in", questID = 1234, xpReward = 4500, moneyReward = 1200, level = 46, xp = 20700, moneyEarned = 2400, moneySpent = 300 },
    { t = 1764401200, type = "zone", mapID = 1411, zone = "Durotar", level = 46, xp = 21000 },
    { t = 1764402000, type = "level_up", level = 47, xp = 0 },
    { t = 1764402100, type = "death", mapID = 1411, level = 47, xp = 300 },
    { t = 1764403000, type = "session_end", level = 47, xp = 2100, mapID = 1411, fromSnapshot = { "progress", "location" } },
  },
}
```
- Every entry has `t`, `type`, `level` and `xp`, so XP rates can be computed without the snapshot.
- `progress`: every 5 minutes while playing, only if XP, map or the money counters changed. Kills are not logged one
  by one.
- `quest_turned_in` from `QUEST_TURNED_IN (questID, xpReward, moneyReward)`; `quest_accepted` from `QUEST_ACCEPTED`;
  `zone` from `ZONE_CHANGED_NEW_AREA`; `level_up` from `PLAYER_LEVEL_UP`; `death` from `PLAYER_DEAD`;
  `session_start` on `PLAYER_ENTERING_WORLD` (login or reload), `session_end` on `PLAYER_LOGOUT`.
- `session_end` on a real logout or a disconnect: the client is already tearing down and reports `UnitXP() == 0`
  and no map (seen on every logout to character select; a `/reload` still delivers real values). Level and XP never go
  down, so values below the `progress` snapshot are not trusted, and without a map the position is unknown. Then the
  snapshot is not overwritten, and `session_end` takes `level`/`xp` from `snapshot.progress` and `mapID` from
  `snapshot.location` instead. These values are at most a few seconds old (debounced updates). The entry lists them in
  `fromSnapshot = { "progress", "location" }` (only the parts that were taken over). If the snapshot has no value
  either, the field is absent.
- A `death` entry can follow right after `session_start` if the character died while disconnected (seen in the
  test round). It is a real death and is kept.
- `level`, `xp`: the values when the event fired. For `quest_turned_in` that is before the reward was added.
- `moneyEarned`, `moneySpent`: the `moneyLedger` values when the entry was logged. Absent while counting is not active
  (no baseline yet, after logout, or addon before 0.3.0). The difference between two entries is the copper earned and
  spent in between.
- `moneyIn`, `moneyOut`: `{ [category] = copper }` (see *Money categories*), the categorized money counted **since the
  previous logged entry**. Only categories with a non-zero amount; absent when nothing was counted or counting is not
  active. Within one addon session, for consecutive entries `a`, `b` with counters:
  `sum(b.moneyIn) == b.moneyEarned - a.moneyEarned` (the same for `moneyOut` and `moneySpent`). Pending amounts reset
  at `session_start`.
- Capacity: 5000 entries. When full, the oldest 500 are removed at once and added to `dropped`.
  That is roughly 100+ hours of play at typical rates.

### Collection timing
WoW writes SavedVariables only on `/reload`, logout or exit, so the addon keeps the snapshot current while playing.

| When | What |
|---|---|
| Login / reload (a few seconds deferred via `C_Timer`) | all sections, `completedQuests` |
| `PLAYER_XP_UPDATE`, `PLAYER_LEVEL_UP` | `progress` |
| `PLAYER_MONEY` | `progress`; `moneyLedger` is counted at once (also in combat) |
| `ZONE_CHANGED_NEW_AREA` | `location` |
| `QUEST_ACCEPTED`, `QUEST_TURNED_IN`, `QUEST_REMOVED`, `QUEST_LOG_UPDATE` | `questLog` (debounced), `completedQuests` (add the ID) |
| `PLAYER_EQUIPMENT_CHANGED` | `equipment` |
| `BAG_UPDATE_DELAYED` | `bags` (debounced) |
| `TRAIT_CONFIG_UPDATED`, `PLAYER_TALENT_UPDATE`, `PLAYER_SPECIALIZATION_CHANGED` | `talents` |
| `SKILL_LINES_CHANGED` | `professions`, `skills` |
| `PLAYER_INTERACTION_MANAGER_FRAME_SHOW/HIDE`, `LOOT_*`, `QUEST_COMPLETE/FINISHED` | money category context (no section) |
| `PLAYER_LOGOUT` | `location`, `progress` (cheap calls only; nothing deferred is possible here; skipped if the values are not plausible, see `eventLog`) |

Debounced updates wait 2 seconds after the last event. Anything that arrives in combat waits until
`PLAYER_REGEN_ENABLED`.

### Slash commands
`/wl status` (what was captured when), `/wl snapshot` (collect everything now), `/wl show` (stats window),
`/wl minimap` (show or hide the minimap button), `/wl route` (show or hide the route tracker, docs/route.md).
`/wl probe` is removed.

### Migration
On load, the addon upgrades older data one version at a time:
- **3 → 4:** nothing to convert; `moneyIn`/`moneyOut` appear on new entries.
- **2 → 3:** nothing to convert; `moneyLedger` is created on first use.
- **1 → 2:** in `snapshot.professions.list`, `slot = "archaeology"` becomes `"firstAid"`. Everything else is kept.
- **0 or missing:** the addon drops `probe` and starts with an empty `characters` table. Probe data is not converted.
- Newer or unknown versions, or a migration that fails, reset `WayledgerDB` (with a chat message).

### Changes from schemaVersion 3
- New optional event log entry fields `moneyIn`, `moneyOut` (categorized money since the previous entry).

### Changes from schemaVersion 2
- New per-character `moneyLedger` (lifetime copper earned and spent).
- New optional event log entry fields `moneyEarned`, `moneySpent`.
- The `progress` entry is now also written when only the money counters changed.

### Changes from schemaVersion 1
- `professions`: slot `archaeology` renamed to `firstAid`.
- `mapID` (in `location` and the event log) is absent instead of a continent ID while the position is not known.
  Format-compatible, but documented with this version.
- `session_end` after a logout or disconnect takes implausible `level`/`xp`/`mapID` from the snapshot and marks them in
  the new optional field `fromSnapshot` (added in addon 0.2.1 without a version bump: optional, and v2 was not
  released yet).

### Notes
- PvE/PvP realm type: no API found yet. The field stays absent until we find one (agreed 2026-11-29).
- Played time is not collected in v1 (decided 2026-11-29): `RequestTimePlayed()` prints "Total time played" to the
  chat. Active play time can be derived from the event log (`session_start`/`session_end`, `progress`).

## schemaVersion 0 (probe)
Temporary format for the probe phase, written by addon 0.0.2–0.0.3. It records which candidate APIs and events work
in Forever, not character data for agents.

```lua
WayledgerDB = {
  schemaVersion = 0,
  addonVersion = "0.0.3",
  client = { version = "1.16.0", build = "12345", buildDate = "...", tocVersion = 16001 },
  probe = {
    ["Player-0000-00000001"] = {        -- UnitGUID("player")
      capturedAt = 1764400000,          -- time()
      firstName = "Testchar",           -- UnitName("player"), 1st value
      lastName = "Example",             -- UnitName("player"), 2nd value (may be absent)
      namespaces = { "C_ClassTalents", "C_Map", ... },  -- all C_* tables in _G, sorted
      apis = {
        ["UnitLevel"] = { available = true, sample = { 12 } },
        ["C_QuestLog.GetInfo"] = { available = false, reason = "error", error = "..." },
        ["C_ClassTalents"] = { available = true, sample = "<table>", members = { "GetActiveConfigID", ... } },
        ["GetXPExhaustion"] = { available = true, returnedNil = true },
      },
      events = {
        PLAYER_XP_UPDATE = { registered = true, fired = 3 },
        SOME_EVENT = { registered = false, error = "..." },
      },
    },
  },
}
```

- `apis` key: global path of the function or namespace (`"C_QuestLog.GetInfo"`).
- `available = false` always has `reason`: `"missing"` (not a function/table), `"error"` (call raised; `error` holds the
  shortened message) or `"skipped"` (a probe it depends on delivered no usable value, e.g. no map ID).
- `available = true` has either `sample` (all return values in a list, shortened by the addon) or `returnedNil = true`.
  Existence-only probes (namespaces, functions we don't call) have `sample = "<function>"` or `"<table>"`.
- Shortened values: strings ≤ 200 chars, tables to depth 2 and ≤ 10 entries; longer arrays become
  `{ count = n, head = { first 5 } }`.
- Namespace probes may list their function names in `members` (sorted, at most 300).
- `namespaces`: names of all global `C_*` tables (sorted, at most 500), to discover Forever-specific APIs.
- Probe entries whose key is not a GUID (`Player-…`, written by addon 0.0.2) are removed on load.
- `events.fired` counts how often the event fired in the session since the last `/reload` (stored on probe and on logout).
