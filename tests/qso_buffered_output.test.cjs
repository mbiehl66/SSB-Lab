'use strict';
const fs=require('node:fs');const path=require('node:path');const base=path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0/ssb/audio');const r=require(path.join(base,'qso_output_regulator.js'));const C=new Function('QsoOutputRegulator',fs.readFileSync(path.join(base,'qso_buffered_output.js'),'utf8')+'\nreturn QsoBufferedOutput;')(r.QsoOutputRegulator);
function tests(C){
 const a=(v,m)=>{if(!v)throw Error(m)};let msgs=[];
 const b=new C(48000,'a',m=>msgs.push(m));let at=-1,nz=0;
 for(let i=0;i<65400;i++){const y=b.tick(i===0?.2:0,i===0?.2:0);if(y){at=i;nz++;a(Math.abs(y-.2)<1e-6,'impulse amplitude')}}
 a(at===62400&&nz===1,'exact delay');a(msgs.length===13,'packet count');a(msgs[0].sequence===0&&msgs[0].session==='a'&&new Float32Array(msgs[0].audio).length===9600,'packet format');a(b.missing>0&&b.currentGain===1,'missing evidence unity');
 const c=new C(48000,'b',()=>{});for(let i=0;i<960*200;i++){let n=Math.floor(i/960);if(i%960===0&&n>0)c.evidence('b',[{sequence:n-1,rawPower:.001,audiblePower:.0001,dpdfPower:1e-12,cfVad:.01,dpdfVad:.01}]);c.tick(.01,.01);}
 a(c.last?.evidenceValid&&c.last.longDb>0,'quiet attenuation');a(c.missing===0,'timely evidence');c.evidence('other',[{sequence:199}]);a(!c.pending.has(199),'wrong session');c.evidence('b',[{sequence:0}]);a(c.rejected===1,'late frame');c.fail('b');c.tick(.01,.01);a(c.currentGain===1&&c.pending.size===0&&c.failed,'failure unity');
 return '10 buffered-output checks passed';
}
console.log(tests(C));
