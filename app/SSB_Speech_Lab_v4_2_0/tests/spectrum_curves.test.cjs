/* The drawn input/output curves are calm but quick; measured spectra stay untouched. */
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const html=fs.readFileSync(path.join(__dirname,'../ssb/interface/interface.html'),'utf8');
const between=(a,b)=>html.slice(html.indexOf(a),html.indexOf(b));
const fresh=()=>{const c=vm.createContext({performance});vm.runInContext(between('const CURVE_BAND_HZ=','function paintSpectrum(')+';globalThis.calm=calmCurve',c);return c.calm;};
const flat=(db,n=1751)=>Array(n).fill(db);
test('a narrow signal keeps its level and place; the measured spectrum is not modified',()=>{
 const calm=fresh(),points=flat(-80);points[351]=-60;const copy=points.slice(),r=calm('raw',points,2,0);
 assert.equal(r.step,20);assert.equal(r.points.length,176);
 assert.equal(r.points[35],-60);assert.equal(r.points[34],-80);assert.equal(r.points[36],-80);
 assert.deepEqual(points,copy);
});
test('noise moves far less between scans than the measured bins',()=>{
 const calm=fresh();let seed=1,last=null,lastRaw=null,moved=0,movedRaw=0;
 const random=()=>(seed=seed*16807%2147483647)/2147483647;
 for(let k=0;k<60;k++){
  const p=Array.from({length:1751},()=>-70+10*Math.log10(-Math.log(random())));
  const c=calm('raw',p,2,k*100).points.slice();
  if(k>10){moved+=Math.abs(c[30]-last[30]);movedRaw+=Math.abs(p[750]-lastRaw[750]);}
  last=c;lastRaw=p;
 }
 assert.ok(moved<movedRaw/3,moved+' vs '+movedRaw);
});
test('a clear signal is followed within two scans in both directions',()=>{
 for(const [a,b] of [[-85,-60],[-60,-85]]){
  const calm=fresh();calm('raw',flat(a),2,0);
  let r;for(let t=100;t<=200;t+=100)r=calm('raw',flat(b),2,t);
  assert.ok(Math.abs(r.points[20]-b)<3,String(r.points[20]));
 }
});
test('a small change is calm, but still arrives',()=>{
 const calm=fresh();calm('raw',flat(-70),2,0);
 assert.ok(calm('raw',flat(-67),2,100).points[20]<-68.5);
 let r;for(let t=200;t<=1000;t+=100)r=calm('raw',flat(-67),2,t);
 assert.ok(Math.abs(r.points[20]+67)<.2);
});
test('the network page curve, with wider spacing, is averaged point by point',()=>{
 const calm=fresh(),step=3500/159,p=flat(-80,160);p[70]=-77;calm('raw',flat(-80,160),step,0);
 const r=calm('raw',p,step,250);
 assert.equal(r.points.length,160);assert.equal(r.step,step);
 assert.ok(r.points[70]>-79&&r.points[70]<-77.5);assert.equal(r.points[69],-80);assert.equal(r.points[71],-80);
});
test('repainting does not advance; pause and new resolution restart; curves are independent',()=>{
 const calm=fresh(),p=flat(-60);calm('raw',flat(-90),2,0);
 const once=calm('raw',p,2,100);assert.equal(calm('raw',p,2,900),once);
 assert.equal(calm('raw',flat(-40),2,2000).points[5],-40);
 assert.equal(calm('raw',flat(-70,351),10,2100).points[5],-70);
 assert.equal(calm('proc',flat(-30),2,2100).points[5],-30);
});
test('missing and silent input is handled',()=>{
 const calm=fresh();
 assert.equal(calm('raw',null,2,0).points,null);
 assert.equal(calm('raw',[],2,0).points.length,0);
 assert.ok(calm('raw',flat(-Infinity),2,0).points.every(Number.isNaN));
 assert.equal(calm('proc',flat(-160),2,0).points[3],-120);
});
test('the window shortens when audio runs slowly, recovers, and ignores one hiccup',()=>{
 const nodes=Array.from({length:4},()=>({fftSize:8192})),ctx={currentTime:0};
 const live={ctx,analyser:nodes[0],inputCurveAnalyser:nodes[1],procAnalyser:nodes[2],preGainAnalyser:nodes[3]};
 const c=vm.createContext({live,performance});
 vm.runInContext(html.match(/const DISPLAY_FFT=[^\n]+/)[0]+between('let displayClock=','function liveScan(')+';globalThis.fit=fitDisplayWindow',c);
 let now=0;const run=(speed,seconds)=>{for(let k=0;k<seconds*10;k++){now+=100;ctx.currentTime+=.1*speed;c.fit(now);}return nodes.map(n=>n.fftSize);};
 assert.deepEqual(run(1,4),Array(4).fill(8192));
 run(.23,1);assert.deepEqual(run(1,2),Array(4).fill(8192));
 assert.deepEqual(run(.23,4),Array(4).fill(4096));
 assert.deepEqual(run(0,4),Array(4).fill(4096));
 assert.deepEqual(run(1,4),Array(4).fill(8192));
});
