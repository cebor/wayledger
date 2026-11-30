-- Wayledger minimap button: left-click opens the stats window, right-click a menu, drag moves it around the minimap.
-- Its position lives in WayledgerSettings (UI preferences, not part of the data contract).
local _, ns = ...

local DEFAULT_ANGLE = 225

local button

function ns.initSettings()
    if type(WayledgerSettings) ~= "table" then
        WayledgerSettings = {}
    end
    if type(WayledgerSettings.minimap) ~= "table" then
        WayledgerSettings.minimap = {}
    end
    local m = WayledgerSettings.minimap
    if type(m.angle) ~= "number" then
        m.angle = DEFAULT_ANGLE
    end
    if type(m.hidden) ~= "boolean" then
        m.hidden = false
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

local function place()
    local rad = math.rad(WayledgerSettings.minimap.angle)
    local r = Minimap:GetWidth() / 2 + 5
    button:ClearAllPoints()
    button:SetPoint("CENTER", Minimap, "CENTER", math.cos(rad) * r, math.sin(rad) * r)
end

local function onDragUpdate()
    local cx, cy = ns.get("GetCursorPosition")
    local mx, my = Minimap:GetCenter()
    if type(cx) ~= "number" or type(cy) ~= "number" or not mx then
        return
    end
    local scale = Minimap:GetEffectiveScale()
    cx, cy = cx / scale, cy / scale
    WayledgerSettings.minimap.angle = math.deg(math.atan2(cy - my, cx - mx))
    place()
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
    end)
    if not ok then
        ns.print(ns.HELP)
    end
end

local function onEnter(self)
    if not GameTooltip then
        return
    end
    GameTooltip:SetOwner(self, "ANCHOR_LEFT")
    GameTooltip:AddLine("Wayledger")
    GameTooltip:AddLine("Left-click: stats window", 1, 1, 1)
    GameTooltip:AddLine("Right-click: menu", 1, 1, 1)
    GameTooltip:AddLine("Drag: move", 1, 1, 1)
    local size = ns.eventLogSize()
    if type(size) == "number" then
        GameTooltip:AddLine(string.format("Event log: %d entries", size), 1, 1, 1)
    end
    GameTooltip:Show()
end

local function build()
    local b = CreateFrame("Button", "WayledgerMinimapButton", Minimap)
    b:SetSize(31, 31)
    b:SetFrameStrata("MEDIUM")
    b:SetFrameLevel(8)

    local bg = b:CreateTexture(nil, "BACKGROUND")
    bg:SetTexture("Interface\\Minimap\\UI-Minimap-Background")
    bg:SetSize(20, 20)
    bg:SetPoint("TOPLEFT", 7, -5)
    local icon = b:CreateTexture(nil, "ARTWORK")
    icon:SetTexture("Interface\\Icons\\INV_Misc_Book_09")
    icon:SetSize(18, 18)
    icon:SetPoint("TOPLEFT", 7, -6)
    icon:SetTexCoord(0.05, 0.95, 0.05, 0.95)
    local border = b:CreateTexture(nil, "OVERLAY")
    border:SetTexture("Interface\\Minimap\\MiniMap-TrackingBorder")
    border:SetSize(53, 53)
    border:SetPoint("TOPLEFT")
    b:SetHighlightTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")

    b:RegisterForDrag("LeftButton")
    b:SetScript("OnDragStart", function(self)
        self:SetScript("OnUpdate", onDragUpdate)
    end)
    b:SetScript("OnDragStop", function(self)
        self:SetScript("OnUpdate", nil)
    end)
    b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
    b:SetScript("OnClick", function(self, mouseButton)
        if mouseButton == "RightButton" then
            openMenu(self)
        else
            ns.toggleWindow()
        end
    end)
    b:SetScript("OnEnter", onEnter)
    b:SetScript("OnLeave", function()
        if GameTooltip then
            GameTooltip:Hide()
        end
    end)

    button = b
    place()
    b:SetShown(not WayledgerSettings.minimap.hidden)
end

function ns.createMinimapButton()
    if button or not Minimap then
        return
    end
    local ok, err = pcall(build)
    if not ok then
        button = nil
        ns.print("minimap button not available: " .. ns.shorten(err))
    end
end

function ns.setMinimapButtonShown(shown)
    WayledgerSettings.minimap.hidden = not shown
    if button then
        button:SetShown(shown)
    end
    if shown then
        ns.print("minimap button shown.")
    else
        ns.print("minimap button hidden. /wl minimap shows it again.")
    end
end
