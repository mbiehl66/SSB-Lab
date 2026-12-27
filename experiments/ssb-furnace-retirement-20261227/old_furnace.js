/* Dense drifting-line tracker for furnace/blower interference.
 *
 * The source prototype (data/other/furnace_comb.py) measures a local spectral
 * baseline, finds narrow peaks above it, estimates each peak's width, and
 * notches those teeth in the same analysis frame.  That last point matters:
 * furnace lines wander by tens of Hz between frames, so a nearest-neighbour
 * tracker with a narrow association window loses them.  This live version
 * therefore rebuilds the notch set from every analyser scan (8 ms in the
 * live app).  There is
 * no persistent peak tracks: each confirmed frame is detected and notched
 * on its own. A separate averaged spectral signature gates the notch bank.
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
  constructor(){this.reset();}
  reset(){
    this.status='Furnace comb off';
    this.signatureMean=null;this.signatureScans=0;
    this.signatureScore=0;this.hits=0;this.misses=0;this.confirmed=false;
  }
  // Normalized, locally whitened spectrum derived from the supplied furnace
  // recording. This identifies that motor signature, not every furnace.
  qualify(db,hz){
    this.signatureScans++;
    if(this.signatureScans%4!==0)return this.confirmed;
    // Sample the whitened spectrum on the reference frequency grid so
    // browser audio devices at 44.1 kHz use the same signature.
    const refHz=12000/1024,first=Math.ceil(800/refHz);
    const last=Math.floor(2950/refHz);
    if(!(hz>0)||Math.ceil(last*refHz/hz)>=db.length-1){
      this.confirmed=false;return false;
    }
    const v=[];
    for(let j=first;j<=last;j++){
      const pos=j*refHz/hz,k=Math.floor(pos),f=pos-k;
      const a=db[k]-this.baseline(db,k,hz);
      const b=f?db[k+1]-this.baseline(db,k+1,hz):a;
      v.push(a+(b-a)*f);
    }
    if(v.length!==FurnaceCombTracker.signature.length){
      this.confirmed=false;return false;
    }
    if(v.some(x=>!Number.isFinite(x))){this.confirmed=false;return false;}
    if(!this.signatureMean)this.signatureMean=v.slice();
    else for(let i=0;i<v.length;i++)this.signatureMean[i]+=(v[i]-this.signatureMean[i])/16;
    // A solar 60 Hz comb can obscure a simultaneous motor signature.
    // Estimate its phase from the averaged spectrum, then exclude the
    // immediate solar teeth from the motor correlation when coherent.
    let re=0,im=0,positive=0;
    for(let i=0;i<v.length;i++){
      const w=Math.max(0,this.signatureMean[i]);
      re+=w*FurnaceCombTracker.cos60[i];
      im+=w*FurnaceCombTracker.sin60[i];positive+=w;
    }
    const coherence=Math.hypot(re,im)/(positive+1e-12);
    const phase=((Math.atan2(im,re)*60/(2*Math.PI))%60+60)%60;
    let sum=0,refSum=0,aa=0,bb=0,ab=0,n=0;
    for(let i=0;i<v.length;i++){
      if(coherence>=.22){
        let d=Math.abs((first+i)*refHz-phase)%60;
        if(Math.min(d,60-d)<=12)continue;
      }
      const a=this.signatureMean[i],b=FurnaceCombTracker.signature[i];
      sum+=a;refSum+=b;aa+=a*a;bb+=b*b;ab+=a*b;n++;
    }
    this.signatureScore=(ab-sum*refSum/n)/
      (Math.sqrt(Math.max(0,aa-sum*sum/n)*Math.max(0,bb-refSum*refSum/n))+1e-12);
    const enter=coherence>=.22 ? .55 : .58;
    const leave=coherence>=.22 ? .43 : .45;
    if(this.signatureScore>=enter&&this.signatureScans>=64){
      this.hits++;this.misses=0;
      if(this.hits>=3)this.confirmed=true;
    }else{
      this.hits=0;
      if(this.signatureScore<leave&&++this.misses>=4)this.confirmed=false;
      else if(this.signatureScore>=leave)this.misses=0;
    }
    return this.confirmed;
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
    if(!this.qualify(db,hz)){
      this.status='Waiting for distinct furnace noise';
      return {notches:[],status:this.status,lines:0,mode:'learning'};
    }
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
FurnaceCombTracker.signature=[
  -0.1564748,-0.1670991,-0.1144068,-0.0201102,0.0593667,0.1131967,0.1371754,0.1471099,
  0.1418944,0.1119649,0.0814308,0.0335679,0.0052048,-0.0128467,-0.0170849,-0.0118639,
  0.0102815,0.0265015,0.0359251,0.0388717,-0.0052452,-0.0598259,-0.0801899,-0.1287588,
  -0.1278037,-0.1191393,-0.090365,-0.0619876,-0.0023419,0.0409566,0.0632328,0.0643542,
  0.0570076,0.027471,-0.0604157,-0.1010453,-0.0607925,-0.0482864,-0.0957166,-0.0495201,
  0.0469464,0.1209888,0.1289784,0.1318897,0.1124244,0.0938229,0.0909132,0.0708403,
  0.0347029,-0.0126928,-0.0282617,-0.0100383,0.0264117,0.0366453,0.0202867,-0.002459,
  -0.0313987,-0.0739542,-0.1406789,-0.1620049,-0.1330072,-0.1239416,-0.0651564,0.0107743,
  0.064824,0.0449605,0.0249539,0.0251913,0.0337815,-0.0015506,-0.0642643,-0.1032765,
  -0.1081835,-0.0264585,0.0691017,0.1322867,0.1690687,0.1826537,0.1640181,0.1328873,
  0.0569297,-0.0329665,-0.0474515,-0.031976,-0.0210705,-0.0259594,-0.0451,-0.0409205,
  -0.030358,-0.0285681,0.0197519,0.0282923,0.0043936,-0.0535553,-0.1126319,-0.1190222,
  -0.0477501,0.0056258,0.0406683,0.0570021,0.0589719,0.0416462,0.0256688,0.0065614,
  -0.0177023,-0.0371115,-0.0525533,-0.0130804,-0.025192,-0.0078333,0.0204556,0.0196223,
  0.0319201,0.0435776,0.0241021,0.0273927,0.0292258,-0.0324076,-0.0897496,-0.1186353,
  -0.0678821,-0.0491704,-0.0799047,-0.0652112,-0.0105335,0.0792969,0.1237829,0.1039216,
  0.0631303,0.0485552,0.0500869,0.0488691,0.0104987,-0.0296204,-0.0438622,-0.0881383,
  -0.1507543,-0.117156,-0.1008464,-0.0773234,-0.0453811,-0.0022372,0.0240227,0.0063535,
  0.0147157,0.0776386,0.1257177,0.1376102,0.1241328,0.1186077,0.0843842,0.02485,
  -0.0134235,-0.0410777,-0.0494468,-0.0357055,-0.048507,-0.0524984,-0.0359883,-0.0371481,
  0.001685,0.0125862,0.011414,0.0067946,-0.024884,-0.0324993,-0.0279645,-0.0513681,
  -0.0468667,-0.0124652,0.0168096,0.0343671,0.0503352,0.0647813,0.0787451,0.0735954,
  0.0478614,0.0443066,0.0235733,-0.0051465,-0.0597974,-0.117991,-0.1086616,
];
FurnaceCombTracker.cos60=FurnaceCombTracker.signature.map((_,i)=>Math.cos(2*Math.PI*(Math.ceil(800/(12000/1024))+i)*(12000/1024)/60));
FurnaceCombTracker.sin60=FurnaceCombTracker.signature.map((_,i)=>Math.sin(2*Math.PI*(Math.ceil(800/(12000/1024))+i)*(12000/1024)/60));
if(typeof module!=='undefined'&&module.exports)module.exports=FurnaceCombTracker;
if(typeof window!=='undefined')window.FurnaceCombTracker=FurnaceCombTracker;

