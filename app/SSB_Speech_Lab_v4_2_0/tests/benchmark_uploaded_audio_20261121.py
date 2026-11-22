#!/usr/bin/env python3
"""Independent uploaded-source benchmark for staged SSB Lab PSK/RTTY RX.

Re-downloads PUBLIC source recordings, validates source SHA-256 against user
uploads (where byte-identical), tests EXACT staged decoders without production
changes. Freesound uses public lossy previews; never substitutes them silently
for uploaded audio without SHA match. No fabricated ground-truth transcript.
"""
from __future__ import annotations
import argparse, hashlib, io, json, math, re, subprocess, sys, zipfile
from html.parser import HTMLParser
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pydigi_vendor.streaming import StreamingPSK
from pydigi_vendor.modems.rtty_decoder_fixed import RTTYDecoder
from experimental_qpsk_blind_acquisition import BlindQPSKAcquirer

URLS={
 'bpsk31':'https://upload.wikimedia.org/wikipedia/commons/3/33/BPSK31_DEMO.wav',
 'pq':'https://multipsk.fr/P-Q.zip',
 'rttyapril':'https://w6iwi.org/rtty/audio/websdr_recording_2024-04-15T23_12_30Z_14089.1kHz.wav',
 'rttymaysim':'https://w6iwi.org/rtty/audio/websdr_recording_2022-05-17T23_24_19Z_14200.0kHz.wav',
 'bpsk63':'https://freesound.org/people/cydon/sounds/168767/',
 'rtty3587':'https://freesound.org/people/Bryce835/sounds/608805/',
 'rtty3581ft8':'https://freesound.org/people/Bryce835/sounds/625314/',
}
UPLOADED_SHA={
 'bpsk31':'1f8a8ea0dd0ea5016dc7d9137ac83e34c351a42bf7228c9e5485e6459e363d04',
 'bpsk63':'5f90836629858d3871b54c299417b4f5da11c7bbc1466efff20d07d77f22295b',
 'rtty3587':'7e15c219cf97eef937db4d1daf54c11401188d4af47623c230ed04c628c82744',
 'rtty3581ft8':'7b32c156b16b499a589ec008061e7450a18c2b3875e3e87eff9120d1a496fb86',
 'rtty14081':'7776d3a789ef3b625ae402f5730841ca623a55b8ed425a97e8d81f35e11eee3f',
 'rttyapril':'293b3cf6d82410f46ca028f9fe66351fc659fb4e3ad6ccaf5d864cc4ccc52027',
 'rttymaysim':'2645175ce96294c76c270826fdbaaa7293f27132b988389151c6cbe4747170ca',
 'pq':'6800de10946f5774d8a74971a412898aeb5c9757e5c5b401f03d073a882d02ee',
}
WARN=re.compile(r'\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n')

class Meta(HTMLParser):
 def __init__(self):super().__init__();self.preview=None
 def handle_starttag(self,tag,attrs):
  if tag=='meta':
   a=dict(attrs)
   if a.get('property')=='og:audio':self.preview=a.get('content')

def download(url,dst):
 import requests
 if 'freesound.org/people/' in url:
  r=requests.get(url,timeout=35,headers={'User-Agent':'Mozilla/5.0'});r.raise_for_status()
  m=Meta();m.feed(r.text)
  candidates=[]
  if m.preview:candidates.append(m.preview)
  candidates+=re.findall(r'https://cdn\.freesound\.org/previews/[^\s"<>\\]+?\.mp3',r.text)
  for x in candidates:
   u=re.search(r'https://cdn\.freesound\.org/previews/[^"<> &]+?\.(?:mp3|ogg)',x)
   if not u:continue
   for item in [u.group(0),u.group(0).replace('-lq.mp3','-hq.mp3'),u.group(0).replace('-lq.mp3','-hq.ogg')]:
    try:
     q=requests.get(item,timeout=90)
     if q.ok and (q.content.startswith(b'ID3') or q.content.startswith(b'OggS') or q.content[:2] in (b'\xff\xfb',b'\xff\xf3',b'\xff\xf2')):
      dst.write_bytes(q.content);return item
    except requests.RequestException:pass
  raise RuntimeError('Public Freesound preview URL unavailable')
 r=requests.get(url,timeout=180);r.raise_for_status()
 if len(r.content)<10000:raise ValueError('Small or invalid source')
 dst.write_bytes(r.content)
 return url

def read_audio(p,start=0,duration=30,sr=48000):
 cmd=['ffmpeg','-v','error','-nostdin','-ss',str(start),'-i',str(p),'-t',str(duration),
      '-ac','1','-ar',str(sr),'-f','f32le','pipe:1']
 proc=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=140)
 if proc.returncode:raise RuntimeError(proc.stderr.decode()[-1000:])
 return np.frombuffer(proc.stdout,dtype='<f4').copy()

def psk(label,p,mode,speed,tone,reverse=False,start=0,duration=30,method='nominal'):
 x=read_audio(p,start,duration,48000)
 if method=='blind':
  d=BlindQPSKAcquirer(tone_hz=tone,speed=speed,reverse=reverse)
 else:
  d=StreamingPSK(tone_hz=tone,modulation=mode,speed=speed,reverse=reverse)
 text=''.join(d.process(x[i:i+24000]) for i in range(0,len(x),24000))
 if method=='blind':text+=d.finish()
 text=WARN.sub('',text)
 diag=d.diagnostics()
 res=dict(test='psk',file=label,start_s=start,duration_s=round(len(x)/48000,3),
          mode=mode+str(speed),method=method,tone_hz=tone,reverse=reverse,
          decoded_chars=len(text),excerpt_start=repr(text[:330]),excerpt_end=repr(text[-120:]),
          metric=diag.get('metric'),blind_acquired=diag.get('blind_acquired'),
          estimated_offset_hz=diag.get('estimated_offset_hz'),
          complete_reference_text_known=False)
 print('USER_AUDIO_TEST '+json.dumps(res),flush=True)
 return res

def rtty(label,p,center,start,duration,shift=-170, dcd=False):
 x=read_audio(p,start,duration,8000)
 chars=[]
 d=RTTYDecoder(baud=45.45,shift=shift,frequency=center,sample_rate=8000,
               stop_bits=1.5,use_ita2=False,use_dcd=dcd,use_afc=False,text_callback=chars.append)
 for i in range(0,len(x),65536):d.process(x[i:i+65536])
 text=''.join(chars)
 diag=d.get_statistics()
 res=dict(test='rtty',file=label,start_s=start,duration_s=round(len(x)/8000,3),
          mode='RTTY45.45_170',center_hz=center,mark_hz=center+shift/2,
          space_hz=center-shift/2,use_dcd=dcd,
          decoded_chars=len(text),framing_errors=diag['errors'],
          frames_received=diag['frames_received'],contrast=diag['detector_contrast'],
          excerpt_start=repr(text[:250]),excerpt_end=repr(text[-120:]),
          complete_reference_text_known=False)
 if label=='rttyapril':
  res.update(documented_test='30 lines of 35 RY pairs with TEST DE W6IWI',
             R_count=text.count('R'),Y_count=text.count('Y'),
             RY_pair_count=text.count('RY'),header_count=text.count('TEST DE W6IWI'),
             expected_R=1050,expected_Y=1050)
 elif label=='rttymaysim':
  res.update(documented_test='simultaneous unmodulated mark/space tones: no transmitted characters',
             false_characters=len(text))
 print('USER_AUDIO_TEST '+json.dumps(res),flush=True)
 return res

def main():
 a=argparse.ArgumentParser();a.add_argument('--part',choices=('psk','rtty'),required=True)
 a.add_argument('--folder',type=Path,default=Path('/tmp/user_digital'))
 opts=a.parse_args();opts.folder.mkdir(parents=True,exist_ok=True)
 names=(['bpsk31','bpsk63','pq'] if opts.part=='psk'
         else ['rttyapril','rttymaysim','rtty3587','rtty3581ft8'])
 sources={};rows=[]
 for k in names:
  p=opts.folder/k
  try:
   remote=download(URLS[k],p)
   h=hashlib.sha256(p.read_bytes()).hexdigest()
   sources[k]=dict(url=URLS[k],retrieved_url=remote,sha256=h,
                   equals_user_upload=h==UPLOADED_SHA[k],
                   bytes=p.stat().st_size)
   print('USER_AUDIO_SOURCE '+json.dumps({k:sources[k]}),flush=True)
  except Exception as e:
   sources[k]=dict(unavailable=True,error=str(e)[:400],url=URLS[k])
   print('USER_AUDIO_UNAVAILABLE '+json.dumps({k:sources[k]}),flush=True)
 if opts.part=='psk':
  if not sources['bpsk31'].get('unavailable'):
   for off in (0,48,106):
    for tune in (1500,1503):
     rows.append(psk('bpsk31',opts.folder/'bpsk31','bpsk',31,tune,start=off,duration=26))
  if not sources['bpsk63'].get('unavailable'):
   for tune in (997,1000,1003):
    rows.append(psk('bpsk63',opts.folder/'bpsk63','bpsk',63,tune,start=0,duration=50))
  if not sources['pq'].get('unavailable'):
   if sources['pq']['equals_user_upload']:
    with zipfile.ZipFile(opts.folder/'pq') as z:
     for speed in (31,63):
      blob=z.read('QPSK'+str(speed)+'-1000_Hz.WAV')
      wav=opts.folder/('qpsk'+str(speed)+'.wav');wav.write_bytes(blob)
      for method in ('nominal','blind'):
       rows.append(psk('pq_qpsk'+str(speed),wav,'qpsk',speed,1000,start=0,duration=40,method=method))
 elif opts.part=='rtty':
  if not sources['rttyapril'].get('unavailable'):
   for dcd in (False,True):
    rows.append(rtty('rttyapril',opts.folder/'rttyapril',2203,0,565.632,dcd=dcd))
  if not sources['rttymaysim'].get('unavailable'):
   for start in (30,240,480):
    for dcd in (False,True):
     rows.append(rtty('rttymaysim',opts.folder/'rttymaysim',2210,start,60,dcd=dcd))
  for label,centers in [('rtty3587',[1143,1549,1906]),('rtty3581ft8',[1110])]:
   if sources[label].get('unavailable'):continue
   for cent in centers:
    for off in (0,90):
     for shift in (-170,170):
      rows.append(rtty(label,opts.folder/label,cent,off,24,shift=shift))
 payload={'scope':'staged PSK/RTTY blind evaluation; reference text only where explicitly documented',
          'source_policy':'Public sources, retain SHA to distinguish uploaded originals from Freesound previews',
          'source_expected_user_sha256':UPLOADED_SHA,'sources':sources,'rows':rows,
          'interpretation':'No CER for unknown transmitted text; April counts not CER; simultaneous tones should emit 0 characters.'}
 dst=opts.folder/('benchmark_'+opts.part+'.json')
 dst.write_text(json.dumps(payload,indent=2))
 print('USER_AUDIO_SUMMARY '+json.dumps({'part':opts.part,'rows':len(rows),'source_matches':
    {k:v.get('equals_user_upload',False) for k,v in sources.items()},'path':str(dst)}),flush=True)

if __name__=='__main__':main()
