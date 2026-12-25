exec(open('expanded/experiment/mask_test.py').read().split('files=list')[0])
for name in ['0_furnace_-5','0_solar_-5','0_mixed_-5','0_gaussian_-5','2_mixed_0','2_furnace_0']:
 a=v('expanded/gate-mixtures/'+name+'.f32')[100:-20]
 z=np.maximum(a,0)@np.exp(2j*np.pi*freq/60)
 coh=abs(z)/(np.maximum(a,0).sum(axis=1)+1e-12)
 phase=np.angle(z)*60/(2*np.pi)%60
 print(name,'coherence',np.round(np.percentile(coh,[5,50,95]),2),'phase',np.round(np.percentile(phase,[5,50,95]),1))
