-- Wayledger minimap button: left-click opens the stats window, right-click a menu, drag moves it around the minimap.
-- The button is registered with the embedded LibDBIcon-1.0 (Libs/), so minimap button collectors treat it like any
-- other. Its state lives in WayledgerSettings.minimap, which is LibDBIcon's db (minimapPos, hide, lock,
-- showInCompartment): UI preferences, not part of the data contract.
local _, ns = ...

local LDB_NAME = "Wayledger"
local ICON = "Interface\\AddOns\\Wayledger\\Logo"
local DEFAULT_POS = 225

local dbicon -- the LibDBIcon library once the button is registered

function ns.initSettings()
    if type(WayledgerSettings) ~= "table" then
        WayledgerSettings = {}
    end
    if type(WayledgerSettings.minimap) ~= "table" then
        WayledgerSettings.minimap = {}
    end
    -- Addon 0.4.0-0.6.0 stored angle/hidden for the own button; LibDBIcon uses minimapPos/hide.
    local m = WayledgerSettings.minimap
    if m.minimapPos == nil and type(m.angle) == "number" then
        m.minimapPos = m.angle % 360
    end
    if m.hide == nil and type(m.hidden) == "boolean" then
        m.hide = m.hidden
    end
    m.angle, m.hidden = nil, nil
    if type(m.minimapPos) ~= "number" then
        m.minimapPos = DEFAULT_POS
    end
    if type(m.hide) ~= "boolean" then
        m.hide = false
    end
    if m.lock ~= nil and m.lock ~= true then
        m.lock = nil
    end
    if type(WayledgerSettings.route) ~= "table" then
        WayledgerSettings.route = {}
    end
    local r = WayledgerSettings.route
    if type(r.hidden) ~= "boolean" then
        r.hidden = false
    end
    if type(r.left) ~= "number" or type(r.top) ~= "number" then
        r.left, r.top = nil, nil
    end
end

local function toggleLock()
    if not dbicon then
        ns.print("minimap button not available.")
        return
    end
    if WayledgerSettings.minimap.lock then
        dbicon:Unlock(LDB_NAME)
        ns.print("minimap button unlocked.")
    else
        dbicon:Lock(LDB_NAME)
        ns.print("minimap button locked.")
    end
end

local function openMenu(owner)
    local create = ns.resolve("MenuUtil.CreateContextMenu")
    local ok = create and pcall(create, owner, function(_, root)
        root:CreateTitle("Wayledger")
        root:CreateButton("Stats window", function()
            ns.toggleWindow()
        end)
        root:CreateButton("Route tracker", function()
            ns.toggleRouteTracker()
        end)
        root:CreateButton("Status", function()
            ns.printStatus()
        end)
        root:CreateButton("Snapshot now", function()
            ns.snapshotNow()
        end)
        root:CreateDivider()
        root:CreateButton("Reload UI (saves data)", function()
            ns.call("ReloadUI")
        end)
        root:CreateButton("Hide minimap button", function()
            ns.setMinimapButtonShown(false)
        end)
        root:CreateButton(
            WayledgerSettings.minimap.lock and "Unlock minimap button" or "Lock minimap button",
            toggleLock
        )
    end)
    if not ok then
        ns.print(ns.HELP)
    end
end

local function onTooltipShow(tt)
    tt:AddLine("Wayledger")
    tt:AddLine("Left-click: stats window", 1, 1, 1)
    tt:AddLine("Right-click: menu", 1, 1, 1)
    tt:AddLine(WayledgerSettings.minimap.lock and "Position locked" or "Drag: move", 1, 1, 1)
    local size = ns.eventLogSize()
    if type(size) == "number" then
        tt:AddLine(string.format("Event log: %d entries", size), 1, 1, 1)
    end
end

local function onClick(frame, mouseButton)
    if mouseButton == "RightButton" then
        openMenu(frame)
    else
        ns.toggleWindow()
    end
end

function ns.createMinimapButton()
    if dbicon then
        return
    end
    local ok, err = pcall(function()
        local ldb = LibStub("LibDataBroker-1.1")
        local icon = LibStub("LibDBIcon-1.0")
        local obj = ldb:NewDataObject(LDB_NAME, {
            type = "launcher",
            label = "Wayledger",
            icon = ICON,
            OnClick = onClick,
            OnTooltipShow = onTooltipShow,
        })
        icon:Register(LDB_NAME, obj, WayledgerSettings.minimap)
        if icon:IsButtonCompartmentAvailable() then
            icon:AddButtonToCompartment(LDB_NAME)
        end
        dbicon = icon
    end)
    if not ok then
        ns.print("minimap button not available: " .. ns.shorten(err))
    end
end

function ns.setMinimapButtonShown(shown)
    WayledgerSettings.minimap.hide = not shown
    if dbicon then
        if shown then
            dbicon:Show(LDB_NAME)
        else
            dbicon:Hide(LDB_NAME)
        end
    end
    if shown then
        ns.print("minimap button shown.")
    else
        ns.print("minimap button hidden. /wl minimap shows it again.")
    end
end
