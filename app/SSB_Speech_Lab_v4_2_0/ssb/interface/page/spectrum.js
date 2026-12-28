function paintSpectrum(src={}){
 const canvas=$('spectrum');if(!canvas)return;
 const c=canvas.getContext('2d'),w=canvas.width,h=canvas.height,left=58,right=w-15,top=14,bottom=h-31;
 // Fixed absolute audio spectrum scale including full-level TX/RX output.
 const ymin=-120, ymax=0, y=db=>bottom-Math.max(0,Math.min(1,(db-ymin)/(ymax-ymin)))*(bottom-top);
 c.fillStyle='#101a27';c.fillRect(0,0,w,h);
 const x=f=>left+(right-left)*Math.max(0,Math.min(SPECTRUM_MAX_HZ,f))/SPECTRUM_MAX_HZ;
 for(let db=ymax;db>=ymin;db-=20){c.strokeStyle='#294054';c.beginPath();c.moveTo(left,y(db));c.lineTo(right,y(db));c.stroke();c.fillStyle='#b2c5d0';c.font='12px sans-serif';c.textAlign='right';c.fillText(db+'',left-7,y(db)+4);}
 for(let f=0;f<=SPECTRUM_MAX_HZ;f+=500){c.strokeStyle='#293d4f';c.beginPath();c.moveTo(x(f),top);c.lineTo(x(f),bottom);c.stroke();c.fillStyle='#a9c0cd';c.font='14px sans-serif';c.textAlign='center';c.fillText((f/1000).toFixed(1),x(f),h-8);}
 const low=src.low??Number($('band_low').value),high=src.high??Number($('band_high').value);
 if(!src.txOnly){
 c.fillStyle='rgba(33,48,61,.55)';c.fillRect(left,top,x(low)-left,bottom-top);c.fillRect(x(high),top,right-x(high),bottom-top);
 c.fillStyle='rgba(67,165,203,.12)';c.fillRect(x(low),top,x(high)-x(low),bottom-top);
 }
 const raw=src.raw??(liveSpectrum||spectrumData);
 const rawStep=src.rawStep??(liveSpectrum&&raw?.length?SPECTRUM_MAX_HZ/Math.max(1,raw.length-1):10);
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
 const tx=src.tx??txAudioSpectrum;
 const overlay=(values,step,color)=>{if(!values?.length)return;c.strokeStyle=color;c.lineWidth=1.8;c.beginPath();let started=false;for(let i=0;i<values.length;i++){if(!Number.isFinite(values[i]))continue;const xx=x(i*step),yy=y(values[i]);if(!started){c.moveTo(xx,yy);started=true;}else c.lineTo(xx,yy);}c.stroke();};
 overlay(tx,src.txStep||10,'#f4a45d');
 if(src.bandpass??$('enable_bandpass').checked){
  c.strokeStyle='#53c5df';c.lineWidth=2;
  for(const f of [low,high]){c.beginPath();c.moveTo(x(f),top);c.lineTo(x(f),bottom);c.stroke();}
 }
 const manual=$('notch_manual').checked;
 const marks=src.notches??[...(manual?[{freq:Number($('notch_frequency').value),width:Number($('notch_width').value)}]:autoNotches),...($('adjacent_enable').checked?[{freq:Number($('adjacent_frequency').value),width:Number($('adjacent_width').value)}]:[])];
 if(src.notch??($('enable_notch').checked||combEnabled()||$('adjacent_enable').checked)){for(const t of marks){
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
let scopeStamp=0,scopeLive=false,scopeLast=null;
let wfView=(()=>{try{return localStorage.getItem('ssbWaterfallView')==='audio'?'audio':'scope';}catch(e){return 'scope';}})();
function setWaterfallView(view){
 wfView=view==='audio'?'audio':'scope';
 try{localStorage.setItem('ssbWaterfallView',wfView);}catch(e){}
 syncWaterfallView();
 // The waterfall only has a measurable width once it is visible.
 fitDisplayCanvases();
 if(wfView==='audio')drawSpectrum();
}
let wfAudioSource=(()=>{try{return localStorage.getItem('ssbWaterfallAudioSource')==='input'?'input':'filtered';}catch(e){return 'filtered';}})();
function waterfallTitle(){return 'Audio waterfall · '+(txDisplayActive()?(txAudioSource||'TX · no app audio tap'):wfAudioSource);}
function syncWaterfallSource(){
 for(const src of ['input','filtered']){const b=$('wf-'+src);if(b){b.classList.toggle('active',!txDisplayActive()&&wfAudioSource===src);b.disabled=txDisplayActive();}}
 const t=$('waterfall-title');if(t)t.textContent=waterfallTitle();
}
function setWaterfallSource(src){
 if(!['input','filtered'].includes(src))return;
 wfAudioSource=src;
 try{localStorage.setItem('ssbWaterfallAudioSource',src);}catch(e){}
 syncWaterfallSource();drawSpectrum();
}
function selectedAudioCurve(raw,filtered){
 return wfAudioSource==='input'?raw:filtered;
}
function syncWaterfallView(){
 const scope=wfView!=='audio'&&!txDisplayActive();
 $('panadapter').hidden=!scope;
 $('rig-band-track').hidden=!scope;
 $('scope-axis').hidden=!scope;
 $('wf-audio-block').hidden=scope;
 $('wf-band')?.classList.toggle('active',scope);
 $('wf-audio')?.classList.toggle('active',!scope);
 scopeCursorDraw();
}
// ATT can collapse the quantized CI-V waveform into a narrow range. Lift
// nonzero bins only; never invent RF energy for a zero-valued sample.
function scopeDisplayDb(v,floorV,range,att){
 if(!att)return -110+((v-floorV)/range)*110;
 if(v<=0)return -110;
 const t=Math.max(0,Math.min(1,(v-Math.max(0,floorV-1))/Math.max(2,range)));
 return -110+110*(.16+.84*Math.sqrt(t));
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
  const db=scopeDisplayDb(v,floorV,range,rxGainMode==='att');
  const col=wfColour(db),o=x*4;
  d[o]=col[0];d[o+1]=col[1];d[o+2]=col[2];d[o+3]=255;
 }
 ctx.putImageData(img,left,0);
 const axis=$('scope-axis');
 if(axis){
  axis.textContent='';
  // Edges plus five intermediate values; 1 kHz resolution (no 100 Hz digit).
  for(let k=0;k<=6;k++){
   const tick=document.createElement('span');
   tick.textContent=(Number(s.lo+(s.hi-s.lo)*k/6)/1e6).toFixed(3);
   tick.style.left=((left+(right-left)*k/6)/w*100).toFixed(3)+'%';
   if(k===0)tick.style.transform='none';
   else if(k===6)tick.style.transform='translateX(-100%)';
   axis.appendChild(tick);
  }
 }
 syncWaterfallView();
 scopeCursorDraw();
}
/* Blue current-frequency cursor over the band scope: a positioned element on
   top of the canvas, NOT a canvas stroke. Drawing into the canvas made the line
   part of the scroll history (a smear) and repainting between sweeps blitted a
   stale frame over newer rows. The canvas now only ever holds sweep rows. */
function plotFraction(value,lo,hi){return Math.max(0,Math.min(1,(value-lo)/(hi-lo)));}
function rigMarkerWidthPct(lo,hi){return Math.max(.5,Math.min(100,3000/(hi-lo)*100));}
let rigTrackReady=false;
function syncRigTrackGeometry(){
 if(!rigTrackReady)return;
 const track=$('rig-band-track'),canvas=$('panadapter'),tick=$('rig-band-tick');
 if(!track||!canvas||!tick||!Number.isFinite(live.rigHz)||!live.rigBand)return;
 const s=scopeLast,valid=s&&Number.isFinite(s.lo)&&Number.isFinite(s.hi)&&s.hi>s.lo&&live.rigHz>=s.lo&&live.rigHz<=s.hi;
 // Use the radio's reported scope edges, not the nominal amateur band edges.
 const view=valid?{lo:s.lo,hi:s.hi}:bandViewFor(live.rigBand,appMode);
 live.rigBandView=view;
 const inset=(1+15/Math.max(1,canvas.width)*Math.max(0,canvas.getBoundingClientRect().width-2));
 track.style.marginLeft=inset+'px';track.style.marginRight=inset+'px';
 $('rig-band-zone').style.width='100%';tick.style.width=rigMarkerWidthPct(view.lo,view.hi)+'%';tick.style.left=(100*plotFraction(live.rigHz,view.lo,view.hi))+'%';
 setText('rig-band-range',(view.lo/1e6).toFixed(3)+'–'+(view.hi/1e6).toFixed(3)+' MHz');
}
function scopeCursorDraw(){
 syncRigTrackGeometry();
 const c=$('panadapter'),cur=$('scope-cursor');
 if(!c||!cur)return;
 const s=scopeLast;
 if(!s||c.hidden||!Number.isFinite(live.rigHz)||!Number.isFinite(s.lo)||
    !Number.isFinite(s.hi)||s.hi<=s.lo){
  cur.hidden=true;
  return;
 }
 const left=15,right=c.width-15;
 const f=plotFraction(live.rigHz,s.lo,s.hi);
 // A percentage of the canvas box: the wrapper is exactly the canvas, so the
 // line stops at the bottom of the band scope and never runs into the axis.
 cur.hidden=false;
 const width=c.getBoundingClientRect().width;
 cur.style.left=(1+(width-2)*(left+(right-left)*f)/Math.max(1,c.width))+'px';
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
