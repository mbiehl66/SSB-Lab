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

test('Digital always commands USB at 7.1, 3.6 and 1.8 MHz, even without CAT VFO',async()=>{
 const commands=[];
 const ctx={
  window:{addEventListener(){},removeEventListener(){}},
  live:{rigHz:7100000},
  appMode:'digital',
  effectiveIfSide:()=> 'lsb', // intentionally wrong: digital must override
  api:async(url,method,data)=>{
   if(url==='/api/rig/mode'&&method==='POST')commands.push(data.mode);
   return {mode:'usb'};
  },
  $:()=>null,document:{activeElement:null},msg(){},
  syncTuneArrows(){}
 };
 vm.runInNewContext(code,ctx);
 for(const hz of [7100000,3600000,1800000,null]) {
  assert.equal(await ctx.applyRadioSideband(hz),'usb');
 }
 assert.deepEqual(commands,['usb','usb','usb','usb']);
 ctx.appMode='ssb';
 assert.equal(await ctx.applyRadioSideband(7100000),'lsb');
 assert.equal(commands.at(-1),'lsb');
});
