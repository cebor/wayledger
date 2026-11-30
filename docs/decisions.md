# Decisions

| Date | Decision | Reason |
|---|---|---|
| 2026-11-29 | Name: **Wayledger** | No WoW addon found with this name in a web search |
| 2026-11-29 | Build our own addon instead of using HammerLink | HammerLink lacks XP, zone, Forever talents and a snapshot on disk |
| 2026-11-29 | Target client: WoW Forever only | Focus |
| 2026-11-29 | Syncer: Python, CLI first; MCP later as a thin layer over the same core | Simple start, extensible |
| 2026-11-29 | License: MIT; no HammerLink code (GPL), ideas only | License compatibility |
| 2026-11-29 | Storage format: plain Lua tables in SavedVariables; the syncer has its own safe Lua-table parser | Readable in-game with `/dump`, no JSON encoder needed in the addon |
| 2026-11-29 | Probe first: fields are fixed only after a probe run in Forever; `schemaVersion = 0` marks the probe phase | Don't define a format the client can't deliver |
| 2026-11-29 | Character key: player GUID (`UnitGUID("player")`, e.g. `Player-0000-00000001`); first and last name are plain fields | Forever has no realms; `UnitName` returns (first name, last name) and `GetRealmName()` returns `""`. The GUID survives renames |
| 2026-11-29 | No played time in schema v1 | `RequestTimePlayed()` prints to the chat; active time can be derived from the event log |
| 2026-11-29 | Data contract schemaVersion 1 agreed (snapshot sections, completedQuests, event log ring buffer of 5000) | Based on two probe runs in Forever; see `docs/data-contract.md` |
| 2026-11-29 | Data contract schemaVersion 2: profession slot `firstAid` instead of `archaeology`; coarse maps (continent and above) count as unknown; implausible values in `session_end` (real logout or disconnect) are taken from the snapshot and marked with `fromSnapshot` | Findings from the first test round with addon 0.1.0; v1 data is migrated, not reset |
| 2026-11-29 | Syncer keeps an event log archive in `data/` (`events.json`), merged on every sync | The addon's ring buffer drops old entries; `data/` is the long-term history |
| 2026-11-29 | Character folders in `data/characters/` are named `First-Last_<last GUID part>`, fixed on the first sync | Readable and unique; stable across renames via `index.json` |
| 2026-11-29 | The syncer derives simple figures (sessions, XP/h, XP per zone and level, quests, deaths) | Data preparation, not strategy; agents don't have to recompute them |
| 2026-11-29 | Probe support (schemaVersion 0) removed from the syncer; it reads schemaVersion 2 only | Probe data no longer exists; the contract keeps the v0 section as documentation |
| 2026-11-29 | MCP server deferred | Users clone the repo and run Claude Code in it; `AGENTS.md` tells agents to run `wayledger sync` and read `data/` |
| 2026-11-29 | Commit messages: no subject prefixes; metadata in git trailers (`Component:`, `Schema-Version:`, `Data-Format:`, `Fixes:`, `Refs:`, `Co-authored-by:`) | Readable subjects; trailers are machine-readable via `git log --format='%(trailers)'` |
| 2026-11-29 | Agents talk to the user in the user's language (was: German) | Other people clone the repo and run agents in it |
| 2026-11-29 | Agents look up quest details on Wowhead Forever (`wowhead.com/forever/quest=<ID>`) while answering; no quest data in the repo | Only one user for now; avoids a quest database and its license question. The repo still makes no network calls |
| 2026-11-29 | Agents query Wowhead's tooltip service (`nether.wowhead.com/forever/tooltip/<type>/<id>`) first and open full pages only for details the tooltip lacks; no WAF bypass | Wowhead has no public API. Full pages sit behind an AWS WAF JS challenge (HTTP 202, `&xml` gives 403); the tooltip service answers plain requests with JSON for Forever data |
| 2026-11-29 | Store only what Wowhead can't reproduce: character state plus IDs, no static game data (quest givers, rewards, NPC locations, item stats) and no Wowhead cache or HTTP client; short display names next to IDs stay | Minimal data; static data is one lookup away. Accepted cost: details that only full Wowhead pages have may be unavailable to agents behind the WAF challenge |
| 2026-11-29 | Day recap as a read-only CLI command `wayledger recap` over `data/`; a day runs midnight to midnight in local time, sessions over midnight are split, quests as IDs | Figures follow the `stats` rules instead of agents recomputing them; nothing new in `data/` |
| 2026-11-30 | Data contract schemaVersion 3: lifetime money counters (`moneyLedger`, `moneyEarned`/`moneySpent` on every event entry); the syncer reads schemaVersion 2 and 3; the recap shows gold earned, spent and net | Loot, sales and mail only show up as balance changes; counters keep income and spending apart even inside one 5-minute progress window |
| 2026-11-30 | Addon 0.4.0 gets a minimap button (own code, no LibDBIcon) and a read-only stats window over the event log ring buffer; UI preferences live in a second SavedVariable `WayledgerSettings`, outside the data contract | User request; LibDBIcon would be a new library; settings outside `WayledgerDB` need no schemaVersion bump |
| 2026-11-30 | `wayledger dashboard` writes `data/dashboard.html`: static HTML with inline SVG charts over the full event archive, no JavaScript, no network | Full history and the syncer's stats rules; the in-game window only sees the ring buffer |
| 2026-11-30 | Agents send a zone-level route to the addon: `route.toml` (repo root, gitignored) → `wayledger deploy` writes it as generated `Route.lua` into `Interface/AddOns/Wayledger/`; addon 0.5.0 shows it in a tracker that checks steps off from live level/XP and completed-quest flags | Addons can't read files or the network at runtime; deploy already owns that folder; no persisted progress means no stale state. Writing the SavedVariables file was rejected (WTF is read-only and WoW overwrites it on logout) |
| 2026-11-30 | Route steps name zones only (with level or quest-ID targets and a short note); no coordinates or NPCs | Keeps the "no static game data" rule; quest details stay on Wowhead |
