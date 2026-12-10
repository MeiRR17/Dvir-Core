-- Dvir Spaces: Hammerspoon 1.x. Never minimize, hide, focus or move across Spaces.
-- Chrome only by default; automatic arrangement is opt-in per named desktop.
local M = {last = {}, pending = nil, lastResult = "not run"}
local S = hs.spaces
local chromeID = "com.google.Chrome"
local labels = hs.settings.get("dvir.spaces.labels.v1") or {}
local function current()
    if not S.screensHaveSeparateSpaces() then return nil end
    local screen = hs.mouse.getCurrentScreen()
    if not screen then return nil end
    local uuid = screen:getUUID()
    local active = S.activeSpaces()
    local id = active and active[uuid]
    if not id or S.spaceType(id) ~= "user" then return nil end
    return screen, id, uuid .. ":" .. tostring(id)
end
local function active(screen, id)
    local a = S.activeSpaces()
    return a and a[screen:getUUID()] == id and S.spaceType(id) == "user"
end
local function eligible(w, screen, id)
    local app = w:application()
    if not app or app:bundleID() ~= chromeID or app:isHidden() or
       not w:isStandard() or not w:isVisible() or w:isMinimized() or w:isFullScreen() then return false end
    local ws = S.windowSpaces(w:id())
    local scr = w:screen()
    return ws and #ws == 1 and ws[1] == id and scr and scr:getUUID() == screen:getUUID()
end
local function windows(screen, id)
    local app = hs.application.get(chromeID)
    local out = {}
    if app then
        for _,w in ipairs(app:allWindows()) do
            if eligible(w, screen, id) then out[#out+1] = w end
        end
    end
    table.sort(out, function(a,b) return a:id() < b:id() end)
    return out
end
local function cells(f, n)
    if n < 1 or n > 8 then return nil end
    local rows = n <= 3 and 1 or 2
    local out = {}
    for r=0,rows-1 do
        local count = rows == 1 and n or (r == 0 and math.ceil(n/2) or math.floor(n/2))
        for c=0,count-1 do
            local x = f.x+math.floor(f.w*c/count)
            local y = f.y+math.floor(f.h*r/rows)
            local w = f.x+math.floor(f.w*(c+1)/count)-x
            local h = f.y+math.floor(f.h*(r+1)/rows)-y
            if w < 480 or h < 300 then return nil end
            out[#out+1] = hs.geometry.rect(x,y,w,h)
        end
    end
    return out
end
local function signature(ws)
    local ids = {}
    for _,w in ipairs(ws) do ids[#ids+1] = tostring(w:id()) end
    return table.concat(ids, ",")
end
local function near(a,b)
    return math.abs(a.x-b.x)<=8 and math.abs(a.y-b.y)<=8 and math.abs(a.w-b.w)<=8 and math.abs(a.h-b.h)<=8
end
function M.arrange(screen,id,force)
    if not active(screen,id) then return "blocked: space changed" end
    local ws = windows(screen,id)
    local key = screen:getUUID()..":"..tostring(id)
    local sig = signature(ws)
    if not force and M.last[key] == sig then return "unchanged" end
    local target = cells(screen:frame(), #ws)
    if not target then
        M.last[key] = sig
        return #ws == 0 and "no eligible Chrome windows" or "too many windows or display too small; nothing changed"
    end
    local original, touched = {}, {}
    for i,w in ipairs(ws) do original[i] = w:frame() end
    local function rollback()
        for _,i in ipairs(touched) do
            if active(screen,id) and eligible(ws[i],screen,id) then
                pcall(function() ws[i]:setFrame(original[i],0) end)
            end
        end
    end
    for i,w in ipairs(ws) do
        if not active(screen,id) or not eligible(w,screen,id) then
            rollback()
            return "blocked: desktop or window changed"
        end
        if not near(w:frame(),target[i]) then
            touched[#touched+1] = i
            local ok = pcall(function() w:setFrame(target[i],0) end)
            if not ok then rollback(); return "failed: frame update" end
        end
    end
    for i,w in ipairs(ws) do
        if not active(screen,id) or not eligible(w,screen,id) or not near(w:frame(),target[i]) then
            rollback()
            return "failed: geometry verification"
        end
    end
    M.last[key] = sig
    return "arranged "..#ws.." Chrome windows"
end
local bar = hs.menubar.new()
local function title()
    local _,_,key = current()
    local item = key and labels[key]
    bar:setTitle(item and ("Dvir: "..item.name) or "Dvir Spaces")
end
local function schedule()
    if M.pending then M.pending:stop() end
    M.pending = hs.timer.doAfter(0.9,function()
        local screen,id,key = current()
        if screen and labels[key] and labels[key].auto == true then
            M.lastResult = M.arrange(screen,id,false)
        end
        title()
    end)
end
bar:setMenu(function()
    local screen,id,key = current()
    if not screen then return {{title="No ordinary active desktop on pointer display",disabled=true}} end
    local item = labels[key]
    return {
        {title="Current Space: "..tostring(id),disabled=true},
        {title="Project: "..(item and item.name or "(unnamed)"),disabled=true},
        {title="Name current desktop...",fn=function()
            local button,name = hs.dialog.textPrompt("Name current desktop","Project label in Dvir menu bar (not native Mission Control title)",item and item.name or "","Save","Cancel")
            if button=="Save" and name and #name>0 and #name<=100 and active(screen,id) then
                labels[key]={name=name,auto=item and item.auto==true or false}
                hs.settings.set("dvir.spaces.labels.v1",labels)
                title()
            end
        end},
        {title="Arrange Chrome on this desktop",fn=function()
            M.lastResult=M.arrange(screen,id,true);hs.alert.show(M.lastResult)
        end},
        {title="Automatic arrangement for this desktop",checked=item and item.auto==true or false,disabled=not item,fn=function()
            if labels[key] and active(screen,id) then
                labels[key].auto=not labels[key].auto
                M.last[key]=nil
                hs.settings.set("dvir.spaces.labels.v1",labels);schedule()
            end
        end},
        {title="Last result: "..M.lastResult,disabled=true}
    }
end)
M.spaceWatcher=S.watcher.new(schedule):start()
-- Event-driven; no timer continuously moves windows or polls apps.
local wf=hs.window.filter
M.windowFilter=wf.new(false):setAppFilter("Google Chrome",{})
M.windowFilter:subscribe({wf.windowCreated,wf.windowDestroyed,wf.windowInCurrentSpace,wf.windowNotInCurrentSpace,wf.windowMinimized,wf.windowUnminimized},schedule)
M.menu=bar
M.cells=cells
M.eligible=eligible
M.current=current
title()
return M
