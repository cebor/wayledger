# Wayledger

Gets character data out of World of Warcraft: Forever and makes it available locally to agents.

- `addon/Wayledger`: WoW addon (Lua) that writes the data to SavedVariables
- `syncer/`: Python CLI that reads it and prepares it in `data/`

Status: scaffolding. Rules and boundaries are in [AGENTS.md](AGENTS.md), and the data format is in [docs/data-contract.md](docs/data-contract.md).
