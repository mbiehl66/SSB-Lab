'use strict';
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0/ssb/audio/rms.js'),'utf8');
const LufsTarget=new Function('AudioWorkletProcessor',source+'\nreturn LufsTarget;')(class{});
function testLufsGuard(LufsTarget){
  const a=new LufsTarget(48000);
  const assert=(ok,msg)=>{if(!ok)throw Error(msg);};
  for(let n=0;n<48000;n++){a.gainNow(true,true);a.measure(.015*Math.sin(n*.14),.9,true);}
  const pre=a.gain,target=a.target,blockAt=a.blockAt;
  for(let n=0;n<96000;n++){a.gainNow(false,true);a.measure(.08*Math.sin(n*.11),0,false);}
  assert(a.gain===pre,"gain must freeze during CNN negative or stale frames");
  assert(a.target===target,"noise must not change speech target");
  assert(a.blockAt===blockAt,"noise cannot enter speech measurement history");
  for(let n=0;n<96000;n++){a.gainNow(true,true);a.measure(.005*Math.sin(n*.13),.9,true);}
  assert(a.gain>pre,"gain resumes on trusted weak speech");
  const legacy=new LufsTarget(48000);
  for(let n=0;n<48000;n++){legacy.gainNow(true);legacy.measure(.02*Math.sin(n*.13),.9);}
  assert(legacy.gain>1,"legacy mode still adapts");
  return "5 LUFS assertions passed";
}
console.log(testLufsGuard(LufsTarget));
