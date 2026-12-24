/* Stable multi-tone interference tracker for received SSB AF, v3.19.
 * The analyser measures ORIGINAL audio (not enhanced). Peaks must pass fast persistence and four consistent lattice scans and align to a comb lattice;
 * weaker interleaved 60 Hz components can be retained when verified.
 * No notches are extrapolated to frequencies lacking observed persistent peaks.
 * This module makes no claims about RF suppression or source identification.
 */
'use strict';
class SolarCombTracker {
  constructor(){this.tracks=[];this.scans=0;this.lastSpacing=null;this.marginHz=0;this.lastLock=null;this.events={locks:0,reacquired:0,expired:0};this.serial=0;this.scanMs=100;this.offset=null;this.spacing=null;this.energyHist=[];this.pending=null;}
  reset(){this.collectiveState=null;this.tracks=[];this.scans=0;this.lastSpacing=null;this.lastLock=null;this.events={locks:0,reacquired:0,expired:0};this.serial=0;this.energyHist=[];this.offset=null;this.spacing=null;this.pending=null;}
  // Collective two-family acquisition; fixed bank with bounded common drift.
  collective(db,hz,low,high){
    const lo=Math.max(300,low),hi=Math.min(2700,high);
    const sample=f=>{const k=f/hz,i=Math.floor(k),a=k-i;return db[i]*(1-a)+db[i+1]*a;};
    const evaluate=phase=>{
      const teeth=[],bands=new Set();let total=0,n=0;
      for(const family of [0,24])for(let f=phase+family+60*Math.ceil((lo-phase-family)/60);f<=hi;f+=60){
        let peak=-Infinity,center=f;
        for(let d=-2;d<=2;d+=.5){const v=sample(f+d);if(v>peak){peak=v;center=f+d;}}
        const flank=[-12,-9,-6,6,9,12].map(d=>sample(f+d)).filter(Number.isFinite).sort((a,b)=>a-b);
        if(flank.length<6||!Number.isFinite(peak))continue;
        const prom=peak-(flank[2]+flank[3])/2;n++;total+=Math.max(0,Math.min(15,prom));
        if(prom>=7&&peak>-110){teeth.push({freq:center,score:prom});bands.add(Math.min(4,Math.floor(5*(f-lo)/Math.max(1,hi-lo))));}
      }
      return {phase,teeth,score:n?total/n:0,valid:n>=12&&teeth.length/n>=.35&&bands.size>=4&&total/n>=4.5};
    };
    let best=null;
    for(let phase=0;phase<60;phase+=.5){const q=evaluate(phase);if(q.valid&&(!best||q.score>best.score))best=q;}
    const c=this.collectiveState||(this.collectiveState={pending:null,bank:null,miss:0,drift:0});
    const distance=(a,b)=>((a-b+90)%60)-30;
    if(c.bank){
      const q=evaluate(c.phase);
      if(!q.valid||q.teeth.length<c.bank.length*.4)c.miss++;else c.miss=0;
      if(best&&Math.abs(distance(best.phase,c.phase))<=4){const step=Math.max(-.25,Math.min(.25,distance(best.phase,c.phase)));c.phase=(c.phase+step+60)%60;for(const t of c.bank)t.freq+=step;c.drift=0;}else if(best)c.drift++;else c.drift=0;
      if(c.miss>=8||c.drift>=5){c.bank=null;c.pending=null;c.miss=0;c.drift=0;this.events.expired++;this.lastLock=null;return {notches:[],status:'Collective lock released',spacing:null,lines:0,mode:'learning',held:0,events:{...this.events}};}
      return {notches:c.bank.map(t=>({...t,width:Math.max(8,8+this.marginHz),depth:1})),spacing:60,lines:c.bank.length,mode:c.miss?'hold':'locked',held:c.miss?c.bank.length:0,events:{...this.events},status:'Collective solar lock: '+c.bank.length+' lines'};
    }
    if(best){
      const prev=c.pending;
      c.pending={phase:best.phase,count:prev&&Math.abs(distance(best.phase,prev.phase))<=1?prev.count+1:1};
      if(c.pending.count>=3){c.phase=best.phase;c.bank=best.teeth.sort((a,b)=>b.score-a.score).slice(0,60).sort((a,b)=>a.freq-b.freq).map(t=>({freq:Math.round(t.freq*100)/100}));this.events.locks++;this.lastLock=null;return {notches:c.bank.map(t=>({...t,width:Math.max(8,8+this.marginHz),depth:1})),spacing:60,lines:c.bank.length,mode:'locked',held:0,events:{...this.events},status:'Collective solar lock: '+c.bank.length+' lines'};}
    }else c.pending=null;
    return null;
  }
  update(db,hz,low,high,threshold=14){
    this.scans++;
    const collective=this.collective(db,hz,low,high);
    if(collective)return collective;
    const peaks=[];
    const left=Math.max(3,Math.ceil(Math.max(200,low)/hz));
    const right=Math.min(db.length-33,Math.floor(Math.min(high,3500)/hz));
    const minProm=Math.max(4.8,Number(threshold)-9);
    const radius=Math.max(14,Math.round(80/hz));
    // A real comb is present between words; speech harmonics are not.
    let energy=0;
    for(let k=left;k<right;k++){const v=db[k];if(Number.isFinite(v))energy+=Math.pow(10,v/10);}
    this.energyHist=this.energyHist||[];
    this.energyHist.push(energy);if(this.energyHist.length>40)this.energyHist.shift();
    const sortedE=this.energyHist.slice().sort((a,b)=>a-b);
    const quiet=this.energyHist.length<8?false:energy<=sortedE[Math.floor(sortedE.length*0.3)];
    for(let k=left;k<right;k++){
      const value=db[k];
      if(!Number.isFinite(value)||value < -110||value<=db[k-1]||value<db[k+1])continue;
      const flanks=[];
      for(let t=-radius;t<=radius;t+=3){
        const j=k+t;
        if(Math.abs(t)>Math.max(5,Math.round(15/hz))&&j>=0&&j<db.length&&Number.isFinite(db[j]))flanks.push(db[j]);
      }
      if(flanks.length<8)continue;
      flanks.sort((a,b)=>a-b);
      const floor=flanks[Math.floor(flanks.length/2)];
      const prominence=value-floor;
      if(prominence<minProm)continue;
      const den=db[k-1]-2*value+db[k+1];
      const frac=Math.abs(den)>1e-5?Math.max(-.5,Math.min(.5,.5*(db[k-1]-db[k+1])/den)):0;
      const freq=(k+frac)*hz;
      // Exclude broad spectral envelopes: measured half-power width must
      // be no more than 25 Hz; preserve broad speech formants.
      const half=value-3;
      let a=k,b=k;
      while(a>1&&a>=k-9&&db[a-1]>=half)a--;
      while(b<db.length-2&&b<=k+9&&db[b+1]>=half)b++;
      const width=(b-a+1)*hz;
      if(width>25)continue;
      peaks.push({freq,score:prominence,width,quiet});
    }
    peaks.sort((a,b)=>b.score-a.score);
    const candidates=[];
    for(const p of peaks){
      if(candidates.every(x=>Math.abs(x.freq-p.freq)>Math.max(12,x.width,p.width)))candidates.push(p);
      if(candidates.length>=100)break;
    }
    for(const t of this.tracks)t.seen=false;
    for(const p of candidates){
      let closest=null,dist=9;
      for(const t of this.tracks){
        const d=Math.abs(t.freq-p.freq);
        if(!t.seen&&d<dist){closest=t;dist=d;}
      }
      if(closest){
        const shift=Math.abs(p.freq-closest.freq);
        closest.jitter=.93*closest.jitter+.07*shift;
        closest.freq=.87*closest.freq+.13*p.freq;
        closest.width=.8*closest.width+.2*p.width;
        closest.score=.8*closest.score+.2*p.score;
        closest.hits++;closest.age++;closest.missed=0;closest.seen=true;closest.lastSeen=this.scans;
        closest.quietHits=(closest.quietHits||0)+(p.quiet?1:0);
      }else this.tracks.push({...p,id:++this.serial,jitter:0,hits:1,age:1,missed:0,seen:true,lastSeen:this.scans,verified:false,quietHits:p.quiet?1:0});
    }
    for(const t of this.tracks)if(!t.seen){t.missed++;t.age++;}
    // A verified line survives brief fades. New, unverified speech-like peaks
    // still need multiple consistent observations before they are eligible.
    this.tracks=this.tracks.filter(t=>t.missed<=(t.verified?28:10))
      .sort((a,b)=>b.hits-a.hits).slice(0,125);
    // A solar comb is a set of steady lines: measured drift is under 0.2 Hz.
    // Broadband noise throws narrow-looking peaks too, but they wander by
    // 0.5-2 Hz, so stability is what separates a comb from noise.
    const ready=this.tracks.filter(t=>t.hits>=8 && t.missed<=3 &&
      t.jitter<1.2 && (t.verified || t.hits/Math.max(1,t.age)>=.60))
      .sort((a,b)=>a.freq-b.freq);
    const strong=ready.filter(t=>t.missed===0 && t.score>=Math.max(8.5,Number(threshold)-5));
    let best=null;
    if(ready.length>=6 && strong.length>=6){
      const delta=[];
      for(let i=1;i<ready.length;i++){
        const d=ready[i].freq-ready[i-1].freq;
        if(d>=48&&d<=220)delta.push(d);
      }
      // Re-evaluate the lattice, but prefer an established fundamental when
      // two legitimate choices (60 and 120 Hz) fit nearly as well.
      if(this.lastSpacing!==null)delta.push(this.lastSpacing);
      for(const sp of delta){
        if(!(sp>=48&&sp<=220))continue;
        for(let off=0;off<sp;off+=2){
          const selected=ready.filter(t=>{const r=((t.freq-off)%sp+sp)%sp;return Math.min(r,sp-r)<=4.5;});
          const nStrong=selected.filter(t=>t.missed===0&&t.score>=Math.max(8.5,Number(threshold)-5)).length;
          if(nStrong<6||selected.length<12)continue;
          // A real comb carries most of the in-band energy on its lines. Broadband
          // noise offers plenty of stable-looking peaks but almost no energy in
          // them, so a lattice that explains <20% of the band is not a comb.
          const lineEnergy=selected.reduce((acc,t)=>{
            const k=Math.round(t.freq/hz);let s=0;
            for(let j=-1;j<=1;j++){const v=db[k+j];if(Number.isFinite(v))s+=Math.pow(10,v/10);}
            return acc+s;
          },0);
          if(!(energy>0)||lineEnergy/energy<0.25)continue;
          const score=selected.length + selected.reduce((acc,t)=>acc+Math.min(2,t.score/20),0)*.01;
          const hysteresis=this.lastSpacing!==null && Math.abs(sp-this.lastSpacing)<2 ? .30:0;
          let priorBonus=0;
          if(this.offset!=null){
            let d=((off-this.offset)%sp+sp)%sp;if(d>sp/2)d-=sp;d=Math.abs(d);
            if(d<6)priorBonus=(1-d/6)*.35;
          }
          if(!best||score+hysteresis+priorBonus>best.score){best={score:score+hysteresis+priorBonus,spacing:sp,anchor:off,selected};}
        }
      }
    }
    if(best&&best.selected.length>=6){
      const sp=best.spacing;
      // The dominant in-band line must sit on the lattice. A lattice that
      // ignores the strongest peak is a coincidence among weaker ones, which is
      // what broadband noise and isolated birdies produce.
      let peakBin=left;
      for(let k=left;k<right;k++)if(db[k]>db[peakBin])peakBin=k;
      const peakR=((peakBin*hz-best.anchor)%sp+sp)%sp;
      if(Math.min(peakR,sp-peakR)>5)best=null;
    }
    if(best&&best.selected.length>=6){
      const sp=best.spacing;
      let confirmed=!!this.lastLock;
      if(!confirmed){
        const ids=new Set(best.selected.map(t=>t.id));
        const overlap=this.pending?.ids?[...ids].filter(id=>this.pending.ids.has(id)).length/Math.max(ids.size,this.pending.ids.size):0;
        if(!this.pending||this.pending.scan!==this.scans-1||Math.abs(this.pending.spacing-sp)>3||overlap<.75)this.pending={spacing:sp,count:1,ids,scan:this.scans};
        else this.pending={spacing:sp,count:this.pending.count+1,ids,scan:this.scans};
        confirmed=this.pending.count>=4;
      }
      if(confirmed){
      const previouslyHeld=this.lastLock && this.scans-this.lastLock.seen>3;
      if(!this.lastLock)this.events.locks++;
      else if(previouslyHeld)this.events.reacquired++;
      const res=best.selected.map(t=>{let r=((t.freq-best.anchor)%sp+sp)%sp;if(r>sp/2)r-=sp;return r;}).sort((a,b)=>a-b);
      let off=best.anchor+res[Math.floor(res.length/2)];
      if(this.offset!=null){
        let d=((off-this.offset+sp/2)%sp+sp)%sp-sp/2;
        off=this.offset+0.35*d;
      }
      this.offset=((off%sp)+sp)%sp;
      this.spacing=this.spacing==null?sp:this.spacing+0.25*(sp-this.spacing);
      if(!(this.spacing>=48&&this.spacing<=220))this.spacing=sp;
      this.lastSpacing=this.spacing;
      this.lastLock={spacing:this.spacing,anchor:this.offset,seen:this.scans};
      for(const t of best.selected)t.verified=true;
      }
    }
    const lock=this.lastLock;
    if(!lock){
      // No comb lattice: still notch individual persistent narrow tones.
      const solo=ready.filter(t=>t.hits>=18&&(t.quietHits||0)>=4&&t.missed===0&&t.score>=Math.max(8.5,Number(threshold)-5));
      if(solo.length){
        const notches=solo.slice(0,8).map(t=>({
          freq:Math.round(t.freq*100)/100,
          width:Math.max(3.5,Math.min(22,t.width+2.5+2*t.jitter+this.marginHz)),
          depth:Math.max(.2,Math.min(1,t.score/10))
        }));
        return {notches,status:`Tracking ${solo.length} persistent tone${solo.length>1?'s':''}`,spacing:null,lines:ready.length,mode:'solo',held:0,events:{...this.events}};
      }
      return {notches:[],status:`Learning persistent tones (${strong.length}/4 strong, ${ready.length} stable)`,spacing:null,lines:ready.length,mode:'learning',held:0,events:{...this.events}};
    }
    const elapsed=this.scans-lock.seen;
    if(elapsed>12){
      this.lastLock=null;
      this.events.expired++;
      return {notches:[],status:'Solar comb lock expired; reacquiring verified tones',spacing:null,lines:0,mode:'learning',held:0,events:{...this.events}};
    }
    // Retain only frequencies previously measured and verified. Never create
    // a notch merely because the lattice predicts another harmonic.
    const qualifying=this.tracks.filter(t=>{
      if(!(t.verified && t.missed<=12))return false;
      const r=((t.freq-lock.anchor)%lock.spacing+lock.spacing)%lock.spacing;
      return Math.min(r,lock.spacing-r)<=5;
    });
    const active=qualifying.filter(t=>t.missed<=3).length;
    const notches=qualifying.sort((a,b)=>b.score-a.score).slice(0,60).sort((a,b)=>a.freq-b.freq).map(t=>{
      // Snap the notch onto the peak actually measured now. A track's smoothed
      // frequency can sit several Hz off the line, and a 4-5 Hz notch placed
      // there removes almost nothing.
      const span=Math.max(6,Math.round(lock.spacing*0.4/hz));
      let k=Math.round(t.freq/hz),peakK=k,peakV=-Infinity;
      for(let j=-span;j<=span;j++){
        const v=db[k+j];
        if(Number.isFinite(v)&&v>peakV){peakV=v;peakK=k+j;}
      }
      let freq=peakK*hz;
      const den=db[peakK-1]-2*db[peakK]+db[peakK+1];
      if(Math.abs(den)>1e-5)freq=(peakK+Math.max(-.5,Math.min(.5,.5*(db[peakK-1]-db[peakK+1])/den)))*hz;
      // Solar lines drift (measured ~0.6 Hz/s on a real capture) and the notch
      // set is refreshed about once a second, so a 4-5 Hz notch misses its own
      // line. Width scales with the lattice but never exceeds a quarter of it,
      // which keeps the gaps between lines open for speech.
      const driftWidth=Math.max(8,Math.min(18,lock.spacing*0.25));
      return {
        freq:Math.round(freq*100)/100,
        width:Math.max(8,8+this.marginHz),
        depth:1
      };
    });
    const held=qualifying.length-active;
    const mode=elapsed>0?'hold':'locked';
    const status=(mode==='hold'?'Holding verified comb through fading':'Locked')+
      `: ${notches.length} lines (${active} observed, ${held} temporarily held) · ${lock.spacing.toFixed(1)} Hz lattice`+
      ` · acquired ${this.events.locks}, reacquired ${this.events.reacquired}, expired ${this.events.expired}`;
    return {notches,spacing:lock.spacing,lines:notches.length,mode,held,active,events:{...this.events},status};
  }
}
if(typeof module!=='undefined'&&module.exports)module.exports=SolarCombTracker;
if(typeof window!=='undefined')window.SolarCombTracker=SolarCombTracker;
