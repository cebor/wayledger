# Contributing to Wayledger

Thanks for helping. Wayledger is small on purpose: an addon that observes, a syncer that prepares data, and agents
that do the thinking. This guide covers how to set up, what the ground rules are and how commits look.

## Setup

```sh
git clone git@github.com:cebor/wayledger.git && cd wayledger
cp wayledger.example.toml wayledger.toml      # WoW path and account (gitignored)
cd syncer && uv sync
```

For addon work you also need `luac5.1` and `luacheck` (e.g. `apt install lua5.1 lua-check`).
Useful editor setup: VS Code with `sumneko.lua` and `ketho.wow-api`.

## Before you push

```sh
# Addon
luac5.1 -p addon/Wayledger/*.lua
luacheck addon/

# Syncer (in syncer/)
uv run ruff check . && uv run ruff format --check .
uv run pytest
```

Addon changes are tested in game, too: `uv run wayledger deploy`, then `/reload` (or a client restart if `deploy` says
so), `/wl status`, play a bit, `/reload`, `uv run wayledger inspect`.

## Ground rules

The full set is in [AGENTS.md](AGENTS.md). The ones that matter most:

- **Contract first.** The format of `WayledgerDB` lives only in [docs/data-contract.md](docs/data-contract.md).
  Change it there first, bump `schemaVersion`, and add a migration to the addon. The format of `data/` lives in
  [docs/data-output.md](docs/data-output.md).
- **Decisions are recorded** in [docs/decisions.md](docs/decisions.md), with the reason.
- **Absent means unknown.** The addon never fabricates values; the syncer never fills gaps.
- **Defensive addon code.** Every game API call goes through the helpers in `Core.lua` (existence check + `pcall`).
  Nothing expensive in combat. Lua 5.1, no libraries unless agreed.
- **The WoW folder is read-only** for the syncer. Only `wayledger deploy` writes, and only to
  `Interface/AddOns/Wayledger/`. SavedVariables are parsed, never executed.
- **No real character data in the repo.** Test fixtures are synthetic (e.g. `Testchar Example`,
  `Player-0000-00000001`). Don't paste real dumps into issues either.
- **Licenses.** The project is MIT. HammerLink is GPL-3.0: ideas yes, code no. MIT/zlib code may be used with
  attribution, recorded in `docs/decisions.md`.
- **Out of scope** for now: network access, Retail/Classic support, quest databases without a license check.

## Commits

Small, focused commits. One logical change per commit.

### Message format

```
Add level-up check to the progress ticker

The ticker skipped level-ups that happened between two ticks because it
compared XP only. Compare level and XP together.

Component: addon
Fixes: #12
```

- **Subject:** imperative, capitalized, no period, about 50 characters, at most 72.
  **No prefixes**: not `feat:`, `fix(addon):` or `[syncer]`. What a commit touches goes into a trailer.
- **Body:** what changed and why, wrapped at 72 characters. Leave it out only for trivial changes.
- **Trailers:** a block at the very end, separated by a blank line, in `Key: value` form.

### Trailers

| Trailer | When | Example |
|---|---|---|
| `Component:` | Always. One or more of `addon`, `syncer`, `docs`, `repo` (comma-separated) | `Component: addon, docs` |
| `Schema-Version:` | The commit changes the data contract; the new `schemaVersion` | `Schema-Version: 3` |
| `Data-Format:` | The commit changes the layout of `data/`; the new `dataFormatVersion` | `Data-Format: 2` |
| `Fixes:` | Closes an issue | `Fixes: #12` |
| `Refs:` | Related issue, PR or discussion | `Refs: #9` |
| `Co-authored-by:` | Someone else (or an AI assistant) wrote part of it | `Co-authored-by: Name <name@example.com>` |

Git can add them for you and query them later:

```sh
git commit -m "Add level-up check to the progress ticker" \
  --trailer "Component: addon" --trailer "Fixes: #12"

git log --format='%h %s  [%(trailers:key=Component,valueonly,separator=%x2C )]'
git log --grep='^Schema-Version:' --format='%h %s'   # every contract change
```

## Pull requests

- Branch from `main`, keep the PR focused, and describe what you tested (in game, too, for addon changes).
- Contract or output format changes: update the docs in the same PR, and mention the version bump.
- Expect a question or two before larger changes. It's cheaper to agree on the approach first.

## Language

Code, identifiers, comments, commit messages and docs are in English.
