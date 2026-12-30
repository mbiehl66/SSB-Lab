// SSB Speech Lab v4aw.10 — maintained source module.
// Rebuild executable AudioWorklets with: python3 build_worklets.py
class DpdfInputPeakGuard {
  constructor(fs){
    this.fs=fs;this.gain=1;this.lastGain=1;this.limited=0;
    this.attack=1-Math.exp(-1/(fs*.0015));
    this.release=1-Math.exp(-1/(fs*.55));
  }
  step(x){
    const peak=Math.abs(x);
    const target=peak>.70?.70/Math.max(peak,1e-12):1;
    this.gain+=(target-this.gain)*(target<this.gain?this.attack:this.release);
    let y=x*this.gain;
    // Continuous, bounded soft knee for rare samples faster than the envelope.
    // The model sees <= 0.94, without a discontinuous hard clip.
    const a=Math.abs(y);
    if(a>.78){y=Math.sign(y)*(.78+.16*(1-Math.exp(-(a-.78)/.16)));this.limited++;}
    this.lastGain=this.gain;
    return y;
  }
}

// Order: Neural in kernel.c. The first 17 are changed there.
const NEURAL_FIELDS=['samples','packetIndex','lagFade','inputPeak','checked','misses','playedSamples','missingSamples','dropoutRuns','inDropout','packetAvailableMix',
  'softLP','softLP2','blendRawPower','blendNeuralPower','blendSmooth','mix','fs','packetSize','delay','lagSamples','previousLag','packetMixAlpha','blendEnergyAlpha','blendWetAlpha','bypass','adaptiveWet','wet'];
class NeuralSuppressionCore extends AudioWorkletProcessor {
  constructor(opts) {
    super();
    this.fs = sampleRate;
    this.front=new RxFrontEnd(this.fs);this.artifactMode='mild';this.softLP=0;this.softLP2=0;
    this.packetMs = opts.processorOptions?.packetMs || 20;
    this.packetSize = Math.round(sampleRate * this.packetMs / 1000);
    this.delay = Math.round(sampleRate * ((opts.processorOptions?.bufferMs || 120) / 1000));
    this.mask = 262143; // about 5.46s at 48k
    this.kernel = this.front.receiver ? Kernel.create(72) : null;
    const array = (name, Type, length) => this.kernel ? this.kernel.array(name, Type, length) : new Type(length);
    this.raw = array('raw', Float32Array, this.mask + 1);
    this.enhanced = array('enhanced', Float32Array, this.mask + 1);
    this.stamps = array('stamps', Float64Array, this.mask + 1).fill(-1);
    this.outgoing = array('outgoing', Float32Array, this.packetSize);
    if (this.kernel) {
      this.blockIn = array('in', Float64Array, 128); this.blockOut = array('out', Float32Array, 128); this.blockRef = array('reference', Float32Array, 128);
      this.received = array('received', Float32Array, this.packetSize); this.values = array('values', Float64Array, NEURAL_FIELDS.length + 10);
      this.fields = new KernelFields(this.values, 0, NEURAL_FIELDS, 17, ['inDropout']);
    }
    this.samples = 0; this.packetIndex = 0; this.activated = false;
    this.bypass = false; this.wet = 1;
    // Experimental energy-loss protection: causal, no lookahead and off by default.
    this.adaptiveWet=false;this.blendRawPower=0;this.blendNeuralPower=0;
    this.blendSmooth=.9;this.blendEnergyAlpha=1-Math.exp(-1/(this.fs*.18));
    this.blendWetAlpha=1-Math.exp(-1/(this.fs*.25));this.effectiveWet=1;
    this.engine = opts.processorOptions?.engine || 'dpdfnet';
    this.dpdfInputGuard=false;this.inputGuard=new DpdfInputPeakGuard(this.fs);
    this.rmsMode = 'speech'; // Alignment is mandatory for every model.

    // RNNoise has two 480-sample frames (~20 ms at 48 kHz) of known
    // algorithmic latency. Align the dry path deterministically from frame 1;
    // correlation with aggressively denoised audio is unreliable on HF SSB.
    this.fixedRNLag=this.engine==='rnnoise'?960:0;
    this.lagSamples=this.fixedRNLag;this.previousLag=this.fixedRNLag;
    this.lagFade=0;this.correlation=this.fixedRNLag?1:0;this.bestLag=0;
    this.alignNext=Math.round(this.fs*.9);this.alignmentScan=null;
    this.crossfade = 1; this.mix = 1; this.misses = 0; this.checked = 0; this.inputPeak = 0;
    this.packetAvailableMix=0;this.packetMixAlpha=1-Math.exp(-1/(this.fs*.022));
    this.latePackets=0;this.lateSamples=0;this.receivedPackets=0;
    this.missingSamples=0;this.playedSamples=0;this.dropoutRuns=0;this.inDropout=false;
    this.port.onmessage = e => {
      const m = e.data;
      if (m.type === 'activate') {this.activated = true; return;}
      if (m.type === 'resetBlanker') {this.front.v3Blanker=clearBlanker(this.front);return;}
      if (m.type === 'frontParameters'){this.front.configure(m.params);return;}
      if (m.type === 'frontNotches'){this.front.setNotches(m.notches,m.solarComb);return;}
      if (m.type === 'buffer') {
        const ms = Number(m.ms);
        if (Number.isFinite(ms) && ms >= 20 && ms <= 5000) this.delay = Math.round(this.fs * ms / 1000);
        return;
      }
      if (m.type === 'settings') {
        this.bypass = !!m.bypass;
        this.wet = Math.max(0, Math.min(1, +m.wet));
        this.adaptiveWet=this.engine==='rnnoise' && m.adaptiveWet===true;
        if(['off','mild','strong'].includes(m.artifactMode))this.artifactMode=m.artifactMode;
        if(typeof m.dpdfInputGuard==='boolean')this.dpdfInputGuard=m.dpdfInputGuard;
      }
      if(m.type==='transport-port'){
        this.transportPort=m.port;
        this.transportPort.onmessage=e=>{if(e.data?.type==='result')this.receiveNeuralResult(e.data);};
        this.transportPort.postMessage({type:'transport-ready'});
      }

    };
  }
  receiveNeuralResult(m){
        const a = new Float32Array(m.audio);
        if (a.length !== this.packetSize) return;
        const start = Number(m.start);
        // Delivery is too late when the AUDIO cursor has already passed it.
        // Count late packets separately from missing playback samples: this
        // distinguishes inference jitter from neural waveform artifacts.
        const playCursor=this.samples-this.delay;
        this.receivedPackets++;
        if(start<playCursor){this.latePackets++;this.lateSamples+=Math.min(a.length,Math.max(0,playCursor-start));}
        if(this.kernel){
          this.received.set(a);
          this.kernel.run.receive(this.received.byteOffset,a.length,start,this.samples,this.delay,this.mask,this.enhanced.byteOffset,this.stamps.byteOffset);
        }else for (let i=0;i<a.length;i++) {
          const absolute = start + i, k = absolute & this.mask;
          if(absolute >= this.samples - this.mask && absolute < this.samples + this.delay) {
            this.enhanced[k] = a[i]; this.stamps[k] = absolute;
          }
        }
  }
  // Incremental cross-correlation, spread over successive audio callbacks.
  // 1-sample lag precision WITHOUT a computational spike in the audio thread.
  // A full scan completes in roughly 100-200 ms without any audio buffering.
  alignmentTick() {
    if(this.fixedRNLag)return; // Fixed algorithmic offset; no unstable updates.
    if(!this.alignmentScan && this.samples>=this.alignNext) {
      this.alignNext=this.samples+Math.round(this.fs*.9);
      const last=this.samples-this.delay-this.packetSize*2;
      if(last>=12000)this.alignmentScan={last,phase:'coarse',lag:-Math.round(this.fs*.012),
        end:Math.round(this.fs*.085),best:-1,bestLag:this.lagSamples};
    }
    const state=this.alignmentScan;
    if(!state)return;
    const corr=(lag,step)=>{
      if(this.kernel)return this.kernel.run.correlate(state.last,lag,step,this.mask,this.raw.byteOffset,this.enhanced.byteOffset,this.stamps.byteOffset);
      let xy=0,xx=0,yy=0,n=0;
      for(let j=0;j<6000;j+=step){
        const t=state.last-j,k=t&this.mask;
        if(this.stamps[k]!==t)continue;
        const x=this.raw[(t-lag)&this.mask],y=this.enhanced[k];
        xy+=x*y;xx+=x*x;yy+=y*y;n++;
      }
      return n>6000/step*.8?xy/Math.sqrt(xx*yy+1e-18):0;
    };
    // Coarse examines every possible integer offset but only ~63 sample
    // pairs per lag. This distributes CPU load across ~60 callbacks.
    const budget=state.phase==='coarse'?80:12;
    for(let j=0;j<budget&&state.lag<=state.end;j++,state.lag++){
      const c=corr(state.lag,state.phase==='coarse'?96:16);
      if(c>state.best){state.best=c;state.bestLag=state.lag;}
    }
    if(state.lag>state.end){
      if(state.phase==='coarse'){
        state.phase='fine';state.lag=state.bestLag-48;
        state.end=state.bestLag+48;state.best=-1;
      }else{
        const candidate=state.bestLag;
        const best=state.best;
        const zero=corr(0,16);
        this.correlation=best;
        if(best>.16 && best>Math.max(0,zero)+.035 &&
          Math.abs(this.lagSamples-candidate)>4){
          this.previousLag=this.lagSamples;
          this.lagSamples=candidate;
          this.lagFade=Math.round(.020*this.fs);
        }
        this.alignmentScan=null;
      }
    }
  }
  sendPacket(audio) {
    if(this.transportPort)this.transportPort.postMessage({type:'chunk', start: this.samples - this.packetSize, audio:audio.buffer}, [audio.buffer]);
    this.packetIndex = 0;
  }
  processKernel(input, outputs, adaptiveTarget) {
    this.blockIn.set(this.front.receiver.run(input, outputs));
    if(input&&this.front.furnaceSpectrum?.pushBlock(input))this.port.postMessage({type:'furnaceSpectrum',db:this.front.furnaceSpectrum.db,hz:12000/1024});
    const v=this.values,at=NEURAL_FIELDS.length,g=this.inputGuard,mild=this.artifactMode==='mild';
    v[at]=g.gain;v[at+1]=g.limited;v[at+2]=g.attack;v[at+3]=g.release;
    v[at+4]=this.dpdfInputGuard&&this.engine==='dpdfnet'?1:0;v[at+5]=this.artifactMode==='off'?0:1;
    v[at+6]=1-Math.exp(-2*Math.PI*(mild?2750:2350)/this.fs);v[at+7]=mild?.35:.65;
    v[at+8]=this.adaptiveWet?adaptiveTarget:this.wet;v[at+9]=1-Math.exp(-1/(this.fs*.015));
    this.fields.push(this);
    for(let done=0;done<128;){
      done=this.kernel.run.neural(this.blockIn.byteOffset,done,128,v.byteOffset,this.mask,this.raw.byteOffset,this.enhanced.byteOffset,this.stamps.byteOffset,
        this.outgoing.byteOffset,this.blockOut.byteOffset,this.blockRef.byteOffset);
      if(v[1]===this.packetSize){this.samples=v[0];this.sendPacket(this.outgoing.slice());v[1]=0;}
    }
    this.fields.pull(this);this.effectiveWet=this.mix;
    g.gain=g.lastGain=v[at];g.limited=v[at+1];
    outputs[0][0].set(this.blockOut);if(outputs[0][1])outputs[0][1].set(this.blockRef);
  }
  process(inputs, outputs) {
    const input = inputs[0]?.[0];
    const out = outputs[0]?.[0];
    if (!out) return true;
    if (!this.activated) { out.fill(0); return true; }
    this.alignmentTick();
    // Decide from PREVIOUS audio block; protects against unbounded per-sample logs.
    // High signal-loss ratios may include missing speech OR correctly removed noise;
    // therefore this safeguard is optional, not the default operator setting.
    const attenuationDb=10*Math.log10((this.blendRawPower+1e-10)/(this.blendNeuralPower+1e-10));
    const lossFraction=Math.max(0,Math.min(1,(attenuationDb-6)/16));
    const manualBase=Math.max(.85,Math.min(.95,this.wet));
    const adaptiveTarget=this.blendRawPower>1e-8?
      Math.max(.85,Math.min(.95,manualBase+.05-.10*lossFraction)):manualBase;
    if(this.kernel&&out.length===128)this.processKernel(input,outputs,adaptiveTarget);
    else for (let i=0;i<out.length;i++) {
      const raw=input?input[i]:0;
      const x=this.front.tick(raw);
      if(outputs[1]?.[0])outputs[1][0][i]=this.front.bank.afterFurnace;
      if(outputs[2]?.[0])outputs[2][0][i]=this.front.bank.afterSolar;
      if(this.front.furnaceSpectrum?.push(raw))this.port.postMessage({type:'furnaceSpectrum',db:this.front.furnaceSpectrum.db,hz:12000/1024});
      const now = this.samples++;
      this.inputPeak = Math.max(Math.abs(x), this.inputPeak * .99985);
      this.raw[now & this.mask] = x;
      // Protect MODEL input only, never the dry/reference channel.
      const toModel=this.dpdfInputGuard &&
        this.engine==='dpdfnet' ? this.inputGuard.step(x):x;
      this.outgoing[this.packetIndex++] = toModel;
      if (this.packetIndex === this.packetSize) {
        this.sendPacket(this.outgoing);
        this.outgoing = new Float32Array(this.packetSize);
      }
      const index = now - this.delay;
      let original = 0, processed = 0, available = false;
      if (index >= 0) {
        const k = index & this.mask;
        original = this.raw[(index-this.lagSamples)&this.mask];
        if(this.lagFade>0){
          const old=this.raw[(index-this.previousLag)&this.mask];
          const fraction=this.lagFade/(this.fs*.020);
          original=original*(1-fraction)+old*fraction;
          this.lagFade--;
        }
        available = this.stamps[k] === index;
        processed = available ? this.enhanced[k] : original;
        if (index % this.packetSize === 0) {
          this.checked++;
          if (!available) this.misses++;
        }
      }
      // Neural model output is untouched by RMS here. The shared OUTPUT stage
      // handles matching, headphone gain and limiting *after* enhancement/mix.
      // If inference misses a deadline, fade smoothly to the aligned dry
      // reference, rather than abruptly substituting an unrelated waveform.
      // No silence is inserted; both signals remain available for A/B.
      if(index>=this.fs){
        this.playedSamples++;
        if(!available){this.missingSamples++;if(!this.inDropout)this.dropoutRuns++;}
        this.inDropout=!available;
      }
      this.packetAvailableMix+=((available?1:0)-this.packetAvailableMix)*this.packetMixAlpha;
      let neural=original*(1-this.packetAvailableMix)+processed*this.packetAvailableMix;
      // Optional high-frequency softening for any neural engine, before aligned dry/wet mixing.
      // This stage has no additional lookahead.
      if(this.artifactMode!=='off'){
        const fc=this.artifactMode==='mild'?2750:2350;
        const alpha=1-Math.exp(-2*Math.PI*fc/this.fs);
        this.softLP+=(neural-this.softLP)*alpha;
        this.softLP2+=(this.softLP-this.softLP2)*alpha;
        const amount=this.artifactMode==='mild'?.35:.65;
        neural=neural*(1-amount)+this.softLP2*amount;
      }else{this.softLP=neural;this.softLP2=neural;}
      this.blendRawPower+=this.blendEnergyAlpha*(original*original-this.blendRawPower);
      this.blendNeuralPower+=this.blendEnergyAlpha*(neural*neural-this.blendNeuralPower);
      const aim=this.adaptiveWet?adaptiveTarget:this.wet;
      this.blendSmooth+=(aim-this.blendSmooth)*this.blendWetAlpha;
      const desired=this.bypass?0:(this.adaptiveWet?this.blendSmooth:this.wet);
      this.mix += (desired-this.mix)*(1-Math.exp(-1/(this.fs*.015)));
      this.effectiveWet=this.mix;
      const mixed=original*(1-this.mix) + neural*this.mix;
      out[i]=mixed;
      if(outputs[0][1])outputs[0][1][i]=original;
    }
    if (this.samples % 24000 < out.length) {
      this.port.postMessage({type:'monitor', missing:this.misses, checked:this.checked,
        rms_demod_db:this.front.rms(0),rms_stage12_db:this.front.rms(1),alignment_ms:Math.round(1000*this.lagSamples/this.fs*10)/10,adaptive_wet:this.adaptiveWet,effective_wet_pct:Math.round(this.effectiveWet*1000)/10,alignment_corr:this.fixedRNLag?null:Math.round(this.correlation*100)/100,alignment_source:this.fixedRNLag?'fixed RNNoise model delay':'adaptive correlation',sharedImpulses:this.front.impulses,sharedNotches:this.front.notches.length,delayMs:Math.round(this.delay/this.fs*1000), inputPeakDb: +(20*Math.log10(Math.max(this.inputPeak,1e-7))).toFixed(1),inputGuardDb: +(20*Math.log10(Math.max(this.inputGuard.lastGain,1e-7))).toFixed(1),inputGuardSoftSamples:this.inputGuard.limited,
        latePackets:this.latePackets,receivedPackets:this.receivedPackets,
        dropoutRuns:this.dropoutRuns,missingSamples:this.missingSamples,
        playedSamples:this.playedSamples,
        missingSamplePct:this.playedSamples?100*this.missingSamples/this.playedSamples:0});
    }
    return true;
  }
}
