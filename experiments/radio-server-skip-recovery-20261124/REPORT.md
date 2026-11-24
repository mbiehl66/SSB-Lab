# Phase 21 — bounded state-preserving input shedding

2026-11-24. Implementation d381b8ddb4bb1047412035f08b81a8786689844f. User requested distributed omission of every third/fourth queued packet rather than consecutive omissions. Production defaults unchanged.

## Implementation
Experimental scheduled DPDF config dpdf_gap_policy reset (default), contiguous, stride3, stride4. Requires recover_inference=true for non-reset policies, 16 kHz checkpoint, 10 ms packet, calibrated lag 2654. At capacity only, discard already-expired completed results first, then expired inputs if necessary. Stride policy uses fixed absolute packet index modulo 3 or 4. If no matching expired packet exists, select oldest expired input rather than reset solely for lack of phase candidate; log stride_fallbacks. Never intentionally shed a timely input. If no expired packet can free space, existing hard failure/recovery applies. Preserve all DPDF backend state; after input gap withhold output for 2880 samples (60 ms), based on calibrated alignment. Bound skipped duration within an episode to 240 ms; above bound trigger existing recovery. No change to dry path, timestamps, model weights, suppression settings, RMS/VAD, transport or playback. Eight targeted tests passed including actual checkpoint. Integration into scheduled_neural committed, not full integrated server tested.

## Fixed-gap screen
Actual trained 16 kHz model; one 18-word LibriSpeech utterance 1284-1180-0003, Gaussian/furnace1/solar1, -5 dB engineering screen 6 gap durations 10/20/40/80/120/240 ms, four strategies. Full 15-condition five-SNR recognition screen for 80/120 ms gaps. Same noise prefix, measured activation + .5 s, same mixture hash, fault 1 s after speech onset. Offline DPDF backend with reconstructed causal aligned wet/dry blend (95% wet, 22 ms availability smoothing, mild two-pole softening), not full server front-end/RMS/VAD. Complete delayed scored speech, Whisper int8 beam1, no ASR VAD/context. Fixed availability intervals are hypothetical, not measured wall-time scheduling. Catch-up processes all input, withholds output during fault only. Skip preserves all state, withholds 60 ms after gap. Partial clears short-term overlap/converter but preserves ONNX state, same guard. Reset clears all state, 1200 ms guard. Mean relative RMS difference from uninterrupted at 80 ms catchup/skip/reset 13.91/17.79/54.81%, at 120 ms 16.74/19.8/55.9%. Partial no consistent advantage. Weighted WRR baseline 77.037%; 80 ms catchup/skip/partial/reset 73.796/76.296/75.648/75.556%; 120 ms 76.389/77.917/76.620/73.750%. One utterance, no general inference.

## Equal-omission distributed screen
Same 15 conditions, same mixture hashes and cutoff. For each 80/120 ms nominal queue disturbance compare earliest consecutive omissions to every third/fourth in same window, matched count. Every gap starts 60 ms output guard; guards can overlap. 80 ms every third/fourth skips two packets (20 ms), 120 ms third skips four (40 ms), fourth skips three (30 ms). See distributed-summary.csv. Weighted WRR with 5/32.5/32.5/20/10% weights, equal noise representation. Third improves +2.9167 and +1.2037 pp versus count-matched contiguous; fourth +1.1111/-1.1574 pp. Distributed waveform error and duration of guard higher than contiguous. Recognition preliminary, one utterance repeated; no equivalence or production preference established. First candidate stride3, keep stride4 as comparator.

## Actual paced worker trials
Six seconds British radio recording, 600 ten-ms packets, 30 ms output-key buffer (20 ms after input availability), single deliberate 80/120 ms inference stall at key 200, actual checkpoint and recurrent state. Original reset/contiguous use 8 capacity; catchup 24; distributed 8 to provoke overload. One trial per policy/stall, sequential Linux trials; not actual Mac server, no VAD, no network, no audio playback. See fault-summary.csv. Both stride policies avoid all hard overflows/recovery resets, omit 1/5 inputs at 80/120 ms versus contiguous 5/10. 120 ms stride3/4 uses 2/3 phase fallbacks so not perfectly periodic. Longest unavailable output interval 100/110 and 160/140 ms respectively, reset 1540/1550 ms. Missing output keys are fallback to aligned dry in actual worklet, not lost speech samples. Catchup delivered neural packets exact; skipping changes the recurrent state and many delivered packets differ from reference. No quality claim from packet counts alone. Larger state queue preferable when catchup is feasible; shedding is emergency fallback, not routine strategy.

## Next Mac tests
Focus on observed 80/120 ms stall and overflow, not lengthy exhaustive hardware tests. Complete regression suite, matched recorded audio, 6–10 second fault trials (repeat 3 times) with 8 capacity to force overflow; compare reset/contiguous/stride3/stride4 and 24 capacity catchup. Confirm injected fault, log actual skips, guard duration, fallback, queue recovery, late/missing outputs, true reset and waveform; run same finalists under 24 capacity. Actual scheduled worklet/RMS/VAD and correct USB/LSB. Use complete aligned weighted WRR and listening on representative speech if selecting default; no arbitrary degradation tolerance. Short live IF smoke test only if needed. Preserve failed runs. No promotion until full-chain quality and reliability. No changes to main or solar.

Full raw JSON, ASR transcripts, scripts and tests exported in phase21_gap_recovery_validation.zip; summaries stored here.

## Phase 22 — Mac full-server 80/120 ms stall validation

Pulled and tested feature-branch commit `e9cf43a6a6e1d0229215f302c2022ee08fc1f91b`. The radio-server regression suite passed: 50 tests, 3 skipped (`raw/mac-regression.log`). The first sandboxed run could not bind local sockets; the saved final run used the temporary aiohttp path and local socket permission. No production defaults or model files were changed.

### Method

Used the same 8-second, 0 dB speech/noise input in every run. The source was LibriSpeech test-clean `1089-134686-0004` (“NUMBER TEN FRESH NELLY IS WAITING ON YOU GOOD NIGHT HUSBAND”), padded with deterministic filtered noise, then modulated as 12 kHz LSB IF. Input SHA-256: `64ed82c236f012b07024e2a90eb2c38d79a84d4f6df917f0f2b9b9b6ea0adaa3`; speech SHA-256: `5658bd6183a1360eca5f58d618ca2efbb5f1fdcd74332b849549e722cc65d6fe`. Each trial ran at real-time pace with 256-sample capture packets and the complete local path: `Capture` → `DSPWorker` → 12 kHz IF demodulation → AF bandpass → scheduled DPDF/output DSP → CNN-GRU VAD. Neural packets were 10 ms, VAD control was 40 ms, the test neural queue was eight packets, and automatic recovery was enabled. The actual DPDFNet8 checkpoint hash was `cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37`; CNN-GRU VAD hash was `e5b5b7eb56dc6278c689cb2f6811fad000580ec4ea82bacd617ec194b7eb63f0`.

Injected one sleep at DPDF call index 200 per trial, at the speech onset. Each 80 ms injection measured 80.1–85.1 ms; each 120 ms injection measured 121.1–125.0 ms. All 30 injections were confirmed: three replicates for reset, contiguous, stride3, and stride4 at both stall lengths, then three stride3 repeats at queue capacity 24 for each stall. A no-fault baseline was also run. The local replay uses the full server DSP processing path but no HTTP client, hardware playback, or live RF.

### Eight-packet results

| Policy | Stall | Hard overflows / model resets (3 reps) | Mean skipped inputs | Mean late neural packets | Mean neural-unavailable fallback | Longest run |
|---|---:|---:|---:|---:|---:|---:|
| Reset | 80 ms | 3 / 3 | 0 | 1.7 | 1,530 ms | 1,530 ms |
| Contiguous | 80 ms | 0 / 0 | 5 | 1.7 | 121 ms | 120 ms |
| Stride3 | 80 ms | 0 / 0 | 1 | 3.0 | 100 ms | 100 ms |
| Stride4 | 80 ms | 0 / 0 | 1 | 3.3 | 100 ms | 100 ms |
| Reset | 120 ms | 3 / 3 | 0 | 0 | 1,533 ms | 1,530–1,540 ms |
| Contiguous | 120 ms | 0 / 0 | 5 | 2.0 | 126 ms | 125–130 ms |
| Stride3 | 120 ms | 0 / 0 | 5 | 1.0 | 160 ms | 160 ms |
| Stride4 | 120 ms | 0 / 0 | 5 | 1.0 | 140 ms | 140 ms |

The reset path reliably overflowed and restarted the model. Its approximately 1.53-second dry fallback matches the configured 1.2-second restart warm-up plus the injected stall and scheduling/guard time. Each state-preserving policy avoided hard inference overflow and model reset. At 80 ms, stride3/4 shed fewer expired inputs than contiguous and shortened measured fallback from about 121 to 100 ms. At 120 ms, all three skipped five inputs; stride3 had a longer fallback (160 ms) than contiguous (126 ms), while stride4 was intermediate (140 ms). The 120 ms stride tests used phase fallbacks (2 for stride3, 3 for stride4 across each run), so these were not perfectly periodic omissions.

All 24 queue-eight injections completed and no VAD queue overflow, missed control deadline, or late VAD result was recorded. DPDF alignment relative to the configured 85.292 ms model-plus-buffer delay was stable within about 4.65 ms for state-preserving policies. Output remained sample-sequence aligned in most trials. One reset/80 ms replicate had 10 upstream capture-worker input evictions and 40 missing processed packet sequences; these are preserved as a separate server-worker loss, not attributed to inference policy. There were isolated processed-delivery expirations in contiguous and stride4 runs.

### Preferred stride3 at 24 packets

The larger queue avoided hard inference overflow, model resets, and skipped inputs in all six repeats. It did not improve timely output:

- 80 ms: 10–14 late neural packets per run; 90–130 ms unavailable fallback (mean 106 ms). One run also expired 22 processed packets at the server delivery-age limit.
- 120 ms: 19–43 late neural packets per run; 139–406 ms unavailable fallback (mean 239 ms; longest run up to 193 ms). The server expired 3–25 processed packets in each repeat. One run also had a single upstream input eviction and receiver reset. VAD had one missed/late control result at 80 ms and two at 120 ms across the three repeats; one VAD inference took 91.9 ms.

Thus capacity 24 trades overflow/reset avoidance for stale-result backlog and downstream delivery loss under this real-time local workload. It is not a preferred setting for the current full chain. Keep shedding opt-in; do not promote stride3 or a larger queue as a default from this small screen.

### Paired speech comparison

Saved baseline and first-replicate recovered speech excerpts under `raw/mac-full-server/listening/`. A small paired Whisper base.en int8 CPU, beam-1 WRR screen used the same complete delay-aligned utterance at one 0 dB SNR (11 reference words): baseline WRR 72.7% / WER 36.4%; reset first replicates 81.8% / 18.2%; contiguous/stride3/stride4 at capacity 8 were 72.7% / 27.3%; stride3 at capacity 24 was 72.7% WRR at both stalls, with WER 27.3% at 80 ms and 36.4% at 120 ms. These are descriptive outcomes from one utterance and one SNR; the established five-SNR weighted WRR was not estimated here. They do not establish that resetting is better. Audio excerpts are retained for a human paired listening review; no human perceptual rating was collected in this run.

### Artifacts and limits

`raw/mac-full-server/summary.json` contains all per-block scheduler timelines, worker states, injection timings, waveform-comparison metrics, alignment checks, and WRR text. First-replicate delay-aligned excerpts and the baseline are saved as float WAV files under `raw/mac-full-server/listening/`. `trial-summary.csv`, `policy-summary.csv`, and `analysis.json` recompute missed-sample totals across monitor resets. `validate_full_server_gap_policies.py` and `analyze_full_server_results.py` reproduce the run and aggregation. The temporary faster-whisper installation and VAD copy are under `/private/tmp`, not repository dependencies.

These results come from one transcript-backed synthetic IF modulation, one machine, and three replicates per condition. They do not test live RF, LAN/iPad clients, speaker playback, or broad intelligibility. Output delivery expirations in some runs are server-side freshness drops; inference misses are reported separately. Production defaults remain unchanged.
