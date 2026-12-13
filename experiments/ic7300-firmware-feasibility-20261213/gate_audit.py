"""Read-only checks of v1.42 main-CPU updater selection; no firmware output."""
import hashlib as h, struct as st, sys, zipfile
from verify_stage3 import decode

def main(path):
    b=zipfile.ZipFile(path).read('7300_142.dat')
    assert h.sha256(b).hexdigest()=='8cf5324a126f105cd2307c30b191b9dd8183f86b2c8bf229e61bf9a6a8c32f32'
    n=st.unpack_from('<I',b,0x1002c)[0]
    # Actual consumed length independently measured by bounded main-slot decoder.
    d=decode(b[0x10030:0x10030+1676645],n); base=0x20005000
    print('Main bytes',len(d),'SHA256',h.sha256(d).hexdigest())
    def read(a,n):return d[a-base:a-base+n]
    def w(a):return st.unpack('<I',read(a,4))[0]
    for a,expected in {
        0x20021ff8:0xe59f117c,0x20021ffc:0xe7d10000,
        0x2002217c:0x2039013a,0x20025648:0x2039013a,
        0x20025644:0x203def00,0x2002549c:0xe59f71a4,
        0x20025404:0xe58d0000,0x20025408:0xe280000d,
        0x2002540c:0xe58d0004,0x20025410:0xe280000d,
        0x20025414:0xe58d0008,0x200254a8:0xe3a02004,
        0x200254f4:0xe79d1105,0x200254f8:0xe3a02004,
        0x20025500:0xfb055cc5,0x2002550c:0xe3a00001,
        0x20025510:0xe7c70005,0x20025520:0xe3a00000,
        0x20025524:0xe7c70005,0x20025530:0xe3550003,
        0x2002765c:0xebfff764,0x20025e88:0xebfff058,
        0x20025f30:0xebfff02e,0x20025550:0xeb025c7f,
        0x200255ac:0xebfffc8c,0x20024814:0xfb056000,
        0x20024834:0xfb055ff8}.items():
        assert w(a)==expected;print(f'{a:08x} {w(a):08x} PASS')
    assert read(0x20024a40,4)==b[:4]==b'3wfU'
    assert read(0x20024a44,2)==b[-2:]==b'7e'
    print('Header',b[:16], 'trailer',b[-2:], 'magic constants match')
    print('Runtime version addresses',*[hex(0x203def00+13*i) for i in range(3)])
    # Semantic model of observed byte comparison; not ARM execution.
    header=[b[i:i+4] for i in (4,8,12)]
    def flags(file_versions,runtime):return [int(a!=z) for a,z in zip(file_versions,runtime)]
    assert flags(header,header)==[0,0,0]
    for i in range(3):
        v=header.copy();v[i]=b'9.99';f=flags(v,header)
        assert f==[int(j==i) for j in range(3)]
        print('PASS modeled mismatch index',i,'flags',f)
    print('Runtime identity strings not read from hardware; no actual update or flash.')
if __name__=='__main__':main(sys.argv[1])
