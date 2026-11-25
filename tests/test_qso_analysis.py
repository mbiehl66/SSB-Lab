"""Run with SSB_LAB_QSO_DPDF_MODEL and SSB_LAB_QSO_VAD_MODEL set to local weights."""
import os,time
import numpy as np
from scipy import signal as sg
from ssb.suppression.neural.qso_analysis import QsoAnalysis,CFProbe,Decimator

def main():
    rng=np.random.default_rng(24);x=rng.normal(0,.02,48000*4).astype(np.float32)
    x[48000:96000]+=.03*np.sin(2*np.pi*500*np.arange(48000)/48000)
    a=QsoAnalysis(vad_path=os.environ.get('SSB_LAB_QSO_VAD_MODEL'))
    rows=[];times=[]
    for i in range(0,len(x),4800):
        z=x[i:i+4800];t=time.perf_counter();r=a.process(np.r_[z,z]);times.append(1000*(time.perf_counter()-t));rows+=r['frames']
    assert [f['sequence'] for f in rows]==list(range(len(rows)))
    assert 195<=len(rows)<=200
    assert all(np.isfinite(list(f.values())).all() for f in rows)
    assert all(f['rawPower']==f['audiblePower'] for f in rows)
    assert max(map(len,a.fifo))<800
    try:a.process(np.zeros(4800));raise AssertionError('accepted wrong packet size')
    except ValueError:pass
    # Packetization is invariant for the independent CF probe and decimator.
    q=x[:48000];r1=Decimator().process(q);r2=Decimator();r2=np.concatenate([r2.process(q[i:i+4800]) for i in range(0,len(q),4800)])
    np.testing.assert_allclose(r1,r2,atol=1e-7,rtol=1e-6)
    a1=CFProbe().process(r1);a2=CFProbe();a2=np.concatenate([a2.process(r1[i:i+800]) for i in range(0,len(r1),800)])
    np.testing.assert_allclose(a1,a2,atol=1e-7,rtol=1e-6)
    print('8 checks passed; emitted',len(rows),'frames; 100 ms packet p50/p95/max (ms)',np.percentile(times,[50,95,100]))
if __name__=='__main__':main()
