function bandCentreChanged(v){
 setBandCentrePosition(Number(v));
}
function setBandCentrePosition(center){
 const lo=$('band_low'),hi=$('band_high');
 const width=Math.max(50,Math.round(Number(hi.value)-Number(lo.value)));
 center=Math.max(80+width/2,Math.min(3800-width/2,Number(center)));
 let a=Math.round(center-width/2),b=a+width;
 if(b>3800){b=3800;a=b-width;}
 if(a<80){a=80;b=a+width;}
 if(a===Number(lo.value)&&b===Number(hi.value))return;
 lo.value=a;hi.value=b;
 $('band_low_out').textContent=formats.band_low(a);
 $('band_high_out').textContent=formats.band_high(b);
 syncBandCentre();
 remoteCommand({type:'band',low:a,high:b});
 if(typeof sendLiveSettings==='function')sendLiveSettings();
 syncBandButtons();
 drawSpectrum();
}
function syncBandCentre(){
 const el=$('band_shift');if(!el)return;
 const c=Math.round((Number($('band_low').value)+Number($('band_high').value))/2);
 el.value=c;const o=$('band_shift_out');if(o)o.textContent=c+' Hz';
}
/* Band centre and cutoff controls use the same display as the rig band bar:
   a track, the passband as a highlighted zone, and a tick for this control. */
function bandBarSync(){
 const lo=Number($('band_low').value),hi=Number($('band_high').value);
 const paint=(barId,val)=>{
  const bar=$(barId);if(!bar)return;
  const inp=bar.parentElement.querySelector('.band-bar-input');if(!inp)return;
  const min=Number(inp.min),max=Number(inp.max);
  const cv=$('spectrum'),scale=cv.getBoundingClientRect().width/Math.max(1,cv.width);
  bar.style.marginLeft=(58*scale)+'px';bar.style.marginRight=(15*scale)+'px';
  const pct=v=>100*plotFraction(v,0,SPECTRUM_MAX_HZ);
  const zone=bar.querySelector('.band-bar-zone'),tick=bar.querySelector('.band-bar-tick');
  const a=pct(lo),b=pct(hi);
  zone.style.left=a+'%';zone.style.width=Math.max(0,b-a)+'%';
  tick.style.left=pct(val)+'%';
  bar.setAttribute('aria-valuemin',String(min));bar.setAttribute('aria-valuemax',String(max));
  bar.setAttribute('aria-valuenow',String(Math.round(val)));bar.setAttribute('aria-valuetext',Math.round(val)+' Hz');
 };
 paint('band_shift_bar',Number($('band_shift').value));
 paint('band_low_bar',lo);
 paint('band_high_bar',hi);
}
function bandBarWire(barId){
 const bar=$(barId);if(!bar)return;
 const inp=bar.parentElement.querySelector('.band-bar-input');if(!inp)return;
 const valueAt=e=>{
  const r=bar.getBoundingClientRect(),min=Number(inp.min),max=Number(inp.max),step=Number(inp.step)||1;
  const f=Math.max(0,Math.min(1,(e.clientX-r.left)/Math.max(1,r.width)));
  return Math.max(min,Math.min(max,Math.round((f*SPECTRUM_MAX_HZ-min)/step)*step+min));
 };
 const apply=v=>{if(String(v)===inp.value)return;inp.value=v;inp.dispatchEvent(new Event('input',{bubbles:true}));};
 bar.addEventListener('pointerdown',e=>{bandDragging=true;bar.setPointerCapture(e.pointerId);apply(valueAt(e));});
 bar.addEventListener('pointerup',()=>{bandDragging=false;});
 bar.addEventListener('pointercancel',()=>{bandDragging=false;});
 bar.addEventListener('pointermove',e=>{if(bar.hasPointerCapture(e.pointerId))apply(valueAt(e));});
 bar.addEventListener('keydown',e=>{
  const step=(Number(inp.step)||1)*(e.shiftKey?10:1);let v=Number(inp.value);
  if(e.key==='ArrowLeft'||e.key==='ArrowDown')v-=step;
  else if(e.key==='ArrowRight'||e.key==='ArrowUp')v+=step;
  else if(e.key==='Home')v=Number(inp.min);
  else if(e.key==='End')v=Number(inp.max);
  else return;
  e.preventDefault();apply(Math.max(Number(inp.min),Math.min(Number(inp.max),v)));
 });
}
function bandBarsInit(){for(const id of ['band_shift_bar','band_low_bar','band_high_bar'])bandBarWire(id);bandBarSync();spectrumBandInit();}
let spectrumDrag=null,spectrumFrame=0,spectrumTarget=0;
function spectrumFrequencyAt(e){
 const cv=$('spectrum');if(!cv)return 0;
 const r=cv.getBoundingClientRect();
 const px=(e.clientX-r.left)*(cv.width/Math.max(1,r.width));
 const left=58,right=cv.width-15;
 return Math.max(0,Math.min(SPECTRUM_MAX_HZ,(px-left)/Math.max(1,right-left)*SPECTRUM_MAX_HZ));
}
function spectrumBandContains(freq){
 const lo=Number($('band_low').value),hi=Number($('band_high').value);
 return freq>=lo-8&&freq<=hi+8;
}
let spectrumEdge=null,spectrumEdgeFrame=0;
function spectrumEdgeAt(e){
 const cv=$('spectrum');if(!cv)return null;
 const r=cv.getBoundingClientRect();
 const px=(e.clientX-r.left)*(cv.width/Math.max(1,r.width));
 const left=58,right=cv.width-15;
 const x=f=>left+(right-left)*Math.max(0,Math.min(SPECTRUM_MAX_HZ,f))/SPECTRUM_MAX_HZ;
 const lo=Number($('band_low').value),hi=Number($('band_high').value);
 const dl=Math.abs(px-x(lo)),dh=Math.abs(px-x(hi)),tol=10;
 if(dl<=tol&&dl<=dh)return 'low';
 if(dh<=tol)return 'high';
 return null;
}
function applyBandEdge(mode,freq){
 const lo=$('band_low'),hi=$('band_high');
 const minW=document.body.classList.contains('digital-mode')?50:400;
 if(mode==='low'){
  const v=Math.max(Number(lo.min),Math.min(Number(hi.value)-minW,Math.round(freq)));
  if(v===Number(lo.value))return;
  lo.value=v;changeBand(lo);
 }else{
  const v=Math.min(Number(hi.max),Math.max(Number(lo.value)+minW,Math.round(freq)));
  if(v===Number(hi.value))return;
  hi.value=v;changeBand(hi);
 }
}
function queueBandEdge(mode,freq){
 spectrumEdge={mode,freq};
 if(spectrumEdgeFrame)return;
 spectrumEdgeFrame=requestAnimationFrame(()=>{spectrumEdgeFrame=0;if(spectrumEdge)applyBandEdge(spectrumEdge.mode,spectrumEdge.freq);});
}
function flushBandEdge(){
 if(spectrumEdgeFrame){cancelAnimationFrame(spectrumEdgeFrame);spectrumEdgeFrame=0;}
 if(spectrumEdge){const e=spectrumEdge;spectrumEdge=null;applyBandEdge(e.mode,e.freq);}
}
function spectrumCursorAt(e){
 const edge=spectrumEdgeAt(e);
 if(edge)return 'ew-resize';
 return spectrumBandContains(spectrumFrequencyAt(e))?'grab':'default';
}
function queueBandCentre(center){
 spectrumTarget=center;
 if(spectrumFrame)return;
 spectrumFrame=requestAnimationFrame(()=>{spectrumFrame=0;setBandCentrePosition(spectrumTarget);});
}
function flushBandCentre(center){
 if(spectrumFrame){cancelAnimationFrame(spectrumFrame);spectrumFrame=0;}
 setBandCentrePosition(center);
}
function spectrumPointerDown(e){
 if(e.button!==0&&e.pointerType==='mouse')return;
 const edge=spectrumEdgeAt(e);
 const freq=spectrumFrequencyAt(e);
 if(!edge&&!spectrumBandContains(freq))return;
 e.preventDefault();
 if(edge){
  spectrumDrag={id:e.pointerId,mode:edge};
  spectrumEdge={mode:edge,freq};
 }else{
  const lo=Number($('band_low').value),hi=Number($('band_high').value);
  spectrumDrag={id:e.pointerId,mode:'centre',startFreq:freq,startCentre:(lo+hi)/2};
  spectrumTarget=(lo+hi)/2;
 }
 bandDragging=true;
 const cv=$('spectrum');cv.style.cursor=edge?'ew-resize':'grabbing';
 try{cv.setPointerCapture(e.pointerId);}catch(err){}
}
function spectrumPointerMove(e){
 const cv=$('spectrum');
 if(!spectrumDrag){
  cv.style.cursor=spectrumCursorAt(e);
  return;
 }
 if(e.pointerId!==spectrumDrag.id)return;
 e.preventDefault();
 if(spectrumDrag.mode==='centre')queueBandCentre(spectrumDrag.startCentre+(spectrumFrequencyAt(e)-spectrumDrag.startFreq));
 else queueBandEdge(spectrumDrag.mode,spectrumFrequencyAt(e));
}
function spectrumPointerEnd(e){
 if(!spectrumDrag||e.pointerId!==spectrumDrag.id)return;
 if(spectrumDrag.mode==='centre')flushBandCentre(spectrumDrag.startCentre+(spectrumFrequencyAt(e)-spectrumDrag.startFreq));
 else{spectrumEdge={mode:spectrumDrag.mode,freq:spectrumFrequencyAt(e)};flushBandEdge();}
 const wasEdge=spectrumDrag.mode!=='centre';
 spectrumDrag=null;bandDragging=false;
 const cv=$('spectrum');cv.style.cursor=wasEdge?'ew-resize':(spectrumBandContains(spectrumFrequencyAt(e))?'grab':'default');
 try{cv.releasePointerCapture(e.pointerId);}catch(err){}
}
function spectrumPointerCancel(e){
 if(!spectrumDrag||e.pointerId!==spectrumDrag.id)return;
 // A cancelled pointer has no meaningful clientX; keep the last valid drag
 // position instead of snapping the band to zero.
 if(spectrumDrag.mode==='centre')flushBandCentre(spectrumTarget);else flushBandEdge();
 const wasEdge=spectrumDrag.mode!=='centre';
 spectrumDrag=null;bandDragging=false;
 $('spectrum').style.cursor=wasEdge?'ew-resize':'grab';
}
function spectrumBandInit(){
 const cv=$('spectrum');if(!cv||cv.dataset.bandDrag)return;
 cv.dataset.bandDrag='1';
 cv.addEventListener('pointerdown',spectrumPointerDown);
 cv.addEventListener('pointermove',spectrumPointerMove);
 cv.addEventListener('pointerup',spectrumPointerEnd);
 cv.addEventListener('pointercancel',spectrumPointerCancel);
 cv.addEventListener('pointerleave',()=>{if(!spectrumDrag)cv.style.cursor='default';});
 cv.addEventListener('lostpointercapture',()=>{
  if(!spectrumDrag)return;
  flushBandCentre(spectrumTarget);
  spectrumDrag=null;bandDragging=false;cv.style.cursor='grab';
 });
}
function changeBand(el){
 const lo=$('band_low'),hi=$('band_high');
 const minW=document.body.classList.contains('digital-mode')?50:400;
 if(Number(hi.value)-Number(lo.value)<minW){
  if(el===lo)hi.value=Math.min(3800,Number(lo.value)+minW);
  else lo.value=Math.max(80,Number(hi.value)-minW);
 }
 remoteCommand({type:'band',low:Number(lo.value),high:Number(hi.value)});
 updateControl(lo);updateControl(hi);syncBandCentre();syncBandButtons();
 drawSpectrum();
}
function bandAround(c,w){
 let a=Math.round(c-w/2),b=a+w;
 if(a<80){b+=80-a;a=80;}
 if(b>3800){a-=b-3800;b=3800;}
 a=Math.max(80,a);b=Math.min(3800,b);
 return [a,b];
}
function setDefaultBand(){
 // A predictable 3.0 kHz ceiling at the usual speech band, regardless of
 // whatever band position was left in the saved session.  No audio above
 // 3 kHz: the receiver signal never extends past that here.
 const lo=$('band_low'),hi=$('band_high');
 lo.value=80;hi.value=3000;
 $('band_low_out').textContent=formats.band_low(80);
 $('band_high_out').textContent=formats.band_high(3000);
 syncBandCentre();syncBandButtons();drawSpectrum();
}
function setBandPreset(widthKhz){
 if(remoteCommand({type:'preset',value:widthKhz}))return;
 const w=Math.round(widthKhz*1000);
 const edges={2000:[500,2500],2400:[300,2700],2700:[150,2850],3000:[80,3000]};
 const [a,b]=edges[w]||[Math.max(80,3000-w),3000];
 $('band_low').value=a;$('band_high').value=b;
 updateControl($('band_low'));updateControl($('band_high'));
 syncBandCentre();syncBandButtons();
 drawSpectrum();
}
