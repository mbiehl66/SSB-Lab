// Offline replay of the maintained front-end and detector code. Web Audio
// analyser spectra are approximated with Blackman FFTs and magnitude smoothing.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
let fft=null;
if(process.env.SSB_JS_FFT!=='1'){
  try{fft=require('./fastfft.node');}catch(e){if(process.env.SSB_REQUIRE_FFT==='1')throw e;}
}
const [app,inputFile,outputFile,mode]=process.argv.slice(2);
if(!app||!inputFile||!outputFile)throw Error('Usage: node render.cjs APP INPUT.f32 OUTPUT.f32');
const root=path.resolve(app),read=p=>fs.readFileSync(path.join(root,p),'utf8');
class Analyzer {
  constructor(n,smoothing){
    this.fftSize=n;this.frequencyBinCount=n/2;this.smoothing=smoothing;
    this.ring=new Float64Array(n);this.re=new Float64Array(n);this.im=new Float64Array(n);
    this.mag=new Float64Array(n/2);this.db=new Float32Array(n/2);this.pos=0;
    this.raw=this.re.subarray(0,n/2);
    this.rev=new Uint32Array(n);this.win=new Float64Array(n);this.c=new Float64Array(n/2);this.s=new Float64Array(n/2);
    const bits=Math.log2(n);
    for(let i=0;i<n;i++){
      let x=i,r=0;for(let j=0;j<bits;j++){r=(r<<1)|(x&1);x>>=1;}this.rev[i]=r;
      this.win[i]=.42-.5*Math.cos(2*Math.PI*i/n)+.08*Math.cos(4*Math.PI*i/n);
    }
    for(let i=0;i<n/2;i++){this.c[i]=Math.cos(2*Math.PI*i/n);this.s[i]=-Math.sin(2*Math.PI*i/n);}
  }
  push(x){this.ring[this.pos]=x;this.pos=(this.pos+1)%this.fftSize;}
  scan(){
    const n=this.fftSize,r=this.re,im=this.im;
    if(fft){
      fft.scan(this.ring,this.win,this.raw,this.pos);
      for(let i=0;i<n/2;i++){
        this.mag[i]=this.smoothing*this.mag[i]+(1-this.smoothing)*this.raw[i];
        this.db[i]=20*Math.log10(this.mag[i]+1e-12);
      }
      return this.db;
    }
    for(let i=0;i<n;i++){const j=this.rev[i];r[j]=this.ring[(this.pos+i)%n]*this.win[i];im[j]=0;}
    for(let size=2;size<=n;size*=2){
      const half=size/2,step=n/size;
      for(let start=0;start<n;start+=size)for(let j=0;j<half;j++){
        const a=start+j,b=a+half,k=j*step,c=this.c[k],s=this.s[k];
        const tr=c*r[b]-s*im[b],ti=c*im[b]+s*r[b];
        r[b]=r[a]-tr;im[b]=im[a]-ti;r[a]+=tr;im[a]+=ti;
      }
    }
    for(let i=0;i<n/2;i++){
      const m=Math.hypot(r[i],im[i])/n;
      this.mag[i]=this.smoothing*this.mag[i]+(1-this.smoothing)*m;
      this.db[i]=20*Math.log10(this.mag[i]+1e-12);
    }
    return this.db;
  }
  getFloatFrequencyData(out){out.set(this.scan());}
}
const processors={},events=[];
class AudioWorkletProcessor {
  constructor(){this.port={postMessage:m=>{if(m.type==='furnaceSpectrum')events.push(m.db.slice());}};}
}
const ctx=vm.createContext({AudioWorkletProcessor,sampleRate:48000,registerProcessor:(n,c)=>processors[n]=c,
  Math,Float32Array,Float64Array,Uint16Array,Set,Object,Number});
vm.runInContext(read('worklets/front_end_worklet.js'),ctx);
const C=processors['ssb-front-end'],p=new C();
const modern=fs.existsSync(path.join(root,'ssb/interference/receiver_notch_bank.js'));
function send(m){p.port.onmessage({data:m});}
send({type:'parameters',params:{enable_bandpass:true,enable_blanker:false,enable_notch:mode!=='off'&&mode!=='spectral',
  band_low:250,band_high:2950,band_order:4,notch:.95,furnace_detector:modern&&mode!=='off'&&mode!=='spectral'}});
const solar=new (require(mode==='collective'?path.join(__dirname,'solar_collective_candidate.js'):path.join(root,'ssb/interference/solar_comb.js')))();
const furnace=new (require(path.join(root,'ssb/interference/furnace_comb.js')))();
const rawF=new Analyzer(4096,.2),solarA=new Analyzer(32768,.55),toneA=new Analyzer(8192,.25);
const elements={solar_comb:{checked:mode!=='furnace_only'&&mode!=='spectral'},furnace_comb:{checked:mode!=='solar_only'&&mode!=='spectral'},enable_notch:{checked:true},
  notch_manual:{checked:false},notch_threshold:{value:'14'},band_low:{value:'250'}};
const live={playing:true,ctx:{sampleRate:48000},notchAnalyser:toneA,tracks:[],generalNotches:[],
  solarNotches:[],furnaceNotches:[]};
const html=read('ssb/interface/interface.html');
function part(a,b){return html.slice(html.indexOf(a),html.indexOf(b,html.indexOf(a)));}
const functions=part('function applyCombNotches(){','function syncFurnaceTimer()')+
  part('function mergeCombNotches(list){','function createAfMeterTap(source)')+
  part('function runAutoNotchScan(){','let appMode=');
const ui=vm.createContext({live,window:{__ssbLiveReady:true},$:id=>elements[id]||(elements[id]={}),processingHighHz:()=>2950,
  updateSuppressionSummary:()=>{},drawSpectrum:()=>{},autoNotches:[],
  setReceiverNotches:(notches,solarComb)=>send({type:'notches',notches,solarComb}),
  Math,Float32Array,Number});
vm.runInContext(functions,ui);
const raw=fs.readFileSync(inputFile);
const input=new Float32Array(raw.buffer,raw.byteOffset,raw.byteLength/4);
const output=new Float32Array(input.length);
let nextF=384,nextS=4800,nextA=2400;
const o=[[new Float32Array(128)],[new Float32Array(128)],[new Float32Array(128)]];
for(let pos=0;pos<input.length;pos+=128){
  const block=new Float32Array(128);block.set(input.subarray(pos,pos+128));
  p.process([[block]],o);
  for(let j=0;j<128&&pos+j<input.length;j++){
    output[pos+j]=o[0][0][j];
    rawF.push(block[j]);solarA.push(modern?o[1][0][j]:block[j]);
    toneA.push(modern?o[2][0][j]:block[j]);
  }
  const end=pos+128;live.ctx.currentTime=end/48000;
  if(mode==='off')continue;
  if(modern&&elements.furnace_comb.checked){
    while(events.length){
      const q=furnace.update(events.shift(),12000/1024,800,2950);
      live.furnaceNotches=q.notches;ui.applyCombNotches();
    }
  }else if(!modern&&elements.furnace_comb.checked&&end>=nextF){
    const q=furnace.update(rawF.scan(),48000/4096,800,2950);
    live.furnaceNotches=q.notches;ui.applyCombNotches();nextF+=384;
  }
  if(end>=nextS&&elements.solar_comb.checked){
    const q=solar.update(solarA.scan(),48000/32768,250,2950,14);
    live.solarNotches=q.notches;ui.applyCombNotches();nextS+=4800;
  }
  if(end>=nextA){ui.runAutoNotchScan();nextA+=2400;}
}

if(mode==='spectral'||mode==='bothspec'){
  const ps={};
  const sc=vm.createContext({AudioWorkletProcessor,sampleRate:48000,registerProcessor:(n,c)=>ps[n]=c,
    Math,Float32Array,Float64Array,Uint16Array,Set,Object,Number});
  vm.runInContext(read('worklets/live_worklet.js'),sc);
  const cf=new ps['ssb-live-dsp']();
  cf.port.onmessage({data:{type:'parameters',params:{enable_bandpass:false,enable_blanker:false,
    enable_notch:false,enable_nr:true,fast_path:false,low_latency:false,enable_gate:false,
    chain_order:['spectral'],chain_enabled:{spectral:true,mask:false,multi:false},
    chain_strength:{spectral:0.14444444444444443,mask:0,multi:0},mvdr_candidate:false}}});
  cf.cfWet=cf.cfWetTarget=1;
  const delayed=new Float32Array(Math.ceil((output.length+4096)/128)*128);
  for(let pos=0;pos<delayed.length;pos+=128){
    const b=new Float32Array(128);b.set(output.subarray(pos,pos+128));
    const o=[[new Float32Array(128)]];
    cf.process([[b]],o);delayed.set(o[0][0],pos);
  }
  output.set(delayed.subarray(cf.N,cf.N+output.length));
}
fs.writeFileSync(outputFile,Buffer.from(output.buffer));




