import assert from 'node:assert/strict';
import { OliviaDecoder } from '../app/SSB_Speech_Lab_v4_2_0/ssb/digital/olivia.mjs';
const messages=[];
globalThis.self={postMessage:m=>messages.push(m)};
await import('../app/SSB_Speech_Lab_v4_2_0/ssb/digital/olivia-worker.mjs');
for(const [tones,bandwidth] of [[8,250],[16,500],[32,1000],[64,1000]]){
 self.onmessage({data:{type:'start',options:{tones,bandwidth,carrier:1500,inputRate:48000}}});
 assert.equal(messages.at(-1).type,'ready');
 for(let i=0;i<12;i++)self.onmessage({data:{type:'audio',samples:new Float32Array(8192)}});
 assert.equal(messages.at(-1).type,'result');
 assert.equal(messages.at(-1).text,'');
}
assert.equal(messages.filter(m=>m.type==='error').length,0);
console.log('Olivia worker smoke test passed');
