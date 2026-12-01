std = "lua51"
max_line_length = 120
include_files = { "addon/**/*.lua" }
exclude_files = { "addon/Wayledger/Libs/**" }

globals = {
    "WayledgerDB", "WayledgerSettings", "WayledgerRoute", "SlashCmdList", "SLASH_WAYLEDGER1", "SLASH_WAYLEDGER2",
}
read_globals = {
    -- Extend as the addon starts using more of the WoW API.
    "CreateFrame", "C_Timer", "time",
    -- Frames the UI anchors to (stats window, minimap button, embedded libs).
    "UIParent", "Minimap", "GameTooltip", "UISpecialFrames", "LibStub",
    -- Used directly only inside ns.try (pcall-protected).
    "C_Item", "ItemLocation",
    -- Game API functions are resolved through _G[...] (ns.resolve) and need no entry here.
}
