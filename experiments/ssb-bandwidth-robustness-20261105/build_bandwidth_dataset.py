#!/usr/bin/env python3
"""Paired single-speaker Gaussian SSB test signals at four realistic passbands.

No receiver front end is applied after mixing: exactly one band-pass on clean
speech and noise separately.  Two-second noise-only lead-in plus 10-second
same-speaker speech warm-up. Scored target begins at t=12. SNR uses only target.
"""
from __future__ import annotations
import argparse, json, tarfile
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy import signal
FS=16000; START=12*FS
BANDS={'2.1':(250,2350),'2.4':(250,2650),'2.7':(250,2950),'3.0':(250,3250)}
SNRS=(-10,-7.5,-5,-2.5,0,2.5,5,10)
TARGET_IDS={
    '174':'174-84280-0001','2078':'2078-142845-0031',
    '84':'84-121123-0005','251':'251-136532-0003',
    '1462':'1462-170138-0024','6319':'6319-275224-0011'
}
DEVELOPMENT={'174','2078'}

def rms(x):return float(np.sqrt(np.mean(np.asarray(x,dtype='float64')**2)))

def extract_corpus(tarpath, out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    wanted={(x.split('-')[0],x.split('-')[1]) for x in TARGET_IDS.values()}
    count=0
    with tarfile.open(tarpath,'r:gz') as tf:
        for item in tf:
            parts=Path(item.name).parts
            if len(parts)>=5 and parts[:2]==('LibriSpeech','dev-clean') and (parts[2],parts[3]) in wanted and (item.name.endswith('.flac') or item.name.endswith('.trans.txt')):
                if not item.isfile():continue
                dest=out.joinpath(*parts[2:]);dest.parent.mkdir(parents=True,exist_ok=True)
                with tf.extractfile(item) as source, dest.open('wb') as handle:
                    while b:=source.read(1024*1024):handle.write(b)
                count+=1
    return count

def generate(corpus, out, bands=BANDS, snrs=SNRS, save_audio=True, max_target_seconds=None):
    corpus=Path(corpus);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    if save_audio:(out/'audio').mkdir(exist_ok=True)
    manifest={'source':'LibriSpeech dev-clean', 'date':'2026-11-05', 'purpose':'SNR and bandwidth robustness, not neural training',
      'one_speaker_only':True,'noise':'seeded Gaussian, independently band-limited (no other recorded voices)',
      'noise_seed_rule':'20261105+97*speaker_ID', 'sample_rate':FS,'scored_start_samples':START,
      'bandwidths_hz':bands,'snrs_db':list(snrs),'cases':{}, 'cohorts':{'development':sorted(DEVELOPMENT),'validation':sorted(set(TARGET_IDS)-DEVELOPMENT)}}
    for sid,target_id in TARGET_IDS.items():
        a,b=target_id.split('-')[:2];chapter=corpus/a/b
        path=chapter/(target_id+'.flac')
        target,rate=sf.read(path,dtype='float32'); assert rate==FS
        if max_target_seconds is not None:raise ValueError('Do not truncate scored utterances: references must match complete audio')
        others=sorted((p for p in chapter.glob('*.flac') if p!=path and sf.info(p).duration>=10),key=lambda p:p.name)
        if not others:raise RuntimeError(f'No 10-second warm-up for speaker {sid}')
        warm,rate=sf.read(others[0],dtype='float32');assert rate==FS
        transcript=next(chapter.glob('*.trans.txt')).read_text().splitlines()
        reference=next(t.split(' ',1)[1] for t in transcript if t.startswith(target_id+' '))
        voiced=np.r_[warm[:10*FS],target].astype(np.float32)
        base_noise=np.random.default_rng(20261105+97*int(sid)).standard_normal(2*FS+len(voiced)).astype(np.float32)
        case={'cohort':'development' if sid in DEVELOPMENT else 'validation', 'target_id':target_id,'warmup_id':others[0].stem,
           'reference':reference, 'target_samples':len(target),'conditions':{}}
        for band,(lo,hi) in bands.items():
            sos=signal.butter(4,(lo,hi),btype='bandpass',fs=FS,output='sos')
            clean=np.r_[np.zeros(2*FS,dtype=np.float32),signal.sosfiltfilt(sos,voiced).astype('float32')]
            noise=signal.sosfiltfilt(sos,base_noise).astype('float32')
            # Fixed gain per (speaker, bandwidth), chosen across all SNRs.
            scaled={}
            for snr in snrs:
                n=noise*(rms(clean[START:])/rms(noise[START:])*10**(-snr/20))
                scaled[snr]=(n,clean+n)
            peak=max(float(np.max(np.abs(y))) for v in scaled.values() for y in v)
            gain=min(1.,0.90/peak)
            for snr,(n,mix) in scaled.items():
                assert abs(20*np.log10(rms(clean[START:])/rms(n[START:]))-snr)<1e-4
                key=f'{band}|{snr:+g}'
                case['conditions'][key]={'bandwidth_khz':float(band),'snr_db':snr,'realized_snr_db':float(20*np.log10(rms(clean[START:])/rms(n[START:]))),
                  'common_gain':gain,'audio':{}}
                if save_audio:
                    for label,z in [('clean',clean),('noise',n),('raw',mix)]:
                        filename=f'{sid}_bw_{band}_snr_{snr:+g}_{label}.flac'
                        sf.write(out/'audio'/filename,(gain*z).astype(np.float32),FS,subtype='PCM_16')
                        case['conditions'][key]['audio'][label]='audio/'+filename
        manifest['cases'][sid]=case
        print('generated',sid,'target_s',round(len(target)/FS,2), 'warmup',others[0].stem,flush=True)
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    return manifest

def verify(root):
    root=Path(root);m=json.loads((root/'manifest.json').read_text());total=0
    for sid,case in m['cases'].items():
        for key,c in case['conditions'].items():
            a={k:sf.read(root/v,dtype='float64')[0] for k,v in c['audio'].items()}
            assert len(set(map(len,a.values())))==1
            assert max(float(np.max(abs(z))) for z in a.values())<.96
            assert np.max(abs(a['raw']-a['clean']-a['noise']))<8e-5
            assert abs(20*np.log10(rms(a['clean'][START:])/rms(a['noise'][START:]))-c['snr_db'])<0.05
            assert rms(a['clean'][:2*FS])<1e-4
            total+=1
    return total
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--tar',default='/mnt/data/dev-clean.tar.gz');p.add_argument('--corpus',default=None);p.add_argument('--out',default='dataset');p.add_argument('--verify',action='store_true');p.add_argument('--truncate-target',type=float,default=None)
    a=p.parse_args();corpus=Path(a.corpus or Path(a.out)/'_corpus')
    if a.corpus is None:
        count=extract_corpus(a.tar,corpus);print('extracted',count,'source files')
    m=generate(corpus,a.out,max_target_seconds=a.truncate_target)
    if a.verify:print('validated',verify(a.out),'matched speaker/band/SNR conditions')
