
WayledgerDB = {
	["schemaVersion"] = 0,
	["addonVersion"] = "0.0.3",
	["client"] = {
		["version"] = "1.16.0",
		["build"] = "99999",
		["buildDate"] = "Jan 1 2026",
		["tocVersion"] = 16001,
	},
	["probe"] = {
		["Player-9999-00000001"] = {
			["capturedAt"] = 1764400000,
			["firstName"] = "Testchar",
			["lastName"] = "Testnachname",
			["namespaces"] = {
				"C_ClassTalents", -- [1]
				"C_Map", -- [2]
				"C_QuestLog", -- [3]
			},
			["apis"] = {
				["UnitLevel"] = {
					["available"] = true,
					["sample"] = {
						12, -- [1]
					},
				},
				["UnitClass"] = {
					["available"] = true,
					["sample"] = {
						"Krieger", -- [1]
						"WARRIOR", -- [2]
						1, -- [3]
					},
				},
				["GetXPExhaustion"] = {
					["available"] = true,
					["returnedNil"] = true,
				},
				["C_QuestLog.GetInfo"] = {
					["available"] = false,
					["reason"] = "error",
					["error"] = "Interface\\AddOns\\Wayledger\\Core.lua:90: bad argument",
				},
				["C_ClassTalents"] = {
					["available"] = true,
					["sample"] = "<table>",
					["members"] = {
						"GetActiveConfigID", -- [1]
						"GetConfigIDsBySpecID", -- [2]
					},
				},
				["GetNumTalentTabs"] = {
					["available"] = false,
					["reason"] = "missing",
				},
				["C_QuestLog.GetAllCompletedQuestIDs"] = {
					["available"] = true,
					["sample"] = {
						{
							["count"] = 230,
							["head"] = {
								1, -- [1]
								2, -- [2]
								3, -- [3]
								4, -- [4]
								5, -- [5]
							},
						}, -- [1]
					},
				},
			},
			["events"] = {
				["PLAYER_XP_UPDATE"] = {
					["registered"] = true,
					["fired"] = 3,
				},
				["TRAIT_CONFIG_UPDATED"] = {
					["registered"] = false,
					["error"] = "Attempt to register unknown event \"TRAIT_CONFIG_UPDATED\"",
				},
			},
		},
	},
}
