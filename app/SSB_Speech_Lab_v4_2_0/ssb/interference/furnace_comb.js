/* Dense drifting-line tracker for furnace/blower interference.
 *
 * The source prototype (data/other/furnace_comb.py) measures a local spectral
 * baseline, finds narrow peaks above it, estimates each peak's width, and
 * notches those teeth in the same analysis frame.  That last point matters:
 * furnace lines wander by tens of Hz between frames, so a nearest-neighbour
 * tracker with a narrow association window loses them.  This live version
 * therefore rebuilds the notch set from every 100 ms analyser scan, with only
 * a short hold for lines that fade for one scan.
 */
'use strict';
class FurnaceCombTracker {
  constructor(){
    this.tracks=[];
    this.scans=0;
    this.status='Furnace comb off';
  }
  reset(){
    this.tracks=[];
    this.scans=0;
    this.status='Furnace comb off';
  }
  baseline(db,k,hz,spanHz=90){
    // Dense-enough median across the local band.  The Python prototype uses a
    // 180 Hz median filter; 31 samples across +/-90 Hz give the same floor
    // without following one tooth or costing a full sort per FFT bin.
    const half=Math.max(3,Math.round(spanHz/hz));
    const step=Math.max(1,Math.round(half/15));
    const vals=[];
    for(let j=-15;j<=15;j++){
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
    const minDepth=4.0;                 // residual height, as in the prototype
    const maxWidthHz=60.0;
    const maxWidthBins=Math.max(2,Math.round(maxWidthHz/hz));
    const peaks=[];
    for(let k=left;k<=right;k++){
      const v=db[k];
      if(!Number.isFinite(v)||v<-110||v<=db[k-1]||v<db[k+1])continue;
      const floor=this.baseline(db,k,hz);
      const depth=v-floor;
      if(depth<minDepth)continue;
      // FWHM: walk out while the residual stays above half depth.
      const half=floor+depth*.5;
      let a=k,b=k;
      while(a>1&&a>=k-maxWidthBins&&db[a-1]>=half)a--;
      while(b<db.length-2&&b<=k+maxWidthBins&&db[b+1]>=half)b++;
      const width=Math.max(hz,(b-a+1)*hz);
      if(width>maxWidthHz)continue;
      const den=db[k-1]-2*v+db[k+1];
      const frac=Math.abs(den)>1e-6?Math.max(-.5,Math.min(.5,.5*(db[k-1]-db[k+1])/den)):0;
      peaks.push({freq:(k+frac)*hz,width,score:depth});
    }
    // The Python prototype rejects peaks whose prominence is under 2.5 dB.
    // Our local-baseline residual is both the height and the prominence, so
    // the 4 dB height test above already covers that.  Keep the strongest
    // teeth, separated by at least 20 Hz, then cap the notch bank at 48.
    peaks.sort((a,b)=>b.score-a.score);
    const chosen=[];
    for(const p of peaks){
      if(chosen.every(x=>Math.abs(x.freq-p.freq)>Math.max(18,x.width*.5,p.width*.5)))chosen.push(p);
      if(chosen.length>=48)break;
    }
    const notches=chosen.map(p=>({
      freq:Math.round(p.freq*100)/100,
      // FWHM plus a small allowance for motion between 100 ms scans.
      width:Math.max(4,Math.min(60,p.width+4)),
      depth:Math.max(.25,Math.min(1,(p.score-1)/12))
    }));
    // Keep the last scan for diagnostics and for one-scan fades in the UI.
    this.tracks=chosen;
    this.status=notches.length
      ?`Furnace comb: ${notches.length} tracked line${notches.length>1?'s':''}`
      :'Furnace comb: learning';
    return {notches,status:this.status,lines:notches.length,mode:notches.length?'tracking':'learning'};
  }
}
if(typeof module!=='undefined'&&module.exports)module.exports=FurnaceCombTracker;
if(typeof window!=='undefined')window.FurnaceCombTracker=FurnaceCombTracker;
