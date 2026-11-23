// Default waterfall gesture tunes RX; TX requires an explicit selection.
// Mark/space guides and PSK occupancy must not modify decoded PCM or key PTT.
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,
 '../app/SSB_Speech_Lab_v4_2_0/ssb/interface/js/digital_tx_preview.js'),'utf8');
function fixture(mode='rtty'){
 const nodes={},calls={tx:0,rx:0,ptt:0};
 function element(id){
  if(!nodes[id])nodes[id]={
   id,hidden:false,style:{},dataset:{},value:'',textContent:'',
   attrs:{},handlers:{},classList:{toggle(){}},
   setAttribute(k,v){this.attrs[k]=v;},
   addEventListener(k,cb){this.handlers[k]=cb;},
   setPointerCapture(){},releasePointerCapture(){},
   getBoundingClientRect(){return {left:0,width:760};}
  };
  return nodes[id];
 }
 element('waterfall').width=760;
 element('digital-tone').value='875';
 element('digital-tx-tone').value='1000';
 element('digital-auto-tune').checked=true;
 const ctx={
  appMode:'digital',wfView:'audio',wfSpan:3000,document:{},$:element,
  digitalSelectedMode:()=>mode,
  digitalTxToneHz:()=>Number(element('digital-tx-tone').value),
  digitalToneHz:()=>Number(element('digital-tone').value),
  digitalToneHzClamp:v=>Math.round(Math.min(2900,Math.max(200,Number(v)))),
  digitalTxToneEditing(){},digitalTxToneCommit(){calls.tx++;},
  digitalToneEditing(){},digitalToneCommit(){calls.rx++;return Promise.resolve();},
  digitalTxMatchRx(){},digitalPskChoose(){},digitalReset(){},
  setWaterfallView:v=>{ctx.wfView=v;},
 };
 vm.runInNewContext(code,ctx);
 return {ctx,element,calls};
}
const event={button:0,pointerType:'mouse',pointerId:4,
 clientX:58+(760-73)/2,preventDefault(){},type:'pointerup'};
test('RTTY receiver visual guide shows 170 Hz spaced mark/space and RX centre',()=>{
 const {ctx,element}=fixture('rtty');
 ctx.digitalPreviewRefresh();
 assert.equal(element('digital-rx-overlay').hidden,false);
 assert.equal(element('digital-rx-mark-line').hidden,false);
 assert.equal(element('digital-rx-space-line').hidden,false);
 const a=parseFloat(element('digital-rx-mark-line').style.left);
 const b=parseFloat(element('digital-rx-space-line').style.left);
 assert.ok(a<b);
 assert.match(element('digital-rx-centre-label').textContent,/RX 875 Hz/);
 assert.equal(element('digital-rx-band').hidden,true);
});
test('PSK RX displays bandwidth and TX remains a separate explicit guide',()=>{
 const {ctx,element}=fixture('qpsk63');
 ctx.digitalPreviewRefresh();
 assert.equal(element('digital-rx-band').hidden,false);
 assert.ok(parseFloat(element('digital-rx-band').style.width)>0);
 assert.equal(element('digital-rx-mark-line').hidden,true);
 assert.equal(element('digital-tx-overlay').hidden,true);
 ctx.digitalWaterfallSetTarget('tx');
 assert.equal(element('digital-tx-overlay').hidden,false);
 assert.ok(parseFloat(element('digital-tx-band').style.width)>0);
 assert.match(element('digital-tx-preview-info').textContent,/no signal transmitted/);
});
for(const mode of ['rtty','psk31','psk63']){
 test('waterfall default click retunes '+mode+' RX without moving TX',()=>{
  const {ctx,element,calls}=fixture(mode);
  ctx.digitalTxWaterfallPointerDown(event);
  assert.equal(element('digital-tone').value,'1500');
  assert.equal(element('digital-tx-tone').value,'1000');
  ctx.digitalTxWaterfallPointerEnd(event);
  assert.equal(calls.rx,1);
  assert.equal(calls.tx,0);
  assert.equal(element('digital-tx-tone').value,'1000');
 });
}
test('Position TX switch and Option-click move TX but never RX',()=>{
 const {ctx,element,calls}=fixture('rtty');
 ctx.digitalWaterfallSetTarget('tx');
 ctx.digitalTxWaterfallPointerDown(event);
 ctx.digitalTxWaterfallPointerEnd(event);
 assert.equal(calls.tx,1);
 assert.equal(element('digital-tone').value,'875');
 ctx.digitalWaterfallSetTarget('rx');
 ctx.digitalTxWaterfallPointerDown({...event,altKey:true});
 ctx.digitalTxWaterfallPointerEnd({...event,altKey:true});
 assert.equal(calls.tx,2);
 assert.equal(calls.rx,0);
});
