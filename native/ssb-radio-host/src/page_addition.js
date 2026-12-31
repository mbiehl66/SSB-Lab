/* Added by the Rust program to the end of the application's page, in the same
   script. The page keeps its layout, settings and detectors. Only the place of
   the filters changes: they run in the program on the radio computer, through
   the route that the page already has for filters outside its audio callback
   (WorkerAudio in worker_audio.js). What the program does not have yet, such as
   DPDF and digital modes, runs in this browser as in the application. */
(()=>{
const PAGE=window.ssbShared?.page||Array.from(crypto.getRandomValues(new Uint8Array(9)),b=>b.toString(16).padStart(2,'0')).join('');
const HERE=['127.0.0.1','localhost','[::1]'].includes(location.hostname);
const NO_INPUT='The radio’s sound input was not found. Connect the radio and switch it on, or choose its input in the list. The microphone is never used by itself.';
const realFetch=window.fetch.bind(window);
const send=(path,body)=>realFetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Ssb-Page':PAGE},body:JSON.stringify(body)});
const answer=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}});
let socket=null,opening=null,heard=0,generation=0;
let missing=false,useProgram=false,refused='',held=null,restarting=false,savedInput='';

/* ---- connection to the program ---- */
function connect(){
 if(socket?.readyState===WebSocket.OPEN)return Promise.resolve();
 return opening||(opening=new Promise((resolve,reject)=>{
  const ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/native/session?id='+PAGE);
  const timer=setTimeout(()=>ws.close(),5000);
  ws.binaryType='arraybuffer';
  ws.onopen=()=>{clearTimeout(timer);opening=null;socket=ws;heard=performance.now();resolve();};
  ws.onmessage=e=>{heard=performance.now();typeof e.data==='string'?receiveText(JSON.parse(e.data)):receiveData(e.data);};
  ws.onclose=()=>{clearTimeout(timer);opening=null;reject(Error('The radio computer does not answer'));if(socket===ws){socket=null;connectionLost();}};
 }));
}
const tell=m=>{if(socket?.readyState===WebSocket.OPEN)socket.send(JSON.stringify(m));};
function receiveText(m){
 if(m.pong)return;
 if(m.settings){window.ssbShared?.apply(m.settings);return;}
 if(m.radio){radioChanged(m.radio);return;}
 if(m.decoder){$('digital-status').textContent='The decoder is now used on '+m.decoder+'. Reset decode to use it here.';return;}
 program()?.receiveReply(m);
}
// Another laptop tuned the radio or changed its mode. This page follows without
// sending anything to the radio itself.
function radioChanged({hz,mode,owner}){
 if(owner)loadRadioOwner();
 const known=Number.isFinite(hz),select=$('if-sideband'),usual=sidebandForFrequency(known?hz:live.rigHz,appMode==='digital');
 if((mode==='usb'||mode==='lsb')&&(select.value==='auto'?usual:select.value)!==mode){select.value=usual===mode?'auto':mode;updateIfSideband();}
 if(select.value==='auto'||mode){
  live.ifAutoSide=select.value==='auto'?usual:select.value;
  try{live.ifNode?.port.postMessage({type:'sideband',side:live.ifAutoSide});}catch(e){}
 }
 if(known&&!live.rigDragging)updateRigBar(hz);
}
function receiveData(buffer){
 const view=new DataView(buffer),kind=view.getUint8(0),host=program();if(!host)return;
 if(kind===2){
  const steps=new Int16Array(buffer,8);
  host.receive({id:view.getUint32(4,true),data:{type:'furnaceSpectrum',db:Float32Array.from(steps,v=>v/100),hz:12000/1024}});return;
 }
 const slots=view.getUint8(1),frames=1024;if(kind!==1||view.getUint32(4,true)!==host.generation)return;
 const audio=new Float32Array(slots*frames);let at=12+8*slots;
 for(let slot=0;slot<slots;slot++){
  const same=view.getUint32(12+8*slot,true),scale=view.getFloat32(16+8*slot,true);
  if(same!==slot){audio.copyWithin(slot*frames,same*frames,(same+1)*frames);continue;}
  const pcm=new Int16Array(buffer,at,frames);at+=2*frames;
  for(let i=0,to=slot*frames;i<frames;i++)audio[to+i]=pcm[i]*scale;
 }
 host.receive({audio,slots,ms:view.getFloat32(8,true)});
}
// A sleeping computer or a lost Wi-Fi leaves a connection that never closes.
setInterval(()=>{if(!socket)return;if(performance.now()-heard>7000){const ws=socket;socket=null;ws.onclose=null;ws.close();connectionLost();}else tell({op:'ping'});},2000);

// Below about -98 dBm the radio's S-meter has no reading. Applications from
// before this program's version 0.3.1 show that as a noise of 0.
const pageNoiseS=noiseSReading;
noiseSReading=(...a)=>{const text=pageNoiseS(...a);return text==='0.0'?'<0.5':text;};

/* ---- filters in the program ---- */
const program=()=>live.workerAudio instanceof ProgramAudio?live.workerAudio:null;
const BrowserWorkerAudio=WorkerAudio,wantedByPage=workerAudioWanted;
class ProgramAudio extends BrowserWorkerAudio{
 constructor(ctx,options){
  const empty=URL.createObjectURL(new Blob([''],{type:'text/javascript'}));
  super(ctx,empty,options);
  this.worker.terminate();URL.revokeObjectURL(empty);
  this.worker={postMessage:m=>this.operation(m),terminate:()=>tell({op:'reset',generation:0})};
  // Answers to an earlier graph must not reach this one.
  this.generation=++generation;this.nextId=1+1000*generation;this.notches='';this.waiting=null;
  tell({op:'reset',generation});
 }
 operation(m){
  if(m.op==='load'){queueMicrotask(()=>this.receive({loaded:m.url}));return;} // built in
  const data=m.op==='message'?m.data:null;
  if(data?.type==='pcm')return; // the program reads the radio itself
  // The change to a digital mode follows: see the check below.
  if(data?.type==='settings'&&data.fixedOutput===false)return;
  if(data?.type==='notches'){
   // The detectors report up to 125 times a second, mostly without a change.
   const text=JSON.stringify(m);if(text===this.notches)return;this.notches=text;
   if(!this.waiting)this.waiting=setTimeout(()=>{this.waiting=null;socket?.readyState===WebSocket.OPEN&&socket.send(this.notches);},30);
   return;
  }
  tell(m);
 }
 receiveReply(m){
  if(!m.error){this.receive(m);return;}
  console.warn('Radio computer:',m.error);
  if(filtersFit())refused=m.error; // unexpected: stay with this browser's filters
 }
}
WorkerAudio=class{constructor(ctx,url,options){return useProgram?new ProgramAudio(ctx,options):new BrowserWorkerAudio(ctx,url,options);}};
// Whether the program has everything that the present settings need.
function filtersFit(){
 return !refused&&!!socket&&$('live-engine').value==='conventional'&&fixedSsbOutput()&&!$('mvdr_candidate')?.checked&&!$('adaptive_wide_noise').checked
  &&!(selectedVadMode()==='v12_gate'&&gateVadEligible());
}
workerAudioWanted=()=>{
 useProgram=filtersFit();
 if(live.ctx&&live.workerAudio&&!!program()!==useProgram)liveClose();
 return useProgram||!isSecureContext||wantedByPage();
};
// Without encryption, browsers offer no AudioWorklet. The page asks for it even
// where it uses the other route.
if(!('audioWorklet' in AudioContext.prototype))Object.defineProperty(AudioContext.prototype,'audioWorklet',{value:{addModule:()=>Promise.reject(Error('This needs the encrypted link (https) of the radio computer'))}});

/* ---- restarts, as in checkSound() ---- */
function pause(){
 held={muted:live.muted,failure:live.neuralFailure};live.preserveSolarRestart=true;liveClose();
 // The clock of the next sound output starts at zero; do not take that for a slow one.
 soundPace=null;soundClock=-1;soundLostAt=0;
}
async function resume(){
 const {muted,failure}=held;held=null;
 await usbStart();
 if(!live.playing)return;
 if(muted)toggleMute();
 if(failure&&!live.neuralFailure){live.neuralFailure=failure;neuralQuickStatus();}
}
async function restart(){
 if(restarting)return;restarting=true;
 try{pause();await resume();}finally{restarting=false;}
}
async function connectionLost(){
 if(live.playing&&live.sourceMode==='usb'&&program()&&!held)pause();
 for(;;){
  if(held){const text='The connection to the radio computer was lost. Reconnecting…';liveSay(text,true);$('usb-monitor-status').textContent=text;}
  await new Promise(r=>setTimeout(r,1000));
  try{
   await connect();
   if(!held)return;
   await resume();if(live.playing)liveSay('The connection to the radio computer is back.');
   return;
  }catch(e){}
 }
}
// DPDF, digital modes and trial options move the filters to this browser and back.
setInterval(()=>{
 if(restarting||held||!socket||!live.playing||live.sourceMode!=='usb'||engineSwitching||soundRestarting||speakersReopening)return;
 if(!!program()!==filtersFit())restart();
},500);
const engineChanged=neuralEngineChanged;
neuralEngineChanged=async fallback=>{
 if(!program()||!live.playing||$('live-engine').value==='conventional')return engineChanged(fallback);
 syncNeuralButtons();return restart();
};

/* ---- requests ---- */
// The program lets only one page transmit and decode text. A page takes that over
// only when its operator asks for it, not when it recovers by itself.
let touched=-1e9;
for(const type of ['pointerdown','keydown','change'])addEventListener(type,()=>{touched=performance.now();},true);
const beacon=navigator.sendBeacon.bind(navigator);
navigator.sendBeacon=(url,data)=>beacon(url+(url.includes('?')?'&':'?')+'page='+PAGE,data);
window.fetch=async(url,options)=>{
 const path=typeof url==='string'?url.split('?')[0]:'';
 if(!path.startsWith('/api/'))return realFetch(url,options);
 if(path==='/api/audio/start'){
  const wanted=JSON.parse(options.body||'{}');
  if(!wanted.name&&(wanted.device===null||wanted.device===undefined)){missing=true;return answer({error:NO_INPUT},400);}
  missing=false;
  if(usbManualDevice&&wanted.name&&wanted.name!==savedInput){savedInput=wanted.name;send('/native/choose-input',{name:savedInput}).catch(()=>{});}
 }
 const headers=new Headers(options?.headers);headers.set('X-Ssb-Page',PAGE);if(performance.now()-touched<3000)headers.set('X-Ssb-Wanted','1');
 return realFetch(path==='/api/audio/stream'&&program()?'/native/input?id='+PAGE:url,{...options,headers});
};

/* ---- the radio's sound input ---- */
const info=realFetch('/native/info').then(r=>r.json()).catch(()=>({}));
info.then(i=>{savedInput=i.input||'';showAddress();});
const listDevices=usbDevices,automaticChoice=usbAutomaticChoice;
usbDevices=async force=>{
 await info;
 const found=await listDevices(force),el=$('usb-monitor-device');if(found===null)return found;
 // Remembered on the radio computer, so that every laptop finds it.
 const saved=[...el.options].find(o=>o.value&&savedInput&&o.text===savedInput);
 if(saved&&!usbManualDevice){el.value=saved.value;usbManualDevice=true;$('usb-auto-label').textContent=saved.text;if($('tabusb').checked&&!live.playing)sourceLabel(inputDeviceLabel(saved.text));}
 if(el.options.length&&!el.options[0].value)el.options[0].text='Choose the radio’s input…';
 if(!el.value){$('usb-auto-label').textContent='not found';if($('tabusb').checked&&!live.playing)sourceLabel('No radio input');}
 return found;
};
usbAutomaticChoice=async()=>{savedInput='';send('/native/choose-input',{name:''}).catch(()=>{});return automaticChoice();};

// Choosing an input starts it, also when nothing was playing.
const applyDevice=applyUsbDevice;
applyUsbDevice=async()=>{await applyDevice();if(!live.playing&&$('tabusb').checked&&$('usb-monitor-device').value)await usbStart();};
// A radio that is connected later starts by itself.
setInterval(async()=>{
 if(!missing||live.playing||held||!socket||!$('tabusb').checked||$('usb-device-details')?.open)return;
 await send('/api/audio/reset',{}).catch(()=>{});await usbDevices(true);
 if(missing&&!live.playing&&$('usb-monitor-device').value){missing=false;await usbStart();}
},5000);
// After an interruption, Play starts the radio again and not a sound file.
const play=livePlay;
livePlay=async()=>{if(!live.playing&&$('tabusb').checked)live.sourceMode='usb';return play();};

/* ---- every page is a full interface, on whichever computer it is open ---- */
let voiceHere=false;
isLocalHost=()=>true;
remotePage=()=>voiceHere;
// Voice transmission uses the microphone of the computer in front of the operator.
if(!HERE){
 const here=f=>(...a)=>{voiceHere=true;try{return f(...a);}finally{voiceHere=false;}};
 voiceDevices=here(voiceDevices);voiceInputChanged=here(voiceInputChanged);voiceSetHeld=here(voiceSetHeld);voiceVoxToggle=here(voiceVoxToggle);
 remoteMicStart=here(remoteMicStart);remoteMicStop=here(remoteMicStop);
 voiceDevices().catch(()=>{});
}
async function showAddress(){
 const {address}=await info,el=$('lan-address');if($('lan-enable'))$('lan-enable').hidden=true;if(!el)return;
 el.textContent=address?'Other computers: ':'Other computers: no network found';
 if(address){const a=document.createElement('a');a.href=address;a.textContent=address;el.append(a);}
}
renderLanAddress=()=>{showAddress();};
connect().catch(()=>connectionLost());
window.ssbRadioHost={state:()=>({program:!!program(),refused,connected:!!socket,gaps:live.workerAudio?.gaps??null,lead:live.workerAudio?.lead??null,share:live.workerAudio?.loadShare??null})};
})();
