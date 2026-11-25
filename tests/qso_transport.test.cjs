'use strict';
const fs=require('node:fs');const path=require('node:path');
const ui=fs.readFileSync(path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0/ssb/interface/interface.html'),'utf8');
const transport=ui.slice(ui.indexOf('function failQso('),ui.indexOf('async function processVadAudio('));
async function main(){
 const assert=(v,msg)=>{if(!v)throw Error(msg);};
 const messages=[],ss={id:'s',mode:'qso',seq:0,busy:false,queue:[],enqueued:0,failed:false};
 const live={vadSession:ss,outputNode:{port:{postMessage:m=>messages.push(m)}}};
 let release;
 const mockFetch=async url=>{
  if(url.includes('/close'))return {ok:true,json:async()=>({})};
  const seq=Number(url.split('&seq=')[1]);
  if(seq===1)await new Promise(r=>{release=r;});
  return {ok:true,json:async()=>({seq,frames:[{sequence:seq*5}]})};
 };
 const fn=new Function('live','fetch','vadStatus',transport+'\nreturn processQsoAudio;')(live,mockFetch,()=>{});
 const p=i=>({session:'s',sequence:i,audio:new ArrayBuffer(38400)});
 await fn(p(0));assert(ss.seq===1&&messages[0].frames[0].sequence===0,'first packet');
 const waiting=fn(p(1));await fn(p(2));assert(ss.queue.length===1,'queue ordering');release();await waiting;
 assert(ss.seq===3&&messages.length===3&&messages[2].frames[0].sequence===10,'queue drain');
 await fn(p(4));assert(ss.failed&&messages.at(-1).type==='qso_failed','gap fallback');
 console.log('4 QSO browser transport assertions passed');
}
main().catch(e=>{console.error(e);process.exitCode=1;});
