"""Digital-mode identifiers, availability, and decoder selection."""
from __future__ import annotations
from ssb.support.tools import tools
from .deepcw import available as deepcw_available
from .psk import PSK_MODE_LABELS, PSK_FLDIGI_NAMES
from .rtty import RTTY_MODE_LABELS, RTTY_FLDIGI_NAMES

DIGITAL_MODES = ('cw', 'cw_deepcw', 'cw_deepcw_multi', 'rtty', 'psk31', 'psk63', 'olivia', 'js8call')
MODE_LABELS = {'cw': 'CW (fldigi)',
               'cw_deepcw': 'CW (DeepCW single - built in)',
               'cw_deepcw_multi': 'CW (DeepCW multi - built in)',
               **RTTY_MODE_LABELS, **PSK_MODE_LABELS,
               'olivia': 'Olivia', 'js8call': 'JS8Call'}
DEEPCW_MODES = ('cw_deepcw', 'cw_deepcw_multi')
# Modes decoded by fldigi itself; the app only reads its RX buffer.
FLDIGI_MODES = ('cw', 'rtty', 'psk31', 'psk63', 'olivia')
FLDIGI_MODE_NAMES = {'cw': 'CW', **RTTY_FLDIGI_NAMES, **PSK_FLDIGI_NAMES, 'olivia': 'Olivia'}

def decoder_for(mode):
    t = tools()
    if mode in FLDIGI_MODES:
        return 'fldigi' if t['fldigi'] else 'not installed (fldigi)'
    if mode in DEEPCW_MODES:
        if not deepcw_available():
            return 'not available (DeepCW)'
        return 'DeepCW multi' if mode == 'cw_deepcw_multi' else 'DeepCW single'
    if mode == 'js8call':
        return 'JS8Call' if t['js8call'] else 'not installed (JS8Call)'
    return 'unknown'
