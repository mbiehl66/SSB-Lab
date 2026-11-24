/* Offline experiment; never modifies maintained tracker or worklet. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),Module=require('node:module');
const [root,pcm,scans,options,output]=process.argv.slice(2),c=JSON.parse(options);
let source=fs.readFileSync(path.join(root,'ssb/interference/solar_comb.js'),'utf8');
function replace(a,b){if(!source.includes(a))throw Error('Missing source anchor '+a);source=source.replace(a,b);}
if(c.name!=='baseline'){
 replace('t.hits>=18','t.hits>='+c.hits);
 replace('this.energyHist.length<8','this.energyHist.length<'+c.quietHistory);
 replace('(t.quietHits||0)>=4',c.noQuiet?'true':'(t.quietHits||0)>='+c.quietHits);
 replace('lineEnergy/energy<0.08','lineEnergy/energy<'+c.energy);
 replace('if(solo.length){','if(false && solo.length){');
 if(c.spread)replace('if(!(energy>0)||lineEnergy/energy<'+c.energy+')continue;',`if(!(energy>0)||lineEnergy/energy<${c.energy})continue;
          const sectors=[0,0,0];let sumSq=0;
          for(const t of selected){const k=Math.round(t.freq/hz);let power=0;for(let j=-1;j<=1;j++){const v=db[k+j];if(Number.isFinite(v))power+=Math.pow(10,v/10);}sumSq+=power*power;sectors[t.freq<1000?0:t.freq<1900?1:2]+=power;}
          if(sectors.some(p=>p<.05*lineEnergy)||lineEnergy*lineEnergy/Math.max(sumSq,1e-30)<8)continue;`);

 if(c.only60){
  replace('if(!(sp>=48&&sp<=220))continue;', 'if(Math.abs(sp-60)>2)continue;');
  replace('if(nStrong<6)continue;', `if(nStrong<6)continue;
          const parity=[0,0];for(const t of selected){if(t.missed===0&&t.score>=Math.max(8.5,Number(threshold)-5))parity[((Math.round((t.freq-off)/sp)%2)+2)%2]++;}if(parity.some(n=>n<3))continue;`);
 }
 const ratio=c.hop/4800;
 for(const [a,b] of [['t.missed<=(t.verified?28:10)',`t.missed<=(t.verified?${Math.round(28/ratio)}:${Math.round(10/ratio)})`],['t.missed<=3',`t.missed<=${Math.round(3/ratio)}`],['elapsed>28',`elapsed>${Math.round(28/ratio)}`],['t.missed<=28',`t.missed<=${Math.round(28/ratio)}`],['this.energyHist.length>40',`this.energyHist.length>${Math.round(40/ratio)}`],['.93*closest.jitter+.07*shift',`${.93**ratio}*closest.jitter+${1-.93**ratio}*shift`],['.87*closest.freq+.13*p.freq',`${.87**ratio}*closest.freq+${1-.87**ratio}*p.freq`],['1-.024*t.missed',`1-${.024*ratio}*t.missed`]])replace(a,b);
}
replace('    if(best&&best.selected.length>=6){\n      const sp=best.spacing;\n      let confirmed=',`    this._screenBest=best?{spacing:best.spacing,anchor:best.anchor,selected:best.selected.map(t=>({freq:t.freq,score:t.score,width:t.width,jitter:t.jitter,hits:t.hits,quietHits:t.quietHits}))}:null;\n    if(best&&best.selected.length>=6){\n      const sp=best.spacing;\n      let confirmed=`);
const mod=new Module('solar-experiment');mod._compile(source,'solar-experiment.js');const d=new mod.exports();
const {create,send,drain}=require(path.join(root,'ssb/radio_server/worklet_host.js'));
const p=create('front_end_worklet.js','ssb-front-end');send(p,{type:'parameters',params:{enable_bandpass:false,enable_blanker:false,enable_notch:true,notch:.7}});
const b=fs.readFileSync(pcm),x=new Float32Array(b.buffer,b.byteOffset,b.byteLength/4),y=new Float32Array(x.length);
const sb=fs.readFileSync(scans),s=new Float32Array(sb.buffer,sb.byteOffset,sb.byteLength/4);let pos=0,rows=[];
function render(end){while(pos<end){const n=Math.min(end,pos+128);p.process([[x.subarray(pos,n)]],[[y.subarray(pos,n)]]);drain(p);pos=n;}}
for(let i=0;i<s.length/c.bins;i++){
 const at=(i+1)*c.hop;render(at);const t=performance.now();const r=d.update(s.subarray(i*c.bins,(i+1)*c.bins),48000/c.fft,250,2950,14);const ms=performance.now()-t;
 send(p,{type:'notches',notches:r.notches,solarComb:true});rows.push({t:at/48000,mode:r.mode,lines:r.notches.length,spacing:r.spacing,ms,best:d._screenBest,notches:r.notches});
}
render(x.length);fs.writeFileSync(output,Buffer.from(y.buffer));console.log(JSON.stringify(rows));
