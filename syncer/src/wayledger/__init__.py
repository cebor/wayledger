"""Wayledger syncer core.

Modules (boundaries, see AGENTS.md):
- savedvars: safe parser for WayledgerDB (untrusted input, never executed)
- config:    reads wayledger.toml and locates the SavedVariables file
- probe:     report for schemaVersion 0 (probe phase)
- cli:       thin CLI over the core (a later MCP server will be a second thin layer)

Planned: model (validated data model per docs/data-contract.md), export (JSON + Markdown to data/).
"""
