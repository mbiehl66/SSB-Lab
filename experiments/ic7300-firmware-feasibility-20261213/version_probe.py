"""In-memory v1.42 paired version experiment. No firmware file written."""
import hashlib as h, struct as st, sys, zipfile
from verify_stage3 import decode
from repack_test import parse, encode, ais
BASE=0x20005000; E=0x2002a4a8-BASE; START=0x10030; END=0x21002c; USED=1676645
REVS=(b'3.11',b'9.01',b'9.02')
def sha(d): return h.sha256(d).hexdigest()
def word(d,a): return st.unpack_from('<I',d,a-BASE)[0]
def patch(d,p,old,new):
    assert len(old)==len(new) and d[p:p+len(old)]==old
    return d[:p]+new+d[p+len(old):]
def diff(a,b):
    assert len(a)==len(b)
    return {i for i,(x,y) in enumerate(zip(a,b)) if x!=y}
def run(path):
    b=zipfile.ZipFile(path).read('7300_142.dat')
    assert sha(b)=='8cf5324a126f105cd2307c30b191b9dd8183f86b2c8bf229e61bf9a6a8c32f32'
    s,p,tail=parse(b); n=st.unpack_from('<I',b,0x1002c)[0]
    m=decode(b[START:START+USED],n); d=decode(p[1],s[2]); a=ais(d)
    assert b[START+USED:END]==b'\xff'*(END-START-USED)
    assert m[E:E+4]==REVS[0] and m.count(REVS[0])==1
    assert d[0x1dfe4:0x1dfee]==b'3110\x001070\x00' and d[-8:]==b'31101070'
    for addr,v in {0x20025500:0xfb055cc5,0x20025508:0x0a000004,0x20025510:0xe7c70005,0x20025524:0xe7c70005,0x2002a3d8:0xfb05490f,0x2002a3e0:0x0a000008,0x2002a3fc:0xe3a04001,0x2002564c:0x2018d230}.items(): assert word(m,addr)==v
    bitmap=word(m,0x2002564c)-BASE; masks=word(m,0x20006850)-BASE
    assert all(m[bitmap+(c>>3)]&m[masks+(c&7)] for v in REVS for c in v)
    print('PASS stock preflight character bitmap permits',*[v.decode() for v in REVS],flush=True)
    results={REVS[0]:(b,m,d)}
    for v in REVS[1:]:
        tag=v.replace(b'.',b'')+b'0'; mm=patch(m,E,REVS[0],v)
        dd=patch(d,0x1dfe4,b'3110',tag); dd=patch(dd,len(d)-8,b'3110',tag)
        md,ddd=diff(m,mm),diff(d,dd)
        assert md<=set(range(E,E+4)) and ddd<=set(range(0x1dfe4,0x1dfe8))|set(range(len(d)-8,len(d)-4))
        aa=ais(dd); assert a[:2]==aa[:2] and a[3]==aa[3] and [(x,len(y)) for x,y in a[2]]==[(x,len(y)) for x,y in aa[2]]
        cm,cd=encode(mm),encode(dd); assert len(cm)<=END-START
        main=p[0][:START-44]+cm+b'\xff'*(END-START-len(cm))+p[0][END-44:]
        ss=list(s); ss[1]=len(cd)
        new=b[:4]+v+b[8:16]+st.pack('<7I',*ss)+b''.join(x+h.md5(x).digest() for x in [main,cd,*p[2:]])+tail
        ns,np,nt=parse(new)
        assert np[0][:START-44]==p[0][:START-44] and np[0][END-44:]==p[0][END-44:]
        assert np[2:]==p[2:] and ns[:1]+ns[2:]==s[:1]+s[2:] and nt==tail
        assert decode(np[0][START-44:START-44+len(cm)],n)==mm and decode(np[1],ns[2])==dd
        results[v]=(new,mm,dd)
        print('PASS',v.decode(),'main compressed',len(cm),'DSP compressed',len(cd),'container',len(new),'changed main bytes',len(md),'DSP bytes',len(ddd),'SHA256',sha(new),flush=True)
    # Semantic model only, not processor execution; runtime identity is inferred.
    def identity(v):
        t=results[v][2][0x1dfe4:0x1dfe7]; return t[:1]+b'.'+t[1:]
    def compatible(m,vs):return vs==(m[E:E+4],b'2.00',b'3.16')
    for old in REVS:
        for new in REVS:
            image,mm,dd=results[new]; runtime=(identity(old),b'2.00',b'3.16'); target=(image[4:8],image[8:12],image[12:16]); f=tuple(int(x!=y) for x,y in zip(runtime,target))
            assert f==(int(old!=new),0,0) and compatible(mm,(identity(new),b'2.00',b'3.16')) and compatible(mm,runtime)==(old==new)
            print('MODEL',old.decode(),'->',new.decode(),'flags',f,'target boot pair PASS')
    for _,mm,_ in results.values():
        assert not compatible(mm,(b'9.99',b'2.00',b'3.16'))
        assert not compatible(mm,(mm[E:E+4],b'2.01',b'3.16'))
        assert not compatible(mm,(mm[E:E+4],b'2.00',b'3.17'))
    print('PASS 9 modeled transitions, 9 incompatible boot cases, 2 actual container roundtrips')
    print('No .dat written; no firmware execution, physical update, rollback or WRR measured.')
if __name__=='__main__':run(sys.argv[1])
