-- Wayledger stats window: read-only charts over the event log ring buffer (figures from Stats.lua).
-- Built from plain frames, textures, font strings and lines; no XML templates.
local _, ns = ...

local W, H = 660, 440
local CW, CH = 620, 330 -- chart area
local FONT = "GameFontHighlightSmall"
local TABS = {
    { key = "level", label = "Level" },
    { key = "xph", label = "XP/h" },
    { key = "zones", label = "Zones" },
    { key = "days", label = "Days" },
    { key = "deaths", label = "Deaths" },
}

local frame, chart, footer
local tabButtons = {}
local currentTab = "level"
local stats -- result of ns.computeStats for the current render

-- Formatters (same output as the syncer's summary helpers)

local function duration(sec)
    local minutes = math.floor((sec or 0) / 60 + 0.5)
    if minutes >= 60 then
        return string.format("%dh %02dm", math.floor(minutes / 60), minutes % 60)
    end
    return string.format("%dm", minutes)
end

local function num(n)
    if type(n) ~= "number" then
        return "?"
    end
    local sign, digits = string.match(tostring(math.floor(n + 0.5)), "^(-?)(%d+)$")
    if not digits then
        return tostring(n)
    end
    digits = string.reverse((string.gsub(string.reverse(digits), "(%d%d%d)", "%1 ")))
    return sign .. (string.gsub(digits, "^ ", ""))
end

local function money(c)
    if type(c) ~= "number" then
        return "?"
    end
    return string.format("%dg %ds %dc", math.floor(c / 10000), math.floor(c / 100) % 100, c % 100)
end

local function xpText(xp, exact)
    return (exact and "" or "≥ ") .. num(xp)
end

local function zoneName(mapID)
    local info = ns.get("C_Map.GetMapInfo", mapID)
    if type(info) == "table" and ns.nonEmpty(info.name) then
        return info.name
    end
    return stats.names[mapID] or ("map " .. mapID)
end

-- Object pools: everything drawn on the chart is reused between renders.

local pools = {}

local function acquire(kind, create)
    local pool = pools[kind]
    if not pool then
        pool = { used = 0 }
        pools[kind] = pool
    end
    pool.used = pool.used + 1
    local obj = pool[pool.used]
    if not obj then
        obj = create()
        pool[pool.used] = obj
    end
    if kind ~= "line" then
        obj:ClearAllPoints()
    end
    obj:Show()
    return obj
end

local function release()
    for _, pool in pairs(pools) do
        for i = 1, #pool do
            pool[i]:Hide()
        end
        pool.used = 0
    end
end

-- Drawing primitives; coordinates are from the chart's bottom left corner.

local function text(s, x, y, width, justify)
    local fs = acquire("text", function()
        local f = chart:CreateFontString(nil, "OVERLAY", FONT)
        if f.SetWordWrap then
            f:SetWordWrap(false)
        end
        return f
    end)
    fs:SetPoint("BOTTOMLEFT", chart, "BOTTOMLEFT", x, y)
    fs:SetWidth(width or 0)
    fs:SetJustifyH(justify or "LEFT")
    fs:SetText(s)
    return fs
end

local function message(s)
    text(s, 0, CH / 2, CW, "CENTER")
end

local function rect(x, y, w, h, r, g, b, a)
    local tex = acquire("tex", function()
        return chart:CreateTexture(nil, "ARTWORK")
    end)
    tex:SetPoint("BOTTOMLEFT", chart, "BOTTOMLEFT", x, y)
    tex:SetSize(w, h)
    tex:SetColorTexture(r, g, b, a)
end

local function segment(x1, y1, x2, y2, thickness, r, g, b, a)
    local line = acquire("line", function()
        return chart:CreateLine(nil, "ARTWORK")
    end)
    line:SetStartPoint("BOTTOMLEFT", chart, x1, y1)
    line:SetEndPoint("BOTTOMLEFT", chart, x2, y2)
    line:SetThickness(thickness)
    line:SetColorTexture(r, g, b, a)
end

local function showTooltip(self)
    if not GameTooltip then
        return
    end
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:AddLine(self.tipTitle)
    for _, line in ipairs(self.tipLines or {}) do
        GameTooltip:AddLine(line, 1, 1, 1)
    end
    GameTooltip:Show()
end

local function hideTooltip()
    if GameTooltip then
        GameTooltip:Hide()
    end
end

local function hover(x, y, w, h, title, lines)
    local f = acquire("hover", function()
        local h2 = CreateFrame("Frame", nil, chart)
        h2:EnableMouse(true)
        h2:SetScript("OnEnter", showTooltip)
        h2:SetScript("OnLeave", hideTooltip)
        return h2
    end)
    f:SetPoint("BOTTOMLEFT", chart, "BOTTOMLEFT", x, y)
    f:SetSize(w, h)
    f.tipTitle, f.tipLines = title, lines
end

-- Charts

-- items: { label, value, title, lines, group }; `group` (e.g. the day) goes in a second label row under the
-- group's first bar, with a separator line where it changes.
local function vbars(items, heading)
    local n = #items
    if n == 0 then
        message("No data yet.")
        return
    end
    local base = 32
    local slot = CW / n
    local width = math.max(2, slot * 0.7)
    local maxH = CH - base - 18
    local maxV = 1
    for _, it in ipairs(items) do
        maxV = math.max(maxV, it.value)
    end
    local every = math.ceil(n / 10)
    for i, it in ipairs(items) do
        local x = (i - 1) * slot
        local h = it.value / maxV * maxH
        if h >= 1 then
            rect(x + (slot - width) / 2, base, width, h, 0.3, 0.6, 0.9, 1)
        end
        hover(x, base, slot, maxH, it.title, it.lines)
        if (i - 1) % every == 0 then
            text(it.label, x + slot / 2 - 30, 18, 60, "CENTER")
        end
        if it.group and (i == 1 or it.group ~= items[i - 1].group) then
            if i > 1 then
                segment(x, 0, x, CH - 16, 1, 1, 1, 1, 0.25)
            end
            text(it.group, x + 4, 2)
        end
    end
    text(heading .. " (max " .. num(maxV) .. ")", 0, CH - 12)
end

-- items: { label, value, right, title, lines }; rows start `top` pixels below the chart's top edge.
local function hbars(items, top, maxRows)
    local maxV = 0
    for i = 1, math.min(#items, maxRows) do
        maxV = math.max(maxV, items[i].value)
    end
    for i = 1, math.min(#items, maxRows) do
        local it = items[i]
        local y = CH - top - i * 22
        text(it.label, 0, y + 4, 150, "LEFT")
        local w = maxV > 0 and it.value / maxV * 300 or 0
        if w >= 1 then
            rect(155, y + 4, w, 14, 0.3, 0.6, 0.9, 1)
        end
        text(it.right, 465, y + 4, CW - 465, "LEFT")
        hover(0, y, CW, 22, it.title, it.lines)
    end
end

local function plot(points)
    local n = #points
    if n < 2 then
        message("Not enough data yet.")
        return
    end
    local pts = {}
    local step = math.ceil(n / 150)
    for i = 1, n, step do
        pts[#pts + 1] = points[i]
    end
    if pts[#pts] ~= points[n] then
        pts[#pts + 1] = points[n]
    end

    local xMax = math.max(points[n].x, 60)
    local yLow, yHigh = math.huge, -math.huge
    for _, p in ipairs(pts) do
        yLow, yHigh = math.min(yLow, p.y), math.max(yHigh, p.y)
    end
    local yMin, yMax = math.floor(yLow), math.floor(yHigh) + 1
    local x0, y0 = 35, 20
    local pw, ph = CW - x0, CH - y0 - 10
    local function px(x)
        return x0 + x / xMax * pw
    end
    local function py(y)
        return y0 + (y - yMin) / (yMax - yMin) * ph
    end

    local every = (yMax - yMin <= 20) and 1 or 5
    for level = yMin, yMax do
        if level % every == 0 then
            segment(x0, py(level), CW, py(level), 1, 1, 1, 1, 0.08)
            text(tostring(level), 0, py(level) - 6, 30, "RIGHT")
        end
    end
    for i = 2, #pts do
        segment(px(pts[i - 1].x), py(pts[i - 1].y), px(pts[i].x), py(pts[i].y), 2, 0.3, 0.8, 0.4, 1)
    end
    text("0h", x0, 2)
    text(string.format("%.1fh", xMax / 3600), CW - 60, 2, 60, "RIGHT")
end

-- Tabs

local function sortedKeys(map, less)
    local keys = {}
    for k in pairs(map) do
        keys[#keys + 1] = k
    end
    table.sort(keys, less)
    return keys
end

local DRAW = {}

DRAW.level = function()
    plot(stats.curve)
end

DRAW.xph = function()
    local items = {}
    local sessions = stats.sessions
    for i = math.max(1, #sessions - 19), #sessions do
        local s = sessions[i]
        items[#items + 1] = {
            label = ns.get("date", "%H:%M", s.start) or "?",
            group = ns.get("date", "%d.%m.", s.start) or "?",
            value = s.xpPerHour or 0,
            title = ns.get("date", "%Y-%m-%d %H:%M", s.start) or "?",
            lines = {
                "played: " .. duration(s.activeSec),
                "XP: " .. xpText(s.xp, s.xpExact),
                "XP/h: " .. num(s.xpPerHour),
                "quests: " .. s.quests,
                "deaths: " .. s.deaths,
                "gold earned: " .. money(s.earned),
            },
        }
    end
    vbars(items, "XP/h per session")
end

DRAW.zones = function()
    local items = {}
    local ids = sortedKeys(stats.zones, function(a, b)
        return stats.zones[a].timeSec > stats.zones[b].timeSec
    end)
    for i = 1, math.min(#ids, 14) do
        local z = stats.zones[ids[i]]
        local name = zoneName(ids[i])
        items[i] = {
            label = name,
            value = z.timeSec,
            right = duration(z.timeSec) .. " · " .. num(z.xpPerHour) .. " XP/h",
            title = name,
            lines = {
                "XP: " .. xpText(z.xp, z.xpExact),
                "quests: " .. z.quests,
                "deaths: " .. z.deaths,
                "gold earned: " .. money(z.earned),
            },
        }
    end
    if #items == 0 then
        message("No zone time logged yet.")
        return
    end
    hbars(items, 0, 14)
end

DRAW.days = function()
    local items = {}
    local keys = sortedKeys(stats.days, function(a, b)
        return a > b
    end)
    for i = 1, math.min(#keys, 14) do
        local d = stats.days[keys[i]]
        items[i] = {
            label = keys[i],
            value = d.timeSec,
            right = duration(d.timeSec) .. " · " .. d.quests .. " quests · +" .. money(d.earned),
            title = keys[i],
            lines = {
                "XP: " .. xpText(d.xp, d.xpExact),
                "gold earned: " .. money(d.earned),
                "gold spent: " .. money(d.spent),
                "deaths: " .. d.deaths,
            },
        }
    end
    if #items == 0 then
        message("No play time logged yet.")
        return
    end
    hbars(items, 0, 14)
end

DRAW.deaths = function()
    if stats.totals.deaths == 0 then
        message("No deaths logged.")
        return
    end
    local byZone = {}
    local ids = sortedKeys(stats.zones, function(a, b)
        return stats.zones[a].deaths > stats.zones[b].deaths
    end)
    for _, id in ipairs(ids) do
        local z = stats.zones[id]
        if z.deaths > 0 then
            local name = zoneName(id)
            byZone[#byZone + 1] = { label = name, value = z.deaths, right = z.deaths .. " deaths", title = name }
        end
    end
    local byLevel = {}
    for _, level in ipairs(sortedKeys(stats.levels)) do
        local lv = stats.levels[level]
        if lv.deaths > 0 then
            local label = "Level " .. level
            byLevel[#byLevel + 1] = { label = label, value = lv.deaths, right = lv.deaths .. " deaths", title = label }
        end
    end
    text("By zone", 0, CH - 14)
    hbars(byZone, 20, 6)
    text("By level", 0, CH - 20 - 6 * 22 - 24)
    hbars(byLevel, 20 + 6 * 22 + 30, 6)
end

local function render()
    release()
    for key, button in pairs(tabButtons) do
        if key == currentTab then
            button.bg:SetColorTexture(0.3, 0.45, 0.7, 1)
        else
            button.bg:SetColorTexture(0.2, 0.2, 0.25, 1)
        end
    end
    local char = ns.character()
    local entries = char and type(char.eventLog) == "table" and char.eventLog.entries
    if type(entries) ~= "table" or #entries == 0 then
        footer:SetText("")
        message("No events logged yet.")
        return
    end
    local xpMax = {}
    local level, xpMaxValue = ns.get("UnitLevel", "player"), ns.get("UnitXPMax", "player")
    if type(level) == "number" and type(xpMaxValue) == "number" and level > 0 and xpMaxValue > 0 then
        xpMax[level] = xpMaxValue
    end
    stats = ns.computeStats(entries, xpMax)
    local since = type(entries[1]) == "table" and ns.get("date", "%Y-%m-%d", entries[1].t) or "?"
    footer:SetText(string.format(
        "Event log: %d entries since %s (addon buffer). Full history: wayledger dashboard", #entries, since))
    DRAW[currentTab]()
end

local function build()
    local f = CreateFrame("Frame", "WayledgerStatsFrame", UIParent)
    f:SetSize(W, H)
    f:SetPoint("CENTER")
    f:SetFrameStrata("DIALOG")
    f:SetMovable(true)
    f:EnableMouse(true)
    f:SetClampedToScreen(true)
    f:RegisterForDrag("LeftButton")
    f:SetScript("OnDragStart", f.StartMoving)
    f:SetScript("OnDragStop", f.StopMovingOrSizing)

    local bg = f:CreateTexture(nil, "BACKGROUND")
    bg:SetAllPoints()
    bg:SetColorTexture(0.05, 0.05, 0.07, 0.92)
    local bar = f:CreateTexture(nil, "BORDER")
    bar:SetPoint("TOPLEFT")
    bar:SetPoint("TOPRIGHT")
    bar:SetHeight(24)
    bar:SetColorTexture(0.15, 0.15, 0.2, 1)

    local first, last = ns.get("UnitName", "player")
    local title = f:CreateFontString(nil, "OVERLAY", "GameFontNormal")
    title:SetPoint("TOPLEFT", 10, -6)
    title:SetText("Wayledger: " .. (ns.nonEmpty(first) or "?") .. (ns.nonEmpty(last) and (" " .. last) or ""))

    local close = CreateFrame("Button", nil, f)
    close:SetSize(20, 20)
    close:SetPoint("TOPRIGHT", -4, -2)
    local x = close:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
    x:SetPoint("CENTER")
    x:SetText("x")
    close:SetScript("OnClick", function()
        f:Hide()
    end)

    for i, tab in ipairs(TABS) do
        local b = CreateFrame("Button", nil, f)
        b:SetSize(100, 20)
        b:SetPoint("TOPLEFT", 10 + (i - 1) * 106, -30)
        b.bg = b:CreateTexture(nil, "BACKGROUND")
        b.bg:SetAllPoints()
        local label = b:CreateFontString(nil, "OVERLAY", FONT)
        label:SetPoint("CENTER")
        label:SetText(tab.label)
        b:SetScript("OnClick", function()
            currentTab = tab.key
            render()
        end)
        tabButtons[tab.key] = b
    end

    chart = CreateFrame("Frame", nil, f)
    chart:SetPoint("TOPLEFT", 20, -60)
    chart:SetSize(CW, CH)

    footer = f:CreateFontString(nil, "OVERLAY", FONT)
    footer:SetPoint("BOTTOMLEFT", 10, 8)

    f:SetScript("OnShow", render)
    f:Hide()
    if type(UISpecialFrames) == "table" then
        table.insert(UISpecialFrames, "WayledgerStatsFrame")
    end
    frame = f
end

function ns.toggleWindow()
    if frame and frame:IsShown() then
        frame:Hide()
        return
    end
    if ns.inCombat() then
        ns.print("not during combat. Try again afterwards.")
        return
    end
    if not frame then
        local ok, err = pcall(build)
        if not ok then
            ns.print("stats window not available: " .. ns.shorten(err))
            return
        end
    end
    local ok, err = pcall(frame.Show, frame)
    if not ok then
        ns.print("stats window not available: " .. ns.shorten(err))
    end
end
