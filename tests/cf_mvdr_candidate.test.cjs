'use strict';
const fs=require('node:fs'),path=require('node:path');
const test=require('node:test');

const assert=(condition,msg)=>{if(!condition)throw Error(msg);};
function runCandidateChecks(source){
  const result=[];
  for(const fs of [44100,48000]){
    const load=new Function('sampleRate','AudioWorkletProcessor','registerProcessor',source+'\n');
    let Processor;
    load(fs,class{constructor(){this.port={postMessage:m=>{this.lastMeter=m;}};}},(name,cls)=>{Processor=cls;});
    function run({enabled=true,level=3,low=false,legacy=false,tone=false,zero=false,dynamic=false}={}){
      const node=new Processor();
      node.onMessage({type:'parameters',params:{enable_blanker:false,enable_bandpass:false,enable_notch:false,enable_nr:enabled,
        low_latency:low,chain_order:['spectral'],chain_enabled:{spectral:true,mask:false,multi:false},chain_strength:{spectral:.3,mask:0,multi:0},
        mvdr_candidate:!legacy,mvdr_level:level,enable_gate:false}});
      node.cfWet=node.cfWetTarget=1;
      let seed=71,pe=0,qe=0,err=0,n=0,so=0,co=0,sr=0,cr=0;
      const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296-.5;};
      for(let start=0;start<fs*4;start+=128){
        const input=new Float32Array(128),out=new Float32Array(128),ref=new Float32Array(128);
        for(let i=0;i<128;i++)input[i]=zero?0:.03*rand()+(tone&&start+i>=2*fs?.06*Math.sin(2*Math.PI*750*(start+i)/fs):0);
        if(dynamic&&start%4096===0)node.onMessage({type:'parameters',params:{mvdr_level:1+Math.floor(start/4096)%10}});
        node.process([[input]],[[out,ref]]);
        for(let i=0;i<128;i++){
          assert(Number.isFinite(out[i]),'nonfinite output');
          if(start>=3*fs){pe+=out[i]**2;qe+=ref[i]**2;err+=(out[i]-ref[i])**2;n++;
            const ph=2*Math.PI*750*(start+i)/fs;so+=out[i]*Math.sin(ph);co+=out[i]*Math.cos(ph);sr+=ref[i]*Math.sin(ph);cr+=ref[i]*Math.cos(ph);}
        }
      }
      return {db:10*Math.log10(qe/Math.max(pe,1e-30)),error:Math.sqrt(err/Math.max(n,1)),tone:Math.hypot(so,co)/Math.max(Math.hypot(sr,cr),1e-30),node};
    }
    for(const low of [false,true]){
      const bypass=run({enabled:false,low});
      assert(bypass.error<1e-7,'NR off must preserve delayed reference');
      const silence=run({zero:true,low});assert(silence.error===0,'silence');
      const dynamic=run({dynamic:true,low});assert(dynamic.node.mvdrState.t>0,'dynamic dial state');
      const noise=[1,3,6,10].map(level=>run({level,low}).db);
      assert(noise.every((v,i)=>i===0||v>noise[i-1]),'noise attenuation not monotonic: '+noise);
      const tone=run({tone:true,low});
      assert(tone.tone>.70,'tone retention '+tone.tone);
      const legacy=run({legacy:true,low});
      assert(legacy.node.mvdrState.t===0,'legacy path invokes candidate');
      assert(tone.node.N===(low?1024:2048),'FFT size changed');
      assert(tone.node.lastMeter.latency_ms===Math.round(1000*tone.node.N/fs),'reported latency changed');
      tone.node.onMessage({type:'parameters',params:{mvdr_candidate:false}});
      assert(tone.node.mvdrState.t===0,'candidate state not reset on toggle');
      result.push({fs,low,noise,retainedTone:tone.tone,bypassRms:bypass.error,latencyMs:tone.node.lastMeter.latency_ms});
    }
  }
  return result;
}

test('live MVDR candidate: bypass, silence, dial, tone, state and existing latency',()=>{
 const source=fs.readFileSync(path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0/worklets/live_worklet.js'),'utf8');
 console.log(JSON.stringify(runCandidateChecks(source)));
});
