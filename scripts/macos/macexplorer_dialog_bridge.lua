-- Explicit MacExplorer to native file-panel bridge.
-- No automatic file selection, confirmation, saving or global input logging.
local M = {lastWindow=nil,stats={pathCopies=0,panelCopies=0,failures=0}}
local appID="com.freeware2.macexplorer"
local function attribute(e,k)
  if not e then return nil end
  local ok,v=pcall(function() return e:attributeValue(k) end)
  if ok then return v end
end
local function folderOf(w)
  if not w then return nil end
  local app=w:application()
  if not app or app:bundleID()~=appID then return nil end
  local url=attribute(hs.axuielement.windowElement(w),"AXDocument")
  if type(url)~="string" then return nil end
  local ok,parts=pcall(hs.http.urlParts,url)
  if not ok or type(parts)~="table" or not parts.isFileURL then return nil end
  if parts.host and parts.host~="" and parts.host~="localhost" then return nil end
  local path=parts.fileSystemRepresentation
  if type(path)~="string" or path:sub(1,1)~="/" then return nil end
  if hs.fs.attributes(path,"mode")~="directory" then return nil end
  return path
end
function M.currentFolder()
  local a=hs.application.get(appID)
  if not a then return nil end
  local w=a:focusedWindow() or a:mainWindow()
  return folderOf(w) or folderOf(M.lastWindow)
end
local function panelID(e)
  local id=attribute(e,"AXIdentifier")
  return id=="open-panel" or id=="save-panel"
end
function M.isNativePanel(w)
  if not w then return false end
  local ax=hs.axuielement.windowElement(w)
  if panelID(ax) then return true end
  -- Attached sheets only; do not traverse arbitrary application content.
  for _,e in ipairs(attribute(ax,"AXChildren") or {}) do
    if attribute(e,"AXRole")=="AXSheet" and panelID(e) then return true end
  end
  return false
end
function M.transfer()
  local a=hs.application.frontmostApplication()
  if not a then return false end
  local w=a:focusedWindow()
  local inExplorer=a:bundleID()==appID
  local inPanel=not inExplorer and M.isNativePanel(w)
  if not inExplorer and not inPanel then
    hs.alert.show("Use Alt+Shift+G in MacExplorer or a native Open/Save panel.")
    return false
  end
  local path=inExplorer and folderOf(w) or M.currentFolder()
  if not path then M.stats.failures=M.stats.failures+1; hs.alert.show("No local MacExplorer folder available."); return false end
  if not hs.pasteboard.setContents(path) then M.stats.failures=M.stats.failures+1; hs.alert.show("Could not copy the folder path."); return false end
  M.stats.pathCopies=M.stats.pathCopies+1
  if inPanel then
    M.stats.panelCopies=M.stats.panelCopies+1
    hs.alert.show("Folder path copied. Ctrl+Shift+G (macOS: Cmd+Shift+G), Ctrl+V, Enter.",3)
  else
    M.lastWindow=w
    hs.alert.show("Current folder path copied.",1.5)
  end
  return true
end
function M.stop()
  if M.key then M.key:delete();M.key=nil end
end
function M.start()
  M.stop()
  M.key=hs.hotkey.bind({"alt","shift"},5,function() M.transfer() end)
  return M.key~=nil
end
function M.status()
  return {running=M.key~=nil,pathAvailable=M.currentFolder()~=nil,stats=M.stats}
end
-- Exposed for local acceptance testing without touching the clipboard.
M.folderOf=folderOf
return M
