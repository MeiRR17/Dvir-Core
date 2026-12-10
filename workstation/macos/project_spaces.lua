-- Dvir Project Spaces (Hammerspoon 1.x). Opt-in module, not an installer.
-- Start only after disabling any competing automatic tiler. No modifier remaps.
local M = {}
local spaces = require("hs.spaces")
local settingsKey = "dvir.projectSpaces.names.v1"
local names = hs.settings.get(settingsKey) or {}
local seen, pending, previous = {}, {}, {}
local menu, timer, hotkey
local enabled = false
local legacyReleased = false
local lastError = nil

local function arrangementAllowed()
  return hs.accessibilityState() and legacyReleased
end
local gap = 10

local function active()
  return spaces.activeSpaces() or {}
end

local function label(id, index)
  return names[tostring(id)] or ("Desktop " .. tostring(index or id))
end

local function members(screen, id)
  local result = {}
  for _, w in ipairs(hs.window.visibleWindows()) do
    if w:isStandard() and not w:isMinimized() and not w:isFullScreen()
      and w:screen() and w:screen():getUUID() == screen:getUUID() then
      local ids = spaces.windowSpaces(w) or {}
      -- Exclude sticky windows and ambiguous membership.
      if #ids == 1 and ids[1] == id and w:id() then result[#result+1] = w end
    end
  end
  table.sort(result, function(a,b) return a:id() < b:id() end)
  return result
end

local function signature(windows)
  local ids = {}
  for _, w in ipairs(windows) do ids[#ids+1] = tostring(w:id()) end
  return table.concat(ids, ",")
end

local function tile(screen, windows)
  local n = #windows
  if n == 0 then return end
  local f = screen:frame()
  -- Avoid unusably small tiles; leave larger groups to the existing/manual workflow.
  if n > 6 then return end
  local cols = n <= 3 and n or math.ceil(n/2)
  local rows = math.ceil(n/cols)
  local h = (f.h-gap*(rows+1))/rows
  if h < 300 then return end
  for i,w in ipairs(windows) do
    local r = math.floor((i-1)/cols)
    local c = (i-1)%cols
    local count = math.min(cols,n-r*cols)
    local width = (f.w-gap*(count+1))/count
    if width >= 320 then
      w:setFrame(hs.geometry.rect(f.x+gap+c*(width+gap),f.y+gap+r*(h+gap),width,h),0)
    end
  end
end

local function refresh(force)
  local current = active()
  if arrangementAllowed() then
  for _, screen in ipairs(hs.screen.allScreens()) do
    local uuid = screen:getUUID()
    local id = current[uuid]
    if id and spaces.spaceType(id) == "user" then
      local key = uuid .. ":" .. tostring(id)
      local windows = members(screen,id)
      local sig = signature(windows)
      -- Wait for two matching samples after a Space change or membership change.
      if previous[uuid] ~= id then pending[key] = nil end
      previous[uuid] = id
      if force or pending[key] == sig then
        if force or seen[key] ~= sig then
          if enabled or force then tile(screen,windows) end
          seen[key] = sig
        end
      end
      pending[key] = sig
    else
      previous[uuid] = nil
    end
  end
  end
  if menu then
    local id = spaces.focusedSpace()
    local idx
    for _, ids in pairs(spaces.allSpaces() or {}) do
      local ordinal = 0
      for _, sid in ipairs(ids) do
        if spaces.spaceType(sid) == "user" then ordinal = ordinal + 1; if sid == id then idx = ordinal end end
      end
    end
    menu:setTitle(id and label(id,idx) or "Project Spaces")
  end
end

local function rename()
  local id = spaces.focusedSpace()
  if not id or spaces.spaceType(id) ~= "user" then return end
  local button, value = hs.dialog.textPrompt("Rename project desktop",
    "Displayed in the menu bar, not in Apple's Mission Control.",names[tostring(id)] or "", "Save","Cancel")
  if button == "Save" then
    names[tostring(id)] = value ~= "" and value or nil
    hs.settings.set(settingsKey,names)
    refresh(false)
  end
end

function M.start(opts)
  if timer then return M end
  opts = opts or {}
  legacyReleased = opts.legacyReleased == true
  enabled = opts.autoTile == true and arrangementAllowed()
  gap = opts.gap or 10
  menu = hs.menubar.new()
  if menu then menu:setMenu(function()
    return {
      {title="Rename current project desktop…",fn=rename},
      {title="Accessibility: " .. (hs.accessibilityState() and "granted" or "required"),disabled=true},
      {title="Legacy workspace: " .. (legacyReleased and "released" or "migration pending"),disabled=true},
      {title="Arrange visible desktops now",disabled=not arrangementAllowed(),fn=function() if arrangementAllowed() then refresh(true) end end},
      {title="Automatic arrangement",disabled=not arrangementAllowed(),checked=enabled,fn=function()
        enabled = not enabled; seen = {}; pending = {}
      end},
      {title="Stop Project Spaces",fn=function() M.stop() end}
    }
  end) end
  -- Optional manual reflow shortcut uses logical modifiers, chosen only after checking conflicts.
  if opts.reflowHotkey then
    hotkey = hs.hotkey.bind(opts.reflowHotkey.mods,opts.reflowHotkey.key,function() refresh(true) end)
  end
  local function safeRefresh()
    local ok, err = pcall(refresh,false)
    if not ok then lastError=tostring(err) else lastError=nil end
  end
  safeRefresh()
  timer = hs.timer.doEvery(0.8,safeRefresh)
  return M
end

function M.status()
  return {running=timer~=nil, accessibility=hs.accessibilityState(), autoTile=enabled, legacyReleased=legacyReleased, lastError=lastError, names=names, menu=menu~=nil}
end

function M.stop()
  if timer then timer:stop(); timer=nil end
  if hotkey then hotkey:delete(); hotkey=nil end
  if menu then menu:delete(); menu=nil end
  seen,pending,previous = {},{},{}
  enabled=false
  return M
end

return M
