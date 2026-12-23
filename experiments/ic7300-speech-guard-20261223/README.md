# Causal speech-aware notch depth, 8 kHz — 2026-12-23

Executed in ChatGPT environment. Local full-history Git commit fe127b017ed1aa482cdb22fe6b4428db19cbd28d; verified bundle ic7300_speech_guard_20261223.bundle SHA256 308c121e809a26ae44789ec1a19917af8f4c5ec1a03d11e1fffc1d6dd0064001. Includes speech_guard/run.py, joint_guard.py, README, full raw counts/hypotheses, input/output hashes, anchor/summary CSVs and logs. Remote report and pooled anchor counts below; complete raw source and data preserved in bundle. Four additional radio speakers 8455-210777-0002, 4970-29093-0020, 5105-28240-0017, 8463-294828-0002, distinct from earlier radio and six desktop validation speakers; not verified disjoint from all historical studies. One confirmed recording per class (Solar2 SHA256 9bb453c355e3dc64269a309b7091dc723604a6a7b0e1eb39154986e29b7363b5, Furnace1 SHA256 345ee029b7e579152fdb4766e81c8859c01f7fde89aac5d4f81c1a8874d411d4). Solar 250–2950Hz, 10s lead/3s tail, crossfade repetition/rotation; furnace 250–3250Hz, 3s lead/1s tail, end segments; 48k preprocessing then 8k. 260 fresh recognition scores (80 each standalone solar/furnace, 100 joint solar), 20 matched inputs per class, 62 reference words per anchor. CT2 4.8.0/faster-whisper 1.2.1, Whisper base.en SHA256 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef, CPU int8 beam2 temperature0 no VAD/previous text. All rows complete and unique, H+S+D=N, input hashes matched and joint comb hashes identical to standalone. Pooled H/N and I/N at -10/-5/0/+5/+10, weights .10/.325/.325/.20/.05. Mixture-derived controls replayed on speech/noise separately for component diagnostics.

Controller: trailing Blackman FFT4096/100ms solar or FFT1024/16ms furnace. Minimum of six completed ~1s power-mean blocks per bin. Global current/floor passband power ratio maps linearly in dB from 1 to 6dB; local ratio ±110Hz around tooth excluding ±max(8Hz,width/2) maps 3 to 9dB. Multiply clipped evidence. Solar additionally excludes ±6Hz around acquired selected lattice teeth, applies no guard before acquisition, retains fixed 8Hz bank, 30ms depth smoothing and 150ms original global fade. Zero guard parity within 1e-10. Furnace 800Hz lower bound, 64 selected/128 total slots, .05 retirement, 30ms fade. Maximum reductions .35/.65 in depth parameter, not dB. No true SNR or clean speech supplied to guard. No extra FFT if detector runs continuously, but baseline frozen solar bank otherwise requires no periodic analysis. Six histories at 2049 float32 bins require 48KiB excluding working buffers. Offline harness with causal trailing analysis, no streaming/target parity or timing.

| Solar | WRR % | IR % | Pause dB | Speech loss dB | Component SNR gain dB |
|---|---:|---:|---:|---:|---:|
| off |46.451613|54.435484|0|0|0|
| fixed |54.233871|23.225806|5.993716|1.343835|4.692551|
| guard35 |58.104839|8.145161|5.993488|1.292254|4.439593|
| guard65 |55.524194|6.370968|5.991911|1.151327|3.922853|

| Furnace | WRR % | IR % | Pause dB | Speech loss dB | Component SNR gain dB |
|---|---:|---:|---:|---:|---:|
| off |59.032258|67.822581|0|0|0|
| fixed |61.290323|26.733871|1.734190|1.087058|.906054|
| guard35 |59.274194|3.588710|1.734111|1.043372|.917179|
| guard65 |60.846774|32.983871|1.734052|.994469|.928767|

| Joint solar | WRR % | IR % | Pause dB |
|---|---:|---:|---:|
| MVDR only |54.032258|2.096774|17.366676|
| fixed nominal |62.500000|4.838710|19.951031|
| fixed weak |61.612903|7.903226|17.332958|
| guard35 nominal |64.798387|5.201613|20.165486|
| guard35 weak |64.919355|6.129032|17.502894|

Joint uses exact C source blobs 945fe24cb480f0c60cec227b8cdb8be84d34cfea and 1f98418dcf66220f9e91647b72dcc548c7566dc7, FFT256/hop64 periodic Hann wrapper, nominal levels 13/10/8/5/3, weaker 10/7/5/2/1 by known nominal input SNR (not automatic live calibration).

Pooled H out of 62 at -10/-5/0/+5/+10:
solar off 2/11/33/56/62; fixed 4/22/37/55/61; guard35 9/23/40/58/61; guard65 6/21/38/58/61.
furnace off 3/26/40/59/61; fixed 2/30/40/60/61; guard35 2/28/40/57/61; guard65 2/31/40/57/61.
joint MVDR 6/19/41/52/60; fixed nominal 11/28/44/57/57; fixed weak 7/31/39/59/59; guard nominal 12/33/42/58/60; guard weak 7/30/48/56/60.
Solar mean guard (before multiplication by maximum reduction .35 or .65) during speech .075648/.168965/.293384/.434310/.562425; pauses .007298/.003592/.001392/.000609/.000323. Furnace speech .031363/.060154/.101745/.162050/.241241; pauses .001079/.000554/.000234/.000104/.000068.

Retain moderate solar guard candidate for replication; no furnace guard promotion. Solar component SNR gain declines despite improved WRR, as expected from returning some mixture energy; no inference of statistically significant or audible superiority. Nominal and weaker joint strengths effectively tied on this cohort; nominal has 2.66dB more pause attenuation, stronger at -10/-5, weak stronger at 0. No automatic switching. Next memory-efficient estimator, wider independent interference recordings, speech-start/noise changes, retuning, listening and timing. Harmonic continuation not tested. No firmware/software modification.
