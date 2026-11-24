/* RX signal selection and non-transmitting TX positioning over the AF waterfall.
 * Click defaults to RX. TX placement requires explicit selection or Option-click.
 * Backend native RX estimates its true tone near the approximate selected
 * frequency before starting the persistent PSK/RTTY modem (AFC stays off).
 */
let digitalTxPointerId=null,digitalPointerTarget=null,digitalWaterfallTarget='rx';

function digitalPreviewModeChanged(digital){
 digitalPreviewRefresh();
}
function digitalWaterfallSetTarget(which){
 digitalWaterfallTarget=which==='tx'?'tx':'rx';
 for(const [id,selected] of [
  ['digital-waterfall-rx',digitalWaterfallTarget==='rx'],
  ['digital-waterfall-tx',digitalWaterfallTarget==='tx']]){
  const btn=$(id);if(!btn)continue;
  btn.classList.toggle('active',selected);
  btn.setAttribute('aria-pressed',String(selected));
 }
 digitalPreviewRefresh();
}
function digitalPreviewRefresh(){
 const rxOverlay=$('digital-rx-overlay'),txOverlay=$('digital-tx-overlay');
 if(!txOverlay)return;
 const show=appMode==='digital'&&wfView==='audio';
 const showTx=show&&digitalWaterfallTarget==='tx';
 txOverlay.hidden=!showTx;
 if(rxOverlay)rxOverlay.hidden=!show;
 const info=$('digital-tx-preview-info');
 if(!show){
  if(info&&appMode==='digital')info.textContent='Select Audio waterfall to tune RX or position TX.';
  return;
 }
 const canvas=$('waterfall'),w=canvas.width,span=wfSpan||3000;
 const left=58,right=w-15,plot=Math.max(1,right-left);
 const mode=digitalSelectedMode(),tx=digitalTxToneHz(),rx=digitalToneHz();
 const rtty=mode==='rtty',psk=/^(?:q?psk)(?:31|63)$/.test(mode);
 const olivia=/^olivia_\d+_\d+$/.test(mode);
 const speed=olivia?Number(mode.split('_')[2]):mode.endsWith('63')?62.5:31.25;
 const x=hz=>Math.max(left,Math.min(right,left+plot*(hz/span)));
 const place=(id,hz,enabled)=>{
  const node=$(id);if(!node)return;
  node.hidden=!enabled;
  if(enabled)node.style.left=(100*x(hz)/w).toFixed(4)+'%';
 };
 const band=(id,hz,enabled)=>{
  const el=$(id);if(!el)return;
  el.hidden=!enabled;
  if(!enabled)return;
  const a=x(hz-speed/2),b=x(hz+speed/2);
  el.style.left=(100*a/w).toFixed(4)+'%';
  el.style.width=(100*Math.max(2,b-a)/w).toFixed(4)+'%';
 };
 // RX target is always visible; MARK/SPACE straddle the RTTY centre by 85 Hz.
 place('digital-rx-centre-line',rx,true);
 place('digital-rx-mark-line',rx-85,rtty);
 place('digital-rx-space-line',rx+85,rtty);
 band('digital-rx-band',rx,psk||olivia);
 const rxLabel=$('digital-rx-centre-label');
 if(rxLabel){
  rxLabel.textContent='RX '+rx+' Hz';
  rxLabel.style.left=(100*x(rx)/w).toFixed(4)+'%';
 }
 place('digital-tx-centre-line',tx,showTx);
 place('digital-tx-mark-line',tx-85,showTx&&rtty);
 place('digital-tx-space-line',tx+85,showTx&&rtty);
 band('digital-tx-band',tx,showTx&&psk);
 const label=$('digital-tx-centre-label');
 if(label){
  label.textContent='TX '+tx+' Hz';
  label.style.left=(100*x(tx)/w).toFixed(4)+'%';
 }
 if(info){
  const detail=rtty?'MARK '+(tx-85)+' / SPACE '+(tx+85)+' Hz':
    psk?mode.toUpperCase()+' · '+tx+' Hz (approx. occupied band)':mode.toUpperCase()+' · '+tx+' Hz';
  info.textContent='TX preview · '+detail+' · no signal transmitted';
 }
}
function digitalTxToneAtEvent(e){
 const canvas=$('waterfall'),box=canvas.getBoundingClientRect();
 const px=(e.clientX-box.left)*(canvas.width/Math.max(box.width,1));
 const f=Math.max(0,Math.min(1,(px-58)/Math.max(1,canvas.width-73)));
 return digitalToneHzClamp(f*(wfSpan||3000));
}
function digitalTxWaterfallPointerDown(e){
 if(appMode!=='digital'||wfView!=='audio'||(e.button!==0&&e.pointerType==='mouse'))return;
 const canvas=$('waterfall');
 e.preventDefault();
 digitalTxPointerId=e.pointerId;
 // Option/Alt-click can position TX even when ordinary clicks tune RX.
 digitalPointerTarget=e.altKey?'tx':digitalWaterfallTarget;
 const hz=digitalTxToneAtEvent(e);
 if(digitalPointerTarget==='rx'){
  if(typeof digitalOliviaMode==='function'&&digitalOliviaMode()){
   const status=$('digital-rx-lock');if(status)status.textContent='Release over the Olivia signal to auto-centre.';
  }else $('digital-tone').value=String(hz);
  digitalToneEditing();
 }else{
  $('digital-tx-tone').value=String(hz);
  digitalTxToneEditing();
 }
 try{canvas.setPointerCapture(e.pointerId);}catch(_){}
}
function digitalTxWaterfallPointerMove(e){
 if(digitalTxPointerId!==e.pointerId)return;
 const hz=digitalTxToneAtEvent(e);
 if(digitalPointerTarget==='rx'){
  if(!(typeof digitalOliviaMode==='function'&&digitalOliviaMode())){$('digital-tone').value=String(hz);digitalToneEditing();}
 }else{
  $('digital-tx-tone').value=String(hz);digitalTxToneEditing();
 }
}
function digitalTxWaterfallPointerEnd(e){
 if(digitalTxPointerId!==e.pointerId)return;
 const target=digitalPointerTarget;
 digitalTxPointerId=null;digitalPointerTarget=null;
 if(e.type!=='pointercancel'){
  const hz=digitalTxToneAtEvent(e);
  if(target==='rx'){
   if(typeof digitalOliviaMode==='function'&&digitalOliviaMode()){
    Promise.resolve(digitalOliviaAcquire(hz)).catch(error=>{
     const el=$('digital-status');if(el)el.textContent='Olivia acquisition failed: '+error.message;
    });
   }else{
   $('digital-tone').value=String(hz);
   const status=$('digital-rx-lock');
   if(status)status.textContent=($('digital-auto-tune')?.checked?'Acquiring':'Selecting')+' RX near '+hz+' Hz…';
   Promise.resolve(digitalToneCommit()).catch(error=>{
    const el=$('digital-status');if(el)el.textContent='RX tune failed: '+error.message;
   });
   }
  }else{
   $('digital-tx-tone').value=String(hz);
   digitalTxToneCommit();
  }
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
 canvas.addEventListener('lostpointercapture',()=>{digitalTxPointerId=null;digitalPointerTarget=null;});
 for(const [id,type,fn] of [
  ['digital-waterfall-rx','click',()=>digitalWaterfallSetTarget('rx')],
  ['digital-waterfall-tx','click',()=>digitalWaterfallSetTarget('tx')],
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
  ['digital-tx-show-waterfall','click',()=>{
   setWaterfallView('audio');digitalWaterfallSetTarget('tx');
  }],
  ['wf-audio','click',digitalPreviewRefresh],
  ['wf-band','click',digitalPreviewRefresh],
 ]){
  const el=$(id);if(el)el.addEventListener(type,fn);
 }
 digitalWaterfallSetTarget('rx');
}
digitalTxPreviewInit();
