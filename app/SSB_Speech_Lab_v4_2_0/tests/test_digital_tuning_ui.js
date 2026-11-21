/* Run: node tests/test_digital_tuning_ui.js
 * Sandbox the existing digital UI functions without needing a browser.
 * No radio, audio hardware, network, or decoder action occurs.
 */
'use strict';
const fs=require('node:fs');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const elements={
 'digital-mode':{value:'psk'},
 'digital-tone':{value:'1000'},
 'digital-freq':{value:'14.070'},
 'digital-status':{textContent:''},
};
const handlers=new Map();
const canvas={
 width:760,height:235,
 getBoundingClientRect(){return {left:100,top:50,width:760,height:235};},
 setPointerCapture(){},releasePointerCapture(){},
 addEventListener(type,fn){handlers.set(type,fn);},
 removeEventListener(type){handlers.delete(type);},
};
elements.spectrum=canvas;
let drawn=0,resetHistory=[];
const ctx=vm.createContext({
 console,appMode:'digital',document:{addEventListener(){}},
 $:id=>elements[id],drawSpectrum:()=>{drawn++},
});
vm.runInContext(fs.readFileSync('digital_ui.js','utf8'),ctx);
vm.runInContext('digitalReset=async function(preserveText){globalThis.__onReset(preserveText)}',ctx);
ctx.__onReset=p=>resetHistory.push(p);
vm.runInContext('digitalReceiverTone=1000',ctx);

async function main(){
 // The field is fine adjustment, not an RF dial-frequency field.
 elements['digital-tone'].value='1001';
 ctx.digitalToneEditing();
 assert.equal(resetHistory.length,0,'Typing must not repeatedly restart decoding');
 await ctx.digitalToneCommit();
 assert.deepEqual(resetHistory,[true],'Commit must reset modem but preserve received text');
 assert.equal(elements['digital-freq'].value,'14.070','RF dial MHz must not move');
 assert.equal(elements['digital-tone'].value,'1001');
 await ctx.digitalToneCommit();
 assert.equal(resetHistory.length,1,'An unchanged centre must not restart decoding');
 const rect=canvas.getBoundingClientRect();
 const toClientX=f=>rect.left+58+(canvas.width-15-58)*f/4000;
 const e={button:0,clientX:toClientX(1500),clientY:rect.top+100,
         pointerId:11,preventDefault(){}};
 ctx.digitalSpectrumPointer(e);
 assert.equal(elements['digital-tone'].value,'1500');
 assert.equal(resetHistory.length,1,'Pointer preview must not restart decoding');
 assert.equal(handlers.has('pointerup'),true);
 handlers.get('pointerup')({...e,type:'pointerup'});
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(resetHistory.length,2);
 assert.equal(elements['digital-tone'].value,'1500');
 assert.equal(elements['digital-freq'].value,'14.070');
 assert.equal(handlers.has('pointermove'),false);
 // PSK: centre line only. RTTY: mark, centre and space at +/-85 Hz.
 let strokeX=[];
 const c={
 save(){},restore(){},beginPath(){},moveTo(x){strokeX.push(x)},
 lineTo(){},stroke(){},setLineDash(){},
 measureText(s){return {width:s.length*8}},fillRect(){},fillText(){},
 };
 ctx.digitalSpectrumMarker(c,f=>f,14,204);
 assert.deepEqual(strokeX,[1500]);
 elements['digital-mode'].value='rtty';
 strokeX=[];
 ctx.digitalSpectrumMarker(c,f=>f,14,204);
 assert.deepEqual(strokeX,[1415,1585,1500]);
 // Only applicable to PSK and RTTY: no accidental RX mode changes in SSB.
 elements['digital-mode'].value='cw';
 const before=resetHistory.length;
 await ctx.digitalToneCommit();
 assert.equal(resetHistory.length,before);
 assert(drawn>0);
 console.log('Digital tuning UI: marker, click/drag, fine entry, reset & RF separation passed');
}
main().catch(err=>{console.error(err);process.exitCode=1});
