// Two browsers' worth of connections to the running program: access rules, sound, shared controls.
// Needs the program: cargo build --release. Run with: node --test tests/network.cjs
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),http=require('node:http'),{spawn}=require('node:child_process');
const {rust,start,C,F,O}=require('./compare.cjs');
const program=path.join(__dirname,'../target/release/ssb-radio-host'+(process.platform==='win32'?'.exe':'')),PORT=50140,KEY='test-key';
const folder=fs.mkdtempSync(path.join(os.tmpdir(),'ssb-network-')),wait=ms=>new Promise(r=>setTimeout(r,ms));
const get=(target,headers={})=>new Promise((resolve,reject)=>http.get({host:'127.0.0.1',port:PORT,path:target,headers,agent:false},r=>{r.resume();r.on('end',()=>resolve(r));}).on('error',reject));
// A tone and noise that repeats after 2 s, a whole number of blocks and packets.
const loop=375*128*2,sound=Int16Array.from({length:loop},(_,n)=>6000*Math.sin(2*Math.PI*700*n/48000)*(n%24000<12000)+((Math.imul(n,1103515245)>>>16)%600-300));
function wav(samples){const h=Buffer.alloc(44);h.write('RIFF',0);h.writeUInt32LE(36+2*samples.length,4);h.write('WAVEfmt ',8);h.writeUInt32LE(16,16);h.writeUInt16LE(1,20);h.writeUInt16LE(1,22);h.writeUInt32LE(48000,24);h.writeUInt32LE(96000,28);h.writeUInt16LE(2,32);h.writeUInt16LE(16,34);h.write('data',36);h.writeUInt32LE(2*samples.length,40);return Buffer.concat([h,Buffer.from(samples.buffer)]);}
function listen(){
 const c={packets:[],states:[],pongs:[]},s=c.socket=new WebSocket(`ws://127.0.0.1:${PORT}/sound`);s.binaryType='arraybuffer';
 s.onmessage=e=>{if(typeof e.data!=='string')c.packets.push({number:new DataView(e.data).getUint32(0,true),pcm:new Int16Array(e.data,4)});else{const m=JSON.parse(e.data);(m.type==='pong'?c.pongs:c.states).push(m);}};
 c.send=m=>s.send(JSON.stringify(m));return new Promise((resolve,reject)=>{s.onopen=()=>resolve(c);s.onerror=()=>reject(Error('no connection'));});
}
let child,output='';
test.before(async()=>{
 fs.writeFileSync(path.join(folder,'access-key.txt'),KEY+'\n');fs.writeFileSync(path.join(folder,'sound.wav'),wav(sound));
 child=spawn(program,['--file',path.join(folder,'sound.wav'),'--port',String(PORT)],{env:{...process.env,SSB_LAB_DATA_DIR:folder,SSB_LAB_NO_BROWSER:'1'}});
 for(const s of [child.stdout,child.stderr])s.on('data',d=>{output+=d;});
 for(let i=0;i<50&&!output.includes('Close this window');i++)await wait(100);
});
test.after(()=>{child.kill();fs.rmSync(folder,{recursive:true});});

test('only this computer and browsers with the key are admitted',async()=>{
 assert.equal((await get('/')).statusCode,200);
 const remote={Host:'192.168.1.5:'+PORT};
 assert.equal((await get('/',remote)).statusCode,403);assert.equal((await get('/sound',remote)).statusCode,403);
 assert.equal((await get('/?key=wrong',remote)).statusCode,403);
 const admitted=await get('/?key='+KEY,remote);assert.equal(admitted.statusCode,200);
 assert.equal((await get('/',{...remote,Cookie:admitted.headers['set-cookie'][0].split(';')[0]})).statusCode,200);
 assert.equal((await get('/sound',{Origin:'http://elsewhere.example','Sec-WebSocket-Key':'x'})).statusCode,403);
 assert.equal((await get('/other')).statusCode,404);
});
test('the network carries the filtered sound without gaps, in real time',async()=>{
 const a=await listen(),b=await listen(),from=Date.now();await wait(4000);
 const seconds=(Date.now()-from)/1000;
 for(const c of [a,b]){
  c.packets.forEach((p,i)=>assert.equal(p.number,c.packets[0].number+i));
  const rate=c.packets.length*512/seconds;assert.ok(Math.abs(rate-48000)<2500,`${rate} samples per second`);
 }
 const last=a.packets.at(-1).number+1,input=new Float32Array(last*512);for(let i=0;i<input.length;i++)input[i]=sound[i%loop]/32768;
 // Gain as calculated by the program for 0 dB.
 const {audio}=rust(input,start.map(e=>e.to==='cf'&&e.data.params?C(0,{...e.data.params,chain_strength:{spectral:strength(3),mask:0,multi:0}}):e));
 let worst=0;for(const p of a.packets)p.pcm.forEach((v,i)=>{const x=audio[p.number*512+i];worst=Math.max(worst,Math.abs(v-Math.trunc(x<0?x*32768:x*32767)));});
 assert.ok(worst<=1,`largest difference ${worst} steps`);
 a.socket.close();b.socket.close();
});
test('a control in one browser changes the sound and the other browser',async()=>{
 const a=await listen(),b=await listen();await wait(500);
 a.send({type:'set',contest:true,level:7});a.send({type:'ping',t:5});await wait(700);
 const s=b.states.at(-1);assert.equal(s.settings.contest,true);assert.equal(s.settings.level,7);assert.equal(s.listeners,2);assert.equal(Math.round(s.filterDelayMs),21);
 assert.deepEqual(a.pongs,[{type:'pong',t:5}]);
 // Back within the fade: the sound must return.
 a.send({type:'set',contest:false});await wait(5);a.send({type:'set',contest:true});await wait(900);
 // 0.53 s: the tone pauses for 0.25 s at a time.
 assert.ok(Math.max(...a.packets.slice(-50).flatMap(p=>[...p.pcm]))>1000,'there is sound');
 a.send({type:'set',contest:false,level:3});a.send({type:'nonsense'});a.socket.send('{');await wait(300);
 assert.equal(a.states.at(-1).settings.contest,false);a.socket.close();b.socket.close();
});
// spectralStrengthForLevel in the page.
function strength(level){
 const page=fs.readFileSync(path.join(__dirname,'../../../app/SSB_Speech_Lab_v4_2_0/ssb/interface/interface.html'),'utf8');
 const at=page.indexOf('const IC7300_NR_ALPHA_15'),end=page.indexOf('\n}',at)+2;return Function(page.slice(at,end)+';return spectralStrengthForLevel;')()(level);
}
