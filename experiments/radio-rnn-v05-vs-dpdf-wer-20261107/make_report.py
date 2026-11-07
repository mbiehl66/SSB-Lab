from pathlib import Path
import pandas as pd, json
R=Path(__file__).resolve().parent
D=pd.read_csv(R/'results/all_paired_wer.csv')
P=pd.read_csv(R/'results/compact_comparison.csv')
S=pd.read_csv(R/'results/overall.csv').set_index('engine')
N=D[D.noise=='none'].groupby('engine')[['n_ref','S','D','I','err']].sum()
N['wer_pct']=100*N.err/N.n_ref
W=D[D.noise!='none'].pivot(index=['clip_id','noise','snr_db'],columns='engine',values='err')
checks=[]
for engine in ['radio_v04_90','radio_v05_pure','radio_v05_90','radio_v05_85']:
 v=W[engine]-W['dpdfnet2']
 checks.append((engine,int((v>0).sum()),int((v<0).sum()),int((v==0).sum())))
labels={'unprocessed':'Raw','dpdfnet2':'DPDF-2','radio_v04_90':'Radio v0.4 (90%)','radio_v05_pure':'Radio v0.5 (100%)','radio_v05_90':'Radio v0.5 (90%)','radio_v05_85':'Radio v0.5 (85%)'}
lines=['| Noise | SNR | Raw | DPDF-2 | Radio v0.4 (90%) | Radio v0.5 (100%) | Radio v0.5 (90%) | Radio v0.5 (85%) |','|---|---:|---:|---:|---:|---:|---:|']
for _,r in P.iterrows():
 lines.append('| '+r['noise']+' | '+str(r['snr_db'])+' dB | '+' | '.join(f"{float(r[c]):.1f}%" for c in ['unprocessed','dpdfnet2','radio_v04_90','radio_v05_pure','radio_v05_90','radio_v05_85'])+' |')
clines=['| Engine | WER | S | D | I |','|---|---:|---:|---:|---:|']
for eng in ['unprocessed','dpdfnet2','radio_v04_90','radio_v05_pure','radio_v05_90','radio_v05_85']:
 r=S.loc[eng];clines.append(f'| {labels[eng]} | {r.wer_pct:.1f}% | {int(r.S)} | {int(r.D)} | {int(r.I)} |')
text=f'''# Radio RNN v0.4/v0.5 versus DPDFNet-2 — paired SSB WER evaluation

**Date:** 7 November 2026  
**Status:** Completed paired exploratory WER evaluation. Neither checkpoint nor live application modified.  
**Decisive criterion:** Word error rate (WER) from identical speech/noise mixtures and a single local Faster-Whisper base.en scoring environment, not STOI or perceived noise attenuation.

## Experimental design

- User-supplied genuine PyTorch `radio_v04.pt` and `radio_v05.pt` checkpoints from `SSB_Radio_RNN_v0_5_results(2).zip` were used with their own `code/radio_rnn.py` implementation. v0.5 is **not stock RNNoise**; it is an independent 8-kHz GRU mask denoiser. Its historic v0.5 project evaluation optimized STOI/ESTOI, not transcript WER.
- Three long LibriSpeech `test-clean` passages (speakers 260, 3729, 7127), **536 words** per noise/SNR condition. Each 60–80 s scored passage follows 10–18 s audio preceding the evaluation boundary. Three speakers are a small sample; repeated noise realizations are not independent speakers.
- Input: original clean 16-kHz FLAC -> 8-kHz resampling -> one shared causal 300–3100 Hz, order-5 Butterworth receive bandpass -> deterministic Gaussian hiss or provided `Solar noise 1a.mp4` interference, adjusted to input SNR −10, −5, 0, +5 dB; independent seed per speaker/condition.
- **Conventional suppression (Wiener, mask, spectral, gates) bypassed before all neural networks**, as specified by user. This is not the v0.5 training front end, which used a 250–2950 Hz four-pole bandpass, impulse blanker and interference processing; domain mismatch can contribute to its performance.
- DPDF: genuine supplied `dpdfnet2_8khz(1).onnx`, unmodified; standard pipeline's 50-ms observed alignment used, without an experimental magnitude cap or dry mix. This is **not** the user's separate experimental continuity-trained DPDF model 05, which is unavailable in this run.
- Radio v0.4: original 90% processed / 10% input blend. Radio v0.5: **unblended (100%)**, historic **90%**, and exploratory **85%** processed variants. The blends are separate exploratory conditions, not a requirement to blend DPDF.
- ASR: local Faster-Whisper base.en, `beam_size=5`, deterministic temperature=0, VAD off; all six conditions were re-scored in the **same runtime**. We detected a one-word difference on the clean control versus a previous experiment's archive, so we did not combine archived DPDF WER with the new Radio RNN scores.
- Word-level S/D/I are computed using a fixed normalization (lowercase with punctuation removed, apostrophes retained). WER = (S+D+I) / N.
- Input levels not normalized after processing; no test-case-specific model tuning. Full transcripts and measured error decompositions are archived.

## Results by noise/SNR

{chr(10).join(lines)}

## Pooled results: 24 noisy recording conditions (4,288 repeated reference-word instances)

{chr(10).join(clines)}

DPDF has fewer word errors than the four Radio RNN configurations in respectively: {', '.join(f'{e} {w}/24 (Radio wins {l}, ties {t})' for e,w,l,t in checks)}.

## Clean-speech control (536 reference words)

'''+ '\n'.join(f'- {labels[e]}: {float(N.loc[e,"wer_pct"]):.2f}% ({int(N.loc[e,"err"])} errors)' for e in ['unprocessed','dpdfnet2','radio_v04_90','radio_v05_pure','radio_v05_90','radio_v05_85'])+'''

## Diagnostic: output-level scaling

On one exploratory −10 dB Gaussian condition (speaker 260), the unblended v0.5 output was about 20.8 dB lower in RMS than the noisy input. Multiplying the processed output by 2, 4 or 8 **did not improve WER**: respectively 154.8%, 146.3% and 118.1%, compared with 97.3% without scaling. These are unvalidated single-recording diagnostics; they indicate that simple amplitude correction alone is insufficient.

## Interpretation / limitations

- The study tests **as-delivered Radio RNN v0.4/v0.5**, not an optimized future radio-denoising architecture. A model trained with its historic DSP front end may work differently if that same front end is restored. The current experiment deliberately obeys the project finding that DPDF performs better when fed directly rather than after conventional suppressors.
- Large WER values are real counts and can exceed 100% when Whisper inserts many words. Deletion/substitution/insertion counts and transcripts should be inspected rather than equating WER mechanically with actual audible consonant loss.
- Three voices are insufficient for reliable generalization or formal noninferiority inference. Synthetic Gaussian hiss and one recorded solar source do not cover strong adjacent-channel interference, real QSB, station-specific equalization, AGC, CW or live contest conditions.
- Repeated words across noise/SNR conditions are not independent observations. Descriptive pooled WER is not a confidence interval or a population performance guarantee.
- The default DPDF network used for this comparison is not the separate continuity-trained model 05. Future tests should include it when its checkpoint is available.
- The original v0.5 report concluded v0.5 did not clear its STOI-based promotion threshold and showed some high-frequency correlated-speech retention loss; the present WER study provides new, independent evidence on intelligibility, not a correction to that prior reported STOI.

## Reproduction and verification

- `compare_v05_wer.py` reconstructs the same mixture seeds and re-scores all six engines.
- `test_matched.py` independently verifies four component/integration conditions: checkpoint shapes, bit-stable GRU frame chunks, native no-blend and blend arithmetic, and near-exact archived WAV reproduction for v0.4/v0.5 (RMSE ~1.8–1.9×10⁻⁵, archived PCM-16).
- `analyze_results.py` checks exactly 162 matched results, word error accounting and six conditions for each of 27 clip/condition combinations.
- Results: `results/per_clip_wer.csv`, `results/all_paired_wer.csv`, `results/compact_comparison.csv`, `results/overall.csv`, `results/pooled_verified.csv`, `results/manifest.json`, plus fixed-input listening clips.
'''
(R/'REPORT.md').write_text(text)
print('WROTE',R/'REPORT.md','chars',len(text),'checks',checks)