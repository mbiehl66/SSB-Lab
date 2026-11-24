// SPDX-License-Identifier: GPL-3.0-or-later
// Upstream: radiom (https://github.com/thepacket/radiom); Olivia algorithm derived from fldigi/Jalocha.
// olivia.mjs - Olivia MFSK decoder in pure JavaScript (no dependencies, Node or browser).
//
// A port of Pawel Jalocha's MFSK/Olivia receiver (pj_mfsk.h, pj_fft.h, pj_fht.h, pj_lowpass3.h) as
// maintained inside fldigi. Signal chain:
//
//   resampler -> InputProcessor (spectral equalizer / interference limiter)
//   -> Demodulator (overlapped FFT slices, tone energies, soft bits)
//   -> bank of soft Walsh-Hadamard FEC decoders (one per block-phase x frequency-offset hypothesis)
//   -> synchronizer (best block phase / frequency offset) -> output gate -> characters
//
// With the output gate disabled (minConfidence: 0, syncThreshold: 0) and 8 kHz input it reproduces the
// original C++ receiver character-for-character (verified against the Jalocha code vendored in
// radiom/decoders/olivia-fldigi).  Deliberate differences from the original:
//   * a proper streaming resampler for any input rate (the original RateConverter only supports
//     output rate >= input rate, so it cannot do 12 kHz -> 8 kHz);
//   * a per-block confidence gate (minConfidence) instead of fldigi's squelch, which is off in radiom's
//     build and otherwise sits right on the noise floor of its own statistic;
//   * the sync S/N noise term uses the best-offset element of the current row (the original reads one
//     element past the end of its row, which is out of bounds for one block phase);
//   * reverse (inverted-sideband) mode has a centred tuning window (the original's is lopsided).
//
// License: GPL-3.0-or-later (derived from fldigi / Jalocha's Olivia code).
//
// Usage:
//   import { OliviaDecoder } from './olivia.mjs';
//   const dec = new OliviaDecoder({ tones: 32, bandwidth: 1000, carrier: 1500, inputRate: 12000 });
//   const text = dec.process(int16Chunk);     // newly decoded characters (may be '')
//   dec.freqOffsetHz; dec.snr;                // status of the current sync lock
//
// `carrier` is the CENTRE audio frequency of the Olivia signal in Hz.

const SYMBOL_FREQ_SHAPE = [1.0, 1.0]; // raised-cosine symbol shape (MFSK_SymbolFreqShape)

const exp2 = (x) => 2 ** x;
const log2i = (x) => { let y = 0; while (x > 1) { x = Math.floor(x / 2); y++; } return y; };
const fround = Math.fround;

// Per-block confidence gate defaults, indexed by bits per symbol (tones = 2^B).
// Confidence = mean |FHT peak| / rms of the other bins for one decoded FEC block. Pure-noise blocks
// are heavier-tailed for small B (fewer characters averaged); values sit just above the noise maxima
// measured over 15 minutes of white noise.
const AUTO_MIN_CONFIDENCE = { 1: 8.0, 2: 5.0, 3: 4.4, 4: 4.1, 5: 3.9, 6: 3.7, 7: 3.6, 8: 3.5 };

// Olivia scrambling code (64 bit). Precompute as a 0/1 table indexed by code bit.
const SCRAMBLING_OLIVIA = 0xE257E6D0291574ECn;
const SCR_TABLE = (() => {
  const t = new Uint8Array(64);
  for (let i = 0; i < 64; i++) t[i] = Number((SCRAMBLING_OLIVIA >> BigInt(i)) & 1n);
  return t;
})();

function binaryFromGray(g) {
  g ^= g >> 4; g ^= g >> 2; g ^= g >> 1;
  return g & 0xff;
}

// ---------------------------------------------------------------------------
// Radix-2 complex FFT (same structure/twiddles as pj_fft.h r2FFT)

class R2FFT {
  constructor(size) {
    if (size < 4 || (size & (size - 1)) !== 0) throw new Error('FFT size must be a power of 2 >= 4');
    const N = (this.size = size);
    this.twRe = new Float64Array(N);
    this.twIm = new Float64Array(N);
    const N4 = N / 4;
    for (let i = 0; i < N4; i++) {
      const ph = (2 * Math.PI * i) / N;
      this.twRe[i] = Math.cos(ph);
      this.twIm[i] = Math.sin(ph);
    }
    for (let i = N4; i < N; i++) {
      this.twRe[i] = -this.twIm[i - N4];
      this.twIm[i] = this.twRe[i - N4];
    }
    this.rev = new Uint32Array(N);
    for (let idx = 0; idx < N; idx++) {
      let ridx = 0;
      for (let mask = N >> 1, rmask = 1; mask; mask >>= 1, rmask <<= 1) if (idx & mask) ridx |= rmask;
      this.rev[idx] = ridx;
    }
  }

  // forward FFT in place (includes bit-reversal unscrambling)
  process(re, im) {
    const N = this.size, rev = this.rev;
    for (let i = 0; i < N; i++) {
      const r = rev[i];
      if (r > i) {
        let t = re[i]; re[i] = re[r]; re[r] = t;
        t = im[i]; im[i] = im[r]; im[r] = t;
      }
    }
    const twRe = this.twRe, twIm = this.twIm;
    const size2 = N >> 1;
    for (let bf = 0; bf < N; bf += 2) {
      const xr = re[bf + 1], xi = im[bf + 1];
      re[bf + 1] = re[bf] - xr; im[bf + 1] = im[bf] - xi;
      re[bf] += xr; im[bf] += xi;
    }
    for (let groups = size2 >> 1, groupSize2 = 2; groups; groups >>= 1, groupSize2 <<= 1) {
      for (let group = 0, bf = 0; group < groups; group++, bf += groupSize2) {
        for (let tw = 0; tw < size2; tw += groups, bf++) {
          const b1 = bf + groupSize2;
          const wr = twRe[tw], wi = twIm[tw];
          const x1r = re[b1], x1i = im[b1];
          const wRe = x1r * wr + x1i * wi;
          const wIm = (-x1r * wi) + x1i * wr;
          re[b1] = re[bf] - wRe; im[b1] = im[bf] - wIm;
          re[bf] = re[bf] + wRe; im[bf] = im[bf] + wIm;
        }
      }
    }
  }

  // split the FFT of (real A + i*real B) into two half-length spectra
  separTwoReals(bRe, bIm, o0Re, o0Im, o1Re, o1Im) {
    const N = this.size, half = N >> 1;
    o0Re[0] = bRe[0];
    o1Re[0] = bIm[0];
    for (let i = 1; i < half; i++) {
      o0Re[i] = bRe[i] + bRe[N - i];
      o0Im[i] = bIm[i] - bIm[N - i];
      o1Re[i] = bIm[i] + bIm[N - i];
      o1Im[i] = (-bRe[i]) + bRe[N - i];
    }
    o0Im[0] = bRe[half];
    o1Im[0] = bIm[half];
  }

  // inverse of separTwoReals (also negates/scales so a forward FFT acts as the inverse)
  joinTwoReals(i0Re, i0Im, i1Re, i1Im, bRe, bIm) {
    const N = this.size, half = N >> 1;
    bRe[0] = 2 * i0Re[0];
    bIm[0] = 2 * i1Re[0];
    for (let i = 1; i < half; i++) {
      bRe[i] = i0Re[i] + i1Im[i];
      bIm[i] = (-i0Im[i]) + i1Re[i];
      bRe[N - i] = i0Re[i] - i1Im[i];
      bIm[N - i] = i0Im[i] + i1Re[i];
    }
    bRe[half] = 2 * i0Im[0];
    bIm[half] = 2 * i1Im[0];
  }
}

// Fast Hadamard Transform, in place
function FHT(d, len) {
  for (let step = 1; step < len; step *= 2) {
    for (let p = 0; p < len; p += 2 * step) {
      for (let q = p; q - p < step; q++) {
        const b1 = d[q], b2 = d[q + step];
        d[q] = b2 + b1;
        d[q + step] = b2 - b1;
      }
    }
  }
}

// ---------------------------------------------------------------------------
// Rate converter: windowed-sinc interpolator (pj_mfsk.h RateConverter)

class RateConverter {
  constructor(outputRate) {
    this.tapLen = 16;
    this.overSampling = 16;
    const upperFreq = 3.0 / 8;
    this.filterLen = this.tapLen * this.overSampling;
    this.shape = new Float64Array(this.filterLen);
    for (let i = 0; i < this.filterLen; i++) {
      let phase = (Math.PI * (2 * i - this.filterLen)) / this.filterLen;
      const win = 0.35875 + 0.48829 * Math.cos(phase) + 0.14128 * Math.cos(2 * phase) + 0.01168 * Math.cos(3 * phase);
      let filt = 1.0;
      if (phase !== 0) {
        phase *= upperFreq * this.tapLen;
        filt = Math.sin(phase) / phase;
      }
      this.shape[i] = win * filt;
    }
    this.tap = new Float64Array(this.tapLen);
    this.wrap = this.tapLen - 1;
    this.outputRate = outputRate;
    this.reset();
  }

  reset() {
    this.tap.fill(0);
    this.tapPtr = 0;
    this.outputTime = 0;
    this.outputPeriod = this.overSampling / this.outputRate;
    this.outputBefore = 0;
    this.outputAfter = 0;
    this.outputPtr = 0;
  }

  _convolute(shift) {
    let sum = 0;
    shift = (this.overSampling - 1) - shift;
    let idx = this.tapPtr;
    for (; shift < this.filterLen; shift += this.overSampling) {
      sum += this.tap[idx] * this.shape[shift];
      idx = (idx + 1) & this.wrap;
    }
    return sum;
  }

  // returns number of output samples written
  process(input, inputLen, output) {
    const OS = this.overSampling;
    let outLen = 0, inPos = 0;
    for (;;) {
      if (this.outputPtr) {
        let idx = Math.floor(this.outputTime) + 1;
        if (idx >= OS) {
          if (inputLen === 0) break;
          this.tap[this.tapPtr] = input[inPos++];
          this.tapPtr = (this.tapPtr + 1) & this.wrap;
          inputLen--;
          idx -= OS;
          this.outputTime -= OS;
        }
        this.outputAfter = this._convolute(idx);
        const weight = idx - this.outputTime;
        output[outLen++] = weight * this.outputBefore + (1.0 - weight) * this.outputAfter;
        this.outputPtr = 0;
      } else {
        let idx = Math.floor(this.outputTime + this.outputPeriod);
        if (idx >= OS) {
          if (inputLen === 0) break;
          this.tap[this.tapPtr] = input[inPos++];
          this.tapPtr = (this.tapPtr + 1) & this.wrap;
          inputLen--;
          idx -= OS;
          this.outputTime -= OS;
        }
        this.outputBefore = this._convolute(idx);
        this.outputTime += this.outputPeriod;
        this.outputPtr = 1;
      }
    }
    return outLen;
  }
}


// ---------------------------------------------------------------------------
// Streaming windowed-sinc resampler to the 8 kHz internal rate (any input rate).
// (Jalocha's RateConverter above only supports output rate >= input rate, so it cannot be used
//  for e.g. 12 kHz -> 8 kHz; it is kept for bit-level comparison against the original at 8 kHz.)

export class Resampler {
  constructor(inRate, outRate = 8000) {
    this.step = inRate / outRate;                      // input samples per output sample
    const down = Math.max(1, this.step);
    const A = (this.A = Math.ceil(24 * down));         // kernel half-width in input samples
    const fc = 0.5 * Math.min(1, outRate / inRate) * 0.9; // cutoff in cycles/input-sample (3.6 kHz @ 8 kHz out)
    const Q = (this.Q = 64);                           // table sub-sample resolution
    const n = 2 * A * Q + 2;
    this.table = new Float64Array(n);
    let dc = 0;
    for (let i = 0; i < n; i++) {
      const x = i / Q - A;
      const u = 2 * fc * x;
      const sinc = u === 0 ? 1 : Math.sin(Math.PI * u) / (Math.PI * u);
      const t = x / A;
      const w = Math.abs(t) <= 1
        ? 0.35875 + 0.48829 * Math.cos(Math.PI * t) + 0.14128 * Math.cos(2 * Math.PI * t) + 0.01168 * Math.cos(3 * Math.PI * t)
        : 0;
      this.table[i] = 2 * fc * sinc * w;
    }
    // normalise to unity gain at DC
    for (let k = -A; k <= A; k++) dc += this.table[(k + A) * Q];
    for (let i = 0; i < n; i++) this.table[i] /= dc;
    this.reset();
  }

  reset() {
    this.hist = new Float64Array(4096);
    this.base = 0;      // absolute index of hist[0]
    this.len = 0;
    this.next = 0;      // absolute position (input-sample units) of the next output sample
  }

  // consume `n` input samples, append resampled output (8 kHz) to `out` (Float64Array, returns count)
  process(x, n, out) {
    if (this.len + n > this.hist.length) {
      const nh = new Float64Array(Math.max(this.hist.length * 2, this.len + n));
      nh.set(this.hist.subarray(0, this.len));
      this.hist = nh;
    }
    this.hist.set(x.length === n ? x : x.subarray(0, n), this.len);
    this.len += n;
    const A = this.A, Q = this.Q, table = this.table, hist = this.hist;
    let outLen = 0;
    const last = this.base + this.len - 1;
    for (;;) {
      const c = this.next;
      const kmax = Math.floor(c + A);
      if (kmax > last) break;
      let kmin = Math.ceil(c - A);
      let sum = 0;
      for (let k = kmin; k <= kmax; k++) {
        if (k < this.base) continue;               // before start of stream (or already dropped): zero
        const pos = (c - k + A) * Q;
        const i0 = pos | 0, fr = pos - i0;
        sum += hist[k - this.base] * (table[i0] + fr * (table[i0 + 1] - table[i0]));
      }
      out[outLen++] = sum;
      this.next += this.step;
    }
    // drop history we no longer need
    const keepFrom = Math.floor(this.next - A) - 1;
    if (keepFrom > this.base) {
      const drop = Math.min(keepFrom - this.base, this.len);
      hist.copyWithin(0, drop, this.len);
      this.base += drop; this.len -= drop;
    }
    return outLen;
  }
}

// ---------------------------------------------------------------------------
// Input processor: spectral equalizer / interference limiter

class InputProcessor {
  constructor(windowLen) {
    const W = (this.windowLen = windowLen);
    this.wrapMask = W - 1;
    this.inpTap = new Float64Array(W); this.inpPtr = 0;
    this.outTap = new Float64Array(W); this.outPtr = 0;
    this.fft = new R2FFT(W);
    this.fftRe = new Float64Array(W);
    this.fftIm = new Float64Array(W);
    this.sliceSepar = W >> 1;
    const shapeScale = 2.0 / W;
    this.window = new Float64Array(W);
    for (let i = 0; i < W; i++) this.window[i] = shapeScale * Math.sqrt(1.0 - this.fft.twRe[i]);
    this.spectraLen = W >> 1;
    this.s0Re = new Float64Array(this.spectraLen); this.s0Im = new Float64Array(this.spectraLen);
    this.s1Re = new Float64Array(this.spectraLen); this.s1Im = new Float64Array(this.spectraLen);
    this.output = new Float64Array(W);
    this.energy = new Float64Array(this.spectraLen);
    // box filter (running sum)
    this.fTap = new Float64Array(Math.max(16, W >> 4));
    this.fLen = 0; this.fPtr = 0; this.fOut = 0;
  }

  reset() {
    this.inpTap.fill(0); this.inpPtr = 0;
    this.outTap.fill(0); this.outPtr = 0;
  }

  _filterSet(len) {
    if (this.fTap.length < len) this.fTap = new Float64Array(len);
    this.fTap.fill(0, 0, len);
    this.fLen = len; this.fPtr = 0; this.fOut = 0;
  }

  _filterProc(x) {
    this.fOut -= this.fTap[this.fPtr];
    this.fOut += x;
    this.fTap[this.fPtr] = x;
    this.fPtr++;
    if (this.fPtr >= this.fLen) this.fPtr -= this.fLen;
  }

  _limitSpectraPeaks(sRe, sIm, len, threshold) {
    this._filterSet(len);
    const energy = this.energy;
    const maxFreq = 3 * Math.floor(this.spectraLen / 4);
    let freq = 0;
    for (; freq < len; freq++) this._filterProc(energy[freq]);
    for (let idx = Math.floor(len / 2); freq < maxFreq; freq++, idx++) {
      this._filterProc(energy[freq]);
      const signal = energy[idx];
      const limit = (this.fOut / len) * threshold;
      if (signal > limit) {
        const s = Math.sqrt(limit / signal);
        sRe[idx] *= s; sIm[idx] *= s;
        energy[idx] = limit;
      }
    }
  }

  _averageEnergy(len) {
    this._filterSet(len);
    const energy = this.energy;
    const maxFreq = 3 * Math.floor(this.spectraLen / 4);
    const scale = 1.0 / len;
    const len2 = Math.floor(len / 2);
    let idx, freq = 0;
    for (; freq < len; freq++) this._filterProc(energy[freq]);
    for (idx = 0; idx < len2; idx++) energy[idx] = this.fOut * scale;
    for (; freq < maxFreq; freq++, idx++) {
      this._filterProc(energy[freq]);
      energy[idx] = this.fOut * scale;
    }
    for (; idx < this.spectraLen; idx++) energy[idx] = this.fOut * scale;
  }

  _processSpectra(sRe, sIm) {
    const n = this.spectraLen, W = this.windowLen, energy = this.energy;
    for (let f = 0; f < n; f++) energy[f] = sRe[f] * sRe[f] + sIm[f] * sIm[f];
    const l64 = Math.floor(W / 64);
    this._limitSpectraPeaks(sRe, sIm, l64, 4.0);
    this._limitSpectraPeaks(sRe, sIm, l64, 4.0);
    this._limitSpectraPeaks(sRe, sIm, l64, 4.0);
    this._averageEnergy(Math.floor(W / 96));
    this._averageEnergy(l64);
    for (let f = 0; f < n; f++) {
      let corr = energy[f];
      if (corr <= 0) continue;
      corr = 1.0 / Math.sqrt(corr);
      sRe[f] *= corr; sIm[f] *= corr;
    }
  }

  _limitOutputPeaks(threshold) {
    const out = this.output, W = this.windowLen;
    let rms = 0;
    for (let i = 0; i < W; i++) rms += out[i] * out[i];
    rms = Math.sqrt(rms / W);
    const limit = rms * threshold;
    for (let i = 0; i < W; i++) {
      const s = out[i];
      if (s > limit) out[i] = limit;
      else if (s < -limit) out[i] = -limit;
    }
  }

  // consumes windowLen samples from inp[off..], leaves windowLen samples in this.output
  process(inp, off) {
    const W = this.windowLen, wrap = this.wrapMask, sep = this.sliceSepar;
    const win = this.window, tap = this.inpTap, fRe = this.fftRe, fIm = this.fftIm;

    let p = this.inpPtr;
    for (let i = 0; i < sep; i++) { tap[p] = inp[off + i]; p = (p + 1) & wrap; }
    for (let t = 0; t < W; t++) { fRe[t] = tap[p] * win[t]; p = (p + 1) & wrap; }
    for (let i = 0; i < sep; i++) { tap[p] = inp[off + sep + i]; p = (p + 1) & wrap; }
    for (let t = 0; t < W; t++) { fIm[t] = tap[p] * win[t]; p = (p + 1) & wrap; }
    this.inpPtr = p;

    this.fft.process(fRe, fIm);
    this.fft.separTwoReals(fRe, fIm, this.s0Re, this.s0Im, this.s1Re, this.s1Im);
    this._processSpectra(this.s0Re, this.s0Im);
    this._processSpectra(this.s1Re, this.s1Im);
    this.fft.joinTwoReals(this.s0Re, this.s0Im, this.s1Re, this.s1Im, fRe, fIm);
    this.fft.process(fRe, fIm);

    const out = this.output, otap = this.outTap;
    let q = this.outPtr;
    for (let t = 0; t < W; t++) { otap[q] += fRe[t] * win[t]; q = (q + 1) & wrap; }
    for (let i = 0; i < sep; i++) { out[i] = otap[q]; otap[q] = 0; q = (q + 1) & wrap; }
    for (let t = 0; t < W; t++) { otap[q] += fIm[t] * win[t]; q = (q + 1) & wrap; }
    for (let i = 0; i < sep; i++) { out[sep + i] = otap[q]; otap[q] = 0; q = (q + 1) & wrap; }
    this.outPtr = q;

    this._limitOutputPeaks(2.5);
    this._limitOutputPeaks(2.5);
  }
}

// ---------------------------------------------------------------------------
// FFT demodulator: two overlapped FFT slices per symbol, tone energies, soft bits

class Demodulator {
  constructor(symbolLen, firstCarrier, bitsPerSymbol, decodeMargin, reverse) {
    this.symbolLen = symbolLen;
    this.bitsPerSymbol = bitsPerSymbol;
    this.carriers = exp2(bitsPerSymbol);
    this.carrierSepar = 2;
    this.firstCarrier = firstCarrier;
    this.reverse = reverse ? 1 : 0;
    this.wrapMask = symbolLen - 1;
    this.fft = new R2FFT(symbolLen);
    this.fftRe = new Float64Array(symbolLen);
    this.fftIm = new Float64Array(symbolLen);
    this.symbolSepar = symbolLen >> 1;
    this.symbolSepar2 = this.symbolSepar >> 1;
    this.inpTap = new Float64Array(symbolLen); this.inpPtr = 0;

    const shapeScale = 1.0 / symbolLen;
    this.shape = new Float64Array(symbolLen);
    this.shape.fill(SYMBOL_FREQ_SHAPE[0]);
    for (let f = 1; f < SYMBOL_FREQ_SHAPE.length; f++) {
      let ampl = SYMBOL_FREQ_SHAPE[f];
      if (f & 1) ampl = -ampl;
      let phase = 0;
      for (let t = 0; t < symbolLen; t++) {
        this.shape[t] += ampl * this.fft.twRe[phase];
        phase += f; if (phase >= symbolLen) phase -= symbolLen;
      }
    }
    for (let t = 0; t < symbolLen; t++) this.shape[t] *= shapeScale;

    this.spectraLen = symbolLen >> 1;
    this.s0Re = new Float64Array(this.spectraLen); this.s0Im = new Float64Array(this.spectraLen);
    this.s1Re = new Float64Array(this.spectraLen); this.s1Im = new Float64Array(this.spectraLen);

    this.decodeMargin = decodeMargin > firstCarrier ? firstCarrier : decodeMargin;
    this.decodeWidth = (this.carriers * this.carrierSepar - 1) + 2 * this.decodeMargin;
    this.energy = [new Float64Array(this.decodeWidth), new Float64Array(this.decodeWidth)];

    // soft-decode tables: sign of each bit for each tone (after gray decode)
    const B = bitsPerSymbol;
    this.sign = new Float64Array(this.carriers * B);
    for (let i = 0; i < this.carriers; i++) {
      const sym = binaryFromGray(i);
      for (let b = 0; b < B; b++) this.sign[i * B + b] = (sym >> b) & 1 ? -1 : 1;
    }
  }

  reset() { this.inpTap.fill(0); this.inpPtr = 0; }

  // consumes symbolSepar samples from inp[off..]
  process(inp, off) {
    const L = this.symbolLen, wrap = this.wrapMask;
    const tap = this.inpTap, shape = this.shape, fRe = this.fftRe, fIm = this.fftIm;
    let p = this.inpPtr, i = 0;
    for (; i < this.symbolSepar2; i++) { tap[p] = inp[off + i]; p = (p + 1) & wrap; }
    for (let t = 0; t < L; t++) { fRe[t] = tap[p] * shape[t]; p = (p + 1) & wrap; }
    for (; i < this.symbolSepar; i++) { tap[p] = inp[off + i]; p = (p + 1) & wrap; }
    for (let t = 0; t < L; t++) { fIm[t] = tap[p] * shape[t]; p = (p + 1) & wrap; }
    this.inpPtr = p;

    this.fft.process(fRe, fIm);
    this.fft.separTwoReals(fRe, fIm, this.s0Re, this.s0Im, this.s1Re, this.s1Im);

    const e0 = this.energy[0], e1 = this.energy[1], dw = this.decodeWidth;
    const a0r = this.s0Re, a0i = this.s0Im, a1r = this.s1Re, a1i = this.s1Im;
    if (this.reverse) {
      // mirrored: tone k sits at FirstCarrier - 2k (highest tone first)
      let f = this.firstCarrier + this.decodeMargin;
      for (let k = 0; k < dw; k++, f--) {
        e0[k] = a0r[f] * a0r[f] + a0i[f] * a0i[f];
        e1[k] = a1r[f] * a1r[f] + a1i[f] * a1i[f];
      }
    } else {
      let f = this.firstCarrier - this.decodeMargin;
      for (let k = 0; k < dw; k++, f++) {
        e0[k] = a0r[f] * a0r[f] + a0i[f] * a0i[f];
        e1[k] = a1r[f] * a1r[f] + a1i[f] * a1i[f];
      }
    }
  }

  // soft bit estimates in [-1,1] for each bit of the symbol
  softDecode(symbol, slice, freqOffset) {
    const B = this.bitsPerSymbol, en = this.energy[slice], sign = this.sign;
    for (let b = 0; b < B; b++) symbol[b] = 0;
    let base = this.decodeMargin + freqOffset;
    let total = 0;
    for (let i = 0; i < this.carriers; i++, base += this.carrierSepar) {
      let e = en[base];
      e *= e;
      total += e;
      const o = i * B;
      for (let b = 0; b < B; b++) symbol[b] += sign[o + b] * e;
    }
    if (total > 0) for (let b = 0; b < B; b++) symbol[b] /= total;
  }
}

// ---------------------------------------------------------------------------
// Soft FEC decoder: one per (time-slice, frequency-offset) hypothesis

class SoftDecoder {
  constructor(bitsPerSymbol) {
    this.bitsPerSymbol = bitsPerSymbol;
    this.bitsPerCharacter = 7;
    this.symbolsPerBlock = exp2(this.bitsPerCharacter - 1);   // 64
    this.inputBufferLen = this.symbolsPerBlock * bitsPerSymbol;
    this.inputBuffer = new Float64Array(this.inputBufferLen);
    this.fht = new Float64Array(this.symbolsPerBlock);
    this.outputBlock = new Uint8Array(bitsPerSymbol);
    this.inputPtr = 0;
    this.signal = 0;        // float32 in the original
    this.noiseEnergy = 0;   // float32 in the original
  }

  reset() { this.inputBuffer.fill(0); this.inputPtr = 0; }

  input(symbol) {
    const B = this.bitsPerSymbol;
    let p = this.inputPtr;
    for (let b = 0; b < B; b++) this.inputBuffer[p++] = symbol[b];
    if (p >= this.inputBufferLen) p -= this.inputBufferLen;
    this.inputPtr = p;
  }

  _decodeCharacter(freqBit) {
    const B = this.bitsPerSymbol, SPB = this.symbolsPerBlock, buf = this.inputBuffer, fht = this.fht;
    let ptr = this.inputPtr, rotate = freqBit;
    const codeWrap = SPB - 1;
    let codeBit = (freqBit * 13) & codeWrap;
    for (let t = 0; t < SPB; t++) {
      let bit = buf[ptr + rotate];
      if (SCR_TABLE[codeBit]) bit = -bit;
      fht[t] = bit;
      codeBit = (codeBit + 1) & codeWrap;
      rotate++; if (rotate >= B) rotate -= B;
      ptr += B; if (ptr >= this.inputBufferLen) ptr -= this.inputBufferLen;
    }
    FHT(fht, SPB);
    let peak = 0, peakPos = 0, sqrSum = 0;
    for (let t = 0; t < SPB; t++) {
      const s = fht[t];
      sqrSum += s * s;
      if (Math.abs(s) > Math.abs(peak)) { peak = s; peakPos = t; }
    }
    let ch = peakPos;
    if (peak < 0) ch += SPB;
    sqrSum -= peak * peak;
    this.outputBlock[freqBit] = ch & 0xff;
    this.noiseEnergy = fround(this.noiseEnergy + fround(fround(sqrSum) / (SPB - 1)));
    this.signal = fround(this.signal + Math.abs(peak));
  }

  process() {
    const B = this.bitsPerSymbol;
    this.signal = 0;
    this.noiseEnergy = 0;
    for (let b = 0; b < B; b++) this._decodeCharacter(b);
    this.signal = fround(this.signal / B);
    this.noiseEnergy = fround(this.noiseEnergy / B);
  }
}

// ---------------------------------------------------------------------------
// Receiver: sync search over block phase x frequency offset

class MFSKReceiver {
  constructor(o) {
    this.tones = o.tones;
    this.bandwidth = o.bandwidth;
    this.syncMargin = o.syncMargin;
    this.syncIntegLen = o.syncIntegLen;
    this.syncThreshold = o.syncThreshold;            // gate-open level
    this.syncHold = Math.min(o.syncHold ?? o.syncThreshold, o.syncThreshold); // keep-open level
    this.closeAfter = o.closeAfter ?? 1;             // consecutive misses before the gate closes
    this.minConfidence = o.minConfidence ?? 0;       // per-block confidence gate (0 = off, 'auto' resolved by caller)
    this.sampleRate = 8000;
    this.inputSampleRate = o.inputSampleRate;
    this.firstCarrierMultiplier = o.firstCarrierMultiplier;
    this.reverse = o.reverse ? 1 : 0;
    this.legacyConverter = !!o.legacyConverter;
    this._preset();
    this.reset();
  }

  _preset() {
    if (this.tones < 2) this.tones = 2; else if (this.tones > 256) this.tones = 256;
    if (this.bandwidth < 125) this.bandwidth = 125; else if (this.bandwidth > 2000) this.bandwidth = 2000;
    if (this.syncMargin < 2) this.syncMargin = 2;
    if (this.syncIntegLen < 2) this.syncIntegLen = 2;

    const B = (this.bitsPerSymbol = log2i(this.tones));
    this.tones = exp2(B);
    if (this.inputSampleRate === 8000) {
      // 8 kHz: identity, or Jalocha's original converter (a ~3 kHz low-pass) when legacyConverter is set
      this.converter = this.legacyConverter ? new RateConverter(1.0) : null;
    } else {
      this.converter = new Resampler(this.inputSampleRate, this.sampleRate);
    }

    const bwUnits = log2i(Math.floor(this.bandwidth / 125));
    const symbolLen = exp2(B + 7 - bwUnits);
    this.bandwidth = exp2(bwUnits) * 125;
    const firstCarrier = Math.trunc(Math.floor(symbolLen / 16) * this.firstCarrierMultiplier) + 1;
    if (!(firstCarrier > 1)) throw new Error('carrier frequency too low for this mode/bandwidth');
    this.demod = new Demodulator(symbolLen, firstCarrier, B, this.syncMargin, this.reverse);
    this.syncMargin = this.demod.decodeMargin;
    const topBin = this.reverse
      ? this.demod.firstCarrier + this.demod.decodeMargin
      : this.demod.firstCarrier - this.demod.decodeMargin + this.demod.decodeWidth - 1;
    if (topBin >= this.demod.spectraLen) throw new Error('carrier frequency too high for this mode/bandwidth');

    this.slices = 2; // SpectraPerSymbol
    this.windowLen = 16 * symbolLen;
    this.inputProcessor = new InputProcessor(this.windowLen);

    this.symbolsPerBlock = exp2(7 - 1);
    this.freqOffsets = 2 * this.syncMargin + 1;
    this.blockPhases = this.slices * this.symbolsPerBlock;

    const nDec = this.slices * this.freqOffsets;
    this.decoders = [];
    for (let i = 0; i < nDec; i++) this.decoders.push(new SoftDecoder(B));

    const FO = this.freqOffsets, BP = this.blockPhases;
    // decoded-block pipeline: per block phase a ring of syncIntegLen rows x FO offsets x B chars
    this.pipe = new Uint8Array(BP * this.syncIntegLen * FO * B);
    this.pipePtr = new Uint32Array(BP);
    this.pipeConf = new Float32Array(BP * this.syncIntegLen * FO);   // per-block decode confidence (peak/rms)
    // sync integrators (LowPass3 state), indexed [blockPhase*FO + offset]
    const n = BP * FO;
    this.nz1 = new Float64Array(n); this.nz2 = new Float64Array(n); this.nzOut = new Float64Array(n);
    this.sg1 = new Float64Array(n); this.sg2 = new Float64Array(n); this.sgOut = new Float64Array(n);
    this.syncFilterWeight = 1.0 / this.syncIntegLen;

    this.inBuf = new Float64Array(this.windowLen + 2048);
    this.inLen = 0;
    this.tmpIn = new Float64Array(0);
    this.symbolTmp = new Float64Array(8);
    this.out = [];
  }

  reset() {
    if (this.converter) this.converter.reset();
    this.inLen = 0;
    this.inputProcessor.reset();
    this.demod.reset();
    for (const d of this.decoders) d.reset();
    this.pipe.fill(0); this.pipePtr.fill(0); this.pipeConf.fill(0);
    this.nz1.fill(0); this.nz2.fill(0); this.nzOut.fill(0);
    this.sg1.fill(0); this.sg2.fill(0); this.sgOut.fill(0);
    this.blockPhase = 0;
    this.syncBestSignal = 0;
    this.syncBestBlockPhase = 0;
    this.syncBestFreqOffset = 0;
    this.syncSNR = 0;
    this.locked = false;
    this.misses = 0;
    this.out.length = 0;
  }

  get snr() { return this.syncSNR; }
  get frequencyOffsetHz() {
    return ((this.reverse ? -1 : 1) * (this.syncBestFreqOffset - (this.freqOffsets >> 1))) *
      (this.sampleRate / this.demod.symbolLen);
  }
  get timeOffsetSec() {
    return (this.syncBestBlockPhase / this.slices) * (this.demod.symbolSepar / this.sampleRate);
  }
  get blockPeriodSec() { return (this.symbolsPerBlock * this.demod.symbolSepar) / this.sampleRate; }

  _ensure(extra) {
    const need = this.inLen + extra;
    if (this.inBuf.length < need) {
      const nb = new Float64Array(Math.max(need, this.inBuf.length * 2));
      nb.set(this.inBuf.subarray(0, this.inLen));
      this.inBuf = nb;
    }
  }

  // feed samples at inputSampleRate, scaled to about +-1.0
  process(samples) {
    const n = samples.length;
    const src = samples instanceof Float64Array ? samples : this._toF64(samples);
    if (!this.converter) {
      this._ensure(n);
      this.inBuf.set(src.length === n ? src : src.subarray(0, n), this.inLen);
      this.inLen += n;
    } else {
      const maxOut = Math.ceil(n * (this.sampleRate / this.inputSampleRate) + 4);
      this._ensure(maxOut);
      const got = this.converter.process(src, n, this.inBuf.subarray(this.inLen));
      this.inLen += got;
    }
    this._processInputBuffer();
  }

  _toF64(samples) {
    const n = samples.length;
    if (this.tmpIn.length < n) this.tmpIn = new Float64Array(n);
    const t = this.tmpIn;
    for (let i = 0; i < n; i++) t[i] = samples[i];
    return t;
  }

  flush() {
    this._processInputBuffer();
    const W = this.windowLen;
    this._ensure(W);
    this.inBuf.fill(0, this.inLen, W);
    this.inLen = W;
    this._processInputBuffer();
    const flushLen = this.demod.symbolSepar * this.symbolsPerBlock * this.syncIntegLen * 2;
    for (let i = 0; i < flushLen; i += W) {
      this._ensure(W);
      this.inBuf.fill(0, 0, W);
      this.inLen = W;
      this._processInputBuffer();
    }
  }

  // drain decoded bytes
  takeOutput() {
    const o = this.out; this.out = [];
    return o;
  }

  _processInputBuffer() {
    const W = this.windowLen, sep = this.demod.symbolSepar;
    while (this.inLen >= W) {
      this.inputProcessor.process(this.inBuf, 0);
      this.inBuf.copyWithin(0, W, this.inLen);
      this.inLen -= W;
      const out = this.inputProcessor.output;
      for (let i = 0; i < W; i += sep) this._processSymbol(out, i);
    }
  }

  _processSymbol(inp, off) {
    const demod = this.demod, B = this.bitsPerSymbol, FO = this.freqOffsets, BP = this.blockPhases;
    const L = this.syncIntegLen, w2 = 2.0 * this.syncFilterWeight, fb = 0.1;
    const half = FO >> 1;
    const sym = this.symbolTmp;
    const rowSize = FO * B;
    demod.process(inp, off);

    for (let slice = 0; slice < this.slices; slice++) {
      const bp = this.blockPhase;
      const fbase = bp * FO;
      const pbase = (bp * L + this.pipePtr[bp]) * rowSize;
      let bestSliceOffset = 0, bestSliceSignal = 0;

      for (let off2 = 0; off2 < FO; off2++) {
        demod.softDecode(sym, slice, off2 - half);
        const dec = this.decoders[slice * FO + off2];
        dec.input(sym);
        dec.process();
        const ob = dec.outputBlock, po = pbase + off2 * B;
        for (let b = 0; b < B; b++) this.pipe[po + b] = ob[b];
        this.pipeConf[(bp * L + this.pipePtr[bp]) * FO + off2] =
          dec.noiseEnergy > 0 ? dec.signal / Math.sqrt(dec.noiseEnergy) : 0;

        const k = fbase + off2;
        // LowPass3 on noise energy
        {
          const inp0 = dec.noiseEnergy;
          const d1 = (inp0 - this.nz1[k]) * w2;
          const d2 = (this.nz1[k] - this.nz2[k]) * w2;
          let d3 = (this.nz2[k] - this.nzOut[k]) * w2;
          this.nz1[k] += d1; this.nz2[k] += d2; this.nzOut[k] += d3;
          d3 *= fb; this.nz2[k] += d3;
        }
        // LowPass3 on signal
        {
          const inp0 = dec.signal;
          const d1 = (inp0 - this.sg1[k]) * w2;
          const d2 = (this.sg1[k] - this.sg2[k]) * w2;
          let d3 = (this.sg2[k] - this.sgOut[k]) * w2;
          this.sg1[k] += d1; this.sg2[k] += d2; this.sgOut[k] += d3;
          d3 *= fb; this.sg2[k] += d3;
        }
        const signal = this.sgOut[k];
        if (signal > bestSliceSignal) { bestSliceSignal = signal; bestSliceOffset = off2; }
      }
      this.pipePtr[bp] = (this.pipePtr[bp] + 1) % L;

      if (bp === this.syncBestBlockPhase) {
        this.syncBestSignal = bestSliceSignal;
        this.syncBestFreqOffset = bestSliceOffset;
      } else if (bestSliceSignal > this.syncBestSignal) {
        this.syncBestSignal = bestSliceSignal;
        this.syncBestBlockPhase = bp;
        this.syncBestFreqOffset = bestSliceOffset;
      }

      let dist = bp - this.syncBestBlockPhase;
      if (dist < 0) dist += BP;
      if (dist === (BP >> 1)) {
        // noise estimate at the best frequency offset of this block phase
        const bestNoise = Math.sqrt(this.nzOut[fbase + this.syncBestFreqOffset]);
        this.syncSNR = bestNoise === 0 ? 0 : this.syncBestSignal / bestNoise;
        // gate with hysteresis: open on a confident block, then ride through fades
        let emit = false;
        if (this.syncSNR >= this.syncThreshold) { this.locked = true; this.misses = 0; emit = true; }
        else if (this.locked) {
          if (this.syncSNR >= this.syncHold) { this.misses = 0; emit = true; }
          else if (++this.misses >= this.closeAfter) this.locked = false;
        }
        if (emit && this.minConfidence > 0) {
          const bbpc = this.syncBestBlockPhase;
          if (this.pipeConf[(bbpc * L + this.pipePtr[bbpc]) * FO + this.syncBestFreqOffset] < this.minConfidence) emit = false;
        }
        if (this.onBlock) {
          const bbp0 = this.syncBestBlockPhase;
          const s0 = (bbp0 * L + this.pipePtr[bbp0]) * rowSize + this.syncBestFreqOffset * B;
          this.onBlock({ snr: this.syncSNR, conf: this.pipeConf[(bbp0 * L + this.pipePtr[bbp0]) * FO + this.syncBestFreqOffset],
                         emit, bytes: Array.from(this.pipe.subarray(s0, s0 + B)) });
        }
        if (emit) {
          const bbp = this.syncBestBlockPhase;
          const src = (bbp * L + this.pipePtr[bbp]) * rowSize + this.syncBestFreqOffset * B;
          for (let b = 0; b < B; b++) this.out.push(this.pipe[src + b]);
        }
        if (this.syncSNR > 100) this.syncSNR = 0.0;
      }
      this.blockPhase = bp + 1;
    }
    if (this.blockPhase >= BP) this.blockPhase -= BP;
  }
}

// ---------------------------------------------------------------------------
// Public API

export const OLIVIA_MODES = [
  [4, 125], [4, 250], [4, 500], [4, 1000], [4, 2000],
  [8, 125], [8, 250], [8, 500], [8, 1000], [8, 2000],
  [16, 500], [16, 1000], [16, 2000],
  [32, 1000], [32, 2000],
  [64, 500], [64, 1000], [64, 2000],
];

export class OliviaDecoder {
  /**
   * @param {object} o
   * @param {number} [o.tones=32]           2,4,8,16,32,64,128,256
   * @param {number} [o.bandwidth=1000]     125,250,500,1000,2000 (Hz)
   * @param {number} [o.carrier=1500]       centre audio frequency of the signal (Hz)
   * @param {number} [o.inputRate=12000]    sample rate of the audio you pass to process()
   * @param {number|'auto'} [o.minConfidence='auto']
   *        Per-block confidence gate: a decoded block is emitted only if its peak/rms ratio is at least
   *        this. 'auto' picks a threshold by bits/symbol that gave ~zero false text in 15 min of noise
   *        and on real off-air audio. 0 disables the gate (emit every block, incl. noise).
   *        Lower = more sensitive but more junk; small-tone modes (4 tones) need the highest value.
   * @param {number} [o.syncThreshold=0]    optional extra gate on the integrated sync S/N (0 = off)
   * @param {number} [o.syncHold=0]         with syncThreshold: keep-open level once the gate has opened
   * @param {number} [o.closeAfter=1]       with syncThreshold: misses below syncHold before closing
   * @param {number} [o.syncMargin=8]       sync search half-width in FFT bins (+-125 Hz for 32/1000)
   * @param {number} [o.syncIntegLen=4]     sync integration length in FEC blocks (also output delay)
   * @param {boolean} [o.reverse=false]     inverted spectrum (tones ascend downward in frequency)
   * @param {boolean} [o.eightBit=false]    fldigi 8-bit escape (127 prefix) - NOT validated here
   * @param {boolean} [o.legacyConverter=false] at 8 kHz input use the original ~3 kHz low-pass converter
   */
  constructor(o = {}) {
    this.opts = {
      tones: 32, bandwidth: 1000, carrier: 1500, inputRate: 12000,
      syncMargin: 8, syncIntegLen: 4, syncThreshold: 0, syncHold: 0, closeAfter: 1,
      minConfidence: 'auto', reverse: false, eightBit: false, ...o,
    };
    this._build();
  }

  _build() {
    const o = this.opts;
    const fcOffset = Math.trunc(o.bandwidth * (1.0 - 0.5 / o.tones) / 2.0);
    const mult = o.reverse ? (o.carrier + fcOffset) / 500.0 : (o.carrier - fcOffset) / 500.0;
    const B = log2i(o.tones);
    const minConfidence = o.minConfidence === 'auto' ? (AUTO_MIN_CONFIDENCE[B] ?? 3.9) : +o.minConfidence;
    this.rx = new MFSKReceiver({
      tones: o.tones, bandwidth: o.bandwidth, syncMargin: o.syncMargin, syncIntegLen: o.syncIntegLen,
      syncThreshold: o.syncThreshold, syncHold: o.syncHold, closeAfter: o.closeAfter, minConfidence,
      inputSampleRate: o.inputRate, firstCarrierMultiplier: mult, reverse: o.reverse, legacyConverter: o.legacyConverter,
    });
    this._escape = false;
  }

  /** Retune to a new centre frequency (resets decoder state). */
  setCarrier(hz) { this.opts.carrier = hz; this._build(); }
  setThreshold(open, hold = Math.min(open, this.opts.syncHold)) {
    this.opts.syncThreshold = open; this.opts.syncHold = hold;
    this.rx.syncThreshold = open; this.rx.syncHold = Math.min(hold, open);
  }
  reset() { this.rx.reset(); this._escape = false; }

  /** S/N estimate of the current sync lock (amplitude ratio; >~3 means locked). */
  get snr() { return this.rx.snr; }
  /** Estimated carrier error in Hz relative to `carrier`. */
  get freqOffsetHz() { return this.rx.frequencyOffsetHz; }
  /** Seconds of audio latency to expect before text appears (FEC block + integration). */
  get blockPeriodSec() { return this.rx.blockPeriodSec; }

  _bytesToString(bytes) {
    let s = '';
    for (const c0 of bytes) {
      let c = c0;
      if (this.opts.eightBit) {
        if (this._escape) { this._escape = false; c += 128; }
        else if (c === 127) { this._escape = true; continue; }
      }
      if (c > 7) s += String.fromCharCode(c);
    }
    return s;
  }

  /** Feed audio (Int16Array scaled by 1/32768, or Float32/Float64Array in +-1). Returns new text. */
  process(samples) {
    let x = samples;
    if (samples instanceof Int16Array) {
      x = new Float64Array(samples.length);
      for (let i = 0; i < samples.length; i++) x[i] = samples[i] / 32768.0;
    }
    this.rx.process(x);
    return this._bytesToString(this.rx.takeOutput());
  }

  /** Push through the pipeline so trailing text is emitted (call at end of a recording). */
  flush() {
    this.rx.flush();
    return this._bytesToString(this.rx.takeOutput());
  }

  /** Raw access for tests: returns emitted bytes with snr/offset per char. */
  processRaw(samples) {
    this.rx.process(samples);
    return this.rx.takeOutput();
  }
}
