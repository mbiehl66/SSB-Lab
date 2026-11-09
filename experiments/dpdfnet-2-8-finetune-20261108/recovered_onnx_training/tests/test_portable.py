import hashlib,json,sys
from pathlib import Path
import pytest
import torch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'DPDFNet-main'))
from suppression_policy import SNR_WEIGHTS,ceiling_db,weighted_wrr
from onnx_model.dpdfnet_8khz import DPDFNet8KHz


def test_exact_wrr_weights():
    assert SNR_WEIGHTS == {-10:.05,-5:.35,0:.35,5:.20,10:.05}
    assert weighted_wrr({-10:0,-5:100,0:100,5:100,10:100}) == pytest.approx(95)


def test_max_suppression_bounds():
    assert [ceiling_db(k) for k in (-10,-5,0,5,10)] == [15,15,20,30,30]


def test_package_provenance():
    info=json.loads((ROOT/'PROVENANCE.json').read_text())
    for b in (2,8):
        for key,folder,suffix in [('stock_onnx_sha256','stock','.onnx'),('recover_checkpoint_sha256','recovered','_recovered.pt')]:
            path=ROOT/folder/(f'dpdfnet{b}_8khz'+suffix)
            assert hashlib.sha256(path.read_bytes()).hexdigest() == info[key][str(b)]


@pytest.mark.parametrize('b,expected_state', [(2,37860),(8,57060)])
def test_recovered_checkpoint_loads_into_official_streaming_model(b,expected_state):
    torch.set_num_threads(1)
    checkpoint=torch.load(ROOT/'recovered'/f'dpdfnet{b}_8khz_recovered.pt',weights_only=False,map_location='cpu')
    model=DPDFNet8KHz(dprnn_num_blocks=b)
    model.load_state_dict(checkpoint['state_dict'],strict=True)
    model.eval()
    assert model.initial_state().numel()==expected_state
    assert checkpoint['missing']==['erb_fb','erb_inv_fb','stft.w','istft.w_inv','istft_norm.w_inv','enc.lsnr_fc.0.weight','enc.lsnr_fc.0.bias']