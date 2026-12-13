"""Offline IC-7300 v1.42 DSP component repack experiment. No image written."""
import hashlib as h, struct as st, sys, zipfile
from collections import deque
from verify_stage3 import decode

def parse(b):
    s = st.unpack_from('<7I', b, 16); p = 44; parts = []
    for n in (s[0], s[1], s[3], s[5]):
        c = b[p:p+n]; assert len(c)==n and h.md5(c).digest()==b[p+n:p+n+16]
        parts.append(c); p += n+16
    assert b[p:] == b'7e'
    return s, parts, b[p:]

def encode(d):
    # Greedy LZSS, recent 64 matches per three-byte prefix, 4095-byte window.
    index = {}; out = bytearray(); i = 0
    while i < len(d):
        flag_pos = len(out); out.append(0)
        for k in range(8):
            if i == len(d): break
            n = 0; source = 0; limit = min(18, len(d)-i)
            if limit >= 3:
                for j in reversed(index.get(d[i:i+3], ())):
                    if i-j > 4095: break
                    m = 3
                    while m < limit and d[j+m] == d[i+m]: m += 1
                    if m > n: n, source = m, j
                    if n == limit: break
            if n >= 3:
                a = (4078+source)&4095
                out.extend((a&255, ((a>>4)&240)|(n-3)))
            else:
                n = 1; out[flag_pos] |= 1<<k; out.append(d[i])
            for j in range(i, min(i+n,len(d)-2)):
                index.setdefault(d[j:j+3],deque(maxlen=64)).append(j)
            i += n
    return bytes(out)

def ais(d):
    assert d[:4]==b'TIPA'; p=4; loads=[]; ops=[]
    w=lambda o:st.unpack_from('<I',d,o)[0]
    while True:
        op=w(p); ops.append(op)
        if op==0x58535963: p+=4
        elif op==0x5853590d: p+=8+4*(w(p+4)>>16)
        elif op==0x58535901:
            a,n=w(p+4),w(p+8); loads.append((a,d[p+12:p+12+n])); p+=12+((n+3)&~3)
        elif op==0x58535906: return p+8,w(p+4),loads,ops
        else: raise ValueError(hex(op))

def run(path):
    b=zipfile.ZipFile(path).read('7300_142.dat'); s,parts,tail=parse(b)
    d=decode(parts[1],s[2]); end,entry,loads,ops=ais(d)
    assert d[end:-8]==b'\xff'*(len(d)-end-8) and d[-8:]==b'31101070'
    print('AIS',hex(end),hex(entry),'padding',len(d)-end-8,'tag',d[-8:].decode())
    print('Opcodes:',','.join(hex(x) for x in ops))
    print('Loaded bytes',sum(len(x) for _,x in loads))
    # Reassemble original compressed components: exact identity.
    def assemble(c):
        ss=list(s);ss[1]=len(c)
        return b[:16]+st.pack('<7I',*ss)+b''.join(v+h.md5(v).digest() for v in [parts[0],c,*parts[2:]])+tail
    assert assemble(parts[1])==b; print('PASS exact stock container roundtrip')
    # Re-encoding unchanged program plus in-memory padding-only perturbation.
    for label,raw in [('stock_reencoded',d),('padding_probe',d[:end]+b'\xfe'+d[end+1:])]:
        c=encode(raw); assert decode(c,len(raw))==raw
        new=assemble(c); ns,np,nt=parse(new); assert np[0]==parts[0] and np[2:]==parts[2:] and nt==tail
        assert ns[:1]+ns[2:]==s[:1]+s[2:]
        r=decode(np[1],ns[2]); assert r==raw and ais(r)==ais(d) and r[-8:]==d[-8:]
        print('PASS',label,'compressed',len(c),'container',len(new),'decoded_changed_bytes',sum(a!=z for a,z in zip(r,d)),'all 4 MD5 valid, other components byte-identical, AIS unchanged')
        bad=bytearray(new);bad[s[0]+60]^=1
        try: parse(bad)
        except AssertionError: print('PASS DSP payload corruption rejected')
        else: raise AssertionError('corruption accepted')
    print('No output firmware written; no execution, updater or physical test.')
if __name__=='__main__':run(sys.argv[1])
