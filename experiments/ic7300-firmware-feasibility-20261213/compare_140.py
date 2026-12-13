"""Read-only comparison of four official releases and bounded gate execution."""
import sys, hashlib
from cross_version import load
from arm_gate_exec import CPU,RECORD,FLAGS,STACK,RET

def run(paths):
    stock={v:load(p) for v,p in zip((140,141,142,143),paths)}
    assert len(stock)==4
    ref=stock[142]
    for v,(b,p,m,used,x) in stock.items():
        print(v,'SHA256',hashlib.sha256(b).hexdigest(),'length',len(b),'body',len(m),'compressed body',used,'MD5 4/4')
        assert b[:44]==ref[0][:44] and p[1:]==ref[1][1:] and x==ref[4]
        assert b[44:0x1002c]==ref[0][44:0x1002c] and b[0x21002c:44+2436080]==ref[0][0x21002c:44+2436080]
        assert b[0x4f2c:0x4f3c]==ref[0][0x4f2c:0x4f3c]
    print('PASS bootloader, resources, marker and all DSP/FPGA payloads identical')
    def delta(v):return -676 if v in (140,141) else 0
    def selection_delta(v):return -920 if v==140 else delta(v)
    def boot_delta(v):return -984 if v==140 else delta(v)
    def runtime(c,vs):
        for i,x in enumerate(vs):c.put(RECORD+13*i,x)
    def select(src,old,new):
        c=CPU(stock[src][2]);runtime(c,old);c.r[7]=FLAGS;d=delta(src)
        for i in range(3):c.write(STACK+4*i,RECORD+13*i);c.write(FLAGS+i,0xa5,1)
        for i,x in enumerate(new):
            c.r[5]=i;c.put(STACK+12,x);c.run(0x200254f4+selection_delta(src),{0x20025534+selection_delta(src)});assert c.r[5]==i+1
        out=[]
        for i in range(3):c.r[0]=i;c.r[14]=RET;c.run(0x20021ff0+d,{RET});out.append(c.r[0])
        return tuple(out),c.steps
    def boot(dst,actual):
        c=CPU(stock[dst][2]);runtime(c,actual);end=c.run(0x2002a3c0+boot_delta(dst),{RET,0x20017108 if dst in (140,141) else 0x20017358});return ('match' if end==RET else f'flag({c.r[0]})'),c.steps
    versions=(b'3.11',b'2.00',b'3.16');steps=0;tests=0
    for src in stock:
        for dst in stock:
            f,k=select(src,versions,versions);r,l=boot(dst,versions);steps+=k+l;tests+=1
            assert f==(0,0,0) and r=='match';print(src,'->',dst,'flags',f,'boot gate',r)
    for dst in stock:
        for rev in (b'9.01',b'9.02'):
            f,k=select(142,(rev,*versions[1:]),versions);r,l=boot(dst,versions);steps+=k+l;tests+=1
            assert f==(1,0,0) and r=='match';print(rev.decode(),'->',dst,'flags',f,'boot gate',r)
    for rev in (b'9.01',b'9.02'):
        f,k=select(143,versions,(rev,*versions[1:]));r,l=boot(143,(rev,*versions[1:]));steps+=k+l
        assert f==(1,0,0) and r=='flag(0)';print('143 ->',rev.decode(),'flags',f,'unmodified 143 boot gate',r)
    print('PASS',tests,'stock/restore transitions; 2 custom selection/rejection tests;',steps,'instruction steps (including conditional skips).')
    print('Bounded execution only; injected identities; no full update, flash, DSP boot or physical radio.')
if __name__=='__main__':run(sys.argv[1:])
