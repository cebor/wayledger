# AGENTS.md: Wayledger

Wayledger gets character data out of **World of Warcraft: Forever** and hands it to
agents locally, for example so they can work out a leveling strategy. The project has
two parts with a clear boundary between them:

```
 WoW Forever client (Windows)                 WSL / Linux
┌──────────────────────────┐     file     ┌──────────────────────────┐      ┌──────────────┐
│ addon/Wayledger  (Lua)   │ ──────────▶  │ syncer/  (Python)        │ ───▶ │ data/        │ ──▶ agents
│ collects data, writes    │ SavedVars    │ reads SavedVariables,    │      │ JSON + .md   │     (running in
│ WayledgerDB              │ (.lua)       │ validates, normalizes    │      │ (gitignored) │      this repo)
└──────────────────────────┘              └──────────────────────────┘      └──────────────┘
```

Status: **Working pipeline.** Addon 0.7.0 writes data contract v4; the syncer validates it and exports `data/`.
If a change would cross one of the boundaries described here, clarify it with the user first.

## Using the character data
When the user asks about their character or leveling (e.g. "where should I level next?"):
1. Run `cd syncer && uv run wayledger sync` to get fresh data. If it fails because `wayledger.toml` is missing,
   help the user set it up (see README). If the data looks stale, remind the user that WoW only saves on `/reload`,
   logout or exit.
2. Read `data/index.json`, then `data/characters/<directory>/summary.md`. For exact values use `character.json`
   (snapshot, completed quest IDs, stats) and `events.json` (full event history). Format: `docs/data-output.md`.
3. Never read the WoW folder directly, and never write to `data/` by hand.
4. An absent field means unknown. Say so instead of guessing. Check `capturedAt` before relying on a value, and
   mention unavailable sections or warnings if they matter for the answer.
5. `xpExact = false` marks XP figures that are a lower bound. Play time includes idle time inside a session.
6. Game knowledge beyond the data (drop rates, zone level ranges) comes from Wowhead (rule 7) or from you, not from
   the repo. Prefer Wowhead where it has the value, and say when you are unsure.
7. Quest details (start NPC, location, objectives, rewards) come from Wowhead's Forever database. Look them up when
   the answer depends on them. The repo itself still makes no network calls and stores no quest data.
   - **First try the tooltip service** (JSON, no bot challenge):
     `https://nether.wowhead.com/forever/tooltip/<type>/<id>` with `<type>` = `quest`, `npc`, `item`, `zone`.
     Quests give name and objective text; NPCs give level, zone ID and coordinates; zones give the level range;
     items give quality, item level and sell price. Keep the `/forever/` prefix: without it you get Retail data.
   - **Use the full page only for what the tooltip lacks** (start/end NPC, rewards, prerequisites):
     `https://www.wowhead.com/forever/quest=<questID>` (`npc=`, `item=`, `zone=` the same way). Automated requests
     often get an AWS WAF challenge (HTTP 202) or a 403. Don't try to bypass it; say the detail is unavailable.
8. For a recap of one day ("what did I do yesterday?"), run `cd syncer && uv run wayledger recap --date YYYY-MM-DD`
   after `sync` and base the answer on its output. It lists quest IDs only; get the names from Wowhead (rule 7).
9. To hand the user a route, write `route.toml` in the repo root (format: `docs/route.md`, template:
   `route.example.toml`). Use zone names exactly as `data/` shows them, then run `cd syncer && uv run wayledger deploy`
   and tell the user to `/reload`. Steps are zones with a level or quest target, not single quests.

## Language and communication
- Talk to the user in **their language** (the language they write in). Code, identifiers, commit messages, code comments and docs are in **English**.
- Agree on decisions with the user before implementing them. Record agreed decisions in `docs/decisions.md`.

## Repo layout
| Path | Contents |
|---|---|
| `addon/Wayledger/` | The WoW addon: exactly what gets copied to `Interface/AddOns/Wayledger/` |
| `syncer/` | Python package `wayledger`: parser, model, stats, export and the CLI (`wayledger …`) |
| `docs/data-contract.md` | **Contract** between addon and syncer (format of `WayledgerDB`) |
| `docs/data-output.md` | Format of `data/` (what agents read) |
| `docs/route.md` | Route file format and tracker behavior (agent → addon) |
| `docs/decisions.md` | Decision log |
| `data/` | Syncer output for agents (gitignored, holds private character data) |
| `references/` | Local clones of reference projects (gitignored, never ship or copy them) |
| `wayledger.toml` | Local config with WoW paths (gitignored; template: `wayledger.example.toml`) |
| `route.toml` | Current route for the tracker (gitignored; template: `route.example.toml`) |

## Boundaries

### Addon (`addon/Wayledger`)
- **Target client: WoW Forever only** (Interface `16001`, internal name "Camelot").
  Forever uses the **Mainline/Retail API family** (`C_QuestLog`, `C_Container`, …), *not* the Classic API.
  Retail and Classic support are out of scope.
- **Lua 5.1.** No external dependencies, and no libraries unless we agreed on them.
- **Its only job is collecting and persisting data.** It writes `WayledgerDB` (SavedVariables).
  It has no strategy logic. Besides a few slash commands it has a minimap button and one read-only stats window that
  visualizes the event log ring buffer (figures follow the syncer's `stats` rules, simplified). It also shows a route
  tracker for the route an agent planned (`route.toml`, see `docs/route.md`); the addon only displays and checks it
  off. Anything bigger belongs in the syncer (`wayledger dashboard`).
- Wrap **every** game API call defensively: check that the function exists, then call it with `pcall`.
  If a value is missing, mark it as missing explicitly; never fabricate it.
- Keep the game smooth. Split up large collections (e.g. completed quests) with `C_Timer`, and run nothing expensive in combat.
- WoW only writes SavedVariables on `/reload`, logout or game exit, and data is lost if the client crashes.
  Design around this; don't try to work around it.
- The **format of `WayledgerDB` is defined only in `docs/data-contract.md`**.
  Any change goes there first, with a `schemaVersion` bump.
- **Store character state, not static game data.** If Wowhead can reproduce a value from an ID (quest giver,
  rewards, NPC locations, item stats), store the ID only. Short display names next to an ID (quest titles, talent
  names) are fine so `data/` stays readable offline.

### Syncer (`syncer/`)
- **Treat the WoW folder as read-only.** Never write to or delete anything in `WTF/` or `Interface/`.
  The only exception is the explicit addon deploy command, which may write to `Interface/AddOns/Wayledger/` only
  (the addon files plus `Route.lua` generated from `route.toml`).
- **SavedVariables are untrusted input.** Parse them; never execute them as Lua code.
- Agents read `data/`, never the WoW folder directly.
- The core (`wayledger` library: parsing, model, export) is independent of how it is invoked.
  The CLI is a thin wrapper around it. An MCP server is deferred (agents run inside this repo and use the CLI);
  if it comes, it is a second thin wrapper on the same core.
- Python ≥ 3.12, managed with `uv`. Tooling: `ruff` (lint/format), `pytest`.

### Out of scope (for now)
- The leveling strategy itself. Agents derive it from `data/`, and the repo only provides the data.
- Network access of any kind (Battle.net API, uploads). If it is ever needed, it is a separate decision.
- Quest databases (QuestieDB etc.) and caches of Wowhead data. Clarify the license before using a quest database.

## Licenses and third-party code
- The project is **MIT**.
- **HammerLink is GPL-3.0.** We may adopt its ideas and API knowledge, but **we copy no code from it**.
- MIT/zlib/public-domain code (e.g. Lodestar Guides, LibDeflate) may be used with attribution.
  Record what we adopted in `docs/decisions.md`.
- Agreed exception (2026-12-01): the WoW libraries LibStub, CallbackHandler-1.0, LibDataBroker-1.1 and LibDBIcon-1.0
  are embedded unmodified in `addon/Wayledger/Libs/` (see THIRD-PARTY-NOTICES.md); never edit them, update them only
  as whole files from an upstream release.

## Privacy
- Character data stays local. `data/`, `wayledger.toml` and any SavedVariables copies are gitignored, and that must not change.
- Never commit real character dumps as test fixtures. Use synthetic data only.

## Tools and commands
```sh
# Addon
luac5.1 -p addon/Wayledger/*.lua          # syntax check (Lua 5.1)
luacheck addon/                           # lint (.luacheckrc)

# Syncer
cd syncer && uv sync                       # install dependencies
uv run ruff check . && uv run ruff format --check .
uv run pytest
uv run wayledger --help
uv run wayledger inspect                  # show what the SavedVariables contain
uv run wayledger sync                     # write data/ (format: docs/data-output.md)
uv run wayledger recap [--date YYYY-MM-DD]  # one day of play from data/ (writes nothing)
uv run wayledger dashboard                # data/dashboard.html: charts over the full history
uv run wayledger deploy [--dry-run]       # copy addon/Wayledger to Interface/AddOns/Wayledger
glassbox start --addon addon/Wayledger   # visual test outside the game (see ../glassbox/AGENTS.md)
```
In-game: `/reload`, `/dump <expr>`, `/console scriptErrors 1`, BugSack/BugGrabber.
After every addon change that passes `luac5.1 -p` and `luacheck`, run `uv run wayledger deploy` without asking
(the user wants this). Then tell the user whether `/reload` is enough.

## References (read-only, clone into `references/` as needed)
- Blizzard UI source, branch `forever`: https://github.com/Gethe/wow-ui-source/tree/forever
  (the `Blizzard_APIDocumentationGenerated` folder is the API reference)
- ForeverAPI (real Forever API, LuaLS definitions): https://github.com/zmarotrix/ForeverAPI
- HammerLink (GPL, ideas only): https://github.com/consecrated-hammer/HammerLink
- Lodestar Guides (MIT, Forever leveling guide, QuestieDB routes): https://www.curseforge.com/wow/addons/lodestar
- VS Code: `sumneko.lua` + `ketho.wow-api`

## Git
- Only commit or push when the user asks. Use small, focused commits.
- Commit messages follow [CONTRIBUTING.md](CONTRIBUTING.md): imperative subject **without prefixes** (no `feat:`,
  no `[addon]`), a body that explains why, and git trailers at the end (`Component:` always; `Schema-Version:`,
  `Data-Format:`, `Fixes:`, `Refs:`, `Co-authored-by:` as needed).
