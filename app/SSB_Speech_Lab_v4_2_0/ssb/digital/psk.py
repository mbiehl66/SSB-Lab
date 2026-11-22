"""PSK31 and PSK63 external decoder profiles.

Both modes are currently decoded by fldigi, not by an in-app PSK demodulator.
This module owns their names and can later host a native decoder implementation.
"""
PSK_MODE_LABELS = {'psk31': 'PSK31', 'psk63': 'PSK63'}
PSK_FLDIGI_NAMES = dict(PSK_MODE_LABELS)
