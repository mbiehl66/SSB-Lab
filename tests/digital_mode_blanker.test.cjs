// Native Node regression for digital mode's impulse-blanker default and SSB restoration.
// Run: node --test tests/digital_mode_blanker.test.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const path = require('node:path');

const ROOT = path.join(__dirname, '..');
const source = readFileSync(path.join(ROOT,
  'app/SSB_Speech_Lab_v4_2_0/ssb/digital/digital_ui.js'), 'utf8');
const html = readFileSync(path.join(ROOT,
  'app/SSB_Speech_Lab_v4_2_0/ssb/interface/interface.html'), 'utf8');
const from = source.indexOf('async function setAppMode(mode){');
const to = source.indexOf('\nfunction setBandEdges(',from);
assert(from>=0&&to>from, 'setAppMode must be present');
const fnSource = source.slice(from,to)+'\nsetAppMode;';

function harness(initialBlanker, remote=false, vad='cnn_gru'){
  const controls = {
    enable_blanker:{id:'enable_blanker',checked:initialBlanker},
    enable_notch:{id:'enable_notch',checked:true},
    solar_comb:{id:'solar_comb',checked:false},
    'digital-status':{textContent:''},
    'vad-mode':{value:vad}
  };
  const calls=[];
  const ctx={
    appMode:'ssb',savedBlanker:false,savedNotch:false,savedSolar:false,
    digitalPoll:null,live:{rigHz:NaN},
    $:id=>{if(!(id in controls))throw new Error('Missing control '+id);return controls[id];},
    remotePage:()=>remote,
    remoteCommand:cmd=>calls.push(['remote',cmd]),
    applyAppModeVisual:mode=>{ctx.appMode=mode;calls.push(['visual',mode]);},
    syncBandButtons:()=>{},applyIfSideband:()=>{},
    toggleStage:el=>calls.push(['toggle',el.id,el.checked]),
    solarCombChanged:()=>calls.push(['solar']),
    digitalLoad:async()=>{},usbDevices:async()=>{},digitalPollText:()=>{},
    setInterval:()=>42,clearInterval:()=>{},
    digitalFeedStreamWanted:()=>false,digitalStart:async()=>calls.push(['start']),
    digitalStop:async()=>calls.push(['stop']),
    digitalFeedStart:async()=>{},
    stopVad:()=>calls.push(['stopVad']),
    postOutputSettings:()=>calls.push(['postOutputSettings']),
    syncRxOutput:async()=>calls.push(['syncRxOutput']),
  };
  const setAppMode=runInNewContext(fnSource,ctx,{filename:'digital_ui.js'});
  return {setAppMode,ctx,controls,calls};
}

test('Digital entry disables blanker that was ON; SSB exit restores ON',async()=>{
  const h=harness(true);
  await h.setAppMode('digital');
  assert.equal(h.controls.enable_blanker.checked,false);
  assert.equal(h.ctx.savedBlanker,true);
  assert.deepEqual(h.calls.filter(x=>x[0]==='toggle'&&x[1]==='enable_blanker').map(x=>x[2]),[false]);
  await h.setAppMode('ssb');
  assert.equal(h.controls.enable_blanker.checked,true);
  assert.deepEqual(h.calls.filter(x=>x[0]==='toggle'&&x[1]==='enable_blanker').map(x=>x[2]),[false,true]);
  assert.equal(h.calls.filter(x=>x[0]==='syncRxOutput').length,2);
});

test('Original OFF stays OFF in Digital and is restored after manual ON',async()=>{
  const h=harness(false);
  await h.setAppMode('digital');
  assert.equal(h.controls.enable_blanker.checked,false);
  assert.equal(h.ctx.savedBlanker,false);
  assert.deepEqual(h.calls.filter(x=>x[0]==='toggle'&&x[1]==='enable_blanker'),[]);
  h.controls.enable_blanker.checked=true; // user explicitly overrides the digital default
  await h.setAppMode('ssb');
  assert.equal(h.controls.enable_blanker.checked,false);
  assert.deepEqual(h.calls.filter(x=>x[0]==='toggle'&&x[1]==='enable_blanker').map(x=>x[2]),[false]);
});

test('Manual blanker re-enable in Digital remains permitted; SSB restores prior ON',async()=>{
  const h=harness(true);
  await h.setAppMode('digital');
  h.controls.enable_blanker.checked=true; // manual override
  assert.equal(h.controls.enable_blanker.checked,true);
  await h.setAppMode('ssb');
  assert.equal(h.controls.enable_blanker.checked,true);
});

test('Remote page forwards mode transition and does not locally alter controls',async()=>{
  const h=harness(true,true);
  await h.setAppMode('digital');
  assert.equal(h.ctx.appMode,'digital');
  assert.equal(h.controls.enable_blanker.checked,true); // remote state follows host snapshots
  assert.equal(h.calls.filter(x=>x[0]==='toggle').length,0);
  assert.equal(h.calls.filter(x=>x[0]==='remote').length,1);
});

test('Main UI has a dedicated savedBlanker state variable',()=>{
  assert.match(html,/let appMode='ssb',savedBlanker=false,savedNotch=false/);
});

test('QSO buffer shuts off before digital decoding and resumes when returning to SSB',async()=>{
  const h=harness(true,false,'qso');
  await h.setAppMode('digital');
  assert.ok(h.calls.findIndex(x=>x[0]==='stopVad')>=0);
  assert.ok(h.calls.findIndex(x=>x[0]==='stopVad')<h.calls.findIndex(x=>x[0]==='start'));
  await h.setAppMode('ssb');
  assert.equal(h.calls.filter(x=>x[0]==='postOutputSettings').length,1);
});
test('Existing VAD mode is not stopped by the QSO-specific transition',async()=>{
  const h=harness(true,false,'cnn_gru');
  await h.setAppMode('digital');
  await h.setAppMode('ssb');
  assert.equal(h.calls.filter(x=>x[0]==='stopVad'||x[0]==='postOutputSettings').length,0);
});

// Reparent the existing controls, not clones; expanded panels and values survive.
test('Signal chain follows digital text panel in Digital and workspace in SSB',()=>{
  const names=['workspace-top','signal-path','stage-panels','digital-panel','version-status'];
  const nodes=Object.fromEntries(names.map(id=>[id,{id}]));
  const order=names.map(id=>nodes[id]);
  for(const el of order){
    Object.defineProperty(el,'nextElementSibling',{get(){return order[order.indexOf(el)+1]||null;}});
    el.after=(...items)=>{
      for(const item of items)order.splice(order.indexOf(item),1);
      order.splice(order.indexOf(el)+1,0,...items);
    };
  }
  const begin=source.indexOf('function placeSignalChain(digital){');
  const end=source.indexOf('function applyAppModeVisual(mode){',begin);
  assert.ok(begin>=0&&end>begin);
  const place=runInNewContext(source.slice(begin,end)+'\nplaceSignalChain;',{$:id=>nodes[id]});
  const ids=()=>order.map(el=>el.id);
  place(true);
  assert.deepEqual(ids(),['workspace-top','digital-panel','signal-path','stage-panels','version-status']);
  place(true);
  assert.deepEqual(ids(),['workspace-top','digital-panel','signal-path','stage-panels','version-status']);
  place(false);
  assert.deepEqual(ids(),names);
  assert.equal(order[1],nodes['signal-path']);
  assert.equal(order[2],nodes['stage-panels']);
});
