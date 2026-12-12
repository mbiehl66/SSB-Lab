'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0/ssb/digital/digital_ui.js'),'utf8');
const from=source.indexOf('const RADIO_BAND_MEMORY_KEY');
const to=source.indexOf('function applyAppModeVisual(',from);
assert.ok(from>=0&&to>from,'band memory helpers exist');

function fixture(){
 const values=new Map(),writes=[];
 const digitalMode={value:'FT8',options:[{value:'FT8'},{value:'FT8_multi'},{value:'RTTY'}]};
 const ifSideband={value:'auto'};
 const bands=[{name:'40 m',lo:7e6,hi:7.3e6},{name:'20 m',lo:14e6,hi:14.35e6}];
 const context={
  localStorage:{getItem:k=>values.get(k)||null,setItem:(k,v)=>{values.set(k,v);writes.push(k);}},
  RIG_BANDS:bands,rigBandFor:hz=>bands.find(b=>hz>=b.lo&&hz<=b.hi)||null,
  remotePage:()=>context.remote,chainOrder:()=>['mask','spectral'],options:()=>({...context.settings}),
  $:id=>id==='digital-mode'?digitalMode:id==='if-sideband'?ifSideband:null,
  setTimeout,clearTimeout,JSON,Number,Array,Math,
  applyPreset:v=>{context.restored=v;context.settings={...v.options};},
  digitalModeChanged:async()=>{context.digitalModeChanges++;},
  ifSidebandChanged:()=>{context.sidebandChanges++;},
  setAppMode:async mode=>{context.setMode(mode);},
  setMode:mode=>{context.appMode=mode;},getMode:()=>context.appMode||'ssb',
  appMode:'ssb',restored:null,digitalModeChanges:0,sidebandChanges:0,remote:false,settings:{noise:1},digitalMode,ifSideband,
 };
 context.context=context;
 vm.runInNewContext(source.slice(from,to)+`\nglobalThis.testApi={readRadioBandMemory,radioBandMemoryFor,rememberRadioBandSettings,scheduleRadioBandMemoryFrequency,flushRadioBandMemoryFrequency,restoreRadioBandContext,setRemote:v=>context.remote=!!v,setSettings:v=>context.settings={...v},getMode:()=>appMode,setMode:v=>appMode=v,getDigitalMode:()=>digitalMode.value,getIfSideband:()=>ifSideband.value,setIfSideband:v=>ifSideband.value=v,getRestored:()=>restored,getModeCalls:()=>modeCalls};\nlet modeCalls=[];`,context);
 // Replace the local setAppMode with a recording async stub in this fixture.
 vm.runInNewContext(`setAppMode=async mode=>{modeCalls.push(mode);appMode=mode;};`,context);
 return {api:context.testApi,values,writes,context,digitalMode};
}

test('frequency, app mode, digital submode and processing settings persist independently by band',async()=>{
 const f=fixture();
 f.api.setMode('digital');f.digitalMode.value='FT8_multi';f.api.setIfSideband('lsb');f.api.setSettings({noise:3,gate:true});
 f.api.rememberRadioBandSettings(7.123e6);
 f.api.setMode('ssb');f.digitalMode.value='RTTY';f.api.setIfSideband('auto');f.api.setSettings({noise:8,gate:false});
 f.api.rememberRadioBandSettings(14.075e6);
 let state=f.api.readRadioBandMemory();
 assert.equal(state.bands['40 m'].frequency,7.123e6);
 assert.equal(state.bands['40 m'].mode,'digital');
 assert.equal(state.bands['40 m'].digitalMode,'FT8_multi');
 assert.equal(state.bands['40 m'].ifSideband,'lsb');
 assert.deepEqual(JSON.parse(JSON.stringify(state.bands['40 m'].settings.options)),{noise:3,gate:true});
 assert.equal(state.bands['20 m'].frequency,14.075e6);
 assert.equal(state.bands['20 m'].mode,'ssb');
 assert.equal(state.bands['20 m'].ifSideband,'auto');
 assert.deepEqual(JSON.parse(JSON.stringify(state.bands['20 m'].settings.options)),{noise:8,gate:false});

 f.api.setMode('ssb');f.digitalMode.value='RTTY';f.api.setIfSideband('auto');f.api.setSettings({noise:0,gate:false});
 const restored=await f.api.restoreRadioBandContext('40 m');
 assert.equal(f.api.getMode(),'digital');
 assert.equal(f.api.getDigitalMode(),'FT8_multi');
 assert.equal(f.api.getIfSideband(),'lsb');
 assert.equal(f.context.digitalModeChanges,1);
 assert.equal(f.context.sidebandChanges,1);
 assert.deepEqual(JSON.parse(JSON.stringify(f.context.restored)),JSON.parse(JSON.stringify(restored.settings)));
 assert.deepEqual(JSON.parse(JSON.stringify(f.context.restored.options)),{noise:3,gate:true});
});

test('frequency polling updates last tuned frequency and remote pages never write local memory',()=>{
 const f=fixture();
 f.api.scheduleRadioBandMemoryFrequency(7.087e6);f.api.flushRadioBandMemoryFrequency();
 assert.equal(f.api.readRadioBandMemory().bands['40 m'].frequency,7.087e6);
 const before=f.values.get('ssbRadioBandMemoryV1'),writes=f.writes.length;
 f.api.setRemote(true);f.api.setSettings({noise:9});f.api.rememberRadioBandSettings(7.1e6);
 f.api.scheduleRadioBandMemoryFrequency(7.2e6);f.api.flushRadioBandMemoryFrequency();
 assert.equal(f.values.get('ssbRadioBandMemoryV1'),before);
 assert.equal(f.writes.length,writes);
});
