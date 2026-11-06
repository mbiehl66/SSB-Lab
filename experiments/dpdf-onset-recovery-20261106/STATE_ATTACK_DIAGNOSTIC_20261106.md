# DPDFNet-2 attack / recurrent-state adaptation diagnostic — 6 Nov 2026

**Status:** exploratory negative result. ONNX weights, attenuation floor, receiver-band limiting and live application defaults unchanged.

## Motivation

The user noted that strong suppression is slow to recover when speech reappears after receiver hiss and prefers evaluating the *attack time* rather than revisiting the suppression ceiling. The previous oracle-onset experiment showed that lowering the post-model 30 dB attenuation ceiling to 15 dB had almost no median benefit in the first 50 ms. The present experiment therefore directly perturbs **DPDF's recurrent state evolution**, with **30 dB held constant** across all comparisons.

## Crucial distinction in v4.2.0

The app's `vad_stream.py` implements `SpeechState(attack_ms=40,hold_ms=120,release_ms=300)` but this VAD state is used for an output RMS gain guard, **not for DPDFNet-2 neural suppression**. The supplied DPDFNet-2 ONNX has streaming spectral and recurrent-state inputs/outputs; it **does not expose an attack time parameter**. Changing VAD attack from 40 to 10 ms would not directly affect neural state recovery. The DPDF input peak guard has a separate fast downward-gain 1.5 ms envelope and 550 ms upward-gain release but is off by default; it also is not a neural speech-onset attack control.

## Dataset / protocol

Four known LibriSpeech dev-clean voices (IDs 3170, 3536, 3752 and 3853), a single scored 29–33-word passage each, **124 words total**, each at **−5 dB SNR** using an independent deterministic Gaussian noise realization and the same 250–2950 Hz single-pass SSB bandwidth limitation as the preceding onset study. Each utterance follows 12 seconds of context including 10 seconds of noise-only warm-up. We use clean speech only to locate the true onset (at approximately 0.34–0.48 s after the target file boundary); this is an **oracle timing diagnostic**, not deployable causally. Model is the provided streaming 8 kHz DPDFNet-2; audio is resampled to 16 kHz and its previously measured ~40 ms output offset aligned. Offline Faster-Whisper base.en, beam=1, no ASR VAD and official LibriSpeech transcripts are used for WER. The experimental magnitude floor remains fixed **30 dB**. Noise attenuation measured on 0.5–2.0 seconds remains unchanged between onset interventions.

### Experiment A: repeated ONNX recurrent updates

For the first **60 or 120 ms** following the oracle onset, the ONNX model's recurrent state was updated twice or three times for each incoming **10-ms STFT frame** using the *same current frame*; only the final model frame was emitted. All other frames were processed normally. This is **an artificial rate-of-state-change intervention**, *not* a supported DPDF attack parameter. It increases inference work in the onset region.

| State update schedule | WER | Errors / 124 words | Median speech-projection gain, onset 0–50 ms | Average quiet attenuation |
|---|---:|---:|---:|---:|
| Normal DPDF / cap30 | 80.65% | 100 | 0.666 | 28.83 dB |
| 2 passes / first 60 ms | 86.29% | 107 | 0.252 | 28.83 dB |
| 2 passes / first 120 ms | 87.10% | 108 | −0.014 | 28.83 dB |
| 3 passes / first 60 ms | 83.06% | 103 | 0.012 | 28.83 dB |
| 3 passes / first 120 ms | 89.52% | 111 | −0.002 | 28.83 dB |

**Result: negative.** Accelerating the state with repeated frames reduced clean-correlated speech onset energy and worsened pooled WER. With four voices, these are descriptive, not statistically powered claims.

### Experiment B: partial/full recurrent-state reset at onset

Instead of replaying frames, the model's recurrent state is interpolated **once at the oracle onset** toward its ONNX metadata-defined initial state by 0%, 25%, 50% or 100%. Subsequent frames are processed normally. The ONNX state contains both normalization and recurrent portions, so resetting it is not necessarily a biologically or mechanically plausible short attack control. All comparison paths use the same 30 dB cap.

| Recurrent-state reset fraction | WER | Errors / 124 words | Median onset 0–50 ms gain | Average quiet attenuation |
|---|---:|---:|---:|---:|
| 0% (unchanged) | 80.65% | 100 | 0.666 | 28.83 dB |
| 25% | 82.26% | 102 | 0.611 | 28.83 dB |
| 50% | 85.48% | 106 | 0.744 | 28.83 dB |
| 100% | 84.68% | 105 | 0.529 | 28.83 dB |

**Result: also not positive.** A 50% reset increases the *median* onset speech projection but worsens pooled WER by 4.84 percentage points. A mere four voices make that increase uncertain and close to the newly adopted 5-percentage-point limit. Individual voices respond inconsistently. No intervention demonstrates an advantage over baseline.

## Interpretation

The problem is **not** a conventional adjustable attack/release time constant on the suppression ceiling. DPDFNet-2 has a recurrent and normalization state that is optimized by its training procedure. Arbitrarily accelerating updates or resetting the state destabilizes its onset response. The main model also emits speech-masked frames that cannot reliably be reconstructed by a downstream gain ramp. This result is compatible with the earlier finding of greater model onset suppression after silence.

This does not refute the perceptual report of sluggish onset. It eliminates two direct recurrent-state hacks that appeared plausible. More promising approaches are (i) a **causal speech-onset predictor** and enough look-ahead in Casual mode to protect initial frames, followed by testing with first-word error rates and consonant-preservation metrics, or (ii) **fine-tuning neural weights on frequent noise→speech transitions** and short, consonant-initial utterances. Neither is a deployed solution here.

## Limitations and safety against overclaiming

- Exactly four test narrators / one matched noise seed per narrator, one SNR (−5 dB), one bandwidth, brief scored passages. Results are *not* an independent holdout (same four voices studied in the preceding onset diagnostic).
- True onsets came from *clean reference speech*, unavailable in live radio reception.
- No first-word WER, human listening ratings, false-trigger/precision measures, multiple gap durations, or continuous receiver noise was evaluated in this run.
- Quiet-region noise attenuation remaining identical is expected: intervention occurs only after the onset, not during preceding noise.
- No strong causal conclusion about an optimal attack time can be drawn because these changes do not provide a normal, trained attack-time parameter.
- The 5 percentage-point WER tolerance is an engineering criterion; these results do not establish equivalence using confidence intervals.

## Source files

- `state_attack_probe.py` (repeated recurrent updates)
- `state_reset_probe.py` (partial recurrent reset)
- `attack_wer.csv` (all 20 matched observations, full ASR hypotheses)
- `state_reset_wer.csv` (all 16 matched observations, full ASR hypotheses)
- `preview/` (representative aligned FLACs for 3170 at −5 dB)

**No changes to SSB Speech Lab v4.2.0 processing defaults, ONNX checkpoint, or training weights.**