// TX visual overlay is a guide. Clicking it must change TX, never RX or PTT.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const code = fs.readFileSync(path.join(__dirname,
  '../app/SSB_Speech_Lab_v4_2_0/ssb/interface/js/digital_tx_preview.js'),'utf8');

function fixture(mode='rtty') {
  const nodes = {};
  function element(id) {
    if (!nodes[id]) nodes[id] = {
      id, hidden:false, style:{}, dataset:{}, value:'', textContent:'',
      addEventListener(){}, setPointerCapture(){}, releasePointerCapture(){},
      getBoundingClientRect(){return {left:0,width:760}}
    };
    return nodes[id];
  }
  element('waterfall').width = 760;
  element('digital-tone').value = '875'; // active RX stays independent
  element('digital-tx-tone').value = '1000';
  let txEdits=0, txCommits=0, rxCommits=0;
  const ctx = {
    document:{}, appMode:'digital', wfView:'audio', wfSpan:3000,
    $:element,
    digitalSelectedMode:()=>mode,
    digitalTxToneHz:()=>Number(element('digital-tx-tone').value),
    digitalToneHzClamp:v=>Math.round(Math.min(2900,Math.max(200,Number(v)))),
    digitalTxToneEditing:()=>{txEdits++},
    digitalTxToneCommit:()=>{txCommits++},
    digitalToneHz:()=>{rxCommits++;return 875},
    digitalTxMatchRx:()=>{},
    digitalPskChoose:()=>{},
    digitalToneEditing:()=>{},
    digitalToneCommit:()=>{},
    digitalReset:()=>{},
    setWaterfallView:v=>{ctx.wfView=v;},
    get txEdits(){return txEdits},
    get txCommits(){return txCommits},
    get rxCommits(){return rxCommits},
  };
  vm.runInNewContext(code,ctx);
  return {ctx,nodes,element};
}

test('RTTY preview draws both 170 Hz separated mark and space',()=>{
  const {ctx,element} = fixture('rtty');
  ctx.digitalPreviewRefresh();
  assert.equal(element('digital-tx-overlay').hidden,false);
  assert.equal(element('digital-tx-mark-line').hidden,false);
  assert.equal(element('digital-tx-space-line').hidden,false);
  const a = parseFloat(element('digital-tx-mark-line').style.left);
  const b = parseFloat(element('digital-tx-space-line').style.left);
  assert.ok(a<b);
  assert.match(element('digital-tx-preview-info').textContent,/MARK 915 \/ SPACE 1085 Hz/);
  assert.equal(element('digital-tx-band').hidden,true);
});
test('PSK preview shows bandwidth without adding an actual received signal',()=>{
  const {ctx,element}=fixture('qpsk63');
  ctx.digitalPreviewRefresh();
  assert.equal(element('digital-tx-band').hidden,false);
  assert.ok(parseFloat(element('digital-tx-band').style.width)>0);
  assert.equal(element('digital-tx-mark-line').hidden,true);
  assert.match(element('digital-tx-preview-info').textContent,/no signal transmitted/);
});
test('waterfall pointer places TX signal but leaves receive tuning intact',()=>{
  const {ctx,element}=fixture('psk31');
  const e={button:0,pointerType:'mouse',pointerId:4,clientX:58+(760-73)/2,
           preventDefault(){}};
  ctx.digitalTxWaterfallPointerDown(e);
  assert.equal(element('digital-tx-tone').value,'1500');
  assert.equal(element('digital-tone').value,'875');
  ctx.digitalTxWaterfallPointerEnd({...e,type:'pointerup'});
  assert.equal(ctx.txCommits,1);
  assert.equal(element('digital-tone').value,'875');
  assert.equal(ctx.rxCommits,0);
});
