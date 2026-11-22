"""Digital-mode endpoints: decode control, transmit, logging, tools."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs

import numpy as np

from ssb import config
from ssb.digital import digital
from ssb.radio import flrig
from ssb.suppression.cf.job import JOB
from ssb.support import tools
from ssb.support.router import ROUTER

DIGITAL = digital.DigitalSession()
DIGITAL_TX = digital.Transmitter(flrig.FLRIG)


def _selected_tone(obj):
    fallback = 1000.0 if obj.get('mode') in ('rtty','rtty_pair','rtty_selective') else 700.0
    return float(obj.get('tone_hz', fallback))



@ROUTER.get('/api/digital/status')
def digital_status(self, u):
    return self._respond_json({'tools': tools.tools(), 'fldigi': digital.FLDIGI.status(),
                               'if_carrier': config.if_carrier(),
                               'ptt': flrig.FLRIG.status(), 'tx': DIGITAL_TX.status(),
                               'session': {'status': DIGITAL.status, 'mode': DIGITAL.mode,
                                           'device': DIGITAL.device, 'error': DIGITAL.error,
                                           'wpm': DIGITAL.wpm},
                               'channels': DIGITAL.channels(),
                               'rtty_pair': (DIGITAL.decoder.diagnostics()
                                   if DIGITAL.mode in ('rtty','rtty_pair','rtty_selective') and DIGITAL.decoder is not None
                                   else None),
                               'rtty_filter_default': {
                                   'level': 1,
                                   'order': list(digital.RTTY_CF_ORDER),
                                   'strengths': digital.RTTY_CF1,
                                   'band_half_width_hz': 180,
                               },
                               'modes': [{'id': m, 'label': digital.MODE_LABELS[m],
                                          'decoder': digital.decoder_for(m)}
                                         for m in digital.DIGITAL_MODES]})


@ROUTER.get('/api/digital/text')
def digital_text(self, u):
    since = int(parse_qs(u.query).get('since', ['0'])[0] or 0)
    return self._respond_json({'entries': DIGITAL.text_since(since), 'seq': DIGITAL.seq})


@ROUTER.post('/api/digital/tune')
def digital_tune(self, u):
    obj = self._read_json()
    fname = str(obj.get('file') or '')
    src = Path(fname) if fname else None
    if src is not None and not src.exists():
        with JOB.lock:
            src = JOB.selected if JOB.selected and JOB.selected.exists() else None
    best = digital.find_cw_note(obj.get('device'), float(obj.get('seconds', 3)),
                                file_path=src if src is not None else None,
                                lo=obj.get('lo'), hi=obj.get('hi'))
    if not best:
        raise ValueError('No keyed CW note found')
    return self._respond_json(best)


@ROUTER.post('/api/digital/wpm')
def digital_wpm(self, u):
    obj = self._read_json()
    DIGITAL.set_wpm(obj.get('wpm'))
    return self._respond_json({'ok': True})


@ROUTER.post('/api/digital/start')
def digital_start(self, u):
    obj = self._read_json()
    if obj.get('stream'):
        DIGITAL.start_stream(str(obj.get('mode', 'cw_deepcw')),
                             _selected_tone(obj), float(obj.get('wpm', 15)),
                             obj.get('lo'), obj.get('hi'))
        return self._respond_json({'started': True, 'stream': True, 'mode': DIGITAL.mode,
                                   'decoder': digital.decoder_for(DIGITAL.mode)})
    fname = str(obj.get('file') or '')
    if fname:
        with JOB.lock:
            src = JOB.selected if JOB.selected and JOB.selected.exists() else None
        if src is None:
            cand = Path(fname)
            src = cand if cand.exists() else None
        if src is None:
            raise ValueError('Load a file before decoding it')
        DIGITAL.start_file(src, str(obj.get('mode', 'cw_deepcw')),
                           _selected_tone(obj), float(obj.get('wpm', 15)),
                           obj.get('lo'), obj.get('hi'))
        return self._respond_json({'started': True, 'mode': DIGITAL.mode, 'file': str(src),
                                   'decoder': digital.decoder_for(DIGITAL.mode)})
    DIGITAL.start(obj.get('device'), str(obj.get('mode', 'cw_deepcw')),
                  _selected_tone(obj), float(obj.get('wpm', 15)),
                  obj.get('lo'), obj.get('hi'))
    return self._respond_json({'started': True, 'mode': DIGITAL.mode,
                               'decoder': digital.decoder_for(DIGITAL.mode)})


@ROUTER.post('/api/digital/stop')
def digital_stop(self, u):
    self._read_json()
    DIGITAL.stop()
    return self._respond_json({'stopped': True})


@ROUTER.post('/api/digital/install')
def digital_install(self, u):
    obj = self._read_json()
    tool = str(obj.get('tool', ''))
    if tool != 'js8call':
        raise ValueError('Unknown tool')
    return self._respond_json(digital.install_js8call())


@ROUTER.post('/api/digital/launch')
def digital_launch(self, u):
    obj = self._read_json()
    return self._respond_json(tools.launch_tool(str(obj.get('tool', ''))))


@ROUTER.post('/api/digital/feed')
def digital_feed(self, u):
    raw = self._read_body()
    DIGITAL.feed(np.frombuffer(raw, dtype='<f4').copy())
    return self._respond_json({'fed': len(raw) // 4})


@ROUTER.post('/api/digital/tx')
def digital_tx(self, u):
    obj = self._read_json()
    DIGITAL_TX.send(str(obj.get('text', '')), str(obj.get('mode', 'cw')),
                    float(obj.get('wpm', 20)), _selected_tone(obj),
                    obj.get('device'), bool(obj.get('ptt', True)))
    return self._respond_json({'sending': True})


@ROUTER.post('/api/digital/tx/stop')
def digital_tx_stop(self, u):
    DIGITAL_TX.stop()
    return self._respond_json({'stopped': True})


@ROUTER.post('/api/digital/ptt')
def digital_ptt(self, u):
    obj = self._read_json()
    ok = flrig.FLRIG.key(bool(obj.get('on')))
    return self._respond_json({'ok': ok, 'ptt': flrig.FLRIG.status()})


@ROUTER.post('/api/digital/log')
def digital_log(self, u):
    obj = self._read_json()
    pkt = digital.log_rumlog(str(obj.get('call', '')), float(obj.get('freq', 0)),
                             str(obj.get('mode', 'CW')), host=str(obj.get('host', '127.0.0.1')),
                             port=int(obj.get('port', 2237)), rst_sent=str(obj.get('rst_sent', '599')),
                             rst_rcvd=str(obj.get('rst_rcvd', '599')),
                             my_call=str(obj.get('my_call', '')), my_grid=str(obj.get('my_grid', '')))
    return self._respond_json({'sent': True, 'packet': pkt})


ROUTER.asset('/digital_ui.js', Path(__file__).resolve().parent / 'digital_ui.js')
