/* Regression: live CW/PSK/RTTY consume pre-suppression PCM in FIFO order. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const src=fs.readFileSync(path.join(__dirname,
  '../app/SSB_Speech_Lab_v4_2_0/ssb/digital/digital_ui.js'),'utf8');
const beginning=src.indexOf('function digitalFeedStreamWanted(){');
const ending=src.indexOf('async function digitalFeedStart(');
assert.ok(beginning>0&&ending>beginning,'live audio functions must exist');
const code=src.slice(beginning,ending);

function makeFixture(mode='cw_deepcw'){
 let source='';
 let processor=null;
 const received=[], pending=[];
 const ctx={
  appMode:'digital',digitalFeedStarted:true,digitalFeedGeneration:0,
  digitalFeedPending:0,digitalFeedTail:Promise.resolve(),digitalFeedTap:null,
  remotePage:()=>false,fldigiMode:()=>false,
  $:()=>({value:mode,textContent:''}),
  Blob,Float32Array,Promise,
  live:{
   playing:true,
   silent:{},
   analyser:{
    connect(target){source='pre-suppression';},
    disconnect(){}
   },
   procAnalyser:{
    connect(){throw Error('post-speech-enhancement audio must never feed CW');},
    disconnect(){}
   },
   ctx:{
    createScriptProcessor(){
     processor={onaudioprocess:null,connect(){},disconnect(){}};
     return processor;
    }
   },
   feedNode:null
  },
  api:async(url,method,blob)=>{
   const samples=new Float32Array(await blob.arrayBuffer());
   received.push(samples[0]);
   return await new Promise(resolve=>pending.push(resolve));
  },
 };
 vm.runInNewContext(code,ctx);
 return {ctx,received,pending,source:()=>source,processor:()=>processor};
}

for(const mode of ['cw_deepcw','cw_deepcw_multi','psk31','rtty']){
 test('live '+mode+' taps pre-suppression audio and serializes feed packets',async()=>{
  const f=makeFixture(mode);
  f.ctx.digitalFeedAttach();
  assert.equal(f.source(),'pre-suppression');
  const node=f.processor();
  assert.ok(node.onaudioprocess);
  for(let i=1;i<=3;i++){
   const data=new Float32Array(8192);
   data[0]=i;
   node.onaudioprocess({inputBuffer:{getChannelData:()=>data}});
  }
  for(let i=1;i<=3;i++){
   await new Promise(resolve=>setImmediate(resolve));
   assert.deepEqual(f.received,Array.from({length:i},(_,j)=>j+1),
    'HTTP calls must not run concurrently');
   f.pending[i-1]();
  }
  await f.ctx.digitalFeedTail;
  assert.equal(f.ctx.digitalFeedPending,0);
  f.ctx.digitalFeedDetach();
  assert.equal(f.ctx.live.feedNode,null);
 });
}
