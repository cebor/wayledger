
WayledgerDB = {
	["schemaVersion"] = 2,
	["addonVersion"] = "0.2.1",
	["client"] = {
		["version"] = "1.16.0",
		["build"] = "99999",
		["buildDate"] = "Jan 1 2026",
		["tocVersion"] = 16001,
	},
	["characters"] = {
		["Player-0000-00000001"] = {
			["snapshot"] = {
				["identity"] = {
					["capturedAt"] = 1764400005,
					["guid"] = "Player-0000-00000001",
					["firstName"] = "Testchar",
					["lastName"] = "Example",
					["race"] = { ["name"] = "Orc", ["file"] = "Orc", ["id"] = 2 },
					["class"] = { ["name"] = "Mage", ["file"] = "MAGE", ["id"] = 8 },
					["sex"] = 2,
					["faction"] = "Horde",
				},
				["gameMode"] = {
					["capturedAt"] = 1764400005,
					["experiencePreset"] = 1,
					["gameMode"] = 1,
					["hardcore"] = false,
					["selfFound"] = false,
					["warMode"] = false,
					["pvpFlagged"] = false,
				},
				["progress"] = {
					["capturedAt"] = 1764407300,
					["level"] = 12,
					["xp"] = 2100,
					["xpMax"] = 8800,
					["restedXp"] = 0,
					["restState"] = 2,
					["xpDisabled"] = false,
					["money"] = 123456,
					["futureField"] = "ignored",
				},
				["location"] = {
					["capturedAt"] = 1764407300,
					["mapID"] = 1411,
					["mapName"] = "Durotar",
					["mapType"] = 3,
					["parentMapID"] = 1414,
					["zone"] = "Durotar",
					["subZone"] = "Razor Hill",
					["x"] = 0.5246,
					["y"] = 0.4351,
				},
				["questLog"] = {
					["capturedAt"] = 1764407300,
					["numEntries"] = 3,
					["numQuests"] = 2,
					["quests"] = {
						{
							["questID"] = 801,
							["title"] = "Example Quest",
							["header"] = "Durotar",
							["level"] = 11,
							["difficultyLevel"] = 11,
							["questClassification"] = 7,
							["isComplete"] = false,
							["isFailed"] = false,
							["isTask"] = false,
							["frequency"] = 0,
							["objectives"] = {
								{
									["text"] = "3/8 Example Boar slain",
									["type"] = "monster",
									["finished"] = false,
									["numFulfilled"] = 3,
									["numRequired"] = 8,
								}, -- [1]
							},
						}, -- [1]
						{
							["questID"] = 802,
							["title"] = "Another \"Quoted\" Quest",
							["header"] = "Durotar",
							["level"] = "twelve",
							["isComplete"] = true,
							["objectives"] = {
							},
						}, -- [2]
					},
				},
				["equipment"] = {
					["capturedAt"] = 1764400006,
					["items"] = {
						{
							["slot"] = 1,
							["itemID"] = 1001,
							["link"] = "|cnIQ2:|Hitem:1001::::::::12:::::::::|h[Example Hood]|h|r",
							["quality"] = 2,
							["itemLevel"] = 14,
						}, -- [1]
						{
							["slot"] = 16,
							["itemID"] = 1016,
							["link"] = "|cnIQ1:|Hitem:1016::::::::12:::::::::|h[Example Staff]|h|r",
							["quality"] = 1,
						}, -- [2]
					},
				},
				["bags"] = {
					["capturedAt"] = 1764407290,
					["bags"] = {
						{
							["bag"] = 0,
							["numSlots"] = 16,
							["items"] = {
								{
									["slot"] = 1,
									["itemID"] = 6948,
									["count"] = 1,
									["link"] = "|cnIQ1:|Hitem:6948::::::::12:::::::::|h[Hearthstone]|h|r",
									["quality"] = 1,
									["isQuestItem"] = false,
								}, -- [1]
								{
									["slot"] = 2,
									["itemID"] = 4800,
									["count"] = 3,
									["link"] = "|cnIQ1:|Hitem:4800::::::::12:::::::::|h[Example Tusk]|h|r",
									["quality"] = 1,
									["isQuestItem"] = true,
									["questID"] = 801,
								}, -- [2]
							},
						}, -- [1]
						{
							["bag"] = 1,
							["numSlots"] = 6,
							["items"] = {
							},
						}, -- [2]
					},
				},
				["talents"] = {
					["capturedAt"] = 1764400007,
					["spec"] = { ["index"] = 1, ["id"] = 1482, ["name"] = "Mage", ["role"] = "DAMAGER" },
					["configID"] = 1000001,
					["treeID"] = 1112,
					["points"] = { ["spent"] = 3, ["max"] = 3, ["unspent"] = 0 },
					["importString"] = "EXAMPLEIMPORTSTRING",
					["nodes"] = {
						{
							["nodeID"] = 1,
							["rank"] = 2,
							["maxRank"] = 3,
							["entryID"] = 101,
							["definitionID"] = 201,
							["spellID"] = 11201,
							["name"] = "Example Talent",
						}, -- [1]
					},
				},
				["professions"] = {
					["capturedAt"] = 1764400007,
					["list"] = {
						{
							["slot"] = "primary1",
							["name"] = "Tailoring",
							["skillLine"] = 197,
							["skillLevel"] = 45,
							["maxSkillLevel"] = 75,
							["skillModifier"] = 0,
						}, -- [1]
						{
							["slot"] = "firstAid",
							["name"] = "First Aid",
							["skillLine"] = 129,
							["skillLevel"] = 30,
							["maxSkillLevel"] = 75,
							["skillModifier"] = 0,
						}, -- [2]
					},
				},
				["skills"] = {
					["available"] = false,
					["reason"] = "missing",
					["error"] = "C_SkillInfo.GetNumSkillLines",
					["capturedAt"] = 1764400008,
				},
			},
			["completedQuests"] = {
				["capturedAt"] = 1764400008,
				["count"] = 4,
				["ids"] = {
					2, -- [1]
					24, -- [2]
					25, -- [3]
					264, -- [4]
				},
			},
			["eventLog"] = {
				["dropped"] = 0,
				["entries"] = {
					{ ["t"] = 1764400000, ["type"] = "session_start", ["level"] = 11, ["xp"] = 6000 }, -- [1]
					{ ["t"] = 1764400002, ["type"] = "zone", ["mapID"] = 1411, ["zone"] = "Durotar", ["level"] = 11, ["xp"] = 6000 }, -- [2]
					{ ["t"] = 1764400300, ["type"] = "progress", ["mapID"] = 1411, ["level"] = 11, ["xp"] = 6600, ["restedXp"] = 0 }, -- [3]
					{ ["t"] = 1764400400, ["type"] = "quest_accepted", ["questID"] = 801, ["level"] = 11, ["xp"] = 6700 }, -- [4]
					{ ["t"] = 1764400900, ["type"] = "quest_turned_in", ["questID"] = 800, ["xpReward"] = 700, ["moneyReward"] = 1500, ["level"] = 11, ["xp"] = 7000 }, -- [5]
					{ ["t"] = 1764401200, ["type"] = "level_up", ["level"] = 12 }, -- [6]
					{ ["t"] = 1764401500, ["type"] = "progress", ["mapID"] = 1411, ["level"] = 12, ["xp"] = 400, ["restedXp"] = 0 }, -- [7]
					{ ["t"] = 1764403600, ["type"] = "session_end", ["level"] = 12, ["xp"] = 900, ["mapID"] = 1411 }, -- [8]
					{ ["t"] = 1764403620, ["type"] = "session_start", ["level"] = 12, ["xp"] = 900 }, -- [9]
					{ ["t"] = 1764403622, ["type"] = "zone", ["mapID"] = 1411, ["zone"] = "Durotar", ["level"] = 12, ["xp"] = 900 }, -- [10]
					{ ["t"] = 1764404000, ["type"] = "death", ["mapID"] = 1411, ["level"] = 12, ["xp"] = 1200 }, -- [11]
					{ ["t"] = 1764405200, ["type"] = "session_end", ["level"] = 12, ["xp"] = 2100, ["mapID"] = 1411, ["fromSnapshot"] = { "progress", "location" } }, -- [12]
					{ ["type"] = "progress" }, -- [13]
				},
			},
		},
	},
}
