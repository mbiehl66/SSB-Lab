/* The per-sample loops of the live audio stages, compiled to WebAssembly.
 *
 * Browsers compile WebAssembly ahead of time. The JavaScript loops depend on
 * the browser optimizing them while they run, which failed on one computer.
 * Every loop follows its JavaScript original statement by statement, in the
 * same double precision, so that both give the same samples. The JavaScript
 * keeps the settings, messages and rarely used options. Change both together;
 * tests/kernel.test.cjs compares them. Build with build_kernel.py.
 */
typedef long long i64;
#define EXPORT(name) __attribute__((export_name(#name))) name
__attribute__((import_module("m"), import_name("exp"))) double m_exp(double);
__attribute__((import_module("m"), import_name("pow"))) double m_pow(double, double);
__attribute__((import_module("m"), import_name("log10"))) double m_log10(double);
__attribute__((import_module("m"), import_name("sin"))) double m_sin(double);
__attribute__((import_module("m"), import_name("cos"))) double m_cos(double);
#define PI 3.141592653589793
#define SQRT(x) __builtin_sqrt(x)
#define ABS(x) __builtin_fabs(x)
static inline double max(double a, double b) { return a > b ? a : b; }
static inline double min(double a, double b) { return a < b ? a : b; }
static inline int finite(double x) { return ABS(x) <= 1.7976931348623157e308; }

/* managed_processor.js: liftSilence */
void EXPORT(lift)(float *x, int n, const float *noise, int at) {
  for (int i = 0; i < n; i++) if (x[i] < 1e-9 && x[i] > -1e-9) x[i] = noise[(at + i) & 8191];
}

typedef struct { double b0, b1, b2, a1, a2, z1, z2; } Biquad;
static inline double tick(Biquad *s, double x) {
  const double y = s->b0 * x + s->z1;
  s->z1 = s->b1 * x - s->a1 * y + s->z2;
  s->z2 = s->b2 * x - s->a2 * y;
  return y;
}

/* if_demod_worklet.js */
typedef struct {
  double afEnergy, ifEnergy, smoothing, phase, omega, mix, mixAlpha, target, amp, decoding, side, at, filterAt;
  Biquad detect[6], base[5];
  float fir[2][255], line[2][255], history[2048];
} If;
static double wrap(double x) { return x - 2 * PI * __builtin_trunc(x / (2 * PI)); }
static double demodulate(If *s, double x) {
  s->phase += s->omega; if (s->phase > 2 * PI) s->phase -= 2 * PI;
  const int side = (int)s->side; int i = (int)s->filterAt; float *line = s->line[side]; const float *h = s->fir[side];
  line[i] = (float)x;
  double y = 0;
  for (int k = 0; k <= i; k++) y += (double)h[k] * line[i - k];
  for (int k = i + 1; k < 255; k++) y += (double)h[k] * line[i - k + 255];
  s->filterAt = i + 1 == 255 ? 0 : i + 1;
  y *= 2 * m_cos(s->phase);
  for (int k = 0; k < 5; k++) y = tick(s->base + k, y);
  return y;
}
void EXPORT(if_classify)(const float *in, int n, If *s) {
  Biquad *f = s->detect; const double k = s->smoothing;
  for (int i = 0; i < n; i++) {
    const double x = in[i];
    const double a = tick(f + 1, tick(f, x));
    const double b = tick(f + 5, tick(f + 4, tick(f + 3, tick(f + 2, x))));
    s->afEnergy += k * (a * a - s->afEnergy);
    s->ifEnergy += k * (b * b - s->ifEnergy);
  }
}
void EXPORT(if_decode)(const float *in, float *out, int n, If *s) {
  for (int i = 0; i < n; i++) {
    const double x = in[i]; const int at = (int)s->at;
    s->mix += (s->target - s->mix) * s->mixAlpha;
    if (s->target == 0 && s->mix < 1e-7) { s->mix = 0; s->decoding = 0; }
    else if (!s->decoding) {
      for (int j = 0; j < 5; j++) s->base[j].z1 = s->base[j].z2 = 0;
      s->phase = wrap(s->phase - 2048 * s->omega);
      for (int j = 0; j < 2048; j++) demodulate(s, s->history[(at + j) & 2047]);
      s->decoding = 1;
    }
    double decoded = 0;
    if (s->decoding) decoded = demodulate(s, x);
    else { s->phase += s->omega; if (s->phase > 2 * PI) s->phase -= 2 * PI; }
    s->history[at] = (float)x; s->at = (at + 1) & 2047;
    out[i] = (float)(s->amp * ((1 - s->mix) * x + s->mix * decoded));
  }
}

/* burst_blanker_v2.js and adaptive_ring_blanker_v3.js, 48 kHz, 12 ms */
enum { M = 8191, WINDOW = 576, HALF = 288, DELAY = 576, SHORT_GAP = 48, PRE = 20, POST = 48, SHORT_MAX = 288,
  HF_SHORT = 29, LAG_A = 672, LAG_B = 2112, HF_GAP = 31, HF_PRE = 14, HF_POST = 22, HF_MAX = 696, HF_MIN = 82,
  LEAD = 32, TAIL = 260, LEN = LEAD + TAIL };
typedef struct {
  float input[8192], output[8192];
  double hpSq[8192], correction[8192], template[LEN], candidate[LEN], hpX[4], hpY[4];
  i64 tags[8192], pending[16], repairStart[64], repairEnd[64];
  i64 time, first, last, hfFirst, hfLast, bestPos, lastRepair;
  double sumSq, hfNow, hfOld, alpha, templatePower, bestR, bestAmp, matchR, matchAmp;
  int nPending, repairCount, templateCount, ready, detected;
} Blanker;
int EXPORT(blanker_size)(void) { return sizeof(Blanker); }
void EXPORT(blanker_init)(Blanker *b) {
  __builtin_memset(b, 0, sizeof *b);
  b->alpha = 1 / (1 + 2 * PI * 5100 / 48000);
  b->first = b->last = b->hfFirst = b->hfLast = b->bestPos = -1;
  b->lastRepair = -999999;
  for (int i = 0; i < 8192; i++) b->tags[i] = -1;
}
int EXPORT(blanker_detected)(const Blanker *b) { return b->detected; }
static void repair(Blanker *b, i64 a, i64 e, int isShort) {
  if (a >= 1 && e < b->time - 1) {
    const double old = b->input[(a - 1) & M], next = b->input[(e + 1) & M], end = max(1, (double)(e - a + 2));
    for (i64 k = a; k <= e; k++) b->output[k & M] = (float)(old + (next - old) * ((double)(k - a + 1) / end));
    b->detected++;
  }
  if (isShort) {
    const int j = b->repairCount++ & 63;
    b->repairStart[j] = a; b->repairEnd[j] = e;
    if (b->nPending < 16) b->pending[b->nPending++] = a + PRE;
  }
}
static void closeShort(Blanker *b) {
  if (b->first < 0) return;
  const i64 a = b->first - PRE < 1 ? 1 : b->first - PRE, e = b->last + POST;
  if (e - a <= SHORT_MAX) repair(b, a, e, 1);
  b->first = -1;
}
static void closeLong(Blanker *b) {
  if (b->hfFirst < 0) return;
  const i64 a = b->hfFirst - HF_PRE < 1 ? 1 : b->hfFirst - HF_PRE, e = b->hfLast + HF_POST;
  if (e - a <= HF_MAX && e - a >= HF_MIN) repair(b, a, e, 0);
  b->hfFirst = -1;
}
static inline double burst(Blanker *b, double x) {
  const i64 n = b->time++;
  if (n >= WINDOW) { const double old = b->input[(n - WINDOW) & M]; b->sumSq -= old * old; }
  b->sumSq += x * x;
  b->input[n & M] = (float)x; b->output[n & M] = (float)x;
  double hp = x;
  for (int s = 0; s < 4; s++) { const double y = b->alpha * (b->hpY[s] + hp - b->hpX[s]); b->hpX[s] = hp; b->hpY[s] = y; hp = y; }
  const double power = hp * hp;
  b->hpSq[n & M] = power;
  b->hfNow += power; if (n >= HF_SHORT) b->hfNow -= b->hpSq[(n - HF_SHORT) & M];
  if (n >= LAG_A) b->hfOld += b->hpSq[(n - LAG_A) & M];
  if (n >= LAG_B) b->hfOld -= b->hpSq[(n - LAG_B) & M];
  if (n > LAG_B) {
    const double rms = SQRT(max(0, b->hfNow) / HF_SHORT), old = SQRT(max(0, b->hfOld) / (LAG_B - LAG_A));
    const i64 t = n - HF_SHORT / 2;
    if (rms > max(.007, 3.0 * old)) { if (b->hfFirst < 0) b->hfFirst = t; b->hfLast = t; }
    else if (b->hfFirst >= 0) {
      if (!(rms < max(.007 * .75, 2.1 * old))) b->hfLast = t;
      else if (t - b->hfLast > HF_GAP) closeLong(b);
    }
    if (b->hfFirst >= 0 && t - b->hfFirst > HF_MAX + HF_GAP) b->hfFirst = -1;
  }
  if (n >= WINDOW) {
    const i64 t = n - HALF;
    const double mid = b->input[t & M], rms = SQRT(max(1e-8, b->sumSq / WINDOW));
    if (ABS(mid) > max(.035, 5 * rms)) {
      if (b->first >= 0 && t - b->last > SHORT_GAP) closeShort(b);
      if (b->first < 0) b->first = t;
      b->last = t;
    } else if (b->first >= 0 && t - b->last > SHORT_GAP) closeShort(b);
  }
  return n >= DELAY ? b->output[(n - DELAY) & M] : 0;
}
static void observe(Blanker *b, i64 t, i64 n) {
  if (t < 64 || t > n - 300) return;
  const float *buf = b->input;
  i64 p = t - 8; double largest = 0;
  for (i64 k = t - 8; k < t + 48; k++) { const double a = ABS((double)buf[k & M]); if (a > largest) { largest = a; p = k; } }
  if (p < LEAD || p + TAIL >= n || largest < .025) return;
  double s0 = 0, s1 = 0;
  for (int k = 0; k < 22; k++) s0 += buf[(p - LEAD + k) & M];
  for (int k = 0; k < 30; k++) s1 += buf[(p + TAIL - 30 + k) & M];
  s0 /= 22; s1 /= 30;
  const double amp = buf[p & M] - (s0 * (LEN - 1 - LEAD) + s1 * LEAD) / (LEN - 1);
  if (ABS(amp) < .025) return;
  double corr = 0, a2 = 0, b2 = 0;
  for (int k = 0; k < LEN; k++) {
    const double bias = s0 + (s1 - s0) * k / (LEN - 1), v = (buf[(p - LEAD + k) & M] - bias) / amp;
    b->candidate[k] = v;
    if (k < LEAD + 144) { corr += v * b->template[k]; a2 += v * v; b2 += b->template[k] * b->template[k]; }
  }
  if (b->templateCount == 0) { __builtin_memcpy(b->template, b->candidate, sizeof b->template); b->templateCount = 1; return; }
  if (corr / (SQRT(a2 * b2) + 1e-12) < .71) return;
  const double weight = 1 / min(12, b->templateCount + 1);
  for (int k = 0; k < LEN; k++) b->template[k] += (b->candidate[k] - b->template[k]) * weight;
  if (++b->templateCount >= 3) {
    double ta = 0, ma = 0;
    for (int k = LEAD; k < LEAD + 24; k++) ma += b->template[k] * b->template[k];
    for (int k = LEAD + 24; k < LEAD + 120; k++) ta += b->template[k] * b->template[k];
    if (ta / (ma + 1e-12) >= .055) {
      for (int k = 0; k < 16; k++) { const double s = m_sin(.5 * PI * k / 16); b->template[k] *= s * s; }
      for (int k = 0; k < 50; k++) { const double c = m_cos(.5 * PI * k / 50); b->template[LEN - 50 + k] *= c * c; }
      b->ready = 1;
    }
  }
}
static int matchAt(Blanker *b, i64 p) {
  double dot = 0, x2 = 0, rms = 0;
  for (int k = 0; k < LEN; k++) { const double x = b->input[(p - LEAD + k) & M]; dot += x * b->template[k]; x2 += x * x; }
  const double r = ABS(dot) / SQRT((x2 + 1e-12) * (b->templatePower + 1e-12)), amp = dot / b->templatePower;
  for (int k = 0; k < 1440; k += 4) { const double s = b->input[(p - 360 - k) & M]; rms += s * s; }
  rms = SQRT(rms / 360);
  if (r >= .75 && ABS(amp) > max(.035, 1.4 * rms)) { b->matchR = r; b->matchAmp = amp; return 1; }
  return 0;
}
static void apply(Blanker *b, i64 p, double amp) {
  for (int k = 0; k < LEN; k++) {
    const i64 idx = p - LEAD + k; const int slot = idx & M;
    if (b->tags[slot] != idx) { b->tags[slot] = idx; b->correction[slot] = 0; }
    double protection = 1;
    for (int j = 0; j < (b->repairCount < 64 ? b->repairCount : 64); j++) {
      const i64 a0 = b->repairStart[j], b0 = b->repairEnd[j];
      if (idx >= a0 - 18 && idx <= b0 + 18) {
        if (idx >= a0 && idx <= b0) { protection = 0; break; }
        protection = min(protection, idx < a0 ? (double)(a0 - idx) / 18 : (double)(idx - b0) / 18);
      }
    }
    b->correction[slot] -= 1 * protection * amp * b->template[k];
  }
  b->lastRepair = p;
}
static inline double ringBlanker(Blanker *b, double x) {
  const double y = burst(b, x); const i64 n = b->time - 1;
  for (int i = 0; i < b->nPending;) {
    if (n - b->pending[i] < 310) { i++; continue; }
    if (!b->ready) observe(b, b->pending[i], n);
    b->pending[i] = b->pending[--b->nPending];
  }
  if (b->ready && b->templatePower == 0) for (int k = 0; k < LEN; k++) b->templatePower += b->template[k] * b->template[k];
  if (b->ready && n % 2 == 0) {
    const i64 p = n - TAIL - 1;
    if (p > LEAD && p - b->lastRepair > 140) {
      if (matchAt(b, p) && (b->bestPos < 0 || b->matchR > b->bestR)) { b->bestPos = p; b->bestR = b->matchR; b->bestAmp = b->matchAmp; }
      if (b->bestPos >= 0 && p - b->bestPos > 160) { apply(b, b->bestPos, b->bestAmp); b->bestPos = -1; b->bestR = 0; }
    }
  }
  const i64 z = n - DELAY;
  return z >= 0 && b->tags[z & M] == z ? y + b->correction[z & M] : y;
}

/* interference_suppression.js and receiver_notch_bank.js: the receive filters */
typedef struct { Biquad q; double depth, mix; } Notch;
typedef struct {
  double enabled, v3, threshold, maxRun, envAlpha, envelope, lastSample, blankRun, impulses;
  double bandpass, sharp, sharpBlend, sharpFade, sharpRested, strength, notchAlpha, alpha, inputPower, outputPower, afterFurnace, afterSolar;
} Front;
void EXPORT(front)(const float *in, int n, Front *s, Blanker *b, Biquad *f, Notch *notches, const int *counts,
                   double *out, float *furnace, float *solar) {
  Biquad *hp = f, *lp = f + 2, *hs = f + 4, *ls = f + 8;
  for (int i = 0; i < n; i++) {
    const double x = in[i]; double raw;
    if (s->v3) raw = ringBlanker(b, x);
    else {
      const double mag = ABS(x), safe = min(mag, s->envelope * 6 + .004);
      s->envelope += (safe - s->envelope) * s->envAlpha;
      raw = x;
      if (s->enabled && s->threshold > 0 && mag > s->threshold * max(s->envelope, .00015) && s->blankRun < s->maxRun) {
        raw = s->lastSample; if (s->blankRun == 0) s->impulses++; s->blankRun++;
      } else s->blankRun = 0;
      s->lastSample = raw;
    }
    const double bp = tick(lp + 1, tick(lp, tick(hp + 1, tick(hp, raw))));
    double bs = bp;
    if (!s->sharp && s->sharpBlend < 1e-6) {
      if (s->sharpBlend != 0 || !s->sharpRested) { s->sharpBlend = 0; s->sharpRested = 1; for (int k = 0; k < 8; k++) hs[k].z1 = hs[k].z2 = 0; }
    } else {
      s->sharpRested = 0; bs = raw;
      for (int k = 0; k < 4; k++) bs = tick(hs + k, bs);
      for (int k = 0; k < 4; k++) bs = tick(ls + k, bs);
      s->sharpBlend += ((s->sharp ? 1 : 0) - s->sharpBlend) * s->sharpFade;
    }
    double y = s->bandpass ? bp + (bs - bp) * s->sharpBlend : raw;
    Notch *t = notches;
    for (int g = 0; g < 5; g++) {
      for (int k = 0; k < counts[g]; k++, t++) {
        t->mix += s->notchAlpha * (t->depth - t->mix);
        const double filtered = tick(&t->q, y);
        y += (filtered - y) * s->strength * t->mix;
      }
      if (g == 0) s->afterFurnace = y; else if (g == 1) s->afterSolar = y;
    }
    furnace[i] = (float)s->afterFurnace; solar[i] = (float)s->afterSolar;
    out[i] = y;
    s->inputPower += (x * x - s->inputPower) * s->alpha;
    s->outputPower += (y * y - s->outputPower) * s->alpha;
  }
}

/* furnace_spectrum.js. Returns 1 when a new spectrum is ready, at most every 384 samples. */
typedef struct {
  double fir[97], history[97], ring[1024], re[1024], im[1024], window[1024], cos[512], sin[512], mag[512];
  float db[512]; int reverse[1024], hp, rp, phase, hop;
} Furnace;
int EXPORT(furnace_size)(void) { return sizeof(Furnace); }
int EXPORT(furnace_push)(const float *in, int n, Furnace *f) {
  int ready = 0;
  for (int q = 0; q < n; q++) {
    f->history[f->hp] = in[q]; f->hp = (f->hp + 1) % 97;
    if (++f->phase < 4) continue;
    f->phase = 0;
    int p = f->hp - 1; double sum = 0;
    for (int j = 0; j < 97; j++) { if (p < 0) p = 96; sum += f->fir[j] * f->history[p--]; }
    f->ring[f->rp] = sum; f->rp = (f->rp + 1) & 1023;
    if (++f->hop < 96) continue;
    f->hop = 0; ready = 1;
    double *re = f->re, *im = f->im;
    for (int i = 0; i < 1024; i++) { const int j = f->reverse[i]; re[j] = f->ring[(f->rp + i) & 1023] * f->window[i]; im[j] = 0; }
    for (int size = 2; size <= 1024; size *= 2) {
      const int half = size / 2, step = 1024 / size;
      for (int start = 0; start < 1024; start += size) for (int j = 0; j < half; j++) {
        const int a = start + j, b = a + half; const double c = f->cos[j * step], s = f->sin[j * step];
        const double tr = c * re[b] - s * im[b], ti = s * re[b] + c * im[b];
        re[b] = re[a] - tr; im[b] = im[a] - ti; re[a] += tr; im[a] += ti;
      }
    }
    for (int i = 0; i < 512; i++) {
      f->mag[i] = .2 * f->mag[i] + .8 * (SQRT(re[i] * re[i] + im[i] * im[i]) / 1024);
      f->db[i] = (float)(20 * m_log10(f->mag[i] + 1e-12));
    }
  }
  return ready;
}

/* conventional_suppression.js: RealFFT.transform */
static void fft(double *re, double *im, int n, const double *tr, const double *ti, int inverse) {
  for (int i = 1, j = 0; i < n; i++) {
    int b = n >> 1;
    for (; j & b; b >>= 1) j ^= b;
    j ^= b;
    if (i < j) { double t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; }
  }
  for (int size = 2; size <= n; size <<= 1) {
    const int h = size >> 1;
    for (int k = 0; k < n; k += size) for (int j = 0; j < h; j++) {
      const int a = k + j, b = a + h; const double cr = tr[h + j], ci = ti[h + j];
      const double vr = re[b] * cr - im[b] * ci, vi = re[b] * ci + im[b] * cr;
      re[b] = re[a] - vr; im[b] = im[a] - vi; re[a] += vr; im[a] += vi;
    }
  }
  if (inverse) for (int i = 0; i < n; i++) { re[i] /= n; im[i] /= n; }
}
/* live_controller.js and conventionalProcessFrame, with only the spectral stage */
typedef struct {
  double *ring, *win, *re, *im, *tr, *ti, *itr, *iti, *outRing, *normRing, *noise, *smooth, *power, *gain;
  float *dry, *post12;
} Cf;
void EXPORT(cf_write)(const float *in, int n, int samples, int N, Cf *s) {
  for (int i = 0; i < n; i++) { const int k = samples + i; s->ring[k & (N - 1)] = in[i]; s->dry[k & (2 * N - 1)] = in[i]; s->post12[k & (2 * N - 1)] = in[i]; }
}
double EXPORT(cf_frame)(int start, int N, Cf *s, int first, int guided, double fs, double frameSeconds, double strength, int *guidedBins) {
  double *re = s->re, *im = s->im, db = 0;
  for (int i = 0; i < N; i++) { re[i] = s->ring[(start + i) & (N - 1)] * s->win[i]; im[i] = 0; }
  fft(re, im, N, s->tr, s->ti, 0);
  if (strength > 0) {
    for (int k = 0; k <= N / 2; k++) {
      const double p = re[k] * re[k] + im[k] * im[k] + 1e-13;
      if (first) { s->noise[k] = p; s->smooth[k] = p; }
      else {
        const double ps = s->smooth[k] = .85 * s->smooth[k] + .15 * p, old = s->noise[k], ratio = ps / max(old, 1e-12);
        double speed = ratio < 1 ? .035 : ratio < 1.6 ? .014 : ratio < 2.5 ? .003 : .0003;
        if (guided && ratio > 1.30) { speed *= .35; ++*guidedBins; }
        s->noise[k] = max(1e-12, old + speed * (ps - old));
      }
      s->power[k] = s->smooth[k];
    }
    const double gainAlpha = 1 - m_pow(.4, frameSeconds / .008), maskPower = .5 + strength;
    double sum = 0; int count = 0;
    for (int k = 0; k <= N / 2; k++) {
      const int from = k - 1 < 0 ? 0 : k - 1, to = k + 1 > N / 2 ? N / 2 : k + 1, bins = to - from + 1;
      double energy = 0, noisePower = 0;
      for (int j = from; j <= to; j++) { energy += s->power[j]; noisePower += s->noise[j]; }
      const double snr = 10 * m_log10(max(energy / bins, 1e-12) / max(noisePower / bins, 1e-12));
      const double speech = 1 / (1 + m_exp(-max(-30, min(30, (snr - 4) / 2))));
      const double target = max(.10, m_pow(speech, maskPower)), gain = s->gain[k] + gainAlpha * (target - s->gain[k]);
      s->gain[k] = gain; re[k] *= gain; im[k] *= gain;
      if (k * fs / N >= 300 && k * fs / N <= 3000) { sum += gain; count++; }
    }
    if (count) db = -20 * m_log10(max(1e-5, sum / count));
  }
  im[0] = 0; im[N / 2] = 0;
  for (int k = 1; k < N / 2; k++) { re[N - k] = re[k]; im[N - k] = -im[k]; }
  fft(re, im, N, s->itr, s->iti, 1);
  for (int i = 0; i < N; i++) {
    const int idx = (start + i) & (4 * N - 1); const double w = s->win[i];
    s->outRing[idx] += re[i] * w; s->normRing[idx] += w * w;
  }
  return db;
}
/* mix: cfWet, cfWetTarget, dryWet, dryWetTarget */
void EXPORT(cf_read)(const float *in, float *out, float *ref, int n, int samples, int N, int fast, Cf *s, double *mix) {
  for (int i = 0; i < n; i++) {
    const int read = samples + i + 1 - N; double proc = 0, post = 0;
    if (fast) proc = post = in[i];
    else if (read >= 0) {
      const int k = read & (4 * N - 1);
      proc = s->normRing[k] > 1e-8 ? s->outRing[k] / s->normRing[k] : 0;
      s->outRing[k] = 0; s->normRing[k] = 0; post = s->post12[read & (2 * N - 1)];
    }
    mix[0] += .001 * (mix[1] - mix[0]);
    proc = post * (1 - mix[0]) + proc * mix[0];
    mix[2] += .001 * (mix[3] - mix[2]);
    out[i] = (float)(post * (1 - mix[2]) + proc * mix[2]);
    ref[i] = (float)post;
  }
}

/* rms.js and time_gate.js: the output stage with fixed gain, as used for SSB */
/* Field order: the lists in rms.js (OUTPUT_FIELDS). */
typedef struct {
  double fastPower, floorPower, modBasePower, refPower, procPower, gain, pauseGain, seen, hang, quiet, active, highEvidence, trusted, limited;
  double fs, aFast, aModBase, aOutput, aSlow, aReset, aGainDown, aGainUp, pauseClose, pauseOpen;
  double gatePower, gateGain, gateOpened, gateCount, gateUp, gateDown, gateTh, gateClose, gateFloor, gateHold, gateOpenAlpha, gateCloseAlpha;
  double manualGain, fade, peakGain, limitedCount, bypass, manualTarget, manualAlpha, fadeTarget, fadeRate, peakAttack, peakRelease;
  double sharpBlend, sharpRested, bandMix, sharpAlpha, bandOn, bandMixAlpha;
  double level0, level2, aFloorStart, aFloorDown, aFloorActive, aFloorIdle, gateOn, order8;
} Output;
void EXPORT(output)(const float *in, const float *reference, int n, Output *s, Biquad *f, float *out, float *pre) {
  Biquad *hs = f + 4;
  for (int i = 0; i < n; i++) {
    const double x = finite(in[i]) ? in[i] : 0, original = reference && finite(reference[i]) ? reference[i] : x;
    const double pow = original * original;
    s->fastPower += (pow - s->fastPower) * s->aFast;
    const double p = s->fastPower; const int calibrating = s->seen < s->fs * .60;
    if (calibrating) s->modBasePower = p; else s->modBasePower += (p - s->modBasePower) * s->aModBase;
    const double modulation = max(1e-10, s->fastPower) / max(1e-10, s->modBasePower);
    s->seen++;
    s->floorPower += (p - s->floorPower) * (calibrating ? s->aFloorStart : p < s->floorPower ? s->aFloorDown : s->active ? s->aFloorActive : s->aFloorIdle);
    const double ratio = s->fastPower / max(1e-10, s->floorPower);
    const int evidence = !calibrating && p > 1e-8 && (ratio > 2.2 || modulation > 1.0715193052376);
    const int strong = evidence && (ratio > 4.0 || modulation > 1.6218100973589);
    s->highEvidence = strong ? min(s->fs, s->highEvidence + 1) : max(0, s->highEvidence - 3);
    if (s->highEvidence > s->fs * .075) s->trusted = 1;
    if (s->quiet > s->fs * 8) s->trusted = 0;
    if (evidence) s->hang = __builtin_floor(.24 * s->fs + .5); else if (s->hang > 0) s->hang--;
    s->active = s->hang > 0; s->quiet = s->active ? 0 : s->quiet + 1;
    s->level0 += (pow - s->level0) * s->aOutput;
    if (s->active) { s->refPower += (original * original - s->refPower) * s->aSlow; s->procPower += (x * x - s->procPower) * s->aSlow; }
    s->gain += (1 - s->gain) * (!s->active && s->quiet > s->fs * 8.0 && s->gain > 1 ? s->aReset : 1 < s->gain ? s->aGainDown : s->aGainUp);
    s->pauseGain += (1 - s->pauseGain) * (1 < s->pauseGain ? s->pauseClose : s->pauseOpen);
    double y = x;
    if (!s->bypass && s->gateOn) {
      const double e = x * x; s->gatePower += (e - s->gatePower) * (e > s->gatePower ? s->gateUp : s->gateDown);
      const double env = SQRT(max(s->gatePower, 1e-14));
      if (env >= s->gateTh) { s->gateOpened = 1; s->gateCount = 0; }
      else if (s->gateOpened) { if (env < s->gateClose) { if (++s->gateCount > s->gateHold) s->gateOpened = 0; } else s->gateCount = 0; }
      const double target = s->gateOpened ? 1 : s->gateFloor;
      s->gateGain += (target - s->gateGain) * (target > s->gateGain ? s->gateOpenAlpha : s->gateCloseAlpha);
      y = x * s->gateGain;
    }
    if (pre) pre[i] = (float)y;
    s->manualGain += (s->manualTarget - s->manualGain) * s->manualAlpha;
    y *= s->manualGain;
    if (s->fadeTarget > s->fade) s->fade = min(s->fadeTarget, s->fade + s->fadeRate);
    else if (s->fadeTarget < s->fade) s->fade = max(s->fadeTarget, s->fade - s->fadeRate);
    y *= s->fade;
    const double demand = ABS(y), peakTarget = demand > .87 ? .87 / demand : 1;
    s->peakGain += (peakTarget - s->peakGain) * (peakTarget < s->peakGain ? s->peakAttack : s->peakRelease);
    y *= s->peakGain;
    const double peak = ABS(y);
    if (peak > .82) s->limitedCount++;
    s->limited = peak > .82;
    if (peak > .82) y = (y < 0 ? -1 : 1) * (.82 + .165 * (1 - m_exp(-(peak - .82) / .165)));
    double band = y; for (int k = 0; k < 4; k++) band = tick(f + k, band);
    if (s->order8 || s->sharpBlend >= 1e-6) {
      double sharp = y; for (int k = 0; k < 8; k++) sharp = tick(hs + k, sharp);
      s->sharpRested = 0; s->sharpBlend += ((s->order8 ? 1 : 0) - s->sharpBlend) * s->sharpAlpha;
      band = band + (sharp - band) * s->sharpBlend;
    } else if (!s->sharpRested) { s->sharpBlend = 0; s->sharpRested = 1; for (int k = 0; k < 8; k++) hs[k].z1 = hs[k].z2 = 0; }
    s->bandMix += ((s->bandOn ? 1 : 0) - s->bandMix) * s->bandMixAlpha;
    const double filtered = y + (band - y) * s->bandMix, ap = ABS(filtered);
    out[i] = (float)(ap > .90 ? (filtered < 0 ? -1 : 1) * (.90 + .084 * (1 - m_exp(-(ap - .90) / .084))) : filtered);
    s->level2 += ((double)out[i] * out[i] - s->level2) * s->aOutput;
  }
}

/* neural_suppression.js: alignment search and playback blend */
double EXPORT(correlate)(double last, int lag, int step, int mask, const float *raw, const float *enhanced, const double *stamps) {
  double xy = 0, xx = 0, yy = 0; int n = 0;
  for (int j = 0; j < 6000; j += step) {
    const i64 t = (i64)last - j; const int k = t & mask;
    if (stamps[k] != t) continue;
    const double x = raw[(t - lag) & mask], y = enhanced[k];
    xy += x * y; xx += x * x; yy += y * y; n++;
  }
  return n > 6000. / step * .8 ? xy / SQRT(xx * yy + 1e-18) : 0;
}
/* Field order: NEURAL_FIELDS in neural_suppression.js. */
typedef struct {
  double samples, packetIndex, lagFade, inputPeak, checked, misses, played, missing, dropouts, inDropout, availableMix, softLP, softLP2, rawPower, neuralPower, blend, mix;
  double fs, packetSize, delay, lag, previousLag, availableAlpha, energyAlpha, wetAlpha, bypass, adaptive, wet;
  double guardGain, guardLimited, guardAttack, guardRelease;
  double guard, soft, softAlpha, softAmount, aim, mixAlpha;
} Neural;
/* Returns after a complete packet, so that the page's worker receives it. */
int EXPORT(neural)(const double *in, int from, int n, Neural *s, int mask, float *raw, const float *enhanced, const double *stamps,
                   float *outgoing, float *out, float *reference) {
  int i = from;
  while (i < n) {
    const double x = in[i]; const i64 now = (i64)s->samples++;
    s->inputPeak = max(ABS(x), s->inputPeak * .99985);
    raw[now & mask] = (float)x;
    double model = x;
    if (s->guard) {
      const double peak = ABS(x), target = peak > .70 ? .70 / max(peak, 1e-12) : 1;
      s->guardGain += (target - s->guardGain) * (target < s->guardGain ? s->guardAttack : s->guardRelease);
      model = x * s->guardGain;
      const double a = ABS(model);
      if (a > .78) { model = (model < 0 ? -1 : 1) * (.78 + .16 * (1 - m_exp(-(a - .78) / .16))); s->guardLimited++; }
    }
    outgoing[(int)s->packetIndex++] = (float)model;
    const i64 index = now - (i64)s->delay; double original = 0, processed = 0; int available = 0;
    if (index >= 0) {
      const int k = index & mask;
      original = raw[(index - (i64)s->lag) & mask];
      if (s->lagFade > 0) {
        const double old = raw[(index - (i64)s->previousLag) & mask], fraction = s->lagFade / (s->fs * .020);
        original = original * (1 - fraction) + old * fraction; s->lagFade--;
      }
      available = stamps[k] == index; processed = available ? enhanced[k] : original;
      if (index % (i64)s->packetSize == 0) { s->checked++; if (!available) s->misses++; }
    }
    if (index >= s->fs) { s->played++; if (!available) { s->missing++; if (!s->inDropout) s->dropouts++; } s->inDropout = !available; }
    s->availableMix += ((available ? 1 : 0) - s->availableMix) * s->availableAlpha;
    double neural = original * (1 - s->availableMix) + processed * s->availableMix;
    if (s->soft) {
      s->softLP += (neural - s->softLP) * s->softAlpha; s->softLP2 += (s->softLP - s->softLP2) * s->softAlpha;
      neural = neural * (1 - s->softAmount) + s->softLP2 * s->softAmount;
    } else s->softLP = s->softLP2 = neural;
    s->rawPower += s->energyAlpha * (original * original - s->rawPower);
    s->neuralPower += s->energyAlpha * (neural * neural - s->neuralPower);
    s->blend += (s->aim - s->blend) * s->wetAlpha;
    s->mix += ((s->bypass ? 0 : s->adaptive ? s->blend : s->wet) - s->mix) * s->mixAlpha;
    out[i] = (float)(original * (1 - s->mix) + neural * s->mix); reference[i] = (float)original;
    i++;
    if (s->packetIndex == s->packetSize) return i;
  }
  return i;
}
void EXPORT(receive)(const float *audio, int n, double start, double samples, double delay, int mask, float *enhanced, double *stamps) {
  for (int i = 0; i < n; i++) {
    const double at = start + i; const int k = (i64)at & mask;
    if (at >= samples - mask && at < samples + delay) { enhanced[k] = audio[i]; stamps[k] = at; }
  }
}
