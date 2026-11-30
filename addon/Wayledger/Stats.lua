-- Wayledger stats: figures for the stats window, computed from the event log ring buffer.
-- Same rules as the syncer's stats.compute() (docs/data-output.md, "stats"), simplified: an interval counts for the
-- day it starts on (no split at midnight), and XP needed per level is only known for the levels in xpMax.
local _, ns = ...

local SESSION_GAP = 300 -- seconds; closer segments form one play session (stats.SESSION_GAP)
local COARSE = { [946] = true, [947] = true, [1414] = true, [1415] = true } -- stats.COARSE_MAP_IDS

local function hasXp(e)
    return type(e.level) == "number" and type(e.xp) == "number"
end

local function hasMoney(e)
    return type(e.moneyEarned) == "number" and type(e.moneySpent) == "number"
end

-- XP from a to b and whether it is exact; nil if the values contradict each other (stats.xp_between).
local function xpBetween(a, b, xpMax)
    if b.level == a.level then
        local gained = b.xp - a.xp
        if gained >= 0 then
            return gained, true
        end
        return nil
    end
    if b.level < a.level then
        return nil
    end
    local exact = true
    local gained = b.xp
    for level = a.level, b.level - 1 do
        local needed = xpMax[level]
        if type(needed) ~= "number" then
            exact = false
        elseif level == a.level then
            gained = gained + needed - a.xp
        else
            gained = gained + needed
        end
    end
    return math.max(gained, 0), exact
end

local function newBucket()
    -- earned/spent nil = not measured; moneySec = play time in intervals with money counters at both ends
    return { timeSec = 0, xp = 0, xpExact = true, quests = 0, deaths = 0, moneySec = 0 }
end

local function bucket(map, key)
    local b = map[key]
    if not b then
        b = newBucket()
        map[key] = b
    end
    return b
end

local function addXp(b, xp, exact)
    b.xp = b.xp + xp
    b.xpExact = b.xpExact and exact
end

-- Adds every category amount of `by` (moneyIn/moneyOut) into map.
local function addBy(map, by)
    if type(by) ~= "table" then
        return
    end
    for k, v in pairs(by) do
        if type(k) == "string" and type(v) == "number" then
            map[k] = (map[k] or 0) + v
        end
    end
end

local function addMoney(b, earned, spent, e)
    b.earned = (b.earned or 0) + earned
    b.spent = (b.spent or 0) + spent
    b.earnedBy = b.earnedBy or {}
    b.spentBy = b.spentBy or {}
    addBy(b.earnedBy, e.moneyIn)
    addBy(b.spentBy, e.moneyOut)
end

local function dayKey(t)
    return ns.get("date", "%Y-%m-%d", t) or "?"
end

local function perHour(xp, sec)
    if sec >= 60 then
        return math.floor(xp * 3600 / sec + 0.5)
    end
end

-- entries: eventLog.entries (oldest first); xpMax: { [level] = XP needed for that level };
-- ledgerNow: { balance, earned, spent } right now (GetMoney and moneyLedger), or nil.
-- Returns { totals, sessions, zones, levels, days, curve, names, balance }; see the stats window (UI.lua) for their
-- use. balance: { x = active seconds, y = copper } reconstructed backwards from ledgerNow; empty if not possible.
function ns.computeStats(entries, xpMax, ledgerNow)
    xpMax = xpMax or {}
    local totals = newBucket()
    totals.activeSec = 0
    local sessions, zones, levels, days, curve, names = {}, {}, {}, {}, {}, {}
    local moneyPts = {}

    -- Highest XP seen per level: the curve's denominator when xpMax does not know the level.
    local observed = {}
    for _, e in ipairs(entries) do
        if type(e) == "table" and hasXp(e) and e.xp > (observed[e.level] or -1) then
            observed[e.level] = e.xp
        end
    end

    local anchor, moneyAnchor, prev, mapID, seg
    local active = 0
    for _, e in ipairs(entries) do
        if type(e) == "table" and type(e.t) == "number" and type(e.type) == "string" then
            if seg == nil or e.type == "session_start" or (prev and prev.type == "session_end") then
                local last = sessions[#sessions]
                if last and e.t - last.stop <= SESSION_GAP then
                    seg = last
                else
                    seg = newBucket()
                    seg.start, seg.stop, seg.activeSec = e.t, e.t, 0
                    sessions[#sessions + 1] = seg
                end
                prev, mapID = nil, nil
            end

            if prev then
                local dt = math.max(e.t - prev.t, 0)
                totals.activeSec = totals.activeSec + dt
                seg.activeSec = seg.activeSec + dt
                active = active + dt
                local day = bucket(days, dayKey(prev.t))
                day.timeSec = day.timeSec + dt
                if mapID then
                    local zone = bucket(zones, mapID)
                    zone.timeSec = zone.timeSec + dt
                end
                if hasMoney(prev) and hasMoney(e) then
                    totals.moneySec = totals.moneySec + dt
                    seg.moneySec = seg.moneySec + dt
                end
            end

            if hasXp(e) then
                local gained, exact
                if anchor then
                    gained, exact = xpBetween(anchor, e, xpMax)
                end
                if gained then
                    addXp(totals, gained, exact)
                    addXp(seg, gained, exact)
                    addXp(bucket(days, dayKey(anchor.t)), gained, exact)
                    if mapID then
                        addXp(bucket(zones, mapID), gained, exact)
                    end
                end
                -- On a contradiction (XP went down) keep the old anchor; a fresh login is trusted.
                if gained or not anchor or e.type == "session_start" then
                    anchor = e
                end
                seg.startLevel = seg.startLevel or e.level
                seg.endLevel = e.level
            end

            if hasMoney(e) then
                if moneyAnchor then
                    local earned = e.moneyEarned - moneyAnchor.moneyEarned
                    local spent = e.moneySpent - moneyAnchor.moneySpent
                    -- Counters only grow; a drop means the ledger was reset.
                    if earned >= 0 and spent >= 0 then
                        addMoney(totals, earned, spent, e)
                        addMoney(seg, earned, spent, e)
                        addMoney(bucket(days, dayKey(moneyAnchor.t)), earned, spent, e)
                        if mapID then
                            addMoney(bucket(zones, mapID), earned, spent, e)
                        end
                    else
                        moneyPts = {}
                    end
                end
                moneyPts[#moneyPts + 1] = { x = active, earned = e.moneyEarned, spent = e.moneySpent }
                moneyAnchor = e
            end

            if type(e.mapID) == "number" then
                mapID = not COARSE[e.mapID] and e.mapID or nil
                if e.type == "zone" and type(e.zone) == "string" then
                    names[e.mapID] = names[e.mapID] or e.zone
                end
            end

            if e.type == "quest_turned_in" or e.type == "death" then
                local targets = { totals, seg, bucket(days, dayKey(e.t)) }
                if mapID then
                    targets[#targets + 1] = bucket(zones, mapID)
                end
                local field = "quests"
                if e.type == "death" then
                    field = "deaths"
                    if type(e.level) == "number" then
                        targets[#targets + 1] = bucket(levels, e.level)
                    end
                end
                for _, b in ipairs(targets) do
                    b[field] = b[field] + 1
                end
            end

            if hasXp(e) then
                local need = xpMax[e.level] or observed[e.level]
                local frac = (need and need > 0) and math.min(e.xp / need, 0.999) or 0
                curve[#curve + 1] = { x = active, y = e.level + frac }
            end

            seg.stop = e.t
            prev = e
        end
    end

    for _, s in ipairs(sessions) do
        s.xpPerHour = perHour(s.xp, s.activeSec)
        if s.earned ~= nil then
            s.netPerHour = perHour(s.earned - s.spent, s.moneySec)
        end
    end
    for _, z in pairs(zones) do
        z.xpPerHour = perHour(z.xp, z.timeSec)
    end
    totals.xpPerHour = perHour(totals.xp, totals.activeSec)
    if totals.earned ~= nil then
        totals.netPerHour = perHour(totals.earned - totals.spent, totals.moneySec)
    end

    -- Balance curve: walk back from the current balance with the counter differences.
    local balance = {}
    if type(ledgerNow) == "table" then
        for _, p in ipairs(moneyPts) do
            local y = ledgerNow.balance - (ledgerNow.earned - p.earned) + (ledgerNow.spent - p.spent)
            if p.earned > ledgerNow.earned or p.spent > ledgerNow.spent or y < 0 then
                balance = {}
                break
            end
            balance[#balance + 1] = { x = p.x, y = y }
        end
    end
    totals.sessions = #sessions
    return { totals = totals, sessions = sessions, zones = zones, levels = levels, days = days, curve = curve,
        names = names, balance = balance }
end
