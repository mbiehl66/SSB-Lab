"""Bounded ARM/Thumb instruction interpreter for IC-7300 comparison routines.
Not a complete CPU or peripheral emulator. Fail on unsupported instructions.
"""
import hashlib, struct, sys, zipfile
from verify_stage3 import decode
BASE=0x20005000; RECORD=0x203def00; FLAGS=0x2039013a; STACK=0x21001000; RET=0x21002000; MASK=0xffffffff

def sign(v,n): return v-(1<<n) if v&(1<<(n-1)) else v
class CPU:
    def __init__(self,body):
        self.body=body; self.mem={}; self.r=[0]*16; self.r[13]=STACK; self.r[14]=RET; self.z=False; self.c=False; self.thumb=False; self.steps=0
    def read(self,a,n=4):
        return int.from_bytes(bytes(self.mem[a+i] if a+i in self.mem else self.body[a+i-BASE] if BASE<=a+i<BASE+len(self.body) else 0 for i in range(n)),'little')
    def write(self,a,v,n=4):
        for i in range(n):self.mem[a+i]=(v>>(8*i))&255
    def put(self,a,v):
        for i,b in enumerate(v):self.write(a+i,b,1)
    def cmp(self,a,b):self.z=a==b;self.c=a>=b
    def cond(self,c):return {0:self.z,1:not self.z,2:self.c,3:not self.c,14:True}[c]
    def push(self,regs):
        self.r[13]-=4*len(regs)
        for i,k in enumerate(regs): self.write(self.r[13]+4*i,self.r[k])
    def pop(self,regs):
        for i,k in enumerate(regs):self.r[k]=self.read(self.r[13]+4*i)
        self.r[13]+=4*len(regs)
        if 15 in regs:self.thumb=bool(self.r[15]&1);self.r[15]&=~1
    def run(self,start,stops):
        self.r[15]=start;self.thumb=False
        while self.r[15] not in stops:
            self.steps+=1
            if self.steps>10000:raise RuntimeError('step limit')
            p=self.r[15]; r=self.r
            if self.thumb:
                w=self.read(p,2);r[15]=p+2
                if w&0xfe00==0xb400:self.push([i for i in range(8) if w>>i&1]+([14] if w&256 else []))
                elif w&0xfe00==0xbc00:self.pop([i for i in range(8) if w>>i&1]+([15] if w&256 else []))
                elif w&0xff00==0x4600:r[(w&7)|((w>>4)&8)]=r[(w>>3)&15]
                elif w&0xf800==0x2000:r[(w>>8)&7]=w&255;self.z=(w&255)==0
                elif w&0xfe00==0x1c00:
                    v=(r[(w>>3)&7]+((w>>6)&7));r[w&7]=v&MASK;self.z=(v&MASK)==0;self.c=v>MASK
                elif w&0xffc0==0x4280:self.cmp(r[w&7],r[(w>>3)&7])
                elif w&0xfe00==0x5c00:r[w&7]=self.read(r[(w>>3)&7]+r[(w>>6)&7],1)
                elif w&0xfe00==0x1a00:
                    a,b=r[(w>>3)&7],r[(w>>6)&7];self.cmp(a,b);r[w&7]=(a-b)&MASK
                elif w&0xf000==0xd000:
                    if self.cond((w>>8)&15):r[15]=p+4+2*sign(w&255,8)
                elif w&0xf800==0xe000:r[15]=p+4+2*sign(w&2047,11)
                else:raise RuntimeError(f'Thumb {p:x}: {w:x}')
                continue
            w=self.read(p);r[15]=p+4
            if w&0xfe000000==0xfa000000:
                r[14]=p+4;r[15]=p+8+4*sign(w&0xffffff,24)+2*((w>>24)&1);self.thumb=True;continue
            if not self.cond(w>>28):continue
            if w&0x0ffffff0==0x012fff10:
                a=r[w&15];self.thumb=bool(a&1);r[15]=a&~1
            elif w&0x0e000000==0x0a000000:
                if w&(1<<24):r[14]=p+4
                r[15]=p+8+4*sign(w&0xffffff,24)
            elif w&0xffff0000==0xe92d0000:self.push([i for i in range(16) if w>>i&1])
            elif w&0xffff0000==0xe8bd0000:self.pop([i for i in range(16) if w>>i&1])
            elif w&0x0c000000==0x04000000:
                assert w&(1<<24) and not w&(1<<21)
                rn=(w>>16)&15; rd=(w>>12)&15; off=w&4095
                if w&(1<<25):
                    assert not w&0x70;off=r[w&15]<<((w>>7)&31)
                a=(p+8 if rn==15 else r[rn])+ (off if w&(1<<23) else -off);n=1 if w&(1<<22) else 4
                if w&(1<<20):r[rd]=self.read(a,n)
                else:self.write(a,r[rd],n)
            elif w&0x0c000000==0 and w&(1<<25):
                op=(w>>21)&15; rn=(w>>16)&15;rd=(w>>12)&15;rot=2*((w>>8)&15);v=w&255;v=((v>>rot)|(v<<(32-rot)))&MASK;a=p+8 if rn==15 else r[rn]
                if op==10:self.cmp(a,v)
                elif op==13:r[rd]=v
                elif op==4:r[rd]=(a+v)&MASK
                elif op==0:r[rd]=a&v
                else:raise RuntimeError(f'ARM DP {p:x}: {w:x}')
            else:raise RuntimeError(f'ARM {p:x}: {w:x}')
        return r[15]

def run(path):
    b=zipfile.ZipFile(path).read('7300_142.dat');assert hashlib.sha256(b).hexdigest()=='8cf5324a126f105cd2307c30b191b9dd8183f86b2c8bf229e61bf9a6a8c32f32'
    body=decode(b[0x10030:0x10030+1676645],struct.unpack_from('<I',b,0x1002c)[0]); revs=[b'3.11',b'9.01',b'9.02']; versions=lambda v:(v,b'2.00',b'3.16')
    def runtime(cpu,v):
        for i,x in enumerate(v):cpu.put(RECORD+13*i,x)
    def select(old,new):
        c=CPU(body);runtime(c,old);c.r[7]=FLAGS
        for i in range(3):
            c.write(STACK+4*i,RECORD+13*i);c.write(FLAGS+i,0xa5,1)
        # SD file read and character validation are outside scope. Inject each valid field as already read.
        for i,x in enumerate(new):
            c.r[5]=i;c.put(STACK+12,x);c.run(0x200254f4,{0x20025534});assert c.r[5]==i+1
        out=[]
        for i in range(3):
            c.r[0]=i;c.r[14]=RET;c.run(0x20021ff0,{RET});out.append(c.r[0])
        return tuple(out),c.steps
    def boot(target,actual):
        m=bytearray(body);off=0x2002a4a8-BASE;assert m[off:off+4]==b'3.11';m[off:off+4]=target;c=CPU(m);runtime(c,actual)
        end=c.run(0x2002a3c0,{RET,0x20017358});return ('match' if end==RET else f'flag({c.r[0]})'),c.steps
    steps=0
    for old in revs:
        for new in revs:
            f,n=select(versions(old),versions(new));x,k=boot(new,versions(new));y,l=boot(new,versions(old));steps+=n+k+l
            assert f==(int(old!=new),0,0) and x=='match' and y==('match' if old==new else 'flag(0)')
            print(old.decode(),'->',new.decode(),'flags',f,'matched boot',x,'old DSP boot',y)
    for new in revs:
        for actual in ((b'9.99',b'2.00',b'3.16'),(new,b'2.01',b'3.16'),(new,b'2.00',b'3.17')):
            x,k=boot(new,actual);steps+=k;assert x=='flag(0)'
    for i in (1,2):
        new=list(versions(revs[0]));new[i]=b'9.99';f,n=select(versions(revs[0]),new);steps+=n;assert f==tuple(int(j==i) for j in range(3))
    for new in revs:
        x,k=boot(new,(b'    ',b'2.00',b'3.16'));steps+=k;assert x=='flag(1)'
    print('PASS 9 paired transitions, 9 incompatible cases, 2 other-component selections, 3 blank-program cases;',steps,'instructions stepped (including conditional skips).')
    print('Bounded execution only: no SD, MD5 routine, flash, DSP CPU, version handshake, or full firmware boot.')
if __name__=='__main__':run(sys.argv[1])
