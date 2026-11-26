"""RumLogNG/WSJT-X-compatible QSO datagram writer."""
from __future__ import annotations
import json
import socket
import time

def log_rumlog(call, freq_mhz, mode, host='127.0.0.1', port=2237,
               rst_sent='599', rst_rcvd='599', my_call='', my_grid=''):
    """Send a WSJT-X/N1MM-compatible QSO datagram to RumLogNG."""
    now = time.gmtime()
    pkt = {
        'type': 'QSO Logged',
        'call': str(call).strip().upper(),
        'freq': float(freq_mhz),
        'mode': str(mode).upper(),
        'rst_sent': str(rst_sent),
        'rst_rcvd': str(rst_rcvd),
        'date': time.strftime('%Y%m%d', now),
        'time': time.strftime('%H%M%S', now),
        'my_call': str(my_call),
        'my_gridsquare': str(my_grid),
    }
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.sendto(json.dumps(pkt).encode(), (host, int(port)))
    finally:
        s.close()
    return pkt
