"""Read-only stock 1.41/1.42 comparison and bounded ARM gate execution."""
import hashlib as h,struct as st,sys,zipfile
from pathlib import Path
from verify_stage3 import decode
from repack_test import parse
from arm_gate_exec import CPU,RECORD,FLAGS,STACK,RET,BASE

def load(path):
    with zipfile.ZipFile(path) as z:
        b=z.read(Path(path).stem+'.dat')
    s,p,t=parse(b); n=st.unpack_from('<I',b,0x1002c)[0]; c=b[0x10030:0x21002c]
    try: m=decode(c,n); used=len(c)
    except AssertionError as e:
        used=e.args[0][0]; m=decode(c[:used],n)
    assert all(v==255 for v in c[used:])
    return b,p,m,used,[decode(x,n) for x,n in zip(p[1:],s[2::2])]

def run(paths):
    stock={}
    for path,v in zip(paths,(141,142)):
        b,p,m,used,expanded=load(path); stock[v]=(b,p,m,expanded)
        print(v,'container',len(b),'SHA256',h.sha256(b).hexdigest(),'header',b[:16],'main expanded',len(m),'consumed',used,'all MD5 PASS')
        assert b'1.'+str(v)[1:].encode() in m
    a,p,m,x=stock[141];b,q,n,y=stock[142]
    for name,i in [('DSP Program',1),('DSP Data',2),('FPGA',3)]:
        assert p[i]==q[i] and x[i-1]==y[i-1];print(name,'stored and expanded identical',h.sha256(x[i-1]).hexdigest())
    assert a[44:0x1002c]==b[44:0x1002c] and a[0x21002c:44+2436080]==b[0x21002c:44+2436080]
    print('Bootloader and main resources identical; main body differs; marker',a[0x4f2c:0x4f3c])
    assert m!=n and a[:44]==b[:44]
    def runtime(c,vs):
        for i,x in enumerate(vs):c.put(RECORD+13*i,x)
    def select(body,delta,old,new):
        c=CPU(body);runtime(c,old);c.r[7]=FLAGS
        for i in range(3):c.write(STACK+4*i,RECORD+13*i);c.write(FLAGS+i,0xa5,1)
        for i,x in enumerate(new):
            c.r[5]=i;c.put(STACK+12,x);c.run(0x200254f4+delta,{0x20025534+delta});assert c.r[5]==i+1
        out=[]
        for i in range(3):c.r[0]=i;c.r[14]=RET;c.run(0x20021ff0+delta,{RET});out.append(c.r[0])
        return tuple(out),c.steps
    def boot(body,delta,handler,vs):
        c=CPU(body);runtime(c,vs);end=c.run(0x2002a3c0+delta,{RET,handler});return ('match' if end==RET else f'flag({c.r[0]})'),c.steps
    steps=0
    for src in (141,142):
        for dst in (141,142):
            s,_,sm,_=stock[src];t,_,tm,_=stock[dst];ds=-676 if src==141 else 0;dt=-676 if dst==141 else 0;handler=0x20017108 if dst==141 else 0x20017358
            old=tuple(s[i:i+4] for i in (4,8,12));new=tuple(t[i:i+4] for i in (4,8,12))
            f,k=select(sm,ds,old,new);r,l=boot(tm,dt,handler,new);steps+=k+l
            assert f==(0,0,0) and r=='match';print(src,'->',dst,'DSP flags',f,'target boot gate',r)
    # Custom identity -> both official packages. Source custom uses 1.42 updater instructions unchanged.
    for dst in (141,142):
        t,_,tm,_=stock[dst];dt=-676 if dst==141 else 0;handler=0x20017108 if dst==141 else 0x20017358;new=tuple(t[i:i+4] for i in (4,8,12))
        for rev in (b'9.01',b'9.02'):
            f,k=select(n,0,(rev,b'2.00',b'3.16'),new);r,l=boot(tm,dt,handler,new);steps+=k+l
            assert f==(1,0,0) and r=='match';print(rev.decode(),'->',dst,'DSP flags',f,'target boot gate',r)
    print('PASS 8 bounded transitions;',steps,'instruction steps; no complete updater or actual flash')
if __name__=='__main__':run(sys.argv[1:])
