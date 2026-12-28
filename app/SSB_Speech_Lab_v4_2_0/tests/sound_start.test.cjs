const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const ui=fs.readFileSync(path.join(__dirname,'../ssb/interface/interface.html'),'utf8');
const between=(a,b)=>{const i=ui.indexOf(a),j=ui.indexOf(b,i);assert(i>=0&&j>i,a);return ui.slice(i,j);};
const source=between('async function livePlay(){','function liveSeek(v)')
 .replace(/\bif\(remotePage\(\)\)/,'if(false)');
function page(state){
 const elements={};
 const $=id=>elements[id]??={textContent:'',selectedOptions:[{text:'CF'}],setAttribute(){}};
 const live={sourceMode:'usb',playing:true,muted:false,ctx:{state,currentTime:0,suspend:async()=>{},resume:async()=>{}},muteGain:{gain:{setTargetAtTime(v){this.value=v;}}}};
 const f=new Function('$','live','resumeLiveContext','liveSay','usbStart',source+between('// Live input can run while','async function toggleRecord')+
  '\nreturn {livePlay,playButtonLabel,soundStateChanged};');
 const api=f($,live,async()=>{live.ctx.state='running';api.soundStateChanged();},t=>{$('live-status').textContent=t;},()=>{});
 return {api,live,button:$('live-play'),status:$('live-status')};
}
test('the first press of the button starts held-back sound instead of muting it',async()=>{
 const p=page('suspended');p.status.textContent='Live input is running; click anywhere on the page to allow audio playback.';
 p.api.playButtonLabel();assert.equal(p.button.textContent,'▶ Play');
 await p.api.livePlay();
 assert.equal(p.live.muted,false);assert.equal(p.button.textContent,'Mute');assert.equal(p.status.textContent,'Monitoring CF.');
});
test('the button mutes and unmutes sound that is already playing',async()=>{
 const p=page('running');
 await p.api.livePlay();assert.equal(p.live.muted,true);assert.equal(p.button.textContent,'Unmute');
 await p.api.livePlay();assert.equal(p.live.muted,false);assert.equal(p.button.textContent,'Mute');
});
test('unmuting reopens the connection to the speakers, without showing Play',async()=>{
 const p=page('running'),calls=[],labels=[];
 for(const [k,s] of [['suspend','suspended'],['resume','running']])p.live.ctx[k]=async()=>{calls.push(k);p.live.ctx.state=s;p.api.soundStateChanged();labels.push(p.button.textContent);};
 await p.api.livePlay();assert.deepEqual(calls,[]);
 await p.api.livePlay();await new Promise(r=>setTimeout(r,20));
 assert.deepEqual(calls,['suspend','resume']);assert(!labels.includes('▶ Play'));assert.equal(p.button.textContent,'Mute');
});
test('on a network page the first press starts the sound without muting it',async()=>{
 const code=between('function remotePlayLabel(){','async function remoteListenToggle')+between('async function livePlay(){'," if(live.sourceMode==='usb'){\n  if(live.playing)")+'}';
 const button={textContent:''};
 const p=new Function('$','live','remotePage','remoteCommand',`let hostPlaying=true,remoteOn=false,remoteMuted=false,remoteGain=null,remoteCtx=null;
  async function remoteStart(){remoteOn=true;}
  ${code}
  return {livePlay,remotePlayLabel,state:()=>[remoteOn,remoteMuted]};`)(()=>button,{sourceMode:'usb'},()=>true,()=>{});
 p.remotePlayLabel();assert.equal(button.textContent,'▶ Play');
 await p.livePlay();assert.deepEqual(p.state(),[true,false]);assert.equal(button.textContent,'Mute');
 await p.livePlay();assert.deepEqual(p.state(),[true,true]);assert.equal(button.textContent,'Unmute');
});
