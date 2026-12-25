const fs=require('node:fs'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'render.cjs'),'utf8');
const body=source.slice(source.indexOf('class Analyzer'),source.indexOf('const processors='));
const Analyzer=new Function('fft',body+';return Analyzer;')(require('./fastfft.node'));
const Furnace=require('../new/ssb/interference/furnace_comb.js');
for(const file of process.argv.slice(2)){
 const b=fs.readFileSync(file),x=new Float32Array(b.buffer,b.byteOffset,b.byteLength/4);
 const an=new Analyzer(4096,.2),tracker=new Furnace();let active=0,first=null,max=0;
 for(let i=0;i<Math.min(x.length,48000*8);i++){
  an.push(x[i]);
  if((i+1)%384===0){
   const q=tracker.update(an.scan(),48000/4096,800,2950);
   if(q.notches.length){active++;if(first===null)first=(i+1)/48000;max=Math.max(max,q.notches.length);}
  }
 }
 console.log(path.basename(file),JSON.stringify({activeScans:active,first,max,confirmed:tracker.confirmed}));
}
