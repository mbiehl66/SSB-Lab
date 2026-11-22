/* Non-transmitting AFSK/PSK/CW TX positioning on the received AF waterfall.
 * The waterfall displays RX audio frequencies. Overlay elements remain fixed
 * over scrolling pixels: never paint the TX guide into sweep history.
 */
let digitalPriorWaterfallView=null, digitalTxPointerId=null;
function digitalPreviewModeChanged(digital){
 if(digital){
  if(digitalPriorWaterfallView===null)digitalPriorWaterfallView=wfView;
  if(wfView!=='audio')setWaterfallView('audio');
 }else if(digitalPriorWaterfallView!==null){
  const restore=digitalPriorWaterfallView;
  digitalPriorWaterfallView=null;
  if(restore!==wfView)setWaterfallView(restore);
 }
 digitalPreviewRefresh();
}
function digitalPreviewRefresh(){
 const overlay=$('digital-tx-overlay');
 if(!overlay)return;
 const show=appMode==='digital'&&wfView==='audio';
 overlay.hidden=!show;
 const info=$('digital-tx-preview-info');
 if(!show){
  if(info&&appMode==='digital')info.textContent='Select Audio waterfall to position TX.';
  return;
 }
 const canvas=$('waterfall'),w=canvas.width;
 const span=wfSpan||3000;
 const left=58,right=w-15,plot=right-left;
 const mode=digitalSelectedMode(),tone=digitalTxToneHz();
 const x=hz=>Math.max(left,Math.min(right,left+plot*(hz/span)));
 const line=(id,hz,enabled)=>{
  const node=$(id);if(!node)return;
  node.hidden=!enabled;
  if(enabled)node.style.left=(100*x(hz)/w).toFixed(4)+'%';
 };
 const rtty=mode==='rtty',psk=/^(?:q?psk)(?:31|63)$/.test(mode);
 const speed=mode.endsWith('63')?62.5:31.25;
 line('digital-tx-centre-line',tone,true);
 line('digital-tx-mark-line',tone-85,rtty);
 line('digital-tx-space-line',tone+85,rtty);
 const band=$('digital-tx-band');
 if(band){
  band.hidden=!psk;
  if(psk){
   // Approximate audio occupancy guide, not a measured transmitted spectrum.
   const a=x(tone-speed/2),b=x(tone+speed/2);
   band.style.left=(100*a/w).toFixed(4)+'%';
   band.style.width=(100*Math.max(2,b-a)/w).toFixed(4)+'%';
  }
 }
 if(info){
  const detail=rtty?'MARK '+(tone-85)+' / SPACE '+(tone+85)+' Hz':
    psk?mode.toUpperCase()+' · '+tone+' Hz (approx. occupied band)':mode.toUpperCase()+' · '+tone+' Hz';
  info.textContent='TX preview · '+detail+' · no signal transmitted';
 }
 const label=$('digital-tx-centre-label');
 if(label){
  label.textContent=tone+' Hz';
  label.style.left=(100*x(tone)/w).toFixed(4)+'%';
 }
}
function digitalTxToneAtEvent(e){
 const canvas=$('waterfall'),box=canvas.getBoundingClientRect();
 const px=(e.clientX-box.left)*(canvas.width/Math.max(box.width,1));
 const f=Math.max(0,Math.min(1,(px-58)/Math.max(1,canvas.width-73)));
 const span=wfSpan||3000;
 return digitalToneHzClamp(f*span);
}
function digitalTxWaterfallPointerDown(e){
 if(appMode!=='digital'||wfView!=='audio'||(e.button!==0&&e.pointerType==='mouse'))return;
 const canvas=$('waterfall');
 e.preventDefault();
 digitalTxPointerId=e.pointerId;
 $('digital-tx-tone').value=String(digitalTxToneAtEvent(e));
 digitalTxToneEditing();
 try{canvas.setPointerCapture(e.pointerId);}catch(_){}
}
function digitalTxWaterfallPointerMove(e){
 if(digitalTxPointerId!==e.pointerId)return;
 $('digital-tx-tone').value=String(digitalTxToneAtEvent(e));
 digitalTxToneEditing();
}
function digitalTxWaterfallPointerEnd(e){
 if(digitalTxPointerId!==e.pointerId)return;
 digitalTxPointerId=null;
 if(e.type!=='pointercancel'){
  $('digital-tx-tone').value=String(digitalTxToneAtEvent(e));
  digitalTxToneCommit();
 }
 try{$('waterfall').releasePointerCapture(e.pointerId);}catch(_){}
 digitalPreviewRefresh();
}
function digitalTxPreviewInit(){
 const canvas=$('waterfall');
 if(!canvas||canvas.dataset.txPreviewBound)return;
 canvas.dataset.txPreviewBound='1';
 canvas.addEventListener('pointerdown',digitalTxWaterfallPointerDown);
 canvas.addEventListener('pointermove',digitalTxWaterfallPointerMove);
 canvas.addEventListener('pointerup',digitalTxWaterfallPointerEnd);
 canvas.addEventListener('pointercancel',digitalTxWaterfallPointerEnd);
 canvas.addEventListener('lostpointercapture',()=>{digitalTxPointerId=null;});
 for(const [id,type,fn] of [
  ['digital-tone','input',digitalToneEditing],
  ['digital-tx-tone','input',digitalTxToneEditing],
  ['digital-tx-tone','change',digitalTxToneCommit],
  ['digital-tx-match-rx','click',digitalTxMatchRx],
  ['digital-tone','change',()=>digitalToneCommit().catch(err=>{$('digital-status').textContent=err.message;})],
  ['digital-psk-bpsk','click',()=>digitalPskChoose('mod','bpsk')],
  ['digital-psk-qpsk','click',()=>digitalPskChoose('mod','qpsk')],
  ['digital-psk-31','click',()=>digitalPskChoose('rate',31)],
  ['digital-psk-63','click',()=>digitalPskChoose('rate',63)],
  ['digital-qpsk-reverse','change',()=>{if(appMode==='digital')digitalReset(false);}],
  ['digital-qpsk-tracking','change',()=>{if(appMode==='digital')digitalReset(false);}],
  ['digital-tx-show-waterfall','click',()=>{setWaterfallView('audio');digitalPreviewRefresh();}],
  ['wf-audio','click',digitalPreviewRefresh],
  ['wf-band','click',digitalPreviewRefresh]
 ]){
  const el=$(id);if(el)el.addEventListener(type,fn);
 }
 digitalPreviewRefresh();
}
digitalTxPreviewInit();
