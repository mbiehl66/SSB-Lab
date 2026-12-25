const fs=require('node:fs'),path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'render.cjs'),'utf8');
const Analyzer=new Function('fft',src.slice(src.indexOf('class Analyzer'),src.indexOf('const processors='))+';return Analyzer;')(require('./fastfft.node'));
const Solar=require('../new/ssb/interference/solar_comb.js'),Furnace=require('../new/ssb/interference/furnace_comb.js');
const dir='expanded/gate-mixtures',rows=[];
for(const m of JSON.parse(fs.readFileSync(dir+'/manifest.json'))){
 const b=fs.readFileSync(dir+'/'+m.file),x=new Float32Array(b.buffer,b.byteOffset,b.byteLength/4);
 const af=new Analyzer(4096,.2),as=new Analyzer(32768,.55),f=new Furnace(),s=new Solar();
 let fc=0,sc=0,n=0,ff=null,sf=null;
 for(let i=0;i<x.length;i++){
  af.push(x[i]);as.push(x[i]);
  if((i+1)%384===0){
   const q=f.update(af.scan(),48000/4096,800,2950);
   if(q.notches.length&&ff===null)ff=(i+1)/48000;
   if(i>=m.start&&i<m.stop){n++;if(q.notches.length)fc++;}
  }
  if((i+1)%4800===0){
   const q=s.update(as.scan(),48000/32768,250,2950,14);
   if(q.notches.length&&sf===null)sf=(i+1)/48000;
   if(i>=m.start&&i<m.stop&&q.notches.length)sc++;
  }
 }
 const duration=(m.stop-m.start)/48000;
 rows.push({...m,furnaceFraction:fc/n,solarFraction:sc/(duration*10),firstF:ff,firstS:sf});
}
fs.writeFileSync('expanded/gate-mixtures/results.json',JSON.stringify(rows,null,2));
for(const c of ['furnace','solar','mixed','gaussian'])for(const snr of [-5,0]){
 const a=rows.filter(r=>r.condition===c&&r.snr===snr);
 console.log(c,snr,JSON.stringify({f:a.map(r=>+r.furnaceFraction.toFixed(2)),s:a.map(r=>+r.solarFraction.toFixed(2))}));
}
