const fs=require('fs'),vm=require('vm');let Processor;
globalThis.sampleRate=48000;globalThis.AudioWorkletProcessor=class{constructor(){this.port={postMessage:()=>{}};}};globalThis.registerProcessor=(name,cls)=>{Processor=cls;};const src=fs.readFileSync(__dirname+'/baseline_worklet.js','utf8');
const levels=[.95,.93214,.91429,.9,.9,.9,.85,.725,.6,.50714,.43571,.36429,.30714,.25357,.2];
const strength=l=>{const p=(l-1)*14/9,i=Math.floor(p),f=p-i;return 1-(levels[i]*(1-f)+levels[Math.min(14,i+1)]*f)+.2*(l-1)/9;};
const inp=fs.readFileSync(process.argv[2]);const x=new Float32Array(inp.buffer,inp.byteOffset,inp.length/4);const n=x.length;
const l=Number(process.argv[4]);
for(const variant of process.argv.slice(5)){
 let source=src; globalThis.trace=[];
 const warm=['warm','dd','harmonic','dd_harmonic'].includes(variant);
 const harmonic=['harmonic','dd_harmonic'].includes(variant);
 const dd=['dd','dd_harmonic'].includes(variant);
 function patch(old, replacement){if(!source.includes(old))throw Error('patch missing: '+old);source=source.replace(old,replacement);}
 if(warm) {
 const old='let speed=ratio<1?.035:ratio<1.6?.014:ratio<2.5?.003:(wideRise?.035:.0003);';
 patch(old,old+'\n              if(state.count<40) speed=.12;');
 }
 if(dd) {
 patch('state.power[k]=state.smooth[k];','state.power[k]=p;');
 patch('const target=Math.max(.10,Math.pow(speech,maskPower));',`const posterior=Math.max(0,energy/Math.max(noisePower,1e-12));
            // Decision-directed prior SNR: previous enhanced power + current innovation.
            const prior=.85*state.p0[k]+.15*Math.max(0,posterior-1);
            let target=Math.max(.10,Math.pow(prior/(1+prior),.65));
            state.p0[k]=target*target*posterior;`);
 } else if(harmonic) {
 patch('const target=Math.max(.10,Math.pow(speech,maskPower));','let target=Math.max(.10,Math.pow(speech,maskPower));');
 }
 if(harmonic){
 patch('const maskPower=.5+strength;',`const maskPower=.5+strength;
          // Pitch evidence from a causal, decimated 42.7 ms mixture frame.
          // No extra buffering, clean reference, or future samples.
          if(!state.pitchCorr)state.pitchCorr=new Float64Array(101);
          const pitchCorr=state.pitchCorr, ds=6, M=Math.floor(N/ds);
          let bestLag=0,bestScore=0;
          for(let lag=20;lag<=100;lag++){
            let xy=0,xx=0,yy=0;
            for(let i=lag;i<M;i++){
              const x=this.ring[(start+i*ds)&this.mask],y=this.ring[(start+(i-lag)*ds)&this.mask];
              xy+=x*y;xx+=x*x;yy+=y*y;
            }
            const c=xy/Math.sqrt(Math.max(1e-18,xx*yy));
            pitchCorr[lag]=.55*pitchCorr[lag]+.45*c;
          }
          for(let lag=21;lag<100;lag++){
            const c=pitchCorr[lag];
            if(c>=pitchCorr[lag-1]&&c>=pitchCorr[lag+1]){
              const score=c-.0005*(lag-20);
              if(score>bestScore){bestScore=score;bestLag=lag;}
            }
          }
          const confidence=Math.max(0,Math.min(1,(bestScore-.10)/.25));
          const f0=bestLag?this.fs/ds/bestLag:0;`);
 patch('const gain=state.gain[k]+gainAlpha*(target-state.gain[k]);',`// Preserve resolved harmonic peaks and suppress inter-harmonic noise only when pitch is credible.
            if(confidence>0&&f0>0&&k*this.fs/N>=250&&k*this.fs/N<=2950){
              const f=k*this.fs/N,h=f/f0,dist=Math.abs(h-Math.round(h))*f0;
              const peak=Math.exp(-.5*Math.pow(dist/(1.15*this.fs/N),2));
              target=target+confidence*(.65*peak*(1-target)-.35*(1-peak)*target);
            }
            const gain=state.gain[k]+gainAlpha*(target-state.gain[k]);`);
 }
 if(harmonic){patch('const f0=bestLag?this.fs/ds/bestLag:0;',`const f0=bestLag?this.fs/ds/bestLag:0;
 let ps=0,ns=0,rr=[];for(let k=Math.ceil(250*N/this.fs);k<=Math.floor(2950*N/this.fs);k++) {ps+=state.power[k];ns+=state.noise[k];rr.push(state.power[k]/Math.max(1e-12,state.noise[k]));}rr.sort((a,b)=>a-b);
 globalThis.trace.push([this.samples,ps/Math.max(ns,1e-12),rr[Math.floor(.9*(rr.length-1))],confidence]);`);}
 vm.runInThisContext(source);
 const node=new Processor();node.onMessage({type:'parameters',params:{enable_blanker:false,enable_bandpass:false,enable_notch:false,enable_nr:true,enable_gate:false,low_latency:false,adaptive_wide_noise:false,chain_order:['spectral'],chain_enabled:{spectral:true,mask:false,multi:false},chain_strength:{spectral:strength(l),mask:0,multi:0}}});
 const out=new Float32Array(n+4096);const t=performance.now();for(let i=0;i<out.length;i+=128){const a=new Float32Array(128);a.set(x.subarray(i,Math.min(i+128,n)));const b=new Float32Array(128),r=new Float32Array(128);node.process([[a]],[[b,r]]);out.set(b.subarray(0,Math.min(128,out.length-i)),i);}
 const result=out.subarray(2047,2047+n);fs.writeFileSync(process.argv[3]+variant+'.f32',Buffer.from(result.buffer,result.byteOffset,result.byteLength));fs.writeFileSync(process.argv[3]+variant+".json",JSON.stringify(globalThis.trace));console.log(JSON.stringify({variant,level:l,strength:strength(l),seconds:(performance.now()-t)/1000}));
}

process.exit(0);
