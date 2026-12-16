const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');

const app = path.resolve(__dirname, '../app/SSB_Speech_Lab_v4_2_0');
const html = fs.readFileSync(path.join(app, 'ssb/interface/interface.html'), 'utf8');

test('automatic decoding follows AF and 12 kHz IF transitions', () => {
  let Decoder;
  const context = vm.createContext({
    sampleRate: 48000,
    AudioWorkletProcessor: class { constructor() { this.port = {postMessage() {}}; } },
    registerProcessor(_name, Processor) { Decoder = Processor; }
  });
  const worklet = fs.readFileSync(path.join(app, 'ssb/radio/ic7300/if_demod_worklet.js'), 'utf8');
  vm.runInContext(worklet, context);
  const decoder = new Decoder();
  const input = new Float32Array(128);
  const output = new Float32Array(128);
  let sample = 0;
  function play(frequency, seconds) {
    for (let block = 0; block < seconds * 48000 / input.length; block++) {
      for (let i = 0; i < input.length; i++) {
        input[i] = 0.1 * Math.sin(2 * Math.PI * frequency * sample++ / 48000);
      }
      decoder.process([[input]], [[output]]);
    }
    return Math.sqrt(output.reduce((sum, x) => sum + x * x, 0) / output.length);
  }
  assert(play(900, 1) > .04);
  assert.equal(decoder.detect.mode, 'af');
  assert(play(12900, 2) > .04);
  assert.equal(decoder.detect.mode, 'if');
  assert(play(900, 2) > .04);
  assert.equal(decoder.detect.mode, 'af');
  decoder.port.onmessage({data: {type: 'mode', mode: 'if'}});
  assert.equal(decoder.detect.mode, 'if');
  decoder.port.onmessage({data: {type: 'mode', mode: 'auto'}});
  play(0, 1);
  assert.equal(decoder.detect.mode, 'af');
});

test('SNR resolves known power ratios and bypass shares the input estimate', () => {
  const elements = new Map();
  const context = vm.createContext({
    performance,
    live: {afInputMeter: {db: -45}, afOutputMeter: {db: -35}},
    $(id) {
      if (!elements.has(id)) {
        elements.set(id, {value: 150, style: {}, dataset: {}, setAttribute() {}});
      }
      return elements.get(id);
    },
    processingHighHz: () => 3100,
    suppressionOn: () => false,
    afMeterDb: meter => meter.db,
    setLevelBar() {}
  });
  const functions = (start, end) => html.slice(html.indexOf(start), html.indexOf(end));
  vm.runInContext(functions('function snrState(', 'function estimateIfCarrier(') +
    functions('function showAfMeterPair(', 'function displaySpectrum('), context);
  const noise = Array(20).fill(1);
  assert.equal(context.estimateAfSnr(noise), null);
  assert.equal(context.estimateAfSnr([...noise, 2, 2, 2]), 0);
  assert(Math.abs(context.estimateAfSnr([...noise, 1.1, 1.1, 1.1]) + 10) < .001);
  for (let i = 0; i < 20; i++) context.showAfMeterPair();
  context.live.afInputMeter.db += 10 * Math.log10(2);
  for (let i = 0; i < 3; i++) context.showAfMeterPair();
  assert.equal(elements.get('input-snr-text').textContent, '0.0 dB');
  assert.equal(elements.get('snr-text').textContent, '0.0 dB');
});
