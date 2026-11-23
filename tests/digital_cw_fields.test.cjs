/* CW speed controls must not be shown for native PSK, RTTY or Olivia. */
const test=require('node:test'),assert=require('node:assert/strict'),
 fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const root=path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0');
const html=fs.readFileSync(path.join(root,'ssb/interface/interface.html'),'utf8');
const src=fs.readFileSync(path.join(root,'ssb/digital/digital_ui.js'),'utf8');
assert.match(html,/<div class="control-inline" id="digital-cw-speed" hidden>/);
const start=src.indexOf('function digitalPskRefresh(){');
const end=src.indexOf('function digitalModeChanged(){',start);
assert.ok(start>=0&&end>start);
const nodes={
 'digital-cw-speed':{hidden:true},
 'digital-mode':{value:'cw_deepcw_multi'},
 'digital-psk-options':{hidden:true},
 'digital-qpsk-options':{hidden:true}
};
const ctx={
 $:id=>nodes[id]||null,
 digitalPskMod:'bpsk',digitalPskRate:31,
 digitalPreviewRefresh(){},
};
vm.runInNewContext(src.slice(start,end),ctx);
for(const mode of ['cw_deepcw','cw_deepcw_multi','cw']){
 test('CW speed visible for '+mode,()=>{
  nodes['digital-mode'].value=mode;
  ctx.digitalPskRefresh();
  assert.equal(nodes['digital-cw-speed'].hidden,false);
 });
}
for(const mode of ['rtty','psk','olivia','js8call']){
 test('CW speed hidden for '+mode,()=>{
  nodes['digital-mode'].value=mode;
  ctx.digitalPskRefresh();
  assert.equal(nodes['digital-cw-speed'].hidden,true);
 });
}
