"""Read-only IC-7300 recovery audit. No hardware access or firmware output."""
import argparse, hashlib, json, struct, zipfile
from pathlib import Path

MARKER = b'SX3765 V1.00-003'
SLOTS = (0x10000, 0x400000)
MAIN_SIZE, DSP_SIZE = 8 << 20, 4 << 20

def sha(data):
    return hashlib.sha256(data).hexdigest()

def decode(data, size):
    if not 0 < size <= 16 << 20:
        raise ValueError('Invalid decoded length')
    ring = bytearray(4096)
    cursor, p = 4078, 0
    out = bytearray()
    while len(out) < size:
        flags = data[p]; p += 1
        for k in range(8):
            if len(out) == size:
                break
            if flags & (1 << k):
                values = (data[p],); p += 1
            else:
                a, b = data[p:p+2]; p += 2
                source = a | ((b & 240) << 4)
                values = (ring[(source+i)&4095] for i in range((b&15)+3))
            for v in values:
                if len(out) == size:
                    break
                out.append(v); ring[cursor] = v; cursor = (cursor+1)&4095
    if p != len(data):
        raise ValueError('Compressed length mismatch')
    return bytes(out)

def reference(path):
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith('.dat')]
        if len(names) != 1:
            raise ValueError('Expected one .dat in ZIP')
        b = z.read(names[0])
    if b[:4] != b'3wfU' or b[-2:] != b'7e':
        raise ValueError('Invalid firmware framing')
    s = struct.unpack_from('<7I', b, 16)
    p, chunks = 44, []
    for n,m in zip((s[0],s[1],s[3],s[5]),(None,s[2],s[4],s[6])):
        c = b[p:p+n]; p += n
        if len(c)!=n or hashlib.md5(c).digest()!=b[p:p+16]:
            raise ValueError('Component MD5 mismatch')
        p += 16
        chunks.append(c if m is None else decode(c,m))
    if p != len(b)-2:
        raise ValueError('Unexpected trailing data')
    boot = chunks[0][:0x10000]
    # Assert actual original bootloader words before using this slot rule.
    expected = {0x4378:0xe59f01e0,0x437c:0xe3a02010,0x4380:0xe28f1f77,
                0x4384:0xebffffea,0x4388:0xe3500000,0x438c:0x0a000001,
                0x4390:0xe3a00001,0x4398:0xe3a00000,0x439c:0xe3500000,
                0x43a0:0x0a000001,0x43a4:0xe59f11cc,0x43ac:0xe59f11c8,
                0x4560:0x187f0000,0x4578:0x18010000,0x457c:0x18400000}
    if any(struct.unpack_from('<I',boot,a)[0] != v for a,v in expected.items()) or boot[0x4564:0x4574] != MARKER:
        raise ValueError('Unknown bootloader slot-selection rule')
    return b,chunks

def pair(a,b,n,label):
    if len(a)!=n or len(b)!=n:
        raise ValueError(label+': incorrect capacity')
    if a!=b:
        raise ValueError(label+': duplicate reads differ')
    if a.count(a[:1])==n:
        raise ValueError(label+': uniform dump')
    return sha(a)

def audit(main_a,main_b,dsp_a,dsp_b,ref):
    hashes={'IC391':pair(main_a,main_b,MAIN_SIZE,'IC391'),
            'IC902':pair(dsp_a,dsp_b,DSP_SIZE,'IC902')}
    b,(main,program,data,fpga)=ref
    boot_ok=main_a[:0x10000]==main[:0x10000]
    body=main[0x10000:]
    slots={f'0x{off:06x}':main_a[off:off+len(body)]==body for off in SLOTS}
    marker=main_a[0x7f0000:0x7f0010]
    selected=f'0x{SLOTS[int(marker==MARKER)]:06x}' if boot_ok else None
    dsp={'program':dsp_a[:len(program)]==program,
         'data':dsp_a[0x50000:0x50000+len(data)]==data,
         'fpga':dsp_a[0x100000:0x100000+len(fpga)]==fpga}
    return {'reference_sha256':sha(b),'dump_sha256':hashes,
            'bootloader_matches':boot_ok,'marker_hex':marker.hex(),
            'marker_exact_match':marker==MARKER,'selected_slot':selected,
            'slot_matches':slots,'dsp_matches':dsp,
            'selected_stock_regions_match':bool(boot_ok and slots[selected] and all(dsp.values())),
            'physical_recovery_validated':False}

def self_test(paths):
    refs=[reference(p) for p in paths]
    assert len({sha(r[1][0][:0x10000]) for r in refs})==1
    print(f'PASS {4*len(refs)} reference MD5s; identical bootloaders; 15 slot-rule words verified per reference')
    ref=refs[-1]; _,(main,program,data,fpga)=ref
    d=bytearray(b'\xff'*DSP_SIZE)
    for off,part in ((0,program),(0x50000,data),(0x100000,fpga)):
        d[off:off+len(part)]=part
    d[0x28000:0x28004]=b'TEST'; d=bytes(d)
    def fixture(active, marker, inactive=None):
        a=bytearray(b'\xff'*MAIN_SIZE);a[:0x10000]=main[:0x10000]
        a[active:active+len(main)-0x10000]=main[0x10000:]
        if inactive is not None:
            other=refs[0][1][0][0x10000:];a[inactive:inactive+len(other)]=other
        a[0x7f0000:0x7f0010]=marker
        return bytes(a)
    def test(label,a,dump,ok,slot):
        r=audit(a,a,dump,dump,ref)
        assert r['selected_stock_regions_match']==ok and r['selected_slot']==slot, (label,r)
        print('PASS',label)
        return r
    a=fixture(SLOTS[0],b'\xff'*16,SLOTS[1]); z=fixture(SLOTS[1],MARKER,SLOTS[0])
    test('slot A selected and matches',a,d,True,'0x010000')
    test('slot B selected and matches',z,d,True,'0x400000')
    test('only inactive B matches',fixture(SLOTS[1],b'\xff'*16),d,False,'0x010000')
    test('only inactive A matches',fixture(SLOTS[0],MARKER),d,False,'0x400000')
    test('one-byte marker difference selects A',fixture(SLOTS[1],MARKER[:-1]+b'X'),d,False,'0x010000')
    x=bytearray(a);x[0x10000+128]^=1
    test('repeatable active-slot corruption',bytes(x),d,False,'0x010000')
    x=bytearray(z);x[12]^=1
    test('unknown bootloader blocks slot inference',bytes(x),d,False,None)
    for name,off in [('program',100),('data',0x50000+100),('fpga',0x100000+100)]:
        x=bytearray(d);x[off]^=1;test('repeatable DSP '+name+' corruption',a,bytes(x),False,'0x010000')
    x=bytearray(d);x[0x28000]^=1
    assert test('unknown-region change alters hash only',a,bytes(x),True,'0x010000')['dump_sha256']['IC902']!=sha(d)
    for name,args in [('wrong size',(a[:-1],a[:-1],d,d)),('different reads',(a,a,d,d[:-1]+bytes([d[-1]^1]))),('uniform dump',(a,a,bytes(DSP_SIZE),bytes(DSP_SIZE)))]:
        try: audit(*args,ref)
        except ValueError: print('PASS rejected',name)
        else: raise AssertionError(name)
    print('14 synthetic checks passed; no physical read, write or restore performed')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('paths',type=Path,nargs='+');p.add_argument('--self-test',action='store_true');a=p.parse_args()
    if a.self_test:
        self_test(a.paths);return
    if len(a.paths)!=5 or len({x.resolve() for x in a.paths[1:]})!=4:
        p.error('Provide reference ZIP, IC391 read1 read2, IC902 read1 read2 (distinct files)')
    r=audit(*(x.read_bytes() for x in a.paths[1:]),reference(a.paths[0]))
    print(json.dumps(r,indent=2))
    if not r['selected_stock_regions_match']:
        raise SystemExit(2)
if __name__=='__main__':main()
