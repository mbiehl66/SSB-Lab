const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const path = require('node:path');
const html = readFileSync(path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0/ssb/interface/interface.html'),'utf8');
const start = html.indexOf('function swrPosition(v){');
const end = html.indexOf('function syncSwr(v){',start);
assert.ok(start >= 0 && end > start);
const {position,markup,record,peak} = runInNewContext(html.slice(start,end)+'\n({position:swrPosition,markup:swrScaleMarkup,record:recordSwrSample,peak:swrPeak});');
test('SWR positions are logarithmic, finite and clamped',()=>{
 assert.equal(position(1),0);
 assert.equal(position(0),0);
 assert.equal(position(NaN),0);
 assert.equal(position(10),1);
 assert.equal(position(50),1);
 for(const v of [1.2,1.5,2,3,5]) assert.ok(Math.abs(position(v)-Math.log10(v))<1e-12);
 assert.ok(Math.abs(position(4)-2*position(2))<1e-12);
});
test('SWR tick labels use the same mapping and a truthful upper bound',()=>{
 const ticks=Array.from(markup().matchAll(/left:([\d.]+)%">(\d+\+?)/g));
 assert.equal(ticks.length,5);
 for(const [,pct,label] of ticks) assert.ok(Math.abs(Number(pct)-100*position(parseInt(label)))<.001);
 assert.equal(ticks.at(-1)[2],'10+');
 assert.ok(html.includes('${swrScaleMarkup()}'));
 assert.match(html, /id="swr-track"><div id="swr-bar"><\/div><div class="swr-scale"/);
 assert.match(html, /\.swr-scale\{position:absolute;inset:0;/);
});

test('numerical SWR peak holds exactly two seconds from each sample',()=>{
 assert.equal(record(3.1,0),3.1);
 assert.equal(record(1.4,1500),3.1);
 assert.equal(peak(1999),3.1);
 assert.equal(peak(2000),1.4);
 assert.equal(peak(3500),null);
 assert.equal(record(2.5,4000),2.5);
 assert.equal(record(2.5,4900),2.5);
 assert.equal(record(1.2,5500),2.5);
 assert.equal(peak(6000),2.5);
 assert.equal(peak(6900),1.2);
 assert.equal(record(null,7000),null);
 assert.equal(peak(7000),null);
});

test('RX S-meter and TX ALC/COMP use the same 250 ms target; meter queries never overlap',async()=>{
 const from=html.indexOf('const RADIO_METER_POLL_MS=250;');
 const to=html.indexOf('async function loadRadioOwner()',from);
 assert.ok(from>=0&&to>from);
 const els={'rig-meter':{},'voice-alc':{classList:{toggle(){}}},'voice-comp':{}};
 const requests=[],samples=[];
 const ctx={live:{},api:route=>new Promise(resolve=>requests.push({route,resolve})),
  $:id=>els[id],syncSwr:v=>samples.push(v),txDisplayActive:()=>false,radioDisplayTx:false,radioDisplayTxAt:0,displayWasTx:false,performance:{now:()=>0},drawSpectrum:()=>{}};
 const {poll,interval}=runInNewContext(html.slice(from,to)+'\n({poll:pollMeter,interval:RADIO_METER_POLL_MS});',ctx);
 assert.equal(interval,250);
 const rx=poll();
 await poll();assert.equal(requests.length,1);
 assert.equal(requests[0].route,'/api/rig/meter');
 requests[0].resolve({source:'ci-v',tx:false,s:7,over_s9:0,swr:1});await rx;
 assert.deepEqual(samples,[]);
 assert.equal(els['rig-meter'].textContent,'7.0');
 assert.equal(els['voice-alc'].textContent,'—');
 assert.equal(els['voice-comp'].textContent,'—');
 const send=poll();assert.equal(requests.length,2);
 requests[1].resolve({source:'ci-v',tx:true,alc_pct:42,comp_db:6.5,swr:2.1});await send;
 assert.equal(els['rig-meter'].textContent,'—');
 assert.equal(els['voice-alc'].textContent,'42%');
 assert.equal(els['voice-comp'].textContent,'6.5 dB');
 assert.deepEqual(samples,[2.1]);
 const receive=poll();
 requests[2].resolve({source:'ci-v',tx:false,s:8,swr:1});await receive;
 assert.deepEqual(samples,[2.1]); // RX cannot replace or renew the genuine TX peak.
 const missed=poll();
 requests[3].resolve({source:'ci-v',tx:true,swr:null});await missed;
 assert.deepEqual(samples,[2.1]);
 assert.ok(html.includes('setInterval(pollMeter,RADIO_METER_POLL_MS)'));
});

test('ordinary rig status never supplies a native SWR sample',async()=>{
 const from=html.indexOf('let rigPollBusy=false;');
 const to=html.indexOf('async function updateSpectrum()',from);
 assert.ok(from>=0&&to>from);
 const samples=[];
 let response={available:true,source:'ci-v',swr:1};
 const ctx={live:{},performance:{now:()=>0},api:async()=>response,updateRigBar:()=>{},syncSwr:v=>samples.push(v)};
 const poll=runInNewContext(html.slice(from,to)+'\npollRig;',ctx);
 await poll();assert.deepEqual(samples,[]);
 response={available:true,source:'flrig',swr:2};await poll();
 assert.deepEqual(samples,[2]); // Other radio backends retain their existing behavior.
});

test('Noise S rolling 60 seconds excludes TX, expires samples, resets on receiver changes',()=>{
 const from=html.indexOf('const NOISE_S_WINDOW_MS=60000;');
 const to=html.indexOf('function paintRadioMeters(m){',from);
 const read=runInNewContext(html.slice(from,to)+'\nnoiseSReading;');

 const rx=s=>({tx:false,s,over_s9:0});
 assert.equal(read(rx(2),0,'a'),'2.0');
 for(let i=1;i<=40;i++)read(rx(i<=2?2:7),i*250,'a');
 assert.equal(read(rx(7),11000,'a'),'2.0');
 assert.equal(read({tx:true,s:0},12000,'a'),'2.0');
 assert.equal(read(rx(0),12250,'a'),'2.0');
 assert.equal(read(rx(7),60500,'a'),'7.0');
 assert.equal(read(rx(4),60750,'b'),'4.0');
 // Below the range of the radio's meter: not a measured zero.
 assert.equal(read(rx(0),60800,'z'),'<0.5');assert.equal(read(rx(.5),60850,'y'),'0.5');
 assert.equal(read({tx:true,s:0},61000,'c'),'—');
 assert.equal(read(rx(0),61250,'d'),'—');
 assert.equal(read({s:0},62000,'d'),'—');
 assert.equal(read({tx:false,s:9,over_s9:12},62500,'d'),'9.0 +12 dB');
 assert.equal(read(null,123000,'d'),'—');
});
