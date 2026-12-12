'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const [inputPath, outputPrefix] = process.argv.slice(2);
if (!inputPath || !outputPrefix) throw new Error('usage: run_worklet.js input.f32 output-prefix');
const source = fs.readFileSync(__dirname + '/live_worklet.js', 'utf8');
let Processor;
class BaseProcessor {
  constructor() { this.port = { onmessage: null, postMessage() {} }; }
}
vm.runInNewContext(source, {
  sampleRate: 48000,
  AudioWorkletProcessor: BaseProcessor,
  registerProcessor(_name, cls) { Processor = cls; }
});
if (!Processor) throw new Error('ssb-live-dsp processor was not registered');
const bytes = fs.readFileSync(inputPath);
if (bytes.byteLength % 4) throw new Error('float32 input length is not aligned');
const input = new Float32Array(bytes.buffer, bytes.byteOffset, bytes.byteLength / 4);
const N = 2048;
const delay = N;
const total = Math.ceil((input.length + delay) / 128) * 128;
function make(strength) {
  const node = new Processor();
  node.onMessage({type: 'mix', wet: 0.95});
  node.onMessage({type: 'parameters', params: {
    enable_blanker: false,
    blanker_mode: 'classic',
    enable_bandpass: false,
    enable_notch: false,
    enable_nr: true,
    enable_gate: false,
    fast_path: false,
    low_latency: false,
    adaptive_wide_noise: false,
    level_match: true,
    chain_order: ['spectral'],
    chain_enabled: {spectral: true, mask: false, multi: false},
    chain_strength: {spectral: strength, mask: 0, multi: 0}
  }});
  return node;
}
function run(node) {
  const extended = new Float32Array(total);
  for (let start = 0; start < total; start += 128) {
    const inputChunk = new Float32Array(128);
    const end = Math.min(input.length, start + 128);
    if (start < end) inputChunk.set(input.subarray(start, end));
    const processed = new Float32Array(128);
    const reference = new Float32Array(128);
    node.process([[inputChunk]], [[processed, reference]]);
    extended.set(processed, start);
  }
  return extended.slice(delay, delay + input.length);
}
const dial15 = [0.95, 0.93214, 0.91429, 0.9, 0.9, 0.9, 0.85, 0.725, 0.6, 0.50714, 0.43571, 0.36429, 0.30714, 0.25357, 0.2];
function strengthForLevel(level) {
  const pos = (level - 1) * 14 / 9;
  const lo = Math.floor(pos), hi = Math.min(14, lo + 1), frac = pos - lo;
  const alpha = dial15[lo] * (1 - frac) + dial15[hi] * frac;
  const calibrated = (1 - alpha) / 0.8, position = (level - 1) / 9;
  return Math.max(0, Math.min(1, 0.8 * calibrated + 0.2 * position));
}
const levels = Object.fromEntries(Array.from({length: 10}, (_, i) => [i + 1, strengthForLevel(i + 1)]));
for (const [level, strength] of Object.entries(levels)) {
  const output = run(make(strength));
  const path = `${outputPrefix}.level${level}.f32`;
  fs.writeFileSync(path, Buffer.from(output.buffer, output.byteOffset, output.byteLength));
}
console.log(JSON.stringify({input_samples: input.length, delay_samples_removed: delay, strengths: levels}));
