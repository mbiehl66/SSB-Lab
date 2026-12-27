# Furnace retirement and depth validation

The current SSB Lab tracker is compared with a 10 ms retirement time constant (current 30 ms), softer weak-peak depth, both changes, and the earlier source-gated furnace tracker from commit 54b4300b068c5ee0b5947f57fce1dd5a0f5770de. Soft depth uses max(0.15,min(1,(score/8)^2)) in place of max(0.35,min(1,score/8)). Only the furnace retirement uses the shorter time constant. The old tracker is tested with the current surrounding app, including the current solar tracker in mixed noise.

| Condition | Current WRR | Fast | Soft | Both | Earlier gated |
|---|---:|---:|---:|---:|---:|
| Furnace | 45.86 | 46.82 | 45.61 | 47.26 | 47.01 |
| Mixed | 45.70 | 44.97 | 46.34 | 45.13 | 45.61 |

All values are weighted WRR percentages. For furnace, both minus current was +1.40 percentage points (paired 95% interval −0.62 to +4.09); gated minus current was +1.15 (−0.43 to +3.32). In mixed noise, both minus current was −0.57 (−3.01 to +2.10); gated minus current was −0.10 (−1.39 to +1.01). No variant demonstrated a consistent improvement. Current production code remains unchanged.

Eight speakers and six SNRs were reused from the parent app replay. All 384 new outputs were scored. The runner verifies input hashes and reference text against the parent baseline. It uses the parent WRR weights, beam-2 ASR and 10,000 paired speaker bootstrap draws. Weighted WER and per-SNR results are included in the CSVs. Reused speakers and source recordings limit generalization. Live listening and hardware were not tested.

The first pass omitted rebuilding generated worklets after editing the retirement source. Results here use the corrected, rebuilt worklets.

## Reproduction

Prepare the parent `ssb-final-app-validation-20261227` environment as described in its README. Place the files here in `validation/furnace_exp/` and `furnace_test.py` in `validation/repro/`. The earlier tracker is supplied as `old_furnace.js`. Run

```sh
python3 validation/furnace_exp/make_variants.py
python3 validation/repro/furnace_test.py
```

The runner resumes from `validation/furnace_results_v2/checkpoints/`. Remove those checkpoints when changing code or inputs. The included counts are the complete corrected run.
