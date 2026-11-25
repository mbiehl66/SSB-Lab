/* Persistent-tone detector extracted from interface.html liveScan. */
'use strict';
class AutomaticNotchTracker {
 constructor(){this.tracks=[];this.selected=null;}
 update(d,fftHz,low,high,threshold=14){
 const bins=d.length;
 low=Math.max(120,low);
 let candidates=[];
 for(let k=Math.max(3,Math.ceil(low/fftHz));k<Math.min(bins-3,Math.floor(high/fftHz));k++){
  const v=d[k];if(!Number.isFinite(v)||v<-110||v<d[k-1]||v<d[k+1])continue;
  const ref=[];const radius=Math.max(14,Math.round(75/fftHz));
  for(let j=-radius;j<=radius;j+=3){const b=k+j;
   if(Math.abs(j)>4&&b>=0&&b<bins&&Number.isFinite(d[b]))ref.push(d[b]);}
  if(!ref.length)continue;ref.sort((a,b)=>a-b);
  const floor=ref[Math.floor(ref.length/2)],prominence=v-floor;
  if(prominence<threshold)continue;
  const deltaDen=d[k-1]-2*v+d[k+1];
  const frac=Math.abs(deltaDen)>1e-6?Math.max(-.5,Math.min(.5,.5*(d[k-1]-d[k+1])/deltaDen)):0;
  const half=floor+prominence*.5;
  let a=k,b=k;
  while(a>k-18&&a>1&&d[a-1]>half)a--;
  while(b<k+18&&b<bins-2&&d[b+1]>half)b++;
  const width=Math.min(55,Math.max(3,(b-a+1)*fftHz));
  const depth=Math.max(.2,Math.min(1,(prominence-threshold+4)/15));
  candidates.push({freq:(k+frac)*fftHz,score:prominence,width,depth});
 }
 candidates.sort((a,b)=>b.score-a.score);
 const chosen=[];
 for(const c of candidates){if(chosen.every(x=>Math.abs(x.freq-c.freq)>Math.max(14,c.width)))chosen.push(c);if(chosen.length>=20)break;}
 for(const tr of this.tracks)tr.matched=false;
 for(const c of chosen){let nearest=null,best=Math.max(20,c.width);
  for(const tr of this.tracks){const delta=Math.abs(c.freq-tr.freq);
   if(!tr.matched&&delta<best){nearest=tr;best=delta;}}
  if(nearest){nearest.freq=.7*nearest.freq+.3*c.freq;nearest.width=.7*nearest.width+.3*c.width;
    nearest.depth=.75*nearest.depth+.25*c.depth;nearest.count=Math.min(15,nearest.count+1);nearest.missed=0;nearest.matched=true;}
  else this.tracks.push({...c,count:1,missed:0,matched:true});
 }
 for(const tr of this.tracks)if(!tr.matched)tr.missed++;
 this.tracks=this.tracks.filter(t=>t.missed<=4).slice(0,40);
 const eligible=this.tracks.filter(x=>x.count>=5&&x.missed<=2);
 // Keep the current tone until it is no longer eligible.
 if(!eligible.includes(this.selected))this.selected=eligible.sort((a,b)=>b.count-a.count||b.depth-a.depth||b.score-a.score)[0]||null;
 const ready=this.selected?[this.selected]:[];
 const notches=ready.map(x=>({freq:x.freq,width:x.width,depth:x.depth}));
 return {notches,lines:ready.length,status:ready.length?'Auto tracking '+ready.length+' tone(s)':'No stable tone detected'};
 }
}
module.exports=AutomaticNotchTracker;
