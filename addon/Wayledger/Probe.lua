-- Wayledger probe: checks which candidate APIs and events work in WoW Forever.
-- Writes WayledgerDB.probe[<player GUID>] (data contract, schemaVersion 0). Collects no game strategy data.
local _, ns = ...

local MAX_MEMBERS = 300
local MAX_NAMESPACES = 500
local MAX_NODE_SCAN = 300

-- raw[path] holds all raw return values of an earlier probe (list with field n), or nil.
local function first(raw, path, index)
    local values = raw[path]
    return values and values[index or 1]
end

local function isNumber(v)
    return type(v) == "number"
end

-- Finds the first quest log entry that is a real quest, not a category header.
-- Runs inside pcall (see runProbe), so plain API calls are fine here.
local function firstQuest(raw)
    if raw.firstQuest == nil then
        raw.firstQuest = false
        local count = first(raw, "C_QuestLog.GetNumQuestLogEntries")
        if isNumber(count) then
            for i = 1, count do
                local info = C_QuestLog.GetInfo(i)
                if type(info) == "table" and not info.isHeader and isNumber(info.questID) and info.questID > 0 then
                    raw.firstQuest = { index = i, questID = info.questID }
                    break
                end
            end
        end
    end
    return raw.firstQuest
end

local function questIDArgs(raw)
    local quest = firstQuest(raw)
    return quest and { quest.questID }
end

local function configID(raw)
    local id = first(raw, "C_ClassTalents.GetActiveConfigID")
    return isNumber(id) and id
end

local function treeID(raw)
    local info = first(raw, "C_Traits.GetConfigInfo")
    local ids = type(info) == "table" and info.treeIDs
    return type(ids) == "table" and isNumber(ids[1]) and ids[1]
end

-- First talent node with purchased ranks, so the chain node -> entry -> definition -> spell shows a real talent.
local function purchasedNode(raw)
    if raw.purchasedNode == nil then
        raw.purchasedNode = false
        local config = configID(raw)
        local nodes = first(raw, "C_Traits.GetTreeNodes")
        if config and type(nodes) == "table" then
            for i = 1, math.min(#nodes, MAX_NODE_SCAN) do
                local info = C_Traits.GetNodeInfo(config, nodes[i])
                if type(info) == "table" and isNumber(info.ranksPurchased) and info.ranksPurchased > 0 then
                    raw.purchasedNode = nodes[i]
                    break
                end
            end
        end
    end
    return raw.purchasedNode
end

local function entryID(raw)
    local node = first(raw, "C_Traits.GetNodeInfo")
    local entry = type(node) == "table" and node.activeEntry
    return type(entry) == "table" and isNumber(entry.entryID) and entry.entryID
end

local function definitionID(raw)
    local entry = first(raw, "C_Traits.GetEntryInfo")
    return type(entry) == "table" and isNumber(entry.definitionID) and entry.definitionID
end

local function talentSpellID(raw)
    local def = first(raw, "C_Traits.GetDefinitionInfo")
    return type(def) == "table" and isNumber(def.spellID) and def.spellID
end

-- Each entry: path = global function or namespace.
--   args     = fixed argument list
--   argsFrom = function(raw) returning an argument list from earlier raw results, or false/nil to skip
--   exists   = true: only check existence, don't call
--   members  = true (with exists): also list the namespace's function names
local PROBES = {
    -- Identity and mode (Forever has no realms; UnitName returns first and last name)
    { path = "UnitGUID", args = { "player" } },
    { path = "UnitName", args = { "player" } },
    { path = "UnitFullName", args = { "player" } },
    { path = "GetRealmName" },
    { path = "GetNormalizedRealmName" },
    { path = "UnitRace", args = { "player" } },
    { path = "UnitClass", args = { "player" } },
    { path = "UnitLevel", args = { "player" } },
    { path = "UnitSex", args = { "player" } },
    { path = "UnitFactionGroup", args = { "player" } },
    { path = "GetMoney" },
    { path = "UnitIsPVP", args = { "player" } },
    { path = "C_PvP.IsWarModeDesired" },
    { path = "C_PvP.IsWarModeActive" },
    { path = "C_PvP.IsWarModeFeatureEnabled" },
    { path = "C_PvP", exists = true, members = true },
    { path = "C_GameRules", exists = true, members = true },
    -- XP
    { path = "UnitXP", args = { "player" } },
    { path = "UnitXPMax", args = { "player" } },
    { path = "GetXPExhaustion" },
    { path = "GetRestState" },
    { path = "IsXPUserDisabled" },
    { path = "RequestTimePlayed", exists = true }, -- calling it prints to chat
    -- Location
    { path = "C_Map.GetBestMapForUnit", args = { "player" } },
    {
        path = "C_Map.GetMapInfo",
        argsFrom = function(raw)
            local mapID = first(raw, "C_Map.GetBestMapForUnit")
            return isNumber(mapID) and { mapID }
        end,
    },
    {
        path = "C_Map.GetPlayerMapPosition",
        argsFrom = function(raw)
            local mapID = first(raw, "C_Map.GetBestMapForUnit")
            return isNumber(mapID) and { mapID, "player" }
        end,
    },
    { path = "GetZoneText" },
    { path = "GetRealZoneText" },
    { path = "GetSubZoneText" },
    -- Quest log (index 1 is usually a category header, so probe the first real quest)
    { path = "C_QuestLog.GetNumQuestLogEntries" },
    {
        path = "C_QuestLog.GetInfo",
        argsFrom = function(raw)
            local quest = firstQuest(raw)
            return quest and { quest.index }
        end,
    },
    { path = "C_QuestLog.GetQuestObjectives", argsFrom = questIDArgs },
    { path = "C_QuestLog.GetTitleForQuestID", argsFrom = questIDArgs },
    { path = "C_QuestLog.IsComplete", argsFrom = questIDArgs },
    { path = "C_QuestLog.GetQuestTagInfo", argsFrom = questIDArgs },
    { path = "C_QuestLog.GetAllCompletedQuestIDs" },
    { path = "C_QuestLog", exists = true, members = true },
    -- Gear / bags
    { path = "GetInventoryItemLink", args = { "player", 1 } },
    { path = "GetInventoryItemID", args = { "player", 16 } },
    { path = "C_Container.GetContainerNumSlots", args = { 0 } },
    { path = "C_Container.GetContainerItemInfo", args = { 0, 1 } },
    { path = "C_Item.GetItemInfo", exists = true },
    -- Talents (Forever uses the Retail trait system; the Classic talent API is missing)
    { path = "C_SpecializationInfo.GetSpecialization" },
    {
        path = "C_SpecializationInfo.GetSpecializationInfo",
        argsFrom = function(raw)
            local spec = first(raw, "C_SpecializationInfo.GetSpecialization")
            return isNumber(spec) and { spec }
        end,
    },
    { path = "GetSpecializationInfo", exists = true },
    { path = "C_ClassTalents.GetActiveConfigID" },
    {
        path = "C_Traits.GetConfigInfo",
        argsFrom = function(raw)
            local id = configID(raw)
            return id and { id }
        end,
    },
    {
        path = "C_Traits.GetTreeNodes",
        argsFrom = function(raw)
            local id = treeID(raw)
            return id and { id }
        end,
    },
    {
        path = "C_Traits.GetTreeCurrencyInfo",
        argsFrom = function(raw)
            local config, tree = configID(raw), treeID(raw)
            return config and tree and { config, tree, false }
        end,
    },
    {
        path = "C_Traits.GetNodeInfo",
        argsFrom = function(raw)
            local config, node = configID(raw), purchasedNode(raw)
            return config and node and { config, node }
        end,
    },
    {
        path = "C_Traits.GetEntryInfo",
        argsFrom = function(raw)
            local config, entry = configID(raw), entryID(raw)
            return config and entry and { config, entry }
        end,
    },
    {
        path = "C_Traits.GetDefinitionInfo",
        argsFrom = function(raw)
            local def = definitionID(raw)
            return def and { def }
        end,
    },
    {
        path = "C_Spell.GetSpellInfo",
        argsFrom = function(raw)
            local spell = talentSpellID(raw)
            return spell and { spell }
        end,
    },
    { path = "C_ClassTalents", exists = true, members = true },
    { path = "C_Traits", exists = true, members = true },
    { path = "C_SpecializationInfo", exists = true, members = true },
    -- Professions (Retail style; GetNumSkillLines/GetSkillLineInfo are missing)
    { path = "GetProfessions" },
    {
        path = "GetProfessionInfo",
        argsFrom = function(raw)
            local index = first(raw, "GetProfessions")
            return isNumber(index) and { index }
        end,
    },
    {
        path = "C_TradeSkillUI.GetProfessionInfoBySkillLineID",
        argsFrom = function(raw)
            local skillLine = first(raw, "GetProfessionInfo", 7)
            return isNumber(skillLine) and { skillLine }
        end,
    },
    { path = "C_TradeSkillUI.GetAllProfessionTradeSkillLines" },
    { path = "C_TradeSkillUI", exists = true, members = true },
    { path = "C_SpellBook", exists = true, members = true },
}

local EVENTS = {
    "PLAYER_XP_UPDATE",
    "PLAYER_LEVEL_UP",
    "PLAYER_MONEY",
    "QUEST_ACCEPTED",
    "QUEST_TURNED_IN",
    "QUEST_REMOVED",
    "QUEST_LOG_UPDATE",
    "ZONE_CHANGED",
    "ZONE_CHANGED_NEW_AREA",
    "TIME_PLAYED_MSG",
    "BAG_UPDATE_DELAYED",
    "PLAYER_EQUIPMENT_CHANGED",
    "SKILL_LINES_CHANGED",
    "CHARACTER_POINTS_CHANGED",
    "PLAYER_TALENT_UPDATE",
    "PLAYER_SPECIALIZATION_CHANGED",
    "TRAIT_CONFIG_UPDATED",
}

-- Event registration happens at load time, so "fired" counts cover the whole session.
local eventStatus = {}
local eventFrame = CreateFrame("Frame")
for _, event in ipairs(EVENTS) do
    local ok, err = pcall(eventFrame.RegisterEvent, eventFrame, event)
    if ok then
        eventStatus[event] = { registered = true, fired = 0 }
    else
        eventStatus[event] = { registered = false, error = ns.shorten(tostring(err)) }
    end
end

local currentEntry -- probe entry written in this session, updated again on logout

local function copyEvents()
    local out = {}
    for event, status in pairs(eventStatus) do
        out[event] = { registered = status.registered, fired = status.fired, error = status.error }
    end
    return out
end

eventFrame:RegisterEvent("PLAYER_LOGOUT")
eventFrame:SetScript("OnEvent", function(_, event)
    if event == "PLAYER_LOGOUT" then
        if currentEntry then
            currentEntry.events = copyEvents()
        end
        return
    end
    local status = eventStatus[event]
    if status and status.fired then
        status.fired = status.fired + 1
    end
end)

local function sortedNames(tbl, wantedType, pattern, limit)
    local names = {}
    for key, value in pairs(tbl) do
        if type(key) == "string" and type(value) == wantedType and (not pattern or string.find(key, pattern)) then
            names[#names + 1] = key
        end
    end
    table.sort(names)
    for i = #names, limit + 1, -1 do
        names[i] = nil
    end
    return names
end

local function runOne(probe, raw)
    if probe.exists then
        local result = ns.exists(probe.path)
        if result.available and probe.members then
            local value = ns.resolve(probe.path)
            if type(value) == "table" then
                result.members = sortedNames(value, "function", nil, MAX_MEMBERS)
            end
        end
        return result
    end
    local args = probe.args or {}
    if probe.argsFrom then
        local ok, value = pcall(probe.argsFrom, raw)
        if not ok then
            return { available = false, reason = "skipped", error = ns.shorten(tostring(value)) }
        end
        args = value
    end
    if not args then
        return { available = false, reason = "skipped" }
    end
    local result, _, values = ns.safeCall(probe.path, unpack(args))
    raw[probe.path] = values
    return result
end

function ns.runProbe()
    local inCombat = ns.resolve("InCombatLockdown")
    if type(inCombat) == "function" then
        local ok, locked = pcall(inCombat)
        if ok and locked then
            ns.print("not during combat. Try again afterwards.")
            return
        end
    end
    local key = ns.characterKey()
    if not key then
        ns.print("character GUID not available yet. Try again in a moment.")
        return
    end

    local apis, raw = {}, {}
    local okCount, failCount = 0, 0
    for _, probe in ipairs(PROBES) do
        local result = runOne(probe, raw)
        apis[probe.path] = result
        if result.available then
            okCount = okCount + 1
        else
            failCount = failCount + 1
        end
    end

    local firstName, lastName = ns.characterNames()
    currentEntry = {
        capturedAt = time(),
        firstName = firstName,
        lastName = lastName,
        namespaces = sortedNames(_G, "table", "^C_", MAX_NAMESPACES),
        apis = apis,
        events = copyEvents(),
    }
    WayledgerDB.probe[key] = currentEntry
    local label = firstName and (firstName .. (lastName and (" " .. lastName) or "")) or key
    ns.print(string.format("probe done for %s: %d available, %d not. /reload to save.", label, okCount, failCount))
end
