# IC-7300 8 kHz speech preservation, restoration and weaker MVDR — 2026-12-23

Executed in ChatGPT environment. Local Git commit 1db73b2c9bb59851a8c3cb9f010927199830ab72, verified complete-history bundle ic7300_restoration_20261223.bundle SHA256 31eb6c1b262b3b47963e3ba251df3c2ac6922ba6cc46c902df6ee4b90be9209e. Includes restoration/study.py, README.md, full new counts with raw hypotheses and hashes, anchor tables, summary tables and logs. Remote report only; complete raw results and reproducible source are in bundle. 140 fresh ASR scores, 80 furnace and 60 solar, 20 paired mixtures each; all regenerated comb and input hashes match previous controls, no duplicate new cases, H+S+D=N. Same CT2 4.8.0/faster-whisper 1.2.1, Whisper base.en SHA256 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef, CPU int8 beam2, no VAD/previous text, temperature0. Pooled H/N weighted .10/.325/.325/.20/.05 at -10/-5/0/+5/+10. Furnace reuses fullband four speakers, 71 words per anchor, 250–3250Hz. Solar reuses original radio four speakers, 68 words per anchor, 250–2950Hz. One confirmed recording per class, no independent source or speaker holdout for this follow-up.

Furnace FFT1024/16ms, 64 selected/128 total slots, compare .002 vs .05 retirement at 800Hz boundary. For low .15/.35, detect 250–3250Hz and multiply depth parameter below 800Hz (not dB) by .15 or .35; may alter selection and matching near boundary. Restoration256 follows protected .05 comb. Solar FFT4096 K60 fixed bank, restoration256/1024. Offline centered Hann STFT N/4 hop on input and comb output, local attenuation ratio of three-frame smoothed powers, adjacent ±1..3 bins weighted by retention, subtract known lead residual noise estimate, speech evidence gate, gain bounded <=2, preserve filtered phase. Uses known noise-only lead, extra input STFT and centered frames; no streaming or added-latency claim. No erased phase reconstruction or component separation. Weaker exact C MVDR uses levels 10/7/5/2/1 vs 13/10/8/5/3 (nominal input SNR known, not automatic).

| Furnace arm | WRR % | IR % | Pause attenuation dB | Sections/sample |
|---|---:|---:|---:|---:|
| off |60.316901|72.147887|0|0|
|800/.05|58.556338|6.760563|1.750029|49.916285|
|800/.002 same cap|59.190141|7.570423|1.762903|66.864510|
|low .15|58.556338|69.507042|2.259493|58.397022|
|low .35|56.725352|4.929577|2.971853|60.527379|
|restore256|59.084507|5.845070|1.744058|49.916285|

Furnace pooled H out of 71 in anchor order: off 6/21/58/66/67; 800/.05 1/24/55/63/64; samecap .002 5/25/54/63/65; low .15 1/26/53/63/64; low .35 1/21/54/63/64; restore256 1/25/55/63/65. .05 retirement saves 25.35% section/sample work, loses .6338pp; not measured CPU. Low .15 has .51dB more pause suppression but high insertions and higher section count. Restoration adds .5282pp only, insufficient to promote.

| Solar arm | WRR % | IR % | Pause attenuation dB |
|---|---:|---:|---:|
|off|52.169118|30.919118|0|
|comb|65.772059|6.875000|5.969978|
|restore256|60.551471|9.117647|5.899280|
|restore1024|61.397059|7.132353|5.949219|
|MVDR only|59.963235|5.220588|17.355108|
|combined nominal|69.375000|106.764706|19.454148|
|combined weaker|67.389706|3.750000|16.898262|

Solar pooled H out of 68: off 7/20/43/56/62; comb 15/36/51/58/67; restore256 10/32/45/59/67; restore1024 10/37/43/57/67; MVDR 7/31/46/60/61; combined nominal 17/35/54/66/67; combined weaker 14/35/52/64/67. Combined weaker insertions 0/2/4/3/0 vs nominal 167/170/2/0/0. Lower insertions do not establish audible improvement. Reject tested solar restoration; retain protected furnace comb and .05 retirement candidate. Weaker MVDR candidate for listening and larger disjoint validation. No furnace MVDR strength sweep, hardware timing, live tuning, human listening, statistical equivalence or software change. See also December 21 solar speech recovery experiment, where temporal methods did not improve overall WRR.
