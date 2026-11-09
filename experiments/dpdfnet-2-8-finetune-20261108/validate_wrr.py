"""Run speech-only ASR on fixed validation, select DPDF weights by weighted WRR.

Do not optimize by independent test-clean WRR. The selected ceiling policy is
fixed BEFORE final test; synthetic SNR labels are oracle metadata, not an SNR
estimator for live usage. Report WER alongside WRR to catch hallucinations.
"""
import json
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from scipy.signal import resample_poly
from score_asr import edits
from suppression_policy import ceiling_db, suppression_floor, weighted_wrr, SNR_WEIGHTS


def score_model_wrr(model, device, manifest_path, whisper_model):
    data=json.loads(Path(manifest_path).read_text()); rows=data['rows']
    if len(rows)!=8*len(SNR_WEIGHTS) or len(set(r['speaker'] for r in rows))!=8 or {int(r['snr_db']) for r in rows} != set(SNR_WEIGHTS):
        raise ValueError('Expected a complete 8-speaker × 5-SNR validation manifest')
    records=[]
    model.eval()
    for row in rows:
        audio,sr=sf.read(Path(manifest_path).parent / row['input'],dtype='float32')
        if sr!=8000:raise ValueError(f'Validation input not 8kHz: {sr}')
        with torch.inference_mode():
            tensor=torch.from_numpy(audio[None,:]).to(device)
            enhanced,_=model(tensor)
            pred=enhanced.squeeze().detach().cpu().numpy().astype(np.float32)
        if len(pred)!=len(audio):
            raise ValueError(f'PyTorch output length changed: {len(pred)} vs {len(audio)}')
        if not np.isfinite(pred).all():raise ValueError('Nonfinite validation output')
        cap=ceiling_db(row['snr_db'])
        # The model is trained on uncapped waveform objective; checkpoint
        # selection uses the *deployment-proposed capped output*.
        capped=suppression_floor(audio,pred,cap)
        skip=round(float(row['preroll_s'])*sr)
        asr_audio=resample_poly(capped[skip:],2,1).astype(np.float32)
        segments,_=whisper_model.transcribe(asr_audio,language='en',beam_size=2,
                                           vad_filter=False,condition_on_previous_text=False,temperature=0)
        hypothesis=' '.join(s.text.strip() for s in segments)
        d=edits(row['reference'],hypothesis)
        records.append({'name':row['name'],'speaker':row['speaker'],'snr_db':int(row['snr_db']),
                        'cap_db':cap,'reference':row['reference'],'hypothesis':hypothesis,**d})
    buckets={}
    for snr in SNR_WEIGHTS:
        cases=[r for r in records if r['snr_db']==snr]
        n=sum(r['N'] for r in cases);s=sum(r['S'] for r in cases);d=sum(r['D'] for r in cases);i=sum(r['I'] for r in cases)
        buckets[snr]={'N':n,'S':s,'D':d,'I':i,'WRR_pct':100*(n-s-d)/n,'WER_pct':100*(s+d+i)/n,
                      'cap_db':ceiling_db(snr),'speakers':len(cases)}
    wr=weighted_wrr({s:v['WRR_pct'] for s,v in buckets.items()})
    we=sum(v['WER_pct']*SNR_WEIGHTS[s] for s,v in buckets.items())
    return {'weighted_wrr_pct':wr,'weighted_wer_pct':we,'by_snr':{str(k):v for k,v in buckets.items()},
            'records':records}


def better_candidate(new, best, epsilon=1e-9):
    """First maximize WRR; only break true WRR ties using WER/insertions."""
    if best is None:return True
    if new['weighted_wrr_pct'] > best['weighted_wrr_pct']+epsilon:return True
    if abs(new['weighted_wrr_pct']-best['weighted_wrr_pct'])<=epsilon:
        return new['weighted_wer_pct'] < best['weighted_wer_pct']-epsilon
    return False