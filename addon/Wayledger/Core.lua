-- Wayledger core: shared helpers, SavedVariables setup and migration, update scheduling.
-- Boundaries: see AGENTS.md. Data format: see docs/data-contract.md (schemaVersion 4).
local addonName, ns = ...
ns.name = addonName
ns.SCHEMA_VERSION = 4
ns.ADDON_VERSION = "0.7.0"
ns.HELP = "commands: /wl status, /wl snapshot, /wl show, /wl minimap, /wl route"

local MAX_ERROR = 200

function ns.print(msg)
    print("|cff66ccffWayledger|r: " .. tostring(msg))
end

function ns.shorten(s)
    s = tostring(s)
    if #s > MAX_ERROR then
        return string.sub(s, 1, MAX_ERROR) .. "..."
    end
    return s
end

-- Resolves a dotted global path like "C_QuestLog.GetInfo". Returns nil if any part is missing.
function ns.resolve(path)
    local value = _G
    for part in string.gmatch(path, "[^%.]+") do
        if type(value) ~= "table" then
            return nil
        end
        value = value[part]
    end
    return value
end

-- Game API access. Every call goes through these helpers (existence check + pcall).

local function callResult(ok, ...)
    if ok then
        return true, ...
    end
    return false, "error", ns.shorten((...))
end

-- Returns true, ... on success, or false, reason ("missing" | "error"), message (only for "error").
function ns.call(path, ...)
    local fn = ns.resolve(path)
    if type(fn) ~= "function" then
        return false, "missing"
    end
    return callResult(pcall(fn, ...))
end

local function valuesOnly(ok, ...)
    if ok then
        return ...
    end
    return nil
end

-- Optional value: returns the API's values, or nil if it is missing or raised.
function ns.get(path, ...)
    return valuesOnly(ns.call(path, ...))
end

-- Runs fn(...) protected; returns its values or nil. For calls that need more than one API.
function ns.try(fn, ...)
    return valuesOnly(callResult(pcall(fn, ...)))
end

local function needResult(path, ok, ...)
    if ok then
        return ...
    end
    local reason, message = ...
    error({ reason = reason, error = message and (path .. ": " .. message) or path }, 0)
end

-- Required value for a section: raises a section failure (see ns.collect) if the API is missing or raised.
function ns.need(path, ...)
    return needResult(path, ns.call(path, ...))
end

-- Required API for a section: raises a section failure if it doesn't exist.
function ns.require(path)
    local fn = ns.resolve(path)
    if type(fn) ~= "function" then
        error({ reason = "missing", error = path }, 0)
    end
    return fn
end

function ns.nonEmpty(s)
    if type(s) == "string" and s ~= "" then
        return s
    end
    return nil
end

function ns.inCombat()
    return ns.get("InCombatLockdown") == true
end

-- SavedVariables

local function newDB()
    return { schemaVersion = ns.SCHEMA_VERSION, characters = {} }
end

-- Upgrades from schemaVersion n to n + 1 (data contract, migration). Versions without an entry are reset.
local MIGRATIONS = {
    [1] = function(db)
        -- The third GetProfessions() slot holds First Aid in Forever, not Archaeology.
        for _, char in pairs(db.characters or {}) do
            local professions = type(char) == "table" and type(char.snapshot) == "table" and char.snapshot.professions
            if type(professions) == "table" and type(professions.list) == "table" then
                for _, entry in ipairs(professions.list) do
                    if entry.slot == "archaeology" then
                        entry.slot = "firstAid"
                    end
                end
            end
        end
    end,
    -- 3 adds moneyLedger and money counters on event entries; nothing to convert.
    [2] = function() end,
    -- 4 adds moneyIn/moneyOut on event entries; nothing to convert.
    [3] = function() end,
}

local function migrate(db)
    local version = db.schemaVersion
    while type(version) == "number" and version < ns.SCHEMA_VERSION and MIGRATIONS[version] do
        local ok, err = pcall(MIGRATIONS[version], db)
        if not ok then
            ns.print("migration from schema " .. version .. " failed, data was reset: " .. ns.shorten(err))
            return false
        end
        version = version + 1
        db.schemaVersion = version
    end
    return version == ns.SCHEMA_VERSION
end

local function initDB()
    if type(WayledgerDB) ~= "table" then
        WayledgerDB = newDB()
    elseif not migrate(WayledgerDB) then
        -- schemaVersion 0 (probe) and unknown versions are not converted (data contract, migration).
        local old = WayledgerDB.schemaVersion
        WayledgerDB = newDB()
        if type(old) == "number" and old > ns.SCHEMA_VERSION then
            ns.print("data from a newer Wayledger version (schema " .. old .. ") was reset.")
        end
    end
    if type(WayledgerDB.characters) ~= "table" then
        WayledgerDB.characters = {}
    end
    WayledgerDB.addonVersion = ns.ADDON_VERSION
    local version, build, buildDate, tocVersion = ns.get("GetBuildInfo")
    WayledgerDB.client = { version = version, build = build, buildDate = buildDate, tocVersion = tocVersion }
end
ns.initDB = initDB

-- Entry for the current character, created on first use. Nil until the GUID is known.
function ns.character()
    local guid = ns.get("UnitGUID", "player")
    if type(guid) ~= "string" or string.sub(guid, 1, 7) ~= "Player-" or type(WayledgerDB) ~= "table" then
        return nil
    end
    local char = WayledgerDB.characters[guid]
    if type(char) ~= "table" then
        char = {}
        WayledgerDB.characters[guid] = char
    end
    if type(char.snapshot) ~= "table" then
        char.snapshot = {}
    end
    if type(char.eventLog) ~= "table" or type(char.eventLog.entries) ~= "table" then
        char.eventLog = { dropped = 0, entries = {} }
    end
    return char
end

-- Update scheduling: debounced per section, nothing runs in combat.

local DEFAULT_DELAY = 2
local timerToken = {}
local pendingAfterCombat = {}

local function after(delay, fn)
    if not ns.try(function()
        C_Timer.After(delay, fn)
        return true
    end) then
        fn() -- no C_Timer: run now
    end
end
ns.after = after

local function runCollect(section)
    if ns.inCombat() then
        pendingAfterCombat[section] = true
        return
    end
    ns.collect(section)
end

-- Collects a section after `delay` seconds; a newer request for the same section replaces an older one.
function ns.requestUpdate(section, delay)
    local token = (timerToken[section] or 0) + 1
    timerToken[section] = token
    after(delay or DEFAULT_DELAY, function()
        if timerToken[section] == token then
            runCollect(section)
        end
    end)
end

-- Called on PLAYER_REGEN_ENABLED: runs what was postponed, spread out a little.
function ns.flushAfterCombat()
    local i = 0
    for section in pairs(pendingAfterCombat) do
        pendingAfterCombat[section] = nil
        i = i + 1
        ns.requestUpdate(section, 0.5 * i)
    end
end
