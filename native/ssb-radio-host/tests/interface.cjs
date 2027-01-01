// The interface part of the program, with a stand-in for the application: the
// page addition, access rules, passing on requests, the filters for a page, and
// what several pages can do at once. Radio control: see rig.py.
// Needs the program: cargo build --release. Run with: node --test tests/interface.cjs
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),http=require('node:http'),https=require('node:https'),{spawn}=require('node:child_process');
const program=path.join(__dirname,'../target/release/ssb-radio-host'+(process.platform==='win32'?'.exe':'')),PORT=50142,APP=50143,KEY='test-key',STEP=1024;
const folder=fs.mkdtempSync(path.join(os.tmpdir(),'ssb-interface-')),wait=ms=>new Promise(r=>setTimeout(r,ms)),seen=[];
const PAGE='<html><script>const first=1;</script><script>let live={};</script></body></html>';
let worklet='// alignmentTick';
const app=http.createServer(async(q,r)=>{
 const body=[];for await(const d of q)body.push(d);seen.push({method:q.method,url:q.url,headers:q.headers,body:Buffer.concat(body).toString()});
 const reply=(v,type='application/json')=>{const b=Buffer.from(typeof v==='string'?v:JSON.stringify(v));r.writeHead(200,{'Content-Type':type,'Content-Length':b.length,'Set-Cookie':'ssbkey=x'});r.end(b);};
 if(q.url==='/api/version')return reply({version:'test',app_directory:folder});
 if(q.url==='/')return reply(PAGE,'text/html');
 if(q.url.startsWith('/neural_worklet.js'))return reply(worklet,'text/javascript');
 if(q.url!=='/api/audio/stream')return reply({url:q.url,body:Buffer.concat(body).toString()});
 // A tone in real time, in the chunks of the application.
 r.writeHead(200,{'Transfer-Encoding':'chunked',Connection:'close'});const from=Date.now();let n=0;
 const timer=setInterval(()=>{while(n*STEP/48<Date.now()-from){const b=new Float32Array(STEP);for(let i=0;i<STEP;i++)b[i]=.2*Math.sin(2*Math.PI*750*(n*STEP+i)/48000);r.write(Buffer.from(b.buffer));n++;}},5);r.on('close',()=>clearInterval(timer));
});
function ask(target,{method='GET',headers={},body,secure=false}={}){
 return new Promise((resolve,reject)=>{const q=(secure?https:http).request({host:'127.0.0.1',port:PORT,path:target,method,headers,agent:false,rejectUnauthorized:false},r=>{const d=[];r.on('data',x=>d.push(x));r.on('end',()=>resolve({status:r.statusCode,headers:r.headers,text:Buffer.concat(d).toString()}));});q.on('error',reject);q.end(body);});
}
function page(id){
 const c={audio:[],messages:[]},s=c.socket=new WebSocket(`ws://127.0.0.1:${PORT}/native/session?id=${id}`);s.binaryType='arraybuffer';
 s.onmessage=e=>{if(typeof e.data==='string')c.messages.push(JSON.parse(e.data));else c.audio.push(e.data);};c.send=m=>s.send(JSON.stringify(m));
 return new Promise((resolve,reject)=>{s.onopen=()=>resolve(c);s.onerror=()=>reject(Error('no connection'));});
}
// Reads the packet as page_addition.js does.
function decode(buffer){
 const v=new DataView(buffer),slots=v.getUint8(1),out=[];let at=12+8*slots;
 for(let k=0;k<slots;k++){const same=v.getUint32(12+8*k,true),scale=v.getFloat32(16+8*k,true);if(same!==k)out.push(out[same]);else{out.push(Float32Array.from(new Int16Array(buffer,at,STEP),x=>x*scale));at+=2*STEP;}}
 assert.equal(at,buffer.byteLength);return {generation:v.getUint32(4,true),slots:out};
}
const linux=process.platform==='linux',opened=()=>fs.existsSync(path.join(folder,'opened'))?fs.readFileSync(path.join(folder,'opened'),'utf8').trim().split('\n'):[];
const environment={...process.env,SSB_LAB_DATA_DIR:folder,SSB_LAB_PORT:String(APP),...(linux?{PATH:folder+':'+process.env.PATH,SSB_LAB_NO_BROWSER:''}:{SSB_LAB_NO_BROWSER:'1'})};
let child,output='';
test.before(async()=>{
 await new Promise(r=>app.listen(APP,'127.0.0.1',r));fs.writeFileSync(path.join(folder,'access-key.txt'),KEY+'\n');
 if(linux)fs.writeFileSync(path.join(folder,'xdg-open'),'#!/bin/sh\necho "$1" >> "$SSB_LAB_DATA_DIR/opened"\n',{mode:0o755});
 child=spawn(program,['--port',String(PORT)],{env:environment});
 for(const s of [child.stdout,child.stderr])s.on('data',d=>{output+=d;});
 for(let i=0;i<100&&!output.includes('Close this window');i++)await wait(100);
});
test.after(()=>{child.kill();app.closeAllConnections();app.close();fs.rmSync(folder,{recursive:true});});
const remote={Host:'192.168.1.5:'+PORT};

test('the page of the application gets the addition inside its last script',async()=>{
 const {status,text}=await ask('/');assert.equal(status,200);
 assert.ok(text.startsWith('<html><script>/* Added by the Rust program before'),text.slice(0,80));assert.ok(text.includes('</script><script>const first=1;</script><script>let live={};'));
 assert.equal(text.split('</script>').length,4);assert.ok(text.includes('ssbRadioHost'));assert.ok(text.endsWith('</script></body></html>'));
 assert.equal((await ask('/',{secure:true})).text,text);
});
test('the start opens the page, and a second start that of the running program',async()=>{
 const address=`http://127.0.0.1:${PORT}/`,again=async(...more)=>{const c=spawn(program,['--port',String(PORT),...more],{env:environment});let text='';c.stdout.on('data',d=>{text+=d;});assert.equal(await new Promise(r=>c.on('close',r)),0);assert.ok(text.includes('already running: '+address),text);await wait(300);};
 if(linux)assert.deepEqual(opened(),[address]);
 await again();if(linux)assert.deepEqual(opened(),[address,address]);
 await again('--no-browser');if(linux)assert.equal(opened().length,2);
});
test('other computers need the key, other websites are refused',async()=>{
 for(const target of ['/','/api/x','/native/info'])assert.equal((await ask(target,{headers:remote})).status,403);
 const admitted=await ask('/?key='+KEY,{headers:remote}),cookie=admitted.headers['set-cookie'][0].split(';')[0];assert.equal(admitted.status,200);
 assert.equal((await ask('/api/x',{headers:{...remote,Cookie:cookie}})).status,200);
 const foreign={Origin:'http://elsewhere.example'};
 assert.equal((await ask('/api/x',{method:'POST',headers:foreign})).status,403);assert.equal((await ask('/native/input?id=a',{headers:foreign})).status,403);
 assert.equal((await ask('/native/session?id=a',{headers:{'Sec-WebSocket-Key':'x',...foreign}})).status,403);
});
test('requests reach the application as those of its own page',async()=>{
 const body=JSON.stringify({device:1}),r=await ask('/api/audio/start?x=1',{method:'POST',body,headers:{...remote,Origin:'http://'+remote.Host,Cookie:'ssbhost='+KEY,'Content-Length':body.length}});
 assert.deepEqual(JSON.parse(r.text),{url:'/api/audio/start?x=1',body});assert.equal(r.headers['set-cookie'],undefined);
 const last=seen.at(-1);assert.equal(last.headers.host,'127.0.0.1:'+APP);assert.equal(last.headers.origin,'http://127.0.0.1:'+APP);assert.equal(last.headers.cookie,undefined);
});
test('an older application gets the corrected DPDF stage, a newer one keeps its own',async()=>{
 const file=fs.readFileSync(path.join(__dirname,'../../../app/SSB_Speech_Lab_v4_2_0/worklets/neural_worklet.js'),'utf8');
 assert.equal((await ask('/neural_worklet.js?v=1')).text,file);assert.ok(!file.includes('alignmentTick'));
 worklet='// newer';assert.equal((await ask('/neural_worklet.js?v=2')).text,'// newer');
});
test('the chosen input is remembered',async()=>{
 const body=JSON.stringify({name:'USB Audio CODEC'});assert.equal((await ask('/native/choose-input',{method:'POST',body,headers:{'Content-Length':body.length}})).status,200);
 assert.equal(JSON.parse((await ask('/native/info')).text).input,'USB Audio CODEC');
});
test('several pages get filtered sound, and one of them transmits',async()=>{
 const a=await page('a');a.send({op:'reset',generation:5});
 for(const m of [{op:'create',id:1,name:'pcm-source',channels:[1]},{op:'create',id:2,name:'ssb-front-end',channels:[1,1,1]},{op:'link',from:1,output:0,to:2},{op:'tap',from:2,output:0,slot:0,channels:1},{op:'tap',from:1,output:0,slot:1,channels:1},{op:'tap',from:2,output:1,slot:2,channels:1},{op:'create',id:3,name:'ssb-neural-monitor',channels:[2]}])a.send(m);
 await wait(200);const input=http.get({host:'127.0.0.1',port:PORT,path:'/native/input?id=a',agent:false},r=>r.resume());input.on('error',()=>{});
 await wait(2500);assert.ok(a.messages.some(m=>m.id===3&&m.error));assert.ok(a.messages.some(m=>m.id===2&&m.data?.type==='meter'));
 const rate=a.audio.length*STEP/2.5;assert.ok(rate>40000&&rate<56000,rate+' samples per second');
 const last=decode(a.audio.at(-1)),level=x=>Math.sqrt(2*x.reduce((s,v)=>s+v*v,0)/STEP);assert.equal(last.generation,5);assert.equal(last.slots.length,3);
 assert.ok(Math.abs(level(last.slots[1])-.2)<.005,'the input '+level(last.slots[1]));assert.ok(Math.abs(level(last.slots[0])-.2)<.01,'the filtered sound '+level(last.slots[0]));
 // The second page has its own filters and does not disturb the first.
 const b=await page('b');b.send({op:'reset',generation:1});for(const m of [{op:'create',id:1,name:'pcm-source',channels:[1]},{op:'tap',from:1,output:0,slot:0,channels:1}])b.send(m);await wait(200);
 const second=http.get({host:'127.0.0.1',port:PORT,path:'/native/input?id=b',agent:false},r=>r.resume());second.on('error',()=>{});
 a.audio.length=0;await wait(1000);assert.ok(a.audio.length>30&&b.audio.length>30,a.audio.length+' and '+b.audio.length);assert.equal(decode(b.audio.at(-1)).slots.length,1);
 const post=(id,target,m={})=>{const body=JSON.stringify(m);return ask(target,{method:'POST',body,headers:{'X-Ssb-Page':id,'Content-Length':body.length}});},reached=target=>seen.filter(s=>s.url===target).length;
 await post('b','/api/audio/stop');assert.equal(reached('/api/audio/stop'),0,'the input stays open for the other page');
 assert.equal((await post('a','/api/voice/ptt',{on:true})).status,200);const refusal=await post('b','/api/voice/ptt',{on:true});assert.equal(refusal.status,409);assert.match(refusal.text,/used on the radio computer/);
 await post('b','/api/voice/stop');await post('b','/api/app/heartbeat',{active:false});assert.equal(reached('/api/voice/stop')+reached('/api/app/heartbeat'),0,'another page must not end or keep the transmission');
 await post('b','/native/settings',{ssbTest:'1'});await wait(100);assert.ok(a.messages.some(m=>m.settings?.ssbTest==='1'));assert.ok((await ask('/')).text.includes('"ssbTest":"1"'));
 a.socket.close();input.destroy();await wait(500);assert.equal(reached('/api/voice/stop'),1,'a closed page ends its transmission');
 assert.equal((await post('b','/api/voice/ptt',{on:true})).status,200);b.socket.close();second.destroy();
});
test('Quit in the page also ends this program',async()=>{
 const ended=new Promise(r=>child.on('exit',r));assert.equal((await ask('/api/quit',{method:'POST'})).status,200);assert.equal(await Promise.race([ended,wait(5000).then(()=>'still running')]),0);
});
