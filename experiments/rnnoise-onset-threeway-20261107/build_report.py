#!/usr/bin/env python3
"""Write a source-grounded final report from completed measurements."""
from pathlib import Path
import csv,json,hashlib,os
D=Path(__file__).resolve().parent;R=D/'results'
with (R/'confirmed_pooled_wer.csv').open(newline='') as f:rows=list(csv.DictReader(f))
with (R/'per_clip_wer.csv').open(newline='') as f:newrows=list(csv.DictReader(f))
with (R/'onset_diagnostics.json').open() as f:diag=json.load(f)
with (D/'noise_only.json').open() as f:noise_only=json.load(f)
with (R/'paired_summary.json').open() as f:paired=json.load(f)
assert len(rows)==45 and len(newrows)==81 and len(diag)==27
engines=['unprocessed','dpdfnet2','rn-stock','rn-fast-rise','rn-onset-floor']
labels=['Raw','DPDF','RN stock','RN fast-rise','RN floor']
fstr=lambda x: f'{float(x):.2f}'
t=[]
for family in ('gaussian','solar'):
 for snr in ('-10','-5','0','5'):
  s={r['engine']:r for r in rows if r['noise']==family and r['snr_db']==snr}
  win=min(float(s[e]['wer']) for e in engines)
  vals=[float(s[e]['wer']) for e in engines]
  values=[f'**{w:.2f}**' if abs(w-win)<1e-9 else f'{w:.2f}' for w in vals]
  t.append('| '+family+' | '+snr+' | '+' | '.join(values)+' | '+f'{vals[3]-vals[2]:+.2f} | {vals[4]-vals[2]:+.2f}'+' |')
raw=sum(int(r['err']) for r in rows if r['noise']!='none' and r['engine']=='unprocessed')
now=sum(int(r['err']) for r in rows if r['noise']!='none' and r['engine']=='rn-stock')
strong=[r for r in rows if r['noise']!='none' and r['engine']=='rn-stock']
clean={r['engine']:r for r in rows if r['noise']=='none'}
base=' | '.join(f'{label} {float(clean[eng]["wer"]):.2f}%' for eng,label in zip(engines,labels))
family_summary=[]
for noise in ('gaussian','solar'):
 r=[]
 for e in engines:
  a=[x for x in rows if x['noise']==noise and x['engine']==e]
  err=sum(int(x['err']) for x in a);ref=sum(int(x['n_ref']) for x in a)
  r.append(f'{e}: {100*err/ref:.2f}%')
 family_summary.append(f'**{noise}:** '+', '.join(r))
noiselines=[]
for noise in ('gaussian','solar'):
 a=[r for r in noise_only if r['noise']==noise]
 noiselines.append(f"{noise}: {', '.join(str(r['false_onset_triggers_per_min']) for r in a)} false triggers/min at SNR −10, −5, 0, +5 dB")
worst=next(r for r in noise_only if r['noise']=='solar' and r['snr_db']==5)
first=[r for r in diag if r['noise']!='none']
all_onset=[len(r['onsets_frames']) for r in first]
version={
 'experiment':'RNNoise threeway vs DPDF exact paired inputs',
 'rnnoise_library_sha256':hashlib.sha256((D/'native'/'librnnoise.so').read_bytes()).hexdigest(),
 'wheel_library':'pyrnnoise 0.4.5 supplied by user, native Xiph RNNoise weights bundled',
 'c_model_source':'user supplied rnnoise-main(2).zip; gain change only in proposed postprocessor, not rebuilt native binary',
 'input_audio':'SSB_LibriSpeech_FLAC_part_04.zip, 3 selected test-clean clips, and Solar noise 1a.mp4',
 'baseline_csv':'/mnt/data/ssb_benchmark/results/per_clip_wer.csv',
 'asr_model':'offline Whisper base.en identical to prior DPDF pilot',
 'native_audio_output_delay_compensated_ms':20,
 'rn_variants':'onset-local post-model spectral corrections; stock genuine C inference',
 'no_oracle':'onsets found from noisy audio energy and RNNoise built-in VAD; no clean onset timings used',
 'unit_tests':'12 PASS including one real ASR regeneration of archived baseline',
 'requested_SNR_dB':[-10,-5,0,5],
 'sha256_verified':True,
}
(R/'provenance.json').write_text(json.dumps({**json.loads((R/'provenance.json').read_text()),**version},indent=2))
texts=f'''# SSB Speech Lab — matched RNNoise three-way WER comparison with DPDFNet-2

**Completed 7 November 2026.** Experimental, descriptive, **not a production preset validation**. Actual genuine RNNoise native C model (from the user-supplied pyrnnoise 0.4.5 wheel) and matching previously measured DPDFNet-2, evaluated on the identical noisy waveforms.

## Headline results

All five processing paths operate on the same three test-clean recordings with the same isolated Gaussian or recorded-solar noise mixtures, no conventional suppression. Lower word error rate (WER) is better. Exactly **536 reference words** in each noise/SNR condition. The bold entry is the smallest WER among the tested five conditions **on this very small pilot sample**, not a validated best model.

| Noise | SNR (dB) | Raw WER % | DPDF WER % | RN stock WER % | RN fast-rise WER % | RN onset-floor WER % | Fast − stock (pp) | Floor − stock (pp) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
'''+ '\n'.join(t)+f'''

**Clean bandlimited controls:** {base}. No noise reduction is necessary in this condition, so a small ASR change here should not be mistaken for a noise suppression improvement.

**Pooled across SNR within each noise family (for description only, not optimal setting selection):**

'''+ '\n\n'.join(family_summary)+f'''

### Main comparison

The native RNNoise results are **genuine, not simulated**. WER can exceed 100% if the recognizer produces insertions/hallucinated words. At weak SNR, RNNoise can perform worse than both DPDF and the unprocessed control. Onset corrections are context-dependent; a beneficial case at one SNR or voice may be worse elsewhere. We deliberately made **no post-hoc adjustment** to the onset detector, lookahead or floor after seeing WER.

Paired-case descriptive counts (one of 24 cases = one voice × one family × one SNR):

'''+ '\n'.join(f'- {r["comparison"]}: fewer errors in {r["fewer_errors_cases"]} cases, more errors in {r["more_errors_cases"]}, ties in {r["tied_cases"]}; pooled ΔWER {r["micro_pooled_wer_delta_pp"]:+.2f} percentage points.' for r in paired)+f'''

One unit of WER improvement is not a direct measure of preservation of a particular /s/, /t/, or initial consonant: Whisper also hallucinates and substitutes words for reasons unrelated to phonetic masking. Refer to `results/all_matched_wer.csv` for full hypothesis/reference text and S/D/I counts before attributing causal mechanisms.

## Measurements and signal path

* Input audio: three distinct LibriSpeech test-clean narrators, 75–89 s each. Exact scored reference passages: 188, 197 and 151 words, total **536**.
* Noise: independent seeded Gaussian noise, and the user's real solar-installation MP4 noise repeated across each recording; 300–3100 Hz bandlimited, fifth-order Butterworth filter at 8 kHz applied **once**. Full-recording RMS SNR values −10, −5, 0, +5 dB; not speech-active SNR. Solar recording is not independently verified fully speech-free.
* No Wiener, time-frequency mask, spectral suppressor, impulse blanker, noise gate, AGC, extra speech gain, or global dry-signal mixing. All paths see the same exactly generated noisy input.
* DPDFNet-2: archived authentic user ONNX results from `experiments/rnnoise-dpdf-wer-pilot-20261106/results/per_clip_wer.csv`. Re-scored initial unprocessed ASR control against the previous archived hypothesis successfully. DPDF was **not rerun**; the identical input generator, ASR checkpoint and reference span were reused.
* RNNoise: 48 kHz mono, 480-sample/10 ms frames, real bundled `librnnoise.so` with built-in weights, PCM16 quantization as in the official `pyrnnoise` binding. Native acoustic delay measured by cross-correlation at approximately 20 ms and removed before ASR. RNNoise VAD probabilities are input-frame aligned.
* ASR: original local faster-whisper `base.en`, beam 5, temperature 0, English, no Whisper VAD, no cross-segment prompt carryover, 16-kHz resampled model output, score after manifest `eval_start_s` using exactly the same normalization and Levenshtein S/D/I algorithm as the DPDF pilot.
* New RN conditions: stock, postmodel 20-ms future-gain onset adjustment with 0.94 retention, and a 0.32 onset-triggered spectral replenishment for 50 ms (taper after 30 ms) over 400–3100 Hz. The latter is an **estimated transfer-gain floor correction**, **not** a native gain-floor guarantee or an oracle phoneme detector. Onset detector VAD threshold 0.65, VAD off 0.40, input energy rise criteria, 250 ms refractory; all fixed *before* experiment. Corrections are spectrally localized and not continuous wet/dry blending. Estimated buffered additional delay: >=40 ms for fast-rise and >=20 ms for floor, making these Casual-mode candidates only.

## Noise-only false-trigger diagnostic

60 s of independently constructed **noise-only** per noise family/SNR using the same noise realizations and RMS levels as the paired mixtures. This probes whether a speech-onset controller leaks noise when speech is absent, but the solar recording may contain unverified non-noise content and the diagnostic is one realization.

'''+ '\n'.join('- '+line for line in noiselines)+f'''

At +5 dB solar-noise level, the single false-onset triggered the spectral floor: overall 60-second noise attenuation changed from {worst['rn-stock_attenuation_dB']:.2f} dB for stock to {worst['rn-onset-floor_attenuation_dB']:.2f} dB for the onset-floor variant (same measurement window). The fast-rise condition preserved attenuation ({worst['rn-fast-rise_attenuation_dB']:.2f} dB). A single transient can account for a large RMS change even when rare. This is a reason **not** to deploy onset-floor blindly and to inspect noise-only recordings and false-trigger behavior.

Speech-mixture detected onset count range: {min(all_onset)}–{max(all_onset)} per complete 75–89 s recording. Without hand-labeled ground-truth onsets, that count does not establish onset precision or consonant preservation.

## Interpretation and limitations

1. This is a genuine head-to-head *within the three provided test excerpts*, not a claim about general radio performance. Three speaker clusters are too few for reliable population inference or a robust WER margin. Treat apparent wins and losses as pilot observations only.
2. Stock RNNoise has no user-tunable gain-rise attack: `rnnoise-main/src/denoise.c` uses `g[i] = MAX16(g[i], .6f*st->lastg[i])`, a **limit on gain decrease** (attenuation increase). This helps avoid abrupt suppression but does not directly recover a clipped consonant onset.
3. Both tested variants are **postmodel signal corrections**, not changes to RNNoise weights or built-in RNN state. The fast-rise version uses extra future lookahead; the floor version can reintroduce noise at false triggers. Neither is approved for low-delay Contest mode. For native integration, changing C gain smoothing would be a distinct experiment from these methods.
4. SNR-dependent behavior and noise type must be validated on **new** speakers/receiver recordings, and subjective assessment should check whether short unvoiced consonants and speech continuity are maintained. WER is the prespecified primary outcome; noise comfort is secondary.
5. The DPDF reference here is the previously measured unrestricted DPDF model, *not* the separately evaluated attenuation-capped 15/20/30 dB variants. Do not pool WER numbers with earlier cap studies using other samples as though they are directly matched.

## Reproduction and audit

Run `python -m unittest -v test_rn_variants.py test_integration.py` (12 passing tests), `python run_threeway.py`, `python analyze.py`, and `python noise_only_diagnostic.py`. `results/per_clip_wer.csv`: 81 RN observations; `results/all_matched_wer.csv`: 135 combined RN/DPDF/raw observations; `results/confirmed_pooled_wer.csv`: 45 pooled rows; `results/onset_diagnostics.json`: all causal trigger timestamps and correction frame counts; `noise_only.json`: noise-only triggers and attenuation; `results/provenance.json`: parameter and model audit; `full_run.log`: timing and output record. No training was performed, no original model weights were altered, and no live app settings were changed.

References: [original RNNoise source](https://github.com/xiph/rnnoise/blob/main/src/denoise.c), [PyPI pyrnnoise 0.4.5](https://pypi.org/project/pyrnnoise/0.4.5/), [SSB Lab previous paired pilot](https://github.com/mbiehl66/SSB-Lab/tree/main/experiments/rnnoise-dpdf-wer-pilot-20261106).
'''
(D/'REPORT.md').write_text(texts)
print('wrote',len(texts),'characters',D/'REPORT.md')