<div align="center">

<img src="docs/logo.svg" alt="Wayledger logo" width="112">

# 📜 Wayledger

**Your WoW Forever character, as data your AI can read.**

A tiny in-game addon writes down what your character does, and a local syncer turns it into clean
JSON and Markdown. Then you open the repo in Claude Code and ask *"How should I level from here?"*

![Client](https://img.shields.io/badge/client-WoW%20Forever%2016001-8b5cf6)
![Lua](https://img.shields.io/badge/addon-Lua%205.1-2c2d72)
![Python](https://img.shields.io/badge/syncer-Python%203.12%2B-3776ab)
![Data](https://img.shields.io/badge/data-stays%20local-16a34a)
![License](https://img.shields.io/badge/license-MIT-black)

</div>

---

## How it works

```mermaid
flowchart LR
    subgraph game ["In game"]
        addon["`**Wayledger addon**
        snapshot + event log
        route tracker`"]
    end
    subgraph pc ["On your machine"]
        sv[("`**SavedVariables**
        Wayledger.lua`")]
        sync["`**wayledger sync**
        parse · validate · compute`"]
        data[("`**data/**
        summary.md
        character.json
        events.json`")]
    end
    subgraph you ["You + an agent"]
        agent["`*Plan my next
        3 levels*`"]
    end
    addon -- "/reload, logout, exit" --> sv
    sv --> sync --> data -- reads --> agent
    agent -. "route.toml → wayledger deploy" .-> addon
```

1. **The addon** records your character: a live snapshot (level, XP, quest log, gear, talents, …) and an event log
   (quests, zones, level-ups, deaths, a progress tick every 5 minutes).
2. **WoW saves it** on `/reload`, logout or exit. That's the only way data leaves the game.
3. **`wayledger sync`** parses that file *without executing it*, validates it, archives the event history and
   writes `data/`.
4. **An agent reads `data/`**: open the repo in Claude Code (or any agent that reads `AGENTS.md`) and ask away.
5. **A route goes back** (dashed line): the agent writes `route.toml`, `wayledger deploy` ships it with the addon,
   and the in-game route tracker checks the steps off.

## What you get

A `summary.md` per character, made for agents and still pleasant for humans (synthetic example):

```markdown
# Testchar Example: Level 12 Orc Mage (Horde)

## Progress
- Level 12, XP 2 100 / 8 800 (24%)
- Rested XP 0, normal
- Money 12g 34s 56c
- Mode: Enhanced, Standard

## Play statistics
- Since 2025-11-29 08:06: 1 session, 1h 26m played
- XP 4 100, 2 849 XP/h
- Quests turned in 1 (700 XP, 0g 15s 0c), deaths 1, level-ups 1

| Zone    | Time    | XP    | XP/h  | Quests | Deaths |
|---|---|---|---|---|---|
| Durotar | 1h 26m  | 4 100 | 2 852 | 1      | 1      |

## Quest log
### Durotar
- [11] Example Quest (questID 801)
  - [ ] 3/8 Example Boar slain
```

…plus the talent import string, professions, skills, equipment with item levels, quest items in your bags,
and any data the addon could not collect. For exact values there is `character.json` (snapshot + stats) and
`events.json` (the full event history).

| Collected | Details |
|---|---|
| 🧙 Identity & mode | name, race, class, faction, Classic/Enhanced preset, hardcore, self-found, war mode |
| 📈 Progress | level, XP, rested XP, money |
| 🗺️ Location | zone, subzone, map ID, coordinates |
| 📋 Quest log | every quest with level, header and objective progress, plus all completed quest IDs |
| ⚔️ Gear & bags | equipped items with item level, bag contents, quest items |
| 🌳 Talents | spec, points, every node, the import string |
| 🛠️ Professions & skills | skill levels, weapon skills, languages |
| ⏱️ Event log | sessions, quests accepted/turned in (with rewards), zone changes, level-ups, deaths |

From the event log the syncer derives **sessions, XP per hour, XP per zone, time per level, quest XP and deaths**.
The history is archived in `data/`, so it keeps growing even after the addon's 5000-entry buffer rolls over.

## Quickstart

You need WoW Forever, [`uv`](https://docs.astral.sh/uv/) and this repo. Developed and tested on Windows with
the syncer running in **WSL**; any system that can see the WoW folder should work.

```sh
git clone git@github.com:cebor/wayledger.git && cd wayledger
cp wayledger.example.toml wayledger.toml     # then edit it (see below)
cd syncer && uv sync
uv run wayledger deploy                      # installs the addon into Interface/AddOns/Wayledger
```

`wayledger.toml`:

```toml
[wow]
root = "/mnt/c/Program Files (x86)/World of Warcraft/_forever_"   # WSL path to the Forever folder
account = "YOUR_ACCOUNT"                                          # folder name under WTF/Account/
```

Then:

1. Start WoW and log in (if it is already running, `/reload` picks up the new addon).
2. Play. When you want fresh data: `/reload`.
3. `uv run wayledger sync` to write `data/`.
4. Open the repo in Claude Code and ask:
   - *"Look at my character and suggest where to level next."*
   - *"Which of my quests are nearly done, and which should I drop?"*
   - *"What's my XP per hour by zone? Where was I fastest?"*
   - *"Is my gear falling behind for my level?"*

The agent runs `wayledger sync` itself when it needs fresh data. It reads `data/`, never the WoW folder.

## Commands

| Command | What it does |
|---|---|
| `uv run wayledger sync` | Read the SavedVariables, validate, merge the event archive, write `data/` |
| `uv run wayledger recap [--date YYYY-MM-DD]` | Recap of one day (default today) from `data/`; writes nothing |
| `uv run wayledger dashboard` | Write `data/dashboard.html` (charts over the full history); open it in a browser |
| `uv run wayledger inspect [--json]` | Show what the SavedVariables contain; writes nothing |
| `uv run wayledger deploy [--dry-run]` | Copy the addon (and `route.toml` as the route) into `Interface/AddOns/Wayledger/`; tells you if `/reload` is enough |

In game: the minimap button opens the stats window (left-click) or a menu with status, snapshot, Reload UI and a
position lock (right-click; drag to move). It is a standard LibDBIcon button, so minimap button collectors pick it up.
`/wl status`, `/wl snapshot`, `/wl show` (stats window) and `/wl minimap` (show or hide
the button) do the same from chat. `/wl route` (or the minimap menu) shows or hides the route tracker.

## Privacy and safety

- 🔒 **Local only.** No network access, no uploads. `data/`, `wayledger.toml` and SavedVariables copies are
  gitignored.
- 📖 **The WoW folder is read-only** for the syncer. The single exception is `wayledger deploy`, and it writes only
  to `Interface/AddOns/Wayledger/`.
- 🧪 **Untrusted input.** SavedVariables are parsed by a small Lua-literal parser with size and depth limits.
  Nothing is ever executed.
- 🎮 **Plain addon.** It only reads public game APIs, runs nothing in combat and automates no gameplay. It's an
  observer, nothing more.
- ❓ **No guessing.** If the game didn't deliver a value, the field is absent. Nothing is made up.

## Repo map

```
addon/Wayledger/        the WoW addon (Lua 5.1), exactly what gets deployed
syncer/                 Python package `wayledger`: parser, model, stats, export, CLI
docs/data-contract.md   what the addon writes (WayledgerDB, schemaVersion 3)
docs/data-output.md     what agents read (data/)
docs/decisions.md       why things are the way they are
AGENTS.md               rules for agents working in (and with) this repo
CONTRIBUTING.md         how to contribute
```

## Status

| | |
|---|---|
| ✅ Addon 0.5.0 | snapshot, completed quests, event log, minimap button, stats window, route tracker |
| ✅ Syncer | validation, event archive, stats, `summary.md`, deploy |
| 🔜 Next | level-up check with real data, more insight for agents |
| 💤 Parked | MCP server (not needed while agents run inside the repo), quest database in the repo (agents use Wowhead for now) |

Only **WoW Forever** (Interface 16001) is supported. Retail and Classic Era are out of scope.

## Contributing

Ideas, bug reports and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE). Wayledger takes ideas from other addons but copies no code from GPL projects
(see [docs/decisions.md](docs/decisions.md)). The addon embeds LibStub, CallbackHandler-1.0, LibDataBroker-1.1 and
LibDBIcon-1.0 unmodified; their licenses are listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) and the MIT
license does not cover them. World of Warcraft is a trademark of Blizzard Entertainment;
this project is not affiliated with Blizzard.
