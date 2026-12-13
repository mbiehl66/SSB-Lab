"""Read-only verification of the original v1.42 ZIP and stage3 excerpts."""
import hashlib, struct, zipfile, re, sys
from pathlib import Path

def decode(data, size):
    ring=bytearray(4096); cursor=4078; out=bytearray(); pos=0
    while len(out)<size:
        flags=data[pos]; pos+=1
        for k in range(8):
            if len(out)==size: break
            if flags & (1<<k): vals=[data[pos]]; pos+=1
            else:
                a,b=data[pos:pos+2];pos+=2
                source=a|((b&240)<<4)
                vals=(ring[(source+i)&4095] for i in range((b&15)+3))
            for v in vals:
                if len(out)==size: break
                out.append(v);ring[cursor]=v;cursor=(cursor+1)&4095
    assert pos==len(data),(pos,len(data))
    return bytes(out)

def main(fw, stage):
    b=zipfile.ZipFile(fw).read('7300_142.dat'); z=zipfile.ZipFile(stage)
    print('Firmware bytes',len(b),'SHA256',hashlib.sha256(b).hexdigest())
    s=struct.unpack_from('<7I',b,16); p=44; chunks=[]
    for name,n,size in zip(('main','DSP Program','DSP Data','FPGA'),(s[0],s[1],s[3],s[5]),(None,s[2],s[4],s[6])):
        c=b[p:p+n]; assert hashlib.md5(c).digest()==b[p+n:p+n+16];print(name,hex(p),n,'MD5 PASS')
        if size:
            d=decode(c,size);chunks.append(d);print(' expanded',len(d),hashlib.sha256(d).hexdigest())
        p+=n+16
    print('Trailing bytes',b[p:].hex()); assert b[p:]==bytes.fromhex('3765')
    d=chunks[0]; assert hashlib.sha256(d).hexdigest()=='3093818ec5716abb00c16dd686a980c00812c88e73d0753b3c19e9f1d15429a1'
    print('DSP SHA256 agrees with stage3')
    word=lambda o:struct.unpack_from('<I',d,o)[0]; assert word(0)==0x41504954
    p=4; sections=[];entry=None
    while p<len(d):
        c=word(p)
        if c==0x58535901:
            a,n=word(p+4),word(p+8); sections.append((a,d[p+12:p+12+n]));print('AIS section',hex(a),hex(n));p+=12+((n+3)&~3)
        elif c==0x5853590d:
            v=word(p+4);n=v>>16;print('AIS function',v&65535,'args',n);p+=8+4*n
        elif c==0x58535906:
            entry=word(p+4);p+=8;break
        elif c==0x58535963: print('AIS opcode 0x58535963 (upstream assumes no args)');p+=4
        else: raise ValueError((hex(p),hex(c)))
    print('AIS entry',hex(entry),'script end',hex(p),'remainder bytes',len(d)-p,'tail',d[-8:])
    assert any(a<=entry<a+len(v) for a,v in sections)
    for name in ('nr_handler.dis','nr_init.dis','nr_processing.dis','nr_xrefs.txt'):
        match=bad=unmapped=0
        for line in z.read(name).decode().splitlines():
            m=re.match(r'^([0-9a-fA-F]{8})\s+([0-9a-fA-F]{4}|[0-9a-fA-F]{8})\s',line)
            if not m:continue
            a=int(m[1],16);v=int(m[2],16).to_bytes(len(m[2])//2,'little')
            candidates=[x[a-base:a-base+len(v)] for base,x in sections if base<=a and a+len(v)<=base+len(x)]
            if not candidates:unmapped+=1
            elif v in candidates:match+=1
            else:bad+=1
        print(name,'matched',match,'mismatched',bad,'unmapped',unmapped)
        assert not bad and not unmapped
    for name in z.namelist():print('STAGE3',name,hashlib.sha256(z.read(name)).hexdigest())
if __name__=='__main__':main(*sys.argv[1:])
