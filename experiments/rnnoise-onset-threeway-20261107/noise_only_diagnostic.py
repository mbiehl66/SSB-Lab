"""Auxiliary noise-only false onset diagnostic; not a speech WER experiment."""
from __future__ import annotations
import csv, io, json
from zipfile import ZipFile
from pathlib import Path
import numpy as np
from scipy.signal import sosfilt
from paired_baseline import ARCHIVE, SAMPLE_IDS, BAND_SOS, load_source, prepare_input, solar_noise
from rn_variants import process_three, FS

rows=[]
with ZipFile(ARCHIVE) as z:
    manifest=list(csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/manifest.csv').decode())))
    cid=SAMPLE_IDS[0]
    _, clean=load_source(z,manifest,cid)
    band_clean=sosfilt(BAND_SOS,clean).astype(np.float32)
    solar=solar_noise()
    for noise in ('gaussian','solar'):
        for snr in (-10,-5,0,5):
            seed=20261106+int(cid.split('_')[1])*53+snr*109+(0 if noise=='gaussian' else 123)
            mixed=prepare_input(clean,noise,snr,np.random.default_rng(seed),solar)
            only=(mixed-band_clean)[:FS*60].astype(np.float32)
            out,diag=process_three(only)
            count=len(diag['onsets_frames'])
            row={'noise':noise,'snr_db':snr,'duration_s':len(only)/FS,
                'false_onset_triggers_per_min':count,
                'rn_stock_rms':float(np.sqrt(np.mean(out['rn-stock'].astype('float64')**2))),
                'original_noise_rms':float(np.sqrt(np.mean(only.astype('float64')**2))),
                'fast_modified_stft_frames':diag['fast']['modified_frames'],
                'floor_modified_stft_frames':diag['floor']['modified_frames'],
            }
            for k,wave in out.items():
                r=float(np.sqrt(np.mean(wave.astype('float64')**2)))
                row[k+'_attenuation_dB']=float(20*np.log10(max(row['original_noise_rms'],1e-12)/max(r,1e-12)))
            rows.append(row)
            print(row,flush=True)
Path('/mnt/data/rnnoise_threeway/noise_only.json').write_text(json.dumps(rows,indent=2))