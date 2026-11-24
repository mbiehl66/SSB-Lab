import test from 'node:test';
import assert from 'node:assert/strict';
import {acquireOlivia} from '../app/SSB_Speech_Lab_v4_2_0/ssb/digital/olivia-acquire.mjs';
const fs=48000,N=16384, bins=N/2;
function recordings(center,bw,tones=32,interferer=false){
 const result=[];
 for(let t=0;t<28;t++){
  const f=new Float32Array(bins).fill(-105);
  if(center){
   // Each frame contains a handful of randomized FSK tones. Across frames
   // the occupied interval fills, matching an Olivia preamble/data stream.
   for(let j=0;j<6;j++){
    const tone=(t*19+j*7+Math.floor(t/4))%tones;
    const hz=center-bw/2+(tone+.5)*bw/tones;
    const k=Math.round(hz*N/fs);
    for(let z=-2;z<=2;z++)f[k+z]=-54-Math.abs(z)*2;
   }
  }
  if(interferer){
    for(let j=0;j<6;j++){const k=Math.round((2530+j*28)*N/fs);f[k]=-28;}
  }
  result.push(f);
 }
 return result;
}
test('acquires centre from a click near either edge',()=>{
 for(const [bw,n] of [[250,8],[500,16],[1000,32],[1000,64]]){
  for(const offset of [-bw*.32,0,bw*.31]){
   const r=acquireOlivia(recordings(1600,bw,n),fs,N,1600+offset,bw);
   assert.ok(r,'no lock '+bw+' '+offset);
   assert.ok(Math.abs(r.carrier-1600)<45,JSON.stringify(r));
   assert.equal(r.bandwidth,bw);
  }
 }
});
test('no acquisition from featureless noise',()=>assert.equal(acquireOlivia(recordings(0,0),fs,N,1500),null));
test('does not jump to a distant strong interferer',()=>{
 const r=acquireOlivia(recordings(1250,500,16,true),fs,N,1240,500);
 assert.ok(r&&Math.abs(r.carrier-1250)<45,JSON.stringify(r));
});
