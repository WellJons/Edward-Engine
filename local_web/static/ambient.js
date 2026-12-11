"use strict";
// Locally synthesized environmental noise, no recordings or remote resources.
// A sound starts only by explicit click; logout/hidden tab stops it.
let ambientContext=null,ambientGraph=null,ambientWanted=false,ambientEpoch=0;
function ambientUi(text){
  $("ambient-toggle").setAttribute("aria-pressed",String(ambientWanted));
  $("ambient-toggle").textContent=ambientWanted?"Выключить":"Включить";
  $("ambient-status").textContent=text;
}
function stopAmbient(){
  ambientEpoch++;ambientWanted=false;
  if(ambientGraph){
    for(const n of ambientGraph.sources){try{n.stop();}catch(_){}}
    for(const n of ambientGraph.nodes){try{n.disconnect();}catch(_){}}
    ambientGraph=null;
  }
  if(ambientContext){ambientContext.close().catch(()=>{});ambientContext=null;}
  ambientUi("Звук выключен");
}
function noiseBuffer(ctx,kind){
  const length=ctx.sampleRate*4,buffer=ctx.createBuffer(1,length,ctx.sampleRate),data=buffer.getChannelData(0);
  let brown=0,crackle=0;
  for(let i=0;i<length;i++){
    const white=Math.random()*2-1;
    brown=(brown+white*.025)/1.025;
    if(kind==="rain")data[i]=white*.55+brown*.25;
    else if(kind==="wind")data[i]=brown*2.6;
    else{
      if(Math.random()<.0009)crackle=(Math.random()*.6+.2)*(Math.random()<.5?-1:1);
      crackle*=.965;data[i]=brown*.65+white*.08+crackle;
    }
  }
  // Seamless crossfade at the loop boundary.
  const blend=Math.floor(ctx.sampleRate*.05);
  for(let i=0;i<blend;i++){
    const a=i/blend;data[length-blend+i]=data[length-blend+i]*(1-a)+data[i]*a;
  }
  return buffer;
}
async function startAmbient(){
  stopAmbient();
  const Ctx=window.AudioContext||window.webkitAudioContext;
  if(!Ctx){ambientUi("Аудио не поддерживается браузером");return;}
  if(!authenticated||document.hidden)return;
  ambientWanted=true;const g=++ambientEpoch;
  try{
    const ctx=new Ctx();ambientContext=ctx;
    await ctx.resume();
    if(g!==ambientEpoch||!authenticated||document.hidden){if(g===ambientEpoch)stopAmbient();return;}
    const kind=$("ambient-kind").value,source=ctx.createBufferSource(),filter=ctx.createBiquadFilter(),gain=ctx.createGain();
    source.buffer=noiseBuffer(ctx,kind);source.loop=true;
    filter.type=kind==="rain"?"highpass":"lowpass";filter.frequency.value=kind==="rain"?550:kind==="wind"?380:750;
    filter.Q.value=.5;
    gain.gain.value=0;
    source.connect(filter);filter.connect(gain);gain.connect(ctx.destination);
    ambientGraph={sources:[source],nodes:[source,filter,gain],gain};
    source.start();
    changeVolume();
    ambientUi("Фон включён");
  }catch(_){if(g===ambientEpoch){stopAmbient();ambientUi("Не удалось включить звук");}}
}
function changeVolume(){
  if(ambientGraph&&ambientContext){
    const volume=Number($("ambient-volume").value);
    ambientGraph.gain.gain.setTargetAtTime(Math.max(0,Math.min(35,volume))/100,ambientContext.currentTime,.12);
  }
}
$("ambient-toggle").addEventListener("click",()=>ambientWanted?stopAmbient():startAmbient());
$("ambient-volume").addEventListener("input",changeVolume);
$("ambient-kind").addEventListener("change",()=>{if(ambientWanted)startAmbient();});
document.addEventListener("visibilitychange",()=>{if(document.hidden)stopAmbient();});
window.addEventListener("pagehide",stopAmbient);
