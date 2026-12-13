"""Read-only official cross-version gate test, including different stock DSP images."""
import sys, hashlib
from cross_version import load
from arm_gate_exec import CPU,STACK,RET
# (selection start, loop branch, flag reader, boot check, error handler, records, flags)
ADDR={112:(0x2002432c,0x2002436c,0x200210e0,0x20028e68,0x20016a18,0x203d9f28,0x20390130),
      140:(0x2002515c,0x2002519c,0x20021d4c,0x20029fe8,0x20017108,0x203def00,0x2039013a),
      141:(0x20025250,0x20025290,0x20021d4c,0x2002a11c,0x20017108,0x203def00,0x2039013a),
      142:(0x200254f4,0x20025534,0x20021ff0,0x2002a3c0,0x20017358,0x203def00,0x2039013a),
      143:(0x200254f4,0x20025534,0x20021ff0,0x2002a3c0,0x20017358,0x203def00,0x2039013a)}
def run(paths):
    assert len(paths)==5
    stock={v:load(p) for v,p in zip(ADDR,paths)}
    versions={v:tuple(b[i:i+4] for i in (4,8,12)) for v,(b,*_) in stock.items()}
    for v,(b,p,m,u,x) in stock.items():
        print(v,len(b),hashlib.sha256(b).hexdigest(),b[:16],'body',len(m),'consumed',u,'MD5 4/4')
    a,p,m,u,x=stock[112]; b,q,n,w,y=stock[142]
    for name,i in [('DSP Program',0),('DSP Data',1),('FPGA',2)]:
        print(name,'stored equal',p[i+1]==q[i+1],'decoded equal',x[i]==y[i],len(x[i]),hashlib.sha256(x[i]).hexdigest())
    assert [x[i]==y[i] for i in range(3)]==[False,True,False]
    assert [p[i]==q[i] for i in range(1,4)]==[False,True,False]
    print('Tags',x[0][-8:],x[1][-8:],x[2][:8])
    print('Bootloader equal',a[44:0x1002c]==b[44:0x1002c],'resources equal',a[0x21002c:44+2436080]==b[0x21002c:44+2436080])
    def runtime(c,vs,record):
        for i,x in enumerate(vs):c.put(record+13*i,x)
    def select(src,old,new):
        start,stop,reader,_,_,record,flags=ADDR[src];c=CPU(stock[src][2]);runtime(c,old,record);c.r[7]=flags
        for i in range(3):c.write(STACK+4*i,record+13*i);c.write(flags+i,0xa5,1)
        for i,x in enumerate(new):
            c.r[5]=i;c.put(STACK+12,x);c.run(start,{stop});assert c.r[5]==i+1
        out=[]
        for i in range(3):
            c.r[0]=i;c.r[14]=RET;c.run(reader,{RET});out.append(c.r[0])
        return tuple(out),c.steps
    def boot(dst,actual):
        _,_,_,start,handler,record,_=ADDR[dst];c=CPU(stock[dst][2]);runtime(c,actual,record)
        end=c.run(start,{RET,handler});return ('match' if end==RET else f'flag({c.r[0]})'),c.steps
    steps=0
    for src,old in versions.items():
        for dst,new in versions.items():
            f,k=select(src,old,new);r,l=boot(dst,new);stale,j=boot(dst,old);steps+=k+l+j
            assert f==tuple(int(a!=b) for a,b in zip(old,new)) and r=='match' and stale==('match' if old==new else 'flag(0)')
            print(src,'->',dst,'flags',f,'target boot',r,'stale boot',stale)
    for dst,new in versions.items():
        for rev in (b'9.01',b'9.02'):
            old=(rev,b'2.00',b'3.16');f,k=select(142,old,new);r,l=boot(dst,new);steps+=k+l
            assert f==tuple(int(a!=b) for a,b in zip(old,new)) and r=='match'
            print(rev.decode(),'->',dst,'flags',f,'target boot',r)
    print('PASS 25 official transitions, 10 custom restore selections;',steps,'instruction steps including conditional skips')
    print('Injected identities; no complete updater, flash or hardware execution.')
if __name__=='__main__':run(sys.argv[1:])
