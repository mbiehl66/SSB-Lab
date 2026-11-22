#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent nearby RTTY stations: fixed pair, no automatic channel hopping.

Uses actual app-generated 48-kHz/128-sample conventional worklet, CF level 1
strengths (multi .02, mask .18, spectral .28), and 820-1180 Hz bandpass;
then the new stateful contest RTTY decoder in 4096-sample chunks. Measures
separate wanted/neighbor clean known-text messages and interleaved QSOs.
This is exploratory performance measurement, not a guarantee of separation.
"""
from __future__ import annotations
import argparse, json, time, tempfile, sys
from pathlib import Path
import numpy as np
from rapidfuzz.distance import Levenshtein
from benchmark_worklet_streaming_digital_20261122 import worklet, fft_padding
from benchmark_digital_noise_suppressors_20261122 import synth
from ssb.digital.rtty_contest import ContestRttyStream,RTTY_CF1,RTTY_CF_ORDER
from pydigi_vendor.rtty_streaming import StreamingRTTY

SR=48000
WANTED='CQ CQ DE VA3AAA TEST 599 599 K'
NEIGHBOR='QRZ QRZ DE W6BBB RYRY 599 73 K'
OFFSETS=(5,10,20,30,40,50)
GAINS_DB=(-6,0,6)

def pad_to(a,n):
    y=np.zeros(n,np.float32)
    y[:min(len(a),n)]=a[:min(len(a),n)]
    return y

def shift(a,seconds):
    return np.pad(a,(int(round(seconds*SR)),0))

def waveforms(offset,gain,scenario):
    a=synth(WANTED,'RTTY',1000)
    b=synth(NEIGHBOR,'RTTY',1000+offset)
    if scenario.startswith('noisy_'):
        raw,truth,neighbor=waveforms(offset,gain,scenario[6:])
        # Continuous Gaussian interference throughout the 350-ms transition:
        # no zero-energy gap may be assumed. Define 12 dB SNR relative to
        # wanted-burst RMS prior to speech-band receiver filtering.
        noise_std=float(np.sqrt(np.mean(a.astype(np.float64)**2)))*10**(-12/20)
        rng=np.random.default_rng(6024+offset*17+gain)
        raw=raw+noise_std*rng.standard_normal(len(raw)).astype(np.float32)
        return raw.astype(np.float32),truth,neighbor
    level=10**(gain/20)
    if scenario=='overlap':
        n=max(len(a),len(b))
        return pad_to(a,n)+level*pad_to(b,n),WANTED,NEIGHBOR
    if scenario=='neighbor_only':
        return (level*b).astype(np.float32),'',NEIGHBOR
    if scenario=='handoff':
        # The wanted transmission finishes, then only the nearby station
        # sends: no retuning/reacquisition to the stronger later caller.
        return np.concatenate((a,np.zeros(int(.35*SR),np.float32),level*b)),WANTED,NEIGHBOR
    if scenario=='roundtrip':
        gap=np.zeros(int(.35*SR),np.float32)
        return np.concatenate((a,gap,level*b,gap,a)),WANTED+WANTED,NEIGHBOR
    if scenario=='clean':
        return a,WANTED,NEIGHBOR
    raise ValueError(scenario)

def decode(x,contest):
    decoder=ContestRttyStream(tone_hz=1000,guard_enabled=True) if contest \
      else StreamingRTTY(tone_hz=1000,use_ita2=False)
    text=''
    for i in range(0,len(x),4096):
        text+=decoder.process(x[i:i+4096])
    stats=decoder.diagnostics()
    if stats.get('center_hz',1000)!=1000:
        raise AssertionError('RTTY receiver retuned to a competing station')
    if abs(stats['mark_hz']-915)>1e-6 or abs(stats['space_hz']-1085)>1e-6:
        raise AssertionError('RTTY pair spacing changed')
    return text,stats

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--group',choices=('near','middle','far','handoff','noise','smoke'),required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    if args.group=='near': cases=[(offset,gain,'overlap') for offset in (5,10) for gain in GAINS_DB]
    elif args.group=='middle':cases=[(offset,gain,'overlap') for offset in (20,30) for gain in GAINS_DB]
    elif args.group=='far':cases=[(offset,gain,'overlap') for offset in (40,50) for gain in GAINS_DB]
    elif args.group=='handoff':
        # Explicit independent burst-lock regression: each nearby caller,
        # both before/after valid wanted reception, must be rejected.
        cases=[(offset,gain,kind)
               for offset in OFFSETS
               for gain in (-6,0,6)
               for kind in ('neighbor_only','handoff')]
        cases.extend((offset,gain,'roundtrip')
                     for offset in (20,30,40,50) for gain in (0,6))
    elif args.group=='noise':
        cases=[(offset,6,scenario)
               for offset in (20,30,40,50)
               for scenario in ('noisy_handoff','noisy_neighbor_only')]
    else:cases=[(30,0,'clean'),(30,6,'neighbor_only')]
    rows=[]
    for offset,gain,scenario in cases:
        signal,truth,other=waveforms(offset,gain,scenario)
        peak=max(np.max(np.abs(signal)),1e-12)
        if peak>.85:signal=signal*(.85/peak)
        signal=fft_padding(signal)
        with tempfile.TemporaryDirectory(prefix='rttypair_') as tmp:
            settings=dict(level=1,bandpass=True,low=820,high=1180,
                chain_order=list(RTTY_CF_ORDER),chain_strength=RTTY_CF1,
                _already_padded=True)
            y,meta=worklet(Path(tmp),signal,'conv',settings)
        got,diag=decode(y,contest=True)
        raw,reference=decode(y,contest=False)
        row=dict(offset_hz=offset,competitor_gain_db=gain,scenario=scenario,
            wanted_chars=len(truth),neighbor_chars=len(other),
            decoder_text=got[:180],baseline_text=raw[:180],
            decoder_length=len(got),baseline_length=len(raw),
            cer_wanted=None if not truth else round(Levenshtein.distance(truth,got)/len(truth),5),
            baseline_cer_wanted=None if not truth else round(Levenshtein.distance(truth,raw)/len(truth),5),
            competitor_token_present=('W6BBB' in got),
            exact_expected_text=(got==truth),
            unwanted_text_emitted=(not truth and bool(got)),
            baseline_competitor_token_present=('W6BBB' in raw),
            competitor_text_distance=round(Levenshtein.distance(other,got)/len(other),5),
            center_hz=diag['center_hz'],mark_hz=diag['mark_hz'],
            space_hz=diag['space_hz'],
            observed_mark_hz=diag['observed_mark_hz'],
            observed_space_hz=diag['observed_space_hz'],
            observed_center_hz=diag['observed_center_hz'],
            observed_shift_hz=diag['observed_shift_hz'],
            lock_status=diag['pair_lock_status'],
            pair_evidence_db=diag['pair_evidence_db'],
            competitor_margin_db=diag['competitor_margin_db'],
            suppressed_chars=diag['suppressed_characters'])
        rows.append(row)
        print('RTTY_PAIR_TRIAL '+json.dumps(row),flush=True)
    summary=dict(group=args.group,n=len(rows),
        offsets=list(OFFSETS),gains_db=list(GAINS_DB),
        fixed_center_checks=all(r['center_hz']==1000 and r['mark_hz']==915 and r['space_hz']==1085 for r in rows),
        competitor_token_captures=sum(r['competitor_token_present'] for r in rows),
        missing_wanted=sum(r['decoder_length']==0 and r['scenario']!='neighbor_only' for r in rows),
        ambiguity_count=sum(r['lock_status']=='adjacent_ambiguous' for r in rows),
        rows=rows,
        limitations=[
            'Fixed 170 Hz centre only: signals 5-10 Hz apart can be fundamentally ambiguous',
            'Known-text synthetic AFSK from same experimental modem family, not independent real contest recordings',
            'Competitor token detection only exact callsign string; mixed/garbled competitor text requires manual examination',
            'This evaluates a pair guard and text squelch, not true co-channel source separation',
            'Node virtual AudioWorklet is stateful app DSP but not real Mac audio scheduling',
            'Close-station performance was not part of prior CF/RTTY bench',
        ])
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(summary,indent=2))
    print('RTTY_PAIR_SUMMARY '+json.dumps({k:v for k,v in summary.items() if k!='rows'}),flush=True)
    if not summary['fixed_center_checks']:
        raise AssertionError('Tone separation or locked centre violated')
    if args.group=='smoke' and rows[0]['decoder_length']<3:
        raise AssertionError('Guard rejected a clean selected RTTY signal')
    if args.group in ('handoff','noise'):
        failures=[(r['offset_hz'],r['competitor_gain_db'],r['scenario'],
                   r['decoder_text'],r['cer_wanted'])
                  for r in rows if not r['exact_expected_text']]
        if failures:
            raise AssertionError(
                'RTTY burst reacquisition failed: expected only the selected '
                'station across independently timed adjacent calls: '
                +repr(failures[:12]))

if __name__=='__main__':
    main()
