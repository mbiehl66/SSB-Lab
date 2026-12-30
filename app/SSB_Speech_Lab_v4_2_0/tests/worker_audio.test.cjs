const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../ssb/audio/worker_audio.js'),'utf8');
test('Contest shortens the buffer of the worker route during playback',()=>{
 const node={connect(){},start(){},disconnect(){}};
 const {WorkerAudio}=new Function('Worker',source+';return {WorkerAudio};')(class{postMessage(){}});
 const ctx={sampleRate:48000,state:'running',currentTime:1,createChannelSplitter:()=>node,createBuffer:()=>({copyToChannel(){}}),createBufferSource:()=>({...node})};
 const w=new WorkerAudio(ctx,'x'),pcm=w.node('pcm-source');
 const run=n=>{for(let i=0;i<n;i++){w.play({audio:new Float32Array(1024),slots:1,ms:1});ctx.currentTime+=1024/48000;}return w.next-ctx.currentTime;};
 assert.ok(Math.abs(run(20)-.12)<.001);
 pcm.port.postMessage({type:'buffer-profile',contest:true});
 const queued=run(20);assert.ok(queued>.02&&queued<.071,String(queued));assert.equal(w.gaps,0);
 const dropped=w.droppedSamples;run(200);assert.equal(w.droppedSamples,dropped);
});
