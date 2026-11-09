import sys
from pathlib import Path
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from suppression_policy import ceiling_db,suppression_floor,weighted_wrr

@pytest.mark.parametrize('snr, expected',[(-15,15),(-10,15),(-5,15),(-2.5,20),(0,20),(2.5,30),(5,30),(10,30),(15,30)])
def test_frozen_ceiling(snr,expected):
    assert ceiling_db(snr)==expected

def test_floor_preserves_length_and_silent_input():
    x=np.zeros(16000,dtype='float32')
    assert np.max(np.abs(suppression_floor(x,x,20))) == 0
    y=np.sin(2*np.pi*1000*np.arange(16000)/8000).astype('float32')*.03
    z=suppression_floor(y,y*.01,15)
    assert len(z)==len(y) and np.isfinite(z).all()
    assert np.sqrt(np.mean(z**2)) > np.sqrt(np.mean((y*.01)**2))

def test_no_arbitrary_cap_or_shape():
    with pytest.raises(ValueError):suppression_floor(np.ones(8),np.ones(7),20)
    with pytest.raises(ValueError):suppression_floor(np.ones(8),np.ones(8),-1)

def test_weighted_wrr():
    assert weighted_wrr({-10:10,-5:20,0:30,5:40,10:50})==pytest.approx(28.5)
    with pytest.raises(ValueError):weighted_wrr({-10:100})