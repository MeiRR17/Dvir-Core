-- Mission Control labels, derived from the live Dock AX tree. No injection.
-- Draw only when exact screen, Space count, order and visible button frame agree.
local M={labels={},lastError=nil,visible=0,open=false}
local key="dvir.projectSpaces.names.v1"
local function group()
    local app=hs.application.get("com.apple.dock")
    if not app then return nil end
    local ax=hs.axuielement.applicationElement(app)
    for _,c in ipairs(ax:attributeValue("AXChildren") or {}) do
        if c:attributeValue("AXIdentifier")=="mc" then return c end
    end
end
function M.isOpen() return group()~=nil end
local function lists(e,out,depth)
    if depth>9 then return end
    if e:attributeValue("AXIdentifier")=="mc.spaces.list" then out[#out+1]=e;return end
    for _,c in ipairs(e:attributeValue("AXChildren") or {}) do lists(c,out,depth+1) end
end
local function screenFor(f)
    if type(f)~="table" or not f.w or not f.h or f.w<=0 or f.h<=0 then return nil end
    local matches={}
    for _,s in ipairs(hs.screen.allScreens()) do
        local r=s:fullFrame()
        if math.abs(f.x-r.x)<=4 and math.abs(f.y-r.y)<=4 and math.abs(f.w-r.w)<=4 then matches[#matches+1]=s end
    end
    return #matches==1 and matches[1] or nil
end
function M.plan(root)
    local out={}
    if not root or not hs.spaces.screensHaveSeparateSpaces() then return out end
    local names=hs.settings.get(key) or {}
    local ls={};lists(root,ls,0)
    for _,list in ipairs(ls) do
        local s=screenFor(list:attributeValue("AXFrame"))
        if s then
            local ids=hs.spaces.spacesForScreen(s) or {}
            local children={}
            for _,c in ipairs(list:attributeValue("AXChildren") or {}) do
                if c:attributeValue("AXRole")=="AXButton" then children[#children+1]=c end
            end
            -- Never infer labels when the native strip and known Spaces disagree.
            if #children==#ids and #ids>0 then
                local r=s:fullFrame()
                local lastX=-math.huge
                local candidate={}
                local good=true
                for i,c in ipairs(children) do
                    local t=c:attributeValue("AXTitle")
                    local f=c:attributeValue("AXFrame")
                    if not f or not f.x or not f.y or not f.w or not f.h or f.x<=lastX then good=false;break end
                    lastX=f.x
                    local name=names[tostring(ids[i])]
                    if hs.spaces.spaceType(ids[i])=="user" and (type(t)~="string" or not t:match("^Desktop %d+$")) then good=false;break end
                    if type(name)=="string" and name~="" and hs.spaces.spaceType(ids[i])=="user" and f.w>0 and f.h>0 then
                        -- Sequoia's compact strip reports buttons 32 px above its
                        -- screen origin, even though the list itself is on-screen.
                        -- Preserve the measured horizontal center; center in the strip
                        -- only for this exact observed compact geometry.
                        local strip=list:attributeValue("AXFrame")
                        local y=f.y
                        if y<r.y and math.abs(y-(r.y-32))<=2 and f.h==24 and strip.h>=24 and strip.h<=72 then
                            y=strip.y+(strip.h-24)/2
                        end
                        if y>=r.y and y+f.h<=r.y+r.h and f.x>=r.x and f.x+f.w<=r.x+r.w then
                            local width=math.min(200,math.max(80,f.w+12))
                            local x=math.max(r.x,math.min(r.x+r.w-width,f.x+f.w/2-width/2))
                            candidate[#candidate+1]={id=tostring(ids[i]),name=name,frame={x=x,y=y,w=width,h=math.max(24,f.h)}}
                        end
                    end
                end
                if good then for _,v in ipairs(candidate) do out[#out+1]=v end end
            end
        end
    end
    return out
end
local function clear()
    for _,v in pairs(M.labels) do v.canvas:delete() end
    M.labels={};M.visible=0
end
local function render(plan)
    local seen={}
    for _,v in ipairs(plan) do
        seen[v.id]=true
        local signature=v.name..":"..hs.inspect(v.frame)
        local old=M.labels[v.id]
        if not old or old.signature~=signature then
            if old then old.canvas:delete() end
            local c=hs.canvas.new(v.frame)
            c:behavior({"canJoinAllSpaces","stationary","ignoresCycle"})
            c:level("screenSaver")
            c:clickActivating(false)
            c:canvasMouseEvents(false,false,false,false)
            c:appendElements({type="rectangle",action="fill",fillColor={red=0.10,green=0.13,blue=0.18,alpha=0.97},roundedRectRadii={xRadius=6,yRadius=6}},
            {type="text",text=v.name,textSize=13,textColor={white=1},textAlignment="center",frame={x=2,y=3,w=v.frame.w-4,h=v.frame.h-4}})
            c:show()
            M.labels[v.id]={canvas=c,signature=signature,name=v.name,frame=v.frame}
        end
    end
    for id,v in pairs(M.labels) do if not seen[id] then v.canvas:delete();M.labels[id]=nil end end
    M.visible=#plan
end
function M.tick()
    if not hs.accessibilityState() then clear();M.open=false;return end
    local ok,err=pcall(function()
        local root=group();M.open=root~=nil
        if root then render(M.plan(root)) else clear() end
    end)
    if not ok then clear();M.lastError=tostring(err) else M.lastError=nil end
end
function M.status()
    local items={}
    for id,v in pairs(M.labels) do items[id]={name=v.name,frame=v.frame,showing=v.canvas:isShowing()} end
    return {running=M.timer~=nil,open=M.open,visible=M.visible,lastError=M.lastError,labels=items}
end
function M.start()
    if not M.timer then M.timer=hs.timer.doEvery(0.5,M.tick) end
    return M
end
function M.stop()
    if M.timer then M.timer:stop();M.timer=nil end
    clear()
end
return M
