// Offline replay of the maintained front-end and detector code. Web Audio
// analyser spectra are approximated with Blackman FFTs and magnitude smoothing.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
let fft=null;
if(process.env.SSB_JS_FFT!=='1'){
  try{fft=require('./fastfft.node');}catch(e){if(process.env.SSB_REQUIRE_FFT==='1')throw e;}
}
const [app,inputFile,outputFile,mode,stemPrefix]=process.argv.slice(2);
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
let worklet=read('worklets/front_end_worklet.js');
// Measurement-only tap immediately after the bandpass, before any notch.
worklet=worklet.replace('y=this.bank.tick(y,this.params.enable_notch?strength:0);',
  'if(outputs[3]?.[0])outputs[3][0][i]=y; y=this.bank.tick(y,this.params.enable_notch?strength:0);');
vm.runInContext(worklet,ctx);
const C=processors['ssb-front-end'],p=new C();
const stems=stemPrefix?[new C(),new C()]:[];
const frozen=stemPrefix?new C():null;
if(frozen){
  const stage=frozen.bank.stage;
  frozen.bank.stage=function(y,group,strength){
    return group===this.groups.furnace?y:stage.call(this,y,group,strength);
  };
}
const modern=fs.existsSync(path.join(root,'ssb/interference/receiver_notch_bank.js'));
function send(m){
  p.port.onmessage({data:m});
  for(const q of [...stems,...(frozen?[frozen]:[])])q.port.onmessage({data:m.type==='parameters'?{...m,params:{...m.params,furnace_detector:false}}:m});
}
send({type:'parameters',params:{enable_bandpass:true,enable_blanker:false,enable_notch:mode!=='off',
  band_low:250,band_high:2950,band_order:4,notch:.95,furnace_detector:modern&&mode!=='off'&&mode!=='furnace_off'&&mode!=='furnace_raw48'}});
const solar=new (require(mode==='collective'?path.join(__dirname,'solar_collective_candidate.js'):path.join(root,'ssb/interference/solar_comb.js')))();
const furnace=new (require(path.join(root,'ssb/interference/furnace_comb.js')))();
const rawF=new Analyzer(4096,.2),solarA=new Analyzer(32768,.55),toneA=new Analyzer(8192,.25);
const elements={solar_comb:{checked:mode!=='solar_off'},furnace_comb:{checked:mode!=='furnace_off'},enable_notch:{checked:mode!=='afn_off'},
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
function readFloats(file){const b=fs.readFileSync(file);return new Float32Array(b.buffer,b.byteOffset,b.byteLength/4);}
const raw=fs.readFileSync(inputFile);
const input=new Float32Array(raw.buffer,raw.byteOffset,raw.byteLength/4);
const output=new Float32Array(input.length);
const stemInput=stems.length?[readFloats(stemPrefix+'.clean'),readFloats(stemPrefix+'.noise')]:[];
const stemOutput=stems.map(()=>new Float32Array(input.length));
const frozenOutput=new Float32Array(input.length);
const powers=stems.map(()=>[0,0,0,0]);
const trace=[];
let nextF=384,nextS=4800,nextA=2400,nextTrace=4800;
const buffers=()=>Array.from({length:4},()=>[new Float32Array(128)]);
const o=buffers(),fo=buffers(),so=stems.map(buffers),sb=stems.map(()=>new Float32Array(128));
for(let pos=0;pos<input.length;pos+=128){
  const block=new Float32Array(128);block.set(input.subarray(pos,pos+128));
  p.process([[block]],o);
  if(frozen){
    frozen.process([[block]],fo);
    frozenOutput.set(fo[0][0].subarray(0,Math.min(128,input.length-pos)),pos);
  }
  for(let k=0;k<stems.length;k++){
    sb[k].fill(0);sb[k].set(stemInput[k].subarray(pos,pos+128));
    stems[k].process([[sb[k]]],so[k]);
    stemOutput[k].set(so[k][0][0].subarray(0,Math.min(128,input.length-pos)),pos);
    for(let j=0;j<128&&pos+j<input.length;j++)if(pos+j>=144000&&pos+j<input.length-24000){
      const vals=[so[k][3][0][j],so[k][1][0][j],so[k][2][0][j],so[k][0][0][j]];
      for(let l=0;l<4;l++)powers[k][l]+=vals[l]*vals[l];
    }
  }
  for(let j=0;j<128&&pos+j<input.length;j++){
    output[pos+j]=o[0][0][j];
    rawF.push(block[j]);
    solarA.push(!modern||mode==='raw_solar'||mode==='raw_both'?block[j]:mode==='pre_solar'?o[3][0][j]:o[1][0][j]);
    toneA.push(!modern||mode==='raw_afn'||mode==='raw_both'?block[j]:o[2][0][j]);
  }
  const end=pos+128;
  if(mode==='off')continue;
  if(modern&&mode!=='furnace_raw48'){
    while(events.length){
      const q=furnace.update(events.shift(),12000/1024,800,2950);
      live.furnaceNotches=q.notches;ui.applyCombNotches();
    }
  }else if(end>=nextF){
    const q=furnace.update(rawF.scan(),48000/4096,800,2950);
    live.furnaceNotches=q.notches;ui.applyCombNotches();nextF+=384;
  }
  if(end>=nextS&&elements.solar_comb.checked){
    const q=solar.update(solarA.scan(),48000/32768,250,2950,14);
    live.solarNotches=mode==='solar_half'?q.notches.map(n=>({...n,depth:(n.depth??1)*.5})):q.notches;
    ui.applyCombNotches();nextS+=4800;
  }
  if(end>=nextA){ui.runAutoNotchScan();nextA+=2400;}
  if(stemPrefix&&end>=nextTrace){
    trace.push({sample:end,solar:(live.solarNotches||[]).map(n=>[n.freq,n.width,n.depth]),
      furnace:(live.furnaceNotches||[]).length,tone:(live.generalNotches||[]).length});
    nextTrace+=4800;
  }
}
fs.writeFileSync(outputFile,Buffer.from(output.buffer));
if(stemPrefix){
  for(let k=0;k<stems.length;k++)fs.writeFileSync(stemPrefix+(k?'.outnoise':'.outclean'),Buffer.from(stemOutput[k].buffer));
  fs.writeFileSync(stemPrefix+'.frozen',Buffer.from(frozenOutput.buffer));
  process.stdout.write(JSON.stringify({powers,trace}));
}

