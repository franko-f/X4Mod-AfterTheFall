-- ATF probe 7: give ONE NPC ship a sector-travel blacklist containing one sector, so the MD side
-- can check whether NPC pathing and flight honour it. Written for the probe only; not shipped.
-- MD -> Lua:  raise_lua_event 'ATFProbe7.SetMacro' (sector macro id), 'ATFProbe7.Assign' (ship),
--             'ATFProbe7.Cleanup' (ship)
-- Lua -> MD:  AddUITriggeredEvent("ATFProbe7", "assigned", <blacklist id>)

local ffi = require("ffi")
local C = ffi.C
ffi.cdef[[
	typedef int32_t BlacklistID;
	typedef uint64_t UniverseID;
	typedef struct {
		uint32_t id;
		const char* type;
		const char* name;
		bool usemacrowhitelist;
		uint32_t nummacros;
		const char** macros;
		bool usefactionwhitelist;
		uint32_t numfactions;
		const char** factions;
		const char* relation;
		bool hazardous;
	} BlacklistInfo2;
	BlacklistID CreateBlacklist2(BlacklistInfo2 info);
	void SetControllableBlacklist(UniverseID controllableid, BlacklistID id, const char* listtype, bool value);
	void RemoveBlacklist(BlacklistID id);
]]

local probe = { macro = nil, id = -1, keep = {} }

local function toID(param)
	if ConvertIDTo64Bit then
		return ConvertIDTo64Bit(param)
	end
	return param
end

local function onSetMacro(_, macro)
	probe.macro = macro
end

local function onAssign(_, param)
	local ok, err = pcall(function()
		local ship = toID(param)
		local macros = ffi.new("const char*[1]")
		probe.keep.macrostring = probe.macro
		macros[0] = probe.keep.macrostring
		local factions = ffi.new("const char*[1]")
		probe.keep.macros = macros
		probe.keep.factions = factions

		local info = ffi.new("BlacklistInfo2")
		info.type = "sectortravel"
		info.name = "ATF probe 7"
		info.usemacrowhitelist = false
		info.nummacros = 1
		info.macros = macros
		info.usefactionwhitelist = false
		info.numfactions = 0
		info.factions = factions
		info.relation = ""
		info.hazardous = false

		probe.id = C.CreateBlacklist2(info)
		C.SetControllableBlacklist(ship, probe.id, "sectortravel", true)
	end)
	if ok then
		AddUITriggeredEvent("ATFProbe7", "assigned", tostring(probe.id))
	else
		DebugError("[ATF-PROBE] P7 Lua error: " .. tostring(err))
		AddUITriggeredEvent("ATFProbe7", "assigned", "error: " .. tostring(err))
	end
end

local function onCleanup(_, param)
	pcall(function()
		if param then
			C.SetControllableBlacklist(toID(param), -1, "sectortravel", false)
		end
	end)
	if probe.id ~= -1 then
		pcall(function() C.RemoveBlacklist(probe.id) end)
		probe.id = -1
	end
end

RegisterEvent("ATFProbe7.SetMacro", onSetMacro)
RegisterEvent("ATFProbe7.Assign", onAssign)
RegisterEvent("ATFProbe7.Cleanup", onCleanup)
