// SPDX-License-Identifier: GPL-3.0-or-later
// Olivia occupied-band acquisition; no modem assumptions beyond supported bandwidths.
// Operates on repeated AnalyserNode magnitude spectra (dBFS), independently of the decoder.
const clamp=(v,lo,hi)=>Math.max(lo,Math.min(hi,v));
const median=v=>{const a=[...v].sort((x,y)=>x-y);return a[Math.floor(a.length/2)];};
export function acquireOlivia(spectra, sampleRate, fftSize, clickHz, currentBandwidth=1000){
  if(!Array.isArray(spectra)||spectra.length<8||!Number.isFinite(clickHz))return null;
  const binHz=sampleRate/fftSize, low=150, high=Math.min(3400,sampleRate/2-50);
  const step=12, n=Math.floor((high-low)/step)+1;
  // Average linear power, not decibels. Averaging in time fills the sparse
  // Olivia tone comb; frequency aggregation accommodates bin misalignment.
  const bins=new Float64Array(n);
  for(const frame of spectra){
    if(!frame||frame.length<Math.floor(high/binHz))return null;
    for(let i=0;i<n;i++){
      const f=low+i*step, j=Math.round(f/binHz);
      let v=0;
      for(let k=-2;k<=2;k++)v+=Math.pow(10,clamp(frame[j+k]??-150,-150,0)/10);
      bins[i]+=v/5;
    }
  }
  for(let i=0;i<n;i++)bins[i]/=spectra.length;
  const floor=median(Array.from(bins).filter((_,i)=>low+i*step>=200&&low+i*step<=3200));
  if(!(floor>0))return null;
  const threshold=floor*3.7;
  // Small gaps within the FSK comb should not break the apparent envelope.
  const marked=Array.from(bins,v=>v>threshold);
  for(let i=0;i<n;){
    if(marked[i]){i++;continue;}
    let j=i;while(j<n&&!marked[j])j++;
    if(i>0&&j<n&&(j-i)*step<=75)for(let k=i;k<j;k++)marked[k]=true;
    i=j;
  }
  const regions=[];
  for(let i=0;i<n;){
    if(!marked[i]){i++;continue;}
    let j=i;while(j<n&&marked[j])j++;
    const lo=low+i*step, hi=low+(j-1)*step;
    if(hi-lo>=100&&hi-lo<=1500){
      let integral=0,active=0;
      for(let k=i;k<j;k++){integral+=Math.max(0,bins[k]-floor);if(bins[k]>threshold)active++;}
      if(active>=4)regions.push({lo,hi,integral,active});
    }
    i=j;
  }
  // Prefer the occupied region containing the click; never jump to a
  // stronger adjacent transmission merely because it dominates the spectrum.
  const near=regions.filter(r=>clickHz>=r.lo-30&&clickHz<=r.hi+30);
  if(!near.length)return null;
  const selected=near.sort((a,b)=>{
    const da=Math.abs((a.lo+a.hi)/2-clickHz),db=Math.abs((b.lo+b.hi)/2-clickHz);
    return da-db;
  })[0];
  const measured=selected.hi-selected.lo+step;
  const modes=[250,500,1000,2000];
  const bandwidth=modes.reduce((best,v)=>Math.abs(Math.log(v/measured))<Math.abs(Math.log(best/measured))?v:best,250);
  // No silent mode switch for ambiguous widths or noise transients.
  if(measured<bandwidth*.57||measured>bandwidth*1.37)return null;
  const centre=(selected.lo+selected.hi)/2;
  const carrier=clamp(Math.round(centre),200,2900);
  const confidenceDb=10*Math.log10(Math.max(1,selected.integral/Math.max(1,selected.active))/floor);
  if(!Number.isFinite(confidenceDb)||confidenceDb<6)return null;
  return {carrier,bandwidth,measuredHz:Math.round(measured),confidenceDb:+confidenceDb.toFixed(1),
          bounds:[Math.round(selected.lo),Math.round(selected.hi)],clickedHz:clickHz,
          suggestedTones:bandwidth===250?8:bandwidth===500?16:32};
}
