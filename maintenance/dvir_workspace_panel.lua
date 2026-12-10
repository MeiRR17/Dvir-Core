-- Local graphical workspace manager, no web service or browser injection.
local M={}
local namesKey="dvir.projectSpaces.names.v1"
local linksKey="dvir.projectSpaces.chatProjects.v1"
local autosKey="dvir.projectSpaces.auto.v2"
local homeKey="dvir.projectSpaces.controlCenter.v1"
local repoKey="dvir.projectSpaces.githubRepos.v1"
local function profiles() return require("dvir_workspace_profiles") end
local function manager() return dvirProjectSpaces end
function M.projectURL(value)
    if type(value)~="string" or #value>200 then return nil end
    local id=value:match("^https://chatgpt%.com/g/(g%-p%-[%w%-]+)/project/?$") or value:match("^https://chatgpt%.com/g/(g%-p%-[%w%-]+)/?$")
    if not id or #id<12 or #id>124 then return nil end
    return "https://chatgpt.com/g/"..id.."/project"
end
local function locate(display,id)
    if type(display)~="string" or type(id)~="number" then return end
    for _,s in ipairs(hs.screen.allScreens()) do
        if s:getUUID()==display then
            for _,v in ipairs(hs.spaces.spacesForScreen(s) or {}) do
                if v==id and hs.spaces.spaceType(v)=="user" then return s end
            end
        end
    end
end
local function k(display,id) return display..":"..tostring(id) end
function M.repoURL(value)
    if type(value)~="string" or #value>200 then return nil end
    local a,b=value:match("^https://github%.com/([%w%-]+)/([%w_.%-]+)/?$")
    if not a then a,b=value:match("^([%w%-]+)/([%w_.%-]+)$") end
    if not a or b=="." or b==".." then return nil end
    return "https://github.com/"..a.."/"..b
end
local function home()
    local h=hs.settings.get(homeKey)
    if type(h)~="table" then return nil end
    local s=locate(h.display,h.id)
    if s then return s,h.id end
end
function M.pin()
    if not M.view or not M.view:isVisible() or not hs.accessibilityState() then return "not visible" end
    if require("dvir_mission_labels").isOpen() then return "Mission Control open" end
    local s,id=home()
    if not s then return "Management desktop unavailable" end
    local w=M.view:hswindow()
    if not w or not w:id() then return "Window unavailable" end
    local ids=hs.spaces.windowSpaces(w)
    if type(ids)~="table" or #ids~=1 then return "Ambiguous panel membership" end
    if ids[1]==id then return "Pinned" end
    -- Cross-display movement must first put the panel on the target display.
    -- Only move its own window and only while the target desktop is active.
    local current=w:screen()
    if current and current:getUUID()~=s:getUUID() then
        if hs.spaces.activeSpaces()[s:getUUID()]~=id then return "Waiting for Control Center display" end
        local f=s:frame();local r=w:frame()
        local width=math.min(r.w,f.w-48);local height=math.min(r.h,f.h-48)
        w:setFrame(hs.geometry.rect(f.x+(f.w-width)/2,f.y+(f.h-height)/2,width,height),0)
        return "Panel repositioned; awaiting verification"
    end
    local ok,err=hs.spaces.moveWindowToSpace(w:id(),id)
    if not ok then return "Pin failed: "..tostring(err) end
    local after=hs.spaces.windowSpaces(w)
    return after and #after==1 and after[1]==id and "Returned to Control Center" or "Move awaiting verification"
end
function M.setHome(display,id)
    if not locate(display,id) then return false end
    hs.settings.set(homeKey,{display=display,id=id})
    return true
end
function M.catalog()
    local file=io.open(os.getenv("HOME").."/.local/share/dvir-workspaces/catalog.json","rb")
    if not file then return {},false end
    local data=file:read(262145);file:close()
    if not data or #data>262144 then return {},false end
    local ok,doc=pcall(hs.json.decode,data)
    if not ok or type(doc)~="table" or doc.version~=1 or type(doc.observedAt)~="number" or
       doc.observedAt>os.time()+30 or os.time()-doc.observedAt>600 or type(doc.projects)~="table" or #doc.projects>250 then return {},false end
    local out,seen={},{}
    for _,r in ipairs(doc.projects) do
        if type(r)~="table" or type(r.id)~="string" or seen[r.id] or M.projectURL(r.url)~=r.url or
           r.url~="https://chatgpt.com/g/"..r.id.."/project" or type(r.label)~="string" or #r.label>400 or
           type(r.repository)~="string" or (r.repository~="" and not M.repoURL(r.repository)) then return {},false end
        seen[r.id]=true
        out[#out+1]={id=r.id,url=r.url,label=r.label,repository=r.repository,openTabs=r.openTabs}
    end
    return out,true
end
function M.localRepositories()
    local file=io.open(os.getenv("HOME").."/.local/share/dvir-workspaces/repositories.json","rb")
    if not file then return {} end
    local data=file:read(262145);file:close()
    if not data or #data>262144 then return {} end
    local ok,doc=pcall(hs.json.decode,data)
    if not ok or type(doc)~="table" or doc.version~=1 or type(doc.repositories)~="table" or #doc.repositories>1000 then return {} end
    local out={}
    for _,r in ipairs(doc.repositories) do
        if type(r)=="table" and M.repoURL(r.repository) then out[#out+1]=r.repository end
    end
    return out
end
function M.autoMatch(rows,catalog,localRepos)
    local byURL,byRepo,claimed,names={}, {}, {}, {}
    for _,value in ipairs(localRepos or {}) do
        local url=M.repoURL(value)
        if url then
            local name=url:match('/([^/]+)$'):lower()
            names[name]=names[name] or {}
            names[name][url:lower()]=url
        end
    end
    for _,r in ipairs(catalog) do
        byURL[r.url]=r
        local repo=M.repoURL(r.repository)
        if repo then
            local key=repo:lower()
            byRepo[key]=byRepo[key] or {}
            table.insert(byRepo[key],r)
        end
    end
    for _,row in ipairs(rows) do if row.link~="" then claimed[row.link]=(claimed[row.link] or 0)+1 end end
    local proposed,counts={},{}
    for i,row in ipairs(rows) do
        if not row.controlCenter and row.link=="" then
            local repo=M.repoURL(row.repo)
            if not repo and type(row.name)=="string" and row.name~="" then
                local count=0
                for _,v in pairs(names[row.name:lower()] or {}) do count=count+1;repo=v end
                if count~=1 then repo=nil end
            end
            local candidates=repo and byRepo[repo:lower()] or nil
            if candidates and #candidates==1 and not claimed[candidates[1].url] then
                proposed[i]=candidates[1];counts[candidates[1].url]=(counts[candidates[1].url] or 0)+1
            end
        end
    end
    local out={}
    for i,row in ipairs(rows) do
        local r=row.link~="" and claimed[row.link]==1 and byURL[row.link] or nil
        if not r and proposed[i] and counts[proposed[i].url]==1 then r=proposed[i] end
        if r and not row.controlCenter then
            local repo=M.repoURL(r.repository)
            local existing=M.repoURL(row.repo)
            if row.repo=="" or not repo or (existing and existing:lower()==repo:lower()) then
                out[#out+1]={display=row.display,id=row.id,url=r.url,repo=repo or "",label=r.label}
            end
        end
    end
    return out
end
function M.state()
    local status=manager().status()
    local catalog,connected=M.catalog()
    local links=hs.settings.get(linksKey) or {}
    local repos=hs.settings.get(repoKey) or {}
    local center=hs.settings.get(homeKey) or {}
    local active=hs.spaces.activeSpaces() or {}
    local rows={}
    for _,c in ipairs(profiles().choices()) do
        local key=k(c.display,c.spaceID)
        local census=status.census[key]
        local name=(hs.settings.get(namesKey) or {})[tostring(c.spaceID)]
        local auto=status.autoDesktops[tostring(c.spaceID)]
        if auto==nil then auto=status.autoDisplays[c.display]==true end
        rows[#rows+1]={id=c.spaceID,display=c.display,label=c.text,subtitle=c.subText,name=name or "",active=active[c.display]==c.spaceID,
            count=census and census.count or nil,apps=census and census.apps or {},observed=census and census.observedAt or nil,
            automatic=auto,link=links[key] or "",repo=repos[key] or "",controlCenter=center.id==c.spaceID and center.display==c.display,saved=status.profiles.snapshots[key]~=nil,checkpoint=(status.profiles.autoSnapshots or {})[key]}
    end
    if connected then
        local changed=false
        local matches=M.autoMatch(rows,catalog,M.localRepositories())
        for _,match in ipairs(matches) do
            local key=k(match.display,match.id)
            for _,row in ipairs(rows) do
                if row.id==match.id and row.display==match.display then
                    if row.link=="" then row.link=match.url;links[key]=match.url;changed=true end
                    if row.repo=="" and match.repo~="" then row.repo=match.repo;repos[key]=match.repo;changed=true end
                    row.verified=true
                end
            end
        end
        if changed then hs.settings.set(linksKey,links);hs.settings.set(repoKey,repos) end
    end
    return {rows=rows,running=status.running,access=status.accessibility,recovery=status.profiles.recoveryProfiles or 0,catalog=catalog,catalogConnected=connected,localRepositoryCount=#M.localRepositories(),repositories=M.localRepositories()}
end
local checkpointState={}
function M.checkpoint()
    local m=manager()
    if not m.status().running or not hs.accessibilityState() or require("dvir_mission_labels").isOpen() then checkpointState={};return end
    local active=hs.spaces.activeSpaces() or {}
    local observed={}
    for _,screen in ipairs(hs.screen.allScreens()) do
        local id=active[screen:getUUID()]
        if id and m.active(screen,id) then
            local key=k(screen:getUUID(),id)
            observed[key]=true
            local ws=m.members(screen,id)
            local pieces={}
            for _,w in ipairs(ws) do
                local r=w:frame()
                pieces[#pieces+1]=tostring(w:id())..":"..tostring(r)
            end
            local signature=table.concat(pieces,"|")..":"..tostring(screen:frame())
            local old=checkpointState[key]
            if not old or old.signature~=signature then
                checkpointState[key]={signature=signature,seenAt=os.time()}
            elseif not old.attempted and os.time()-old.seenAt>=10 and #ws>0 then
                old.attempted=true
                old.result=profiles().save(m,screen,id,true)
            end
        end
    end
    for key in pairs(checkpointState) do if not observed[key] then checkpointState[key]=nil end end
end
local function push(message)
    if not M.view then return end
    local data=hs.json.encode({state=M.state(),message=message or ""})
    M.view:evaluateJavaScript("window.render("..data..")")
end
function M.perform(body)
    if type(body)~="table" then return "Invalid request" end
    local action=body.action
    if action=="refresh" then return "" end
    local s=locate(body.display,body.id)
    if not s then return "Desktop no longer exists; refresh" end
    local id=body.id
    local key=k(body.display,id)
    if action=="rename" then
        local name=body.value
        if type(name)~="string" or #name>100 or name:find("%c") then return "Invalid project name" end
        name=name:match("^%s*(.-)%s*$")
        if not manager().renameDesktop then return "Manager unavailable" end
        return manager().renameDesktop(s,id,name)
    elseif action=="link" then
        local value=body.value
        if type(value)~="string" then return "Invalid link" end
        local url=value=="" and "" or M.projectURL(value)
        if not url then return "Paste an exact ChatGPT project URL (not a conversation)" end
        local links=hs.settings.get(linksKey) or {}
        links[key]=url~="" and url or nil
        hs.settings.set(linksKey,links)
        return "Project link saved locally"
    elseif action=="repo" then
        local value=body.value
        if type(value)~="string" then return "Invalid repository" end
        local url=value=="" and "" or M.repoURL(value)
        if not url then return "Enter a GitHub owner/repository or repository URL" end
        local repos=hs.settings.get(repoKey) or {}
        repos[key]=url~="" and url or nil
        hs.settings.set(repoKey,repos)
        return "Repository link saved locally"
    elseif action=="openRepo" then
        local url=M.repoURL((hs.settings.get(repoKey) or {})[key])
        if not url then return "Link a repository first" end
        return hs.urlevent.openURL(url) and "Repository requested in default browser" or "Could not open repository"
    elseif action=="selectDetected" then
        local catalog,connected=M.catalog()
        if not connected then return "AutoPilot catalog is not fresh" end
        local match
        for _,r in ipairs(catalog) do if r.id==body.value then match=r end end
        if not match then return "Project not found in catalog" end
        local links=hs.settings.get(linksKey) or {}
        local repos=hs.settings.get(repoKey) or {}
        for existing,url in pairs(links) do if existing~=key and url==match.url then return "Project already linked to another desktop" end end
        links[key]=match.url
        if not repos[key] and match.repository~="" then repos[key]=M.repoURL(match.repository) end
        hs.settings.set(linksKey,links);hs.settings.set(repoKey,repos)
        return "Detected project linked locally"
    elseif action=="openProject" then
        local url=M.projectURL((hs.settings.get(linksKey) or {})[key])
        if not url then return "Link a ChatGPT project first" end
        if not manager().active(s,id) then return "Switch to this desktop first" end
        return hs.urlevent.openURL(url) and "Project page requested in default browser" or "Could not open project"
    elseif action=="switch" or action=="openWorkspace" then
        if M.view then M.view:hide() end
        if manager().active(s,id) then return "Workspace active" end
        return profiles().switch({display=body.display,spaceID=id}) and "Opening workspace" or "Cannot switch"
    end
    if not manager().active(s,id) then return "Switch to this desktop first" end
    if action=="arrange" then return manager().arrange(s,id,true)
    elseif action=="save" then return profiles().save(manager(),s,id)
    elseif action=="restore" then return profiles().restore(manager(),s,id)
    elseif action=="auto" then return manager().setDesktopAuto(s,id,body.value==true)
    end
    return "Unknown action"
end
local HTML=[==[<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; base-uri 'none'">
<style>
:root{color-scheme:dark;--bg:#111418;--panel:#1b2028;--border:#303944;--fg:#edf1f6;--muted:#a0adbd;--blue:#b9d6fc;--green:#83c7a2}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px -apple-system,BlinkMacSystemFont,sans-serif}header{padding:28px 30px 22px;border-bottom:1px solid var(--border);background:#161b22;display:flex;justify-content:space-between;align-items:center;gap:20px}h1{font-size:27px;letter-spacing:-.7px;margin:0 0 7px}h2{font-size:18px;margin:0 0 8px}p{margin:0;color:var(--muted)}button{font:inherit;border:1px solid #384657;background:#283342;color:var(--fg);border-radius:9px;padding:9px 14px;cursor:pointer}button:hover{background:#35475e}.primary{background:#c1d8f9;color:#15253c;border:0;font-weight:600}.main{padding:24px 30px}.sectionhead{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px}.count{font-size:12px;color:var(--muted)}.cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.card{min-width:0;border:1px solid var(--border);background:var(--panel);border-radius:14px;padding:20px}.active{border-color:#779aca}.head{display:flex;justify-content:space-between;align-items:center;gap:10px}.head h2{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;cursor:text}.tag{font-size:11px;color:var(--blue);white-space:nowrap}.meta{font-size:12px;color:var(--muted);margin-top:8px}.details{display:flex;gap:12px;flex-wrap:wrap;margin:17px 0;color:var(--muted);font-size:12px}.indicator{display:inline-block;height:7px;width:7px;border-radius:50%;background:var(--green);margin-right:6px}.actions{display:flex;justify-content:space-between;align-items:center;gap:8px}.quiet{color:var(--muted);font-size:12px}.banner{margin-bottom:18px;padding:12px 15px;border:1px solid var(--border);border-radius:10px;background:#1a2028;display:flex;gap:12px;justify-content:space-between;align-items:center}.banner strong{font-size:13px}.banner p{font-size:12px;margin-top:4px}.status{padding:10px 30px;color:var(--blue);font-size:12px;min-height:32px}.edit{min-width:0;width:100%;background:#12161d;color:white;border:1px solid #7199ce;border-radius:6px;padding:6px;font:inherit}.catalog{margin-top:24px}.catalog summary{cursor:pointer;color:var(--muted)}.repos{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}.repo{font-size:12px;background:#222a35;padding:6px 9px;border-radius:6px}.pick{max-width:100%;width:100%;background:#11161c;color:white;border:1px solid var(--border);padding:8px;border-radius:7px;margin:8px 0}footer{padding:0 30px 22px;color:var(--muted);font-size:12px}@media(max-width:650px){.cards{grid-template-columns:1fr}header,.main{padding-left:18px;padding-right:18px}}
</style></head><body>
<header><div><h1>Dvir Workspaces</h1><p>Your projects. One place to work.</p></div><button id="refresh">Refresh</button></header>
<div id="status" class="status" role="status"></div>
<main class="main"><div class="banner" id="connection"></div><div class="sectionhead"><h2>Workspaces</h2><span id="count" class="count"></span></div><div id="cards" class="cards"></div><details class="catalog"><summary id="repositorySummary"></summary><div id="repositories" class="repos"></div></details></main>
<footer>Layouts are arranged automatically where enabled. Stable window positions are saved locally; recovery tools remain in the advanced menu.</footer>
<script>
const send=(action,row={},value)=>{const msg={action};if(row.id!==undefined){msg.display=row.display;msg.id=row.id}if(value!==undefined)msg.value=value;webkit.messageHandlers.workspace.postMessage(msg)};
const el=(tag,cls,txt)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(txt!==undefined)e.textContent=txt;return e};
const button=(text,fn,cls='')=>{const b=el('button',cls,text);b.onclick=fn;return b};
document.getElementById('refresh').onclick=()=>send('refresh');
window.render=({state,message})=>{
 document.getElementById('status').textContent=message||'';
 const connection=document.getElementById('connection');connection.replaceChildren();
 const summary=el('div');summary.append(el('strong','',state.catalogConnected?'AutoPilot connected':'AutoPilot connection pending'),el('p','',state.catalogConnected?'Project identities sync automatically':'Local workspaces remain available. ChatGPT project sync is not yet active.'));
 connection.append(summary,el('span','quiet',state.access?'Local manager online':'Accessibility required'));
 document.getElementById('count').textContent=state.rows.length+' desktops · '+state.rows.filter(r=>r.name).length+' named';
 const cards=document.getElementById('cards');cards.replaceChildren();
 for(const row of state.rows){
  const c=el('section','card'+(row.active?' active':''));const head=el('div','head');
  const heading=el('h2','',row.controlCenter&&!row.name?'Control Center':row.label);heading.title='Double-click to rename';heading.tabIndex=0;
  const edit=()=>{if(head.querySelector('input'))return;const inp=el('input','edit');inp.value=row.name||heading.textContent;inp.maxLength=100;heading.replaceWith(inp);inp.focus();inp.select();let done=false;const finish=save=>{if(done)return;done=true;if(save)send('rename',row,inp.value);else inp.replaceWith(heading)};inp.onkeydown=e=>{if(e.key==='Enter')finish(true);if(e.key==='Escape')finish(false)};inp.onblur=()=>finish(true)};
  heading.ondblclick=edit;heading.onkeydown=e=>{if(e.key==='Enter')edit()};head.append(heading,el('span','tag',row.controlCenter?'MANAGEMENT':row.active?'ACTIVE':'WORKSPACE'));c.append(head,el('p','meta',row.subtitle));
  const details=el('div','details');details.append(el('span','',row.count===undefined?'Windows not yet observed':row.count+' windows'),el('span','',row.automatic?'Auto layout':'Manual layout'),el('span','',row.checkpoint?'Saved automatically':row.saved?'Recovery saved':'Auto-save pending'));c.append(details);
  c.append(el('p','meta',row.controlCenter?'Central workspace management':row.repo?row.repo.replace('https://github.com/','')+(row.verified?' · ChatGPT linked':''):'Project discovery pending'));
  if(!row.controlCenter&&!row.verified&&Array.isArray(state.catalog)&&state.catalog.length){const pick=el('select','pick');const initial=el('option','','Resolve project association');initial.value='';pick.append(initial);for(const item of state.catalog){const o=el('option','',(item.label||item.id)+(item.repository?' · '+item.repository:''));o.value=item.id;if(item.url===row.link)o.selected=true;pick.append(o)}pick.onchange=()=>{if(pick.value)send('selectDetected',row,pick.value)};c.append(pick)}
  const actions=el('div','actions');actions.style.marginTop='18px';actions.append(el('span','quiet',row.active?'Current desktop':'Double-click name to edit'),button(row.controlCenter?'Open center':'Open workspace',()=>send('openWorkspace',row),'primary'));c.append(actions);cards.append(c)
 }
 document.getElementById('repositorySummary').textContent='Local repository inventory · '+state.localRepositoryCount+' unique repositories';
 const repos=document.getElementById('repositories');repos.replaceChildren();for(const name of state.repositories||[])repos.append(el('span','repo',name));
};
send('refresh');
</script></body></html>]==]
function M.show()
    local s,id=home()
    if s and hs.spaces.activeSpaces()[s:getUUID()]~=id then
        if require("dvir_mission_labels").isOpen() or not hs.spaces.gotoSpace(id) then return end
        if M.pendingShow then M.pendingShow:stop() end
        M.pendingShow=hs.timer.doAfter(0.8,function() if hs.spaces.activeSpaces()[s:getUUID()]==id then M.show() end end)
        return
    end
    if M.view then M.view:show():bringToFront(false);M.pin();push();return end
    M.controller=hs.webview.usercontent.new("workspace"):setCallback(function(message)
        local body=message.body or message
        local ok,result=pcall(M.perform,body)
        push(ok and result or "Action failed")
    end)
    local f=(s or hs.screen.mainScreen()):frame()
    local w=math.min(1080,f.w-48);local h=math.min(780,f.h-48)
    M.view=hs.webview.new({x=f.x+(f.w-w)/2,y=f.y+(f.h-h)/2,w=w,h=h},{privateBrowsing=true},M.controller)
    M.view:windowStyle({"titled","closable","resizable","miniaturizable"}):windowTitle("Dvir Workspaces"):allowTextEntry(true):allowNewWindows(false):deleteOnClose(false)
    M.view:policyCallback(function(action,_,details)
        if action=="navigationAction" then
            local u=details.request and (details.request.URL or details.request.url)
            if type(u)=="table" then u=u.url end
            return u=="about:blank"
        end
        return action=="navigationResponse"
    end)
    M.view:html(HTML):show():bringToFront(false)
    M.pin()
end
function M.start()
    if not M.menu then
        M.menu=hs.menubar.new()
        M.menu:setTitle("Workspaces")
        M.menu:setTooltip("Dvir Workspaces — click to manage projects")
        M.menu:setClickCallback(M.show)
        M.pinTimer=hs.timer.doEvery(2,function() local ok,result=pcall(M.pin);M.pinStatus=ok and result or "Pin error" end)
        M.checkpointTimer=hs.timer.doEvery(10,function() local ok,err=pcall(M.checkpoint);M.checkpointError=not ok and tostring(err) or nil end)
    end
end
function M.status()
    return {menu=M.menu~=nil,visible=M.view and M.view:isVisible() or false,pin=M.pinStatus,checkpointError=M.checkpointError,state=M.state()}
end
return M
