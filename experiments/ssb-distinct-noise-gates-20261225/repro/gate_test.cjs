const fs=require('node:fs'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'render.cjs'),'utf8');
const body=source.slice(source.indexOf('class Analyzer'),source.indexOf('const processors='));
const Analyzer=new Function('fft',body+';return Analyzer;')(require('./fastfft.node'));
const Solar=require('../new/ssb/interference/solar_comb.js');
for(const file of process.argv.slice(2)){
 const input=new Float32Array(fs.readFileSync(file).buffer); // replaced below with offset-aware view
 const b=fs.readFileSync(file),x=new Float32Array(b.buffer,b.byteOffset,b.byteLength/4);
 const an=new Analyzer(32768,.55),tracker=new Solar();let active=0,first=null,max=0;
 for(let i=0;i<x.length;i++){
  an.push(x[i]);
  if((i+1)%4800===0){
   const q=tracker.update(an.scan(),48000/32768,250,2950,14);
   if(q.notches.length){active++;if(first===null)first=(i+1)/48000;max=Math.max(max,q.notches.length);}
  }
 }
 console.log(path.basename(file),JSON.stringify({activeScans:active,first,max,confirmed:!!tracker.solarConfirmed}));
}
