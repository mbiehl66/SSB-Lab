// CW receive: bandwidth presets keep the note, and a slow server does not stop decoding.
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
    + part('function cwNoteHz(){', 'async function digitalLoad('), ctx);
  return {ctx, controls};
}

test('Narrowing from the full band centres on the received CW note', () => {
  const {ctx, controls} = presets({low:80, high:3000, peakHz:850});
  ctx.setDigitalBand(200);
  assert(controls.band_low.value < 850 && controls.band_high.value > 850);
  assert.equal(controls.band_high.value - controls.band_low.value, 200);
});
test('Without a clear note, narrowing centres on 700 Hz', () => {
  const {ctx, controls} = presets({low:80, high:3000});
  ctx.setDigitalBand(200);
  assert.deepEqual([controls.band_low.value, controls.band_high.value], [600, 800]);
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
