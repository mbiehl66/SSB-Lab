#ifndef NR_MVDR_H
#define NR_MVDR_H
#include <stdint.h>
#define NR_BINS 129
#define NR_HISTORY 4
#define NR_BLOCK 125
#define NR_BLOCKS 6
typedef struct { float r,i; } nr_complex;
typedef struct {
    nr_complex history[NR_HISTORY][NR_BINS], c1[NR_BINS], c2[NR_BINS];
    float c0[NR_BINS], power[NR_BINS], gain[NR_BINS];
    float initial[NR_BINS], block[NR_BINS], blocks[NR_BLOCKS][NR_BINS];
    float floor[NR_BINS];
    uint32_t frames, block_used, block_pos, in_block;
} nr_mvdr_state;
/* 8 kHz, periodic Hann 256, hop64, 129 positive-frequency bins.
   Input spectrum normalized by sum(window)=128, matching scipy STFT.
   No allocation, no extra lookahead; callers provide FFT and overlap-add.
   NR level 0 bypasses coefficients exactly while tracking mixture state.
   Invalid level returns -1 without changing state or output. In-place OK. */
void nr_mvdr_init(nr_mvdr_state *s);
float nr_mvdr_exponent(unsigned level);
int nr_mvdr_frame(nr_mvdr_state *s,const nr_complex in[NR_BINS],nr_complex out[NR_BINS],unsigned level);
#endif
