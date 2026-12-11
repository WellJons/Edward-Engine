"use strict";
// Read-only public reference, not a simulator or narrator. All text is
// inserted as textContent. Graph coordinates are diagram layout only.
let worldRef=null,worldDigest=null,worldTab="map",worldFetch=false,worldAt=0,worldEpoch=-1;
const moodNames={neutral:"Нейтральная",court:"Двор",wilds:"Дикие земли",night:"Ночь",sanctuary:"Убежище",danger:"Опасность"};
const tabNames={map:"Атлас Хроник",people:"Знакомые персонажи",chronology:"Хронология",hero:"Эдвард"};
const fmt=v=>v==null?"Не установлено":v;
function preferences(){
  try{return JSON.parse(localStorage.getItem("edward-appearance-v1"))||{};}catch(_){return {};}
}
let prefs={size:"normal",atmosphere:true,reduced:false,...preferences()};
function applyPreferences(){
  if(!["normal","large","small"].includes(prefs.size))prefs.size="normal";
  document.body.dataset.reading=prefs.size;
  document.body.classList.toggle("reduced-effects",!!prefs.reduced);
  document.body.dataset.mood=prefs.atmosphere&&worldRef&&channel==="chronicles"?worldRef.scene.mood:"neutral";
  $("reading-size").value=prefs.size;
  $("scene-atmosphere").checked=!!prefs.atmosphere;
  $("reduce-effects").checked=!!prefs.reduced;
}
function savePreferences(){
  prefs={size:$("reading-size").value,atmosphere:$("scene-atmosphere").checked,reduced:$("reduce-effects").checked};
  try{localStorage.setItem("edward-appearance-v1",JSON.stringify(prefs));}catch(_){}
  applyPreferences();
}
for(const id of ["reading-size","scene-atmosphere","reduce-effects"])$(id).addEventListener("change",savePreferences);
$("settings-open").addEventListener("click",()=>$("settings-dialog").showModal());
$("settings-close").addEventListener("click",()=>$("settings-dialog").close());
function resetWorld(){
  worldRef=null;worldDigest=null;worldAt=0;worldEpoch=-1;
  for(const id of ["world-dialog","settings-dialog"])if($(id).open)$(id).close();
  $("world-content").replaceChildren();scenePanel();
}
function scenePanel(){
  const p=channel==="chronicles"?worldRef:null;
  $("world-scene-title").textContent=p?fmt(p.scene.title):"Ожидание режиссёра";
  $("world-scene-meta").textContent=p?[p.scene.date,p.scene.place].filter(Boolean).join(" · ")||"Дата и место не установлены":"Нет проверенного среза мира.";
  $("world-scene-description").textContent=p?fmt(p.scene.description):"Дата мира, место и видимые участники появятся после импорта.";
  $("world-scene-status").textContent=p?(p.scope==="fixture"?"Тестовые сведения":"Сверенный срез · не live"):"Канон не подключён";
  applyPreferences();
}
async function refreshWorld(force=false){
  if(!authenticated||worldFetch||(!force&&worldEpoch===epoch&&Date.now()-worldAt<15000))return;
  worldFetch=true;const g=epoch;
  try{
    const result=await api("/api/world");
    if(g!==epoch||!authenticated)return;
    const digest=result.world?.digest||null,changed=worldEpoch!==g||digest!==worldDigest;
    worldRef=result.world?.reference||null;worldDigest=digest;worldAt=Date.now();worldEpoch=g;
    scenePanel();if(changed&&$("world-dialog").open)renderWorld();
  }catch(e){if(g===epoch&&$("world-dialog").open)$("world-source").textContent=e.message;}
  finally{worldFetch=false;}
}
function openWorld(tab){
  worldTab=tab; $("world-query").value="";
  if(!$("world-dialog").open)$("world-dialog").showModal();
  renderWorld();refreshWorld(true);
}
document.querySelectorAll("[data-world-tab]").forEach(b=>b.addEventListener("click",()=>openWorld(b.dataset.worldTab)));
$("world-open").addEventListener("click",()=>openWorld("map"));
$("world-close").addEventListener("click",()=>$("world-dialog").close());
$("world-query").addEventListener("input",renderWorld);
function textCard(title,description,sub){
  const card=el("article","atlas-card");card.append(el("h3","",title));
  if(sub)card.append(el("p","atlas-sub",sub));
  card.append(el("p","atlas-description",fmt(description)));return card;
}
function svg(tag,attrs={}){
  const n=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));return n;
}
function graph(p,container,query){
  const places=p.places.filter(r=>matches(r,query)), ids=new Set(places.map(r=>r.id));
  const edges=p.routes.filter(e=>ids.has(e.from)&&ids.has(e.to));
  if(!places.length){container.append(el("p","atlas-empty","Нет известных мест по этому запросу."));return;}
  if(places.length>50){container.append(el("p","muted","Сузь поиск до 50 мест для схемы."));}
  else{
    const cols=Math.min(5,Math.ceil(Math.sqrt(places.length))),width=cols*170+40,height=Math.ceil(places.length/cols)*110+40;
    const points=new Map(places.map((r,i)=>[r.id,[105+(i%cols)*170,65+Math.floor(i/cols)*110]]));
    const canvas=svg("svg",{viewBox:"0 0 "+width+" "+height,role:"img","aria-label":"Условная схема известных мест и связей"});
    const wrap=el("div","atlas-map");wrap.append(canvas);
    const defs=svg("defs"),marker=svg("marker",{id:"atlas-arrow",markerWidth:6,markerHeight:6,refX:5,refY:3,orient:"auto"});
    marker.append(svg("path",{d:"M0 0 L6 3 L0 6 Z",fill:"#a58c59"}));defs.append(marker);canvas.append(defs);
    for(const edge of edges){
      const [x,y]=points.get(edge.from),[xx,yy]=points.get(edge.to),dx=xx-x,dy=yy-y,d=Math.hypot(dx,dy);
      canvas.append(svg("line",{x1:x+dx/d*17,y1:y+dy/d*17,x2:xx-dx/d*20,y2:yy-dy/d*20,stroke:"#a58c59","stroke-width":1.2,"stroke-dasharray":"5 4","marker-end":"url(#atlas-arrow)"}));
    }
    const detail=el("div","map-detail");
    for(const place of places){
      const [x,y]=points.get(place.id),node=svg("g",{tabindex:"0",role:"button","aria-label":place.name,class:"map-node"});
      node.append(svg("circle",{cx:x,cy:y,r:15,fill:"#27392f",stroke:"#bca574","stroke-width":1.5}));
      node.append(svg("circle",{cx:x,cy:y,r:4,fill:"#c8ad78"}));
      const label=svg("text",{x,y:y+32,"text-anchor":"middle",fill:"#d8d2bf","font-size":11});label.textContent=place.name.length>21?place.name.slice(0,20)+"…":place.name;node.append(label);
      function select(){detail.replaceChildren(textCard(place.name,place.description,place.kind));
        for(const e of edges.filter(e=>e.from===place.id||e.to===place.id)){
          const from=p.places.find(r=>r.id===e.from),to=p.places.find(r=>r.id===e.to);
          detail.append(el("p","atlas-sub",from.name+" → "+to.name+(e.label?" · "+e.label:"")));
        }}
      node.addEventListener("click",select);node.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();select();}});canvas.append(node);
    }
    container.append(el("p","atlas-sub","Схема связей, не географическая карта. Положение и масштаб условны."),wrap,detail);
  }
  const grid=el("div","atlas-grid");for(const r of places)grid.append(textCard(r.name,r.description,r.kind));container.append(grid);
}
function matches(r,q){return !q||Object.values(r).filter(v=>typeof v==="string").join(" ").toLocaleLowerCase("ru").includes(q);}
function renderWorld(){
  const container=$("world-content"),p=worldRef,query=$("world-query").value.trim().toLocaleLowerCase("ru");
  container.replaceChildren();$("world-title").textContent=tabNames[worldTab];
  $("world-filters").hidden=worldTab==="hero";
  document.querySelectorAll(".atlas-tabs button").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.worldTab===worldTab)));
  $("world-source").textContent=p?(p.scope==="fixture"?"Тестовый срез":"Проверенный справочный срез")+" · версия "+p.revision+" · "+p.source+" · не живая симуляция":"Пока нет проверенных сведений. Движок не подключён.";
  if(!p){container.append(el("p","atlas-empty","Раздел заполнится после локального импорта проверенной перспективы. Неизвестные сведения не генерируются."));return;}
  if(worldTab==="map"){graph(p,container,query);return;}
  if(worldTab==="hero"){
    container.append(textCard(p.hero.name,p.hero.condition,"Известное состояние героя"));
    for(const [key,title] of [["inventory","Вещи"],["abilities","Способности"]]){
      const card=el("article","atlas-card");card.append(el("h3","",title));
      if(p.hero[key]===null)card.append(el("p","muted","Не установлено"));
      else if(!p.hero[key].length)card.append(el("p","muted","Подтверждённо отсутствуют"));
      else for(const item of p.hero[key])card.append(el("p","atlas-item",item));
      container.append(card);
    }return;
  }
  const records=(worldTab==="people"?p.people:p.chronology).filter(r=>matches(r,query));
  if(!records.length){container.append(el("p","atlas-empty","Нет записей по этому запросу."));return;}
  const grid=el("div",worldTab==="people"?"atlas-grid":"atlas-timeline");
  for(const r of records){
    const sub=worldTab==="people"?[p.scene.present.includes(r.id)?"В текущем срезе сцены":null,r.last_seen].filter(Boolean).join(" · "):r.date;
    grid.append(textCard(r.name||r.title,r.description,sub));
  }container.append(grid);
}
applyPreferences();
setInterval(()=>{if(authenticated){scenePanel();refreshWorld();}},2000);
