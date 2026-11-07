#ifndef RNNOISE_DATA_H
#define RNNOISE_DATA_H
/* TRAINING ONLY: network is never called by dump_features (-DTRAINING). */
typedef struct {int unused;} RNNoise;
#define CONV1_STATE_SIZE 1
#define CONV2_STATE_SIZE 1
#define GRU1_STATE_SIZE 1
#define GRU2_STATE_SIZE 1
#define GRU3_STATE_SIZE 1
#endif