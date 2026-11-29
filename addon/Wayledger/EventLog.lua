-- Wayledger event log: ring buffer of what happened while playing (data contract, schemaVersion 1, eventLog).
local _, ns = ...

local CAPACITY = 5000
local DROP_BATCH = 500
local PROGRESS_INTERVAL = 300 -- seconds

local last = {} -- level, xp, mapID of the last logged entry (for the progress ticker)

local function trim(log)
    local entries = log.entries
    local n = #entries
    if n <= CAPACITY then
        return
    end
    local keep = {}
    for i = DROP_BATCH + 1, n do
        keep[#keep + 1] = entries[i]
    end
    log.entries = keep
    log.dropped = (tonumber(log.dropped) or 0) + DROP_BATCH
end

-- Appends an entry. `fields` may set level/xp itself (e.g. level_up); otherwise they are read now.
-- A field set to false means "known to be unknown": it is not read and stays absent.
function ns.log(entryType, fields)
    local char = ns.character()
    if not char then
        return
    end
    local entry = fields or {}
    entry.t = time()
    entry.type = entryType
    for _, key in ipairs({ "level", "xp" }) do
        if entry[key] == nil then
            entry[key] = ns.get(key == "level" and "UnitLevel" or "UnitXP", "player")
        elseif entry[key] == false then
            entry[key] = nil
        end
    end
    local entries = char.eventLog.entries
    entries[#entries + 1] = entry
    trim(char.eventLog)
    last.level, last.xp = entry.level, entry.xp
    if entry.mapID ~= nil then
        last.mapID = entry.mapID
    end
end

local ZONE_MAP_TYPE = 3 -- Enum.UIMapType.Zone; Cosmic/World/Continent are below it

-- The player's map and its info, or nil. Right after login the best map can still be the continent
-- (or world) until the position is known; such coarse maps count as unknown.
function ns.currentMap()
    local mapID = ns.get("C_Map.GetBestMapForUnit", "player")
    if type(mapID) ~= "number" then
        return nil
    end
    local info = ns.get("C_Map.GetMapInfo", mapID)
    if type(info) ~= "table" or type(info.mapType) ~= "number" or info.mapType < ZONE_MAP_TYPE then
        return nil
    end
    return mapID, info
end

function ns.currentMapID()
    return (ns.currentMap())
end

local function progressTick()
    local level = ns.get("UnitLevel", "player")
    local xp = ns.get("UnitXP", "player")
    local mapID = ns.currentMapID()
    if level == last.level and xp == last.xp and mapID == last.mapID then
        return
    end
    local ok, rested = ns.call("GetXPExhaustion")
    ns.log("progress", {
        level = level,
        xp = xp,
        restedXp = ok and (rested or 0) or nil,
        mapID = mapID,
    })
end

local tickerStarted = false

function ns.startProgressTicker()
    if tickerStarted then
        return
    end
    tickerStarted = ns.try(function()
        C_Timer.NewTicker(PROGRESS_INTERVAL, progressTick)
        return true
    end) or false
end

function ns.eventLogSize()
    local char = ns.character()
    if not char then
        return 0, 0
    end
    return #char.eventLog.entries, tonumber(char.eventLog.dropped) or 0
end
