/* Server coordinator for existing narrowband-interference detectors. */
'use strict';
class TrackingBank {
 constructor(config){
  this.config=config;this.detectors={};this.results={};
  if(config.furnace)this.detectors.furnace=new (require('../interference/furnace_comb.js'))();
  if(config.solar){this.detectors.solar=new (require('../interference/solar_comb.js'))(config.solar_profile||'baseline');this.detectors.solar.marginHz=config.solar_margin;}
  if(config.auto_notch)this.detectors.auto=new (require('../interference/automatic_notch.js'))();
 }
 scan(kind,db){
  const c=this.config,p=c.params,d=this.detectors[kind];
  if(!d)throw Error('Unexpected tracker '+kind);
  const n={furnace:4096,solar:c.solar_profile==='fast60'?16384:32768,auto:16384}[kind];
  const low=kind==='furnace'?c.furnace_floor:p.band_low??250;
  this.results[kind]=d.update(db,48000/n,low,p.band_high??2950,p.notch_threshold??14);
  let notches=[];
  for(const result of Object.values(this.results))notches.push(...result.notches);
  if(c.solar||c.furnace){
   const out=[];
   for(const item of notches.sort((a,b)=>(b.depth||0)-(a.depth||0))){
    if(out.every(x=>Math.abs(x.freq-item.freq)>Math.max(6,Math.min(20,Math.min(x.width||8,item.width||8)*.6))))out.push(item);
    if(out.length>=48)break;
   }
   notches=out;
  }
  return {status:Object.values(this.results).map(r=>r.status).join(' · '),lines:notches.length,notches,detectors:this.results};
 }
}
module.exports=TrackingBank;
