"""Execute stock 1.42 updater ARM code with explicit peripheral substitutes.
Not a full CPU/radio emulator. No physical writes. Python 3, stdlib only.
"""
import struct, hashlib, zipfile, sys
from verify_stage3 import decode
MASK=0xffffffff; BASE=0x20000000; LOAD=0x20005000; END=0x20fff000

def package(path):
    with zipfile.ZipFile(path) as z:b=z.read(next(n for n in z.namelist() if n.endswith('.dat')))
    sizes=struct.unpack_from('<7I',b,16);p=44;parts=[]
    for n,m in zip((sizes[0],sizes[1],sizes[3],sizes[5]),(0,sizes[2],sizes[4],sizes[6])):
        c=b[p:p+n];assert hashlib.md5(c).digest()==b[p+n:p+n+16];p+=n+16
        parts.append(decode(c,m) if m else c)
    assert b[p:]==b'7e'
    c=b[0x10030:0x21002c];n=struct.unpack_from('<I',b,0x1002c)[0]
    try:body=decode(c,n)
    except AssertionError as e:
        used=e.args[0][0];assert c[used:]==b'\xff'*(len(c)-used);body=decode(c[:used],n)
    return b,parts,body

class Machine:
    def __init__(self,source,target,code,fault='',active=0):
        self.src,self.old,_=source;self.file,self.new,_=target;self.fault=fault;self.sizes=struct.unpack_from('<7I',self.file,16)
        self.ram=bytearray(16<<20);self.put(LOAD,code);self.main=bytearray(b'\xff'*(8<<20));self.dsp=bytearray(b'\xff'*(4<<20));self.events=[];self.steps=0;self.pos=0;self.md={};self.r=[0]*16;self.r[13]=END;self.r[14]=END;self.pc=0x20025ae4;self.z=self.n=self.c=self.v=False;self.calls={};self.sync=0
        slot=(0x10000,0x400000)[active];self.main[:0x10000]=self.old[0][:0x10000];self.main[slot:slot+len(self.old[0])-0x10000]=self.old[0][0x10000:]
        if active:self.main[0x7f0000:0x7f0010]=self.src[0x4f2c:0x4f3c]
        for off,part in zip((0,0x50000,0x100000),self.old[1:]):self.dsp[off:off+len(part)]=part
        self.dsp[0x28000:0x28004]=b'KEEP';self.w(0x20390398,1-active,1)
        self.w(0x20390317,0,1);self.w(0x20390308,0,1);self.w(0x20390306,0,1)
        flags=bytes(int(self.src[i:i+4]!=self.file[i:i+4]) for i in (4,8,12));self.put(0x2039013a,flags)
        if fault=='bad-main':self.file=self.file[:0x10100]+bytes([self.file[0x10100]^1])+self.file[0x10101:]
        if fault=='bad-dsp':
            p=44+len(self.old[0])+16;self.file=self.file[:p+100]+bytes([self.file[p+100]^1])+self.file[p+101:]
    def get(self,a,n):
        if BASE<=a<=BASE+len(self.ram)-n:return bytes(self.ram[a-BASE:a-BASE+n])
        if 0x18000000<=a<=0x18800000-n:return bytes(self.main[a-0x18000000:a-0x18000000+n])
        raise ValueError(('read',hex(a),n))
    def put(self,a,b):
        assert BASE<=a<=BASE+len(self.ram)-len(b),(hex(a),len(b));self.ram[a-BASE:a-BASE+len(b)]=b
    def rd(self,a,n=4):return int.from_bytes(self.get(a,n),'little')
    def w(self,a,v,n=4):self.put(a,(v&((1<<(8*n))-1)).to_bytes(n,'little'))
    def reg(self,i):return self.pc+8 if i==15 else self.r[i]
    def shift(self,v,t,k):
        if t==0:return (v<<k)&MASK
        if t==1:return v>>(k or 32)
        if t==2:return ((v if v<0x80000000 else v-(1<<32))>>(k or 32))&MASK
        return ((v>>(k or 1))|(v<<(32-(k or 1))))&MASK
    def call(self,a):
        self.calls[a]=self.calls.get(a,0)+1;r=self.r;x,y,z,q=r[:4]
        if a in (0x20037604,0x20024cd0,0x20024850):return True
        if a==0x200bc5f4:self.w(z,1);r[0]=0
        elif a==0x200214b0:pass
        elif a==0x200bc754:self.pos=y;self.w(q,y);r[0]=0
        elif a==0x200bc6a4:
            b=self.file[self.pos:self.pos+z];self.pos+=len(b);self.put(y,b);self.w(q,len(b));r[0]=0
        elif a==0x200bc64c:r[0]=0;self.events.append('close')
        elif a==0x2003c860:self.md[x]=hashlib.md5()
        elif a==0x2003d38c:self.md[x].update(self.get(y,z))
        elif a==0x2003d458:self.put(x+88,self.md[x].digest())
        elif a==0x2017c81e:r[0]=int(self.get(x,z)!=self.get(y,z))
        elif a==0x2017c618:r[0]=x//y
        elif a==0x2017c758:self.put(x,bytes([z&255])*y)
        elif a==0x2017c710:self.put(x,self.get(y,z))
        elif a==0x20024bb8:
            assert x%65536==0 and x==y;self.main[x:x+65536]=b'\xff'*65536;self.events.append(('erase',x))
        elif a==0x20024a60:
            b=self.get(y,z);assert all((u&v)==v for u,v in zip(self.main[x:x+z],b));self.main[x:x+z]=b;self.events.append(('program',x,z))
        elif a==0x20025044:
            i=(0,0x50000,0x100000).index(y);part=decode(self.get(0x2047943c,self.sizes[1+2*i]),x);assert part==self.new[i+1];self.events.append(('DSP',i))
            if self.fault=='dsp-fail' and i==0:self.dsp[y:y+256]=part[:256];r[0]=MASK;return True
            self.dsp[y:y+len(part)]=part;r[0]=0
        elif a==0x20025288:self.events.append('reload')
        else:return False
        return True
    def run(self):
        while self.pc!=END:
            p=self.pc;w=self.rd(p);self.steps+=1;assert self.steps<50000
            cond=w>>28;ok=[self.z,not self.z,self.c,not self.c,self.n,not self.n,self.v,not self.v,self.c and not self.z,not self.c or self.z,self.n==self.v,self.n!=self.v,not self.z and self.n==self.v,self.z or self.n!=self.v,True,True][cond];nxt=p+4
            if not ok:self.pc=nxt;continue
            r=self.r;rn=(w>>16)&15;rd=(w>>12)&15
            if w&0x0ffffff0==0x012fff10:nxt=self.reg(w&15)
            elif (w>>25)&7==5:
                off=w&0xffffff;off=off-(1<<24) if off&(1<<23) else off;dest=p+8+4*off
                if cond==15:dest+=(w>>23)&2
                if w&(1<<24) or cond==15:
                    r[14]=nxt
                    if not self.call(dest):
                        assert dest in (0x20024db8,0x20024d60,0x20021ff0),hex(dest);nxt=dest
                else:nxt=dest
            elif (w>>25)&7==4:
                regs=[i for i in range(16) if w&(1<<i)];base=self.reg(rn);up=bool(w&(1<<23));pre=bool(w&(1<<24));a=base+(4 if pre else 0) if up else base-4*len(regs)+(0 if pre else 4)
                for i in regs:
                    if w&(1<<20):
                        v=self.rd(a)
                        if i==15:nxt=v
                        else:r[i]=v
                    else:self.w(a,self.reg(i))
                    a+=4
                if w&(1<<21):r[rn]=base+(4 if up else -4)*len(regs)
            elif w&0x0ff00000==0x03000000:r[rd]=((w>>4)&0xf000)|(w&0xfff)
            elif w&0x0fff0ff0==0x06ff0070:r[rd]=r[w&15]&65535
            elif w&0x0e000090==0x00000090 and w&0x60==0x20:
                assert w&(1<<24) and w&(1<<23) and w&(1<<22);a=self.reg(rn)+((w>>4)&0xf0)+(w&15)
                if w&(1<<20):r[rd]=self.rd(a,2)
                else:self.w(a,r[rd],2)
            elif w&0x0c000000==0x04000000:
                assert w&(1<<24) and not w&(1<<21)
                off=self.shift(self.reg(w&15),(w>>5)&3,(w>>7)&31) if w&(1<<25) else w&4095;a=self.reg(rn)+(off if w&(1<<23) else -off);n=1 if w&(1<<22) else 4
                if w&(1<<20):
                    if a==0x20390308 and self.rd(a,1)==2:self.w(a,0,1);self.sync+=1
                    r[rd]=self.rd(a,n)
                else:self.w(a,r[rd],n)
            elif w&0x0c000000==0:
                op=(w>>21)&15;a=self.reg(rn)
                if w&(1<<25):k=2*((w>>8)&15);b=w&255;b=((b>>k)|(b<<(32-k)))&MASK if k else b
                else:assert not w&16;b=self.shift(self.reg(w&15),(w>>5)&3,(w>>7)&31)
                if op==0:t=a&b
                elif op in (2,10):t=a-b;self.c=a>=b;self.v=bool((a^b)&(a^t)&0x80000000)
                elif op==3:t=b-a;self.c=b>=a;self.v=bool((b^a)&(b^t)&0x80000000)
                elif op==4:t=a+b
                elif op==12:t=a|b
                elif op==13:t=b
                elif op==15:t=~b
                else:raise ValueError((hex(p),hex(w),op))
                t&=MASK
                if w&(1<<20) or op==10:self.z=t==0;self.n=bool(t&0x80000000)
                if op!=10:r[rd]=t
            else:raise ValueError((hex(p),hex(w)))
            self.pc=nxt
        return self.r[0]

def main():
    old,new=(package(p) for p in sys.argv[1:3]);code=new[2]
    assert new[0][:16]==b'3wfU3.112.003.16' and old[0][:16]==b'3wfU3.102.003.14'
    for source,target,fault,active in [(new,old,'',0),(new,old,'',1),(new,new,'',0),(new,old,'bad-main',0),(new,old,'bad-dsp',0),(new,old,'dsp-fail',0)]:
        m=Machine(source,target,code,fault,active);result=m.run();ev=m.events;marker=any(isinstance(e,tuple) and e[:2]==('program',0x7f0000) for e in ev);transfers=[e[1] for e in ev if isinstance(e,tuple) and e[0]=='DSP'];print(f'{source[0][:16].decode()} -> {target[0][:16].decode()} active={active} fault={fault or "none"}: rc=0x{result:08x} instructions={m.steps} transfers={transfers} marker={marker} reload={"reload" in ev} sync={m.sync}',flush=True)
        assert (result==0)==(not fault);assert marker== (not fault);assert ("reload" in ev)==(not fault and target is old);assert m.dsp[0x28000:0x28004]==b'KEEP';assert m.main[:65536]==source[1][0][:65536];srcslot=(0x10000,0x400000)[active];assert m.main[srcslot:srcslot+len(source[1][0])-65536]==source[1][0][65536:]
        if not fault:
            assert transfers==([0,2] if target is old else []);slot=(0x400000,0x10000)[active];assert m.main[slot:slot+len(target[1][0])-65536]==target[1][0][65536:];assert all(m.dsp[o:o+len(p)]==p for o,p in zip((0,0x50000,0x100000),target[1][1:]));assert m.main[0x7f0000:0x7f0010]==(target[0][0x4f2c:0x4f3c] if not active else m.get(0x20025024,16))
    print('PASS six 1.42 orchestrator scenarios; simulated peripherals, no physical recovery or DSP execution')
if __name__=='__main__':main()
