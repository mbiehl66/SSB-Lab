// SSB Speech Lab v4aw.10 — maintained source module.
// Rebuild executable AudioWorklets with: python3 build_worklets.py
class RealFFT {
  static transform(re, im, inverse=false) {
    const n=re.length;
    for(let i=1,j=0;i<n;i++){
      let b=n>>>1;
      for(;j&b;b>>>=1)j^=b;
      j^=b;
      if(i<j){let t=re[i];re[i]=re[j];re[j]=t;t=im[i];im[i]=im[j];im[j]=t;}
    }
    for(let size=2;size<=n;size<<=1){
      const h=size>>>1, theta=(inverse?2:-2)*Math.PI/size;
      const wr=Math.cos(theta),wi=Math.sin(theta);
      for(let k=0;k<n;k+=size){
        let cr=1,ci=0;
        for(let j=0;j<h;j++){
          const a=k+j,b=a+h;
          const vr=re[b]*cr-im[b]*ci, vi=re[b]*ci+im[b]*cr;
          re[b]=re[a]-vr;im[b]=im[a]-vi;
          re[a]+=vr;im[a]+=vi;
          const q=cr*wr-ci*wi;ci=cr*wi+ci*wr;cr=q;
        }
      }
    }
    if(inverse){for(let i=0;i<n;i++){re[i]/=n;im[i]/=n;}}
  }
}


function initializeConventionalState(ctx, frameSize=2048){
  const self=ctx;
    ctx.N=frameSize;ctx.H=frameSize>>2;ctx.mask=ctx.N-1;
    ctx.ring=new Float64Array(ctx.N);
    ctx.dry=new Float32Array(ctx.N*2);
    ctx.post12=new Float32Array(ctx.N*2);
    ctx.outRing=new Float64Array(ctx.N*4);
    ctx.normRing=new Float64Array(ctx.N*4);
    ctx.outMask=ctx.outRing.length-1;
    ctx.win=new Float64Array(ctx.N);
    for(let i=0;i<ctx.N;i++)ctx.win[i]=0.5-0.5*Math.cos(2*Math.PI*i/ctx.N);
    ctx.re=new Float64Array(ctx.N);ctx.im=new Float64Array(ctx.N);
    ctx.noise=new Float64Array(ctx.N/2+1);
    ctx.smoothP=new Float64Array(ctx.N/2+1);
    ctx.gains=new Float64Array(ctx.N/2+1).fill(1);
    ctx.samples=0;
}
function initializeConventionalControls(ctx){
    ctx.vadGuide=false;ctx.vadAgree=0;ctx.vadLastSample=-1e9;
    ctx.vadGuidedBins=0;
    ctx.frames=0;ctx.impulses=0;ctx.nrAttenuationDb=0;ctx.multiAttenuationDb=0;ctx.wideFrames=0;ctx.wideConfidence=0;
    ctx.stageStates={};
    for(const name of ['spectral','mask','multi'])ctx.stageStates[name]={
      noise:new Float64Array(ctx.N/2+1),smooth:new Float64Array(ctx.N/2+1),
      power:new Float64Array(ctx.N/2+1),
      gain:new Float64Array(ctx.N/2+1).fill(1),
      covRe:new Float64Array(ctx.N/2+1),covIm:new Float64Array(ctx.N/2+1),
      p0:new Float64Array(ctx.N/2+1),p1:new Float64Array(ctx.N/2+1),
      oldRe:Array.from({length:4},()=>new Float64Array(ctx.N/2+1)),
      oldIm:Array.from({length:4},()=>new Float64Array(ctx.N/2+1)), count:0};
}
function conventionalProcessFrame(){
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
            re[k]*=gain;im[k]*=gain;
            if(k*this.fs/N>=300&&k*this.fs/N<=3000){attSum+=gain;attCount++;}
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
