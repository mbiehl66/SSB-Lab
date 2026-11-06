#!/usr/bin/env python3
"""Generate time-aligned offline A/B listening cases at identical input gain.

Generated only after validation; does not affect the training/development grid.
"""
from pathlib import Path
import json,os
import numpy as np,soundfile as sf
from run_cap_tradeoff import ROOT,extract,load_speech,mixture,PROFILES,DPDF_MODEL
from run_dpdf_asr import infer_dpdf,suppression_floor
from measure_cf import cf

OUT=ROOT/'listening';AUDIO=OUT/'audio'

def main():
    AUDIO.mkdir(parents=True,exist_ok=True)
    m=extract();selected=json.loads((ROOT/'frozen.json').read_text())
    cases=[]
    for sid in ['3170','3536']:
        speech=load_speech(m[sid])
        for snr in [-5.,0.,5.]:
            clean,noise,raw=mixture(speech,sid,snr,'white')
            cf5=cf(raw,(0,5,35))
            processed,delay=infer_dpdf(raw,DPDF_MODEL)
            ycf,dcf=infer_dpdf(cf5,DPDF_MODEL)
            tracks={'raw':raw,'cf_mask5_spectral35':cf5,
             'direct_15':suppression_floor(raw,processed,15),
             'direct_20':suppression_floor(raw,processed,20),
             'direct_25':suppression_floor(raw,processed,25),
             'direct_30':suppression_floor(raw,processed,30),
             'direct_35':suppression_floor(raw,processed,35),
             'hybrid_mask5_spectral35_20':suppression_floor(cf5,ycf,20)}
            cfg=selected[str(snr)]
            chosen=(f'hybrid_{cfg["profile"]}_{cfg["cap"]}' if cfg['kind']=='hybrid' else f'direct_{cfg["cap"]}')
            if chosen not in tracks:
                prof=cf(raw,PROFILES[cfg['profile']]);y,d=infer_dpdf(prof,DPDF_MODEL)
                tracks[chosen]=suppression_floor(prof,y,cfg['cap'])
            urls={}
            for name,track in tracks.items():
                p=f'{sid}_{snr:+g}_{name}.flac'
                sf.write(AUDIO/p,track,16000,format='FLAC',subtype='PCM_16')
                urls[name]='audio/'+p
            cases.append(dict(speaker=sid,snr=snr,tracks=urls,frozen=chosen,
                target=m[sid]['target'],reference=m[sid]['reference']))
    (OUT/'manifest.json').write_text(json.dumps(cases,indent=2))
    html='''<!doctype html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>SSB Lab · DPDF cap listening</title><style>body{font-family:system-ui, sans-serif;max-width:740px;margin:2rem auto;padding:0 1rem;color:#1a2436;background:#f7f8fb}h1{font-size:1.6rem} .controls{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(180px,1fr))}select,button{width:100%;padding:10px;font-size:1rem;border:1px solid #b8c4d4;border-radius:8px;background:white}button{cursor:pointer}audio{width:100%;margin-top:1rem} .card{background:white;border:1px solid #dae0e8;border-radius:12px;padding:20px}small,details{color:#52616e;line-height:1.5}blockquote{border-left:3px solid #889aae;padding:0 16px;margin:15px 0;color:#374158}</style></head><body><h1>SSB Lab · DPDF ceiling listening comparison</h1><p>Actual 2.7 kHz single-speaker plus speech-free Gaussian hiss. All methods use the same input gain. Switch methods during playback to preserve the approximate playback position. Noise-only first 2 seconds; scored target begins at 12 seconds.</p><div class="card"><div class="controls"><label>Speaker<select id="speaker"></select></label><label>Input SNR<select id="snr"></select></label><label>Processing<select id="method"></select></label></div><audio id="player" controls preload="metadata"></audio><div class="controls"><button id="jump">Jump to scored voice (12 s)</button><button id="copy">Copy sample details</button></div><p id="status"></p><small>Generated experimental STFT suppression ceilings; not the live app's DPDF controls. Identical source gain across methods; output may sound quieter. Listen for consonant loss, pulsing and underwater artifacts rather than loudness alone.</small><details><summary>Reference transcript</summary><blockquote id="ref"></blockquote></details></div><script>const cases=DATA;const sp=document.querySelector('#speaker'),sn=document.querySelector('#snr'),mt=document.querySelector('#method'),audio=document.querySelector('#player'),status=document.querySelector('#status');const speakers=[...new Set(cases.map(c=>c.speaker))];sp.innerHTML=speakers.map(v=>`<option>${v}</option>`).join('');sn.innerHTML=[-5,0,5].map(v=>`<option value="${v}">${v>0?'+':''}${v} dB</option>`).join('');let active;function refresh(){const c=cases.find(x=>x.speaker===sp.value&&x.snr===Number(sn.value));if(!c)return;active=c;const keys=Object.keys(c.tracks);const prev=mt.value;mt.innerHTML=keys.map(k=>`<option value="${k}">${k.replaceAll('_',' ')}</option>`).join('');if(keys.includes(prev))mt.value=prev;document.querySelector('#ref').textContent=c.reference;switchSrc();}function switchSrc(){if(!active)return;const t=audio.currentTime||0;const was=!audio.paused;const path=active.tracks[mt.value];if(audio.getAttribute('src')!==path){audio.src=path;audio.addEventListener('loadedmetadata',()=>{audio.currentTime=Math.min(t,audio.duration||t);if(was)audio.play().catch(()=>{});},{once:true});}status.textContent=`${active.speaker}, ${active.snr} dB · ${mt.value}. Frozen development choice: ${active.frozen}`;}sp.onchange=refresh;sn.onchange=refresh;mt.onchange=switchSrc;document.querySelector('#jump').onclick=()=>audio.currentTime=12;document.querySelector('#copy').onclick=()=>navigator.clipboard?.writeText(status.textContent);refresh();</script></body></html>'''
    (OUT/'index.html').write_text(html.replace('DATA',json.dumps(cases)))
    print('saved',len(cases),'cases',sum(len(c['tracks']) for c in cases),'tracks')
if __name__=='__main__':main()