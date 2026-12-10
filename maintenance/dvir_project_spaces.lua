-- Project-aware layout for Hammerspoon 1.x; one manager, no minimize/hide/focus/moveSpace.
-- The user names a Space in the menu bar; native Mission Control is unchanged.
local M = {}
local spaces = require("hs.spaces")
local key = "dvir.projectSpaces.names.v1"
local names = hs.settings.get(key) or {}
local autoKey = "dvir.projectSpaces.auto.v2"
local autos = hs.settings.get(autoKey) or {}
local previous, last = {}, {}
local census, stable = {}, {}
local autoDisplays = {}
local menu, pending, watcher, screenWatcher, filter, menuHotkey, switchHotkey
local profiles=require("dvir_workspace_profiles")
local released, enabled = false, false
local lastResult = "not run"
local function inMissionControl()
    local ok,open=pcall(function() return require("dvir_mission_labels").isOpen() end)
    return not ok or open
end
local function permitted() return released and hs.accessibilityState() and not inMissionControl() end
local function active(screen,id)
    local a = spaces.activeSpaces()
    return a and a[screen:getUUID()] == id and spaces.spaceType(id) == "user"
end
local function selected()
    if not spaces.screensHaveSeparateSpaces() then return nil end
    local screen = hs.mouse.getCurrentScreen()
    -- Prefer the configured work display when the menu is clicked on the laptop.
    if screen and not autoDisplays[screen:getUUID()] then
        for _,candidate in ipairs(hs.screen.allScreens()) do
            if autoDisplays[candidate:getUUID()] then screen=candidate;break end
        end
    end
    if not screen then return nil end
    local a = spaces.activeSpaces()
    local id = a and a[screen:getUUID()]
    if id and spaces.spaceType(id) == "user" then return screen,id end
end
local function eligible(w,screen,id)
    local app = w:application()
    if not app or app:isHidden() or not w:id() or not w:isStandard() or
       not w:isVisible() or w:isMinimized() or w:isFullScreen() then return false end
    -- Exclude the window manager's own windows and system settings.
    local bid = app:bundleID()
    if bid == "org.hammerspoon.Hammerspoon" or bid == "com.apple.systempreferences" then return false end
    local ids = spaces.windowSpaces(w)
    local s = w:screen()
    return ids and #ids == 1 and ids[1] == id and s and s:getUUID() == screen:getUUID()
end
local function members(screen,id)
    local result={}
    for _,w in ipairs(hs.window.visibleWindows()) do
        if eligible(w,screen,id) then result[#result+1]=w end
    end
    table.sort(result,function(a,b) return a:id()<b:id() end)
    return result
end
local function sig(ws)
    local result={}
    for _,w in ipairs(ws) do result[#result+1]=tostring(w:id()) end
    return table.concat(result,",")
end
local function layout(f,n)
    if type(n)~="number" or n%1~=0 or n<1 or n>12 then return nil end
    local result={}
    local rows=n<=3 and 1 or (n<=8 and 2 or 3)
    local gap=8
    for r=0,rows-1 do
        local c=math.floor(n/rows)+(r<n%rows and 1 or 0)
        local width=(f.w-gap*(c+1))/c
        local height=(f.h-gap*(rows+1))/rows
        if width<480 or height<300 then return nil end
        for j=0,c-1 do
            result[#result+1]=hs.geometry.rect(f.x+gap+j*(width+gap),f.y+gap+r*(height+gap),width,height)
        end
    end
    return result
end
local function near(a,b)
    return math.abs(a.x-b.x)<=12 and math.abs(a.y-b.y)<=12 and math.abs(a.w-b.w)<=12 and math.abs(a.h-b.h)<=12
end
function M.arrange(screen,id,force)
    if not permitted() or not active(screen,id) then return "blocked: permission or active Space" end
    local ws=members(screen,id)
    local k=screen:getUUID()..":"..tostring(id)
    local counts={}
    for _,w in ipairs(ws) do local a=w:application():name();counts[a]=(counts[a] or 0)+1 end
    census[k]={space=id,count=#ws,apps=counts,observedAt=os.time(),display=screen:name()}
    local frame=screen:frame()
    local signature=sig(ws)..":"..tostring(frame)
    if not force and last[k]==signature then return "unchanged" end
    -- Two consistent observations, not a transient switch/create event.
    if not force and stable[k]~=signature then stable[k]=signature;return "waiting for stable membership" end
    local targets=layout(frame,#ws)
    if not targets then last[k]=signature;return "skipped: no windows, >12 windows, or small display" end
    -- Do not retry a failed automatic layout on every focus event. Manual retry or membership change only.
    last[k]=signature
    local before,touched={},{}
    for i,w in ipairs(ws) do before[i]=w:frame() end
    local function rollback()
        for _,i in ipairs(touched) do
            if permitted() and active(screen,id) and eligible(ws[i],screen,id) then
                pcall(function() ws[i]:setFrame(before[i],0) end)
            end
        end
    end
    for i,w in ipairs(ws) do
        if not permitted() or not active(screen,id) or not eligible(w,screen,id) then
            rollback();return "blocked: membership changed"
        end
        if not near(w:frame(),targets[i]) then
            touched[#touched+1]=i
            if not pcall(function() w:setFrame(targets[i],0) end) then
                rollback();return "failed: frame update"
            end
        end
    end
    for i,w in ipairs(ws) do
        if not permitted() or not active(screen,id) or not eligible(w,screen,id) or not near(w:frame(),targets[i]) then
            rollback();return "failed: frame verification"
        end
    end
    last[k]=signature
    return "arranged "..#ws.." windows on "..(names[tostring(id)] or tostring(id))
end
function M.preserve(screen,id)
    local k=screen:getUUID()..":"..tostring(id)
    local signature=sig(members(screen,id))..":"..tostring(screen:frame())
    last[k]=signature;stable[k]=signature
end
local function autoFor(screen,id)
    local setting=autos[tostring(id)]
    if type(setting)=="boolean" then return setting end
    return autoDisplays[screen:getUUID()]==true
end
local function title()
    local screen,id=selected()
    if menu then
        local name=id and names[tostring(id)]
        menu:setTitle(name and ("Dvir: "..name) or "Dvir Spaces")
        menu:setTooltip(id and ("Project: "..(name or ("Desktop "..id))) or "Project desktop controls")
    end
end
local schedule
local function knownDesktop(screen,id)
    if not screen or not permitted() or not watcher then return false end
    for _,v in ipairs(spaces.spacesForScreen(screen) or {}) do
        if v==id and spaces.spaceType(v)=="user" then return true end
    end
    return false
end
function M.renameDesktop(screen,id,name)
    if not knownDesktop(screen,id) or type(name)~="string" or #name>100 or name:find("%c") then return "Invalid desktop or name" end
    names[tostring(id)]=name~="" and name or nil
    hs.settings.set(key,names)
    title()
    return "Desktop name saved"
end
function M.setDesktopAuto(screen,id,on)
    if not knownDesktop(screen,id) or not active(screen,id) or type(on)~="boolean" then return "Desktop not active" end
    if on then enabled=true end
    autos[tostring(id)]=on
    hs.settings.set(autoKey,autos)
    last[screen:getUUID()..":"..tostring(id)]=nil
    schedule()
    return on and "Automatic arrangement enabled" or "Automatic arrangement disabled"
end
local function refresh()
    local a=spaces.activeSpaces() or {}
    if permitted() and enabled and spaces.screensHaveSeparateSpaces() then
        for _,s in ipairs(hs.screen.allScreens()) do
            local id=a[s:getUUID()]
            -- All user Spaces on the explicitly configured work display; per-Space override.
            if id and autoFor(s,id) and spaces.spaceType(id)=="user" then
                if previous[s:getUUID()]~=id then stable[s:getUUID()..":"..tostring(id)]=nil end
                previous[s:getUUID()]=id
                local ok,result=pcall(M.arrange,s,id,false)
                lastResult=ok and result or "failed: layout exception"
                if lastResult=="waiting for stable membership" then schedule() end
            end
        end
    end
    title()
end
schedule=function()
    if pending then pending:stop() end
    pending=hs.timer.doAfter(1.0,refresh)
end
function M.status()
    return {running=watcher~=nil,accessibility=hs.accessibilityState(),legacyReleased=released,
            autoTile=enabled,names=names,autoDesktops=autos,autoDisplays=autoDisplays,lastResult=lastResult,census=census,profiles=profiles.status(),switchHotkey=switchHotkey~=nil,menu=menu~=nil,menuFrame=menu and tostring(menu:frame()),menuHotkey=menuHotkey~=nil}
end
function M.stop()
    if pending then pending:stop();pending=nil end
    if watcher then watcher:stop();watcher=nil end
    if screenWatcher then screenWatcher:stop();screenWatcher=nil end
    if filter then filter:unsubscribeAll();filter=nil end
    if menuHotkey then menuHotkey:delete();menuHotkey=nil end
    if switchHotkey then switchHotkey:delete();switchHotkey=nil end
    if menu then menu:delete();menu=nil end
    last={};previous={};stable={};enabled=false
end
function M.start(opts)
    if watcher then return M end
    opts=opts or {}
    released=opts.legacyReleased==true
    enabled=opts.autoTile==true
    autoDisplays=opts.autoDisplays or {}
    menu=hs.menubar.new()
    if menu then menu:setMenu(function()
        local s,id=selected()
        if not s then return {{title="No ordinary active desktop",disabled=true}} end
        local sid=tostring(id)
        return {
            {title="Project: "..(names[sid] or "(unnamed)"),disabled=true},
            {title="Rename current project desktop...",fn=function()
                local button,value=hs.dialog.textPrompt("Rename project desktop","Project name for the menu and Mission Control overlay.",names[sid] or "","Save","Cancel")
                if button=="Save" and active(s,id) and type(value)=="string" and #value<=100 then
                    names[sid]=value~="" and value or nil
                    if not names[sid] then autos[sid]=nil end
                    hs.settings.set(key,names);hs.settings.set(autoKey,autos);title()
                end
            end},
            {title="Accessibility: "..(hs.accessibilityState() and "granted" or "required"),disabled=true},
            {title="Find project / desktop...",fn=function() hs.timer.doAfter(0.15,profiles.choose) end},
            {title="Save current window layout",disabled=not permitted(),fn=function() hs.alert.show(profiles.save(M,s,id)) end},
            {title="Restore saved window layout",disabled=not permitted(),fn=function() hs.alert.show(profiles.restore(M,s,id)) end},
            {title="Recover layout from any saved project...",disabled=not permitted(),fn=function() hs.timer.doAfter(0.15,function() profiles.recover(M,s,id,false) end) end},
            {title="Open missing apps from saved project...",disabled=not permitted(),fn=function() hs.timer.doAfter(0.15,function() profiles.recover(M,s,id,true) end) end},
            {title="Arrange this desktop now",disabled=not permitted(),fn=function() lastResult=M.arrange(s,id,true);hs.alert.show(lastResult) end},
            {title="Auto-arrange this desktop",checked=enabled and autoFor(s,id),disabled=not permitted(),fn=function()
                if permitted() and active(s,id) then
                    if not enabled then enabled=true end
                    autos[sid]=not autoFor(s,id);hs.settings.set(autoKey,autos);last[s:getUUID()..":"..sid]=nil;schedule()
                end
            end},
            {title="Window census (last observed)",menu=(function()
                local out={}
                local activeMap=spaces.activeSpaces() or {}
                for _,scr in ipairs(hs.screen.allScreens()) do
                    for _,sid2 in ipairs(spaces.spacesForScreen(scr) or {}) do
                        if spaces.spaceType(sid2)=="user" then
                            local entry=census[scr:getUUID()..":"..tostring(sid2)]
                            local count=entry and tostring(entry.count) or "not observed"
                            out[#out+1]={title=(names[tostring(sid2)] or ("Space "..sid2)).." - "..count..(activeMap[scr:getUUID()]==sid2 and " (active)" or " (last seen)"),disabled=true}
                        end
                    end
                end
                return out
            end)()},
            {title="Last result: "..lastResult,disabled=true},
            {title="Stop Project Spaces",fn=M.stop}
        }
    end) end
    -- Four modifiers are invariant to Command/Control remaps; physical ANSI D keycode.
    local mods={"ctrl","cmd","alt","shift"}
    if menu and opts.menuHotkey==true and hs.hotkey.assignable(mods,2) then
        menuHotkey=hs.hotkey.bind(mods,2,function() menu:popupMenu(hs.mouse.absolutePosition()) end)
    end
    if opts.menuHotkey==true and hs.hotkey.assignable(mods,35) then
        switchHotkey=hs.hotkey.bind(mods,35,profiles.choose)
    end
    watcher=spaces.watcher.new(schedule):start()
    screenWatcher=hs.screen.watcher.new(function()
        -- A changed display geometry or hotplug requires a new verified layout.
        last={};previous={};stable={};schedule()
    end):start()
    local wf=hs.window.filter
    filter=wf.new()
    filter:subscribe({wf.windowCreated,wf.windowDestroyed,wf.windowInCurrentSpace,wf.windowNotInCurrentSpace,wf.windowMinimized,wf.windowUnminimized},schedule)
    title()
    schedule()
    return M
end
M.layout=layout
M.members=members
M.active=active
M.eligible=eligible
return M
