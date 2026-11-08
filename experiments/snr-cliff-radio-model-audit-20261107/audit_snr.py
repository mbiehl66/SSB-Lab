import sys, csv, io, subprocess, hashlib
from zipfile import ZipFile
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import butter,sosfilt,resample_poly
AR=Path('/mnt/data/SSB_LibriSpeech_FLAC_part_04.zip')
MANI='SSB_LibriSpeech_FLAC_75s/manifest.csv'
IDS=('test_260_123286_0000','test_3729_6852_0000','test_7127_75946_0001')
SOS=butter(5,[300,3100],btype='bandpass',fs=8000,output='sos')
cmd=['ffmpeg','-hide_banner','-loglevel','error','-i','/mnt/data/Solar noise 1a.mp4','-vn','-ac','1','-ar','8000','-f','f32le','pipe:1']
solar=np.frombuffer(subprocess.check_output(cmd),dtype='<f4')
def powr(x):return np.mean(np.asarray(x,dtype='float64')**2)
rows=[]
with ZipFile(AR) as z:
    mani={r['clip_id']:r for r in csv.DictReader(io.StringIO(z.read(MANI).decode()))}
    for id in IDS:
        r=mani[id]
        clean,sr=sf.read(io.BytesIO(z.read('SSB_LibriSpeech_FLAC_75s/'+r['relative_path'])),dtype='float32')
        speech=sosfilt(SOS,resample_poly(clean,1,2).astype('float32'))
        sl=slice(int(round(float(r['eval_start_s'])*8000)),None)
        for ty in ('gaussian','solar'):
            for snr in (-10,-5,0,5):
                rng=np.random.default_rng(20261106+int(id.split('_')[1])*53+int(snr)*109+(0 if ty=='gaussian' else 123))
                noise=rng.standard_normal(len(speech)).astype('float32') if ty=='gaussian' else np.resize(solar,len(speech))
                noise=sosfilt(SOS,noise.astype('float32'))
                scale=np.sqrt(powr(speech)/powr(noise))/(10**(snr/20))
                true_snr=10*np.log10(powr(speech[sl])/powr(noise[sl]*scale))
                snr_total=10*np.log10(powr(speech)/powr(noise*scale))
                rows.append(dict(clip=id,speaker=r['speaker_id'],noise=ty,target_snr=snr,realized_full_snr=snr_total,realized_scored_snr=true_snr,offset_db=true_snr-snr,noise_hash=hashlib.sha256(noise.tobytes()).hexdigest()[:16],speech_rms_scored=np.sqrt(powr(speech[sl])),noise_rms_scored=np.sqrt(powr(noise[sl]*scale))))
        print(id,'done',flush=True)
with open('/mnt/data/current_radio_analysis/snr_realization_audit.csv','w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
for typ in ('gaussian','solar'):
 print('\n'+typ)
 for snr in (-10,-5,0,5):
  subset=[x for x in rows if x['noise']==typ and x['target_snr']==snr]
  print(snr, [(x['speaker'],round(x['realized_scored_snr'],2),round(x['offset_db'],2)) for x in subset])
print('solar noise length:',len(solar)/8000,'s')