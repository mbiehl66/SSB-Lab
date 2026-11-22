/* Radio polling and SSB/USB mode-transition regression. */
const test=require('node:test'), assert=require('node:assert/strict'),
 fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,
 '../app/SSB_Speech_Lab_v4_2_0/ssb/interface/js/radio_spectrum.js'),'utf8');

test('transient null VFO responses do not clear frequency or controls',async()=>{
 const data=[{available:true,hz:7100000},
             {available:true,hz:null},
             {available:false,hz:null},
             {available:true,hz:7200000}];
 const updates=[];
 const ctx={window:{addEventListener(){},removeEventListener(){}},live:{rigHz:null},api:async()=>data.shift(),$:()=>null,
  document:{activeElement:null},syncTuneArrows(){}};
 vm.runInNewContext(code,ctx);
 ctx.updateRigBar=hz=>{updates.push(hz);ctx.live.rigHz=hz;};
 for(let k=0;k<4;k++)await ctx.pollRig();
 assert.deepEqual(updates,[7100000,7200000],
  'an unanswered CAT poll must not overwrite a confirmed VFO frequency');
});
test('overlapping rig polls are serialized',async()=>{
 let resolveFetch,requests=0;
 const ctx={window:{addEventListener(){},removeEventListener(){}},live:{rigHz:null},api:()=>{requests++;return new Promise(resolve=>resolveFetch=resolve);},
  $:()=>null,document:{activeElement:null},syncTuneArrows(){}};
 vm.runInNewContext(code,ctx);
 ctx.updateRigBar=hz=>{ctx.live.rigHz=hz;};
 const a=ctx.pollRig(),b=ctx.pollRig();
 assert.equal(requests,1,'overlapping timer should not launch another CAT request');
 resolveFetch({available:true,hz:7100000});
 await Promise.all([a,b]);
 assert.equal(ctx.live.rigHz,7100000);
});
