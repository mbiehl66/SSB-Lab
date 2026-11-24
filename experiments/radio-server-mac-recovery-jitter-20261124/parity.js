const fs=require('fs'),path=require('path'),vm=require('vm');let Player;
global.AudioWorkletProcessor=class{constructor(){this.port={postMessage(){}};}};
global.registerProcessor=(_,cls)=>Player=cls;
vm.runInThisContext(fs.readFileSync(path.join(__dirname,'../../app/SSB_Speech_Lab_v4_2_0/ssb/radio_server/web/adaptive_player.js'),'utf8'));
const trace=JSON.parse(fs.readFileSync(0,'utf8'));global.sampleRate=trace.rate;const p=new Player({processorOptions:{contest:trace.contest}});let y=[];
for(const e of trace.events){if(e.push)p.push(e.seq,Float32Array.from(e.push),e.gap);else{const a=new Float32Array(e.render);p.process([],[[a]]);y.push(...a);}}
console.log(JSON.stringify({y,state:p.state()}));
