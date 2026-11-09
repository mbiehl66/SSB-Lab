"""Checks for the real speech/noise split and WRR-selected checkpoint logic."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
import torch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from make_validation_wrr import transcription_lookup
from validate_wrr import score_model_wrr,better_candidate


class PassModel(torch.nn.Module):
    def forward(self, waveform):
        return waveform, None


class AllCorrectASR:
    def transcribe(self, samples, **kwargs):
        assert samples.ndim==1 and samples.dtype==np.float32
        assert kwargs['beam_size']==2 and not kwargs['vad_filter']
        return [type('S',(),{'text':'HELLO WORLD'})()], None


def test_wr_priority_with_wer_tiebreak():
    a={'weighted_wrr_pct':40,'weighted_wer_pct':80}
    b={'weighted_wrr_pct':41,'weighted_wer_pct':100}
    c={'weighted_wrr_pct':40,'weighted_wer_pct':70}
    assert better_candidate(a,None)
    assert better_candidate(b,a)
    assert better_candidate(c,a)
    assert not better_candidate(a,c)


def test_checkpoint_validation_records_wrr_by_snr(tmp_path):
    rows=[]
    for i in range(8):
        for snr in (-10,-5,0,5,10):
            name=f's{i}_{snr}.wav'
            sf.write(tmp_path/name,np.full(8000,.01,dtype=np.float32),8000,subtype='FLOAT')
            rows.append({'name':name[:-4],'input':name,'speaker':str(i),
                         'snr_db':snr,'reference':'HELLO WORLD','preroll_s':.2})
    manifest=tmp_path/'evaluation_manifest.json';manifest.write_text(json.dumps({'rows':rows}))
    r=score_model_wrr(PassModel(),torch.device('cpu'),manifest,AllCorrectASR())
    assert r['weighted_wrr_pct']==pytest.approx(100)
    assert r['weighted_wer_pct']==pytest.approx(0)
    assert len(r['records'])==40
    assert {float(k) for k in r['by_snr']}=={-10,-5,0,5,10}
    assert [r['by_snr'][str(i)]['cap_db'] for i in [-10,-5,0,5,10]]==[15,15,20,30,30]


def test_transcript_archive_contains_validation_speakers():
    p=Path('/mnt/data/SSB_transcripts.zip')
    if not p.exists():pytest.skip('Full corpus is not distributed with test scripts')
    texts=transcription_lookup(p)
    assert '1098-133695-0001' in texts
    assert 'HELLO WORLD' not in texts.values()