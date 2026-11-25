'use strict';
// Deterministic evidence-frame stress test; does not estimate real VAD error rates or WRR.
const fs=require('node:fs'),path=require('node:path');
const source=path.join(__dirname,'../../app/SSB_Speech_Lab_v4_2_0/ssb/audio/qso_output_regulator.js');
const {QsoOutputRegulator:Baseline}=require(source);
const original=fs.readFileSync(source,'utf8');
const changed=original.replaceAll('this.hitHist=[]','this.hitHist=[];this.cfHitHist=[]')
.replace('const persistent=this.hitHist.length===10&&this.hitHist.reduce((s,x)=>s+x,0)>=8;', 'const persistent=this.hitHist.length===10&&this.hitHist.reduce((s,x)=>s+x,0)>=8;\n      QsoOutputRegulator.add(this.cfHitHist,f.cfVad>=c.learnThreshold?1:0,10);\n      const cfPersistent=this.cfHitHist.length===10&&this.cfHitHist.reduce((s,x)=>s+x,0)>=5;')
.replace('guard:f.dpdfVad>=','guard:cfPersistent||f.dpdfVad>=').replace('longGuard:f.dpdfVad>=','longGuard:cfPersistent||f.dpdfVad>=');
if(!changed.includes('longGuard:cfPersistent||')||!changed.includes('guard:cfPersistent||'))throw Error('Source changed; review experimental patch.');
const Candidate=new Function(changed+'\nreturn QsoOutputRegulator;')();
const quiet=(sequence,p=.001,a=.0001)=>({sequence,rawPower:p,audiblePower:a,dpdfPower:p*1e-9,cfVad:.01,dpdfVad:.01});
const speech=(sequence,p=.003,a=.0005)=>({sequence,rawPower:p,audiblePower:a,dpdfPower:p*.05,cfVad:.95,dpdfVad:.95});
const faint=(sequence)=>({sequence,rawPower:.00105,audiblePower:.00011,dpdfPower:1e-12,cfVad:.19,dpdfVad:.09});
const faintCf=(sequence)=>({...faint(sequence),cfVad:.55});
const db=x=>-20*Math.log10(x);
const cases=[
 ['corroborated_onset',i=>i<100||i>=350&&i<450?speech(i):quiet(i),350,450],
 ['cf_only_below_excess_threshold',i=>i<100?speech(i):i>=350&&i<450?faintCf(i):quiet(i),350,450],
 ['both_detectors_miss_weak_speech',i=>i<100?speech(i):i>=350&&i<450?faint(i):quiet(i),350,450],
 ['no_initial_quiet_calibration',i=>i<100?speech(i):({...quiet(i),dpdfPower:1e-10}),350,450],
 ['quiet_noise_step_10dB',i=>i<100?speech(i):i>=350?quiet(i,.01,.001):quiet(i),350,450],
 ['persistent_cf_false_positive',i=>i<100?speech(i):i>=350&&i<450?{...quiet(i),cfVad:.55}:quiet(i),350,450],
 ['brief_cf_false_positive',i=>i<100?speech(i):i>=350&&i<352?{...quiet(i),cfVad:.55}:quiet(i),350,450],
 ['isolated_missing_evidence',i=>i<100?speech(i):i===350?{sequence:i,valid:false}:quiet(i),300,351],
];
const results=[],traces=[];
for(const [profile,R] of [['baseline',Baseline],['candidate',Candidate]])for(const [name,f,lo,hi] of cases){
 const r=new R(),a=[];
 for(let i=0;i<750;i++){const z=r.push(f(i));if(z)a.push(z);}
 const q=a.slice(lo,hi),avg=v=>v.reduce((s,x)=>s+x,0)/v.length;
 results.push({profile,scenario:name,window_start_s:lo*.02,window_end_s:hi*.02,mean_pause_attenuation_db:+(-10*Math.log10(avg(q.map(x=>x.pauseGain**2)))).toFixed(3),max_pause_attenuation_db:+Math.max(...q.map(x=>db(x.pauseGain))).toFixed(3),frames_over_3db:q.filter(x=>db(x.pauseGain)>3).length,frames:q.length,invalid_frames:q.filter(x=>!x.evidenceValid).length,floor_valid_frames:q.filter(x=>x.noiseFloorValid).length,pre_window_attenuation_db:+db(a[lo-1].pauseGain).toFixed(3)});
 for(const z of a)traces.push({profile,scenario:name,...z});
}
fs.writeFileSync(path.join(__dirname,'results.json'),JSON.stringify(results,null,2));
if(process.argv.includes('--traces'))fs.writeFileSync(path.join(__dirname,'traces.json'),JSON.stringify(traces));
console.table(results);
