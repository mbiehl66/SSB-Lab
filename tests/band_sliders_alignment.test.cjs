/* Every control bar maps to the same 0–3500 Hz plot x-axis. */
const test=require('node:test'),assert=require('node:assert/strict'),
 fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const root=path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0');
const src=fs.readFileSync(path.join(root,'ssb/interface/js/spectrum_filters.js'),'utf8');
const css=fs.readFileSync(path.join(root,'ssb/interface/styles.css'),'utf8');
const start=src.indexOf('function bandBarSync(){');
const end=src.indexOf('let spectrumDrag=',start);
assert.ok(start>=0&&end>start);
const inputs={
 band_shift:{value:'700',min:'130',max:'3750',step:'10',dispatchEvent(){}},
 band_low:{value:'600',min:'80',max:'3000',step:'1',dispatchEvent(){}},
 band_high:{value:'800',min:'100',max:'3000',step:'1',dispatchEvent(){}},
};
const bars={};
for(const [name,id] of [['band_shift_bar','band_shift'],['band_low_bar','band_low'],['band_high_bar','band_high']]){
 const bar={
  style:{},attrs:{},handlers:{},
  querySelector(sel){
   if(sel==='.band-bar-zone')return this.zone;
   if(sel==='.band-bar-tick')return this.tick;
  },
  zone:{style:{}},tick:{style:{}},
  parentElement:{querySelector:()=>inputs[id]},
  setAttribute(k,v){this.attrs[k]=v;},
  addEventListener(k,v){this.handlers[k]=v;},
  getBoundingClientRect(){return {left:100,width:350}},
  setPointerCapture(){},hasPointerCapture(){return false},
 };
 bars[name]=bar;
}
const ctx={
 SPECTRUM_MAX_HZ:3500,bandDragging:false,
 $:id=>bars[id]||inputs[id],
 Event:class {constructor(type){this.type=type;}},
};
vm.runInNewContext(src.slice(start,end),ctx);
test('bars align with the chart plot, excluding only its axis margins',()=>{
 assert.match(css,/#display-desk #bandpass-panel\s*\{[^}]*margin-left:7\.63157895%/);
 assert.match(css,/#display-desk #bandpass-panel\s*\{[^}]*margin-right:1\.97368421%/);
 assert.match(css,/#display-desk #bandpass-panel \.paired-sliders\s*\{[^}]*grid-template-columns:minmax\(0,1fr\)/);
});
test('centre/lower/upper tick position is frequency-calibrated identically',()=>{
 ctx.bandBarSync();
 const pct=id=>parseFloat(bars[id].tick.style.left);
 assert.ok(Math.abs(pct('band_shift_bar')-20)<.001);
 assert.ok(Math.abs(pct('band_low_bar')-600/35)<.001);
 assert.ok(Math.abs(pct('band_high_bar')-800/35)<.001);
 for(const b of Object.values(bars))assert.ok(Math.abs(parseFloat(b.zone.style.left)-600/35)<.001);
});
test('clicking chart 700 Hz position sets cutoff to 700 Hz',()=>{
 ctx.bandBarWire('band_low_bar');
 bars.band_low_bar.handlers.pointerdown({
  clientX:170,pointerId:1,preventDefault(){}
 });
 assert.equal(Number(inputs.band_low.value),700);
});
