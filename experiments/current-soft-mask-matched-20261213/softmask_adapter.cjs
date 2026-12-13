'use strict';
const fs = require('node:fs');
const vm = require('node:vm');

const [mode, inputPath, outputPath] = process.argv.slice(2);
if (!['softmask-l3', 'prior-startup', 'prior-compound-l4'].includes(mode)) {
  throw new Error(`Unknown mode: ${mode}`);
}
const source = fs.readFileSync('workbench/workbench/live_current.js', 'utf8');
let Processor;
vm.runInNewContext(source, {
  sampleRate: 48000,
  AudioWorkletProcessor: class {
    constructor() { this.port = { postMessage() {} }; }
  },
  registerProcessor(name, cls) { Processor = cls; },
});
if (!Processor) throw new Error('ssb-live-dsp processor was not registered');

const node = new Processor();
const common = {
  enable_blanker: false,
  enable_bandpass: false,
  enable_notch: false,
  enable_nr: true,
  enable_gate: false,
  adaptive_wide_noise: false,
  fast_path: false,
  low_latency: false,
};
let stage;
if (mode === 'softmask-l3') {
  stage = {
    chain_order: ['spectral'],
    chain_enabled: { spectral: true, mask: false, multi: false },
    chain_strength: { spectral: 0.14444444444444443, mask: 0, multi: 0 },
  };
} else if (mode === 'prior-startup') {
  stage = {
    chain_order: ['mask', 'spectral', 'multi'],
    chain_enabled: { spectral: true, mask: false, multi: false },
    chain_strength: { spectral: 0.30, mask: 0.30, multi: 0.30 },
  };
} else {
  // v4.6.01 suppression-ladder level 4: Wiener .10, mask .25, spectral .50.
  stage = {
    chain_order: ['mask', 'spectral', 'multi'],
    chain_enabled: { spectral: true, mask: true, multi: true },
    chain_strength: { spectral: 0.50, mask: 0.25, multi: 0.10 },
  };
}
node.onMessage({ type: 'parameters', params: { ...common, ...stage } });

const sourceBytes = fs.readFileSync(inputPath);
if (sourceBytes.byteLength % 4) throw new Error('Input is not float32 data');
const input = new Float32Array(sourceBytes.buffer, sourceBytes.byteOffset, sourceBytes.byteLength / 4);
const N = node.N;
const delay = N - 1;
const paddedInputLength = Math.ceil((input.length + N) / 128) * 128;
const output = new Float32Array(paddedInputLength);
for (let start = 0; start < paddedInputLength; start += 128) {
  const block = new Float32Array(128);
  if (start < input.length) block.set(input.subarray(start, Math.min(start + 128, input.length)));
  const out = new Float32Array(128);
  node.process([[block]], [[out]]);
  output.set(out, start);
}
const aligned = new Float32Array(input.length);
aligned.set(output.subarray(delay, delay + input.length));
fs.writeFileSync(outputPath, Buffer.from(aligned.buffer));
process.stdout.write(JSON.stringify({ mode, input_samples: input.length, output_samples: aligned.length, frame_size: N, delay_compensated_samples: delay }) + '\n');
