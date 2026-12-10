-- MacExplorer: scoped Logitech F18/F19 navigation, no mouse interception.
local M = {counts={back=0,forward=0},observed={back=0,forward=0},blocked=0,failures=0}
local appID="com.freeware2.macexplorer"
local function active()
  local app=hs.application.frontmostApplication()
  return app and app:bundleID()==appID and app or nil
end
function M.navigate(name)
  local app=active()
  if not app then return false end
  local key=name:lower()
  M.observed[key]=M.observed[key]+1
  local item=app:findMenuItem({"Go",name})
  if item and not item.enabled then M.blocked=M.blocked+1; return false end
  local ok=app:selectMenuItem({"Go",name})
  if ok then M.counts[key]=M.counts[key]+1 else M.failures=M.failures+1 end
  return ok==true
end
function M.stop()
  if M.watcher then M.watcher:stop() end
  for _,h in ipairs(M.keys or {}) do h:delete() end
  M.keys={}
end
function M.sync()
  local isActive=active()~=nil
  for _,h in ipairs(M.keys or {}) do if isActive then h:enable() else h:disable() end end
  M.enabled=isActive
end
function M.start()
  M.stop()
  M.keys={
    hs.hotkey.new({},"f18",function() M.navigate("Back") end),
    hs.hotkey.new({},"f19",function() M.navigate("Forward") end)
  }
  M.watcher=hs.application.watcher.new(function(_,event)
    if event==hs.application.watcher.activated or event==hs.application.watcher.deactivated then M.sync() end
  end)
  M.watcher:start()
  M.sync()
  return true
end
function M.status()
 return {running=M.watcher~=nil,enabled=M.enabled,back=M.counts.back,forward=M.counts.forward,observed=M.observed,blocked=M.blocked,failures=M.failures}
end
return M
