"""Read-only v1.42 checks; protocol arithmetic model, not DSP emulation."""
import hashlib as h, struct as st, sys, zipfile
from verify_stage3 import decode

def main(path):
    b=zipfile.ZipFile(path).read('7300_142.dat')
    assert h.sha256(b).hexdigest()=='8cf5324a126f105cd2307c30b191b9dd8183f86b2c8bf229e61bf9a6a8c32f32'
    d=decode(b[0x10030:0x10030+1676645],st.unpack_from('<I',b,0x1002c)[0]); base=0x20005000
    def read(a,n):return d[a-base:a-base+n]
    def w(a):return st.unpack('<I',read(a,4))[0]
    # Confirm instruction words behind boot compatibility, identity formatting and page verification.
    checks={0x2002a13c:0x203def00,0x2002a3d4:0xe28f10cc,0x2002a3d8:0xfb05490f,0x2002a3fc:0xe3a04001,0x2002a404:0xe3a05001,0x2002a418:0xfb0548ff,0x2002a44c:0xfb0548f2,0x2002a498:0xeaffb3ae,0x200b23fc:0xe3a0202e,0x200b2b2c:0x203def0d,0x200b2b30:0x203def1a,0x200264b4:0x2018d224,0x20026090:0xebfffbeb,0x20025118:0xe3a04c01,0x20025160:0xe3a020ff,0x200251a4:0xeb0237aa,0x20025264:0xe3590005,0x200b30a0:0xe350000e,0x200b30c4:0xe7f34450,0x200b30d8:0xe5c01000,0x200b30f8:0xe3520c01,0x200b3104:0xe2600000,0x200b3110:0xe7df1a1f,0x200b3114:0xe1500003,0x200b311c:0xe1510004}
    for a,v in checks.items():assert w(a)==v,(hex(a),hex(w(a)),hex(v))
    print('PASS',len(checks),'original ARM instruction/literal checks')
    expected=[read(a,4) for a in (0x2002a4a8,0x2002a4c0,0x2002a4b8)]
    assert expected==[b'3.11',b'2.00',b'3.16']==[b[i:i+4] for i in (4,8,12)]
    print('Boot expectations',expected,'blank alternative',read(0x2002a4b0,4))
    print('Transfer bases',[hex(w(0x2018d224+i*4)) for i in range(3)])
    s=st.unpack_from('<7I',b,16); p=44+s[0]+16; chunks=[]
    for n,m in zip(s[1::2],s[2::2]):
        c=b[p:p+n];assert h.md5(c).digest()==b[p+n:p+n+16];chunks.append(decode(c,m));p+=n+16
    assert b[p:]==b'7e'
    assert chunks[0][-8:]==b'31101070' and chunks[1][-8:]==b'20001000' and chunks[2][:8]==b'31601130'
    assert chunks[0][0x1dfe4:0x1dfee]==b'3110\x001070\x00'
    print('Stock tags',chunks[0][-8:],chunks[1][-8:],chunks[2][:8],'DSP compiled strings at 0x1dfe4')
    # Semantic model of ARM receiver's 8-bit checksum and low-20-bit next-address check.
    def check(page,addr,checksum,next_addr):return ((-sum(page))&255)==checksum and ((addr+256)&0xfffff)==next_addr
    total=0
    for name,raw,addr in zip(('program','data','fpga'),chunks,(0,0x50000,0x100000)):
        count=0
        for i in range(0,len(raw),256):
            page=raw[i:i+256].ljust(256,b'\xff');a=addr+i;c=(-sum(page))&255;na=(a+256)&0xfffff
            assert check(page,a,c,na)
            bad=bytearray(page);bad[0]^=1;assert not check(bad,a,c,na)
            assert not check(page,a,c,(na+256)&0xfffff)
            count+=1
        total+=count
        print(name,'pages',count,'last-page pad',(-len(raw))%256,'write end exclusive',hex(addr+count*256))
    assert len(chunks[0])<=0x28000 and ((len(chunks[0])+255)//256)*256==0x28000
    print('PASS',total,'modeled valid page checks, single-bit corruption tests and wrong-address tests')
    # Diagnostic: checksum is not readback and does not detect every alteration.
    a=bytes([1,2])+bytes(254); z=bytes([2,1])+bytes(254)
    assert a!=z and check(z,0,(-sum(a))&255,256)
    print('PASS demonstrated byte-sum collision in synthetic page (not a flash test)')
    print('No executable modifications, firmware output, hardware connection or WRR test.')
if __name__=='__main__':main(sys.argv[1])
