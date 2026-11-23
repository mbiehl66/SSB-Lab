// Regression: Digital no longer silently switches off operator-selected
// blanker, notch or solar comb filters when the decoder is selected.
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const root=path.join(__dirname,'..');
const code=fs.readFileSync(path.join(root,
 'app/SSB_Speech_Lab_v4_2_0/ssb/digital/digital_ui.js'),'utf8');
const from=code.indexOf('async function setAppMode(mode){');
const to=code.indexOf('\nfunction setBandEdges(',from);
assert.ok(from>=0&&to>from);
const fn=code.slice(from,to)+'\nsetAppMode;';
function harness({blanker=true,notch=true,solar=true,remote=false}={}){
 const values={enable_blanker:{id:'enable_blanker',checked:blanker},
  enable_notch:{id:'enable_notch',checked:notch},
  solar_comb:{id:'solar_comb',checked:solar},
  'digital-status':{textContent:''}};
 const calls=[];
 const ctx={appMode:'ssb',live:{rigHz:NaN},digitalPoll:null,
  $:id=>values[id]||(()=>{throw Error('Unexpected element '+id);})(),
  remotePage:()=>remote,
  remoteCommand:data=>calls.push(['remote',data]),
  applyAppModeVisual:mode=>{ctx.appMode=mode;calls.push(['visual',mode]);},
  syncBandButtons(){},applyIfSideband(){},updateIfSideband(){},
  applyRadioSideband:()=>Promise.resolve(),toggleStage:el=>calls.push(['toggle',el.id]),
  solarCombChanged:()=>calls.push(['solar']),
  digitalLoad:async()=>{},usbDevices:async()=>{},digitalPollText(){},
  setInterval:()=>42,clearInterval(){},digitalFeedStreamWanted:()=>false,
  digitalStart:async()=>{},digitalStop:async()=>{},digitalFeedStart:async()=>{}};
 return {ctx,values,calls,setAppMode:vm.runInNewContext(fn,ctx)};
}
test('entering/leaving Digital preserves blanker, notch and solar comb',async()=>{
 const h=harness();await h.setAppMode('digital');await h.setAppMode('ssb');
 for(const name of ['enable_blanker','enable_notch','solar_comb'])
  assert.equal(h.values[name].checked,true,name+' was unexpectedly disabled');
 assert.equal(h.calls.filter(x=>['toggle','solar'].includes(x[0])).length,0);
});
test('operator explicitly changing Digital receiver filters persists on SSB return',async()=>{
 const h=harness({blanker:false,notch:true,solar:true});
 await h.setAppMode('digital');
 h.values.enable_blanker.checked=true;
 h.values.enable_notch.checked=false;
 h.values.solar_comb.checked=false;
 await h.setAppMode('ssb');
 assert.equal(h.values.enable_blanker.checked,true);
 assert.equal(h.values.enable_notch.checked,false);
 assert.equal(h.values.solar_comb.checked,false);
});
test('remote mode selection forwards to host without changing local filters',async()=>{
 const h=harness({remote:true});
 await h.setAppMode('digital');
 assert.equal(h.calls.filter(x=>x[0]==='remote').length,1);
 assert.equal(h.values.enable_notch.checked,true);
});
