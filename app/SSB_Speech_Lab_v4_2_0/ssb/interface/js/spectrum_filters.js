async function updateSpectrum(){
 try{const d=await api('/api/spectrum');spectrumData=Array.isArray(d.db)?d.db.slice(0,SPECTRUM_MAX_HZ/10+1):d.db; $('spectrum-kind').textContent='Recording · mean input level (approx.)';drawSpectrum();}
 catch(e){spectrumData=null;drawSpectrum();}
}
function paintSpectrum(src={}){
 const canvas=$('spectrum');if(!canvas)return;
 const c=canvas.getContext('2d'),w=canvas.width,h=canvas.height,left=58,right=w-15,top=14,bottom=h-31;
 // Fixed absolute audio spectrum scale. Radio SSB audio sits well below 0 dBFS,
 // so -20 dBFS at the top uses the plot instead of leaving the upper half empty.
 const ymin=-120, ymax=-20, y=db=>bottom-Math.max(0,Math.min(1,(db-ymin)/(ymax-ymin)))*(bottom-top);
 c.fillStyle='#101a27';c.fillRect(0,0,w,h);
 const x=f=>left+(right-left)*Math.max(0,Math.min(SPECTRUM_MAX_HZ,f))/SPECTRUM_MAX_HZ;
 for(let db=ymax;db>=ymin;db-=20){c.strokeStyle='#294054';c.beginPath();c.moveTo(left,y(db));c.lineTo(right,y(db));c.stroke();c.fillStyle='#b2c5d0';c.font='12px sans-serif';c.textAlign='right';c.fillText(db+'',left-7,y(db)+4);}
 for(let f=0;f<=SPECTRUM_MAX_HZ;f+=500){c.strokeStyle='#293d4f';c.beginPath();c.moveTo(x(f),top);c.lineTo(x(f),bottom);c.stroke();c.fillStyle='#a9c0cd';c.font='14px sans-serif';c.textAlign='center';c.fillText((f/1000).toFixed(1),x(f),h-8);}
 const low=src.low??Number($('band_low').value),high=src.high??Number($('band_high').value);
 c.fillStyle='rgba(33,48,61,.55)';c.fillRect(left,top,x(low)-left,bottom-top);c.fillRect(x(high),top,right-x(high),bottom-top);
 c.fillStyle='rgba(67,165,203,.12)';c.fillRect(x(low),top,x(high)-x(low),bottom-top);
 const raw=src.raw??(liveSpectrum||spectrumData);
 const rawStep=src.rawStep??(liveSpectrum?SPECTRUM_MAX_HZ/Math.max(1,raw.length-1):10);
 if(raw&&raw.length){
  c.strokeStyle='#a0dcec';c.lineWidth=1.4;c.beginPath();let started=false;
  for(let i=0;i<raw.length;i++){
   const f=i*rawStep,db=raw[i];
   if(f>SPECTRUM_MAX_HZ||!Number.isFinite(db))continue;
   const yy=y(db);
   if(!started){c.moveTo(x(f),yy);started=true;}else c.lineTo(x(f),yy);
  }
  c.stroke();
 }
 const proc=src.proc??liveProcessedSpectrum;
 const procStep=src.procStep??(proc?SPECTRUM_MAX_HZ/Math.max(1,proc.length-1):0);
 if(proc&&proc.length){
  c.strokeStyle='#83d3a1';c.lineWidth=1.6;c.beginPath();let started=false;
  for(let i=0;i<proc.length;i++){
   const db=proc[i],freq=i*procStep;
   if(!Number.isFinite(db))continue;
   const yy=y(db);
   if(!started){c.moveTo(x(freq),yy);started=true;}else c.lineTo(x(freq),yy);
  }
  c.stroke();
 }
 if(src.bandpass??$('enable_bandpass').checked){
  c.strokeStyle='#53c5df';c.lineWidth=2;
  for(const f of [low,high]){c.beginPath();c.moveTo(x(f),top);c.lineTo(x(f),bottom);c.stroke();}
 }
 const manual=$('notch_manual').checked;
 const marks=src.notches??[...(manual?[{freq:Number($('notch_frequency').value),width:Number($('notch_width').value)}]:autoNotches),...($('adjacent_enable').checked?[{freq:Number($('adjacent_frequency').value),width:Number($('adjacent_width').value)}]:[])];
 if(src.notch??$('enable_notch').checked){for(const t of marks){
  c.fillStyle='rgba(241,170,76,.23)';c.fillRect(x(t.freq-(t.width||8)/2),top,Math.max(3,x(t.freq+(t.width||8)/2)-x(t.freq-(t.width||8)/2)),bottom-top);
  c.strokeStyle='#f0ae56';c.lineWidth=2;c.beginPath();c.moveTo(x(t.freq),top);c.lineTo(x(t.freq),bottom);c.stroke();
 }}
 c.strokeStyle='#61768a';c.strokeRect(left,top,right-left,bottom-top);
}
/* Waterfall: one column per spectrum scan, newest row on top. It spans the whole
   captured band (0 to Nyquist, 24 kHz at 48 kHz) from the raw input analyser so
   the IF carrier and both sidebands stay visible; file playback has no raw tap
   and falls back to the 0–4 kHz AF band. */
const WF_STOPS=[[4,10,22],[10,60,110],[20,150,160],[180,210,70],[255,255,235]];
const WF_PALETTE=(()=>{
 const p=new Array(256);
 for(let i=0;i<256;i++){
  const x=(i/255)*(WF_STOPS.length-1),j=Math.min(WF_STOPS.length-2,Math.floor(x)),f=x-j;
  const a=WF_STOPS[j],b=WF_STOPS[j+1];
  p[i]=[a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f,a[2]+(b[2]-a[2])*f];
 }
 return p;
})();
function wfColour(db){
 const t=Math.max(0,Math.min(1,(db+110)/110));
 return WF_PALETTE[Math.round(t*255)];
}
/* Radio band scope: the transceiver's own spectrum, read over CI-V. The operator
   picks which waterfall the panel shows; the choice is remembered. */
let scopeStamp=0,scopeLive=false,scopeLast=null,scopeAxisKey='';
let wfView=(()=>{try{return localStorage.getItem('ssbWaterfallView')==='audio'?'audio':'scope';}catch(e){return 'scope';}})();
function setWaterfallView(view){
 wfView=view==='audio'?'audio':'scope';
 try{localStorage.setItem('ssbWaterfallView',wfView);}catch(e){}
 syncWaterfallView();
 // The waterfall only has a measurable width once it is visible.
 fitDisplayCanvases();
 if(wfView==='audio')drawSpectrum();
}
let wfFiltered=(()=>{try{return localStorage.getItem('ssbWaterfallFiltered')!=='0';}catch(e){return true;}})();
function waterfallTitle(){return 'Audio waterfall · '+(wfFiltered?'filtered':'input');}
function syncWaterfallSource(){
 const a=$('wf-input'),b=$('wf-filtered');
 if(a)a.classList.toggle('active',!wfFiltered);
 if(b)b.classList.toggle('active',wfFiltered);
 const t=$('waterfall-title');if(t)t.textContent=waterfallTitle();
}
function setWaterfallSource(src){
 wfFiltered=src!=='input';
 try{localStorage.setItem('ssbWaterfallFiltered',wfFiltered?'1':'0');}catch(e){}
 syncWaterfallSource();
 // Keep the existing history: the next scan continues the same waterfall with
 // the other measurement instead of blanking the display.
 drawSpectrum();
}
function syncWaterfallView(){
 const scope=wfView!=='audio';
 $('panadapter').hidden=!scope;
 $('scope-axis').hidden=!scope;
 $('wf-audio-block').hidden=scope;
 $('wf-band')?.classList.toggle('active',scope);
 $('wf-audio')?.classList.toggle('active',!scope);
 const status=$('scope-availability');if(status)status.hidden=!scope;
 scopeCursorDraw();
}
function scopePaint(s){
 const c=$('panadapter');if(!c||!s.points||s.points.length<2)return;
 if(s.updated&&s.updated===scopeStamp)return;
 scopeStamp=s.updated||Date.now();
 scopeLive=true;
 scopeLast=s;
 const ctx=c.getContext('2d'),w=c.width,h=c.height,left=15,right=w-15,span=right-left,n=s.points.length;
 // Contrast against this sweep's own range: band noise and weak signals stay
 // visible instead of a near-black strip. The radio reports 0..160 levels.
 const sorted=s.points.slice().sort((a,b)=>a-b);
 const lo=sorted[Math.floor(sorted.length*0.10)],hi=sorted[Math.min(sorted.length-1,Math.floor(sorted.length*0.99))];
 const empty=hi<=lo;
 // Scroll history down one row, newest on top.
 ctx.drawImage(c,0,0,w,h-1,0,1,w,h-1);
 const img=ctx.createImageData(span,1),d=img.data;
 // A quiet band reports all-zero levels. Painting that as one flat -110 strip
 // looks like a dead scope, so fall back to a fixed 0..60 window and let the
 // few weak blips show the sweep is still running.
 const range=empty?60:Math.max(6,hi-lo);
 const floorV=empty?0:lo;
 for(let x=0;x<span;x++){
  const v=s.points[Math.min(n-1,Math.floor(x*n/span))];
  const db=-110+((v-floorV)/range)*110;
  const col=wfColour(db),o=x*4;
  d[o]=col[0];d[o+1]=col[1];d[o+2]=col[2];d[o+3]=255;
 }
 ctx.putImageData(img,left,0);
 const axis=$('scope-axis'),key=String(s.lo)+'|'+String(s.hi)+'|'+String(w);
 // The 250 ms scope poll must not destroy and recreate the axis labels.
 if(axis&&scopeAxisKey!==key){
  axis.textContent='';
  for(let k=0;k<=6;k++){
   const tick=document.createElement('span');
   tick.textContent=(Number(s.lo+(s.hi-s.lo)*k/6)/1e6).toFixed(3);
   tick.style.left=((left+(right-left)*k/6)/w*100).toFixed(3)+'%';
   if(k===0)tick.style.transform='none';
   else if(k===6)tick.style.transform='translateX(-100%)';
   axis.appendChild(tick);
  }
  scopeAxisKey=key;
 }
 scopeCursorDraw();
}
/* Blue current-frequency cursor over the band scope: a positioned element on
   top of the canvas, NOT a canvas stroke. Drawing into the canvas made the line
   part of the scroll history (a smear) and repainting between sweeps blitted a
   stale frame over newer rows. The canvas now only ever holds sweep rows. */
function scopeCursorDraw(){
 const c=$('panadapter'),cur=$('scope-cursor');
 if(!c||!cur)return;
 const s=scopeLast;
 if(!s||c.hidden||!Number.isFinite(live.rigHz)||!Number.isFinite(s.lo)||
    !Number.isFinite(s.hi)||s.hi<=s.lo){
  cur.hidden=true;
  return;
 }
 const left=15,right=c.width-15;
 const f=Math.max(0,Math.min(1,(live.rigHz-s.lo)/(s.hi-s.lo)));
 // A percentage of the canvas box: the wrapper is exactly the canvas, so the
 // line stops at the bottom of the band scope and never runs into the axis.
 cur.hidden=false;
 cur.style.left=(((left+(right-left)*f)/Math.max(1,c.width))*100).toFixed(3)+'%';
}
/* Drag the band scope to tune. The axis comes from the radio's own sweep, so a
   drag can never request a frequency outside what is displayed. */
function scopePointerHz(e){
 const s=scopeLast,c=$('panadapter');
 if(!s||!c||!Number.isFinite(s.lo)||!Number.isFinite(s.hi)||s.hi<=s.lo)return null;
 const r=c.getBoundingClientRect();
 const px=(e.clientX-r.left)*(c.width/Math.max(1,r.width));
 const left=15,right=c.width-15;
 const f=Math.max(0,Math.min(1,(px-left)/Math.max(1,right-left)));
 return quantizeRigFrequency(s.lo+f*(s.hi-s.lo));
}
let scopeDragId=null,scopeDragSent=0;
function scopeDragMove(e){
 const hz=scopePointerHz(e);if(hz==null)return;
 if(hz!==live.rigHz)updateRigBar(hz);
 const now=Date.now();
 if(now-scopeDragSent>120){scopeDragSent=now;setRigFrequency(hz);}
}
function scopeDragStart(e){
 if(!scopeLast||(e.button>0&&e.pointerType==='mouse'))return;
 e.preventDefault();
 scopeDragId=e.pointerId;
 try{$('panadapter').setPointerCapture(e.pointerId);}catch(err){}
 scopeDragMove(e);
}
function scopeDragEnd(e){
 if(scopeDragId==null||e.pointerId!==scopeDragId)return;
 scopeDragId=null;
 const hz=scopePointerHz(e);
 if(hz!=null){updateRigBar(hz);setRigFrequency(hz);}
 try{$('panadapter').releasePointerCapture(e.pointerId);}catch(err){}
}
function scopeDragCancel(e){
 if(scopeDragId==null||e.pointerId!==scopeDragId)return;
 scopeDragId=null;
}
function updateRigOwner(){
 const el=$('rig-owner');if(!el)return;
 const owner=live.radioOwner||'civ';
 el.value=['civ','flrig','kx2','kx3'].includes(owner)?owner:'civ';
 el.title=owner==='civ'?'CI-V owns the IC-7300 port · band scope available'
  :owner==='flrig'?'flrig owns the radio port · band scope unavailable'
  :'Hamlib '+owner.toUpperCase()+' · band scope unavailable';
}
async function setRadioOwner(owner){
 const previous=live.radioOwner||'civ';
 try{
  const body={owner};
  if(owner==='kx2'||owner==='kx3'){
   const saved=localStorage.getItem('ssbHamlibDevice')||'';
   const dev=prompt('Serial device for '+owner.toUpperCase()+' (for example /dev/cu.usbserial-XXXX)',saved);
   if(dev===null){updateRigOwner();return;}
   if(dev.trim()){body.device=dev.trim();localStorage.setItem('ssbHamlibDevice',body.device);}
  }
  const r=await api('/api/radio/owner','POST',body);
  live.radioOwner=r.owner||owner;updateRigOwner();
  msg(owner==='civ'?'Radio port: direct CI-V · band scope available.'
      :owner==='flrig'?'Radio port: flrig · band scope unavailable while flrig owns the port.'
      :'Radio port: Hamlib '+owner.toUpperCase()+' · band scope unavailable.');
  pollRig();
 }catch(e){
  live.radioOwner=previous;updateRigOwner();
  msg('Radio port switch failed: '+e.message,true);
  loadRadioOwner();
 }
}
async function pollMeter(){
 try{
  const m=await api('/api/rig/meter'),el=$('rig-meter');
  if(!el)return;
  if(m&&m.s!=null){
   const s=Math.round(Number(m.s)*2)/2;
   el.textContent='S-units: '+s.toFixed(1)+(m.over_s9?' +'+m.over_s9:'');
  }
  else if(m&&m.sunits)el.textContent='S-units: '+String(m.sunits).replace(/^S/,'');
  else el.textContent='S-units: —';
 }catch(e){}
}
async function loadRadioOwner(){
 try{const r=await api('/api/radio/owner');live.radioOwner=r.owner;updateRigOwner();}catch(e){}
}
async function pollScope(){
 const status=$('scope-availability');
 try{
  const s=await api('/api/scope');
  if(s&&s.available){
   if(status)status.textContent='';
   scopePaint(s);
   return;
  }
  scopeLive=false;
  if(status){
   const owner=String(s?.source||'').toLowerCase();
   status.textContent=owner==='ci-v'
    ?(s?.reason||'Waiting for CI-V scope sweep')
    :'Band scope unavailable: select Direct CI-V as radio owner';
   status.title=status.textContent;
  }
  // Missing sweeps must not reflow the display or erase the last good trace.
 }catch(e){
  if(status){status.textContent='Band scope request failed';status.title=String(e.message||e);}
 }
}
let wfLast=null,wfSpan=0,wfSource=null;
function syncWaterfallAxis(spanHz){
 const el=$('waterfall-axis');if(!el||spanHz===wfSpan)return;
 wfSpan=spanHz;
 const cw=$('waterfall'),w=cw?cw.width:760;
 const plot=Math.max(1,(w-15)-58);
 el.textContent='';
 for(let f=0;f<=spanHz+1;f+=500){
  const tick=document.createElement('span');
  tick.textContent=(f/1000).toFixed(1);
  // Same margins as the canvas plot area, so a label sits over its frequency,
  // at whatever width the display column currently has.
  tick.style.left=((58+plot*(f/spanHz))/w*100).toFixed(3)+'%';
  el.appendChild(tick);
 }
 $('waterfall-title').textContent=waterfallTitle();
 $('waterfall-span').textContent=(spanHz/1000).toFixed(1)+' kHz · −110 to 0 dBFS';
 // Rows recorded on the previous scale would read as the wrong frequencies.
 const c=$('waterfall');
 if(c)try{c.getContext('2d').clearRect(0,0,c.width,c.height);}catch(e){}
}
function paintWaterfall(points,spanHz,binHz){
 const c=$('waterfall');
 if(!c||!points||points.length<2||points===wfLast||$('wf-audio-block').hidden)return;
 // One row per new spectrum scan: repainting from a control change, an engine
 // switch, or a resize must not advance the time axis.
 wfLast=points;
 syncWaterfallAxis(spanHz);
 const ctx=c.getContext('2d'),w=c.width,h=c.height,left=58,right=w-15,span=right-left;
 // Scroll the history down one row, then write the newest row at the top.
 ctx.drawImage(c,0,0,w,h-1,0,1,w,h-1);
 const img=ctx.createImageData(span,1),d=img.data;
 // binHz is the source's own spacing (Nyquist/length for an FFT tap), not the
 // displayed span, which may be narrower than the captured band.
 const n=points.length,pxHz=spanHz/span;
 for(let x=0;x<span;x++){
  // Peak within each pixel's slice so a narrow carrier cannot fall between
  // two pixels of a 24 kHz view.
  let i0=Math.floor(x*pxHz/binHz),i1=Math.ceil((x+1)*pxHz/binHz)-1;
  i0=Math.max(0,Math.min(n-1,i0));i1=Math.max(i0,Math.min(n-1,i1));
  let peak=-Infinity;
  for(let i=i0;i<=i1;i++)if(points[i]>peak)peak=points[i];
  const col=wfColour(peak),o=x*4;
  d[o]=col[0];d[o+1]=col[1];d[o+2]=col[2];d[o+3]=255;
 }
 ctx.putImageData(img,left,0);
}
/* The display canvases keep a backing store as wide as their container, so a
   remote page on a narrow screen is not a scaled 760 px image. Returns true
   when the width actually changed and the plot must be redrawn. */
function fitCanvas(c){
 if(!c)return false;
 const avail=c.parentElement?c.parentElement.clientWidth:0;
 // A hidden part has no measurable width: keep its last real size instead of
 // snapping back to the design width and never resizing again.
 if(!(avail>0))return false;
 const w=Math.max(320,Math.floor(avail));
 if(c.width===w)return false;
 c.width=w;
 try{c.getContext('2d').clearRect(0,0,c.width,c.height);}catch(e){}
 return true;
}
function fitDisplayCanvases(){
 let changed=false;
 for(const id of ['spectrum','panadapter','waterfall'])if(fitCanvas($(id)))changed=true;
 if(!changed)return;
 // The axis labels and the sweep history are width-dependent.
 const span=wfSpan||3000;
 wfSpan=0;
 syncWaterfallAxis(span);
 scopeStamp=0;scopeAxisKey='';
 drawSpectrum();
 if(scopeLast)scopePaint(scopeLast);
}
function drawSpectrum(){
 let raw=liveSpectrum,rawStep=10;
 if(remotePage()&&remoteLastState){
  const s=remoteLastState;raw=s.raw;
  // The host packs its curve into 160 points over 3500 Hz, so the bin spacing
  // is ~22 Hz, not 10. Assuming 10 Hz squeezed the whole sweep into the left
  // half of the canvas: the remote waterfall never matched its own axis.
  rawStep=Number(s.rawStep)||SPECTRUM_MAX_HZ/159;
  paintSpectrum({raw:s.raw,rawStep:s.rawStep,proc:s.proc,procStep:s.procStep,notches:s.notches||[],notch:!!s.notch,bandpass:!!(s.band&&s.band.bandpass)});
 } else paintSpectrum();
 bandBarSync();
 // drawSpectrum also runs before `live` exists, so the raw tap is cached by liveScan.
 if(wfSource){
  // Two rows per new scan: the waterfall scrolls twice as fast as the scan
  // rate, using consecutive real scans rather than duplicated rows.
  if(live.wfDrawn!==wfSource){
   if(live.wfPrev&&live.wfPrev.points!==wfSource.points)
    paintWaterfall(live.wfPrev.points,live.wfPrev.spanHz,live.wfPrev.binHz);
   live.wfPrev=wfSource;live.wfDrawn=wfSource;
  }
  paintWaterfall(wfSource.points,wfSource.spanHz,wfSource.binHz);
 } else paintWaterfall(raw,3000,rawStep);
}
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
  // Bars share the spectrum's actual 0–SPECTRUM_MAX_HZ axis.
  const pct=v=>Math.max(0,Math.min(100,v/SPECTRUM_MAX_HZ*100));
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
  // Clicking 700 Hz under the plot sets a 700 Hz cutoff, not a scaled
  // fraction of three different input ranges.
  return Math.max(min,Math.min(max,Math.round(f*SPECTRUM_MAX_HZ/step)*step));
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
