// SSB Speech Lab v4aw.10 — maintained source module.
// Rebuild executable AudioWorklets with: python3 build_worklets.py
class RealFFT {
  // Twiddle factors from the original recurrence, kept per size and direction.
  static twiddles(n,inverse){
    const key=inverse?-n:n;let t=(this.tables||=new Map()).get(key);if(t)return t;
    t={re:new Float64Array(n),im:new Float64Array(n)};
    for(let size=2;size<=n;size<<=1){
      const h=size>>>1,theta=(inverse?2:-2)*Math.PI/size,wr=Math.cos(theta),wi=Math.sin(theta);
      let cr=1,ci=0;
      for(let j=0;j<h;j++){t.re[h+j]=cr;t.im[h+j]=ci;const q=cr*wr-ci*wi;ci=cr*wi+ci*wr;cr=q;}
    }
    this.tables.set(key,t);return t;
  }
  static transform(re, im, inverse=false) {
    const n=re.length;
    for(let i=1,j=0;i<n;i++){
      let b=n>>>1;
      for(;j&b;b>>>=1)j^=b;
      j^=b;
      if(i<j){let t=re[i];re[i]=re[j];re[j]=t;t=im[i];im[i]=im[j];im[j]=t;}
    }
    const {re:tr,im:ti}=this.twiddles(n,inverse);
    for(let size=2;size<=n;size<<=1){
      const h=size>>>1;
      for(let k=0;k<n;k+=size){
        for(let j=0;j<h;j++){
          const a=k+j,b=a+h,cr=tr[h+j],ci=ti[h+j];
          const vr=re[b]*cr-im[b]*ci, vi=re[b]*ci+im[b]*cr;
          re[b]=re[a]-vr;im[b]=im[a]-vi;
          re[a]+=vr;im[a]+=vi;
        }
      }
    }
    if(inverse){for(let i=0;i<n;i++){re[i]/=n;im[i]/=n;}}
  }
}



// Three-frame regularized MVDR candidate, derived from IC-7300 nr_mvdr.c
// (1dd31eb72892764f821b64dc713292de034c24fb). Same causal Hann STFT as
// the live receiver; time constants and frequency limits are in physical units.
// The half-window lag preserves the Hann noise correlation (+/-1/6).
// Outer blend is separate from the fixed 50% internal MVDR blend.
// Measured manual-dial calibration: spectral at 1–5, gradually introduce
// MVDR at 6–10. No SNR estimation or algorithm switch on dial movement.
const CF_MVDR_MIX=[0,0,0,0,0,.10,.35,.60,.80,1];
function cfMvdrMixForLevel(level){
  const p=Math.max(1,Math.min(10,Number(level)||3))-1;
  const lo=Math.floor(p),hi=Math.min(9,lo+1),f=p-lo;
  return CF_MVDR_MIX[lo]*(1-f)+CF_MVDR_MIX[hi]*f;
}
const CF_MVDR_EXPONENTS=[.280,.494,.694,.873,1.037,1.195,1.350,1.500,1.639,1.772,1.903,2.030,2.149,2.258,2.360];
function cfMvdrExponent(level){
  if(level===0)return 0;
  const pos=(Math.max(1,Math.min(10,Number(level)||3))-1)*14/9;
  const lo=Math.floor(pos),hi=Math.min(14,lo+1),f=pos-lo;
  return CF_MVDR_EXPONENTS[lo]*(1-f)+CF_MVDR_EXPONENTS[hi]*f;
}
class CfMvdrState {
  constructor(N,H,fs){
    this.N=N;this.bins=N/2+1;this.fs=fs;
    const dt=H/fs,vec=()=>new Float64Array(this.bins);
    this.alpha=Math.exp(-dt/.024);
    this.psAlpha=Math.pow(.85,dt/.008);
    this.gainAlpha=Math.pow(.4,dt/.008);
    this.blockLength=Math.max(1,Math.round(1/dt));
    this.lo=Math.ceil(312.5*N/fs);
    this.hi=Math.min(N/2-1,Math.floor(3093.75*N/fs));
    this.hr=Array.from({length:4},vec);this.hiHist=Array.from({length:4},vec);
    this.c0=vec();this.c1r=vec();this.c1i=vec();this.c2r=vec();this.c2i=vec();
    this.power=vec();this.gain=vec();this.initial=vec();this.block=vec();
    this.floor=vec();this.blocks=Array.from({length:6},vec);
    this.t=0;this.inBlock=0;this.blockPos=0;this.blockUsed=0;
  }
  process(re,im,level){
    const n=this.bins,t=this.t,slot=t%4,slot2=(t+2)%4;
    const scale=2/this.N,a=this.alpha,one=1-a,pa=this.psAlpha,ga=this.gainAlpha;
    const exp=cfMvdrExponent(level);
    if(this.inBlock===this.blockLength){
      const dest=this.blocks[this.blockPos];
      for(let k=0;k<n;k++)dest[k]=this.block[k]/this.blockLength;
      this.block.fill(0);this.inBlock=0;this.blockPos=(this.blockPos+1)%6;
      this.blockUsed=Math.min(6,this.blockUsed+1);
    }
    for(let k=0;k<n;k++){
      const yr=re[k]*scale,yi=im[k]*scale,p=yr*yr+yi*yi;
      if(!t)this.initial[k]=p;
      this.block[k]+=p;
      this.power[k]=pa*this.power[k]+(1-pa)*p;
      let d=this.blockUsed?this.blocks[0][k]:this.initial[k];
      for(let j=1;j<this.blockUsed;j++)d=Math.min(d,this.blocks[j][k]);
      this.floor[k]=Math.max(d,1e-12);
    }
    let att=0,count=0;
    for(let k=0;k<n;k++){
      const yr=re[k]*scale,yi=im[k]*scale;
      const r1=t>=2?this.hr[slot2][k]:0,i1=t>=2?this.hiHist[slot2][k]:0;
      const r2=t>=4?this.hr[slot][k]:0,i2=t>=4?this.hiHist[slot][k]:0;
      this.hr[slot][k]=yr;this.hiHist[slot][k]=yi;
      this.c0[k]=a*this.c0[k]+one*(yr*yr+yi*yi);
      const c1r=this.c1r[k]=a*this.c1r[k]+one*(r1*yr+i1*yi);
      const c1i=this.c1i[k]=a*this.c1i[k]+one*(i1*yr-r1*yi);
      const c2r=this.c2r[k]=a*this.c2r[k]+one*(r2*yr+i2*yi);
      const c2i=this.c2i[k]=a*this.c2i[k]+one*(i2*yr-r2*yi);
      const lo=Math.max(0,k-1),hi=Math.min(n-1,k+1);
      const d=(this.floor[lo]+this.floor[k]+this.floor[hi])/3;
      const p=(this.power[lo]+this.power[k]+this.power[hi])/3;
      const ev=1/(1+Math.exp(-(10*Math.log10(Math.max(p/d,1e-15))-4)/2));
      const target=level===0?1:Math.max(.1,Math.pow(ev,exp));
      const g=this.gain[k]=ga*this.gain[k]+(1-ga)*target;
      if(level===0)continue;
      let rr=yr*g,ii=yi*g;
      if(t>=4&&k>=this.lo&&k<=this.hi){
        const sign=k&1?-1:1,rho=sign/6;
        const sp=Math.max(this.c0[k]-d,1e-12),conf=Math.max(0,Math.min(1,sp/(d+1e-12)));
        let ar=(c1r-d*rho)/sp,ai=c1i/sp,br=c2r/sp,bi=c2i/sp;
        const capA=conf*Math.min(1,1.1/Math.max(Math.hypot(ar,ai),1e-12));
        const capB=conf*Math.min(1,1.1/Math.max(Math.hypot(br,bi),1e-12));
        ar*=capA;ai*=capA;br*=capB;bi*=capB;
        const diag0=.752385776753,diag1=.764030812765,off=-.094324791699*sign,cross=.011645036012;
        const u0r=diag0+off*ar+cross*br,u0i=off*ai+cross*bi;
        const u1r=off+diag1*ar+off*br,u1i=diag1*ai+off*bi;
        const u2r=cross+off*ar+diag0*br,u2i=off*ai+diag0*bi;
        const den=Math.max(u0r+ar*u1r+ai*u1i+br*u2r+bi*u2i,1e-12);
        const z=g/den;
        const w0r=Math.max(0,Math.min(1.5,u0r*z)),w0i=Math.max(-.15,Math.min(.15,u0i*z));
        let w1r=u1r*z,w1i=u1i*z,w2r=u2r*z,w2i=u2i*z;
        const cap=Math.min(1,.5/Math.max(Math.hypot(w1r,w1i)+Math.hypot(w2r,w2i),1e-12));
        w1r*=cap;w1i*=cap;w2r*=cap;w2i*=cap;
        rr=.5*(rr+w0r*yr+w0i*yi+w1r*r1+w1i*i1+w2r*r2+w2i*i2);
        ii=.5*(ii+w0r*yi-w0i*yr+w1r*i1-w1i*r1+w2r*i2-w2i*r2);
      }
      re[k]=rr/scale;im[k]=ii/scale;
      if(k>=this.lo&&k<=this.hi){
        att+=Math.min(10,Math.hypot(rr,ii)/Math.max(Math.hypot(yr,yi),1e-12));count++;
      }
    }
    this.t++;this.inBlock++;
    return count?-20*Math.log10(Math.max(1e-5,att/count)):0;
  }
}

// Arrays shared with the kernel, or ordinary ones without it.
function cfArray(ctx,name,Type,length){return ctx.kernel?ctx.kernel.array(name,Type,length):new Type(length);}
// Sample numbers for the kernel stay below 2^31, also after 12 hours.
const cfPosition=n=>n<2**30?n:2**29+n%2**29;
// Array addresses, in the order of kernel.c.
function bindCfKernel(ctx){
    const table=(name,inverse)=>{const t=RealFFT.twiddles(ctx.N,inverse);return ['re','im'].map(p=>{const a=cfArray(ctx,name+p,Float64Array,ctx.N);a.set(t[p]);return a;});};
    const s=ctx.stageStates.spectral;
    ctx.kernelArrays=cfArray(ctx,'arrays',Int32Array,16);
    ctx.kernelArrays.set([ctx.ring,ctx.win,ctx.re,ctx.im,...table('forward',false),...table('inverse',true),ctx.outRing,ctx.normRing,
      s.noise,s.smooth,s.power,s.gain,ctx.dry,ctx.post12].map(a=>a.byteOffset));
    ctx.kernelGuided=cfArray(ctx,'guided',Int32Array,1);
}
// The normal case: only the spectral stage, without the trial options.
function cfFrameInKernel(ctx){
    const p=ctx.params,order=p.chain_order||['spectral'],enabled=p.chain_enabled||{spectral:true},strengths=p.chain_strength||{spectral:.3};
    const strength=stage=>p.enable_nr&&enabled[stage]&&order.includes(stage)?Math.max(0,Math.min(1,Number(strengths[stage]||0))):0;
    if(strength('mask')||strength('multi')||p.mvdr_candidate||p.adaptive_wide_noise)return false;
    const state=ctx.stageStates.spectral,amount=strength('spectral');
    const guided=ctx.vadGuide&&ctx.samples-ctx.vadLastSample<ctx.fs*.35&&ctx.vadAgree>=.80;
    ctx.kernelGuided[0]=0;
    ctx.nrAttenuationDb=ctx.kernel.run.cf_frame(cfPosition(ctx.samples)-ctx.N,ctx.N,ctx.kernelArrays.byteOffset,state.count===0?1:0,guided?1:0,
      ctx.fs,ctx.H/ctx.fs,amount,ctx.kernelGuided.byteOffset);
    if(amount)state.count++;
    ctx.vadGuidedBins=ctx.kernelGuided[0];ctx.multiAttenuationDb=0;ctx.frames++;
    return true;
}
function initializeConventionalState(ctx, frameSize=2048){
    ctx.N=frameSize;ctx.H=frameSize>>2;ctx.mask=ctx.N-1;
    ctx.ring=cfArray(ctx,'ring',Float64Array,ctx.N);
    ctx.dry=cfArray(ctx,'dry',Float32Array,ctx.N*2);
    ctx.post12=cfArray(ctx,'post12',Float32Array,ctx.N*2);
    ctx.outRing=cfArray(ctx,'outRing',Float64Array,ctx.N*4);
    ctx.normRing=cfArray(ctx,'normRing',Float64Array,ctx.N*4);
    ctx.outMask=ctx.outRing.length-1;
    ctx.win=cfArray(ctx,'win',Float64Array,ctx.N);
    for(let i=0;i<ctx.N;i++)ctx.win[i]=0.5-0.5*Math.cos(2*Math.PI*i/ctx.N);
    ctx.re=cfArray(ctx,'re',Float64Array,ctx.N);ctx.im=cfArray(ctx,'im',Float64Array,ctx.N);
    ctx.noise=new Float64Array(ctx.N/2+1);
    ctx.smoothP=new Float64Array(ctx.N/2+1);
    ctx.gains=new Float64Array(ctx.N/2+1).fill(1);
    ctx.samples=0;
}
function initializeConventionalControls(ctx){
    ctx.vadGuide=false;ctx.vadAgree=0;ctx.vadLastSample=-1e9;
    ctx.vadGuidedBins=0;
    ctx.frames=0;ctx.impulses=0;ctx.nrAttenuationDb=0;ctx.multiAttenuationDb=0;ctx.wideFrames=0;ctx.wideConfidence=0;
    ctx.mvdrState=new CfMvdrState(ctx.N,ctx.H,ctx.fs);
    ctx.mvdrRe=new Float64Array(ctx.N/2+1);ctx.mvdrIm=new Float64Array(ctx.N/2+1);
    ctx.mvdrMix=0;
    ctx.stageStates={};
    for(const name of ['spectral','mask','multi'])ctx.stageStates[name]={
      noise:new Float64Array(ctx.N/2+1),smooth:new Float64Array(ctx.N/2+1),
      power:new Float64Array(ctx.N/2+1),
      gain:new Float64Array(ctx.N/2+1).fill(1),
      covRe:new Float64Array(ctx.N/2+1),covIm:new Float64Array(ctx.N/2+1),
      p0:new Float64Array(ctx.N/2+1),p1:new Float64Array(ctx.N/2+1),
      oldRe:Array.from({length:4},()=>new Float64Array(ctx.N/2+1)),
      oldIm:Array.from({length:4},()=>new Float64Array(ctx.N/2+1)), count:0};
    if(ctx.kernel){
      for(const name of ['noise','smooth','power','gain'])ctx.stageStates.spectral[name]=cfArray(ctx,'spectral-'+name,Float64Array,ctx.N/2+1);
      ctx.stageStates.spectral.gain.fill(1);bindCfKernel(ctx);
    }
}
function conventionalProcessFrame(){
    if(this.kernel&&cfFrameInKernel(this))return;
    this.vadGuidedBins=0; // Number of protected bins in the most recent frame.
    const N=this.N,re=this.re,im=this.im,start=this.samples-N;
    for(let i=0;i<N;i++){re[i]=this.ring[(start+i)&this.mask]*this.win[i];im[i]=0;}
    RealFFT.transform(re,im);
    const order=this.params.chain_order||['mask','spectral','multi'];
    const enabled=this.params.chain_enabled||{spectral:true,mask:false,multi:false};
    const strengths=this.params.chain_strength||{spectral:.3,mask:.3,multi:.3};
    let spectralDb=0,multiDb=0;
    if(this.params.enable_nr){
      for(const stage of order){
        if(!['spectral','mask','multi'].includes(stage)||!enabled[stage])continue;
        const strength=Math.max(0,Math.min(1,Number(strengths[stage]||0)));
        if(!strength)continue;
        const state=this.stageStates[stage];
        // Both estimators see the identical unmodified spectrum. Keep both
        // warm at every candidate dial level; the only extra work is the
        // MVDR kernel, not another FFT or another overlap-add buffer.
        const hybrid=stage==='spectral'&&!!this.params.mvdr_candidate;
        let mix=0;
        if(hybrid){
          const level=Math.max(1,Math.min(10,Number(this.params.mvdr_level)||3));
          const target=cfMvdrMixForLevel(level);
          this.mvdrMix+=(target-this.mvdrMix)*(1-Math.exp(-this.H/(this.fs*.050)));
          if(Math.abs(target-this.mvdrMix)<1e-6)this.mvdrMix=target;
          mix=this.mvdrMix;
          const mr=this.mvdrRe,mi=this.mvdrIm;
          for(let k=0;k<=N/2;k++){mr[k]=re[k];mi[k]=im[k];}
          this.mvdrState.process(mr,mi,level);
        }
        // An optional detector for a diffuse rise across the *whole* speech
        // band. Narrow tones and most voiced speech cannot trigger it alone.
        // Faster upward adaptation is deliberately bounded and disabled by
        // default: without a clean reference no detector can perfectly
        // distinguish wideband interference from unvoiced consonants.
        let wideRise=false;
        if(this.params.adaptive_wide_noise && state.count>12){
          let many=0,total=0,ps=0,logp=0;
          const lo=Math.max(1,Math.ceil(250*N/this.fs));
          const hi=Math.min(N/2,Math.floor(2900*N/this.fs));
          for(let j=lo;j<=hi;j++){
            const pwr=re[j]*re[j]+im[j]*im[j]+1e-13;
            if(pwr>2.2*Math.max(1e-12,state.noise[j]))many++;
            total++;ps+=pwr;logp+=Math.log(pwr);
          }
          const flat=total>0?Math.exp(logp/total)/(ps/Math.max(1,total)):0;
          const candidate=total>0 && many/total>.73 && flat>.31;
          this.wideConfidence=Math.max(0,Math.min(8,this.wideConfidence+(candidate?1:-2)));
          wideRise=this.wideConfidence>=3;
          if(wideRise)this.wideFrames++;
        }
        let attSum=0,attCount=0;
        const pastSlot=state.count%4;
        let neighborhood=null;
        if(stage==='mask'){
          neighborhood=new Float64Array(N/2+1);
          for(let k=0;k<=N/2;k++){
            const from=Math.max(0,k-2),to=Math.min(N/2,k+2);
            let sum=0;
            for(let j=from;j<=to;j++)sum+=re[j]*re[j]+im[j]*im[j];
            neighborhood[k]=sum/(to-from+1);
          }
        }
        if(stage==='spectral'){
          // Calibrated soft spectral mask. Estimate all bins before changing
          // any coefficients so the local frequency average uses one frame.
          for(let k=0;k<=N/2;k++){
            const p=re[k]*re[k]+im[k]*im[k]+1e-13;
            if(state.count===0){state.noise[k]=p;state.smooth[k]=p;}
            else {
              const ps=state.smooth[k]=.85*state.smooth[k]+.15*p;
              const oldn=state.noise[k],ratio=ps/Math.max(oldn,1e-12);
              let speed=ratio<1?.035:ratio<1.6?.014:ratio<2.5?.003:(wideRise?.035:.0003);
              const guidanceFresh=this.vadGuide &&
                   (this.samples-this.vadLastSample)<this.fs*.35;
              if(guidanceFresh && this.vadAgree>=.80 && ratio>1.30){
                speed*=.35;this.vadGuidedBins++;
              }
              state.noise[k]=Math.max(1e-12,oldn+speed*(ps-oldn));
            }
            state.power[k]=state.smooth[k];
          }
          let attSum=0,attCount=0;
          const radius=1;
          const frameSeconds=this.H/this.fs;
          const gainAlpha=1-Math.pow(.4,frameSeconds/.008);
          const maskPower=.5+strength;
          for(let k=0;k<=N/2;k++){
            const from=Math.max(0,k-radius),to=Math.min(N/2,k+radius);
            let energy=0,noisePower=0;
            for(let j=from;j<=to;j++){energy+=state.power[j];noisePower+=state.noise[j];}
            const bins=to-from+1;
            const snrDb=10*Math.log10(Math.max(energy/bins,1e-12)/Math.max(noisePower/bins,1e-12));
            const speech=1/(1+Math.exp(-Math.max(-30,Math.min(30,(snrDb-4)/2))));
            const target=Math.max(.10,Math.pow(speech,maskPower));
            const gain=state.gain[k]+gainAlpha*(target-state.gain[k]);
            state.gain[k]=gain;
            const yr=re[k],yi=im[k];
            if(hybrid&&mix>0){
              re[k]=(1-mix)*yr*gain+mix*this.mvdrRe[k];
              im[k]=(1-mix)*yi*gain+mix*this.mvdrIm[k];
            }else{re[k]*=gain;im[k]*=gain;}
            if(k*this.fs/N>=300&&k*this.fs/N<=3000){
              attSum+=hybrid&&mix>0?Math.min(10,Math.hypot(re[k],im[k])/Math.max(Math.hypot(yr,yi),1e-12)):gain;
              attCount++;
            }
          }
          state.count++;
          if(attCount)spectralDb=-20*Math.log10(Math.max(1e-5,attSum/attCount));
          continue;
        }
        for(let k=0;k<=N/2;k++){
          const yr=re[k],yi=im[k],p=yr*yr+yi*yi+1e-13;
          if(state.count===0){state.noise[k]=p;state.smooth[k]=p;state.p0[k]=p;state.p1[k]=p;}
          else {
            const ps=state.smooth[k]=.85*state.smooth[k]+.15*p;
            const oldn=state.noise[k],ratio=ps/Math.max(oldn,1e-12);
            let speed=ratio<1?.035:ratio<1.6?.014:ratio<2.5?.003:(wideRise?.035:.0003);
            // Only dual-VAD AGREEMENT may slow upward noise learning, and
            // only in frequency bins already exhibiting local excess energy.
            // Never freeze the PSD or accelerate adaptation on VAD silence.
            const guidanceFresh=this.vadGuide &&
                 (this.samples-this.vadLastSample)<this.fs*.35;
            if(guidanceFresh && this.vadAgree>=.80 && ratio>1.30){
              speed*=.35;this.vadGuidedBins++;
            }
            state.noise[k]=Math.max(1e-12,oldn+speed*(ps-oldn));
          }
          const noise=state.noise[k];
          let rr=yr,ii=yi;
          if(stage==='mask'){
            // Observed-signal soft speech-presence proxy. Not an oracle mask.
            // A short 5-bin neighbourhood detects localized spectral excess.
            const local=neighborhood[k];
            const db=10*Math.log10(Math.max(local,1e-12)/Math.max(noise,1e-12));
            const presence=1/(1+Math.exp(-Math.max(-30,Math.min(30,(db-2)/2.2))));
            const floor=Math.pow(10,-25*strength/20);
            let g=1-strength*(1-Math.max(floor,presence));
            g=state.gain[k]=.55*state.gain[k]+.45*g;
            rr=yr*g;ii=yi*g;
          }else {
            const oldr=state.oldRe[pastSlot][k],oldi=state.oldIm[pastSlot][k];
            const a=.025;
            if(state.count>0){
              state.p0[k]=(1-a)*state.p0[k]+a*p;
              state.p1[k]=(1-a)*state.p1[k]+a*(oldr*oldr+oldi*oldi+1e-13);
              if(state.count>=4){
                const cr=yr*oldr+yi*oldi,ci=yi*oldr-yr*oldi;
                state.covRe[k]=(1-a)*state.covRe[k]+a*cr;
                state.covIm[k]=(1-a)*state.covIm[k]+a*ci;
              }
            }
            state.oldRe[pastSlot][k]=yr;
            state.oldIm[pastSlot][k]=yi;
            if(state.count>=4){
              const P0=state.p0[k],P1=state.p1[k],cR=state.covRe[k],cI=state.covIm[k];
              const cc=cR*cR+cI*cI;
              const den=Math.max(0,P0*P1-cc)+.08*Math.max(P0*P1,1e-20);
              const a0=Math.max(0,Math.min(1,((P0-noise)*P1-cc)/den));
              let br=noise*cR/den,bi=noise*cI/den;
              const cap=Math.min(1,.75/(Math.hypot(br,bi)+1e-12));br*=cap;bi*=cap;
              const fr=a0*yr+br*oldr-bi*oldi;
              const fi=a0*yi+br*oldi+bi*oldr;
              rr=(1-strength)*yr+strength*fr;
              ii=(1-strength)*yi+strength*fi;
            }
            if(k*this.fs/N>=300&&k*this.fs/N<=3000){attSum+=Math.sqrt((rr*rr+ii*ii)/(p));attCount++;}
          }
          re[k]=rr;im[k]=ii;
        }
        state.count++;
        if(stage==='spectral'&&attCount)spectralDb=-20*Math.log10(Math.max(1e-5,attSum/attCount));
        if(stage==='multi'&&attCount)multiDb=-20*Math.log10(Math.max(1e-5,attSum/attCount));
      }
    }
    this.nrAttenuationDb=spectralDb;
    this.multiAttenuationDb=multiDb;
    // Reconstitute conjugate-symmetric spectrum for real-signal IFFT.
    im[0]=0;im[N/2]=0;
    for(let k=1;k<N/2;k++){re[N-k]=re[k];im[N-k]=-im[k];}
    RealFFT.transform(re,im,true);
    for(let i=0;i<N;i++){
      const idx=(start+i)&this.outMask;
      const w=this.win[i];
      this.outRing[idx]+=re[i]*w;
      this.normRing[idx]+=w*w;
    }
    this.frames++;
  }
