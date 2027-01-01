"""PSK31/63 and experimental QPSK31/63 mode names; the modem is a plugin."""
from __future__ import annotations

PSK_VARIANTS = ('psk31', 'psk63', 'qpsk31', 'qpsk63')
PSK_MODE_LABELS = {
    'psk': 'PSK (BPSK / QPSK · 31 / 63)',
    'psk31': 'BPSK31 (built in)',
    'psk63': 'BPSK63 (built in)',
    'qpsk31': 'QPSK31 (experimental)',
    'qpsk63': 'QPSK63 (experimental)',
}
# Legacy field retained as metadata only. These variants use the RTTY/PSK plugin.
PSK_FLDIGI_NAMES = {'psk31':'BPSK31','psk63':'BPSK63',
                    'qpsk31':'QPSK31','qpsk63':'QPSK63'}
