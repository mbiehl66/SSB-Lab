// SSB Speech Lab v4aw.10 — maintained source module.
// Rebuild executable AudioWorklets with: python3 build_worklets.py
class SsbLiveProcessor extends AudioWorkletProcessor {
  constructor(){
    super();
    this.fs=sampleRate;
    this.kernel=Kernel.create(12);
    if(this.kernel){this.blockIn=this.kernel.array('in',Float32Array,128);this.blockOut=this.kernel.array('out',Float32Array,128);this.blockRef=this.kernel.array('reference',Float32Array,128);this.blend=this.kernel.array('blend',Float64Array,4);}
    initializeConventionalState(this);
    this.envelope=0.015;
    this.lastSample=0;this.blankRun=0;this.v3Blanker=this.fs===48000?new AdaptiveRingBlankerV3(this.fs,{lookaheadMs:12}):null;
    initializeConventionalInterference(this);
    this.dryWet=1;this.dryWetTarget=1;
    // Shared enhancement slider: separate from the existing bypass crossfade.
    this.cfWet=.95;this.cfWetTarget=.95;
    this.params={blank_threshold:11,blank_max_ms:2,notch:0.7,notch_width:8,notch_threshold:14,nr:.3,gain:1,
      enable_blanker:true,blanker_mode:'classic',enable_notch:true,enable_nr:true,fast_path:false,low_latency:false,enable_bandpass:true, band_low:250,band_high:2950,notch_manual:false,notch_frequency:1200, nr_method:'spectral',
      chain_order:['spectral','multi','mask'],chain_enabled:{spectral:true,mask:false,multi:false},
      chain_strength:{spectral:.3,mask:.3,multi:.3},mvdr_candidate:false,mvdr_level:3,adaptive_wide_noise:false,level_match:true,enable_gate:false, gate_threshold:-34,gate_depth:16,gate_hold:80,gate_release:140};
    initializeConventionalControls(this);
    // A short-time downward expander with hysteresis and hold. The envelope
    // follows input RMS and opens quickly; closing uses a smoothed gain.
    // Match 0.6 s EWMA RMS of processed to ORIGINAL noisy RMS.
    // Gain reacts slowly and is limited to avoid amplifying silence/feedback.
    this.gatePower=0;this.gateGain=1;this.gateOpened=true;
    this.gateHoldCount=0;this.gateAttenuationDb=0;
    this.port.onmessage=e=>this.onMessage(e.data);
  }
  onMessage(m){
    if(m.type==='mix'){
      if(Number.isFinite(m.wet))this.cfWetTarget=Math.max(0,Math.min(1,m.wet));
      return;
    }
    if(m.type==='resetBlanker'){if(this.v3Blanker)this.v3Blanker=new AdaptiveRingBlankerV3(48000,{lookaheadMs:12});return;}
    if(m.type==='vad_guidance'){
      this.vadGuide=!!m.enabled;
      this.vadAgree=this.vadGuide&&Number.isFinite(m.agreement)?Math.max(0,Math.min(1,m.agreement)):0;
      this.vadLastSample=this.samples;
      return;
    }
    if(m.type==='parameters'){
      const oldFast=!!this.params.fast_path;
      const oldLow=!!this.params.low_latency;
      const newFast=Object.prototype.hasOwnProperty.call(m.params||{},'fast_path')?!!m.params.fast_path:oldFast;
      const newLow=Object.prototype.hasOwnProperty.call(m.params||{},'low_latency')?!!m.params.low_latency:oldLow;
      const oldKey=JSON.stringify([this.params.chain_order,this.params.chain_enabled,this.params.mvdr_candidate,this.params.enable_nr]);
      const oldBlanker=this.params.blanker_mode,oldBlankEnabled=this.params.enable_blanker;
      const bandpassWas=this.params.enable_bandpass;
      Object.assign(this.params,m.params);
      // The bandpass does not run while it is off, so it starts from rest.
      if(!bandpassWas&&this.params.enable_bandpass)for(const f of [...this.hp,...this.lp])f.z1=f.z2=0;
      if(oldLow!==newLow){
        // Contest uses a 1024-sample STFT (21 ms) so conventional suppression
        // still runs while the total remains inside the 50 ms latency budget.
        initializeConventionalState(this,newLow?1024:2048);
        initializeConventionalControls(this);
      }else if(oldFast!==newFast){
        // Clear latent overlap-add content before either zero-delay/FFT mode is entered.
        // This runs on a control message, never in the 48-kHz tick loop.
        this.samples=0;this.ring.fill(0);this.dry.fill(0);this.post12.fill(0);
        this.outRing.fill(0);this.normRing.fill(0);
        initializeConventionalControls(this);
      }
      if((oldBlanker!==this.params.blanker_mode || oldBlankEnabled!==this.params.enable_blanker) && this.fs===48000)this.v3Blanker=new AdaptiveRingBlankerV3(this.fs,{lookaheadMs:12});
      const newKey=JSON.stringify([this.params.chain_order,this.params.chain_enabled,this.params.mvdr_candidate,this.params.enable_nr]);
      if(oldKey!==newKey){this.wideConfidence=0;
        this.mvdrState=new CfMvdrState(this.N,this.H,this.fs);this.mvdrMix=0;
        for(const st of Object.values(this.stageStates)){
          st.count=0;st.gain.fill(1);st.noise.fill(0);st.smooth.fill(0);
          st.p0.fill(0);st.p1.fill(0);st.covRe.fill(0);st.covIm.fill(0);
          for(const a of st.oldRe)a.fill(0);for(const a of st.oldIm)a.fill(0);
        }
      }
      this.notchWidth=this.params.notch_width;
      this.notchStrength=this.params.notch;
      this.dryWetTarget=m.bypass?0:1;
      configureConventionalInterference(this);
    } else if(m.type==='notches'){
      updateConventionalNotches(this,m);
    } else if(m.type==='bypass')this.dryWetTarget=m.enabled?0:1;
  }
  // The normal case: the shared receiver has already filtered this input.
  processKernel(input,out){
    const {cf_write,cf_read}=this.kernel.run,fast=this.params.fast_path?1:0,b=this.blend,arrays=this.kernelArrays.byteOffset;
    if(input)this.blockIn.set(input);else this.blockIn.fill(0);
    b[0]=this.cfWet;b[1]=this.cfWetTarget;b[2]=this.dryWet;b[3]=this.dryWetTarget;
    for(let at=0;at<128;){
      const count=Math.min(128-at,this.H-this.samples%this.H),position=cfPosition(this.samples),from=this.blockIn.byteOffset+4*at;
      cf_write(from,count,position,this.N,arrays);this.samples+=count;
      if(!fast&&this.samples%this.H===0)this.processFrame();
      cf_read(from,this.blockOut.byteOffset+4*at,this.blockRef.byteOffset+4*at,count,position,this.N,fast,arrays,b.byteOffset);at+=count;
    }
    this.cfWet=b[0];this.dryWet=b[2];
    out[0].set(this.blockOut);if(out[1])out[1].set(this.blockRef);
  }
  processFrame(){return conventionalProcessFrame.call(this);}
  process(inputs,outputs){
    const in0=inputs[0]||[],out0=outputs[0]||[];
    const input=in0[0], L=out0[0]?.length||128;
    if(!out0.length)return true;
    const a=1-Math.exp(-1/(this.fs*.085));
    // Blanking before IIR bandpass limits ringing from short impulses.
    const thr=Number(this.params.blank_threshold);
    const maxRun=Math.max(1,Math.round(this.params.blank_max_ms*this.fs/1000));
    const gateEnabled=!this.params.fast_path && this.params.enable_nr &&
      this.params.enable_gate &&
      this.params.gate_depth>0;
    const levelAlphaUp=1-Math.exp(-1/(this.fs*.006)),levelAlphaDown=1-Math.exp(-1/(this.fs*.035));
    const threshold=Math.pow(10,Number(this.params.gate_threshold)/20),closeThreshold=threshold*Math.pow(10,-3/20);
    const holdSamples=Math.round(this.params.gate_hold*this.fs/1000),floor=Math.pow(10,-Math.max(0,this.params.gate_depth)/20);
    const openAlpha=1-Math.exp(-1/(this.fs*.003)),closeAlpha=1-Math.exp(-1/(this.fs*Math.max(0.020,this.params.gate_release/1000)));
    if(!gateEnabled){this.gatePower=0;this.gateGain=1;this.gateOpened=true;this.gateHoldCount=0;this.gateAttenuationDb=0;}
    if(this.kernel&&L===128&&!gateEnabled&&!this.params.enable_blanker&&!this.params.enable_bandpass&&!(this.params.enable_notch&&this.notches.length))this.processKernel(input,out0);
    else for(let i=0;i<L;i++){
      const x=input?input[i]:0;
      const blanked=blankReceiverSample(x,this,this.params.enable_blanker,thr,maxRun,a,
        this.params.fast_path?'classic':this.params.blanker_mode);
      let xb=filterConventionalBandpass(this,blanked);
      // Solar comb and manual/automatic narrow notches operate BEFORE the
      // STFT noise estimator. Otherwise the strongly periodic interference
      // biases the learned broadband noise spectrum and its gains.
      // Preserve x in the dry delay buffer for accurate A/B comparisons.
      xb=applyConventionalNotches(this,xb);
      let n=this.samples;
      this.ring[n&this.mask]=xb;
      this.dry[n&(this.dry.length-1)]=x;
      this.post12[n&(this.post12.length-1)]=xb;
      this.samples++;
      if(!this.params.fast_path && this.samples%this.H===0)this.processFrame();
      const read=this.samples-this.N;
      let raw=0, proc=0, post12=0;
      if(this.params.fast_path){
        // Contest path: shared receiver bandpass/legacy blanker/notch output,
        // no STFT processing, read delay, gate, or neural buffering.
        raw=x;proc=xb;post12=xb;
      } else if(read>=0){
        const idx=read&this.outMask;
        proc=this.normRing[idx]>1e-8?this.outRing[idx]/this.normRing[idx]:0;
        this.outRing[idx]=0;this.normRing[idx]=0;
        raw=this.dry[read&(this.dry.length-1)];
        post12=this.post12[read&(this.post12.length-1)];
      }
      // Blend against the sample-aligned post-receiver reference, not raw RF/AF.
      // Keep the optional gate downstream and the reference channel untouched.
      this.cfWet+=.001*(this.cfWetTarget-this.cfWet);
      proc=post12*(1-this.cfWet)+proc*this.cfWet;
      // Time-domain short-interval gate / downward expander.
      // Speech-energy detector follows processed audio RMS (~6 ms rise,
      // ~35 ms fall). A 3 dB hysteresis reduces gate chatter.
      // No lookahead: it adds no extra gate buffering, at the cost of a
      // potential short onset loss if threshold is set too high.
      if(gateEnabled){
      const power=proc*proc;
      this.gatePower+=(power-this.gatePower)*(power>this.gatePower?levelAlphaUp:levelAlphaDown);
      const env=Math.sqrt(Math.max(this.gatePower,1.e-14));
      if(env>=threshold){this.gateOpened=true;this.gateHoldCount=0;}
      else if(this.gateOpened){
        if(env<closeThreshold){
          this.gateHoldCount++;
          if(this.gateHoldCount>holdSamples)this.gateOpened=false;
        } else this.gateHoldCount=0;
      }
      const target=this.gateOpened?1:floor;
      this.gateGain+=(target-this.gateGain)*(target>this.gateGain?openAlpha:closeAlpha);
      proc*=this.gateGain;
      }
      // Engine output only: shared post-enhancement worklet owns RMS,
      // output gain, limiter and final speaker meter for ALL engines.
      this.dryWet+=.001*(this.dryWetTarget-this.dryWet);
      const mixed=post12*(1-this.dryWet)+proc*this.dryWet;
      out0[0][i]=mixed;
      if(out0[1])out0[1][i]=post12;
    }
    if(gateEnabled)this.gateAttenuationDb=-20*Math.log10(Math.max(this.gateGain,1e-5));
    if((this.samples%(this.H*20))<L)this.port.postMessage({type:'meter',impulses:this.impulses,notches:this.notches.length,nr_attenuation_db:Math.round(this.nrAttenuationDb*10)/10,gate_attenuation_db:Math.round(this.gateAttenuationDb*10)/10,multi_attenuation_db:Math.round(this.multiAttenuationDb*10)/10,latency_ms:this.params.fast_path?0:Math.round(1000*this.N/this.fs),vad_guided_bins:this.vadGuidedBins,vad_agreement:this.vadAgree,vad_guidance_active:this.vadGuide && (this.samples-this.vadLastSample)<this.fs*.35});
    return true;
  }
}

registerManagedProcessor('ssb-live-dsp', SsbLiveProcessor, {idle:true});
