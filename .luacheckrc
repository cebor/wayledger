std = "lua51"
max_line_length = 120
include_files = { "addon/**/*.lua" }

globals = { "WayledgerDB", "SlashCmdList", "SLASH_WAYLEDGER1", "SLASH_WAYLEDGER2" }
read_globals = {
    -- Extend as the addon starts using more of the WoW API.
    "CreateFrame", "C_Timer", "GetBuildInfo", "date", "time", "unpack",
    -- Used directly only inside pcall-protected probe helpers (Probe.lua).
    "C_QuestLog", "C_Traits",
    -- Game API functions are resolved through _G[...] (ns.resolve) and need no entry here.
}
