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

test('fast SWR queries start only on TX and do not overlap or cross RX transitions',async()=>{
 const from=html.indexOf('const SWR_TX_POLL_MS=250;');
 const to=html.indexOf('let meterPollBusy=false;',from);
 assert.ok(from>=0&&to>from);
 let requests=[],samples=[];
 const ctx={api:route=>new Promise(resolve=>requests.push({route,resolve})),
  syncSwr:value=>samples.push(value)};
 const {set,poll}=runInNewContext(html.slice(from,to)+'\n({set:setFastSwrTx,poll:pollFastSwr});',ctx);
 await poll();assert.equal(requests.length,0);
 set(true);assert.equal(requests.length,1);
 assert.equal(requests[0].route,'/api/rig/swr');
 await poll();assert.equal(requests.length,1);
 requests[0].resolve({swr:2.1});await new Promise(resolve=>setImmediate(resolve));
 assert.deepEqual(samples,[2.1]);
 const pending=poll();assert.equal(requests.length,2);
 set(false);requests[1].resolve({swr:4});await pending;
 assert.deepEqual(samples,[2.1]);
 await poll();assert.equal(requests.length,2);
 set(true);assert.equal(requests.length,3);
 requests[2].resolve({swr:null});await new Promise(resolve=>setImmediate(resolve));
 assert.deepEqual(samples,[2.1]);
 assert.ok(html.includes('setInterval(pollFastSwr,SWR_TX_POLL_MS)'));
 assert.ok(html.includes('setInterval(pollRig,1500)'));
});

test('RX S-meter and TX ALC/COMP use the same 250 ms target; meter queries never overlap',async()=>{
 const from=html.indexOf('const RADIO_METER_POLL_MS=250;');
 const to=html.indexOf('async function loadRadioOwner()',from);
 assert.ok(from>=0&&to>from);
 const els={'rig-meter':{},'voice-alc':{},'voice-comp':{}};
 const requests=[],tx=[];
 const ctx={api:route=>new Promise(resolve=>requests.push({route,resolve})),
  $:id=>els[id],setFastSwrTx:active=>tx.push(active)};
 const {poll,interval}=runInNewContext(html.slice(from,to)+'\n({poll:pollMeter,interval:RADIO_METER_POLL_MS});',ctx);
 assert.equal(interval,250);
 const rx=poll();
 await poll();assert.equal(requests.length,1);
 assert.equal(requests[0].route,'/api/rig/meter');
 requests[0].resolve({source:'ci-v',tx:false,s:7,over_s9:0});await rx;
 assert.equal(els['rig-meter'].textContent,'S7.0');
 assert.equal(els['voice-alc'].textContent,'—');
 assert.equal(els['voice-comp'].textContent,'—');
 const send=poll();assert.equal(requests.length,2);
 requests[1].resolve({source:'ci-v',tx:true,alc_pct:42,comp_db:6.5});await send;
 assert.equal(els['rig-meter'].textContent,'S: —');
 assert.equal(els['voice-alc'].textContent,'42%');
 assert.equal(els['voice-comp'].textContent,'6.5 dB');
 assert.deepEqual(tx,[false,true]);
 assert.ok(html.includes('setInterval(pollMeter,RADIO_METER_POLL_MS)'));
});
