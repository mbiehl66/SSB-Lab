"""Read-only stock flash backup validator. No hardware access or writes."""
import argparse, hashlib, json, struct, zipfile
from pathlib import Path

def sha(b): return hashlib.sha256(b).hexdigest()

def decode(data, size):
    ring=bytearray(4096); cursor=4078; out=bytearray(); p=0
    while len(out)<size:
        flags=data[p]; p+=1
        for k in range(8):
            if len(out)==size: break
            if flags & (1<<k): vals=[data[p]]; p+=1
            else:
                a,b=data[p:p+2]; p+=2; source=a|((b&240)<<4)
                vals=(ring[(source+i)&4095] for i in range((b&15)+3))
            for v in vals:
                if len(out)==size: break
                out.append(v); ring[cursor]=v; cursor=(cursor+1)&4095
    if p!=len(data): raise ValueError('Compressed length mismatch')
    return bytes(out)

def reference(path):
    with zipfile.ZipFile(path) as z:
        names=[n for n in z.namelist() if n.lower().endswith('.dat')]
        if len(names)!=1: raise ValueError('Expected one .dat in ZIP')
        b=z.read(names[0])
    if b[:4]!=b'3wfU' or b[-2:]!=b'7e': raise ValueError('Invalid firmware framing')
    s=struct.unpack_from('<7I',b,16); p=44; chunks=[]
    for n,m in zip((s[0],s[1],s[3],s[5]),(None,s[2],s[4],s[6])):
        c=b[p:p+n]; p+=n
        if len(c)!=n or hashlib.md5(c).digest()!=b[p:p+16]: raise ValueError('Component MD5 mismatch')
        p+=16; chunks.append(c if m is None else decode(c,m))
    if p!=len(b)-2: raise ValueError('Unexpected trailing data')
    return b,chunks

def pair(a,b,n,label):
    if len(a)!=n or len(b)!=n: raise ValueError(f'{label}: incorrect capacity')
    if a!=b: raise ValueError(f'{label}: independent reads differ')
    if len(set(a))==1: raise ValueError(f'{label}: uniform dump')
    return sha(a)

def audit(main_a,main_b,dsp_a,dsp_b,ref):
    hashes={'IC391':pair(main_a,main_b,8*1024**2,'IC391'),'IC902':pair(dsp_a,dsp_b,4*1024**2,'IC902')}
    b,(main,program,data,fpga)=ref
    body=main[0x10000:]; marker=b[0x4f2c:0x4f3c]
    regions={'bootloader':main_a[:0x10000]==main[:0x10000],
             'main_slot_0x010000':main_a[0x10000:0x10000+len(body)]==body,
             'main_slot_0x400000':main_a[0x400000:0x400000+len(body)]==body,
             'DSP_Program':dsp_a[:len(program)]==program,
             'DSP_Data':dsp_a[0x50000:0x50000+len(data)]==data,
             'FPGA':dsp_a[0x100000:0x100000+len(fpga)]==fpga}
    # Marker is reported, not interpreted: active-slot encoding is not validated here.
    regions_ok=regions['bootloader'] and (regions['main_slot_0x010000'] or regions['main_slot_0x400000']) and all(regions[k] for k in ('DSP_Program','DSP_Data','FPGA'))
    return {'reference_sha256':sha(b),'header':b[:16].decode('ascii'),'dump_sha256':hashes,'stock_region_matches':regions,'actual_marker_hex':main_a[0x7f0000:0x7f0010].hex(),'package_marker_hex':marker.hex(),'stock_regions_match':regions_ok,'physical_recovery_validated':False}

def self_test(path):
    ref=reference(path); b,(main,program,data,fpga)=ref
    # Synthetic fixtures ONLY: no claim about actual radio flash contents.
    a=bytearray(b'\xff'*(8*1024**2)); d=bytearray(b'\xff'*(4*1024**2))
    a[:len(main)]=main; a[0x7f0000:0x7f0010]=b[0x4f2c:0x4f3c]
    for off,part in ((0,program),(0x50000,data),(0x100000,fpga)): d[off:off+len(part)]=part
    # Explicitly model unknown radio-specific bytes.
    d[0x28000:0x28004]=b'TEST'; d[-4:]=b'KEEP'
    a=bytes(a);d=bytes(d)
    assert audit(a,a,d,d,ref)['stock_regions_match']; print('PASS synthetic matching stock regions and duplicate reads')
    a2=bytearray(b'\xff'*len(a)); a2[:0x10000]=main[:0x10000]; a2[0x400000:0x400000+len(main)-0x10000]=main[0x10000:]
    assert audit(bytes(a2),bytes(a2),d,d,ref)['stock_regions_match']; print('PASS synthetic alternate main slot')
    for label,args in [('wrong capacity',(a[:-1],a[:-1],d,d)),('different read',(a,a,d,d[:-1]+bytes([d[-1]^1]))),('uniform dump',(a,a,bytes(len(d)),bytes(len(d))))]:
        try: audit(*args,ref)
        except ValueError: print('PASS rejected',label)
        else: raise RuntimeError('False acceptance: '+label)
    for label,off in [('DSP program',100),('DSP data',0x50000+100),('FPGA',0x100000+100)]:
        x=bytearray(d);x[off]^=1; x=bytes(x)
        assert not audit(a,a,x,x,ref)['stock_regions_match']; print('PASS detected repeatable corruption in',label)
    x=bytearray(d); x[0x28000]^=1; x=bytes(x)
    r=audit(a,a,x,x,ref); assert r['stock_regions_match'] and r['dump_sha256']['IC902']!=sha(d)
    print('PASS unknown-region change reflected in full hash, not a known-region mismatch')
    print('9 synthetic checks passed; no actual hardware backup or restore tested')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('reference',type=Path);p.add_argument('--self-test',action='store_true');p.add_argument('dumps',type=Path,nargs='*'); args=p.parse_args()
    if args.self_test: self_test(args.reference);return
    if len(args.dumps)!=4: p.error('Provide IC391 read1 read2, then IC902 read1 read2')
    if len(set(x.resolve() for x in args.dumps))!=4: p.error('Provide four distinct read files')
    r=audit(*(x.read_bytes() for x in args.dumps),reference(args.reference)); print(json.dumps(r,indent=2))
    if not r['stock_regions_match']: raise SystemExit(2)
if __name__=='__main__':main()
