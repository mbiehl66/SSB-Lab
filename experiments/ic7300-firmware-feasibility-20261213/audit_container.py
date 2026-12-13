"""Read-only IC-7300 update-container integrity audit; no flashing or repacking."""
import hashlib
import struct
import sys
from pathlib import Path

NAMES = ('main', 'dsp_program', 'dsp_data', 'fpga')

def audit(data):
    if len(data) < 44:
        raise ValueError('short header')
    s = struct.unpack_from('<7I', data, 16)
    cursor = 44
    records = []
    for name, n, decoded in zip(NAMES, (s[0], s[1], s[3], s[5]), (None, s[2], s[4], s[6])):
        end = cursor + n
        if n == 0 or end + 16 > len(data):
            raise ValueError(f'{name}: invalid extent')
        payload = data[cursor:end]
        if hashlib.md5(payload).digest() != data[end:end+16]:
            raise ValueError(f'{name}: MD5 mismatch')
        records.append((name, cursor, n, decoded, hashlib.sha256(payload).hexdigest()))
        cursor = end + 16
    if cursor != len(data):
        raise ValueError('unaccounted trailing data')
    return records

def selftest():
    sizes = (2436080, 97862, 163592, 721836, 720648, 698201, 859412)
    payloads = [bytes([i+1])*n for i,n in enumerate((sizes[0],sizes[1],sizes[3],sizes[5]))]
    data = b'SYNTHETIC ONLY!!' + struct.pack('<7I', *sizes) + b''.join(p + hashlib.md5(p).digest() for p in payloads)
    records = audit(data)
    assert [r[1] for r in records] == [0x2c, 0x252c2c, 0x26aa82, 0x31ae3e]
    assert len(data) == 3954087
    print('PASS synthetic layout: total', len(data), 'offsets', [hex(r[1]) for r in records])
    for name,offset,*_ in records:
        bad=bytearray(data); bad[offset]^=1
        try: audit(bad)
        except ValueError as e: assert str(e)==f'{name}: MD5 mismatch'; print('PASS corruption rejected:',name)
        else: raise AssertionError(name)
    for bad in (data[:-1],data+b'X',data[:20],data[:16]+b'\xff'*4+data[20:]):
        try: audit(bad)
        except ValueError: pass
        else: raise AssertionError('invalid length accepted')
    print('PASS four invalid lengths rejected; 9 assertions groups total (synthetic only)')

if __name__=='__main__':
    if len(sys.argv)==1: selftest()
    else:
        for record in audit(Path(sys.argv[1]).read_bytes()): print(*record)
