/* Original SSB Lab training augmentation: slow, occasional voice-only QSB.
 * Header-only for the RNNoise C feature generator and isolated unit testing.
 * Use the same mixing/noise realization in the QSB and no-QSB ablations.
 */
#ifndef SSB_QSB_FADING_H
#define SSB_QSB_FADING_H

#include <math.h>
#include <stdint.h>

#define SSB_QSB_MAX_EVENTS 3
#define SSB_QSB_PI 3.14159265358979323846

typedef struct {
    int events;
    float deepest_db;
} SSBQSBStats;

typedef struct {
    uint32_t state;
} SSBQSBRng;

static uint32_t ssb_qsb_next(SSBQSBRng *rng) {
    uint32_t x = rng->state;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    rng->state = x;
    return x;
}

static float ssb_qsb_uniform(SSBQSBRng *rng) {
    return (ssb_qsb_next(rng) >> 8) * (1.0f/16777216.0f);
}

static float ssb_qsb_range(SSBQSBRng *rng, float lo, float hi) {
    return lo+(hi-lo)*ssb_qsb_uniform(rng);
}

/*
 * Attenuate only clean speech, AFTER choosing nominal mixture SNR and BEFORE
 * summing speech + independent receiver noise.  A fade changes instantaneous
 * SNR without allowing the noise amplitude to track the speech fade.
 *
 * prob: fraction of 20s feature sequences exposed to fading (0..1).
 * seed: independent from rand()/the generator's noise RNG for matched ablation.
 * Duration approx. 1.3..4.9 seconds; raised-cosine ramps avoid clicks.
 * Depth mostly 3..14 dB, with rare deeper (14..20 dB) events.
 * Return count of events; optionally report minimum individual-event depth.
 */
static int ssb_qsb_apply(float *speech, long n, int sample_rate,
                         uint32_t seed, float prob, SSBQSBStats *stats) {
    SSBQSBRng rng;
    int events, k;
    float deepest = 0.f;
    if (stats) { stats->events=0; stats->deepest_db=0.f; }
    if (!speech || n<=0 || sample_rate<=0 || prob<=0.f) return 0;
    /* Avalanche adjacent sequence seeds before the first uniform draw. */
    rng.state = (seed ? seed : 0x6D2B79F5u) + 0x9e3779b9u;
    rng.state ^= rng.state >> 16;
    rng.state *= 0x7feb352du;
    rng.state ^= rng.state >> 15;
    rng.state *= 0x846ca68bu;
    rng.state ^= rng.state >> 16;
    if (!rng.state) rng.state=0x6D2B79F5u;
    if (ssb_qsb_uniform(&rng) >= prob) return 0;
    events = 1;
    if (ssb_qsb_uniform(&rng)<.45f) events++;
    if (ssb_qsb_uniform(&rng)<.12f) events++;
    for (k=0;k<events;k++) {
        long start, in_n, hold_n, out_n, end, j;
        long segment_start, segment_end;
        float fade_in = ssb_qsb_range(&rng, .45f, 1.55f);
        float plateau = ssb_qsb_range(&rng, .30f, 1.55f);
        float fade_out = ssb_qsb_range(&rng, .55f, 1.75f);
        float depth = (ssb_qsb_uniform(&rng)<.07f)
            ? ssb_qsb_range(&rng, 14.f, 20.f)
            : ssb_qsb_range(&rng, 3.f, 14.f);
        float floor_gain = powf(10.f, -depth/20.f);
        long event_n;
        in_n = (long)(fade_in*sample_rate);
        hold_n = (long)(plateau*sample_rate);
        out_n = (long)(fade_out*sample_rate);
        event_n = in_n + hold_n + out_n;
        segment_start=((long)k*n)/events;
        segment_end=((long)(k+1)*n)/events;
        if (event_n >= segment_end-segment_start || in_n<2 || out_n<2) continue;
        /* Separate events into nonoverlapping regions; no accidental >20 dB fades. */
        start = segment_start+(long)(ssb_qsb_uniform(&rng)*(segment_end-segment_start-event_n));
        end = start+event_n;
        for (j=start;j<end;j++) {
            long t=j-start;
            float window, gain;
            if (t<in_n) {
                window=.5f-.5f*cosf((float)(SSB_QSB_PI*(double)t/in_n));
            } else if (t<in_n+hold_n) {
                window=1.f;
            } else {
                window=.5f+.5f*cosf((float)(SSB_QSB_PI*(double)(t-in_n-hold_n)/out_n));
            }
            gain=1.f-(1.f-floor_gain)*window;
            speech[j]*=gain;
        }
        if (depth>deepest) deepest=depth;
    }
    if (stats) { stats->events=events; stats->deepest_db=deepest; }
    return events;
}
#endif
