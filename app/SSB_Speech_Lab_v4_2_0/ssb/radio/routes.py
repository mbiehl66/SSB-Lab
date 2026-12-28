"""Rig endpoints: frequency, mode, meter, scope and port ownership."""
from __future__ import annotations

from pathlib import Path

from ssb import config
from ssb.radio import flrig, hamlib, ownership
from ssb.radio.ownership import CIV, rig_status
from ssb.support.router import ROUTER


@ROUTER.get('/api/rig')
def rig(self, u):
    return self._respond_json(rig_status())


@ROUTER.post('/api/rig/power')
def rig_power(self, u):
    obj = self._read_json()
    try:
        percent = float(obj.get('percent'))
    except (TypeError, ValueError):
        raise ValueError('Power must be a percentage')
    percent = max(0.0, min(100.0, percent))
    if CIV.available:
        result = CIV.set_power(percent)
    elif hamlib.HAMLIB.running():
        try:
            result = hamlib.HAMLIB.set_power(percent)
        except Exception as e:
            raise RuntimeError('Hamlib did not accept power: ' + str(e))
    else:
        result = flrig.FLRIG.set_power(percent)
    if result is None:
        raise RuntimeError('The radio did not report RF power')
    return self._respond_json({'power': result})


@ROUTER.post('/api/rig/tuner')
def rig_tuner(self, u):
    obj = self._read_json()
    on = bool(obj.get('on'))
    start = bool(obj.get('start', on))
    if CIV.available:
        result = CIV.set_tuner(on, start=start)
    elif hamlib.HAMLIB.running():
        try:
            result = hamlib.HAMLIB.set_tuner(on)
        except Exception as e:
            raise RuntimeError('Hamlib did not accept the tuner command: ' + str(e))
    else:
        result = flrig.FLRIG.set_tuner(on, start=start)
    if result is None:
        raise RuntimeError('The radio did not report tuner state')
    return self._respond_json({'tuner': result, 'on': result != 0})


@ROUTER.get('/api/radio/owner')
def radio_owner_get(self, u):
    return self._respond_json({'owner': ownership.radio_owner(),
                               'preferred': str(config.setting('radio_owner', 'auto')),
                               'hamlib_installed': hamlib.HAMLIB.installed,
                               'hamlib_folder': str(hamlib.USER_PROFILE_DIR),
                               # The IC-7300 uses direct CI-V, which also provides its band scope.
                               'hamlib_radios': [
                                   {'profile': p['profile'], 'name': str(p.get('name') or p['profile'].upper())}
                                   for p in hamlib.HAMLIB.profiles() if p['profile'] != 'ic7300']})


@ROUTER.post('/api/radio/owner')
def radio_owner_post(self, u):
    obj = self._read_json()
    owner = str(obj.get('owner', '')).lower()
    ownership.set_radio_owner(owner, obj.get('device'))
    return self._respond_json({'owner': ownership.radio_owner(), 'rig': rig_status()})


@ROUTER.get('/api/scope')
def scope(self, u):
    s = CIV.scope
    return self._respond_json({'available': bool(s['ok']), 'reason': s['reason'],
                               'vfo': s['vfo'], 'lo': s['lo'], 'hi': s['hi'],
                               'span_hz': s['span_hz'], 'points': s['points'],
                               'updated': s['updated'],
                               'source': 'ci-v' if CIV.available else ownership.radio_owner()})


@ROUTER.post('/api/scope/window')
def scope_window(self, u):
    """Lock the radio scope to an exact window, or return it to centre mode."""
    obj = self._read_json()
    if not CIV.available:
        raise RuntimeError('CI-V scope unavailable')
    if obj.get('auto'):
        return self._respond_json({'applied': bool(CIV.clear_scope_window()),
                                   'lo': None, 'hi': None, 'edge': None})
    lo = float(obj.get('lo', 0))
    hi = float(obj.get('hi', 0))
    if not (100_000 <= lo < hi <= 150_000_000):
        raise ValueError('Invalid scope window')
    edge = int(obj.get('edge', 1) or 1)
    applied = bool(CIV.set_scope_window(lo, hi, edge))
    return self._respond_json({'applied': applied, 'lo': lo, 'hi': hi,
                               'edge': edge, 'error': '' if applied else CIV.error})


@ROUTER.get('/api/rig/mode')
def rig_mode_get(self, u):
    if CIV.available:
        return self._respond_json(CIV.get_mode() or {'mode': None})
    if hamlib.HAMLIB.running():
        try:
            return self._respond_json(hamlib.HAMLIB.mode())
        except Exception as e:
            return self._respond_json({'mode': None, 'error': str(e)})
    try:
        return self._respond_json({'mode': str(flrig.FLRIG._client().rig.get_mode())})
    except Exception:
        return self._respond_json({'mode': None})


@ROUTER.post('/api/rig/mode')
def rig_mode_post(self, u):
    obj = self._read_json()
    mode = str(obj.get('mode', '')).lower()
    filt = int(obj.get('filter', 1) or 1)
    if CIV.available:
        if not CIV.set_mode(mode, filt):
            raise RuntimeError('CI-V did not accept the mode: ' + CIV.error)
    elif hamlib.HAMLIB.running():
        try:
            hamlib.HAMLIB.set_mode(mode)
        except Exception as e:
            raise RuntimeError('Hamlib did not accept the mode: ' + str(e))
    else:
        try:
            flrig.FLRIG._client().rig.set_mode(mode)
        except Exception as e:
            raise RuntimeError('flrig did not accept the mode: ' + str(e))
    return self._respond_json({'mode': mode, 'filter': filt})


@ROUTER.get('/api/rig/rx-controls')
def rig_rx_controls(self, u):
    if not CIV.available:
        return self._respond_json({'rf_gain': None, 'preamp': None, 'att': None})
    return self._respond_json(CIV.get_rx_controls())


@ROUTER.post('/api/rig/rx-controls')
def rig_rx_controls_set(self, u):
    obj = self._read_json()
    if not CIV.available:
        raise RuntimeError('Receiver controls require the native IC-7300 CI-V connection')
    name = obj.get('name')
    value = obj.get('value')
    accepted = (CIV.set_rx_gain_mode(value) if name == 'gain_mode'
                else CIV.set_rx_control(name, value))
    if not accepted:
        raise RuntimeError('The radio did not acknowledge the receiver setting')
    # Re-read controls, because enabling ATT may change the preamp or vice versa.
    state = CIV.get_rx_controls()
    if name == 'gain_mode':
        expected = {'off': (0, False), 'pre1': (1, False),
                    'pre2': (2, False), 'att': (0, True)}[value]
        confirmed = (state.get('preamp'), state.get('att')) == expected
    else:
        confirmed = state.get(name) == value
    if not confirmed:
        state['error'] = 'The radio did not confirm the requested setting'
    return self._respond_json(state)


@ROUTER.get('/api/rig/tx-controls')
def rig_tx_controls(self, u):
    names = ('mic_gain', 'comp_level', 'comp_on')
    return self._respond_json({name: CIV.get_tx_control(name) if CIV.available else None
                               for name in names})


@ROUTER.post('/api/rig/tx-controls')
def rig_tx_controls_set(self, u):
    obj = self._read_json()
    if not CIV.available:
        raise RuntimeError('TX controls require native IC-7300 CI-V')
    name, value = obj.get('name'), obj.get('value')
    if not CIV.set_tx_control(name, value):
        raise RuntimeError('Radio did not acknowledge TX setting')
    confirmed = CIV.get_tx_control(name)
    if confirmed != value:
        raise RuntimeError('Radio did not confirm TX setting')
    return self._respond_json({name: confirmed})


@ROUTER.get('/api/rig/swr')
def rig_swr(self, u):
    """Compatibility endpoint; no SWR query unless the radio confirms TX."""
    if not CIV.available or CIV.get_tx_status() is not True:
        return self._respond_json({'swr': None})
    return self._respond_json({'swr': CIV.get_swr()})


@ROUTER.get('/api/rig/meter')
def rig_meter(self, u):
    if CIV.available:
        return self._respond_json(CIV.get_display_meters())
    if hamlib.HAMLIB.running():
        try:
            raw = float(hamlib.HAMLIB.meter('STRENGTH'))
        except Exception:
            return self._respond_json({'raw': None})
        # Hamlib STRENGTH is dB relative to S9; 6 dB per S unit is the usual dial.
        return self._respond_json({'raw': raw, 's': round(max(0, min(9, 9 + raw / 6.0)), 2),
                                   'over_s9': raw if raw > 0 else 0,
                                   'source': 'hamlib'})
    try:
        return self._respond_json({'sunits': str(flrig.FLRIG._client().rig.get_Sunits())})
    except Exception:
        return self._respond_json({'raw': None})


@ROUTER.post('/api/rig/set')
def rig_set(self, u):
    obj = self._read_json()
    hz = float(obj.get('hz', 0))
    if not (100_000 <= hz <= 150_000_000):
        raise ValueError('Frequency out of range')
    if CIV.available:
        if not CIV.set_vfo(hz):
            raise RuntimeError('CI-V did not accept the frequency: ' + CIV.error)
    elif hamlib.HAMLIB.running():
        try:
            hamlib.HAMLIB.set_vfo(hz)
        except Exception as e:
            raise RuntimeError('Hamlib did not accept the frequency: ' + str(e))
    elif not flrig.FLRIG.set_vfo(hz):
        raise RuntimeError('flrig did not accept the frequency: ' + flrig.FLRIG.last_error)
    return self._respond_json({'hz': hz})


@ROUTER.post('/api/rig/ensure')
def rig_ensure(self, u):
    self._read_json()
    if CIV.available:
        return self._respond_json({'available': True, 'starting': False, 'error': '', 'source': 'ci-v'})
    pref = str(config.setting('radio_owner', 'auto'))
    if ownership.is_hamlib(pref):
        try:
            hamlib.HAMLIB.start(pref)
        except Exception as e:
            return self._respond_json({'available': False, 'starting': False,
                                       'error': str(e), 'source': pref})
        return self._respond_json({'available': True, 'starting': False, 'error': '',
                                   'source': pref})
    if pref != 'flrig' and not flrig.flrig_process_running() and CIV.start():
        return self._respond_json({'available': True, 'starting': False, 'error': '', 'source': 'ci-v'})
    flrig.ensure_flrig()
    st = flrig.FLRIG.status()
    return self._respond_json({'available': bool(st.get('available')),
                               'starting': flrig.FLRIG_START['active'],
                               'error': flrig.FLRIG_START['error'], 'source': 'flrig'})


@ROUTER.get('/api/radio/hamlib')
def hamlib_status(self, u):
    return self._respond_json({'hamlib': hamlib.HAMLIB.status()})


@ROUTER.post('/api/radio/hamlib/select')
def hamlib_select(self, u):
    obj = self._read_json()
    name = str(obj.get('profile', ''))
    return self._respond_json({'selected': hamlib.HAMLIB.select(name)})


@ROUTER.post('/api/radio/hamlib/start')
def hamlib_start(self, u):
    obj = self._read_json()
    name = str(obj.get('profile', '') or '') or None
    device = str(obj.get('device', '') or '') or None
    hamlib.HAMLIB.start(name, device)
    return self._respond_json({'hamlib': hamlib.HAMLIB.status()})


@ROUTER.post('/api/radio/hamlib/stop')
def hamlib_stop(self, u):
    self._read_json()
    return self._respond_json({'hamlib': hamlib.HAMLIB.stop()})


@ROUTER.get('/api/if/carrier')
def if_carrier_get(self, u):
    return self._respond_json({'hz': config.if_carrier(), 'manual': config.if_carrier_manual()})


@ROUTER.post('/api/if/carrier')
def if_carrier_post(self, u):
    obj = self._read_json()
    hz = config.set_if_carrier(float(obj.get('hz', 12000)), manual=obj.get('manual', True))
    return self._respond_json({'hz': hz, 'manual': config.if_carrier_manual()})


ROUTER.asset('/if_demod_worklet.js', Path(__file__).resolve().parent / 'ic7300' / 'if_demod_worklet.js')
