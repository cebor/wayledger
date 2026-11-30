-- Wayledger events: wires game events to section updates and the event log, plus slash commands.
-- See "Collection timing" in docs/data-contract.md.
local addonName, ns = ...

local LOGIN_DELAY = 5 -- seconds before the full snapshot after login/reload
local LOGIN_SPREAD = 0.5 -- seconds between sections of that snapshot

-- Event -> sections to update (debounced).
local SECTION_EVENTS = {
    PLAYER_XP_UPDATE = { "progress" },
    PLAYER_LEVEL_UP = { "progress" },
    PLAYER_MONEY = { "progress" },
    ZONE_CHANGED_NEW_AREA = { "location" },
    QUEST_ACCEPTED = { "questLog" },
    QUEST_TURNED_IN = { "questLog" },
    QUEST_REMOVED = { "questLog" },
    QUEST_LOG_UPDATE = { "questLog" },
    PLAYER_EQUIPMENT_CHANGED = { "equipment" },
    BAG_UPDATE_DELAYED = { "bags" },
    TRAIT_CONFIG_UPDATED = { "talents" },
    PLAYER_TALENT_UPDATE = { "talents" },
    PLAYER_SPECIALIZATION_CHANGED = { "talents" },
    SKILL_LINES_CHANGED = { "professions", "skills" },
}

-- Events that can change the route tracker (debounced, see Tracker.lua).
local ROUTE_EVENTS = {
    PLAYER_ENTERING_WORLD = true,
    PLAYER_LEVEL_UP = true,
    PLAYER_XP_UPDATE = true,
    QUEST_TURNED_IN = true,
    ZONE_CHANGED_NEW_AREA = true,
}

local handlers = {}

handlers.ADDON_LOADED = function(loadedName)
    if loadedName == addonName then
        ns.initDB()
        ns.initSettings()
        ns.createMinimapButton()
    end
end

handlers.PLAYER_ENTERING_WORLD = function(isInitialLogin, isReloadingUi)
    -- Also fires on every loading screen; only login and reload start a session.
    if not (isInitialLogin or isReloadingUi) then
        return
    end
    ns.resetMoneyBaseline()
    ns.log("session_start", { mapID = ns.currentMapID() })
    for i, section in ipairs(ns.SECTIONS) do
        ns.requestUpdate(section, LOGIN_DELAY + (i - 1) * LOGIN_SPREAD)
    end
    ns.startProgressTicker()
end

-- On a disconnect the client is already tearing down when PLAYER_LOGOUT fires and UnitXP can return 0.
-- Level and XP never go down, so values below the last snapshot are not trusted.
local function progressReliable(char)
    local level = ns.get("UnitLevel", "player")
    local xp = ns.get("UnitXP", "player")
    if type(level) ~= "number" or level < 1 or type(xp) ~= "number" then
        return false
    end
    local last = char.snapshot.progress
    if type(last) == "table" and type(last.level) == "number" and type(last.xp) == "number" then
        return level > last.level or (level == last.level and xp >= last.xp)
    end
    return true
end

-- Logout: on a real logout (and on a disconnect) the client reports no usable XP or map any more; a /reload still
-- does. Unusable values are taken from the snapshot instead (at most a few seconds old) and marked as such.
handlers.PLAYER_LOGOUT = function()
    -- No timers run after this; only cheap, synchronous work.
    local char = ns.character()
    if not char then
        return
    end
    local fields = { mapID = ns.currentMapID() }
    local fromSnapshot = {}
    if progressReliable(char) then
        ns.collect("progress")
    else
        local progress = char.snapshot.progress
        fields.level, fields.xp = false, false
        if type(progress) == "table" and type(progress.level) == "number" and type(progress.xp) == "number" then
            fields.level, fields.xp = progress.level, progress.xp
            fromSnapshot[#fromSnapshot + 1] = "progress"
        end
    end
    if fields.mapID then
        ns.collect("location")
    else
        local location = char.snapshot.location
        if type(location) == "table" and type(location.mapID) == "number" then
            fields.mapID = location.mapID
            fromSnapshot[#fromSnapshot + 1] = "location"
        end
    end
    if #fromSnapshot > 0 then
        fields.fromSnapshot = fromSnapshot
    end
    ns.log("session_end", fields)
    ns.stopMoneyTracking()
end

handlers.PLAYER_MONEY = function()
    ns.trackMoney()
end

handlers.PLAYER_REGEN_ENABLED = function()
    ns.flushAfterCombat()
end

handlers.QUEST_ACCEPTED = function(a, b)
    -- Retail payload is (questID); older clients sent (questLogIndex, questID).
    local questID = type(b) == "number" and b or a
    if type(questID) == "number" then
        ns.log("quest_accepted", { questID = questID })
    end
end

handlers.QUEST_TURNED_IN = function(questID, xpReward, moneyReward)
    ns.markMoneyContext("quest")
    if type(questID) ~= "number" then
        return
    end
    ns.log("quest_turned_in", { questID = questID, xpReward = xpReward, moneyReward = moneyReward })
    ns.addCompletedQuest(questID)
end

handlers.ZONE_CHANGED_NEW_AREA = function()
    ns.log("zone", { mapID = ns.currentMapID(), zone = ns.nonEmpty((ns.get("GetZoneText"))) })
end

handlers.PLAYER_LEVEL_UP = function(newLevel)
    local fields = { level = newLevel }
    -- UnitXP may still hold the old level's XP when the event fires; leave xp out unless the level matches.
    if ns.get("UnitLevel", "player") ~= newLevel then
        fields.xp = false
    end
    ns.log("level_up", fields)
end

handlers.PLAYER_DEAD = function()
    ns.log("death", { mapID = ns.currentMapID() })
end

-- Money category context (data contract, "Money categories"). Cheap; also runs in combat.
handlers.PLAYER_INTERACTION_MANAGER_FRAME_SHOW = function(interactionType)
    local kind = ns.interactionKind(interactionType)
    if kind then
        ns.openMoneyContext(kind)
    end
end

handlers.PLAYER_INTERACTION_MANAGER_FRAME_HIDE = function(interactionType)
    local kind = ns.interactionKind(interactionType)
    if kind then
        ns.closeMoneyContext(kind)
    end
end

handlers.LOOT_READY = function()
    ns.openMoneyContext("loot")
end

handlers.LOOT_OPENED = function()
    ns.openMoneyContext("loot")
end

handlers.LOOT_CLOSED = function()
    ns.closeMoneyContext("loot")
end

handlers.QUEST_COMPLETE = function()
    ns.openMoneyContext("quest")
end

handlers.QUEST_FINISHED = function()
    ns.closeMoneyContext("quest")
end

local frame = CreateFrame("Frame")
local registered = {}

local function register(event)
    if not registered[event] then
        registered[event] = pcall(frame.RegisterEvent, frame, event)
    end
end

for event in pairs(handlers) do
    register(event)
end
for event in pairs(SECTION_EVENTS) do
    register(event)
end
for event in pairs(ROUTE_EVENTS) do
    register(event)
end

frame:SetScript("OnEvent", function(_, event, ...)
    local handler = handlers[event]
    if handler then
        local ok, err = pcall(handler, ...)
        if not ok then
            ns.print("error in " .. event .. ": " .. ns.shorten(err))
        end
    end
    local sections = SECTION_EVENTS[event]
    if sections and type(WayledgerDB) == "table" then
        for _, section in ipairs(sections) do
            ns.requestUpdate(section)
        end
    end
    if ROUTE_EVENTS[event] and type(WayledgerSettings) == "table" then
        ns.requestRouteRefresh()
    end
end)

-- Slash commands

local function age(t)
    if type(t) ~= "number" then
        return "never"
    end
    local s = time() - t
    if s < 60 then
        return s .. "s ago"
    elseif s < 3600 then
        return math.floor(s / 60) .. "m ago"
    end
    return math.floor(s / 3600) .. "h ago"
end

function ns.printStatus()
    ns.print(string.format("schema %d, addon %s", ns.SCHEMA_VERSION, ns.ADDON_VERSION))
    local char = ns.character()
    if not char then
        ns.print("character not known yet.")
        return
    end
    for _, section in ipairs(ns.SECTIONS) do
        local data = section == "completedQuests" and char.completedQuests or char.snapshot[section]
        local line = section .. ": " .. age(type(data) == "table" and data.capturedAt)
        if type(data) == "table" and data.available == false then
            line = line .. " |cffff6666(" .. tostring(data.reason) .. ")|r"
        end
        ns.print(line)
    end
    local size, dropped = ns.eventLogSize()
    ns.print(string.format("event log: %d entries, %d dropped", size, dropped))
    local ledger = char.moneyLedger
    if type(ledger) == "table" and type(ledger.earned) == "number" and type(ledger.spent) == "number" then
        ns.print(string.format("money ledger: earned %d, spent %d copper", ledger.earned, ledger.spent))
    else
        ns.print("money ledger: none yet")
    end
end

function ns.snapshotNow()
    if ns.inCombat() then
        ns.print("not during combat. Try again afterwards.")
        return
    end
    local okCount, failCount = ns.collectAll()
    ns.print(string.format("snapshot: %d sections, %d not available. /reload to save.", okCount, failCount))
end

SLASH_WAYLEDGER1 = "/wayledger"
SLASH_WAYLEDGER2 = "/wl"
SlashCmdList.WAYLEDGER = function(msg)
    local cmd = string.lower(string.match(msg or "", "^%s*(%S*)") or "")
    if cmd == "snapshot" then
        ns.snapshotNow()
    elseif cmd == "status" then
        ns.printStatus()
    elseif cmd == "show" then
        ns.toggleWindow()
    elseif cmd == "minimap" then
        ns.setMinimapButtonShown(WayledgerSettings.minimap.hidden)
    elseif cmd == "route" then
        ns.toggleRouteTracker()
    else
        ns.print(ns.HELP)
    end
end
