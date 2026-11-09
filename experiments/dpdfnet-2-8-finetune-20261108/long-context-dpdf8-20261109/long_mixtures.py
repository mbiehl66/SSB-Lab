"""Long, single-speaker continuous passages; deterministic independent noise segments.

Construct 30-60 s speech/noise episodes for streaming recurrent training.  This
uses only training speakers and training noise sources.  Never uses held-out
transcripts, WRR-validation speakers or independent test recordings.
"""
from pathlib import Path
import json
import numpy as np
from scipy.signal import butter,sosfilt
from mixtures import SR,rms,mix_at_snr
from suppression_policy import SNR_WEIGHTS

SNRS=np.array(sorted(SNR_WEIGHTS),dtype=float)
SNRS_WEIGHTS=np.array([SNR_WEIGHTS[int(snr)] for snr in SNRS],dtype=float)


def splice_one_speaker(paths,duration_s,rng):
    n=int(round(duration_s*SR)); out=np.zeros(n,dtype=np.float32); i=0
    while i<n:
        gap=int(rng.uniform(.15,.85)*SR)
        i=min(i+gap,n)
        if i>=n: break
        path=paths[int(rng.integers(len(paths)))]
        speech=np.load(path,mmap_mode='r')
        if len(speech)==0: raise ValueError('Empty speech')
        k=min(n-i,len(speech))
        out[i:i+k]=speech[:k]
        i+=k
    return out


def environmental_noise(records,root,n,rng):
    """Random short segments with crossfades; never loop the same recording period."""
    result=np.zeros(n,dtype=np.float32)
    pos=0
    while pos<n:
        record=records[int(rng.integers(len(records)))]
        source=np.load(root/record['path'],mmap_mode='r')
        if len(source)<SR: raise ValueError('Noise recording shorter than 1 s')
        # Independently vary segment lengths and starting offsets.
        count=min(n-pos,int(rng.uniform(2.,6.)*SR),len(source))
        if count<=0:break
        start=int(rng.integers(max(1,len(source)-count+1)))
        segment=np.asarray(source[start:start+count],dtype=np.float32)
        cross=min(int(.15*SR),count//4,pos)
        if cross:
            # The transition occupies the start of the new segment, overlap
            # with the tail of the previously written audio.
            alpha=np.linspace(0.,1.,cross,endpoint=False,dtype=np.float32)
            result[pos-cross:pos]=result[pos-cross:pos]*(1-alpha)+segment[:cross]*alpha
            segment=segment[cross:]
        end=min(n,pos+len(segment))
        result[pos:end]=segment[:end-pos]
        pos=end
    return result


def make_long_noise(records,root,n,rng):
    typ=int(rng.integers(4))
    if typ<2:
        return environmental_noise(records,root,n,rng)
    x=rng.standard_normal(n).astype('float32')
    if typ==3:
        x=sosfilt(butter(3,1600,btype='low',fs=SR,output='sos'),x).astype('float32')
    return sosfilt(butter(5,(280,3100),btype='bandpass',fs=SR,output='sos'),x).astype('float32')


class LongMixtureDataset:
    def __init__(self,manifest,clip_s=30.,seed=20261109):
        self.root=Path(manifest).parent
        m=json.loads(Path(manifest).read_text())
        if set(m['train_speakers'])&set(m['val_speakers']):raise ValueError('Speaker leak')
        self.groups={}
        for rec in m['speech']:
            if rec['split']=='train':
                self.groups.setdefault(rec['speaker'],[]).append(self.root/rec['path'])
        self.speakers=sorted(self.groups)
        self.noises=[x for x in m['noise'] if x['split']=='train']
        if len(self.speakers)!=32 or len(self.noises)<2:raise ValueError('Training corpus incomplete')
        self.clip_s=float(clip_s)
        if self.clip_s<1:raise ValueError('Clip too short')
        self.seed=seed

    def __getitem__(self,step):
        rng=np.random.default_rng(self.seed+1000003*int(step))
        # Uniform sampling of speakers, no fixed training-clip memorization.
        speaker=self.speakers[int(rng.integers(len(self.speakers)))]
        clean=splice_one_speaker(self.groups[speaker],self.clip_s,rng)
        noise=make_long_noise(self.noises,self.root,len(clean),rng)
        # Five condition anchors, matching the frozen WRR-selection weighting, plus
        # within-condition noise/SNR variability; not a validation metric.
        base=float(rng.choice(SNRS,p=SNRS_WEIGHTS))
        snr=base+float(rng.uniform(-2.0,2.0))
        noisy,_=mix_at_snr(clean,noise,snr)
        return noisy,clean,snr,speaker