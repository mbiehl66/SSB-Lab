/* Stable multi-tone interference tracker for received SSB AF, v3.19.
 * The analyser measures ORIGINAL audio (not enhanced). Peaks must be stable for ~2 seconds and align to a comb lattice;
 * weaker interleaved 60 Hz components can be retained when verified.
 * No notches are extrapolated to frequencies lacking observed persistent peaks.
 * This module makes no claims about RF suppression or source identification.
 */
'use strict';
class SolarCombTracker {
  constructor(profile='baseline'){if(!['baseline','fast60'].includes(profile))throw Error('Invalid solar profile');this.fast=profile==='fast60';this.tracks=[];this.scans=0;this.lastSpacing=null;this.marginHz=0;this.lastLock=null;this.events={locks:0,reacquired:0,expired:0};this.serial=0;this.scanMs=this.fast?50:100;this.offset=null;this.spacing=null;this.energyHist=[];this.pending=null;}
  reset(){this.tracks=[];this.scans=0;this.lastSpacing=null;this.lastLock=null;this.events={locks:0,reacquired:0,expired:0};this.serial=0;this.energyHist=[];this.offset=null;this.spacing=null;this.pending=null;}
  update(db,hz,low,high,threshold=14){
    this.scans++;
    const peaks=[];
    const left=Math.max(3,Math.ceil(Math.max(200,low)/hz));
    const right=Math.min(db.length-33,Math.floor(Math.min(high,3500)/hz));
    const minProm=Math.max(4.8,Number(threshold)-9);
    const radius=Math.max(14,Math.round(80/hz));
    // A real comb is present between words; speech harmonics are not.
    let energy=0;
    for(let k=left;k<right;k++){const v=db[k];if(Number.isFinite(v))energy+=Math.pow(10,v/10);}
    this.energyHist=this.energyHist||[];
    this.energyHist.push(energy);if(this.energyHist.length>(this.fast?80:40))this.energyHist.shift();
    const sortedE=this.energyHist.slice().sort((a,b)=>a-b);
    const quiet=this.energyHist.length<(this.fast?6:8)?false:energy<=sortedE[Math.floor(sortedE.length*0.3)];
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
        const a=this.fast?Math.sqrt(.93):.93;
        closest.jitter=a*closest.jitter+(this.fast?1-a:.07)*shift;
        const b=this.fast?Math.sqrt(.87):.87;
        closest.freq=b*closest.freq+(this.fast?1-b:.13)*p.freq;
        closest.width=.8*closest.width+.2*p.width;
        closest.score=.8*closest.score+.2*p.score;
        closest.hits++;closest.age++;closest.missed=0;closest.seen=true;closest.lastSeen=this.scans;
        closest.quietHits=(closest.quietHits||0)+(p.quiet?1:0);
      }else this.tracks.push({...p,id:++this.serial,jitter:0,hits:1,age:1,missed:0,seen:true,lastSeen:this.scans,verified:false,quietHits:p.quiet?1:0});
    }
    for(const t of this.tracks)if(!t.seen){t.missed++;t.age++;}
    // A verified line survives brief fades. New, unverified speech-like peaks
    // still need multiple consistent observations before they are eligible.
    this.tracks=this.tracks.filter(t=>t.missed<=(t.verified?(this.fast?56:28):(this.fast?20:10)))
      .sort((a,b)=>b.hits-a.hits).slice(0,125);
    // A solar comb is a set of steady lines: measured drift is under 0.2 Hz.
    // Broadband noise throws narrow-looking peaks too, but they wander by
    // 0.5-2 Hz, so stability is what separates a comb from noise.
    const ready=this.tracks.filter(t=>t.hits>=(this.fast?10:18) && t.missed<=(this.fast?6:3) && (this.fast||(t.quietHits||0)>=4) &&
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
        if(!(sp>=48&&sp<=220)||(this.fast&&Math.abs(sp-60)>2))continue;
        for(let off=0;off<sp;off+=2){
          const selected=ready.filter(t=>{const r=((t.freq-off)%sp+sp)%sp;return Math.min(r,sp-r)<=4.5;});
          const nStrong=selected.filter(t=>t.missed===0&&t.score>=Math.max(8.5,Number(threshold)-5)).length;
          if(nStrong<6)continue;
          if(this.fast){
            // Require both alternating 60 Hz line sets, not just a 120 Hz harmonic series.
            const parity=[0,0];
            for(const t of selected)if(t.missed===0&&t.score>=Math.max(8.5,Number(threshold)-5))parity[((Math.round((t.freq-off)/sp)%2)+2)%2]++;
            if(parity.some(n=>n<3))continue;
          }
          // A real comb carries most of the in-band energy on its lines. Broadband
          // noise offers plenty of stable-looking peaks but almost no energy in
          // them, so a lattice that explains <20% of the band is not a comb.
          const lineEnergy=selected.reduce((acc,t)=>{
            const k=Math.round(t.freq/hz);let s=0;
            for(let j=-1;j<=1;j++){const v=db[k+j];if(Number.isFinite(v))s+=Math.pow(10,v/10);}
            return acc+s;
          },0);
          if(!(energy>0)||lineEnergy/energy<(this.fast?.35:.08))continue;
          if(this.fast){
            const sectors=[0,0,0];let sumSq=0;
            for(const t of selected){const k=Math.round(t.freq/hz);let power=0;for(let j=-1;j<=1;j++){const v=db[k+j];if(Number.isFinite(v))power+=Math.pow(10,v/10);}sumSq+=power*power;sectors[t.freq<1000?0:t.freq<1900?1:2]+=power;}
            if(sectors.some(p=>p<.05*lineEnergy)||lineEnergy*lineEnergy/Math.max(sumSq,1e-30)<8)continue;
          }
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
        if(!this.pending||Math.abs(this.pending.spacing-sp)>3)this.pending={spacing:sp,count:1};
        else this.pending.count++;
        confirmed=this.pending.count>=2;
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
      const solo=ready.filter(t=>t.missed===0&&t.score>=Math.max(8.5,Number(threshold)-5));
      if(!this.fast&&solo.length){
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
    if(elapsed>(this.fast?56:28)){
      this.lastLock=null;
      this.events.expired++;
      return {notches:[],status:'Solar comb lock expired; reacquiring verified tones',spacing:null,lines:0,mode:'learning',held:0,events:{...this.events}};
    }
    // Retain only frequencies previously measured and verified. Never create
    // a notch merely because the lattice predicts another harmonic.
    const qualifying=this.tracks.filter(t=>{
      if(!(t.verified && t.missed<=(this.fast?56:28)))return false;
      const r=((t.freq-lock.anchor)%lock.spacing+lock.spacing)%lock.spacing;
      return Math.min(r,lock.spacing-r)<=5;
    });
    const active=qualifying.filter(t=>t.missed<=(this.fast?6:3)).length;
    const notches=qualifying.sort((a,b)=>a.freq-b.freq).slice(0,48).map(t=>{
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
        width:Math.max(driftWidth,Math.min(22,t.width+2.5+2*t.jitter+this.marginHz)),
        depth:Math.max(.2,Math.min(1,t.score/10))*Math.max(.35,1-(this.fast?.012:.024)*t.missed)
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
