"""Digital-mode identifiers and explicit native/external decoder selection."""
from __future__ import annotations
from ssb.support.tools import tools
from .deepcw import available as deepcw_available
from .modem_plugin import available as plugin_available
from .psk import PSK_VARIANTS, PSK_MODE_LABELS
from .rtty import RTTY_MODE_LABELS
from .native_rx import NATIVE_RX_MODES

DIGITAL_MODES = ('cw_deepcw', 'cw_deepcw_multi', 'psk31', 'psk63', 'qpsk31', 'qpsk63', 'rtty', 'rtty_pair', 'rtty_selective', 'rtty_locked', 'fldigi')
MODE_LABELS = {'cw': 'CW transmit', 'fldigi': 'fldigi (external)', 'rtty_pair': 'RTTY pair/frame (experimental)', 'rtty_selective': 'RTTY selective (experimental)', 'rtty_locked': 'RTTY locked preamble (experimental)',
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
FLDIGI_MODES = ('fldigi', 'cw', 'olivia', 'rtty_fldigi')
FLDIGI_MODE_NAMES = {'cw': 'CW', 'olivia': 'Olivia'}


def decoder_for(mode):
    if mode in ('olivia_8_250', 'olivia_16_500', 'olivia_32_1000', 'olivia_64_1000'):
        return 'Built-in Olivia (browser worker, RX only)'
    if mode in NATIVE_RX_MODES and not plugin_available():
        return 'not installed (RTTY/PSK plugin)'
    if mode in ('rtty_pair','rtty_selective','rtty_locked'):
        return 'Built-in RTTY (experimental)'
    if mode in NATIVE_RX_MODES:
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
