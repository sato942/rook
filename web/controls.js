// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
let toolGroup="", roster=null, requestNumber=0;
let edit=null, target=null;
const modes = {allow:"Allow",review:"Review",remove:"Remove"};
const actions = {warn:"Warning sent",strike:"Strike added",undo:"Strike undone",ban:"Posting ban",lift:"Ban lifted",expired:"Ban expired",external:"Block changed",kick:"Member removed",raid:"Join surge detected",failed:"Check escalation",unwarn:"Warning forgiven",resetSteps:"Escalation reset"};
const durations = {300:"5 minutes",3600:"1 hour",86400:"1 day",604800:"7 days",0:"Permanent"};
const headings={words:"Blocked words", sites:"Domains", rate:"Message limit", new:"New members", media:"Images & files", flood:"Repeated links",similar:"Similar messages",raid:"Raid protection",discipline:"Escalation & expiry"};
const visuals={words:"words",sites:"link",rate:"rate",new:"new",media:"media",flood:"copy",similar:"messages",raid:"group",discipline:"shield"};
const findGroup=gid=>state.groups.find(g=>g.id===gid);
const activeGroup=g=>["connected","complete","creator","announced"].includes(g?.status);
const roleName=role=>({moderator:"Moderator",admin:"Admin",member:"Member",observer:"Observer",author:"Author",owner:"Owner",relay:"Relay"})[role]||"Unknown";
// Older running instances have group roles but no per-action map yet.
const minimum=feature=>state.requires ? state.requires[feature] : "moderator";
const roleRanks={moderator:1,admin:2,owner:3};
const groupLabelsUI={
  profile:"Profile & welcome",permissions:"Permissions",admission:"Joining & history",advanced:"Command menu",
  people:"Manage members",invite:"Invite someone",link:"Group link",revoke:"Revoke group link",shortLink:"Create short link",
  role:"Change role",kick:"Remove member",approve:"Approve request",block:"Group posting access",hide:"Hide or show posts",
  local:"Notifications & receipts",alias:"Private nickname",tags:"Chat lists",appearance:"Chat appearance",retention:"Message retention",
  clear:"Clear Rook’s chat history",leave:"Leave group",delete:"Delete group"
};
function groupPage(g){
  $("foot").innerHTML=icon("shield")+(demo()?"Demo only. No group is changed.":g.live?"Changes require confirmation.":"Preview · View settings without changes.");
  if(!state.requires?.profile){
    $("list").innerHTML='<div class="empty">'+icon("settings")+'<h2>Restart Rook to load group settings</h2><p>Quit in Settings, then run Start Rook and reconnect in Preview. Check private alerts after restarting.</p></div>';
    return;
  }
  const row=(k,desc,symbol)=>{
    const role=["people","leave","local","alias","retention","tags","appearance","clear"].includes(k)?"":roleName(minimum(k));
    return `<button class="row" data-action="groupSection" data-id="${g.id}" data-section="${k}">
      <span class="pict">${icon(symbol)}</span><span class="rowtext"><strong>${groupLabelsUI[k]}</strong>${desc?"<small>"+desc+"</small>":""}</span>
      ${role?'<span class="minRole">'+role+'</span>':""}${icon("right")}</button>`;
  };
  // Keep Advanced open across refreshes while viewing this group.
  const current=$("list").querySelector('details[open] [data-section="advanced"]');
  const more=(title,body,open=false)=>`<details class="more"${open?" open":""}><summary>${title}</summary>${body}</details>`;
  $("list").innerHTML=`<div class="toolhead"><span>${demo()?"Demo · Owner":(g.live?"Live":"Preview")+" · "+roleName(g.role)}</span>${button("settings","Settings","plain")}</div>
    <div class="sheet">
      ${row("profile","Name, image and welcome message","group")}
      ${row("permissions","Messages, media and links","shield")}
      ${row("admission","Join requests and visible history","new")}
    </div>
    <div class="sheet">${row("people","Approvals, roles and removal","group")}${row("invite","","new")}${row("link","","link")}</div>
    <h3 class="prefHeading">Rook preferences</h3>
    <div class="sheet">
      ${typeof toolRow==="function"&&"replies" in g?toolRow("replies",g.id,"Automatic replies",g.replyError||"Answer commands like /rules and /help","messages",g.replies?"On":"Off"):""}
      ${row("retention","How long Rook keeps this group’s messages","history")}
      ${row("clear","Everyone else keeps their messages","trash")}
    </div>
    ${more("Advanced",`
      <h3 class="prefHeading">For Rook</h3>
      <div class="sheet">
        ${row("local","Message notifications and delivery confirmations","settings")}
        ${row("alias","What Rook calls this group","words")}
        ${row("tags","Organize Rook’s conversations","inbox")}
        ${row("appearance","Layout, colors and wallpaper","media")}
      </div>
      <h3 class="prefHeading">For the whole group</h3>
      <div class="sheet">${row("advanced","Shortcuts for members to send bot commands","messages")}</div>`,current?.dataset.id===String(g.id))}
    ${more("Leave or delete",'<div class="sheet">'+row("leave","Rook leaves. Other members stay.","group")+row("delete","Deletes the group for everyone.","trash")+'</div>')}`;
}
let groupRequest=0;
async function openGroupSection(gid,section,source=null){
  if(!state.requires?.profile||Number(toolGroup)!==gid)return;
  const which=++groupRequest;
  const token=state.token;
  dialog(groupLabelsUI[section],'<p>Reading SimpleX settings…</p>',"groupRead");
  try{
    const ui=await import("/groups.js");
    if(!modal.open||dialogView!=="groupRead"||groupRequest!==which)return;
    const data=await query("groupRead",gid,{section,source});
    if(modal.open&&dialogView==="groupRead"&&which===groupRequest&&token===state.token&&Number(toolGroup)===gid)
      await ui.open(gid,section,data);
  }catch(e){
    if(which===groupRequest&&modal.open&&dialogView==="groupRead")dialog(groupLabelsUI[section],'<div class="note warn">'+esc(e.message)+'</div>'+cancel);
  }
}
function roleProblem(g,feature="live"){
  if(demo())return "";
  if(!activeGroup(g))return "Check Rook’s group membership in SimpleX.";
  const need=minimum(feature);
  if(!roleRanks[need]||(g.role==="owner"&&!state.requires?.profile))return "Restart Rook to load the new group controls.";
  if(!g.eligible||(roleRanks[g.role]||0)<roleRanks[need])
    return `Change Rook from ${roleName(g.role)} to ${roleName(need)} in SimpleX.`;
  return "";
}
function accessBanner(groups){
  const el=$("access");
  const missing=groups.filter(g=>activeGroup(g)&&roleProblem(g));
  el.hidden=!missing.length;
  if(el.hidden)return;
  const g=missing[0];
  const text=missing.length>1 ? `${missing.length} groups need a role change for Live.` :
    `${nameOf(roomLabel(g.id,g.name))} · ${g.role==="owner"?esc(roleProblem(g)):"Live needs "+roleName(minimum("live"))}`;
  const html=`<div>${text}</div>${button("checkRole","Check role")}`;
  if(el.innerHTML!==html)el.innerHTML=html;
}
function roleHint(g,feature){
  if(demo())return "";
  const problem=roleProblem(g,feature);
  if(problem)return `<div class="note warn">${esc(problem)}</div>`;
  const current=g.role===minimum(feature)?"":" · Rook is "+roleName(g.role);
  return `<div class="place">Requires ${roleName(minimum(feature))}${current}</div>`;
}
const stats=(gid,mid)=>state.people.find(m=>m.gid===gid&&m.mid===mid)||{warnings:0,strikes:0,until:null,revision:0};
const plural=(n,label)=>n+" "+label+(n===1?"":"s");
const summary=(k,c)=>{
  switch(k) {
    case "words": return c.words.length?c.words.length+(c.words.length===1?" entry":" entries"):"Off";
    case "sites": return c.allowed.length+c.blocked.length?
      (c.only?"Allow only · "+c.allowed.length:c.allowed.length+" allowed · "+c.blocked.length+" blocked"):"No lists";
    case "rate": return c.limit?c.limit+" per "+c.seconds+"s":"Off";
    case "new": return c.hours?[c.new_links?"Links":"",c.new_files?"Attachments":""].filter(Boolean).join(" & ")+" · "+c.hours+"h":"Off";
    case "media": return "Images · "+modes[c.images]+"   Files · "+modes[c.files]+(c.max_mb||c.extensions.length?" + limits":"");
    case "raid": return c.raid?c.raid+" joins in 1 minute":"Off";
    case "similar": return c.similar?"3 variations in 1 minute":"Off";
    case "discipline": return (c.escalate?"Warn → Ban"+(c.kick?" → Remove":""):"Off")+(c.expire_days?" · Reset after "+c.expire_days+"d":"");
    case "flood": return "4 identical posts in 30s";
  }
};
function ruleMode(k,c) {
  if(k==="words")return c.words.length?c.words_action:"";
  if(k==="sites")return c.only||c.blocked.length?c.sites_action:"";
  if(k==="rate")return c.limit?c.rate_action:"";
  if(k==="new")return c.hours?c.new_action:"";
  if(k==="media"){
    const values=[c.images,c.files,(c.max_mb||c.extensions.length)?c.file_action:""];
    return values.includes("remove")?"remove":values.includes("review")?"review":"";
  }
  if(k==="similar")return c.similar?"review":"";
  if(k==="raid")return c.raid?c.raid_action:"";
  return k==="flood"?c.flood:"";
}
function liveSummary(gid){
  const c=state.policies[gid].config;
  const remove=Object.keys(headings).filter(k=>ruleMode(k,c)==="remove").map(k=>headings[k]);
  return `<h3>Automatic removal</h3><p>${remove.join(" · ")||"Off"}</p>`+
    (c.escalate?'<div class="note warn">After automatic removals · Warn → Ban for '+durations[c.ban_for]+(c.kick?" → Remove member (Admin)":" → Repeat ban")+'</div>':"");
}
function eventCard(e){
  if(e.action==="group")return `<article class="log"><div class="meta">${icon("settings")}<strong>Group change</strong><time>${ago(e.stamp)}</time></div><p>${nameOf(roomLabel(e.gid,e.room))} · ${esc(groupLabelsUI[e.detail]||e.detail)}</p></article>`;
  return `<article class="log"><div class="meta">${icon(e.action==="warn"?"flag":"shield")}<strong>${esc(actions[e.action]||e.action)}</strong><time>${ago(e.stamp)}</time></div>
    <p>${nameOf(e.name)} · ${nameOf(roomLabel(e.gid,e.room))}</p>${e.detail?'<p dir="auto">'+esc(e.detail)+'</p>':""}</article>`;
}
function resetTools(){
  edit=target=roster=null;toolGroup="";requestNumber++;
}
function showProblem(message){
  if(modal.open){$("problem").textContent=message;$("problem").hidden=false}
  else toast(message);
}
async function query(op,id,extra={}){
  const token=state.token;
  const response=await fetch("/api/action",{method:"POST",headers:{"Content-Type":"application/json","X-Rook":token},
    body:JSON.stringify({op,id,...extra})});
  const body=await response.json();
  if(!response.ok)throw Error(body.message||"Try again.");
  if(token!==state.token)throw Error("Session changed. Try again.");
  return body.result;
}
function renderTools(choices=joinedGroups()){
  const gid=Number(toolGroup),g=choices.find(item=>item.id===gid);
  if(tab==="messages"&&g&&$("postFeed")?.dataset.gid===String(gid)&&$("postFeed").dataset.mode===deskMode(gid))return;
  const stamp=JSON.stringify([tab,toolGroup,state.mode,g||choices,[...roomLabels],state.policies[gid],state.people,roster?.version,Math.floor(Date.now()/60000)]);
  if(lastRender===stamp)return;
  lastRender=stamp;
  $("foot").innerHTML=icon("shield")+(demo()?"Demo only. Changes reset when Rook closes.":g?.live?"Live · Rules apply to new messages.":"Preview · No moderation actions.");
  if(!g){
    $("foot").replaceChildren();
    if(!choices.length){
      if(demo()){
        $("list").innerHTML=button("reset","Reset demo","primary");
        return;
      }
      $("list").innerHTML=`<div class="empty">${icon("group")}<h2>Join a group first</h2>${button("setup",state.mode==="preview"?"View invitations":"Set up SimpleX","primary")}</div>`;
      return;
    }
    const rows=choices.map(room=>{
      const mode=demo()?"Demo":(room.live?"Live":"Preview")+" · "+roleName(room.role);
      return `<button class="row" data-action="chooseGroup" data-id="${room.id}">
        <span class="pict">${icon("group")}</span><span class="rowtext"><strong>${nameOf(roomLabel(room.id))}</strong>
          <small>${mode}</small></span>${icon("right")}</button>`;
    }).join("");
    const prompt=tab==="messages"?"Choose a group to browse messages.":tab==="manage"?"Choose a group to manage.":tab==="rules"?"Choose a group to edit its rules.":"Choose a group to see its members.";
    $("list").innerHTML=`<p class="choosePrompt">${prompt}</p><div class="sheet">${rows}</div>`;
    return;
  }
  if(tab==="messages"){
    messagePage(gid);
  }else if(tab==="manage"){
    groupPage(g);
  }else if(tab==="rules"){
    const c=state.policies[gid].config;
    const rows=Object.entries(headings).map(([k,title])=>{
      const mode=ruleMode(k,c);
      return `<button class="row" data-action="editRule" data-key="${k}">
        <span class="pict">${icon(visuals[k])}</span><span class="rowtext"><strong>${title}</strong><small>${summary(k,c)}</small></span>
        ${mode?'<span class="decision '+mode+'">'+(mode==="remove"&&!g.live?"Remove in Live":modes[mode])+'</span>':""}${icon("right")}</button>`;
    }).join("");
    $("list").innerHTML=`<div class="toolhead"><span>${demo()?"This group only":(g.live?"Live":"Preview")+" · "+roleName(g.role)}</span><div class="ruleButtons">${button("ruleTools","Presets & copy","",gid)}${button("testRules",icon("test")+"Test rules","",gid)}</div></div>
      <div class="sheet">${rows}</div>
      <details class="more"><summary>What will Rook do?</summary>${explainRules(c)}</details>`;
  }else{
    if(roster?.gid!==gid) {
      $("list").innerHTML='<div class="empty">Loading members…</div>';
      loadRoster(gid);return;
    }
    const search=$("search")?.value||"",focus=document.activeElement===$("search");
    $("list").innerHTML=`<div class="toolhead"><input type="search" placeholder="Find a member" aria-label="Find a member" id="search">
      ${state.requires?.profile?button("groupSection","Manage","",gid).replace("<button",'<button data-section="people"'):""}
      ${button("refreshMembers","Refresh","",gid)}</div><div id="people"></div>`;
    $("search").value=search;
    $("search").oninput=renderPeople;
    if(focus)$("search").focus();
    renderPeople();
  }
}
function expiry(until) {
  if(until===0)return "Permanent ban";
  if(until*1000<Date.now())return "Unblock due";
  const minutes=Math.ceil((until*1000-Date.now())/60000);
  const left=minutes<60?minutes+"m":minutes<1440?Math.floor(minutes/60)+"h "+minutes%60+"m":Math.floor(minutes/1440)+"d "+Math.floor(minutes%1440/60)+"h";
  return "Ban · "+left+" left · "+new Date(until*1000).toLocaleString([],{month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"});
}
function renderPeople(){
  const filter=$("search").value.toLowerCase();
  const people=roster.items.filter(m=>m.name.toLowerCase().includes(filter)).map(m=>({...m,...stats(roster.gid,m.mid),name:m.name}));
  people.sort((a,b)=>Number(b.until!==null)-Number(a.until!==null)||b.strikes-a.strikes||a.name.localeCompare(b.name));
  const rows=people.map(m=>`<button class="row" data-action="member" data-id="${m.mid}">
    <span class="avatar initial">${esc(Array.from(m.name)[0]||"?")}</span>
    <span class="rowtext"><strong>${nameOf(m.name)}</strong><small>${plural(m.strikes,"strike")} · ${plural(m.warnings,"warning")}${m.trusted?" · Trusted":""}</small></span>
    ${m.until!==null||m.external?'<span class="decision remove">'+(m.external?"Blocked in SimpleX":expiry(m.until))+'</span>':""}${icon("right")}</button>`).join("");
  $("people").innerHTML=rows?'<div class="sheet">'+rows+'</div>':'<div class="empty">'+(filter?"No matches":"No regular members")+'</div>';
}
async function loadRoster(gid,mid=null){
  const request=++requestNumber;
  try{
    const items=await query("roster",gid);
    if(request!==requestNumber||!joinedGroups().some(g=>g.id===gid))return;
    if(mid!==null&&modal.open)return;
    roster={gid,items,version:request};
    if(mid!==null)memberPanel(gid,mid);
    else if(tab==="members"&&toolGroup===String(gid))renderTools();
  }catch(e){
    if(request!==requestNumber)return;
    showProblem(e.message);
    if(tab==="members")$("list").innerHTML=button("refreshMembers","Retry","",gid);
  }
}
function field(label,control){
  return `<label class="field"><span>${label}</span>${control}</label>`;
}
function number(key,val,min,max,label){
  return `<input aria-label="${label}" id="f-${key}" type="number" value="${val}" min="${min}" max="${max}" required>`;
}
function choice(key,value,list){
  return `<select id="f-${key}">${Object.entries(list).map(([v,label])=>`<option value="${v}" ${String(value)===v?"selected":""}>${label}</option>`).join("")}</select>`;
}
function check(key,label,checked){
  return `<label class="tick"><input id="f-${key}" type="checkbox" ${checked?"checked":""}>${label}</label>`;
}
function editPanel(gid,key){
  const {config:c,revision}=state.policies[gid],live=isLive(gid);
  edit={gid,key,config:c,revision,live};
  const area=(k,title,hint)=>field(title,`<textarea id="f-${k}" rows="3" placeholder="${hint}" dir="auto">${esc(c[k].join("\n"))}</textarea>`);
  const select=(k,title="When matched",options={review:"Review",remove:"Remove in Live"})=>field(title,choice(k,c[k],options));
  let html="";
  if(key==="words")html=area("words","One word or phrase per line","free gift")+'<p>Whole words. Ignores case.</p>'+select("words_action");
  if(key==="sites")html=area("allowed","Allowed domains","example.com")+check("only","Allow only these domains",c.only)+
    area("blocked","Blocked domains","spam.example")+'<p>One per line. Includes subdomains. Blocks take priority.</p>'+select("sites_action");
  if(key==="rate")html=`<div class="split">${field("Messages",number("limit",c.limit,0,200,"Messages"))}${field("In seconds",number("seconds",c.seconds,1,300,"In seconds"))}</div><p>Per member. Set messages to 0 to turn off.</p>${select("rate_action","Over the limit")}`;
  if(key==="new")html=field("First hours",number("hours",c.hours,0,720,"First hours"))+'<p>0 turns this off. Starts when Rook sees a join.</p>'+
    check("new_links","Restrict links",c.new_links)+check("new_files","Restrict attachments",c.new_files)+select("new_action");
  if(key==="media")html=select("images","Images",modes)+select("files","Other files, video & voice",modes)+
    '<hr>'+field("Restricted file types",`<input id="f-extensions" value="${esc(c.extensions.join(", "))}" placeholder="exe, zip">`)+
    field("Max size in MB · 0 for no limit",number("max_mb",c.max_mb,0,10240,"Max size in MB"))+select("file_action","Restricted type or oversize")+
    '<p>Checks names, type and size. No downloads.</p>';
  if(key==="similar")html=check("similar","Review small wording changes",c.similar)+
    "<p>Flag the third similar post from one member in a minute. Checks text of 20 or more characters. Review only.</p>";
  if(key==="raid")html=field("Joins in one minute",number("raid",c.raid,0,200,"Joins"))+
    "<p>0 turns this off. A surge triggers 10 minutes of extra checks on links and files from members who joined in the last 10 minutes.</p>"+
    select("raid_action","New links and attachments");
  if(key==="discipline")html=check("escalate","Escalate repeat offenses",c.escalate)+
    '<p>Each confirmed automatic removal counts once in Live. Count at most one per member every 30 seconds.</p>'+
    '<div id="steps">'+
    '<p>1 · Warn in the group</p>'+field("2 · Ban posts for",choice("ban_for",c.ban_for,{300:"5 minutes",3600:"1 hour",86400:"1 day",604800:"7 days"}))+
    check("kick","3 · Remove member (Admin)",c.kick)+'<p>Leave unchecked to repeat the temporary ban.</p></div>'+
    field("Expire warnings, strikes and steps after",number("expire_days",c.expire_days,0,365,"Days"))+
    '<p>Days · 0 keeps records active. Expiry applies to existing records too.</p>';
  if(key==="flood")html='<p>Four identical link posts by one member in 30 seconds.</p>'+select("flood");
  dialog(headings[key],`<div class="place">${nameOf(roomLabel(gid))} · ${live?"Live":demo()?"Demo":"Preview"}</div>
    <div class="fields">${html}</div>
    <div id="ruleAccess" role="status" hidden></div>
    <div class="end">${cancel}${button("saveRules",live?"Apply live":"Save","primary")}</div>`);
  if(key==="discipline"){
    const update=()=>{
      $("steps").hidden=!$("f-escalate").checked;
      if($("steps").hidden)$("f-kick").checked=false;
    };
    $("f-escalate").onchange=update;update();
  }
  $("panel").querySelector(".fields").addEventListener("change",ruleAccess);
  ruleAccess();
}
function ruleAccess(){
  const hint=$("ruleAccess");
  if(!hint||!edit||demo()||!modal.open)return;
  const g=findGroup(edit.gid),changed=edit.live!==isLive(edit.gid);
  const remove=Array.from($("panel").querySelectorAll(".fields select")).some(el=>el.value==="remove");
  const kick=$("f-kick")?.checked??edit.config.kick;
  const message=changed?"Mode changed. Reopen this rule.":kick?roleProblem(g,"kick"):remove?roleProblem(g,"remove"):"";
  const save=$("panel").querySelector('[data-action="saveRules"]');
  hint.hidden=false;
  hint.className=message?"note warn":"place";
  const text=message||(edit.key==="discipline"?"Escalation needs Live. Expiry also runs in Preview.":remove?`Removal requires ${roleName(minimum("remove"))}.`:"Review works in Preview.");
  if(hint.textContent!==text)hint.textContent=text;
  save.disabled=changed||!!(edit.live&&message);
  save.textContent=edit.live?"Apply live":message?"Save for Preview":"Save";
}
async function saveRule(){
  const {gid,config,revision,live}=edit;
  if(live!==isLive(gid))return showProblem("Group mode changed. Reopen this rule.");
  const next={...config};
  for(const el of $("panel").querySelectorAll('[id^="f-"]')){
    if(!el.reportValidity())return;
    const key=el.id.slice(2);
    if(Array.isArray(next[key]))next[key]=el.value.split(key==="extensions"?/[\s,]+/:/\n/).map(v=>v.trim()).filter(Boolean);
    else if(typeof next[key]==="number")next[key]=Number(el.value);
    else if(typeof next[key]==="boolean")next[key]=el.checked;
    else next[key]=el.value;
  }
  await send("rules",gid,!live&&!demo()&&roleProblem(findGroup(gid))?"Saved in Preview":"Rule saved",live,{config:next,revision});
}
function testPanel(gid){
  dialog("Test rules",`<p>${nameOf(roomLabel(gid))} · Nothing is sent.</p>
    ${field("Post",choice("kind","text",{text:"Text",image:"Image",file:"File"}))}
    ${field('<span id="sampleLabel">Message</span>','<input id="sample" maxlength="1000" placeholder="Type a sample message">')}
    <div class="split">${field("Copies",number("count",1,1,201,"Copies"))}<div id="fileSize" hidden>${field("Size in MB",number("mb",1,0,20000,"Size in MB"))}</div></div>
    ${check("new","New member",false)}
    ${state.policies[gid].config.similar?check("variations","Vary the wording slightly",false):""}
    ${state.policies[gid].config.raid?check("surge","Recent arrival during a join surge",false):""}
    <div id="result" class="note" hidden></div>
    <div class="end">${button("runTest","Test","primary",gid)}</div>`);
  $("f-kind").onchange=()=>{
    const attachment=$("f-kind").value!=="text";
    $("fileSize").hidden=!attachment;
    if($("f-variations"))$("f-variations").parentElement.hidden=attachment;
    $("sampleLabel").textContent=attachment?"File name":"Message";
    $("sample").placeholder=attachment?"photo.jpg":"Type a sample message";
  };
  $("panel").oninput=()=>{if($("result"))$("result").hidden=true};
}
async function runSample(gid) {
  const result=$("result");
  const data={kind:$("f-kind").value,text:$("sample").value,mb:$("f-mb").valueAsNumber,count:$("f-count").valueAsNumber,new:$("f-new").checked,variations:!!$("f-variations")?.checked,surge:!!$("f-surge")?.checked};
  if(data.kind==="text"&&!data.text.trim())return showProblem("Enter a message.");
  $("problem").hidden=true;
  try{
    const verdict=await query("simulate",gid,data);
    result.innerHTML="<strong>"+esc(verdict.action)+"</strong><br>"+esc(verdict.reason);
    result.hidden=false;
  } catch(e){ showProblem(e.message) }
}

function memberPanel(gid,mid) {
  const m=roster?.gid===gid&&roster.items.find(m=>m.mid===mid);
  if(!m)return showProblem("Member unavailable or protected.");
  const s=stats(gid,mid);
  target={...m,gid,revision:s.revision,mid};
  const g=findGroup(gid),canAct=demo()||(isLive(gid)&&!roleProblem(g));
  const line=(key,text,style="")=>button(key,text+icon("right"),"line "+style);
  const status=m.external?"Blocked in SimpleX":s.until!==null?expiry(s.until):"";
  dialog(m.name,`<div class="place">${nameOf(roomLabel(gid))} · ${demo()?"Demo":canAct?"Live":"Preview"}</div>
    <p>${plural(s.strikes,"strike")} · ${plural(s.warnings,"warning")}</p>
    ${s.steps?'<p>'+plural(s.steps,"active step")+'</p>':""}
    ${status?'<div class="note warn">'+status+'</div>':""}
    ${roleHint(g,"live")}
    <div class="sheet">
      <button id="openProfile" class="line">Profile & messages${icon("right")}</button>
      ${line("memberHistory","Member history")}${line("memberNote","Private notes")}${line("trust",m.trusted?"Trusted · Edit exceptions":"Trust this member")}
    </div>
    ${canAct?'<div class="sheet memberActions">'+line("warn","Warn in group")+line("strike","Add strike")+
        (s.strikes?line("undo","Undo last strike"):"")+(s.warnings?line("unwarn","Forgive last warning"):"")+
        (s.steps?line("resetSteps","Reset escalation"):"")+(m.external?"":s.until!==null?line("lift","Lift ban"):line("ban","Ban posts","bad"))+"</div>":""}
    ${canAct?"":"<p>Warnings, strikes and bans need Live.</p>"}`);
  $("openProfile").onclick=()=>deskProfile(gid,{id:mid,key:m.identity,name:m.name});
}
function confirmMember(action){
  const {name,gid,mention}=target;
  const problem=roleProblem(findGroup(gid),action);
  if(problem)return showProblem(problem);
  const [title,description,label]={
    warn:["Warn in group","Everyone in the group can see this.","Send warning"],
    strike:["Add strike?","Private record only. No automatic ban.","Add strike"],
    unwarn:["Forgive warning?","Removes the latest warning from the count. Sent messages and escalation steps stay.","Forgive"],
    resetSteps:["Reset escalation?","The next automatic removal starts at a warning. Active bans stay in place.","Reset steps"],
    undo:["Undo last strike?","The strike count will drop by one.","Undo strike"],
    ban:["Ban posts","Hides this member’s posts for everyone. They stay in the group.","Ban posts"],
    lift:["Lift posting ban?","New posts will be visible to the group.","Lift ban"]
  }[action];
  let fields="";
  if(action==="warn"){
    fields=field("Message",'<textarea id="warningText" maxlength="240" rows="2">Please follow the group rules.</textarea>')+
      '<div class="note" id="outgoing"></div>';
  } else if(action==="ban"){
    fields=field("Duration",'<select id="f-length"></select>')+
      '<p>Timed bans end while Rook is Live. If paused, they end when Live resumes.</p>';
  }
  dialog(title,`<div class="place">${nameOf(name)} · ${nameOf(roomLabel(gid))}</div>
    <p>${description}</p>${fields}${demo()?'<p>Demo only.</p>':roleHint(findGroup(gid),action)}
    <div class="end">${cancel}${button("applyMember",label,action==="ban"?"danger solid":"primary")}</div>`);
  target.action=action;
  if(action==="warn"){
    $("warningText").oninput=()=>{$("outgoing").textContent=mention+" "+$("warningText").value.trim()};
    $("warningText").oninput();
  }
  if(action==="ban"){
    for(const n of [300,3600,86400,604800,0]) $("f-length").add(new Option(durations[n],String(n),false,n===3600));
  }
}
async function applyMember(){
  const {action,mid,identity,mention,revision,gid}=target;
  const change={action,mid,identity,mention,revision};
  if(action==="warn")change.reason=$("warningText").value;
  if(action==="ban")change.duration=Number($("f-length").value);
  const ok=await send("member",gid,(demo()?"Demo · ":"")+actions[action],true,change);
  if(ok&&tab==="members")await loadRoster(gid);
}
async function handleTool(action,id,b){
  switch(action){
    case "replies":await openReplies(id);break;
    case "groupSection":await openGroupSection(id,b.dataset.section);break;
    case "editRule":editPanel(Number(toolGroup),b.dataset.key);break;
    case "saveRules":await saveRule();break;
    case "ruleTools":ruleTools(id);break;
    case "testRules":testPanel(id);break;
    case "runTest":await runSample(id);break;
    case "memberHistory":await memberRecords("history");break;
    case "memberNote":await memberRecords("note");break;
    case "trust":await memberRecords("trust");break;
    case "member":memberPanel(Number(toolGroup),id);break;
    case "caseMember":{
      const r=state.cases.find(r=>r.id===id);
      if(!findGroup(r.gid))return toast("Connect to the group first.");
      await loadRoster(r.gid,r.mid);break;
    }
    case "refreshMembers":await loadRoster(id);break;
    case "warn":case "strike":case "undo":case "unwarn":case "resetSteps":case "ban":case "lift":confirmMember(action);break;
    case "applyMember":await applyMember();break;
    case "thumbnail":{
      const image=new Image();
      image.alt="Image preview";
      image.className="thumbnail";
      image.onerror=()=>{b.textContent="Preview unavailable"};
      image.onload=()=>b.replaceWith(image);
      image.src="/api/thumbnail/"+id;
      break;
    }
  }
}
