exec(open("noisecheck/signatures.py").read().split("for k,(ff,tt,dd,ww) in specs.items():")[0])
from scipy.ndimage import gaussian_filter1d
ff=specs["upload"][0];band=(ff>=800)&(ff<=2950)
freq=ff[band]
def phase(a):
 v=np.maximum(a,0)
 z=np.sum(v*np.exp(2j*np.pi*freq/60))
 return (np.angle(z)*60/(2*np.pi))%60,abs(z)/(v.sum()+1e-20)
up=np.median(specs["upload"][3][band],axis=1)
ph,score=phase(up)
print("upload global solar phase",round(ph,2),"coherence",round(score,3))
def sim(a,b,mask):
 a=gaussian_filter1d(np.maximum(a,0),2)[mask];b=gaussian_filter1d(np.maximum(b,0),2)[mask]
 a=a-a.mean();b=b-b.mean()
 return float(a@b/(np.linalg.norm(a)*np.linalg.norm(b)+1e-20))
def vec(key,start,end):
 _,t,_,w=specs[key]
 return np.median(w[band][:,(t>=start)&(t<end)],axis=1)
# Mask the upload's strongest 60 Hz family to avoid mistaking solar teeth
# for a furnace match. Compare to held-out reference windows as controls.
dist=abs((freq-ph+30)%60-30)
mask=dist>8
ref=vec("furnace1",0,specs["furnace1"][1][-1]+.1)
for key in specs:
 t=specs[key][1];values=[]
 for start in np.arange(0,t[-1]-1.5,2):
  a=vec(key,start,start+2)
  values.append((round(float(start),1),round(sim(a,ref,mask),3)))
 print(key,"furnace_match",json.dumps(values))
print("reference strongest off-grid peaks",[(round(float(freq[i]),1),round(float(ref[i]),1)) for i in np.argsort(np.where(mask,ref,-999))[-15:][::-1]])
