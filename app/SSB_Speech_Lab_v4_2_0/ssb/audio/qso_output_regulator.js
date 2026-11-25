// Experimental QSO output regulation; used by the selectable sample-indexed QSO mode.
'use strict';
const QSO_OUTPUT_DEFAULTS=Object.freeze({
  "frameMs": 20,
  "bufferFrames": 50,
  "inputGainDb": 3,
  "mask": 0.7,
  "spectral": 0.7,
  "wiener": 0,
  "speechTarget": -14,
  "learnThreshold": 0.35,
  "speechThreshold": 0.2,
  "noiseVad": 0.1,
  "residualGuardDb": -65,
  "residualLearnDb": -70,
  "noiseTau": 6,
  "shortPre": 15,
  "deepPre": 35,
  "longPre": 45,
  "hold": 5,
  "confirm": 15,
  "longWait": 75,
  "shortCap": 2.5,
  "deepDb": 20,
  "longTarget": -55,
  "longCap": 35,
  "openTau": 0.012,
  "closeTau": 0.12,
  "longCloseTau": 0.25,
  "gainUp": 0.15,
  "gainDown": 0.12
});
class QsoOutputRegulator {
  // 20 ms frames. Powers must be time-aligned, K-weighted and pre-output-gain.
  // Returns the original sequence and gain for the delayed audible frame.
  // Missing/invalid evidence must be submitted as invalid, never as zero VAD.
  constructor(){this.c=QSO_OUTPUT_DEFAULTS;this.reset();}
  reset(){
    this.queue=[];this.lastSeq=null;this.rawHist=[];this.audibleHist=[];this.ratioHist=[];this.hitHist=[];
    this.noiseRaw=0;this.noiseOut=0;this.floorValid=false;this.learnQuiet=0;
    this.gain=1;this.target=1;this.speechHistory=[];this.lastSpeech=-Infinity;
    this.shortAge=1e6;this.deepAge=1e6;this.longQuiet=0;
    this.shortDb=0;this.deepDb=0;this.longDb=0;
  }
  static db(p){return 10*Math.log10(Math.max(1e-20,p));}
  static smooth(v,t,tau){return v+(t-v)*(1-Math.exp(-.02/tau));}
  static add(a,v,n){a.push(v);if(a.length>n)a.shift();}
  static mean(a){return a.reduce((s,x)=>s+x,0)/a.length;}
  push(f){
    if(!Number.isSafeInteger(f.sequence))throw new TypeError('sequence must be an integer');
    if(this.lastSeq!==null&&f.sequence!==this.lastSeq+1)throw new RangeError('non-contiguous frame sequence; reset stream');
    this.lastSeq=f.sequence;
    const c=this.c,valid=f.valid!==false&&[f.rawPower,f.audiblePower,f.dpdfPower].every(x=>Number.isFinite(x)&&x>=0)&&[f.cfVad,f.dpdfVad].every(x=>Number.isFinite(x)&&x>=0&&x<=1);
    let z={sequence:f.sequence,valid,guard:true,longGuard:true,noise:false,floorValid:false,cfVad:0,audiblePower:0,noiseOut:0};
    if(valid){
      QsoOutputRegulator.add(this.rawHist,f.rawPower,5);
      QsoOutputRegulator.add(this.audibleHist,f.audiblePower,5);
      QsoOutputRegulator.add(this.ratioHist,QsoOutputRegulator.db(f.dpdfPower)-QsoOutputRegulator.db(f.rawPower),3);
      const raw=QsoOutputRegulator.mean(this.rawHist),ratio=Math.max(...this.ratioHist);
      QsoOutputRegulator.add(this.hitHist,ratio>=c.residualGuardDb?1:0,10);
      // Startup is not assumed noise-only. Floor updates need sustained neural-negative evidence.
      this.learnQuiet=f.dpdfVad<c.noiseVad&&ratio<c.residualLearnDb?this.learnQuiet+1:0;
      if(this.learnQuiet>=c.confirm){
        if(!this.floorValid){this.noiseRaw=raw;this.noiseOut=QsoOutputRegulator.mean(this.audibleHist);this.floorValid=true;}
        else{this.noiseRaw=QsoOutputRegulator.smooth(this.noiseRaw,raw,c.noiseTau);this.noiseOut=QsoOutputRegulator.smooth(this.noiseOut,QsoOutputRegulator.mean(this.audibleHist),c.noiseTau);}
      }
      const excess=this.floorValid?QsoOutputRegulator.db(raw)-QsoOutputRegulator.db(this.noiseRaw):Infinity;
      const persistent=this.hitHist.length===10&&this.hitHist.reduce((s,x)=>s+x,0)>=8;
      z={...z,cfVad:f.cfVad,audiblePower:f.audiblePower,noiseOut:this.noiseOut,floorValid:this.floorValid,
        guard:f.dpdfVad>=c.speechThreshold||ratio>=c.residualGuardDb||(f.cfVad>=c.speechThreshold&&excess>=1),
        longGuard:f.dpdfVad>=c.speechThreshold||persistent||(f.cfVad>=c.learnThreshold&&excess>=6),
        noise:f.dpdfVad<c.noiseVad&&!persistent&&excess<6};
    }else{
      // Fail open on missing evidence. Require fresh quiet evidence before learning again.
      this.learnQuiet=0;this.floorValid=false;this.rawHist=[];this.audibleHist=[];this.ratioHist=[];this.hitHist=[];
    }
    this.queue.push(z);
    if(this.queue.length<=c.bufferFrames)return null;
    const q=this.queue.shift();
    return this.emit(q);
  }
  emit(q){
    const c=this.c;
    // Any missing evidence in the preview horizon disables attenuation, not audio.
    const reliable=q.valid&&this.queue.every(x=>x.valid);
    if(reliable&&q.cfVad>=c.learnThreshold){
      if(q.sequence-this.lastSpeech>25)this.speechHistory=[];
      this.lastSpeech=q.sequence;QsoOutputRegulator.add(this.speechHistory,q.audiblePower,15);
      if(this.speechHistory.length>=5)this.target=10**(Math.max(-12,Math.min(18,c.speechTarget+.691-QsoOutputRegulator.db(QsoOutputRegulator.mean(this.speechHistory))))/20);
      this.gain=QsoOutputRegulator.smooth(this.gain,this.target,this.target>this.gain?c.gainUp:c.gainDown);
    }
    if(!reliable){
      this.shortAge=this.deepAge=0;this.longQuiet=0;this.shortDb=this.deepDb=this.longDb=0;
      return {sequence:q.sequence,speechGain:this.gain,pauseGain:1,gain:this.gain,evidenceValid:false};
    }
    this.shortAge=q.guard?0:this.shortAge+1;this.deepAge=q.guard?0:this.deepAge+1;
    const next=(key)=>{const i=this.queue.findIndex(x=>x[key]);return i<0?this.queue.length+1:i+1;};
    const future=next('guard'),longFuture=next('longGuard'),boost=Math.max(0,20*Math.log10(this.gain));
    const want=(age,pre,cap)=>{
      const elapsed=age-c.hold;
      if(elapsed<=0||future<=pre)return 0;
      let a=Math.min(cap,boost+c.deepDb)*Math.min(1,elapsed*.02/.12);
      if(elapsed+Math.min(future-pre,c.confirm)>=c.confirm)a+=(boost+c.deepDb-a)*Math.min(1,elapsed*.02/.25);
      return a;
    };
    const ramp=(old,target,close)=>QsoOutputRegulator.smooth(old,target,target<old?c.openTau:close);
    this.shortDb=ramp(this.shortDb,want(this.shortAge,c.shortPre,3),c.closeTau);
    this.deepDb=ramp(this.deepDb,q.floorValid?want(this.deepAge,c.deepPre,0):0,c.closeTau);
    this.longQuiet=q.longGuard||!q.floorValid?0:q.noise?this.longQuiet+1:Math.max(0,this.longQuiet-2);
    const estimate=QsoOutputRegulator.db(q.noiseOut*this.gain*this.gain)-.691;
    const longWant=this.longQuiet>=c.longWait&&longFuture>c.longPre?Math.min(c.longCap,Math.max(0,estimate-c.longTarget)):0;
    this.longDb=ramp(this.longDb,longWant,c.longCloseTau);
    const pauseDb=Math.max(Math.min(c.shortCap,this.shortDb),this.deepDb,this.longDb);
    const pauseGain=10**(-pauseDb/20);
    return {sequence:q.sequence,speechGain:this.gain,pauseGain,gain:this.gain*pauseGain,evidenceValid:true,noiseFloorValid:q.floorValid,shortDb:Math.min(c.shortCap,this.shortDb),deepDb:this.deepDb,longDb:this.longDb};
  }
}
if(typeof module!=='undefined'&&module.exports)module.exports={QsoOutputRegulator,QSO_OUTPUT_DEFAULTS};
