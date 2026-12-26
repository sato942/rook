// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
let toolGroup="", roster=null, requestNumber=0;
let edit=null, target=null;
const actions = {warn:"Warning sent",strike:"Strike added",undo:"Strike undone",ban:"Posting ban",lift:"Ban lifted",expired:"Ban expired",external:"Block changed",kick:"Member removed",raid:"Join surge detected",failed:"Check member action",unwarn:"Warning forgiven",resetSteps:"Escalation reset"};
const durations = {300:"5 minutes",3600:"1 hour",86400:"1 day",604800:"7 days",0:"Permanent"};
const headings={words:"Blocked words", sites:"Links & domains", rate:"Message limit", new:"New members", names:"Name protection", media:"Images & files", flood:"Repeated posts",similar:"Similar messages",raid:"Raid protection",discipline:"Escalation & expiry"};
const visuals={words:"words",sites:"link",rate:"rate",new:"new",names:"shield",media:"media",flood:"copy",similar:"messages",raid:"group",discipline:"shield"};
const postActions={off:"Off",review:"Review",warn:"Warn",remove:"Remove",remove_warn:"Remove + Warn",remove_strike:"Remove + Strike",remove_block:"Remove + Block"};
const nameActions={off:"Off",review:"Review",warn:"Warn",ban:"Block posting",warn_ban:"Warn then block",kick:"Remove member"};
const blockOptions={300:"5 minutes",3600:"1 hour",86400:"1 day",604800:"7 days",0:"Until lifted"};
const protectsNames=c=>c.protect_staff||!!c.reserved_names?.length;
const automatic=a=>!!a&&!["off","allow","review"].includes(a);
const thresholds={rate:["limit",10],new:["hours",1],raid:["raid",8]};
const postFields={
  sites:["sites_action","lure_action"],rate:["rate_action"],new:["new_action"],
  media:["images","files","file_action"],flood:["flood","repeat_action"],
  similar:["similar_action"],raid:["raid_action"]
};
// The rule list, copy preview and Live confirmation use the same active conditions.
function postChecks(key,c){
  const result=[];
  function add(a,label){
    if(a&&a!=="off"&&a!=="allow")result.push({label,action:a});
  }
  switch(key){
    case "sites":
      if(c.only||c.blocked.length)add(c.sites_action,c.only?"Unlisted or blocked domains":"Blocked domains");
      add(c.lure_action,"Suspicious links");break;
    case "rate":if(c.limit)add(c.rate_action,"Over "+c.limit+" messages in "+c.seconds+"s");break;
    case "new":if(c.hours)add(c.new_action,[c.new_links?"Links":"",c.new_files?"Attachments":""].filter(Boolean).join(" & ")+" · First "+c.hours+"h");break;
    case "media":
      add(c.images,"Images");add(c.files,"Other attachments");
      if(c.extensions.length||c.max_mb)add(c.file_action,"Restricted types or size");break;
    case "flood":add(c.flood,"Identical links");add(c.repeat_action,"Identical text");break;
    case "similar":add(c.similar_action,"3 variations in 1 minute");break;
    case "raid":if(c.raid)add(c.raid_action,"New links or files after "+c.raid+" joins in 1 minute");break;
  }
  return result;
}
function postSummary(c,liveOnly=false){
  const lines=[];
  for(const key of Object.keys(postFields)){
    for(const {action,label} of postChecks(key,c)){
      if(liveOnly&&!automatic(action))continue;
      const length=action==="remove_block"?" · "+blockOptions[c[key+"_block_for"]]:"";
      lines.push(label+" · "+postActions[action]+length);
    }
  }
  return lines;
}
const needsAdmin=c=>c.kick||(protectsNames(c)&&[c.name_action,c.name_disguises].includes("kick"));
function matchActions(c,names){
  const labels=names?nameActions:postActions;
  const pair=names?[c.name_action,c.name_disguises]:[c.words_action,c.word_disguises];
  const [exact,variant]=pair.map(a=>labels[a]||"Off");
  const summary=exact===variant?(exact==="Off"?"Off":"Both · "+exact):"Exact · "+exact+" / Disguised · "+variant;
  let text=summary;
  if(pair.includes("warn_ban"))text+=" · "+c.name_grace/60+" min to rename";
  if(pair.some(a=>["ban","warn_ban","remove_block"].includes(a))){
    const t=names?c.name_block_for:c.word_block_for;
    text+=" · "+(t===-1?"Until renamed":blockOptions[t]);
  }
  if(automatic(pair[1]))text+=". Uncertain matches go to review";
  return {summary,text};
}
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
    case "names":return [c.protect_staff?"Staff":"",c.reserved_names?.length?c.reserved_names.length+" reserved":""].filter(Boolean).join(" · ")||"Off";
    case "words": return c.words.length?c.words.length+(c.words.length===1?" entry":" entries"):"Off";
    case "discipline": return (c.escalate?"Warn → Ban"+(c.kick?" → Remove":""):"Off")+(c.expire_days?" · Reset after "+c.expire_days+"d":"");
  }
  const checks=postChecks(k,c);
  if(!checks.length)return k==="sites"&&c.allowed.length?c.allowed.length+" trusted domains":"Off";
  if(k==="flood"&&checks.length===2&&checks[0].action===checks[1].action)return "4 identical posts in 30s";
  if(checks.length===1)return checks[0].label;
  return checks.map(x=>x.label+" · "+postActions[x.action]).join("<br>");
};
function ruleMode(k,c){
  const checks=postChecks(k,c);
  return checks.length===1||k==="flood"&&checks.length===2&&checks[0].action===checks[1].action?checks[0].action:"";
}
function liveSummary(gid){
  const c=state.policies[gid].config;
  const extra=postSummary(c,true);
  return (c.words.length?"<h3>Blocked words</h3><p>"+matchActions(c,false).text+"</p>":"")+
    (protectsNames(c)?'<h3>Name protection</h3><p>'+matchActions(c,true).text+'</p>':"")+
    (extra.length?"<h3>Other live actions</h3><p>"+extra.map(esc).join("<br>")+"</p>":"")+
    (c.escalate?'<div class="note warn">After removal alone · Warn → Ban for '+durations[c.ban_for]+(c.kick?" → Remove member (Admin)":" → Repeat ban")+'</div>':"");
}
function eventCard(e){
  if(e.action==="group")return `<article class="log"><div class="meta">${icon("settings")}<strong>Group change</strong><time>${ago(e.stamp)}</time></div><p>${nameOf(roomLabel(e.gid,e.room))} · ${esc(groupLabelsUI[e.detail]||e.detail)}</p></article>`;
  const decision=e.matches?.length?`<div class="note" id="reason-${e.case_id}" ${openCases.has(e.case_id)?"":"hidden"}>${ruleDecision(e.matches)}</div>
    <div class="actions">${whyButton(e.case_id,e.matches)}</div>`:"";
  return `<article class="log"><div class="meta">${icon(e.action==="warn"?"flag":"shield")}<strong>${esc(actions[e.action]||e.action)}</strong><time>${ago(e.stamp)}</time></div>
    <p>${nameOf(e.name)} · ${nameOf(roomLabel(e.gid,e.room))}</p>${e.detail?'<p dir="auto">'+esc(e.detail)+'</p>':""}${decision}</article>`;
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
      const pair=k==="names"&&protectsNames(c)||k==="words"&&c.words.length;
      const decision=pair?summary(k,c):"";
      const description=pair?matchActions(c,k==="names").summary.replace(" / ","<br>"):summary(k,c);
      return `<button class="row" data-action="editRule" data-key="${k}">
        <span class="pict">${icon(visuals[k])}</span><span class="rowtext"><strong>${title}</strong><small>${description}</small></span>
        ${decision?'<span class="decision">'+decision+'</span>':mode?'<span class="decision '+(automatic(mode)?"remove":"")+'">'+postActions[mode]+'</span>':""}${icon("right")}</button>`;
    }).join("");
    $("list").innerHTML=`<div class="toolhead"><span>${demo()?"This group only":(g.live?"Live":"Preview")+" · "+roleName(g.role)}</span><div class="ruleButtons">${button("ruleTools","Presets & copy","",gid)}${button("testRules",icon("test")+"Test rules","",gid)}</div></div>
      ${state.policies[gid].nameError?'<div class="note warn">'+esc(state.policies[gid].nameError)+'</div>':""}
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
function expiry(until,renameBlock=false) {
  if(renameBlock)return "Blocked until renamed";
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
    ${m.until!==null||m.external?'<span class="decision remove">'+(m.external?"Blocked in SimpleX":expiry(m.until,m.renameBlock))+'</span>':""}${icon("right")}</button>`).join("");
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
  const select=(k,title="When matched",options=postActions)=>field(title,choice(k,c[k],options));
  const threshold=thresholds[key];
  const condition=(label,body)=>field(label,choice(key+"_action",c[threshold[0]]?c[key+"_action"]:"off",postActions))+
    '<div id="condition">'+body+'</div>';
  const matches=(names)=>{
    const options=names?nameActions:postActions;
    const times=names?{...blockOptions,"-1":"Until renamed"}:blockOptions;
    return '<div class="matchFields">'+select(names?"name_action":"words_action","Exact match",options)+
      select(names?"name_disguises":"word_disguises","Disguised spelling",options)+'</div>'+
      '<div class="matchFields" id="timing">'+
      (names?select("name_grace","Time to rename",{300:"5 minutes",600:"10 minutes",900:"15 minutes",1800:"30 minutes",3600:"1 hour"}):"")+
      select(names?"name_block_for":"word_block_for","Block duration",times)+'</div>'+
      '<p id="actionHint"></p>';
  };
  let html="";
  if(key==="names"){
    const allowed=state.policies[gid].nameExceptions||[];
    html=check("protect_staff","Protect staff names",c.protect_staff)+
      "<p>Owners, admins and moderators are exempt.</p>"+
      area("reserved_names","Reserved names · one per line","Admin\nSupport")+
      matches(true)+
      (allowed.length?'<details class="more"><summary>Allowed names ('+allowed.length+')</summary>'+
        allowed.map(e=>'<div class="pair"><div>'+nameOf(e.name)+' <span>#'+e.mid+'</span></div>'+
          button("revokeName","Revoke","",e.id)+'</div>').join("")+'</details>':"");
  }
  if(key==="words")html=area("words","One word or phrase per line","free gift")+'<p>Whole words. Ignores case.</p>'+
    matches(false);
  if(key==="sites")html=area("blocked","Blocked domains · one per line","spam.example")+
    select("sites_action","Domain rule")+
    '<details class="more"'+(c.only||c.allowed.length?' open':'')+'><summary>Allowed domains</summary>'+
    area("allowed","One domain per line","example.com")+check("only","Restrict all other sites",c.only)+
    '<p>Includes subdomains. Allowed sites skip link spam checks.</p></details>'+
    select("lure_action","Suspicious links")+'<p>Links with common scam phrases.</p>';
  if(key==="rate")html=condition("Over the message limit",
    '<div class="split">'+field("Messages",number("limit",c.limit,1,200,"Messages"))+
    field("In seconds",number("seconds",c.seconds,1,300,"In seconds"))+'</div><p>Counted separately for each member.</p>');
  if(key==="new")html=condition("Posts from new members",field("First hours after joining",number("hours",c.hours,1,720,"First hours"))+
    check("new_links","Links",c.new_links)+check("new_files","Attachments",c.new_files));
  if(key==="media")html=select("images","Images")+select("files","Other files, video & voice")+
    '<details class="more"'+(c.extensions.length||c.max_mb?' open':'')+'><summary>File type & size limits</summary>'+
    '<div class="split">'+field("File types",`<input id="f-extensions" value="${esc(c.extensions.join(", "))}" placeholder="exe, zip">`)+
    field("Max size (MB)",number("max_mb",c.max_mb,0,10240,"Max size in MB"))+'</div>'+
    '<p>0 means no size limit.</p>'+select("file_action","Listed type or oversize")+'</details>';
  if(key==="similar")html=select("similar_action","Similar messages")+
    "<p>From the third variation in a minute. Checks posts of at least 20 characters from one member.</p>";
  if(key==="raid")html=condition("Links & files during a surge",field("Joins in one minute",number("raid",c.raid,2,200,"Joins"))+
    "<p>For 10 minutes, check posts from members who joined in the last 10 minutes.</p>");
  if(key==="discipline")html=check("escalate","Escalate repeat offenses",c.escalate)+
    '<p>Remove alone can advance one step per member every 30 seconds. Combined actions skip escalation.</p>'+
    '<div id="steps">'+
    '<p>1 · Warn in the group</p>'+field("2 · Ban posts for",choice("ban_for",c.ban_for,{300:"5 minutes",3600:"1 hour",86400:"1 day",604800:"7 days"}))+
    check("kick","3 · Remove member (Admin)",c.kick)+'<p>Leave unchecked to repeat the temporary ban.</p></div>'+
    field("Expire warnings, strikes and steps after",number("expire_days",c.expire_days,0,365,"Days"))+
    '<p>Days · 0 keeps records active. Expiry applies to existing records too.</p>';
  if(key==="flood")html='<p>Four identical posts from one member in 30 seconds.</p>'+
    select("flood","Repeated links")+select("repeat_action","Repeated text")+
    '<p>Text without a link must have at least 20 characters.</p>';
  if(postFields[key])html+='<div id="timing" hidden>'+select(key+"_block_for","Block duration",blockOptions)+
    '</div><p id="actionHint"></p>';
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
  if(key==="sites")$("f-only").onchange=()=>{$("f-sites_action").previousElementSibling.textContent=
    $("f-only").checked?"Blocked or unlisted domains":"Blocked domains"};
  if(key==="sites")$("f-only").onchange();
  if(threshold){
    const [field,initial]=threshold,input=$("f-"+field);
    $("f-"+key+"_action").onchange=()=>{if(!Number(input.value))input.value=initial};
  }
  if(key==="names")$("f-reserved_names").oninput=ruleAccess;
  ruleAccess();
}
function ruleAccess(){
  const hint=$("ruleAccess");
  if(!hint||!edit||!modal.open)return;
  const key=edit.key,names=key==="names",words=key==="words";
  const policy=names?{...edit.config,protect_staff:$("f-protect_staff").checked,
    reserved_names:$("f-reserved_names").value.trim(),name_action:$("f-name_action").value,
    name_disguises:$("f-name_disguises").value}:edit.config;
  let act=false;
  if(key!=="discipline"){
    const fields=postFields[key]||(names?["name_action","name_disguises"]:["words_action","word_disguises"]);
    const controls=fields.map(k=>$("f-"+k)),values=controls.map(el=>el.value);
    const disabled=names&&!protectsNames(policy);
    if(names)controls.forEach(el=>el.disabled=disabled);
    if(thresholds[key]){
      const inactive=values[0]==="off";
      $("condition").hidden=inactive;
      $("condition").querySelectorAll("input").forEach(el=>el.disabled=inactive);
    }
    act=!disabled&&values.some(automatic);
    const timed=values.some(a=>["ban","warn_ban","remove_block"].includes(a));
    $("timing").hidden=disabled||!timed;
    if(names)$("f-name_grace").parentElement.hidden=!values.includes("warn_ban");
    const notes=[];
    if(disabled)notes.push("Protect staff or add a name.");
    else if(act){
      const role=values.includes("kick")?"Admin":"Moderator";
      notes.push(role+(names?" · Live on join or rename.":" · Live only."));
      if(values.some(a=>a.includes("warn")))notes.push("Warnings are public.");
      if(values.includes("remove_strike"))notes.push("Strikes are private.");
      if(values.some(a=>a.includes("warn")||a==="remove_strike"))notes.push("One warning or strike per member every 30s.");
      if(values.includes("kick"))notes.push("Past messages stay.");
      if((names||words)&&automatic(values[1]))notes.push("Uncertain matches go to review.");
    }else if(values.includes("review"))notes.push("Review sends matches to the Inbox.");
    $("actionHint").hidden=!notes.length;
    $("actionHint").textContent=notes.join(" ");
  }
  if(demo())return;
  const g=findGroup(edit.gid),changed=edit.live!==isLive(edit.gid);
  const kick=needsAdmin({...policy,kick:$("f-kick")?.checked??policy.kick});
  const message=changed?"Mode changed. Reopen this rule.":kick?roleProblem(g,"kick"):act?roleProblem(g,"remove"):"";
  const save=$("panel").querySelector('[data-action="saveRules"]');
  hint.hidden=key!=="discipline"&&!message;
  hint.className=message?"note warn":"place";
  const text=message||"Escalation needs Live. Expiry also runs in Preview.";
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
    ${field("Check",choice("kind","text",{text:"Text",image:"Image",file:"File",name:"Member name"}))}
    ${field('<span id="sampleLabel">Message</span>','<input id="sample" maxlength="1000" placeholder="Type a sample message">')}
    <div class="split" id="postFields">${field("Copies",number("count",1,1,201,"Copies"))}<div id="fileSize" hidden>${field("Size in MB",number("mb",1,0,20000,"Size in MB"))}</div></div>
    ${check("new","New member",false)}
    ${state.policies[gid].config.similar_action!=="off"?check("variations","Vary the wording slightly",false):""}
    ${state.policies[gid].config.raid&&state.policies[gid].config.raid_action!=="off"?check("surge","Recent arrival during a join surge",false):""}
    <div id="result" class="note" hidden></div>
    <div class="end">${button("runTest","Test","primary",gid)}</div>`);
  $("f-kind").onchange=()=>{
    const name=$("f-kind").value==="name",attachment=!name&&$("f-kind").value!=="text";
    $("postFields").hidden=$("f-new").parentElement.hidden=name;
    if($("f-surge"))$("f-surge").parentElement.hidden=name;
    $("fileSize").hidden=!attachment;
    if($("f-variations"))$("f-variations").parentElement.hidden=attachment||name;
    $("sampleLabel").textContent=name?"Display name":attachment?"File name":"Message";
    $("sample").placeholder=name?"Type a member name":attachment?"photo.jpg":"Type a sample message";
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
    result.innerHTML=verdict.matches?.length>1?ruleDecision(verdict.matches,verdict.action):
      "<strong>"+esc(verdict.action)+"</strong><br>"+esc(verdict.reason);
    result.hidden=false;
  } catch(e){ showProblem(e.message) }
}

function nameReview(r){
  if(!r||r.status!=="pending")return toast("Review changed. Check the inbox.");
  const gid=r.gid,g=findGroup(gid),active=demo()||activeGroup(g);
  const who='<p>'+nameOf(r.author)+' · #'+r.mid+'</p>';
  const line=(action,label,bad=false)=>deskBtn("name-"+action,label+icon("right"),bad?"line bad":"line");
  const live=active&&deskLive(gid);
  pane("Review name",room(gid)+who+'<div class="note">'+esc(r.body)+'</div>'+
    (active?'<div class="sheet">'+(r.memberKey?line("profile","View profile"):"")+line("allow","Allow this name")+
      (live?line("warn","Warn in group")+line("ban","Block posting",true)+
        (deskLive(gid,"kick")?line("kick","Remove member",true):""):"")+'</div>'+
      (live?(deskLive(gid,"kick")?"":"<p>Removing a member requires Admin.</p>"):"<p>Warnings, blocks and removal require Live.</p>"):"<p>Connect to this group first.</p>"));
  wire("name-profile",()=>deskProfile(gid,{id:r.mid,key:r.memberKey},()=>nameReview(r)));
  const info={
    allow:["Allow this name","Only this member can use this spelling without a flag. Other rules still apply.","Name allowed"],
    warn:["Warn in group","Everyone will see a request to choose a different name.","Warning sent"],
    ban:["Block posting","This member stays in the group. Posts stay blocked until you lift the ban in Members.","Posting blocked"],
    kick:["Remove member","Past messages stay. This member will need to rejoin.","Member removed"]
  };
  for(const [action,[title,detail,done]] of Object.entries(info)){
    wire("name-"+action,()=>{
      pane(title+"?",room(gid)+who+"<p>"+detail+"</p>"+deskEnd(deskBtn("confirmName",title,
        ["ban","kick"].includes(action)?"danger solid":"primary")),()=>nameReview(r));
      wire("confirmName",()=>send("nameDecision",r.id,(demo()?"Demo · ":"")+done,true,{action,version:r.revision}));
    });
  }
}

function memberPanel(gid,mid) {
  const m=roster?.gid===gid&&roster.items.find(m=>m.mid===mid);
  if(!m)return showProblem("Member unavailable or protected.");
  const s=stats(gid,mid);
  target={...m,gid,revision:s.revision,mid};
  const g=findGroup(gid),canAct=demo()||(isLive(gid)&&!roleProblem(g));
  const line=(key,text,style="")=>button(key,text+icon("right"),"line "+style);
  const status=m.external?"Blocked in SimpleX":s.until!==null?expiry(s.until,s.renameBlock):"";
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
    case "nameReview":nameReview(state.cases.find(r=>r.id===id));break;
    case "revokeName":{
      const gid=edit.gid,e=state.policies[gid].nameExceptions.find(e=>e.id===id);
      if(!e)return showProblem("Exception changed. Reopen this rule.");
      pane("Revoke exception?",room(gid)+'<p>'+nameOf(e.name)+' · #'+e.mid+'</p><p>Check this name again. Any match goes to the Inbox.</p>'+
        deskEnd(deskBtn("revokeYes","Revoke","primary")),()=>editPanel(gid,"names"));
      wire("revokeYes",()=>send("revokeName",gid,"Exception removed",true,{permission:id}));break;
    }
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
