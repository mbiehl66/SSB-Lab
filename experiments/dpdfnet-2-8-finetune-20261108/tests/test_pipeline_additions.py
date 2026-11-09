import csv
import sys
from pathlib import Path
import pytest
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from export_checkpoints import extract
from compare_asr import compare


def test_extract_weights(tmp_path):
    ckpt=tmp_path/'last.pt';out=tmp_path/'weights.pth'
    torch.save({'blocks':2,'state_dict':{'a':torch.ones(3)},'optimizer':{'anything':[]}},ckpt)
    count,digest=extract(ckpt,out,2)
    assert count==1 and len(digest)==64
    assert torch.equal(torch.load(out,weights_only=True)['a'],torch.ones(3))
    with pytest.raises(ValueError,match='Architecture mismatch'):
        extract(ckpt,tmp_path/'other.pth',8)


def test_reject_non_finite(tmp_path):
    ckpt=tmp_path/'last.pt'
    torch.save({'blocks':2,'state_dict':{'a':torch.tensor([float('nan')])}},ckpt)
    with pytest.raises(ValueError,match='Nonfinite'):
        extract(ckpt,tmp_path/'out.pth',2)


def test_pairing_and_counts(tmp_path):
    methods=('raw','stock_dpdf2','stock_dpdf8','enhanced_dpdf2','enhanced_dpdf8')
    paths={}
    for name in methods:
        p=tmp_path/f'{name}.csv';paths[name]=p
        with p.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=['name','speaker','snr_db','ref','N','S','D','I'])
            w.writeheader(); w.writerow(dict(name='s1',speaker='1',snr_db=-5,ref='ONE TWO',N=2,S=0,D=1,I=0))
    summary,deltas=compare(paths,draws=10)
    assert len(summary)==5 and len(deltas)==2
    with paths['stock_dpdf8'].open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['name','speaker','snr_db','ref','N','S','D','I'])
        w.writeheader();w.writerow(dict(name='DIFFERENT',speaker='1',snr_db=-5,ref='ONE TWO',N=2,S=0,D=1,I=0))
    with pytest.raises(ValueError,match='Unpaired'):
        compare(paths,draws=5)