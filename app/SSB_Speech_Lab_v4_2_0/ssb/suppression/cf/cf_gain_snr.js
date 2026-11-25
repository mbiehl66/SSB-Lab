// Advisory meter only: pre-CF PSD and exact applied coefficients.
class CFGainSnr {
 constructor(fs,N,H,low,high,epoch){
  this.epoch=epoch;this.lo=Math.max(1,Math.ceil(low*N/fs));this.hi=Math.min(N/2-1,Math.floor(high*N/fs));this.K=Math.max(0,this.hi-this.lo+1);
  this.block=Math.round(.5*fs/H);this.L=8*this.block;this.S=Math.round(2*fs/H);this.expiry=Math.round(30*fs/H);this.guardEvery=Math.max(1,Math.round(.096*fs/H));
  const K=this.K,L=this.L;
  this.p=new Float64Array(L*K);this.cr=new Float64Array(L*K);this.ci=new Float64Array(L*K);this.power=new Float64Array(L);
  this.rawR=new Float64Array(4*K);this.rawI=new Float64Array(4*K);this.preGain=new Float64Array(4*K).fill(1);
  this.C=new Float64Array(K);this.Dr=new Float64Array(K);this.Di=new Float64Array(K);
  this.refP=new Float64Array(K);this.refR=new Float64Array(K);this.refI=new Float64Array(K);
  this.lagP=new Float64Array(4*K);this.lagValid=new Uint8Array(4);
  this.outP=new Float64Array(this.S);this.noiseP=new Float64Array(this.S);this.valid=new Uint8Array(this.S);
  this.q=new Float64Array(K);this.blocks=new Float64Array(8);this.count=0;this.hasRef=false;this.lastRef=-Infinity;
  this.outSum=0;this.noiseSum=0;this.validCount=0;this.result=null;
 }
 begin(re,im){
  if(this.K<24)return;
  const K=this.K,t=this.count,i0=(t%this.L)*K,d0=(t%4)*K;
  let sum=0;
  for(let j=0;j<K;j++){
   const k=this.lo+j,r=re[k],i=im[k],oldR=this.rawR[d0+j],oldI=this.rawI[d0+j],p=r*r+i*i;
   this.p[i0+j]=p;sum+=p;this.cr[i0+j]=r*oldR+i*oldI;this.ci[i0+j]=i*oldR-r*oldI;this.rawR[d0+j]=r;this.rawI[d0+j]=i;
  }
  this.power[t%this.L]=sum;this.C.fill(1);this.Dr.fill(0);this.Di.fill(0);
  if(this.hasRef&&t-this.lastRef>this.expiry)this.hasRef=false;
  if(t+1>=this.L&&(t+1)%this.block===0)this.learn(t);
  if(this.hasRef&&t+1>=this.S&&(t+1)%this.guardEvery===0)this.guard(t);
 }
 scalar(k,g){const j=k-this.lo;if(j>=0&&j<this.K){this.C[j]*=g;this.Dr[j]*=g;this.Di[j]*=g;}}
 wiener(k,a,br,bi){const j=k-this.lo;if(j<0||j>=this.K)return;const slot=(this.count%4)*this.K+j,old=this.preGain[slot];this.preGain[slot]=this.C[j];this.C[j]*=a;this.Dr[j]=br*old;this.Di[j]=bi*old;}
 learn(t){
  const K=this.K,L=this.L,B=this.block,first=t+1-L;
  let mu=0,min=Infinity,max=0;
  for(let b=0;b<8;b++){let z=0;for(let i=0;i<B;i++)z+=this.power[(first+b*B+i)%L];z/=B;this.blocks[b]=z;mu+=z/8;min=Math.min(min,z);max=Math.max(max,z);}
  let v=0;for(let b=0;b<8;b++)v+=(this.blocks[b]-mu)**2/8;
  if(!(mu>1e-16)||Math.sqrt(v)/mu>.09||max/Math.max(min,1e-30)>1.35||(this.hasRef&&mu>1.1*this.refTotal))return;
  const weight=!this.hasRef||mu<.9*this.refTotal?1:.1;
  for(let j=0;j<K;j++){let p=0,r=0,i=0;for(let f=0;f<L;f++){const k=f*K+j;p+=this.p[k];r+=this.cr[k];i+=this.ci[k];}this.refP[j]+=(p/L-this.refP[j])*weight;this.refR[j]+=(r/L-this.refR[j])*weight;this.refI[j]+=(i/L-this.refI[j])*weight;}
  this.refTotal=weight===1?mu:this.refTotal+(mu-this.refTotal)*weight;this.hasRef=true;this.lastRef=t;
 }
 guard(t){
  const K=this.K,L=this.L,S=this.S,q=this.q;q.fill(0);
  for(let f=t+1-S;f<=t;f++){const off=(f%L)*K;for(let j=0;j<K;j++)q[j]+=this.p[off+j]/S;}
  let sum=0;for(let j=0;j<K;j++)sum+=q[j];const ratio=sum/this.refTotal;if(ratio<=1.5)return;
  const scale=10*Math.log10(ratio);let match=0,k=0;
  for(let g=0;g<24;g++){let a=0,b=0;const end=k+Math.floor(K/24)+(g<K%24?1:0);for(;k<end;k++){a+=q[k];b+=this.refP[k];}if(Math.abs(10*Math.log10(Math.max(a,1e-25)/Math.max(b,1e-25))-scale)<1.5)match++;}
  if(match>=20)this.hasRef=false;
 }
 finish(re,im){
  if(this.K<24)return;
  const t=this.count++,K=this.K,d0=(t%4)*K;let out=0,noise=0;
  const ok=this.hasRef&&!!this.lagValid[t%4];
  for(let j=0;j<K;j++){
   const k=this.lo+j,c=this.C[j],dr=this.Dr[j],di=this.Di[j],p=this.refP[j],prev=this.lagP[d0+j];
   out+=re[k]**2+im[k]**2;
   if(ok)noise+=Math.max(0,c*c*p+(dr*dr+di*di)*prev+2*c*(dr*this.refR[j]+di*this.refI[j]));
   this.lagP[d0+j]=p;
  }
  this.lagValid[t%4]=this.hasRef?1:0;
  const i=t%this.S;this.outSum+=out-this.outP[i];this.outP[i]=out;this.noiseSum+=(ok?noise:0)-this.noiseP[i];this.noiseP[i]=ok?noise:0;
  this.validCount+=(ok?1:0)-this.valid[i];this.valid[i]=ok?1:0;
  const excess=this.outSum/Math.max(1e-30,1.15*this.noiseSum)-1;
  this.result=this.hasRef&&this.validCount===this.S&&Number.isFinite(excess)&&excess>.025&&this.noiseSum>1e-16?Math.max(-20,Math.min(30,10*Math.log10(excess))):null;
 }
}
