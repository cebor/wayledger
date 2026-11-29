-- Wayledger: addon entry point, SavedVariables setup, shared helpers and slash commands.
-- Boundaries: see AGENTS.md. Data format: see docs/data-contract.md.
local addonName, ns = ...
ns.name = addonName
ns.SCHEMA_VERSION = 0
ns.ADDON_VERSION = "0.0.3"

local MAX_STRING = 200
local MAX_DEPTH = 2
local MAX_ENTRIES = 10
local HEAD_SIZE = 5

local function shorten(s)
    if #s > MAX_STRING then
        return string.sub(s, 1, MAX_STRING) .. "..."
    end
    return s
end
ns.shorten = shorten

function ns.print(msg)
    print("|cff66ccffWayledger|r: " .. tostring(msg))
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

-- Shortens a value so it can be stored as a probe sample (see data contract, schemaVersion 0).
function ns.summarize(value, depth)
    depth = depth or 0
    local t = type(value)
    if t == "string" then
        return shorten(value)
    elseif t == "number" or t == "boolean" or t == "nil" then
        return value
    elseif t ~= "table" then
        return "<" .. t .. ">"
    end
    if depth >= MAX_DEPTH then
        return "<table>"
    end
    local n = #value
    if n > MAX_ENTRIES then
        local head = {}
        for i = 1, HEAD_SIZE do
            head[i] = ns.summarize(value[i], depth + 1)
        end
        return { count = n, head = head }
    end
    local out, count = {}, 0
    for k, v in pairs(value) do
        -- Skip methods (e.g. mixins like Vector2D); they are noise in samples.
        if type(v) ~= "function" then
            count = count + 1
            if count > MAX_ENTRIES then
                out["..."] = "truncated"
                break
            end
            local key = k
            if type(k) ~= "string" and type(k) ~= "number" then
                key = tostring(k)
            end
            out[key] = ns.summarize(v, depth + 1)
        end
    end
    return out
end

local function pack(...)
    return { n = select("#", ...), ... }
end
ns.pack = pack

-- Calls a global API function defensively. Returns a probe result table (see data contract),
-- the raw first return value and all raw return values as a list with field n
-- (both nil on failure), so dependent probes can use them.
function ns.safeCall(path, ...)
    local fn = ns.resolve(path)
    if type(fn) ~= "function" then
        return { available = false, reason = "missing" }, nil
    end
    local results = pack(pcall(fn, ...))
    if not results[1] then
        return { available = false, reason = "error", error = shorten(tostring(results[2])) }, nil
    end
    local sample, anyValue = {}, false
    for i = 2, results.n do
        local v = results[i]
        if v == nil then
            sample[i - 1] = "<nil>"
        else
            anyValue = true
            sample[i - 1] = ns.summarize(v)
        end
    end
    local values = { n = results.n - 1 }
    for i = 2, results.n do
        values[i - 1] = results[i]
    end
    if not anyValue then
        return { available = true, returnedNil = true }, nil, values
    end
    return { available = true, sample = sample }, results[2], values
end

-- Checks only whether a global function or namespace exists, without calling it.
function ns.exists(path)
    local value = ns.resolve(path)
    local t = type(value)
    if t == "function" or t == "table" then
        return { available = true, sample = "<" .. t .. ">" }
    end
    return { available = false, reason = "missing" }
end

-- Character key: the player GUID ("Player-..."). Forever has no realms, see data contract.
-- Returns nil if the client doesn't know it yet.
function ns.characterKey()
    local _, guid = ns.safeCall("UnitGUID", "player")
    if type(guid) ~= "string" or string.sub(guid, 1, 7) ~= "Player-" then
        return nil
    end
    return guid
end

-- First and last name. UnitName("player") returns (firstName, lastName) in Forever.
-- Missing or empty values stay nil (unknown), never "".
function ns.characterNames()
    local fn = ns.resolve("UnitName")
    if type(fn) ~= "function" then
        return nil, nil
    end
    local ok, first, last = pcall(fn, "player")
    if not ok then
        return nil, nil
    end
    if type(first) ~= "string" or first == "" then
        first = nil
    end
    if type(last) ~= "string" or last == "" then
        last = nil
    end
    return first, last
end

local function initDB()
    if type(WayledgerDB) ~= "table" then
        WayledgerDB = {}
    end
    WayledgerDB.schemaVersion = ns.SCHEMA_VERSION
    WayledgerDB.addonVersion = ns.ADDON_VERSION
    local info = ns.safeCall("GetBuildInfo")
    if info.available and type(info.sample) == "table" then
        local s = info.sample
        WayledgerDB.client = { version = s[1], build = s[2], buildDate = s[3], tocVersion = s[4] }
    else
        WayledgerDB.client = { available = false, reason = info.reason or "missing" }
    end
    if type(WayledgerDB.probe) ~= "table" then
        WayledgerDB.probe = {}
    end
    -- Remove probe entries with the old "Realm-Name" key (addon 0.0.2).
    for key in pairs(WayledgerDB.probe) do
        if type(key) ~= "string" or string.sub(key, 1, 7) ~= "Player-" then
            WayledgerDB.probe[key] = nil
        end
    end
end

local function printStatus()
    ns.print(string.format("schemaVersion %s, addon %s", tostring(WayledgerDB.schemaVersion),
        tostring(WayledgerDB.addonVersion)))
    local key = ns.characterKey()
    local entry = key and WayledgerDB.probe[key]
    if entry and entry.capturedAt then
        ns.print(string.format("last probe for %s: %s", key, date("%Y-%m-%d %H:%M:%S", entry.capturedAt)))
    else
        ns.print("no probe for this character yet. Run /wl probe")
    end
end

local function printHelp()
    ns.print("commands: /wl probe (test which APIs work), /wl status")
end

SLASH_WAYLEDGER1 = "/wayledger"
SLASH_WAYLEDGER2 = "/wl"
SlashCmdList.WAYLEDGER = function(msg)
    local cmd = string.lower(string.match(msg or "", "^%s*(%S*)") or "")
    if cmd == "probe" then
        ns.runProbe()
    elseif cmd == "status" then
        printStatus()
    else
        printHelp()
    end
end

local frame = CreateFrame("Frame")
frame:RegisterEvent("ADDON_LOADED")
frame:SetScript("OnEvent", function(self, event, loadedName)
    if event == "ADDON_LOADED" and loadedName == addonName then
        initDB()
        self:UnregisterEvent("ADDON_LOADED")
    end
end)
