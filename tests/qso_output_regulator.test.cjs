'use strict';
const {QsoOutputRegulator}=require('../app/SSB_Speech_Lab_v4_2_0/ssb/audio/qso_output_regulator.js');
function testQsoRegulator(QsoOutputRegulator){
  const assert=(ok,msg)=>{if(!ok)throw Error(msg);};
  const frame=(sequence,kind)=>kind==="quiet"?{sequence,rawPower:.001,audiblePower:.0001,dpdfPower:1e-12,cfVad:.01,dpdfVad:.01}:kind==="missing"?{sequence,valid:false}:{sequence,rawPower:.003,audiblePower:.0005,dpdfPower:.0002,cfVad:.95,dpdfVad:.95};
  const r=new QsoOutputRegulator(),out=[];
  for(let i=0;i<650;i++){const v=r.push(frame(i,i<100||i>=350&&i<450?"speech":"quiet"));if(v)out.push(v);}
  assert(out.length===600&&out[0].sequence===0&&out[599].sequence===599,"exact 50-frame delay");
  assert(out[250].longDb>10,"long pause attenuation");
  assert(out[350].pauseGain>.98,"weak speech onset reopened");
  assert(out[250].speechGain===out[200].speechGain,"speech gain held during pause");
  assert(out.every(x=>x.pauseGain<=1&&Number.isFinite(x.gain)),"attenuation only and finite");
  const r2=new QsoOutputRegulator();let v;for(let i=0;i<301;i++)v=r2.push(frame(i,i===280?"missing":"quiet"));
  assert(v.evidenceValid===false&&v.pauseGain===1,"missing future evidence fails open");
  let threw=false;try{r2.push(frame(303,"quiet"));}catch(e){threw=true;}assert(threw,"sequence gaps rejected");
  const r3=new QsoOutputRegulator();for(let i=0;i<200;i++)v=r3.push(frame(i,"speech"));assert(!v.noiseFloorValid&&v.pauseGain>.99,"startup speech must not establish noise floor");
  return "8 assertions passed";
}
console.log(testQsoRegulator(QsoOutputRegulator));
