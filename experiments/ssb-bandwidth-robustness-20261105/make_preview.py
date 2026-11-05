#!/usr/bin/env python3
"""Generate a small matched offline A/B listening page for bandwidth and CF artifacts."""
from pathlib import Path
import json,shutil
import numpy as np
import soundfile as sf
from measure_cf import cf,PROFILES
ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'dataset';DEST=ROOT/'listening_preview';(DEST/'audio').mkdir(parents=True,exist_ok=True)
meta=json.loads((SOURCE/'manifest.json').read_text());speakers=['84','251'];bands=['2.1','2.4','2.7','3.0'];snrs=[-5,0,5,10]
methods={'Raw (no CF)':'000','Low mask · W0 M5 S35':'L00535','Higher spectral · W0 M10 S45':'L01045','Strong · W5 M30 S65':'STRONG53065'}
index={}
for sid in speakers:
 case=meta['cases'][sid];index[sid]={'reference':case['reference'],'conditions':{}}
 for band in bands:
  for snr in snrs:
   label=f'{band}|{snr:+g}';source=SOURCE/case['conditions'][label]['audio']['raw'];raw,sr=sf.read(source,dtype='float32')
   files={}
   for descr,prof in methods.items():
    fname=f'{sid}_bw_{band}_snr_{snr:+g}_{prof}.flac';path=DEST/'audio'/fname
    if prof=='000':shutil.copyfile(source,path)
    else:sf.write(path,cf(raw,PROFILES[prof]),sr,subtype='PCM_16')
    files[descr]='audio/'+fname
   index[sid]['conditions'][label]=files
  print('generated preview',sid,band,flush=True)
(DEST/'index.json').write_text(json.dumps(index,indent=2))
(DEST/'index.html').write_text('''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SSB Lab · Bandwidth and conventional filters</title><style>
:root{color-scheme:dark;font-family:system-ui,Arial,sans-serif}body{background:#101820;color:#e9f1f5;max-width:950px;margin:1.5rem auto;padding:0 1rem}h1{font-size:1.6rem}p{line-height:1.5;color:#b6cad8}.panel{border:1px solid #506477;border-radius:12px;padding:1rem;margin:1rem 0;background:#1e2b35}.flex{display:flex;flex-wrap:wrap;gap:1rem}label{display:flex;flex-direction:column;gap:.5rem;flex:1;min-width:130px}select,button{font:inherit;color:inherit;border-radius:8px;border:1px solid #708698;background:#253847;padding:.55rem .65rem}button{cursor:pointer}button.sel{background:#166485;border-color:#63b7d9}button:focus-visible,select:focus-visible{outline:2px solid #89d7ff}#quote{white-space:pre-wrap;color:#ecf0c0;margin:.7rem 0}audio{width:100%;margin:.8rem 0}.tag{font-family:monospace;color:#ffdc87}small{color:#b5c8d8}
</style></head><body><h1>SSB Speech Lab · Bandwidth robustness listening</h1><p>One target voice plus speech-free, bandlimited Gaussian noise. Listen for changes in consonant clarity, musical/watery artifacts and background hiss. <strong>No DPDF or WER measurements are included here.</strong> The receive passband is applied once to the input signal, not as a second processing stage.</p><section class="panel"><div class="flex"><label>Speaker<select id="sp"><option value="84">84</option><option value="251">251</option></select></label><label>SSB bandwidth<select id="bw"><option>2.1</option><option>2.4</option><option selected>2.7</option><option>3.0</option></select></label><label>Input SNR<select id="snr"><option>-5</option><option>0</option><option selected>5</option><option>10</option></select></label></div><p id="quote"></p></section><section class="panel"><div class="flex"><label>Method A<select id="a"></select></label><label>Method B<select id="b"></select></label></div><p><button id="chooseA" class="sel">Listen A</button> <button id="chooseB">Listen B</button> <button id="jump">Jump to scored speech · 12 s</button></p><audio id="player" controls preload="metadata"></audio><p><span class="tag" id="playing"></span></p></section><section class="panel"><p><strong>Important:</strong> The first 2 seconds are noise only. Seconds 2–12 warm up the filters with a same-speaker utterance. The reference transcript displayed above begins at 12 seconds. Audio is gain-matched at source, with no per-method loudness normalization. Switch A/B while the track plays to compare approximately the same moment.</p><p>Four bandwidths: 250–2350, 250–2650, 250–2950, and 250–3250 Hz. Results are screening controls; their Gaussian-noise response is not a substitute for intelligibility measured by ASR or actual radio listening.</p></section>
<script>const D='''+json.dumps(index)+''';const names=Object.keys(D['84'].conditions['2.7|+5']);const el=id=>document.getElementById(id);let active='a';let activeTime=12;
for(const key of ['a','b']){names.forEach(v=>{let o=document.createElement('option');o.value=v;o.textContent=v;el(key).appendChild(o)})}el('a').selectedIndex=0;el('b').selectedIndex=2;
function rec(){return D[el('sp').value].conditions[el('bw').value+'|'+(Number(el('snr').value)>=0?'+':'')+Number(el('snr').value)]}
function apply(reset=false){let audio=el('player'),keep=!audio.paused,t=reset?12:audio.currentTime;audio.pause();audio.src=rec()[el(active).value];audio.load();audio.addEventListener('loadedmetadata',function once(){audio.removeEventListener('loadedmetadata',once);audio.currentTime=Math.min(t,Math.max(0,audio.duration-.2));if(keep)audio.play().catch(()=>{});},{once:true});el('playing').textContent=el(active).value;el('chooseA').className=active==='a'?'sel':'';el('chooseB').className=active==='b'?'sel':'';el('quote').textContent='Scored reference: '+D[el('sp').value].reference;}
for(const id of ['sp','bw','snr'])el(id).addEventListener('change',()=>apply(true));for(const id of ['a','b'])el(id).addEventListener('change',()=>{if(active===id)apply(false)});
for(const ch of ['a','b'])el('choose'+ch.toUpperCase()).onclick=()=>{active=ch;apply(false)};el('jump').onclick=()=>el('player').currentTime=12;apply(true);
</script></body></html>''')
print('wrote',len(list((DEST/'audio').glob('*.flac'))),'audio files, index.html')
