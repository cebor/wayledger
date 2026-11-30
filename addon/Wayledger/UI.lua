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
    { key = "gold", label = "Gold" },
    { key = "sources", label = "Sources" },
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

local function signed(c)
    return (c < 0 and "-" or "+") .. money(math.abs(c))
end

-- Compact axis label: "12g 50s", "0".
local function coins(c)
    local parts = {}
    local g, s, cp = math.floor(c / 10000), math.floor(c / 100) % 100, c % 100
    if g > 0 then
        parts[#parts + 1] = string.format("%dg", g)
    end
    if s > 0 then
        parts[#parts + 1] = string.format("%ds", s)
    end
    if cp > 0 then
        parts[#parts + 1] = string.format("%dc", cp)
    end
    return #parts > 0 and table.concat(parts, " ") or "0"
end

local CATEGORY_LABELS = {
    quest = "Quests",
    loot = "Loot",
    vendor = "Vendor",
    repair = "Repairs",
    training = "Training",
    flight = "Flights",
    mail = "Mail",
    auction = "Auction house",
    trade = "Trade",
    other = "Other",
}

local function categoryLabel(key)
    return CATEGORY_LABELS[key] or key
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
-- layout: { x, labelW, barW, rightW } of one column; the default spans the whole chart.
local HBAR_LAYOUT = { x = 0, labelW = 150, barW = 300, rightW = 155 }

local function hbars(items, top, maxRows, layout)
    layout = layout or HBAR_LAYOUT
    local barX = layout.x + layout.labelW + 5
    local rightX = barX + layout.barW + 10
    local maxV = 0
    for i = 1, math.min(#items, maxRows) do
        maxV = math.max(maxV, items[i].value)
    end
    for i = 1, math.min(#items, maxRows) do
        local it = items[i]
        local y = CH - top - i * 22
        text(it.label, layout.x, y + 4, layout.labelW, "LEFT")
        local w = maxV > 0 and it.value / maxV * layout.barW or 0
        if w >= 1 then
            rect(barX, y + 4, w, 14, 0.3, 0.6, 0.9, 1)
        end
        text(it.right, rightX, y + 4, layout.rightW, "LEFT")
        hover(layout.x, y, layout.labelW + 15 + layout.barW + layout.rightW, 22, it.title, it.lines)
    end
end

-- items: { label, value (signed), title, lines }; bars grow up (green) or down (red) from a zero line.
-- box: { y, h }, the vertical band of the chart to draw in.
local function nbars(items, box, heading)
    local n = #items
    if n == 0 then
        text("No gold measured per session yet.", 0, box.y + box.h / 2, CW, "CENTER")
        return
    end
    local top, bottom = box.y + box.h - 16, box.y + 16
    local maxPos, maxNeg = 0, 0
    for _, it in ipairs(items) do
        maxPos = math.max(maxPos, it.value)
        maxNeg = math.max(maxNeg, -it.value)
    end
    local range = math.max(maxPos + maxNeg, 1)
    local zero = bottom + maxNeg / range * (top - bottom)
    segment(0, zero, CW, zero, 1, 1, 1, 1, 0.25)
    local slot = CW / n
    local width = math.max(2, slot * 0.7)
    local every = math.ceil(n / 10)
    for i, it in ipairs(items) do
        local x = (i - 1) * slot
        local h = math.abs(it.value) / range * (top - bottom)
        if h >= 1 then
            if it.value > 0 then
                rect(x + (slot - width) / 2, zero, width, h, 0.3, 0.8, 0.4, 1)
            else
                rect(x + (slot - width) / 2, zero - h, width, h, 0.85, 0.3, 0.3, 1)
            end
        end
        hover(x, bottom, slot, top - bottom, it.title, it.lines)
        if (i - 1) % every == 0 then
            text(it.label, x + slot / 2 - 30, box.y + 2, 60, "CENTER")
        end
    end
    text(heading .. " (best " .. signed(maxPos) .. ", worst " .. signed(-maxNeg) .. ")", 0, top + 2)
end

-- Level axis: whole levels, every 5th when the range is wide.
local function levelAxis(low, high)
    local yMin, yMax = math.floor(low), math.floor(high) + 1
    return yMin, yMax, (yMax - yMin <= 20) and 1 or 5, tostring
end

-- Gold axis: at most 5 steps of 1, 2 or 5 times a power of ten (copper).
local function goldAxis(low, high)
    local span = math.max(high - low, 1)
    local step
    local k = 1
    while not step do
        for _, m in ipairs({ 1, 2, 5 }) do
            if span / (m * k) <= 5 then
                step = m * k
                break
            end
        end
        k = k * 10
    end
    local yMin, yMax = math.floor(low / step) * step, math.ceil(high / step) * step
    if yMax == yMin then
        yMax = yMax + step
    end
    return yMin, yMax, step, coins
end

-- points: { x = active seconds, y }; box: { y, h }, the vertical band of the chart to draw in;
-- axis(low, high) returns yMin, yMax, step, label function.
local function plot(points, box, axis, r, g, b)
    local n = #points
    if n < 2 then
        text("Not enough data yet.", 0, box.y + box.h / 2, CW, "CENTER")
        return
    end
    local pts = {}
    local stride = math.ceil(n / 150)
    for i = 1, n, stride do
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
    local yMin, yMax, step, label = axis(yLow, yHigh)
    local x0, y0 = 50, box.y + 20
    local pw, ph = CW - x0, box.h - 30
    local function px(x)
        return x0 + x / xMax * pw
    end
    local function py(y)
        return y0 + (y - yMin) / (yMax - yMin) * ph
    end

    for v = math.ceil(yMin / step) * step, yMax, step do
        segment(x0, py(v), CW, py(v), 1, 1, 1, 1, 0.08)
        text(label(v), 0, py(v) - 6, 46, "RIGHT")
    end
    for i = 2, #pts do
        segment(px(pts[i - 1].x), py(pts[i - 1].y), px(pts[i].x), py(pts[i].y), 2, r, g, b, 1)
    end
    text("0h", x0, box.y + 2)
    text(string.format("%.1fh", xMax / 3600), CW - 60, box.y + 2, 60, "RIGHT")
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
    plot(stats.curve, { y = 0, h = CH }, levelAxis, 0.3, 0.8, 0.4)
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

local function noGold()
    if stats.totals.earned == nil then
        message("No gold measured yet (needs addon 0.3.0 or later).")
        return true
    end
    return false
end

-- Appends "  <prefix> <Label>: <money>" per category, largest first.
local function categoryLines(lines, by, prefix)
    if type(by) ~= "table" then
        return
    end
    local keys = sortedKeys(by, function(a, b)
        return by[a] > by[b]
    end)
    for _, k in ipairs(keys) do
        if by[k] > 0 then
            lines[#lines + 1] = "  " .. prefix .. " " .. categoryLabel(k) .. ": " .. money(by[k])
        end
    end
end

DRAW.gold = function()
    if noGold() then
        return
    end
    local t = stats.totals
    local head = "Balance " .. money(stats.balanceNow) .. " · earned " .. money(t.earned) .. " · spent "
        .. money(t.spent) .. " · net " .. signed(t.earned - t.spent)
    if t.netPerHour then
        head = head .. " · " .. signed(t.netPerHour) .. "/h"
    end
    text(head, 0, CH - 12)

    local box = { y = 150, h = 160 }
    if #stats.balance < 2 then
        text("Balance history not available.", 0, box.y + box.h / 2, CW, "CENTER")
    else
        plot(stats.balance, box, goldAxis, 0.95, 0.8, 0.2)
    end

    local measured = {}
    for _, s in ipairs(stats.sessions) do
        if s.earned ~= nil then
            measured[#measured + 1] = s
        end
    end
    local items = {}
    for i = math.max(1, #measured - 19), #measured do
        local s = measured[i]
        local net = s.earned - s.spent
        local lines = {
            "played: " .. duration(s.activeSec),
            "earned: " .. money(s.earned),
            "spent: " .. money(s.spent),
            "net: " .. signed(net),
        }
        if s.netPerHour then
            lines[#lines + 1] = "net per hour: " .. signed(s.netPerHour) .. "/h"
        end
        categoryLines(lines, s.earnedBy, "from")
        categoryLines(lines, s.spentBy, "on")
        items[#items + 1] = {
            label = ns.get("date", "%d.%m.", s.start) or "?",
            value = net,
            title = ns.get("date", "%Y-%m-%d %H:%M", s.start) or "?",
            lines = lines,
        }
    end
    nbars(items, { y = 0, h = 140 }, "Net gold per session")
end

-- One column of the Sources tab; returns true if it shows a "Not categorized" row.
local function sourceColumn(x, heading, total, by, what)
    text(heading .. " " .. money(total), x, CH - 14)
    if total <= 0 then
        text("Nothing logged.", x, CH - 36)
        return false
    end
    local function row(label, v)
        local pct = math.floor(v * 100 / total + 0.5)
        return { label = label, value = v, right = money(v) .. " " .. pct .. "%", title = label,
            lines = { money(v), pct .. "% of " .. what } }
    end
    local items, sum = {}, 0
    local keys = sortedKeys(by or {}, function(a, b)
        return by[a] > by[b]
    end)
    for _, k in ipairs(keys) do
        if by[k] > 0 then
            sum = sum + by[k]
            items[#items + 1] = row(categoryLabel(k), by[k])
        end
    end
    local rest = total - sum
    if rest > 0 then
        items[#items + 1] = row("Not categorized", rest)
    end
    hbars(items, 20, 11, { x = x, labelW = 85, barW = 100, rightW = 100 })
    return rest > 0
end

DRAW.sources = function()
    if noGold() then
        return
    end
    local t = stats.totals
    local restIn = sourceColumn(0, "Income", t.earned, t.earnedBy, "income")
    local restOut = sourceColumn(320, "Spending", t.spent, t.spentBy, "spending")
    if restIn or restOut then
        text("Not categorized: logged before addon 0.6.0.", 0, 4)
    end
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
    local ledgerNow
    local l, balanceNow = char.moneyLedger, ns.get("GetMoney")
    if type(l) == "table" and type(l.earned) == "number" and type(l.spent) == "number"
        and type(balanceNow) == "number" then
        ledgerNow = { balance = balanceNow, earned = l.earned, spent = l.spent }
    end
    stats = ns.computeStats(entries, xpMax, ledgerNow)
    stats.balanceNow = ledgerNow and ledgerNow.balance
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
        b:SetSize(84, 20)
        b:SetPoint("TOPLEFT", 10 + (i - 1) * 90, -30)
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
