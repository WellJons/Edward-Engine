"use strict";
const $=id=>document.getElementById(id);
let channel="chronicles", rows=new Map(), hasMore=false, active=null, status=null, epoch=0;
let loading=false, submitting=false, authenticated=false, refreshing=false, olderLoading=false;
const drafts={chronicles:"",sandbox:""}, pending={chronicles:null,sandbox:null};
const labels={queued:"В очереди",running:"Модель отвечает…",error:"Ошибка",cancelled:"Отменено"};
const sc=$("scroll");
function el(tag,cls,text){
  const node=document.createElement(tag); if(cls)node.className=cls;
  if(text!==undefined)node.textContent=text; return node;
}
async function api(path,body){
  const opts={credentials:"same-origin",cache:"no-store"};
  if(body!==undefined){opts.method="POST";opts.headers={"Content-Type":"application/json"};opts.body=JSON.stringify(body);}
  const controller=new AbortController();opts.signal=controller.signal;
  const timer=setTimeout(()=>controller.abort(),15000);
  let res,data;
  try{res=await fetch(path,opts);data=await res.json();}finally{clearTimeout(timer);}
  if(!res.ok){
    if(res.status===401 && path!=="/api/login")showLogin();
    throw new Error(data.error||"Ошибка сервера");
  }
  return data;
}
function showLogin(){
  authenticated=false; epoch++; rows.clear(); status=null;
  if($("search-dialog").open)$("search-dialog").close();
  $("app").hidden=true; $("login").hidden=false;
}
function uuid(){
  // getRandomValues is available over ordinary trusted-LAN HTTP; randomUUID may not be.
  const a=crypto.getRandomValues(new Uint8Array(16));a[6]=(a[6]&15)|64;a[8]=(a[8]&63)|128;
  const s=Array.from(a,x=>x.toString(16).padStart(2,"0")).join("");
  return [s.slice(0,8),s.slice(8,12),s.slice(12,16),s.slice(16,20),s.slice(20)].join("-");
}
function state(){
  $("send").disabled=submitting||loading||!!active||!authenticated||
    (channel==="sandbox"&&!status?.sandbox_model)||!$("text").value.trim();
  $("older").hidden=!hasMore;$("older").disabled=olderLoading;
  $("empty").hidden=rows.size>0;
  if(channel==="chronicles"){
    $("heading").textContent="Летопись";
    $("notice").textContent="Режиссёрский контур пока не подключён. Действия сохраняются в очереди; канон не меняется.";
    $("text").placeholder="Что делает или говорит Эдвард?";
  }else{
    $("heading").textContent="Песочница";
    $("notice").textContent=status?.sandbox_model?
      "Локальная модель: "+status.sandbox_model+" · отдельная история, не канон. Модель получает ограниченный контекст последних сообщений.":
      "Песочница выключена. Запустите сервер с параметром --model и именем установленной модели Ollama.";
    $("text").placeholder="Напиши локальной модели…";
  }
  for(const name of ["chronicles","sandbox"]){
    $(name).classList.toggle("selected",name===channel);
    if(name===channel)$(name).setAttribute("aria-current","page");else $(name).removeAttribute("aria-current");
  }
}
function formatDate(raw){
  const d=new Date(raw);if(Number.isNaN(d.getTime()))return "";
  return new Intl.DateTimeFormat("ru-RU",{day:"numeric",month:"short",year:"numeric",hour:"2-digit",minute:"2-digit"}).format(d);
}
function bubble(role,text,time){
  const node=el("div","entry "+role);
  node.append(el("span","meta",role==="user"?"Ты · "+time:
    (channel==="chronicles"?"Черновик режиссёра · не канон":"Локальная модель")+" · "+time));
  node.append(el("div","bubble",text));return node;
}
function render(){
  const fragment=document.createDocumentFragment();
  for(const r of Array.from(rows.values()).sort((a,b)=>a.id-b.id)){
    const turn=el("article","turn");
    turn.append(bubble("user",r.user_text,formatDate(r.created_at)));
    if(r.status==="done")turn.append(bubble("assistant",r.reply,formatDate(r.updated_at)));
    else{
      const block=el("div","state");
      block.append(el("div","",r.status==="queued"&&channel==="chronicles"?
        "Запрос сохранён. Ожидает подключения или ответа режиссёра.":labels[r.status]||r.status));
      if(r.error)block.append(el("div","",r.error));
      for(const [action,label] of [["retry","Повторить"],["cancel","Отменить"]]){
        if((action==="retry"&&channel==="sandbox"&&r.status==="error")||
           (action==="cancel"&&["queued","error"].includes(r.status))){
          const b=el("button","",label);b.type="button";
          b.addEventListener("click",()=>change(r.id,action));block.append(b);
        }
      }
      turn.append(block);
    }
    fragment.append(turn);
  }
  $("messages").replaceChildren(fragment); state();
}
function toBottom(){sc.scrollTop=sc.scrollHeight;}
async function refresh(first=false){
  if(!authenticated||refreshing)return;
  refreshing=true;
  const ch=channel,g=epoch;
  try{
    const data=await api("/api/history?channel="+ch);
    if(g!==epoch||ch!==channel)return;
    const near=sc.scrollHeight-sc.scrollTop-sc.clientHeight<110;
    const top=sc.scrollTop;
    let changed=first;
    if(rows.size===0)hasMore=data.has_more;
    for(const r of data.turns){
      if(JSON.stringify(rows.get(r.id))!==JSON.stringify(r))changed=true;
      rows.set(r.id,r);
    }
    // A client that has not loaded any older records still advertises
    // older history when fresh messages move the latest page forward.
    if(first)hasMore=data.has_more;
    active=data.active;
    if(changed){render();if(first||near)toBottom();else sc.scrollTop=top;}
    else state();
    $("connection").textContent="Локальная сеть · онлайн";
  }catch(e){if(g===epoch){$("connection").textContent="Связь прервана";$("feedback").textContent=e.message;}}
  finally{refreshing=false;if(g===epoch){loading=false;state();}}
}
async function select(ch){
  if(ch===channel&&!loading)return;
  drafts[channel]=$("text").value;
  channel=ch;epoch++;rows=new Map();hasMore=false;active=null;loading=true;
  $("text").value=drafts[ch];$("feedback").textContent="";
  render();
  // Wait for any old poll to leave; do not allow it to overwrite this channel.
  while(refreshing)await new Promise(r=>setTimeout(r,25));
  await refresh(true);
}
async function start(){
  status=await api("/api/status");authenticated=true;epoch++;
  $("login").hidden=true;$("app").hidden=false;rows=new Map();active=null;hasMore=false;loading=true;
  while(refreshing)await new Promise(r=>setTimeout(r,25));
  await refresh(true);
}
$("login-form").addEventListener("submit",async e=>{
  e.preventDefault();$("login-error").textContent="";
  try{await api("/api/login",{password:$("password").value});$("password").value="";await start();}
  catch(err){$("login-error").textContent=err.message;}
});
$("chronicles").addEventListener("click",()=>select("chronicles"));
$("sandbox").addEventListener("click",()=>select("sandbox"));
$("logout").addEventListener("click",async()=>{
  try{await api("/api/logout",{});}catch(_){}finally{showLogin();}
});
$("older").addEventListener("click",async()=>{
  if(olderLoading||!rows.size||!authenticated)return;
  olderLoading=true;state();const ch=channel,g=epoch,top=sc.scrollTop,height=sc.scrollHeight;
  try{
    const before=Math.min(...rows.keys());
    const data=await api("/api/history?channel="+ch+"&before="+before);
    if(g!==epoch)return;
    for(const r of data.turns)rows.set(r.id,r);
    hasMore=data.has_more;render();sc.scrollTop=top+(sc.scrollHeight-height);
  }catch(e){$("feedback").textContent=e.message;}finally{olderLoading=false;state();}
});
async function change(id,action){
  try{await api("/api/change",{channel,id,action});await refresh();}
  catch(e){$("feedback").textContent=e.message;}
}
$("text").addEventListener("input",()=>state());
$("text").addEventListener("keydown",e=>{
  if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!$("send").disabled)$("composer").requestSubmit();}
});
$("composer").addEventListener("submit",async e=>{
  e.preventDefault();if($("send").disabled)return;
  const ch=channel,text=$("text").value.trim(),g=epoch;
  if(!text)return;
  // Retain request ID on a network failure so retry cannot duplicate a turn.
  let record=pending[ch];
  if(!record||record.text!==text)record=pending[ch]={request_id:uuid(),text};
  submitting=true;state();$("feedback").textContent="";
  try{
    const r=await api("/api/send",{channel:ch,...record});
    pending[ch]=null;drafts[ch]="";
    if(g===epoch){$("text").value="";rows.set(r.id,r);active=["queued","running"].includes(r.status)?r:null;render();toBottom();}
  }catch(err){if(g===epoch)$("feedback").textContent=err.message;}
  finally{submitting=false;state();await refresh();}
});
$("export").addEventListener("click",async()=>{
  try{
    const ch=channel,data=await api("/api/export?channel="+ch);
    const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
    const a=el("a");a.href=url;a.download="edward-"+ch+".json";document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch(e){$("feedback").textContent=e.message;}
});
let searchEpoch=0,searchTerm="",searchChannel="",searchBefore=null,searchBusy=false;
$("search-open").addEventListener("click",()=>{
  searchEpoch++;searchTerm="";searchBefore=null;searchChannel=channel;searchBusy=false;
  $("query").value="";$("search-results").replaceChildren();$("search-info").textContent="Поиск по всем сохранённым сообщениям, не только текущей странице.";
  $("search-more").hidden=true;$("search-dialog").showModal();$("query").focus();
});
$("search-close").addEventListener("click",()=>$("search-dialog").close());
$("search-dialog").addEventListener("close",()=>{searchEpoch++;searchBusy=false;});
function snippet(text,term){
  const value=text||"",at=value.toLocaleLowerCase("ru").indexOf(term.toLocaleLowerCase("ru"));
  if(value.length<=360)return value;
  const start=Math.max(0,at-100);return (start?"…":"")+value.slice(start,start+360)+(start+360<value.length?"…":"");
}
async function search(more=false){
  if(searchBusy)return;
  if(!more){searchTerm=$("query").value.trim();searchBefore=null;$("search-results").replaceChildren();}
  if(!searchTerm)return;
  const g=++searchEpoch;searchBusy=true;$("search-more").disabled=true;
  $("search-info").textContent="Поиск…";
  try{
    let url="/api/search?channel="+encodeURIComponent(searchChannel)+"&q="+encodeURIComponent(searchTerm);
    if(searchBefore!==null)url+="&before="+searchBefore;
    const data=await api(url);
    if(g!==searchEpoch||!$("search-dialog").open)return;
    for(const row of data.turns){
      const box=el("article","result");box.append(el("div","meta","#"+row.id+" · "+formatDate(row.created_at)));
      box.append(el("p","","Ты: "+snippet(row.user_text,searchTerm)));
      if(row.reply)box.append(el("p","","Ответ: "+snippet(row.reply,searchTerm)));
      const detail=el("details");detail.append(el("summary","","Открыть запись целиком"),el("p","",row.user_text));
      if(row.reply)detail.append(el("p","",row.reply));box.append(detail);$("search-results").append(box);
    }
    if(data.turns.length)searchBefore=data.turns[data.turns.length-1].id;
    $("search-info").textContent=$("search-results").children.length?
      "Найдено записей: "+$("search-results").children.length+(data.has_more?" · есть ещё":""):"Ничего не найдено.";
    $("search-more").hidden=!data.has_more;
  }catch(err){if(g===searchEpoch)$("search-info").textContent=err.message;}
  finally{if(g===searchEpoch){searchBusy=false;$("search-more").disabled=false;}}
}
$("search-form").addEventListener("submit",e=>{e.preventDefault();search();});
$("search-more").addEventListener("click",()=>search(true));
setInterval(()=>{if(authenticated&&!loading)refresh();},1600);
start().catch(()=>showLogin());
