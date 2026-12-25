// Exercise the production causal furnace spectrum and both detector gates.
const fs=require('node:fs'),path=require('node:path');
const work=fs.readFileSync('expanded/new/worklets/front_end_worklet.js','utf8');
const Spectrum=new Function(work.slice(work.indexOf('class FurnaceSpectrum'),work.indexOf('function configureFurnaceSpectrum'))+';return FurnaceSpectrum;')();
const src=fs.readFileSync(path.join(__dirname,'render.cjs'),'utf8');
const Analyzer=new Function('fft',src.slice(src.indexOf('class Analyzer'),src.indexOf('const processors='))+';return Analyzer;')(require('./fastfft.node'));
const Solar=require('../new/ssb/interference/solar_comb.js'),Furnace=require('../new/ssb/interference/furnace_comb.js');
const dir='expanded/gate-mixtures',manifest=JSON.parse(fs.readFileSync(dir+'/manifest.json'));
const files=[...process.argv.slice(2),...manifest.slice(0,8).map(m=>dir+'/'+m.file)];
const rows=[];
for(const file of files){
 const b=fs.readFileSync(file),x=new Float32Array(b.buffer,b.byteOffset,Math.min(b.byteLength/4,48000*15));
 const spec=new Spectrum(),f=new Furnace(),s=new Solar(),an=new Analyzer(32768,.55);
 let fc=0,sc=0,n=0,firstF=null,firstS=null;
 for(let i=0;i<x.length;i++){
  an.push(x[i]);
  if(spec.push(x[i])){
   const q=f.update(spec.db,12000/1024,800,2950);n++;
   if(q.notches.length){fc++;if(firstF===null)firstF=(i+1)/48000;}
  }
  if((i+1)%4800===0){
   const q=s.update(an.scan(),48000/32768,250,2950,14);
   if(q.notches.length){sc++;if(firstS===null)firstS=(i+1)/48000;}
  }
 }
 rows.push({file:path.basename(file),furnaceScans:fc,totalFurnaceScans:n,solarScans:sc,firstF,firstS});
}
console.log(JSON.stringify(rows,null,2));
