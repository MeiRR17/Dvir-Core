-- Local workspace snapshots and searchable desktop switcher. No launching or moving windows between Spaces.
local M={}
local storeKey="dvir.projectSpaces.snapshots.v1"
local namesKey="dvir.projectSpaces.names.v1"
local saltKey="dvir.projectSpaces.snapshotSalt.v1"
local function salt()
    local s=hs.settings.get(saltKey)
    if not s then s=hs.host.uuid();hs.settings.set(saltKey,s) end
    return s
end
local function fingerprint(w)
    local app=w:application()
    local title=w:title()
    local bundle=app and app:bundleID()
    if not bundle or type(title)~="string" or title=="" then return nil end
    return hs.hash.SHA256(salt().."\0"..bundle.."\0"..title)
end
local function key(s,id) return s:getUUID()..":"..tostring(id) end
local function boot()
    local v,ok=hs.execute("/usr/sbin/sysctl -n kern.bootsessionuuid")
    if ok and type(v)=="string" and v:match("^%x+%-%x+%-%x+%-%x+%-%x+%s*$") then return hs.hash.SHA256(v) end
end
local function runtime(w)
    return tostring(w:application():pid())..":"..tostring(w:id())
end
local function number(n) return type(n)=="number" and n==n and math.abs(n)<100000 end
local function relative(r,f)
    return {(r.x-f.x)/f.w,(r.y-f.y)/f.h,r.w/f.w,r.h/f.h}
end
function M.validRect(r)
    return type(r)=="table" and #r==4 and number(r[1]) and number(r[2]) and number(r[3]) and number(r[4])
        and r[1]>=-0.002 and r[2]>=-0.002 and r[3]>0 and r[4]>0 and r[1]+r[3]<=1.002 and r[2]+r[4]<=1.002
end
function M.match(saved,current,sameBoot)
    if #saved==0 or #saved~=#current then return nil,"window count changed" end
    local lookup,seen={},{}
    local function identity(w)
        if type(w.fingerprint)~="string" then return nil end
        if sameBoot then
            if type(w.runtime)~="string" then return nil end
            return w.runtime..":"..w.fingerprint
        end
        return w.fingerprint
    end
    for _,w in ipairs(current) do
        local k=identity(w)
        if not k or lookup[k] then return nil,"ambiguous or unnamed window" end
        lookup[k]=w
    end
    local result={}
    for _,w in ipairs(saved) do
        local k=identity(w)
        if not k or seen[k] or not lookup[k] or not M.validRect(w.rect) then
            return nil,"window identities or geometry changed"
        end
        seen[k]=true
        result[#result+1]={window=lookup[k].window,rect=w.rect}
    end
    return result
end
local function allowed(m,s,id)
    return hs.accessibilityState() and not require("dvir_mission_labels").isOpen() and m.active(s,id)
end
function M.save(m,s,id)
    if not allowed(m,s,id) then return "Blocked: desktop not active" end
    local ws=m.members(s,id)
    if #ws==0 or #ws>64 then return "No eligible windows or too many windows" end
    local f=s:frame()
    local saved,seen={},{}
    local bootID=boot()
    for _,w in ipairs(ws) do
        local fp=fingerprint(w)
        local r=relative(w:frame(),f)
        local rid=runtime(w)
        local identity=bootID and rid or fp
        if not fp or not identity or seen[identity] or not M.validRect(r) then return "Not saved: ambiguous window or window outside work area" end
        seen[identity]=true
        saved[#saved+1]={fingerprint=fp,runtime=rid,rect=r}
    end
    if not allowed(m,s,id) then return "Blocked: desktop changed" end
    local snapshots=hs.settings.get(storeKey) or {}
    snapshots[key(s,id)]={windows=saved,at=os.time(),boot=bootID}
    hs.settings.set(storeKey,snapshots)
    m.preserve(s,id)
    return "Saved layout of "..#saved.." windows"
end
function M.restore(m,s,id)
    if not allowed(m,s,id) then return "Blocked: desktop not active" end
    local saved=(hs.settings.get(storeKey) or {})[key(s,id)]
    if not saved then return "No saved layout for this desktop" end
    local current={}
    for _,w in ipairs(m.members(s,id)) do current[#current+1]={fingerprint=fingerprint(w),runtime=runtime(w),window=w} end
    local nowBoot=boot()
    local matched,why=M.match(saved.windows,current,nowBoot~=nil and saved.boot==nowBoot)
    if not matched then return "Not restored: "..why end
    local f=s:frame()
    local before,touched,targets={},{},{}
    for i,v in ipairs(matched) do
        local r=v.rect
        targets[i]=hs.geometry.rect(f.x+r[1]*f.w,f.y+r[2]*f.h,r[3]*f.w,r[4]*f.h)
        before[i]=v.window:frame()
    end
    local function near(a,b)
        return math.abs(a.x-b.x)<=12 and math.abs(a.y-b.y)<=12 and math.abs(a.w-b.w)<=12 and math.abs(a.h-b.h)<=12
    end
    local function rollback()
        for _,i in ipairs(touched) do
            local w=matched[i].window
            if allowed(m,s,id) and m.eligible(w,s,id) then pcall(function() w:setFrame(before[i],0) end) end
        end
    end
    for i,v in ipairs(matched) do
        if not allowed(m,s,id) or not m.eligible(v.window,s,id) then rollback();return "Restore stopped: desktop changed" end
        if not near(v.window:frame(),targets[i]) then
            touched[#touched+1]=i
            if not pcall(function() v.window:setFrame(targets[i],0) end) then rollback();return "Restore failed" end
        end
    end
    for i,v in ipairs(matched) do
        if not allowed(m,s,id) or not m.eligible(v.window,s,id) or not near(v.window:frame(),targets[i]) then
            rollback();return "Restore not verified; rollback attempted"
        end
    end
    m.preserve(s,id)
    return "Restored "..#matched.." windows"
end
function M.choices()
    local names=hs.settings.get(namesKey) or {}
    local result={}
    for _,s in ipairs(hs.screen.allScreens()) do
        local ordinal=0
        for _,id in ipairs(hs.spaces.spacesForScreen(s) or {}) do
            if hs.spaces.spaceType(id)=="user" then
                ordinal=ordinal+1
                result[#result+1]={text=names[tostring(id)] or ("Desktop "..ordinal),subText=s:name().." • Desktop "..ordinal,spaceID=id,display=s:getUUID()}
            end
        end
    end
    return result
end
function M.switch(choice)
    if not choice or not hs.accessibilityState() or require("dvir_mission_labels").isOpen() then return false end
    for _,c in ipairs(M.choices()) do
        if c.spaceID==choice.spaceID and c.display==choice.display then
            return hs.spaces.gotoSpace(c.spaceID)
        end
    end
    return false
end
function M.choose()
    if M.chooser and M.chooser:isVisible() then M.chooser:hide();return end
    M.chooser=hs.chooser.new(function(choice)
        if choice then hs.timer.doAfter(0.15,function() if not M.switch(choice) then hs.alert.show("Desktop unavailable") end end) end
    end)
    M.chooser:placeholderText("Find project or desktop")
    M.chooser:searchSubText(true)
    M.chooser:choices(M.choices())
    M.chooser:show()
end
function M.status()
    local out={}
    for k,v in pairs(hs.settings.get(storeKey) or {}) do out[k]={count=#v.windows,at=v.at} end
    return {snapshots=out,choices=#M.choices()}
end
return M
