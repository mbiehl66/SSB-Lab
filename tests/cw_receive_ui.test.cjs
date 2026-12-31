// CW receive: bandwidth presets use the CW pitch, and a slow server does not stop decoding.
const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const path = require('node:path');

const source = readFileSync(path.join(__dirname, '..',
  'app/SSB_Speech_Lab_v4_2_0/ssb/digital/digital_ui.js'), 'utf8');
function part(from, to){
  const a = source.indexOf(from), b = source.indexOf(to, a);
  assert(a >= 0 && b > a, from + ' must be present');
  return source.slice(a, b);
}

function presets({low, high, mode = 'cw_deepcw_multi', peakHz = null}){
  const controls = {band_low:{value:low}, band_high:{value:high}, 'digital-mode':{value:mode}};
  const bin = 48000 / 8192;
  const ctx = {
    $:id => controls[id], Math, Number, Array, Float32Array,
    live:{playing:true, ctx:{sampleRate:48000}, analyser:{fftSize:8192, frequencyBinCount:4096,
      getFloatFrequencyData:out => {out.fill(-100); if(peakHz)out[Math.round(peakHz / bin)] = -50;}}},
    bandAround:(c, w) => [Math.round(c - w / 2), Math.round(c - w / 2) + w],
    updateControl(){}, syncBandCentre(){}, drawSpectrum(){},
  };
  runInNewContext(part('function builtInCwSelected()', 'async function checkCwReceive')
    + part('function setDigitalBand(', 'async function digitalLoad('), ctx);
  return {ctx, controls};
}

test('Narrowing from the full band uses 700 Hz and never moves to a stronger signal', () => {
  for(const peakHz of [null, 850, 1500]){
    const {ctx, controls} = presets({low:80, high:3000, peakHz});
    ctx.setDigitalBand(200);
    assert.deepEqual([controls.band_low.value, controls.band_high.value], [600, 800]);
  }
});
test('A filter that is already narrow, and other modes, keep their centre', () => {
  let p = presets({low:900, high:1400, peakHz:700});
  p.ctx.setDigitalBand(200);
  assert.deepEqual([p.controls.band_low.value, p.controls.band_high.value], [1050, 1250]);
  p = presets({low:80, high:3000, mode:'psk31', peakHz:700});
  p.ctx.setDigitalBand(200);
  assert.deepEqual([p.controls.band_low.value, p.controls.band_high.value], [1440, 1640]);
});

test('Blocks that arrive during a slow request are sent together, in order', async () => {
  const sent = [];
  let release;
  const ctx = {
    digitalFeedPumping:false, digitalFeedStarted:true, digitalFeedGeneration:1,
    digitalFeedQueue:['a'], digitalFeedInFlight:null, digitalFeedDetach(){}, $:() => ({}),
    Blob:class { constructor(parts){this.parts = [...parts];} },
    api:(url, method, body) => {
      sent.push(body.parts);
      return sent.length === 1 ? new Promise(resolve => {release = resolve;}) : Promise.resolve();
    },
  };
  runInNewContext(part('async function pumpDigitalFeed(', 'function digitalFeedAttach('), ctx);
  const done = ctx.pumpDigitalFeed(1);
  ctx.digitalFeedQueue.push('b', 'c', 'd');
  release();
  await done;
  assert.deepEqual(sent, [['a'], ['b', 'c', 'd']]);
});

test('The live decoder is not limited to the filter position at its start', () => {
  assert.match(part('async function digitalFeedStart(', 'function digitalFeedStop('),
    /\{\.\.\.digitalSettings\(\),lo:null,hi:null,stream:true\}/);
});

test('Unfinished CW text is shown dimmed, escaped and replaced, and is mirrored to remote pages', async () => {
  const replies = [
    {text:{entries:[], seq:0, pending:'C'}},
    {text:{entries:[{seq:1, text:'CQ'}], seq:1, pending:' <E'}},
    {text:{entries:[], seq:1, pending:''}},
  ];
  const pane = {}, controls = {'digital-text':pane, 'digital-mode':{value:'cw_deepcw'}, 'digital-freq':{}};
  let reply;
  const ctx = {$:id => controls[id] || {}, live:{}, CALL_RE:/VA3MQS/g, appMode:'digital',
    digitalTextRaw:'', digitalCursor:0, digitalFreqManual:true, digitalTxState(){}, checkCwReceive:async() => {},
    builtInCwSelected:() => true, api:async url => url.includes('/text') ? reply.text : {channels:reply.channels}};
  runInNewContext(part('let digitalChannels=', 'let digitalWpmTimer') + part('async function digitalPollText(', 'function digitalTxState('), ctx);
  const seen = [];
  for(reply of replies){ await ctx.digitalPollText(); seen.push(pane.innerHTML); }
  assert.deepEqual(seen, ['<span class="pending">C</span>', 'CQ<span class="pending"> &lt;E</span>', 'CQ']);
  controls['digital-mode'].value = 'cw_deepcw_multi';
  reply = {text:{entries:[], seq:1, pending:''}, channels:[{hz:700, text:'TEST', pending:' DE'}, {hz:900, text:'', pending:'K'}]};
  await ctx.digitalPollText();
  assert.equal(pane.innerHTML, '[700 Hz] TEST<span class="pending"> DE</span>\n[900 Hz] <span class="pending">K</span>');
  assert.equal(ctx.digitalTranscriptText(), '[700 Hz] TEST DE\n[900 Hz] K');
});
