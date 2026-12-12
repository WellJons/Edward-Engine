"use strict";
const $=id=>document.getElementById(id);
let channel="chronicles", rows=new Map(), hasMore=false, active=null, status=null, epoch=0;
let loading=false, submitting=false, authenticated=false, refreshing=false, olderLoading=false;
const noteDrafts={chronicles:null,sandbox:null};let overview=null,overviewBusy=false,overviewAt=0,focusMode=false,inspectorOpen=window.innerWidth>1050;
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
  if($("bookmarks-dialog").open)$("bookmarks-dialog").close();
  noteDrafts.chronicles=noteDrafts.sandbox=null;overview=null;
  if(typeof resetWorld==="function")resetWorld();
  if(typeof stopAmbient==="function")stopAmbient();
  $("note-text").value="";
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
    (channel==="sandbox"&&!status?.provider?.configured&&!status?.sandbox_model)||!$("text").value.trim();
  $("older").hidden=!hasMore;$("older").disabled=olderLoading;
  $("empty").hidden=rows.size>0;
  // The initial restored scene is already player-facing in the public atlas.
  // Show its exact endpoint before the first action, not a generated prologue.
  const intro=$("empty").querySelector("p:not([class])");
  if(intro){
    const opening=channel==="chronicles"&&status?.director?.restored_local&&typeof worldRef!=="undefined"&&worldRef?.revision===0?worldRef.scene.description:null;
    intro.textContent=opening||"Здесь начинается новая страница летописи. Архив хранит каждый подтверждённый ход.";
  }
  if(channel==="chronicles"){
    $("heading").textContent="Летопись";
    $("notice").textContent=status?.director?.mode==="native_rehearsal"?
      (status.director.restored_local?"Хроники Эдварда · восстановленная сцена · сохранено ходов: "+status.director.revision+" · локальная копия канона.":
      "Репетиция Concordia / Talemate · сохранено ходов: "+status.director.revision+(status.director.quality_required?" · строгий контроль качества. Не канон.":" · тестовая история. Не канон.")):
      "Режиссёрский контур пока не подключён. Действия сохраняются в очереди; канон не меняется.";
    $("text").placeholder="Что делает или говорит Эдвард?";
  }else{
    $("heading").textContent="Песочница";
    $("notice").textContent=status?.provider?.kind==="astra"?
      "Astra · общий контекст, возможен расход кредитов. Только тестовые сообщения без закрытого канона.":status?.sandbox_model?
      "Локальная модель: "+status.sandbox_model+" · отдельная история, не канон. Модель получает ограниченный контекст последних сообщений.":
      "Песочница выключена. Подключи Astra (--astra-bridge) или Ollama (--model).";
    $("text").placeholder="Напиши локальной модели…";
  }
  document.querySelector(".composer-tools").hidden=channel!=="chronicles";
  updateDirectorProgress();
  updateInspector();
  for(const name of ["chronicles","sandbox"]){
    $(name).classList.toggle("selected",name===channel);
    if(name===channel)$(name).setAttribute("aria-current","page");else $(name).removeAttribute("aria-current");
  }
}
function formatDate(raw){
  const d=new Date(raw);if(Number.isNaN(d.getTime()))return "";
  return new Intl.DateTimeFormat("ru-RU",{day:"numeric",month:"short",year:"numeric",hour:"2-digit",minute:"2-digit"}).format(d);
}
// Chronicle typography is presentation-only. Never interpret story text as HTML.
function storyProse(text){
  const node=el("div","bubble story-prose");
  for(const block of String(text??"").replace(/\r\n?/g,"\n").split(/\n[ \t]*\n+/)){
    if(!block.trim())continue;
    const lines=block.split("\n");let paragraph=null;
    for(const line of lines){
      const speech=/^\s*[—–]\s+/.test(line);
      const heading=/^\s*\*\*[^*\n]{1,80}\*\*\s*$/.test(line);
      if(!paragraph||speech||heading||paragraph.classList.contains("story-dialogue")||paragraph.classList.contains("story-speaker")){
        paragraph=el("p",heading?"story-speaker":speech?"story-dialogue":"story-paragraph");
        node.append(paragraph);
      }else paragraph.append(document.createElement("br"));
      // Only explicit balanced emphasis tokens; text nodes escape all markup.
      for(const token of line.split(/(\*\*[^*\n]+\*\*)/g)){
        if(token.startsWith("**")&&token.endsWith("**")&&token.length>4)paragraph.append(el("strong","",token.slice(2,-2)));
        else paragraph.append(document.createTextNode(token));
      }
    }
  }
  return node;
}
function bubble(role,text,time,revision=null){
  const node=el("div","entry "+role);
  node.append(el("span","meta",role==="user"?"Ты · "+time:
    (channel==="chronicles"?(revision?(status?.director?.restored_local?"Хроники · ход ":"Тестовая сцена · ход ")+revision:"Черновик режиссёра · не канон"):status?.provider?.kind==="astra"?"Astra · песочница":"Локальная модель")+" · "+time));
  node.append(role==="assistant"&&channel==="chronicles"?storyProse(text):el("div","bubble",text));return node;
}
function render(){
  const fragment=document.createDocumentFragment();
  for(const r of Array.from(rows.values()).sort((a,b)=>a.id-b.id)){
    const turn=el("article","turn");
    const tools=el("div","turn-tools");
    const pin=el("button","",r.bookmarked?"★ Избранное":"☆ Запомнить");pin.type="button";pin.setAttribute("aria-pressed",String(!!r.bookmarked));pin.addEventListener("click",()=>toggleBookmark(r));tools.append(pin);
    turn.append(tools);
    turn.append(bubble("user",r.user_text,formatDate(r.created_at)));
    if(r.status==="done"){
      turn.append(bubble("assistant",r.reply,formatDate(r.updated_at),r.native_revision));
      if(channel==="chronicles"&&r.native_revision){
        const feedback=el("div","turn-tools");
        if(r.style_feedback)feedback.append(el("span","meta","Оценка стиля сохранена"));
        else{
          const select=el("select","");select.setAttribute("aria-label","Оценить стиль сцены");
          const options=[["","Оценить повествование…"],["too_bookish","Слишком книжно"],["empty_phrases","Много пустых фраз"],["flat_npcs","NPC невыразительные"],["forced_drama","Натянутая драма"],["excessive_praise","Лишнее восхищение Эдом"],["slow_pacing","Медленный темп"],["agency_violation","Решили за Эда"],["weak_consequences","Слабые последствия"],["good_dialogue","Живые диалоги"],["earned_tension","Убедительное напряжение"],["natural_rhythm","Хороший ритм"],["immersive_presence","Ощущение присутствия"],["meaningful_aftermath","Хорошие последствия"]];
          for(const [value,label] of options){const o=el("option","",label);o.value=value;select.append(o);}
          select.addEventListener("change",async()=>{
            if(!select.value)return;select.disabled=true;
            try{const saved=await api("/api/story-feedback",{id:r.id,tag:select.value});
              const current=rows.get(r.id);if(current)rows.set(r.id,{...current,style_feedback:saved.tag});
              feedback.replaceChildren(el("span","meta","Оценка стиля сохранена"));
            }catch(e){feedback.append(el("span","meta",e.message));select.disabled=false;select.value="";}
          });feedback.append(select);
        }
        turn.append(feedback);
      }
    }
    else{
      const block=el("div","state "+r.status);
      block.append(el("div","",r.status==="queued"&&channel==="chronicles"?
        (status?.director?.mode==="native_rehearsal"?"Действие сохранено. Ожидает проверенного результата движка.":"Запрос сохранён. Ожидает подключения или ответа режиссёра."):labels[r.status]||r.status));
      if(r.error)block.append(el("div","",r.error));
      for(const [action,label] of [["retry","Повторить"],["cancel","Отменить"]]){
        if((action==="retry"&&channel==="sandbox"&&r.status==="error"&&status?.provider?.kind!=="astra")||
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
    const known=typeof worldDigest!=="undefined"&&worldDigest?worldDigest:"";
    const [data,latestStatus]=await Promise.all([api("/api/history?channel="+ch+"&view=1&world_digest="+encodeURIComponent(known)),api("/api/status")]);
    if(g!==epoch||ch!==channel)return;
    status={...latestStatus,director:data.director};
    if(typeof acceptWorldPage==="function")acceptWorldPage(data);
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
    refreshOverview();
  }catch(e){if(g===epoch){$("connection").textContent="Связь прервана";$("feedback").textContent=e.message;}}
  finally{refreshing=false;if(g===epoch){loading=false;state();}}
}
async function select(ch){
  if(ch===channel&&!loading)return;
  drafts[channel]=$("text").value;
  channel=ch;overview=null;overviewAt=0;
  if(typeof scenePanel==="function")scenePanel();
  $("note-text").value=noteDrafts[ch]?.body||"";epoch++;rows=new Map();hasMore=false;active=null;loading=true;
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
$("route-open").addEventListener("click",async()=>{
  try{
    const g=epoch,data=await api("/api/routes");
    if(g!==epoch||channel!=="chronicles")return;
    const select=$("route-select");select.replaceChildren();
    select.append(new Option(data.routes.length?"Выбери путь":"Нет доступных путей",""));
    for(const route of data.routes)select.append(new Option(route.name+" · "+route.minutes+" мин",route.id));
    select.hidden=false;
  }catch(e){$("feedback").textContent=e.message;}
});
$("route-select").addEventListener("change",()=>{
  const select=$("route-select");
  if(select.value){$("text").value="Перейти: "+select.value;$("text").focus();state();}
  select.hidden=true;
});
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
  if(!record||record.text!==text)record=pending[ch]={request_id:uuid(),text,...(ch==="chronicles"&&text.toLocaleLowerCase("ru")==="продолжай"?{command:"continue_world"}:{})};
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


function setLayout(){
  const shell=$("app");
  shell.classList.toggle("focus-mode",focusMode);
  shell.classList.toggle("inspector-hidden",!inspectorOpen);
  shell.classList.toggle("inspector-open",inspectorOpen);
  $("focus").setAttribute("aria-pressed",String(focusMode));
  $("inspector-toggle").setAttribute("aria-expanded",String(inspectorOpen&&!focusMode));
}
function setInspector(open){
  inspectorOpen=open;setLayout();
  if(open)refreshOverview(true);
}
$("focus").addEventListener("click",()=>{focusMode=!focusMode;setLayout();});
$("inspector-toggle").addEventListener("click",()=>setInspector(!inspectorOpen));
$("inspector-close").addEventListener("click",()=>setInspector(false));
window.matchMedia("(min-width:1051px)").addEventListener("change",e=>setInspector(e.matches));
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!$("search-dialog").open&&!$("bookmarks-dialog").open&&window.innerWidth<=1050)setInspector(false);});
$("empty-notes").addEventListener("click",()=>{setInspector(true);$("note-text").focus();});
$("empty-archive").addEventListener("click",()=>$("search-open").click());
document.querySelectorAll("[data-prefix]").forEach(b=>b.addEventListener("click",()=>{
  const t=$("text");
  if(!t.value.trim())t.value=b.dataset.prefix;
  else if(b.dataset.prefix!=="Продолжай"){
    const start=t.selectionStart,end=t.selectionEnd;
    t.setRangeText(b.dataset.prefix,start,end,"end");
  }else {$("feedback").textContent="В поле уже есть текст. Очисти его, чтобы вставить «Продолжай».";}
  t.focus();state();
}));
function updateInspector(){
  const native=channel==="chronicles"&&status?.native_provider;
  const p=native||status?.provider;
  $("provider-name").textContent=p?.label||"Не подключён";
  $("provider-state").textContent=p?.kind==="astra"?
    (["ready","connected"].includes(p.connection)?(p.busy?"Astra генерирует":"Мост на связи"):p.connection==="busy"?"Ожидание результата":p.connection==="stale"?"Нет свежего сигнала":"Мост не отвечает"):
    p?.configured?"Настроен · тестовый режим":"Ожидание подключения";
  $("provider-detail").textContent=native?(status?.director?.restored_local?"Astra — единый режиссёр восстановленной истории. Notion, Concordia и Talemate; общий контекст.":"Astra для симуляции и рассказчика. Тестовая летопись; изоляция NPC не подтверждена."):p?.kind==="astra"?
    "Общий контекст Astra. Только тестовые запросы; изоляция NPC не подтверждена.":
    p?.configured?"Контекст ограничен; полная история хранится отдельно.":"Основная летопись не отправляется провайдеру.";
  for(const [id,key] of [["stat-turns","turns"],["stat-replies","replies"],["stat-bookmarks","bookmarks"],["stat-chars","chars"]])
    $(id).textContent=overview?Number(overview[key]).toLocaleString("ru-RU"):"—";
}
async function refreshOverview(force=false){
  if(!authenticated||overviewBusy||(!force&&overview&&Date.now()-overviewAt<10000))return;
  overviewBusy=true;const g=epoch,ch=channel;
  try{
    const data=await api("/api/overview?channel="+ch);
    if(g!==epoch)return;
    overview=data;overviewAt=Date.now();const draft=noteDrafts[ch];
    if(!draft||!draft.dirty){noteDrafts[ch]={...data.note,dirty:false};$("note-text").value=data.note.body;}
    else if(draft.revision!==data.note.revision)$("note-state").textContent="Изменено на другом устройстве";
    updateInspector();
  }catch(e){if(g===epoch)$("note-state").textContent=e.message;}
  finally{overviewBusy=false;}
}
$("note-text").addEventListener("input",()=>{
  const prior=noteDrafts[channel]||{revision:overview?.note?.revision||0};
  noteDrafts[channel]={...prior,body:$("note-text").value,dirty:true};
  $("note-state").textContent="Не сохранено";
});
$("note-save").addEventListener("click",async()=>{
  const ch=channel,g=epoch,draft=noteDrafts[ch];
  if(!draft||!draft.dirty)return;
  $("note-save").disabled=true;
  try{
    const saved=await api("/api/note",{channel:ch,body:draft.body,revision:draft.revision});
    if(noteDrafts[ch]===draft)noteDrafts[ch]={...saved,dirty:false};
    else noteDrafts[ch]={...noteDrafts[ch],revision:saved.revision};
    if(g===epoch){$("note-state").textContent="Сохранено";await refreshOverview(true);}
  }catch(e){if(g===epoch)$("note-state").textContent=e.message;}
  finally{$("note-save").disabled=false;}
});
async function toggleBookmark(r){
  const ch=channel,g=epoch;
  try{
    const v=await api("/api/bookmark",{channel:ch,id:r.id,enabled:!r.bookmarked});
    if(g===epoch){
      const current=rows.get(r.id);
      if(current){rows.set(r.id,{...current,bookmarked:v.bookmarked?1:0});const top=sc.scrollTop;render();sc.scrollTop=top;}
      refreshOverview(true);
    }
  }catch(e){if(g===epoch)$("feedback").textContent=e.message;}
}
let bookmarkEpoch=0,bookmarkBefore=null,bookmarkChannel="",bookmarkBusy=false;
$("bookmarks-open").addEventListener("click",()=>{
  bookmarkEpoch++;bookmarkBefore=null;bookmarkChannel=channel;bookmarkBusy=false;
  $("bookmarks-results").replaceChildren();$("bookmarks-more").hidden=true;
  $("bookmarks-dialog").showModal();loadBookmarks();
});
$("bookmarks-close").addEventListener("click",()=>$("bookmarks-dialog").close());
$("bookmarks-dialog").addEventListener("close",()=>{bookmarkEpoch++;bookmarkBusy=false;});
$("bookmarks-more").addEventListener("click",loadBookmarks);
async function loadBookmarks(){
  if(bookmarkBusy)return;
  bookmarkBusy=true;const g=bookmarkEpoch;
  $("bookmarks-info").textContent="Загрузка…";
  try{
    const data=await api("/api/bookmarks?channel="+bookmarkChannel+(bookmarkBefore?"&before="+bookmarkBefore:""));
    if(g!==bookmarkEpoch||!$("bookmarks-dialog").open)return;
    for(const r of data.turns){
      const box=el("article","result");box.append(el("div","meta","#"+r.id+" · "+formatDate(r.created_at)),el("p","",r.user_text));
      if(r.reply){const detail=el("details");detail.append(el("summary","","Прочитать ответ"),el("p","",r.reply));box.append(detail);}
      const remove=el("button","quiet","Убрать из избранного");remove.type="button";
      remove.addEventListener("click",async()=>{
        try{await api("/api/bookmark",{channel:bookmarkChannel,id:r.id,enabled:false});box.remove();
          if(channel===bookmarkChannel&&rows.has(r.id)){rows.set(r.id,{...rows.get(r.id),bookmarked:0});render();}
          refreshOverview(true);}catch(e){$("bookmarks-info").textContent=e.message;}
      });box.append(remove);$("bookmarks-results").append(box);
    }
    if(data.turns.length)bookmarkBefore=data.turns[data.turns.length-1].id;
    $("bookmarks-info").textContent=$("bookmarks-results").children.length?"Сохранённые тобой моменты":"Пока нет избранных моментов.";
    $("bookmarks-more").hidden=!data.has_more;
  }catch(e){if(g===bookmarkEpoch)$("bookmarks-info").textContent=e.message;}
  finally{if(g===bookmarkEpoch)bookmarkBusy=false;}
}
setLayout();

start().catch(()=>showLogin());

function updateDirectorProgress(){
  const d=status?.director,job=d?.job,show=channel==="chronicles"&&d?.mode==="native_rehearsal"&&!!active;
  $("director-progress").hidden=!show;
  if(!show)return;
  const stage=job?.stage||"queued";
  const label={queued:"Запрос в очереди",proposing:"Расчёт событий и действий NPC",retry_proposal:"Повтор расчёта ожидает запуска",world_review:job?.story_play?"Подготовка видимых событий":"Нужна проверка последствий",approved:job?.story_play?"События готовы":"Мир проверен",drafting:job?.story_play?"Astra пишет сцену":"Подготовка повествования",narrative_review:job?.story_play?"Сохранение сцены":d.quality_required?"Содержательная проверка сцены":"Нужна проверка текста и публикация",failed:"Обработка остановлена"}[stage]||"Ожидание";
  const detail={proposal_failed:"Расчёт не завершён",proposal_interrupted:"Расчёт прерван при перезапуске",draft_failed:"Черновик не получен",worker_configuration:"Конфигурация изменилась",world_repeat:"Повторён тот же отклонённый расчёт",specialist_review_required:"Требуется отдельная проверка события мира",player_decision_required:"Сейчас необходимо решение Эда"}[job?.error_code];
  const health=d.worker?.state==="configuration_mismatch"?" · Конфигурация обработчика отличается":!d.worker?.online?" · Обработчик вне сети":"";
  const finalLabel=stage==="narrative_review"&&d.delegated_review_job?
    ({assessing:"Повторная независимая проверка сцены",passed:"Две проверки пройдены; публикация",rejected:"Второй критик отклонил сцену; нужна проверка",failed:"Повторная проверка остановлена"}[d.delegated_review_job.stage]||null):null;
  const quality=d.quality_job;
  const qualityLabel=quality&&stage==="narrative_review"?({queued:"Критик в очереди",assessing:"Независимая проверка",rejected:"Сцена отклонена",repair_pending:"Исправление повествования",repaired:"Черновик исправлен, нужна повторная проверка",passed:"Критик завершил проверку; требуется утверждение",failed:"Проверка остановлена"}[quality.stage]||"Проверка") +" · попытка "+quality.attempt+"/3":null;
  const plannerLabel=stage==="narrative_review"&&(!quality||quality.stage==="repaired")&&d.planner_job?
    ({planning:"Восстановление личной памяти и режиссёрский план",ready:"Режиссёрский план готов; требуется проверка",failed:"Подготовка плана остановлена"}[d.planner_job.stage]||null):null;
  const worldDelegateLabel=stage==="world_review"&&d.delegated_world_job?
    ({assessing:"Независимая проверка изменений мира",passed:"Изменения мира согласованы",rejected:"Критики мира не согласны; требуется проверка",failed:"Повторная проверка мира остановлена"}[d.delegated_world_job.stage]||null):null;
  const worldLabel=stage==="world_review"&&d.world_review_job?
    ({assessing:"Проверка причинности и последствий мира",passed:"Мир проверен моделью; требуется утверждение",rejected:"Расчёт мира отклонён",failed:"Проверка мира остановлена"}[d.world_review_job.stage]||null):null;
  const sourceLabel=stage==="approved"&&d.source_direction_job?
    ({planning:"Режиссура до написания сцены",ready:"Акценты сцены готовы",failed:"Подготовка акцентов остановлена"}[d.source_direction_job.stage]||null):null;
  const provider=status?.native_provider,progress=provider?.world_progress;
  const counts=stage==="proposing"&&progress?.submitted?
    " · ответы Astra "+progress.complete+"/"+progress.submitted+
    (progress.processing?" · генерация":progress.queued?" · в очереди":progress.uncertain?" · состояние запроса не подтверждено":""):"";
  const connection=["proposing","drafting"].includes(stage)&&provider?
    (provider.connection==="stale"?" · сигнал Astra устарел":provider.connection==="offline"||provider.connection==="error"?" · мост Astra недоступен":""):"";
  $("director-stage").textContent=(sourceLabel||worldDelegateLabel||worldLabel||finalLabel||plannerLabel||qualityLabel||label)+(detail?" · "+detail:"")+health+counts+connection;
  const phase={queued:-1,proposing:0,retry_proposal:0,world_review:1,approved:1,drafting:2,narrative_review:3,failed:-1}[stage]??-1;
  document.querySelectorAll(".director-steps span").forEach((node,i)=>{
    node.dataset.state=stage==="failed"?"stopped":i<phase?"done":i===phase?"active":"waiting";
  });
}
