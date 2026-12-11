-- Run from repository root: lua tests/macexplorer_dialog_bridge_test.lua
-- Synthetic Hammerspoon API only: no GUI, filesystem or clipboard access.
local id = "com.freeware2.macexplorer"
local function ax(attrs)
  return {attributeValue=function(_,k) return attrs[k] end}
end
local function app(bundle)
  local a={bundleID=function() return bundle end}
  a.focusedWindow=function() return a.window end
  a.mainWindow=a.focusedWindow
  return a
end
local function window(a,attrs)
  return {application=function() return a end, ax=ax(attrs)}
end
local explorer, other = app(id), app("example.test")
local localURL="file:///fixture/folder"
local parts={isFileURL=true,host="",fileSystemRepresentation="/fixture/folder"}
local front, available, writes, failCopy, deleted
local function reset()
  front=explorer; available=true; writes={}; failCopy=false; deleted=0
  explorer.window=window(explorer,{AXDocument=localURL})
  other.window=window(other,{})
  hs={
    application={get=function() return available and explorer or nil end,frontmostApplication=function() return front end},
    axuielement={windowElement=function(w) return w.ax end},
    http={urlParts=function(url) if url==localURL then return parts elseif url=="remote" then return {isFileURL=true,host="remote",fileSystemRepresentation="/fixture/folder"} elseif url=="relative" then return {isFileURL=true,fileSystemRepresentation="relative"} elseif url=="file" then return {isFileURL=true,fileSystemRepresentation="/fixture/file"} elseif url=="broken" then error("invalid URL") else return {isFileURL=false} end end},
    fs={attributes=function(path) return path=="/fixture/folder" and "directory" or "file" end},
    alert={show=function() end},
    pasteboard={setContents=function(p) if failCopy then return false end; writes[#writes+1]=p; return true end},
    hotkey={bind=function() return {delete=function() deleted=deleted+1 end} end}
  }
  return dofile("scripts/macos/macexplorer_dialog_bridge.lua")
end
local passed=0
local function test(name,fn)
  local m=reset(); fn(m); passed=passed+1; print("PASS "..name)
end
test("explicit explorer transfer",function(m) assert(m.transfer()); assert(writes[1]=="/fixture/folder" and #writes==1); assert(m.stats.pathCopies==1 and m.stats.panelCopies==0) end)
test("ordinary window rejected",function(m) front=other; assert(not m.transfer()); assert(#writes==0) end)
test("open panel transfer",function(m) front=other; other.window=window(other,{AXIdentifier="open-panel"}); assert(m.transfer()); assert(#writes==1 and m.stats.panelCopies==1) end)
test("attached save sheet transfer",function(m) front=other; other.window=window(other,{AXChildren={ax({AXRole="AXSheet",AXIdentifier="save-panel"})}}); assert(m.transfer()); assert(#writes==1 and m.stats.panelCopies==1) end)
test("non-sheet child rejected",function(m) front=other; other.window=window(other,{AXChildren={ax({AXRole="AXGroup",AXIdentifier="save-panel"})}}); assert(not m.transfer()); assert(#writes==0) end)
test("invalid and nonlocal URLs rejected",function(m) for _,url in ipairs({"remote","relative","file","broken","https://example.test"}) do explorer.window=window(explorer,{AXDocument=url}); assert(m.folderOf(explorer.window)==nil); assert(not m.transfer()) end; assert(#writes==0 and m.stats.failures==5) end)
test("unavailable explorer in panel",function(m) available=false; front=other; other.window=window(other,{AXIdentifier="save-panel"}); assert(not m.transfer()); assert(#writes==0 and m.stats.failures==1) end)
test("clipboard failure counted",function(m) failCopy=true; assert(not m.transfer()); assert(#writes==0 and m.stats.failures==1 and m.stats.pathCopies==0) end)
test("no frontmost application",function(m) front=nil; assert(not m.transfer()); assert(#writes==0) end)
test("hotkey lifecycle",function(m) assert(m.start()); assert(m.status().running); assert(m.start()); assert(deleted==1); m.stop(); assert(not m.status().running and deleted==2); m.stop(); assert(deleted==2) end)
print(string.format("%d synthetic cases passed",passed))
