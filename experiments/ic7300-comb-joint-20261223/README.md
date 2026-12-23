# IC-7300 8 kHz comb validation and joint MVDR pilot — 2026-12-23

Local Git commit 8dee7950029886d9fec9549db91233f1603cb30a, verified complete bundle ic7300_comb_joint_20261223.bundle SHA256 bbcd4b8bc55b1850d0d921946aa6ed3297622e857c96963b2b72ff27f12935d8. Bundle includes prior code, new validate.py/joint.py, exact C kernel, full counts, hashes and hypotheses, summaries and logs. Remote report and anchor counts only; complete raw source/observations retained in bundle, not remotely transferred. Follow-up to remote fe961eca9e7ae7b3984e67d215d479d774e1d8b1. Four reused speakers and utterances, 68 reference words per anchor. 260 fresh recognition calls (100 solar, 80 furnace cap, 80 joint), 60 negative-control detector trials, all counts and input hashes verified. Same CT2 4.8.0, faster-whisper 1.2.1, model SHA256 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef, CPU int8 beam2 temp0 no VAD/previous text. H/N pooled by anchor -10/-5/0/+5/+10, weights .10/.325/.325/.20/.05. Same 8k common preprocessing; solar new mixtures with 10s lead/3s tail, 100ms crossfade loop and 17771 sample rotation per speaker index at 48k. Furnace matches prior inputs. No independent interference session. Solar bank locks after three supported scans within 1Hz, ranked prominence, 8Hz full-depth IIR with 150ms linear global fade; fixed after lock, no retuning/release/depth tracking. Not adaptive desktop filter. Furnace cap applies to selected teeth only, not retiring slots (60 max). Joint exact C kernel blobs 945fe24cb480f0c60cec227b8cdb8be84d34cfea and 1f98418dcf66220f9e91647b72dcc548c7566dc7 with periodic Hann FFT256 hop64 scipy STFT/ISTFT zero boundary and normalization; bypass max error <1e-7. Levels 13/10/8/5/3 selected by known nominal SNR, weaker equidistant ties, not auto live selection. Joint inputs and comb outputs verified identical to standalone. No component separation for joint output.

| Solar | Weighted WRR % | IR % | Pause attenuation dB | Speech attenuation dB | Mean teeth |
|---|---:|---:|---:|---:|---:|
| off |52.169118|30.919118|0|0|0|
| FFT2048 K60 |61.838235|7.022059|4.838713|.897809|47.75|
| FFT4096 K45 |61.139706|6.544118|4.947819|.920509|45|
| FFT4096 K60 |65.772059|6.875000|5.969978|1.054032|58|
| FFT8192 K60 |65.992647|29.080882|5.942459|1.081097|60|

All 20 acquisitions at every size; median lock 1.356/.712/1.224s for 2048/4096/8192. Solar1 zero locks and exact input/output hashes in all 60 trials.

| Furnace 1024/16ms | Weighted WRR % | IR % | Pause attenuation dB | Speech attenuation dB | Mean selected teeth |
|---|---:|---:|---:|---:|---:|
| cap16 |61.433824|6.801471|1.601026|.363088|15.899854|
| cap20 |61.139706|6.875000|1.685168|.390087|19.696686|
| cap24 |61.470588|6.470588|1.738935|.407601|22.475304|
| cap48 |61.764706|7.683824|1.757204|.411981|23.615198|

| Interference | Arm | WRR % | IR % | Pause attenuation dB |
|---|---|---:|---:|---:|
| solar | off |52.169118|30.919118|0|
| solar | comb |65.772059|6.875000|5.969978|
| solar | MVDR |59.963235|5.220588|17.355108|
| solar | combined |69.375000|106.764706|19.454148|
| furnace | off |55.367647|109.338235|0|
| furnace | comb cap48 |61.764706|7.683824|1.757204|
| furnace | MVDR |71.397059|6.507353|17.093761|
| furnace | combined cap48 |69.669118|5.625000|18.599315|

Pooled H/68 across anchors:
solar off 7/20/43/56/62; FFT2048 8/31/49/60/65; FFT4096K45 14/33/46/57/62; FFT4096K60 15/36/51/58/67; FFT8192 9/35/52/62/66; MVDR 7/31/46/60/61; combined 17/35/54/66/67.
furnace off 2/20/48/60/67; cap16 6/26/51/64/67; cap20 6/26/51/63/67; cap24 5/27/51/63/67; cap48 7/27/51/63/67; MVDR 12/41/55/64/67; combined 15/37/54/65/66.

Solar combined insertion outliers: speaker260 -10 dB 164 insertions and 2830 -5 dB 168, repeated ASR hallucinations, not measured audible artifacts. Cap16 combined not tested. Candidate FFT4096 K60, furnace cap16 standalone with small observed WRR loss; separate controls and evaluate weaker MVDR strength following comb using disjoint speech. No target DSP timing, live tuning/disappearance, human listening or independent interference recordings. No formal inference, no software branch changes.
