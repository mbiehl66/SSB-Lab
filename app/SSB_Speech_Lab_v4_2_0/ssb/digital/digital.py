"""Backwards-compatible digital-mode public API.

Implementation modules own each independent responsibility. Importing this
facade retains the original API used by the routes and external clients.
"""
from __future__ import annotations
from ssb.radio.service import ptt_controller
FLRIG = ptt_controller()  # Backwards-compatible alias; radio package owns it
from ssb.support.tools import ensure_tool, find_tool, tools
from .deepcw import DeepCwDecoder, available as deepcw_available
from .cw_encoder import MORSE, REVERSE, _ramp, cw_encode
from .cw_scan import _scan_cw_note, find_cw_note, preferred_input
from .external_tools import JS8CALL_DMG, install_js8call
from .modes import (DIGITAL_MODES, MODE_LABELS, DEEPCW_MODES,
                    FLDIGI_MODES, FLDIGI_MODE_NAMES, decoder_for)
from .fldigi import FldigiAdapter, FLDIGI
from .session import DigitalSession
from .transmit import Transmitter
from .psk import PSK_VARIANTS, psk_receiver as _psk_receiver
from .tx_output import preferred_tx_output
from .qso_log import log_rumlog
