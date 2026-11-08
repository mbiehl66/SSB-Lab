import unittest
import numpy as np
from matched_snr import snr_family,make_shared_noise,rms

class MatchedNoiseTest(unittest.TestCase):
    def setUp(self):
        rng=np.random.default_rng(123)
        self.speech=rng.standard_normal(120000).astype('float32')
        self.noise=rng.standard_normal(120000).astype('float32')
    def test_mixture_and_snr(self):
        a=list(snr_family(self.speech,self.noise,levels=(-10,-5,0,5),scored_slice=slice(30000,None)))
        for k in a:
            self.assertLess(abs(k.realized_snr_db-k.target_snr_db),2e-4)
            self.assertLess(np.max(np.abs(k.mixture-(k.clean+k.scaled_noise))),1e-6)
    def test_identical_noise_shape_across_snr(self):
        a=list(snr_family(self.speech,self.noise,levels=(-10,-5,0,5)))
        ref=a[0].scaled_noise / rms(a[0].scaled_noise)
        for k in a[1:]:
            self.assertTrue(np.allclose(k.scaled_noise/rms(k.scaled_noise),ref,atol=3e-7))
    def test_filter_shapes(self):
        x,n=make_shared_noise(self.speech,self.noise)
        self.assertEqual(len(x),len(self.speech));self.assertTrue(np.isfinite(x).all());self.assertEqual(len(n),len(x))
    def test_failure_silent(self):
        with self.assertRaises(ValueError):list(snr_family(self.speech,np.zeros_like(self.noise)))
    def test_determinism(self):
        a=list(snr_family(self.speech,self.noise,levels=(-5,)))[0].mixture
        b=list(snr_family(self.speech,self.noise,levels=(-5,)))[0].mixture
        self.assertTrue(np.array_equal(a,b))
if __name__=='__main__':unittest.main()