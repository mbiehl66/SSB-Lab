import io,csv,sys,numpy as np
from zipfile import ZipFile
from faster_whisper import WhisperModel
import compare_v05_wer as r
import benchmark as b
cid=b.SAMPLE_IDS[0];sr=-10;noise='gaussian'
with ZipFile(b.ARCHIVE) as z:
 mani=list(csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/manifest.csv').decode())))
 row,c=b.load_source(z,mani,cid)
rng=np.random.default_rng(20261106+int(cid.split('_')[1])*53+sr*109)
x=b.prepare_input(c,noise,sr,rng,None)
net=r.load_net('v05');y,_=r.enhance(net,x)
asr=WhisperModel(str(b.ASR_MODEL),device='cpu',compute_type='int8',cpu_threads=2,num_workers=1)
for factor in [1.,2.,4.,8.]:
 z=(y*factor).astype('float32')
 hyp=b.transcribe(asr,z,float(row['eval_start_s']))
 m=b.edits(row['eval_reference_text'],hyp)
 print('GAIN',factor, 'rms',float(np.sqrt(np.mean(z**2))), 'clip_percent',float(np.mean(np.abs(z)>1))*100,'WER',m['wer'],'S/D/I',(m['S'],m['D'],m['I']),flush=True)