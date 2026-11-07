from pathlib import Path
import io,csv,zipfile
import soundfile as sf
from compare_v05_wer import base
ARCHIVE=base.ARCHIVE
P=Path(__file__).resolve().parent
clip='test_260_123286_0000'
with zipfile.ZipFile(ARCHIVE) as z:
    manifest=list(csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/manifest.csv').decode())))
    x=next(x for x in manifest if x['clip_id']==clip)
start=round(float(x['eval_start_s'])*8000)
output=P/'Listening_RadioRNN_v05_vs_DPDF_20261107.zip'
n=0
with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    z.writestr('README.txt','60-second aligned comparisons; speaker 260; original processor output levels (no normalization), receiver bandpass only; WER test conditions. Each noise condition has the same input for all engines.\n')
    for noise,snr in [('gaussian',-5),('solar',0)]:
        for eng in ['unprocessed','dpdfnet2','radio_v04_90','radio_v05_pure','radio_v05_90','radio_v05_85']:
            fname=f'{clip}_{noise}_{snr}_{eng}.wav'
            audio,sr=sf.read(P/'results'/fname,dtype='float32')
            assert sr==8000 and len(audio)>start+480000
            segment=audio[start:start+480000]
            b=io.BytesIO()
            sf.write(b,segment,8000,format='FLAC',subtype='PCM_16')
            z.writestr(f'{noise}_{snr}dB/{eng}.flac',b.getvalue());n+=1
print(output,n,output.stat().st_size)