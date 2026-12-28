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
 bandBarSync();scopeCursorDraw();
 if(!changed)return;
 // The axis labels and the sweep history are width-dependent.
 const span=wfSpan||3000;
 wfSpan=0;
 syncWaterfallAxis(span);
 scopeStamp=0;
 drawSpectrum();
 if(scopeLast)scopePaint(scopeLast);
}
function drawSpectrum(){
 const tx=txDisplayActive();
 if(tx!==displayWasTx){
  displayWasTx=tx;syncWaterfallSource();syncWaterfallView();
  document.querySelectorAll('[data-rx-legend]').forEach(el=>{el.hidden=tx;});
  const legend=$('tx-spectrum-legend');if(legend)legend.hidden=!tx;
  const c=$('waterfall');if(c)c.getContext('2d').clearRect(0,0,c.width,c.height);wfLast=null;
  fitDisplayCanvases();
 }
 if(tx){
  paintSpectrum({txOnly:true,raw:[],proc:[],tx:txAudioSpectrum||[],bandpass:false,notch:false});
  const el=$('spectrum-kind');if(el)el.textContent=txAudioSource?txAudioSource+' · app output PCM (recent peak)':'TX · no app audio tap / waiting for PCM';
  if(txAudioSpectrum)paintWaterfall(txAudioSpectrum,3000,10);
  return;
 }
 let raw=liveSpectrum,filtered=liveProcessedSpectrum,step=10;
 if(remotePage()&&remoteLastState){
  const s=remoteLastState;raw=s.raw;filtered=s.proc;step=Number(s.rawStep)||SPECTRUM_MAX_HZ/159;
  paintSpectrum({raw:s.raw||[],rawStep:s.rawStep,proc:s.proc||[],procStep:s.procStep,tx:txAudioSpectrum||[],notches:s.notches||[],notch:!!s.notch,bandpass:!!(s.band&&s.band.bandpass)});
 } else paintSpectrum();
 bandBarSync();
 const points=selectedAudioCurve(raw,filtered);
 if(points)paintWaterfall(points,3000,step);
}
let txSpectrumBusy=false,txAudioSource=null,txSpectrumLastPoll=0;
async function pollTxSpectrum(){
 const now=performance.now();if(!txDisplayActive()&&now-txSpectrumLastPoll<600)return;
 if(txSpectrumBusy)return;txSpectrumLastPoll=now;
 txSpectrumBusy=true;
 try{
  const r=await api('/api/audio/tx-spectrum');
  const was=!!txAudioSpectrum;
  txAudioSource=typeof r.source==='string'&&r.source.endsWith(' TX')?r.source:null;
  txAudioSpectrum=txAudioSource&&Array.isArray(r.points)?r.points:null;
  if(txDisplayActive()){
   syncWaterfallSource();drawSpectrum();
  }else if(was||displayWasTx!==txDisplayActive()){
   syncWaterfallSource();
   const el=$('spectrum-kind');if(el)el.textContent=live.playing?'Live · raw input AF / filtered AF (pre-gain)':'Waiting for audio';
   drawSpectrum();
  }
 }catch(e){if(txAudioSpectrum||displayWasTx!==txDisplayActive()){txAudioSpectrum=null;txAudioSource=null;syncWaterfallSource();drawSpectrum();}}
 finally{txSpectrumBusy=false;}
}
