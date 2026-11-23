/* Lost-CAT LSB regression: choose the real IF occupancy, not USB fallback. */
const test=require('node:test'),assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,
 '../app/SSB_Speech_Lab_v4_2_0/ssb/interface/js/if_receiver.js'),'utf8');
function fixture({lsb=true,radioHz=null,manual='auto',centre=12000}={}){
 const posted=[],status={};
 const sidebandSelect={value:manual};
 const an={fftSize:32768,frequencyBinCount:16384,
  getFloatFrequencyData(arr){
   arr.fill(-130);
   const step=48000/32768;
   const lo=lsb?centre-2900:centre+300;
   const hi=lsb?centre-300:centre+2900;
   for(let i=Math.ceil(lo/step);i<=Math.floor(hi/step);i++)arr[i]=-64;
  }};
 const live={ifAnalyser:an,ctx:{sampleRate:48000},ifMode:'if',
             ifCarrier:centre,rigHz:radioHz,ifAutoSide:null,
             ifNode:{port:{postMessage:m=>posted.push(m)}}};
 const ctx={live,appMode:'ssb',Float32Array,Math,Number,
           sidebandForFrequency:(hz,dig)=>dig||hz>=10000000?'usb':'lsb',
           $:id=>id==='if-sideband'?sidebandSelect:id==='usb-if-status'?status:null};
 vm.runInNewContext(source,ctx);
 return {ctx,live,posted,status,sidebandSelect};
}
test('when no VFO, 9-12 kHz IF energy switches AUTO to LSB',()=>{
 const x=fixture();assert.equal(x.ctx.effectiveIfSide(),'usb');
 for(let i=0;i<2;i++)x.ctx.updateIfSidebandFromSpectrum(x.ctx.measureIfSideband());
 assert.equal(x.ctx.effectiveIfSide(),'lsb');
 assert.equal(x.posted.filter(p=>p.type==='sideband'&&p.side==='lsb').length,1);
 assert.match(x.status.textContent,/LSB/);
});
test('USB IF above 12 kHz is selected with lost CAT',()=>{
 const x=fixture({lsb:false});
 for(let i=0;i<2;i++)x.ctx.updateIfSidebandFromSpectrum(x.ctx.measureIfSideband());
 assert.equal(x.ctx.effectiveIfSide(),'usb');
});
test('manual LSB override is never countermanded by raw IF scan',()=>{
 const x=fixture({lsb:false,manual:'lsb'});
 for(let i=0;i<5;i++)x.ctx.updateIfSidebandFromSpectrum(x.ctx.measureIfSideband());
 assert.equal(x.ctx.effectiveIfSide(),'lsb');
 assert.equal(x.posted.length,0);
});
test('valid VFO frequency takes precedence over fallback scan',()=>{
 const x=fixture({lsb:false,radioHz:7100000});
 for(let i=0;i<5;i++)x.ctx.updateIfSidebandFromSpectrum(x.ctx.measureIfSideband());
 assert.equal(x.ctx.effectiveIfSide(),'lsb');
 assert.equal(x.posted.length,0);
});
test('below/above spectrum follows a manually configured 14 kHz IF',()=>{
 const x=fixture({centre:14000});
 x.ctx.updateIfSidebandFromSpectrum(x.ctx.measureIfSideband());
 x.ctx.updateIfSidebandFromSpectrum(x.ctx.measureIfSideband());
 assert.equal(x.ctx.effectiveIfSide(),'lsb');
 assert.match(x.status.textContent,/14\.0 kHz/);
});
