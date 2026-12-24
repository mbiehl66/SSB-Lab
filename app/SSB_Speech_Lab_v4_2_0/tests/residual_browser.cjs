// Optional real Web Audio smoke test. Set CHROMIUM to a Chromium executable.
// Run: CHROMIUM=/usr/bin/chromium node tests/residual_browser.cjs
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const http=require('node:http'),{spawn}=require('node:child_process');
const assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../worklets');
const server=http.createServer((req,res)=>{
  const name=req.url.slice(1);
  if(!name){res.setHeader('Content-Type','text/html');res.end('<!doctype html><title>Audio test</title>');return;}
  if(!['front_end_worklet.js','neural_worklet.js'].includes(name)){res.writeHead(404).end();return;}
  res.setHeader('Content-Type','text/javascript');res.end(fs.readFileSync(path.join(root,name)));
});
const delay=ms=>new Promise(r=>setTimeout(r,ms));
async function main(){
  if(!process.env.CHROMIUM)throw Error('Set CHROMIUM to the Chromium executable');
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  const profile=fs.mkdtempSync(path.join(os.tmpdir(),'ssb-browser-'));
  const browser=spawn(process.env.CHROMIUM,['--headless','--no-sandbox','--disable-gpu',
    '--autoplay-policy=no-user-gesture-required','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank']);
  let ws;
  try{
    const endpoint=await new Promise((resolve,reject)=>{
      let log='';const timeout=setTimeout(()=>reject(Error('Chromium startup timed out: '+log.slice(-500))),15000);
      browser.stderr.on('data',b=>{log+=b;const m=log.match(/DevTools listening on ws:\/\/([^/]+)/);if(m){clearTimeout(timeout);resolve(m[1]);}});
      browser.on('exit',code=>{clearTimeout(timeout);reject(Error('Chromium exited '+code));});
    });
    const pages=await (await fetch('http://'+endpoint+'/json/list')).json();
    ws=new WebSocket(pages.find(x=>x.type==='page').webSocketDebuggerUrl);
    await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j;});
    let serial=0;const pending=new Map();
    ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id&&pending.has(m.id)){const [r,j]=pending.get(m.id);pending.delete(m.id);m.error?j(Error(m.error.message)):r(m.result);}};
    const call=(method,params={})=>new Promise((r,j)=>{const id=++serial;pending.set(id,[r,j]);ws.send(JSON.stringify({id,method,params}));});
    await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/'});
    await delay(300);
    const expression='('+browserCheck.toString()+')()';
    const result=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true,timeout:30000});
    if(result.exceptionDetails)throw Error(JSON.stringify(result.exceptionDetails));
    const checks=result.result.value;
    for(const c of checks){assert.ok(c.spectra>0);assert.ok(c.furnaceRatio<.25);assert.ok(c.solarRatio<.25);}
    console.log(JSON.stringify(checks,null,2));
  }finally{
    if(ws)ws.close();browser.kill();server.close();await delay(300);
    fs.rmSync(profile,{recursive:true,force:true,maxRetries:3});
  }
}
async function browserCheck(){
  const ctx=new AudioContext({sampleRate:48000});
  await ctx.audioWorklet.addModule('/front_end_worklet.js');
  await ctx.audioWorklet.addModule('/neural_worklet.js');
  const results=[];
  for(const neural of [false,true]){
    const node=new AudioWorkletNode(ctx,neural?'ssb-neural-monitor':'ssb-front-end',{
      numberOfOutputs:3,outputChannelCount:neural?[2,1,1]:[1,1,1],processorOptions:{engine:'dpdfnet'}});
    let spectra=0;node.port.onmessage=e=>{if(e.data.type==='furnaceSpectrum')spectra++;};
    node.port.postMessage({type:neural?'frontParameters':'parameters',params:{
      enable_bandpass:false,enable_blanker:false,enable_notch:true,notch:1,furnace_detector:true}});
    node.port.postMessage({type:neural?'frontNotches':'notches',notches:[
      {kind:'furnace',freq:1100,width:20,depth:1},{kind:'solar',freq:1700,width:12,depth:1}]});
    if(neural)node.port.postMessage({type:'activate'});
    const oscillators=[1100,1700].map(f=>{const o=ctx.createOscillator();o.frequency.value=f;o.connect(node);o.start();return o;});
    const analysers=[0,1,2].map(i=>{const a=ctx.createAnalyser();a.fftSize=8192;a.smoothingTimeConstant=0;node.connect(a,i);a.connect(ctx.destination);return a;});
    await ctx.resume();await new Promise(r=>setTimeout(r,1000));
    function amplitude(a,f){
      const x=new Float32Array(a.fftSize);a.getFloatTimeDomainData(x);let re=0,im=0;
      for(let i=0;i<x.length;i++){const w=2*Math.PI*f*i/ctx.sampleRate;re+=x[i]*Math.cos(w);im+=x[i]*Math.sin(w);}
      return Math.hypot(re,im);
    }
    // Output 1 is after furnace, output 2 after solar, output 0 is final.
    // Compare output 2 with the residual 1700 Hz before the solar stage.
    const furnaceRatio=amplitude(analysers[1],1100)/amplitude(analysers[1],1700);
    const solarRatio=amplitude(analysers[2],1700)/amplitude(analysers[1],1700);
    results.push({neural,spectra,furnaceRatio,solarRatio});
    oscillators.forEach(o=>o.stop());node.disconnect();analysers.forEach(a=>a.disconnect());
  }
  await ctx.close();return results;
}
main().catch(e=>{console.error(e);process.exitCode=1;});
