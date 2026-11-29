-- Wayledger collectors: one function per snapshot section (data contract, schemaVersion 1).
-- A collector returns the section table. It raises via ns.need/ns.require if the section can't be collected;
-- ns.collect turns that into { available = false, reason, error }.
local _, ns = ...

local get, need, nonEmpty = ns.get, ns.need, ns.nonEmpty

local function round4(v)
    if type(v) ~= "number" then
        return nil
    end
    return math.floor(v * 10000 + 0.5) / 10000
end

local function triple(a, b, c)
    if a == nil then
        return nil
    end
    return { name = a, file = b, id = c }
end

local collectors = {}

function collectors.identity()
    local guid = need("UnitGUID", "player")
    local first, last = get("UnitName", "player")
    return {
        guid = guid,
        firstName = nonEmpty(first),
        lastName = nonEmpty(last),
        race = triple(get("UnitRace", "player")),
        class = triple(get("UnitClass", "player")),
        sex = get("UnitSex", "player"),
        faction = nonEmpty((get("UnitFactionGroup", "player"))),
    }
end

function collectors.gameMode()
    return {
        experiencePreset = get("C_GameRules.GetForeverExperiencePreset"),
        gameMode = get("C_GameRules.GetActiveGameMode"),
        hardcore = get("C_GameRules.IsHardcoreActive"),
        selfFound = get("C_GameRules.IsSelfFoundAllowed"),
        warMode = get("C_PvP.IsWarModeActive"),
        pvpFlagged = get("UnitIsPVP", "player"),
    }
end

function collectors.progress()
    local s = {
        level = need("UnitLevel", "player"),
        xp = get("UnitXP", "player"),
        xpMax = get("UnitXPMax", "player"),
        restState = (get("GetRestState")),
        xpDisabled = get("IsXPUserDisabled"),
        money = get("GetMoney"),
    }
    local ok, rested = ns.call("GetXPExhaustion")
    if ok then
        s.restedXp = rested or 0 -- nil means "no rested XP" (data contract)
    end
    return s
end

function collectors.location()
    local s = {
        zone = nonEmpty((get("GetZoneText"))),
        subZone = nonEmpty((get("GetSubZoneText"))),
    }
    local mapID, info = ns.currentMap()
    if mapID then
        s.mapID = mapID
        s.mapName = nonEmpty(info.name)
        s.mapType = info.mapType
        s.parentMapID = info.parentMapID
        local pos = get("C_Map.GetPlayerMapPosition", mapID, "player")
        if type(pos) == "table" then
            s.x, s.y = round4(pos.x), round4(pos.y)
        end
    end
    return s
end

local function copyObjectives(list)
    if type(list) ~= "table" then
        return nil
    end
    local out = {}
    for i, o in ipairs(list) do
        if type(o) == "table" then
            out[i] = {
                text = nonEmpty(o.text),
                type = o.type,
                finished = o.finished,
                numFulfilled = o.numFulfilled,
                numRequired = o.numRequired,
            }
        end
    end
    return out
end

function collectors.questLog()
    local numEntries, numQuests = need("C_QuestLog.GetNumQuestLogEntries")
    ns.require("C_QuestLog.GetInfo")
    local quests, header = {}, nil
    for i = 1, numEntries or 0 do
        local info = get("C_QuestLog.GetInfo", i)
        if type(info) == "table" then
            if info.isHeader then
                header = nonEmpty(info.title)
            elseif type(info.questID) == "number" and info.questID > 0 then
                local id = info.questID
                quests[#quests + 1] = {
                    questID = id,
                    title = nonEmpty(info.title) or nonEmpty((get("C_QuestLog.GetTitleForQuestID", id))),
                    header = header,
                    level = info.level,
                    difficultyLevel = info.difficultyLevel,
                    questClassification = info.questClassification,
                    isComplete = get("C_QuestLog.IsComplete", id),
                    isFailed = get("C_QuestLog.IsFailed", id),
                    isTask = info.isTask,
                    frequency = info.frequency,
                    objectives = copyObjectives(get("C_QuestLog.GetQuestObjectives", id)),
                }
            end
        end
    end
    return { numEntries = numEntries, numQuests = numQuests, quests = quests }
end

local FIRST_SLOT, LAST_SLOT = 1, 19

local function equippedItemLevel(slot)
    return ns.try(function()
        return C_Item.GetCurrentItemLevel(ItemLocation:CreateFromEquipmentSlot(slot))
    end)
end

function collectors.equipment()
    ns.require("GetInventoryItemID")
    local items = {}
    for slot = FIRST_SLOT, LAST_SLOT do
        local itemID = get("GetInventoryItemID", "player", slot)
        if itemID then
            items[#items + 1] = {
                slot = slot,
                itemID = itemID,
                link = get("GetInventoryItemLink", "player", slot),
                quality = get("GetInventoryItemQuality", "player", slot),
                itemLevel = equippedItemLevel(slot),
            }
        end
    end
    return { items = items }
end

local FIRST_BAG, LAST_BAG = 0, 4

function collectors.bags()
    ns.require("C_Container.GetContainerNumSlots")
    local bags = {}
    for bag = FIRST_BAG, LAST_BAG do
        local numSlots = get("C_Container.GetContainerNumSlots", bag)
        if type(numSlots) == "number" and numSlots > 0 then
            local items = {}
            for slot = 1, numSlots do
                local info = get("C_Container.GetContainerItemInfo", bag, slot)
                if type(info) == "table" and info.itemID then
                    local item = {
                        slot = slot,
                        itemID = info.itemID,
                        count = info.stackCount,
                        link = info.hyperlink,
                        quality = info.quality,
                    }
                    local quest = get("C_Container.GetContainerItemQuestInfo", bag, slot)
                    if type(quest) == "table" then
                        item.isQuestItem = quest.isQuestItem or (quest.questID ~= nil)
                        item.questID = quest.questID
                    end
                    items[#items + 1] = item
                end
            end
            bags[#bags + 1] = { bag = bag, numSlots = numSlots, items = items }
        end
    end
    return { bags = bags }
end

local function talentNode(configID, nodeID)
    local info = get("C_Traits.GetNodeInfo", configID, nodeID)
    if type(info) ~= "table" then
        return nil
    end
    local rank = info.currentRank or info.ranksPurchased
    if type(rank) ~= "number" or rank <= 0 then
        return nil
    end
    local node = { nodeID = nodeID, rank = rank, maxRank = info.maxRanks or info.totalMaxRanks }
    local entry = info.activeEntry
    if type(entry) == "table" and entry.entryID then
        node.entryID = entry.entryID
        local entryInfo = get("C_Traits.GetEntryInfo", configID, entry.entryID)
        if type(entryInfo) == "table" and entryInfo.definitionID then
            node.definitionID = entryInfo.definitionID
            local def = get("C_Traits.GetDefinitionInfo", entryInfo.definitionID)
            if type(def) == "table" and def.spellID then
                node.spellID = def.spellID
                local spell = get("C_Spell.GetSpellInfo", def.spellID)
                node.name = nonEmpty(def.overrideName) or (type(spell) == "table" and nonEmpty(spell.name)) or nil
            end
        end
    end
    return node
end

function collectors.talents()
    local s = {}
    local specIndex = get("C_SpecializationInfo.GetSpecialization")
    if type(specIndex) == "number" then
        local id, name, _, _, role = get("C_SpecializationInfo.GetSpecializationInfo", specIndex)
        s.spec = { index = specIndex, id = id, name = nonEmpty(name), role = nonEmpty(role) }
    end
    local configID = need("C_ClassTalents.GetActiveConfigID")
    if type(configID) ~= "number" then
        error({ reason = "error", error = "C_ClassTalents.GetActiveConfigID: no active config" }, 0)
    end
    s.configID = configID
    local config = get("C_Traits.GetConfigInfo", configID)
    local treeID = type(config) == "table" and type(config.treeIDs) == "table" and config.treeIDs[1] or nil
    s.treeID = treeID
    s.importString = nonEmpty((get("C_Traits.GenerateImportString", configID)))
    if treeID then
        local currency = get("C_Traits.GetTreeCurrencyInfo", configID, treeID, false)
        local c = type(currency) == "table" and currency[1]
        if type(c) == "table" then
            s.points = { spent = c.spent, max = c.maxQuantity, unspent = c.quantity }
        end
        local nodeIDs = get("C_Traits.GetTreeNodes", treeID)
        if type(nodeIDs) == "table" then
            s.nodes = {}
            for _, nodeID in ipairs(nodeIDs) do
                local node = talentNode(configID, nodeID)
                if node then
                    s.nodes[#s.nodes + 1] = node
                end
            end
        end
    end
    return s
end

local PROFESSION_SLOTS = { "primary1", "primary2", "firstAid", "fishing", "cooking" }

function collectors.professions()
    local indices = { need("GetProfessions") }
    local list = {}
    for i, slotName in ipairs(PROFESSION_SLOTS) do
        local index = indices[i]
        if type(index) == "number" then
            local name, _, skillLevel, maxSkillLevel, _, _, skillLine, skillModifier =
                get("GetProfessionInfo", index)
            list[#list + 1] = {
                slot = slotName,
                name = nonEmpty(name),
                skillLine = skillLine,
                skillLevel = skillLevel,
                maxSkillLevel = maxSkillLevel,
                skillModifier = skillModifier,
            }
        end
    end
    return { list = list }
end

function collectors.skills()
    local count = need("C_SkillInfo.GetNumSkillLines")
    ns.require("C_SkillInfo.GetSkillLineInfo")
    local list, header, complete = {}, nil, true
    for i = 1, count or 0 do
        local info = get("C_SkillInfo.GetSkillLineInfo", i)
        if type(info) == "table" then
            if info.isHeader then
                header = nonEmpty(info.name)
                if info.isCollapsed then
                    complete = false
                end
            else
                list[#list + 1] = {
                    skillID = info.skillID,
                    name = nonEmpty(info.name),
                    header = header,
                    rank = info.rank,
                    maxRank = info.maxRank,
                    modifier = info.modifier,
                }
            end
        end
    end
    return { list = list, complete = complete }
end

-- Not a snapshot section: stored as character.completedQuests (data contract).
local function collectCompletedQuests()
    local ids = need("C_QuestLog.GetAllCompletedQuestIDs")
    if type(ids) ~= "table" then
        error({ reason = "error", error = "C_QuestLog.GetAllCompletedQuestIDs: no list" }, 0)
    end
    local sorted = {}
    for i, id in ipairs(ids) do
        sorted[i] = id
    end
    table.sort(sorted)
    return { count = #sorted, ids = sorted }
end

-- Order is also the order of the deferred full snapshot after login.
ns.SECTIONS = {
    "identity", "gameMode", "progress", "location", "questLog",
    "equipment", "bags", "talents", "professions", "skills", "completedQuests",
}

local function sectionFailure(err)
    if type(err) == "table" and err.reason then
        return { available = false, reason = err.reason, error = err.error and ns.shorten(err.error) }
    end
    return { available = false, reason = "error", error = ns.shorten(err) }
end

-- Collects one section into the current character. Returns true if it was collected.
function ns.collect(section)
    local char = ns.character()
    if not char then
        return false
    end
    local fn = section == "completedQuests" and collectCompletedQuests or collectors[section]
    if not fn then
        return false
    end
    local ok, result = pcall(fn)
    if not ok then
        result = sectionFailure(result)
    end
    result.capturedAt = time()
    if section == "completedQuests" then
        char.completedQuests = result
    else
        char.snapshot[section] = result
    end
    return ok
end

-- Collects everything now (manual /wl snapshot). Returns number of sections collected and failed.
function ns.collectAll()
    local okCount, failCount = 0, 0
    for _, section in ipairs(ns.SECTIONS) do
        if ns.collect(section) then
            okCount = okCount + 1
        else
            failCount = failCount + 1
        end
    end
    return okCount, failCount
end

-- Adds a turned-in quest to completedQuests without re-reading the whole list.
function ns.addCompletedQuest(questID)
    local char = ns.character()
    local cq = char and char.completedQuests
    if type(questID) ~= "number" or type(cq) ~= "table" or type(cq.ids) ~= "table" then
        return
    end
    local ids = cq.ids
    local lo, hi = 1, #ids
    while lo <= hi do
        local mid = math.floor((lo + hi) / 2)
        if ids[mid] == questID then
            return
        elseif ids[mid] < questID then
            lo = mid + 1
        else
            hi = mid - 1
        end
    end
    table.insert(ids, lo, questID)
    cq.count = #ids
end
