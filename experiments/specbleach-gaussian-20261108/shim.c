/* Thin C shim over libspecbleach 0.4.1 for the SSB evaluation harness.
 * Exists so Python never has to replicate the parameter struct layout. */
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "specbleach_denoiser.h"
#include "specbleach_version.h"

const char* sb_version(void) { return specbleach_get_version_string(); }

void* sb_init(uint32_t sample_rate, float frame_ms, uint32_t flags) {
  return (void*)specbleach_denoiser_initialize(sample_rate, frame_ms, flags);
}

void sb_free(void* h) { specbleach_denoiser_free((specbleach_denoiser*)h); }

int sb_configure(void* h, float reduction_gain, float smoothing_factor,
                 int smoothing_mode, float dftt_strength,
                 float whitening_factor, int adaptive_noise,
                 int noise_estimation_method, float masking_depth,
                 float suppression_strength, float aggressiveness,
                 float tonal_reduction_gain, int transient_protection,
                 float noise_profile_scale) {
  if (!h) return 0;
  SpecbleachDenoiserParameters p = specbleach_denoiser_get_default_parameters();
  p.learn_noise = SPECBLEACH_LEARN_OFF;
  p.residual_listen = false;
  p.reduction_gain = reduction_gain;
  p.smoothing_factor = smoothing_factor;
  p.smoothing_mode = (SpecbleachSmoothingMode)smoothing_mode;
  p.dftt_strength = dftt_strength;
  p.whitening_factor = whitening_factor;
  p.adaptive_noise = adaptive_noise != 0;
  p.noise_estimation_method =
      (SpecbleachNoiseEstimationMethod)noise_estimation_method;
  p.masking_depth = masking_depth;
  p.suppression_strength = suppression_strength;
  p.aggressiveness = aggressiveness;
  p.tonal_reduction_gain = tonal_reduction_gain;
  p.transient_protection_enable = transient_protection != 0;
  p.noise_profile_scale = noise_profile_scale;
  p.reduction_curve_enabled = false;
  return specbleach_denoiser_load_parameters(
             (specbleach_denoiser*)h, &p,
             (uint32_t)SPECBLEACH_PARAMETERS_SIZE)
             ? 1
             : 0;
}

int sb_process(void* h, uint32_t n, const float* in, float* out) {
  return specbleach_denoiser_process((specbleach_denoiser*)h, n, in, out) ? 1 : 0;
}

uint32_t sb_latency(void* h) {
  return specbleach_denoiser_get_latency((specbleach_denoiser*)h);
}
uint32_t sb_frame(void* h) {
  return specbleach_denoiser_get_frame_size((specbleach_denoiser*)h);
}
uint32_t sb_hop(void* h) { return specbleach_denoiser_get_hop_size((specbleach_denoiser*)h); }
uint32_t sb_fft(void* h) { return specbleach_denoiser_get_fft_size((specbleach_denoiser*)h); }
uint32_t sb_params_size(void) { return (uint32_t)SPECBLEACH_PARAMETERS_SIZE; }
