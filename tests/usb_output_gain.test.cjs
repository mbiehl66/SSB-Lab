/* Live USB output gain should not create compression/distortion by default. */
const test=require('node:test'),assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const s=fs.readFileSync(path.join(__dirname,
 '../app/SSB_Speech_Lab_v4_2_0/ssb/interface/js/source_recording.js'),'utf8');
const start=s.indexOf('function outputBoostBase(){');
const end=s.indexOf('function showLiveMeters(');
assert.ok(start>=0&&end>start);
const calls=[];
const live={
 sourceMode:'usb',activeEngine:'conventional',
 outputBoostEngine:null,outputBoostCurrent:1.5,boostHot:0,boostCutAt:0,
 outputBoostGain:{gain:{setTargetAtTime:(x)=>calls.push(x)}},
 matchLimiter:{reduction:0},ctx:{currentTime:0},
 finalAnalyser:null,outputBoostNoticeTimer:null
};
const env={
 live,performance:{now:()=>1000},suppressionOn:()=>true,
 $:id=>({value:id==='live-engine'?'conventional':''}),
 clearTimeout(){},setTimeout:()=>1,
};
vm.runInNewContext(s.slice(start,end),env);
test('live IC-7300 PCM runs at unity fixed makeup gain',()=>{
 assert.equal(env.outputBoostBase(),1);
 env.checkOutputBoost();
 assert.equal(live.outputBoostCurrent,1);
 assert.equal(calls.at(-1),1);
});
test('file mode restores old makeup and profile changes re-arm the guard',()=>{
 live.sourceMode='file';
 env.checkOutputBoost();
 assert.equal(live.outputBoostCurrent,1.5);
 assert.equal(calls.at(-1),1.5);
});
test('switching back to USB resets fixed output boost to unity',()=>{
 live.sourceMode='usb';
 env.checkOutputBoost();
 assert.equal(live.outputBoostCurrent,1);
 assert.equal(calls.at(-1),1);
});
