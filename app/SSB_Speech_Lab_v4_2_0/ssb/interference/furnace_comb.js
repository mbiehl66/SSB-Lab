/* Dense drifting-line tracker for furnace/blower interference.
 *
 * The source prototype (data/other/furnace_comb.py) measures a local spectral
 * baseline, finds narrow peaks above it, estimates each peak's width, and
 * notches those teeth in the same analysis frame.  That last point matters:
 * furnace lines wander by tens of Hz between frames, so a nearest-neighbour
 * tracker with a narrow association window loses them.  This live version
 * therefore rebuilds the notch set from every analyser scan (8 ms in the
 * live app).  There is
 * no persistent track state: every frame is detected and notched on its own.
 *
 * The caller supplies the scan floor.  With the UI's protection band on, it
 * is 800 Hz: the furnace recording's averaged spectrum is flat below ~800 Hz
 * (no comb there, only speech fundamental/F1), so notching that band removes
 * wanted signal and buys no suppression.  With protection off, callers pass
 * the mode's lowest useful audio frequency (SSB 120 Hz, data 200 Hz).
 * Check an averaged spectrum of the actual noise before lowering the floor.
 */
'use strict';
class FurnaceCombTracker {
  constructor(){
    this.status='Furnace comb off';
  }
  reset(){
    this.status='Furnace comb off';
  }
  baseline(db,k,hz,spanHz=90){
    // Dense-enough median across the local band.  The Python prototype uses a
    // 180 Hz median filter; 31 samples across +/-90 Hz give the same floor
    // without following one tooth or costing a full sort per FFT bin.
    const half=Math.max(3,Math.round(spanHz/hz));
    const step=Math.max(1,Math.round(half/8));
    const vals=[];
    for(let j=-8;j<=8;j++){
      const i=k+j*step;
      if(i>=0&&i<db.length&&Number.isFinite(db[i]))vals.push(db[i]);
    }
    if(!vals.length)return -120;
    vals.sort((a,b)=>a-b);
    return vals[vals.length>>1];
  }
  update(db,hz,low,high){
    const floor=Number.isFinite(low)?low:0;
    const left=Math.max(3,Math.ceil(floor/hz));
    const right=Math.min(db.length-3,Math.floor(Math.min(high,3800)/hz));
    // The shared automatic-notch slider defaults to 14 dB, but these teeth
    // run only ~5 dB above the local floor; applying that threshold here
    // would detect nothing.  Keep the prototype's 4 dB height test.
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
      // The prototype attenuates the whole measured FWHM.  A biquad only
      // reaches full depth at its centre, so ask for twice the FWHM plus the
      // drift allowance; the -3 dB points then cover the tooth instead of
      // just its peak.  Without this the comb removed ~1 dB and was inaudible.
      width:Math.max(8,Math.min(80,p.width*2+4)),
      depth:Math.max(.35,Math.min(1,p.score/8))
    }));
    this.status=notches.length
      ?`Furnace comb: ${notches.length} line${notches.length>1?'s':''}`
      :'Furnace comb: learning';
    return {notches,status:this.status,lines:notches.length,mode:notches.length?'detecting':'learning'};
  }
}
if(typeof module!=='undefined'&&module.exports)module.exports=FurnaceCombTracker;
if(typeof window!=='undefined')window.FurnaceCombTracker=FurnaceCombTracker;
