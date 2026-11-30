-- Wayledger route tracker: shows the agent's zone route (Route.lua, docs/route.md) and checks steps off
-- from live state.
-- Nothing is persisted except the frame position and the hidden flag (WayledgerSettings.route).
local _, ns = ...

local MAX_MAP_HOPS = 10
local ROW_HEIGHT = 15
local MAX_ROWS = 7
local WIDTH = 260

-- Route logic

-- Returns true, or false plus a reason ("step i" or "route").
local function validRoute(r)
    if type(r) ~= "table" or type(r.character) ~= "string" or type(r.steps) ~= "table" or #r.steps < 1 then
        return false, "route"
    end
    for i, s in ipairs(r.steps) do
        if type(s) ~= "table" or type(s.zone) ~= "string" then
            return false, "step " .. i
        end
        if s.untilLevel ~= nil and type(s.untilLevel) ~= "number" then
            return false, "step " .. i
        end
        if s.untilQuests ~= nil then
            if type(s.untilQuests) ~= "table" or #s.untilQuests < 1 then
                return false, "step " .. i
            end
            for _, id in ipairs(s.untilQuests) do
                if type(id) ~= "number" then
                    return false, "step " .. i
                end
            end
        end
        if s.untilLevel == nil and s.untilQuests == nil then
            return false, "step " .. i
        end
    end
    return true
end

-- Pure: no game API calls. isQuestDone(id) returns true, false or nil (unknown).
function ns.routeState(route, level, xp, xpMax, isQuestDone)
    local p = level
    if type(xpMax) == "number" and xpMax > 0 and type(xp) == "number" then
        p = level + xp / xpMax
    end
    local steps = {}
    local index
    for i, s in ipairs(route.steps) do
        local levelOk = not s.untilLevel or p >= s.untilLevel
        local questsOk, questsDone, questsTotal = true, nil, nil
        if s.untilQuests then
            local count, unknown = 0, false
            for _, id in ipairs(s.untilQuests) do
                local v = isQuestDone(id)
                if v == true then
                    count = count + 1
                elseif v == nil then
                    unknown = true
                end
            end
            questsTotal = #s.untilQuests
            questsOk = count == questsTotal
            if not (unknown and not questsOk) then
                questsDone = count
            end
        end
        local done = levelOk and questsOk
        steps[i] = { done = done, questsDone = questsDone, questsTotal = questsTotal }
        if not done and not index then
            index = i
        end
    end
    return { progress = p, index = index or #route.steps + 1, steps = steps }
end

local function playerName()
    local first, last = ns.get("UnitName", "player")
    if ns.nonEmpty(last) then
        return first .. " " .. last
    end
    return first
end

-- Lower-cased names of the current zone, the current map and its parent maps. Empty set = unknown.
-- Uses the raw map (not ns.currentMap): parent maps let a cave or sub-map count as its zone.
local function zoneNames()
    local names = {}
    local function add(name)
        if type(name) == "string" and name ~= "" then
            names[string.lower(name)] = true
        end
    end
    add(ns.get("GetZoneText"))
    add(ns.get("GetRealZoneText"))
    local id = ns.get("C_Map.GetBestMapForUnit", "player")
    local hops = 0
    while type(id) == "number" and hops <= MAX_MAP_HOPS do
        local info = ns.get("C_Map.GetMapInfo", id)
        if type(info) ~= "table" then
            break
        end
        add(info.name)
        id = info.parentMapID
        hops = hops + 1
    end
    return names
end

-- Only ASCII in tracker text: the default font may lack symbols.
local function target(s)
    local parts = {}
    if s.untilLevel then
        parts[#parts + 1] = "until level " .. string.format("%g", s.untilLevel)
    end
    if s.untilQuests then
        parts[#parts + 1] = #s.untilQuests .. " quests"
    end
    return table.concat(parts, " + ")
end

local function stepLine(s)
    return s.zone .. " - " .. target(s)
end

-- Frame

local frame
local rows = {}
local lastIndex
local refreshToken = 0
local warnedInvalid, warnedFrame = false, false

local function settings()
    return WayledgerSettings.route
end

local function hide()
    if frame then
        frame:Hide()
    end
end

local function onEnter(self)
    if not GameTooltip then
        return
    end
    GameTooltip:SetOwner(self, "ANCHOR_LEFT")
    GameTooltip:AddLine("Wayledger route")
    GameTooltip:AddLine("Drag: move", 1, 1, 1)
    GameTooltip:AddLine("Right-click: hide", 1, 1, 1)
    GameTooltip:Show()
end

local function build()
    local f = CreateFrame("Frame", "WayledgerRouteFrame", UIParent)
    f:SetWidth(WIDTH)
    f:SetHeight(ROW_HEIGHT + 12)
    f:SetFrameStrata("MEDIUM")
    f:SetClampedToScreen(true)
    f:EnableMouse(true)
    f:SetMovable(true)

    local bg = f:CreateTexture(nil, "BACKGROUND")
    bg:SetAllPoints()
    bg:SetColorTexture(0.05, 0.05, 0.07, 0.75)

    local s = settings()
    if type(s.left) == "number" and type(s.top) == "number" then
        f:SetPoint("TOPLEFT", UIParent, "BOTTOMLEFT", s.left, s.top)
    else
        f:SetPoint("TOPRIGHT", UIParent, "TOPRIGHT", -40, -260)
    end

    f:RegisterForDrag("LeftButton")
    f:SetScript("OnDragStart", function(self)
        self:StartMoving()
    end)
    f:SetScript("OnDragStop", function(self)
        self:StopMovingOrSizing()
        settings().left, settings().top = self:GetLeft(), self:GetTop()
    end)
    f:SetScript("OnMouseUp", function(_, b)
        if b == "RightButton" then
            ns.toggleRouteTracker()
        end
    end)
    f:SetScript("OnEnter", onEnter)
    f:SetScript("OnLeave", function()
        if GameTooltip then
            GameTooltip:Hide()
        end
    end)
    frame = f
end

local function row(i)
    if not rows[i] then
        local fs = frame:CreateFontString(nil, "OVERLAY", i == 1 and "GameFontNormal" or "GameFontHighlightSmall")
        fs:SetPoint("TOPLEFT", frame, "TOPLEFT", 8, -6 - (i - 1) * ROW_HEIGHT)
        fs:SetWidth(WIDTH - 16)
        fs:SetJustifyH("LEFT")
        fs:SetWordWrap(false)
        rows[i] = fs
    end
    return rows[i]
end

local function render(r, state)
    local steps, n, index = r.steps, #r.steps, state.index
    local lines = {} -- { text, red, green, blue } (nil color = font default)
    local function add(text, red, green, blue)
        lines[#lines + 1] = { text, red, green, blue }
    end

    local title = r.title or "Wayledger"
    if index > n then
        add("Route: " .. title .. "  done")
    else
        add("Route: " .. title .. "  " .. index .. "/" .. n)
    end
    if index > 1 then
        add("Done: " .. stepLine(steps[index - 1]), 0.6, 0.6, 0.6)
    end
    if index > n then
        add("All " .. n .. " steps done. Ask your agent for the next route.", 1, 1, 1)
    else
        local s, st = steps[index], state.steps[index]
        add("Now: " .. stepLine(s), 1, 1, 1)
        if s.note then
            add("  " .. s.note, 0.8, 0.8, 0.8)
        end
        local progress = {}
        if s.untilLevel then
            progress[#progress + 1] = "Level " .. string.format("%.2f", state.progress) .. " / "
                .. string.format("%g", s.untilLevel)
        end
        if s.untilQuests then
            progress[#progress + 1] = "Quests " .. (st.questsDone or "?") .. "/" .. st.questsTotal
        end
        add("  " .. table.concat(progress, ", "), 0.8, 0.8, 0.8)
        local here = zoneNames()
        if next(here) then
            if here[string.lower(s.zone)] then
                add("  You are here.", 0.4, 0.9, 0.4)
            else
                add("  You are in " .. (ns.nonEmpty((ns.get("GetZoneText"))) or "?") .. ".", 1, 0.6, 0.2)
            end
        end
        if steps[index + 1] then
            add("Next: " .. stepLine(steps[index + 1]), 0.6, 0.6, 0.6)
        end
    end

    for i = 1, MAX_ROWS do
        local line = lines[i]
        if line then
            local fs = row(i)
            fs:SetText(line[1])
            if line[2] then
                fs:SetTextColor(line[2], line[3], line[4])
            end
            fs:Show()
        elseif rows[i] then
            rows[i]:Hide()
        end
    end
    frame:SetHeight(math.min(#lines, MAX_ROWS) * ROW_HEIGHT + 12)
end

local function questDone(id)
    local v = ns.get("C_QuestLog.IsQuestFlaggedCompleted", id)
    if type(v) == "boolean" then
        return v
    end
end

local function refresh()
    local r = WayledgerRoute
    if type(r) ~= "table" or r.character ~= playerName() then
        hide()
        lastIndex = nil
        return
    end
    local ok, reason = validRoute(r)
    if not ok then
        if not warnedInvalid then
            warnedInvalid = true
            ns.print("route file is invalid (" .. reason .. "). Run wayledger deploy again.")
        end
        hide()
        return
    end
    local level = ns.get("UnitLevel", "player")
    if type(level) ~= "number" then
        return
    end
    local state = ns.routeState(r, level, ns.get("UnitXP", "player"), ns.get("UnitXPMax", "player"), questDone)

    if lastIndex and state.index > lastIndex then
        local done = r.steps[lastIndex]
        local nextStep = r.steps[state.index]
        if nextStep then
            ns.print("route: step " .. lastIndex .. " done (" .. done.zone .. "). Next: " .. stepLine(nextStep))
        else
            ns.print("route: step " .. lastIndex .. " done. Route complete.")
        end
    end
    lastIndex = state.index

    if type(WayledgerSettings) ~= "table" or type(settings()) ~= "table" or settings().hidden then
        hide()
        return
    end
    if not frame then
        local built, err = pcall(build)
        if not built then
            frame = nil
            if not warnedFrame then
                warnedFrame = true
                ns.print("route tracker not available: " .. ns.shorten(err))
            end
            return
        end
    end
    local rendered, err = pcall(render, r, state)
    if not rendered then
        if not warnedFrame then
            warnedFrame = true
            ns.print("route tracker not available: " .. ns.shorten(err))
        end
        hide()
        return
    end
    frame:Show()
end

-- Debounced: IsQuestFlaggedCompleted can lag QUEST_TURNED_IN. Cheap, touches no secure frames, runs in combat too.
function ns.requestRouteRefresh()
    refreshToken = refreshToken + 1
    local token = refreshToken
    ns.after(1, function()
        if token == refreshToken then
            refresh()
        end
    end)
end

function ns.toggleRouteTracker()
    local r = WayledgerRoute
    if type(r) ~= "table" or r.character ~= playerName() then
        ns.print("no route for this character. Write route.toml and run wayledger deploy.")
        return
    end
    local s = settings()
    s.hidden = not s.hidden
    if s.hidden then
        ns.print("route tracker hidden. /wl route shows it again.")
    else
        ns.print("route tracker shown.")
    end
    refresh()
end
