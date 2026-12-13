"""Read-only analysis of IC-7300 DSP Data; experimental IMA ADPCM decode."""
import hashlib, struct, sys, zipfile, wave
from pathlib import Path
import numpy as np
from scipy import signal
from verify_stage3 import decode

def chunks(path):
    with zipfile.ZipFile(path) as z:
        b=z.read(Path(path).stem+'.dat')
    s=struct.unpack_from('<7I',b,16);p=44;out=[]
    for n,m in zip((s[0],s[1],s[3],s[5]),(None,s[2],s[4],s[6])):
        c=b[p:p+n];assert hashlib.md5(c).digest()==b[p+n:p+n+16];p+=n+16
        out.append(c if m is None else decode(c,m))
    assert b[p:]==b'7e'
    return out[1:3]

def run(paths, wav_dir=None):
    program,data=chunks(paths[0]);print('Data SHA256',hashlib.sha256(data).hexdigest())
    for path in paths[1:]:
        _,other=chunks(path);assert other==data;print(Path(path).name,'identical DSP Data; four MD5 valid')
    directory=struct.unpack_from('<I',data)[0];rows=list(struct.iter_unpack('<II',data[:directory]))
    assert len(rows)==776 and all(o+2*n==next_o for (o,n),(next_o,_) in zip(rows,rows[1:]))
    end=rows[-1][0]+2*rows[-1][1];assert data[end:-8]==b'\xff'*(len(data)-end-8)
    active=[(i,o,n) for i,(o,n) in enumerate(rows) if n]
    print('Directory bytes',directory,'entries',len(rows),'populated',len(active),'empty',len(rows)-len(active),'payload',end-directory,'padding',len(data)-end-8,'tag',data[-8:].decode())
    print('Populated by group position',[sum(n>0 for _,n in rows[i::4]) for i in range(4)])
    print('Populated group indices',min(i//4 for i,_,_ in active),max(i//4 for i,_,_ in active))
    print('Length relation exact for',len(rows)-1,'adjacent entries')
    steps=struct.unpack_from('<89h',program,0x1c5a4);index=struct.unpack_from('<16b',program,0x1df64)
    assert steps[:8]==(7,8,9,10,11,12,13,14) and steps[-1]==32767 and index==(-1,-1,-1,-1,2,4,6,8)*2
    print('Step table',steps);print('Index table',index)
    def pcm(o,n,order):
        b=np.frombuffer(data[o:o+2*n],dtype=np.uint8).reshape(-1,2)
        codes=np.stack([b[:,0]&15,b[:,0]>>4,b[:,1]&15,b[:,1]>>4],axis=1)[:,order].ravel()
        y=[];pred=idx=0
        for c in codes:
            c=int(c);s=steps[idx];v=(s>>3)+((s>>2) if c&1 else 0)+((s>>1) if c&2 else 0)+(s if c&4 else 0)
            pred=max(-32768,min(32767,pred-v if c&8 else pred+v));idx=max(0,min(88,idx+index[c]));y.append(pred)
        return np.array(y,dtype=np.int16)
    for order in [(0,1,2,3),(1,0,3,2),(2,3,0,1),(3,2,1,0)]:
        stats=[]
        for _,o,n in active:
            y=pcm(o,n,order).astype(float);f,p=signal.welch(y,8000,nperseg=min(256,len(y)))
            stats.append([np.std(y),np.mean(abs(y)>=32767),np.mean(y)/max(1,np.std(y)),p[(f>100)&(f<3400)].sum()/max(1e-20,p.sum()),np.corrcoef(y[:-1],y[1:])[0,1]])
        print('Nibble order',order,'median SD, clip fraction, signed DC/SD, 100–3400 Hz fraction, lag1',np.round(np.nanmedian(stats,axis=0),6).tolist())
    lengths=np.array([4*n for _,_,n in active]);print('Decoded samples total',int(lengths.sum()),'min/median/max',int(lengths.min()),int(np.median(lengths)),int(lengths.max()),'seconds at assumed 8kHz',lengths.sum()/8000)
    if wav_dir:
        # Short excerpts, no claimed identification or confirmed sample rate.
        for pos in (0,1,3):
            pieces=[]
            for i,o,n in active:
                if i%4==pos and i//4<5:
                    pieces.extend([pcm(o,n,(0,1,2,3)),np.zeros(2000,dtype=np.int16)])
            with wave.open(str(Path(wav_dir)/f'dsp_data_group_position_{pos}.wav'),'wb') as w:
                w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(np.concatenate(pieces).astype('<i2').tobytes())
    print('No DSP execution, physical radio, ASR identification, confirmed sample rate, firmware modification, or WRR test.')
if __name__=='__main__':run(sys.argv[1:],Path(__file__).parent)
