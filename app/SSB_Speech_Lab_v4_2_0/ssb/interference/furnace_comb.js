/* Dense drifting-line tracker for furnace/blower interference.
 *
 * The source prototype (data/other/furnace_comb.py) measures a local spectral
 * baseline, finds narrow peaks above it, estimates each peak's width, and
 * notches only those teeth.  This is the real-time version used by the live
 * receiver: one spectrum scan every 100 ms, nearest-neighbour tracking across
 * scans, and a bounded set of notches handed to the existing notch stage.
 *
 * It deliberately does not infer a lattice.  Furnace lines are dense and drift
 * independently; the solar tracker's lattice test is the wrong model here.
 */
'use strict';
class FurnaceCombTracker {
  constructor(){
    this.tracks=[];
    this.scans=0;
    this.serial=0;
    this.status='Furnace comb off';
  }
  reset(){
    this.tracks=[];
    this.scans=0;
    this.serial=0;
    this.status='Furnace comb off';
  }
  baseline(db,k,hz,spanHz=90){
    // Sparse median across the local band.  A dense median filter would be
    // needlessly expensive at 100 ms cadence; 15 samples across +/-90 Hz give
    // the same local-floor estimate without following a single tooth.
    const step=Math.max(1,Math.round((spanHz*2/hz)/14));
    const vals=[];
    for(let j=-7;j<=7;j++){
      const i=k+j*step;
      if(i>=0&&i<db.length&&Number.isFinite(db[i]))vals.push(db[i]);
    }
    if(!vals.length)return -120;
    vals.sort((a,b)=>a-b);
    return vals[vals.length>>1];
  }
  update(db,hz,low,high,threshold=14){
    this.scans++;
    const left=Math.max(3,Math.ceil(Math.max(120,low)/hz));
    const right=Math.min(db.length-3,Math.floor(Math.min(high,3800)/hz));
    const minProm=Math.max(2.5,Number(threshold)-10);
    const minDepth=4.0;
    const maxWidthHz=60.0;
    const maxWidthBins=Math.max(2,Math.round(maxWidthHz/hz));
    const peaks=[];
    for(let k=left;k<=right;k++){
      const v=db[k];
      if(!Number.isFinite(v)||v<-110||v<=db[k-1]||v<db[k+1])continue;
      const floor=this.baseline(db,k,hz);
      const prominence=v-floor;
      if(prominence<minProm)continue;
      // FWHM: walk out while the residual stays above half prominence.
      const half=floor+prominence*.5;
      let a=k,b=k;
      while(a>1&&a>=k-maxWidthBins&&db[a-1]>=half)a--;
      while(b<db.length-2&&b<=k+maxWidthBins&&db[b+1]>=half)b++;
      const width=Math.max(hz,(b-a+1)*hz);
      if(width>maxWidthHz)continue;
      const den=db[k-1]-2*v+db[k+1];
      const frac=Math.abs(den)>1e-6?Math.max(-.5,Math.min(.5,.5*(db[k-1]-db[k+1])/den)):0;
      peaks.push({freq:(k+frac)*hz,width,score:prominence});
    }
    // Strongest first, then keep teeth separated enough that one line does not
    // consume two adjacent FFT bins.
    peaks.sort((a,b)=>b.score-a.score);
    const candidates=[];
    for(const p of peaks){
      if(candidates.every(x=>Math.abs(x.freq-p.freq)>Math.max(8,x.width*.5,p.width*.5)))candidates.push(p);
      if(candidates.length>=80)break;
    }
    for(const t of this.tracks)t.seen=false;
    for(const p of candidates){
      let nearest=null,dist=12;
      for(const t of this.tracks){
        const d=Math.abs(t.freq-p.freq);
        if(!t.seen&&d<dist){nearest=t;dist=d;}
      }
      if(nearest){
        nearest.freq=.55*nearest.freq+.45*p.freq;
        nearest.width=.7*nearest.width+.3*p.width;
        nearest.score=.7*nearest.score+.3*p.score;
        nearest.hits++;nearest.missed=0;nearest.seen=true;
      }else{
        this.tracks.push({...p,id:++this.serial,hits:1,missed:0,seen:true});
      }
    }
    for(const t of this.tracks)if(!t.seen)t.missed++;
    this.tracks=this.tracks.filter(t=>t.missed<=(t.hits>=4?4:1))
      .sort((a,b)=>b.hits-a.hits).slice(0,80);
    const ready=this.tracks.filter(t=>t.hits>=3&&t.missed<=2)
      .sort((a,b)=>b.score-a.score).slice(0,48);
    const notches=ready.map(t=>({
      freq:Math.round(t.freq*100)/100,
      width:Math.max(4,Math.min(60,t.width+3)),
      depth:Math.max(.2,Math.min(1,(t.score-minProm+4)/14))
    }));
    this.status=notches.length
      ?`Furnace comb: ${notches.length} tracked line${notches.length>1?'s':''}`
      :'Furnace comb: learning';
    return {notches,status:this.status,lines:notches.length,mode:notches.length?'tracking':'learning'};
  }
}
if(typeof module!=='undefined'&&module.exports)module.exports=FurnaceCombTracker;
if(typeof window!=='undefined')window.FurnaceCombTracker=FurnaceCombTracker;
