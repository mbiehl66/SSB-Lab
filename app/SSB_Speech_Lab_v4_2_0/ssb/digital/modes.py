"""Digital-mode identifiers and explicit native/external decoder selection."""
from __future__ import annotations
from ssb.support.tools import tools
from .deepcw import available as deepcw_available
from .psk import PSK_VARIANTS, PSK_MODE_LABELS
from .rtty import RTTY_MODE_LABELS
from .native_rx import NATIVE_RX_MODES

DIGITAL_MODES = ('cw', 'cw_deepcw', 'cw_deepcw_multi',
                 'rtty', 'psk', 'olivia', 'olivia_8_250', 'olivia_16_500', 'olivia_32_1000', 'olivia_64_1000', 'js8call')
MODE_LABELS = {'cw': 'CW (fldigi)',
               'cw_deepcw': 'CW (DeepCW single - built in)',
               'cw_deepcw_multi': 'CW (DeepCW multi - built in)',
               **RTTY_MODE_LABELS, **PSK_MODE_LABELS,
               'olivia': 'Olivia (fldigi)',
               'olivia_8_250': 'Olivia 8/250 (built-in experimental)',
               'olivia_16_500': 'Olivia 16/500 (built-in experimental)',
               'olivia_32_1000': 'Olivia 32/1000 (built-in experimental)',
               'olivia_64_1000': 'Olivia 64/1000 (built-in experimental)',
               'js8call': 'JS8Call'}
DEEPCW_MODES = ('cw_deepcw', 'cw_deepcw_multi')
FLDIGI_MODES = ('cw', 'olivia')
FLDIGI_MODE_NAMES = {'cw': 'CW', 'olivia': 'Olivia'}


def decoder_for(mode):
    if mode in ('olivia_8_250', 'olivia_16_500', 'olivia_32_1000', 'olivia_64_1000'):
        return 'Built-in Olivia (browser worker, RX only)'
    if mode in NATIVE_RX_MODES or mode == 'psk':
        return 'Built-in (PSK AFC off; QPSK/RTTY experimental)'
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
