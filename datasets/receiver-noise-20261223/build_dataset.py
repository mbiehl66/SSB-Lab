#!/usr/bin/env python3
"""Build lossless, non-overlapping excerpts and measurements from the supplied PCM WAVs."""
import argparse, csv, hashlib, json, zipfile
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from scipy.signal import welch

SOURCES = [
    ("af_furnace", "LiveAudio_2026-12-23_11-28-27_AF furnace.wav", "furnace_label", 10),
    ("af_noise", "LiveAudio_2026-12-23_11-30-48_AF noise.wav", "unspecified_noise_label", 5),
    ("af_40m_mixed", "LiveAudio_2026-12-23_11-34-15_AF 40m solar furnace voice.wav", "solar_furnace_voice_label", 10),
]
def sha(b): return hashlib.sha256(b).hexdigest()
def db(x): return float(20*np.log10(max(float(x), 1e-12)))
def stats(x, fs):
    a=x.astype(np.float64)/32768
    f,p=welch(a, fs=fs, nperseg=min(8192,len(a)))
    bands={}
    for lo,hi in [(0,250),(250,800),(800,1500),(1500,3000),(3000,8001)]:
        bands[f'{lo}-{min(hi,8000)}']=round(float(10*np.log10(max(np.sum(p[(f>=lo)&(f<hi)])*(f[1]-f[0]),1e-24))),3)
    return dict(rms_dbfs=round(db(np.sqrt(np.mean(a*a))),3), peak_dbfs=round(db(np.max(np.abs(a))),3),
                dc=round(float(np.mean(a)),8), clipped_samples=int(np.sum((x==-32768)|(x==32767))),
                band_power_dbfs=bands)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--source',type=Path,required=True,help='directory containing the three original WAVs')
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    rows=[]
    for key,name,label,seconds in SOURCES:
        src=args.source/name
        fs,x=wavfile.read(src)
        if fs!=16000 or x.dtype!=np.int16 or x.ndim!=1: raise ValueError(f'Unexpected format: {name}')
        dest=args.out/'originals'/f'{key}.wav'
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(src.read_bytes())
        rows.append(dict(id=key,kind='original',label=label,source_name=name,source_id=key,
                         path=str(dest.relative_to(args.out)),start_sample=0,end_sample=len(x),sample_rate=fs,
                         duration_s=len(x)/fs,sha256=sha(dest.read_bytes()),**stats(x,fs)))
        for i,start in enumerate(range(0,len(x),fs*seconds)):
            end=min(start+fs*seconds,len(x))
            # Merge a final fragment shorter than 2 seconds into the preceding excerpt.
            if end<len(x) and len(x)-end < 2*fs: end=len(x)
            if i and start>=len(x)-((len(x)%(fs*seconds)) or 0) and len(x)%(fs*seconds)<2*fs: break
            y=x[start:end]
            dest=args.out/'excerpts'/key/f'{key}_{start:09d}_{end:09d}.wav'
            dest.parent.mkdir(parents=True,exist_ok=True)
            wavfile.write(dest,fs,y)
            rows.append(dict(id=dest.stem,kind='excerpt',label=label,source_name=name,source_id=key,
                             path=str(dest.relative_to(args.out)),start_sample=start,end_sample=end,sample_rate=fs,
                             duration_s=len(y)/fs,sha256=sha(dest.read_bytes()),**stats(y,fs)))
    (args.out/'manifest.json').write_text(json.dumps(rows,indent=2)+'\n')
    fields=['id','kind','label','source_id','path','start_sample','end_sample','sample_rate','duration_s','sha256','rms_dbfs','peak_dbfs','dc','clipped_samples']
    with (args.out/'manifest.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    # Verify exact PCM coverage and hashes after writing.
    for key,_,_,_ in SOURCES:
        group=[r for r in rows if r['source_id']==key]
        orig=group[0]; excerpts=group[1:]
        fs,x=wavfile.read(args.out/orig['path'])
        assert excerpts[0]['start_sample']==0 and excerpts[-1]['end_sample']==len(x)
        assert all(a['end_sample']==b['start_sample'] for a,b in zip(excerpts,excerpts[1:]))
        for r in excerpts:
            p=args.out/r['path']; rate,y=wavfile.read(p)
            assert rate==fs and np.array_equal(y,x[r['start_sample']:r['end_sample']])
            assert sha(p.read_bytes())==r['sha256']
if __name__=='__main__': main()
