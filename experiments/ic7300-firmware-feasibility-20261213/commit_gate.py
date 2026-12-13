"""Execute bounded stock ARM commit gates, with flash/reload calls stubbed."""
import hashlib,struct,sys,zipfile,itertools
from verify_stage3 import decode
BASE=0x20005000; SP=0x21001000

def load(path):
    with zipfile.ZipFile(path) as z: b=z.read(z.namelist()[0])
    s=struct.unpack_from('<7I',b,16); p=44
    for n in (s[0],s[1],s[3],s[5]):
        assert hashlib.md5(b[p:p+n]).digest()==b[p+n:p+n+16];p+=n+16
    assert b[p:]==b'7e'
    c=b[0x10030:0x21002c];n=struct.unpack_from('<I',b,0x1002c)[0]
    try: d=decode(c,n)
    except AssertionError as e:
        used=e.args[0][0]; assert c[used:]==b'\xff'*(len(c)-used);d=decode(c[:used],n)
    return b,d

def run_gate(body,start,stop,r,mem,events):
    pc=start;z=False;steps=0
    def read(a,n):
        if BASE<=a<BASE+len(body):return int.from_bytes(body[a-BASE:a-BASE+n],'little')
        return sum(mem.get(a+i,0)<<(8*i) for i in range(n))
    while pc!=stop:
        steps+=1;assert steps<100
        w=read(pc,4);p=pc;pc+=4;cond=w>>28
        assert cond in (0,1,14)
        if cond==0 and not z or cond==1 and z:continue
        if (w>>25)&7==5:
            off=w&0xffffff;off=off-(1<<24) if off&(1<<23) else off;dest=p+8+4*off
            if w&(1<<24):
                assert dest in (0x20024d60,0x20025288);events.append('marker' if dest==0x20024d60 else 'reload')
            else:pc=dest
        elif w&0x0ff00000==0x03500000:z=r[(w>>16)&15]==(w&255)
        elif w&0x0ff00000==0x03a00000:r[(w>>12)&15]=w&255
        elif w&0x0ff00000==0x02800000:r[(w>>12)&15]=r[(w>>16)&15]+(w&255)
        elif w&0x0c000000==0x04000000:
            assert w&(1<<24) and w&(1<<23) and not w&(1<<25) and not w&(1<<21)
            rn=(w>>16)&15;rd=(w>>12)&15;a=(p+8 if rn==15 else r[rn])+(w&4095);n=1 if w&(1<<22) else 4
            if w&(1<<20):r[rd]=read(a,n)
            else:
                for i in range(n):mem[a+i]=(r[rd]>>(8*i))&255
        else:raise ValueError((hex(p),hex(w)))
    return steps

def main(paths):
    boot=set()
    for path in paths:
        b,d=load(path);boot.add(hashlib.sha256(b[44:0x1002c]).hexdigest())
        print(path.split('/')[-1], '4 MD5 valid; boot SHA256',hashlib.sha256(b[44:0x1002c]).hexdigest())
        if not path.endswith(('142.zip','143.zip')):continue
        def word(a):return struct.unpack_from('<I',d,a-BASE)[0]
        checks={0x20025db8:0xebfffbfe,0x20025dcc:0xe3a0a001,0x20025e08:0xebfffbea,0x20025e2c:0xebfffbcb,0x20025e54:0xe3500000,0x20025e60:0xea0000a8,0x20025e64:0xe35a0001,0x20025e68:0x0a00001f,0x20025e6c:0xe3a0a001,0x20025eec:0xe3a0a000,0x20026090:0xebfffbeb,0x200260bc:0x1a000011,0x200260d8:0xebfffc6a,0x200260f0:0xebfffb1a,0x20024d9c:0xebffff85,0x20024dac:0xebffff2b,0x20024e8c:0xfb055e62}
        # memcmp BLX relocated in 1.43; omit its exact encoding there.
        if path.endswith('143.zip'):checks.pop(0x20024e8c)
        for a,w in checks.items():assert word(a)==w,(hex(a),hex(word(a)),hex(w))
        cases=steps=0
        for changed,failed,program,fpga in itertools.product((0,1),repeat=4):
            r=[0]*16;r[13]=SP;r[10]=changed;r[11]=0x2039011c;mem={SP+112:program,SP+114:fpga};events=[]
            steps+=run_gate(d,0x20025e18,0x20025e3c,r,mem,events)
            assert events==(['marker'] if changed else [])
            # Middle path assumes main MD5 passed; latch prevents a second marker write.
            r[10]=1-changed;r[6]=failed
            steps+=run_gate(d,0x200260b8,0x20026108,r,mem,events)
            expected=(['marker'] if changed else [])+([] if failed else (['reload'] if program or fpga else [])+([] if changed else ['marker']))
            assert events==expected,(changed,failed,program,fpga,events,expected);cases+=1
        print('PASS',len(checks),'static words;',cases,'bounded gate cases;',steps,'instruction steps')
    assert len(boot)==1;print('PASS all five bootloader regions identical')
    print('No flash calls executed; no complete updater or hardware test.')
if __name__=='__main__':main(sys.argv[1:])
