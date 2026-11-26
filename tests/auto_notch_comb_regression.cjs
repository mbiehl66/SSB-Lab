// Isolated UI control/peak tracking test, synthetic FFT bins only.

const window={__ssbLiveReady:true},els={enable_notch:{checked:true},notch_manual:{checked:false},solar_comb:{checked:false},furnace_comb:{checked:false},adjacent_enable:{checked:false},notch_threshold:{value:14},band_low:{value:250},'notch-status':{}};
const $=id=>els[id],processingHighHz=()=>2950,drawSpectrum=()=>{},updateSuppressionSummary=()=>{},combEnabled=()=>els.solar_comb.checked||els.furnace_comb.checked,liveParams=()=>({enable_notch:els.enable_notch.checked});
let autoNotches=[],last=[];const live={playing:true,tracks:[],ctx:{sampleRate:48000},notchAnalyser:{fftSize:8192,frequencyBinCount:4096,getFloatFrequencyData(d){d.fill(-90);d[171]=-45;}},frontNode:{port:{postMessage:m=>{last=m.notches}}},solarNotches:[{freq:600,width:8,depth:1,kind:'solar'}],furnaceNotches:[{freq:800,width:8,depth:1,kind:'furnace'}]};
function syncSolarCombWithNotch(){
 for(const id of ['solar_comb','furnace_comb']){const cb=$(id);if(cb)cb.disabled=false;}
 if(window.__ssbLiveReady){if(!$('enable_notch').checked){live.tracks=[];live.generalNotches=[];}applyCombNotches();}
}
function setReceiverNotches(notches,solarComb){
 const manual=$('enable_notch').checked&&$('notch_manual').checked;
 const tones=[...(notches||[]),...(manual?[{freq:Number($('notch_frequency').value),width:Number($('notch_width').value),depth:1,kind:'manual'}]:[])];
 const all=(tones||[]).map(v=>typeof v==='number'?{freq:v,width:8,depth:1,kind:'tone'}:{...v,kind:v.kind||'tone'});
 if($('adjacent_enable').checked)all.push({freq:Number($('adjacent_frequency').value),width:Number($('adjacent_width').value),depth:1,kind:'adjacent'});
 const msg={notches:all,solarComb:!!solarComb};
 if(live.frontNode)live.frontNode.port.postMessage({type:'notches',...msg});
 if(live.neuralNode)live.neuralNode.port.postMessage({type:'frontNotches',...msg});
}
function applyCombNotches(){
 if(!window.__ssbLiveReady)return [];
 const solarOn=$('solar_comb').checked,furnaceOn=$('furnace_comb').checked,list=[];
 if($('enable_notch').checked&&!$('notch_manual').checked)list.push(...(live.generalNotches||[]));
 if(solarOn)list.push(...(live.solarNotches||[]));
 if(furnaceOn)list.push(...(live.furnaceNotches||[]));
 autoNotches=mergeCombNotches(list);setReceiverNotches(autoNotches,solarOn||furnaceOn);return autoNotches;
}
function mergeCombNotches(list){
 const out=[];
 for(const n of list.slice().sort((a,b)=>(b.depth||0)-(a.depth||0))){
  if(out.every(x=>Math.abs(x.freq-n.freq)>Math.max(6,Math.min(20,Math.min(x.width||8,n.width||8)*0.6))))out.push(n);
  if(out.length>=48)break;
 }
 return out;
}
function runAutoNotchScan(){
 if(!live.playing||!live.notchAnalyser)return;
 if(!$('enable_notch').checked||$('notch_manual').checked){live.tracks=[];live.generalNotches=[];return;}
 const an=live.notchAnalyser,bins=an.frequencyBinCount,fftHz=live.ctx.sampleRate/an.fftSize;
 const d=new Float32Array(bins);an.getFloatFrequencyData(d);
 const threshold=Number($('notch_threshold').value);
 const low=Math.max(120,Number($('band_low').value)),high=processingHighHz();
 let candidates=[];
 for(let k=Math.max(3,Math.ceil(low/fftHz));k<Math.min(bins-3,Math.floor(high/fftHz));k++){
  const v=d[k];if(!Number.isFinite(v)||v<-110||v<d[k-1]||v<d[k+1])continue;
  const ref=[];const radius=Math.max(14,Math.round(75/fftHz));
  for(let j=-radius;j<=radius;j+=3){const b=k+j;
   if(Math.abs(j)>4&&b>=0&&b<bins&&Number.isFinite(d[b]))ref.push(d[b]);}
  if(!ref.length)continue;ref.sort((a,b)=>a-b);
  const floor=ref[Math.floor(ref.length/2)],prominence=v-floor;
  if(prominence<threshold)continue;
  const deltaDen=d[k-1]-2*v+d[k+1];
  const frac=Math.abs(deltaDen)>1e-6?Math.max(-.5,Math.min(.5,.5*(d[k-1]-d[k+1])/deltaDen)):0;
  const half=floor+prominence*.5;
  let a=k,b=k;
  while(a>k-18&&a>1&&d[a-1]>half)a--;
  while(b<k+18&&b<bins-2&&d[b+1]>half)b++;
  const width=Math.min(55,Math.max(3,(b-a+1)*fftHz));
  const depth=Math.max(.2,Math.min(1,(prominence-threshold+4)/15));
  candidates.push({freq:(k+frac)*fftHz,score:prominence,width,depth});
 }
 candidates.sort((a,b)=>b.score-a.score);
 const chosen=[];
 for(const c of candidates){if(chosen.every(x=>Math.abs(x.freq-c.freq)>Math.max(14,c.width)))chosen.push(c);if(chosen.length>=20)break;}
 for(const tr of live.tracks)tr.matched=false;
 for(const c of chosen){let nearest=null,best=Math.max(20,c.width);
  for(const tr of live.tracks){const delta=Math.abs(c.freq-tr.freq);
   if(!tr.matched&&delta<best){nearest=tr;best=delta;}}
  if(nearest){nearest.freq=.7*nearest.freq+.3*c.freq;nearest.width=.7*nearest.width+.3*c.width;
    nearest.depth=.75*nearest.depth+.25*c.depth;nearest.count=nearest.missed?1:Math.min(15,nearest.count+1);nearest.stable=(nearest.missed===0&&Math.abs(nearest.freq-c.freq)<=7&&c.width<=18&&c.score>=threshold+8)?(nearest.stable||0)+1:0;nearest.missed=0;nearest.matched=true;}
  else live.tracks.push({...c,count:1,stable:c.width<=18&&c.score>=threshold+8?1:0,missed:0,matched:true});
 }
 for(const tr of live.tracks)if(!tr.matched){tr.missed++;tr.stable=0;}
 live.tracks=live.tracks.filter(t=>t.missed<=4).slice(0,40);
 const ready=live.tracks.filter(x=>(x.count>=8||x.stable>=3)&&x.missed<=2).sort((a,b)=>b.count-a.count).slice(0,8);
 live.generalNotches=ready.map(x=>({freq:x.freq,width:x.width,depth:x.depth,kind:'tone'}));
 applyCombNotches();
 updateSuppressionSummary(ready.length?'Auto tracking '+ready.length+' tone(s)':'No stable tone detected');
 $('notch-status').textContent=ready.length?'Automatic: '+ready.length+' notches, each with tracked frequency / width / depth':'Automatic tracking active · no persistent tone identified';
 drawSpectrum();
}
function frontEndParams(){return {...liveParams(),enable_notch:$('enable_notch').checked||combEnabled()||$('adjacent_enable').checked};}
runAutoNotchScan();runAutoNotchScan();if(last.length)throw Error('early acquisition');runAutoNotchScan();if(last.length!==1)throw Error('strong peak not acquired');
els.solar_comb.checked=true;els.furnace_comb.checked=true;els.enable_notch.checked=false;syncSolarCombWithNotch();
if(!frontEndParams().enable_notch||last.length!==2||last.some(x=>x.kind==='tone')||els.solar_comb.disabled)throw Error('independent comb');
els.solar_comb.checked=false;applyCombNotches();if(last.length!==1||last[0].kind!=='furnace')throw Error('solar off');
els.furnace_comb.checked=false;applyCombNotches();if(last.length||frontEndParams().enable_notch)throw Error('all off');
console.log('PASS: three-scan strong tone, independent combs, all off');