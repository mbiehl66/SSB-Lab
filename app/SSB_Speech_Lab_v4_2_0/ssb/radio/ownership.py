"""Which side owns the radio's serial port, and how the app hands it over.

Only one process can read a serial port. CI-V keeps the IC-7300 port for band
scope; flrig and Hamlib are the alternatives for rigs without that path. A
Hamlib owner is the name of its radio profile, for example ``kx2``.
"""
from __future__ import annotations

import time
from threading import Lock

from ssb import config
from ssb.radio import flrig, hamlib
from ssb.radio.ic7300 import civ

# CI-V owns the serial port when it is free; flrig is the fallback when it is not.
CIV = civ.CIV()
_SWITCH_LOCK = Lock()


def is_hamlib(owner):
    """Anything but the fixed owners is a Hamlib radio profile name."""
    return owner not in ('auto', 'civ', 'flrig')


def _open_civ(retries=4):
    """Reopen CI-V, allowing the serial port a moment to be released."""
    for _ in range(retries):
        if CIV.start():
            return True
        time.sleep(0.25)
    return False


def radio_owner():
    """Which side holds the radio's serial port right now."""
    pref = str(config.setting('radio_owner', 'auto'))
    if is_hamlib(pref):
        return pref
    if CIV.available:
        return 'civ'
    if hamlib.HAMLIB.running():
        status = hamlib.HAMLIB.status()
        return str(status.get('selected') or 'hamlib')
    return 'flrig'


def set_radio_owner(owner, device=None):
    """Hand the serial port to CI-V, flrig, or a Hamlib profile."""
    if is_hamlib(owner):
        hamlib.HAMLIB.profile(owner)  # raises for unknown radios
        if not hamlib.HAMLIB.installed:  # before releasing the current port
            raise hamlib.HamlibError(hamlib.INSTALL_HINT)
    elif owner == 'auto':
        raise ValueError('Choose CI-V, flrig or a Hamlib radio')
    previous = str(config.setting('radio_owner', 'auto'))
    # Save first and hold the switch lock: radio_watch reads the preference every
    # 3 s and would otherwise close or reopen the port during the transition.
    with _SWITCH_LOCK:
        config.save_settings({'radio_owner': owner})
        try:
            if owner == 'civ':
                if hamlib.HAMLIB.running():
                    hamlib.HAMLIB.stop()
                if flrig.flrig_process_running() and not flrig.quit_flrig():
                    raise RuntimeError('flrig would not quit; close it and try again')
                if not CIV.available and not _open_civ():
                    raise RuntimeError('Cannot open the CI-V port: ' + (CIV.error or 'no serial device'))
            elif is_hamlib(owner):
                CIV.close()
                flrig_was_running = flrig.flrig_process_running()
                if flrig_was_running and not flrig.quit_flrig():
                    raise RuntimeError('flrig would not quit; close it and try again')
                hamlib.HAMLIB.start(owner, device)
            else:
                if hamlib.HAMLIB.running():
                    hamlib.HAMLIB.stop()
                CIV.close()
                flrig.ensure_flrig()
        except Exception:
            # A failed switch must not leave the radio with no transport.
            config.save_settings({'radio_owner': previous})
            CIV.close()
            if previous == 'civ':
                _open_civ()
            elif is_hamlib(previous):
                try:
                    hamlib.HAMLIB.start(previous)
                except Exception:
                    pass
            elif previous == 'flrig':
                flrig.ensure_flrig()
            raise
    return owner


def radio_watch():
    """Keep exactly one owner of the serial port."""
    while True:
        time.sleep(3.0)
        try:
            with _SWITCH_LOCK:
                pref = str(config.setting('radio_owner', 'auto'))
                if is_hamlib(pref):
                    # CI-V must never grab the shared port while a KX profile is selected.
                    if CIV.available:
                        CIV.close()
                    continue
                running = flrig.flrig_process_running()
                if CIV.available and running:
                    print('[rig] flrig started; releasing the serial port to it', flush=True)
                    CIV.close()
                elif not CIV.available and not running and pref != 'flrig':
                    if _open_civ():
                        print('[rig] CI-V reconnected on', CIV.path, '· band scope enabled', flush=True)
        except Exception as e:
            print('[rig] watch failed:', e, flush=True)


def rig_status():
    if CIV.available:
        try:
            power = CIV.get_power()
        except Exception:
            power = CIV.power
        try:
            tuner = CIV.get_tuner()
        except Exception:
            tuner = CIV.tuner
        # Native SWR is sampled only by the TX-specific meter query.
        return {'available': True, 'hz': CIV.vfo, 'source': 'ci-v', 'port': CIV.path,
                'power': power, 'tuner': tuner, 'swr': None}
    if hamlib.HAMLIB.running():
        hz = None
        try:
            hz = hamlib.HAMLIB.vfo()
        except Exception as e:
            hamlib.HAMLIB.last_error = str(e)
        try:
            power = hamlib.HAMLIB.power()
        except Exception:
            power = None
        try:
            tuner = hamlib.HAMLIB.tuner()
        except Exception:
            tuner = None
        try:
            swr = hamlib.HAMLIB.swr()
        except Exception:
            swr = None
        status = hamlib.HAMLIB.status()
        return {'available': True, 'hz': hz,
                'source': str(status.get('selected') or 'hamlib'),
                'error': hamlib.HAMLIB.last_error,
                'power': power, 'tuner': tuner, 'swr': swr}
    pref = str(config.setting('radio_owner', 'auto'))
    if is_hamlib(pref):
        return {'available': False, 'hz': None, 'source': pref,
                'error': hamlib.HAMLIB.last_error or 'Hamlib is not running'}
    st = flrig.FLRIG.status()
    return {'available': bool(st.get('available')), 'hz': st.get('vfo_hz'), 'source': 'flrig',
            'power': flrig.FLRIG.power() if st.get('available') else None,
            'tuner': flrig.FLRIG.tuner() if st.get('available') else None,
            'swr': flrig.FLRIG.swr() if st.get('available') else None}


def startup():
    """Pick the initial serial-port owner; called once when the server starts."""
    pref = str(config.setting('radio_owner', 'auto'))
    if is_hamlib(pref):
        CIV.close()
        try:
            hamlib.HAMLIB.start(pref)
            print('Radio port: Hamlib', pref, flush=True)
        except Exception as e:
            print('[hamlib]', e, flush=True)
        return
    if pref == 'civ':
        if flrig.flrig_process_running():
            flrig.quit_flrig()
        if not CIV.start():
            print('CI-V unavailable (' + ', '.join(CIV.candidates() or ['no serial port']) + ') · using flrig', flush=True)
            flrig.ensure_flrig()
    elif pref == 'flrig':
        print('Radio port: flrig (saved preference)', flush=True)
        flrig.ensure_flrig()
    elif flrig.flrig_process_running():
        flrig.ensure_flrig()
    elif CIV.start():
        print('CI-V connected on', CIV.path, '· band scope enabled', flush=True)
    else:
        print('CI-V unavailable (' + ', '.join(CIV.candidates() or ['no serial port']) + ') · using flrig', flush=True)
        flrig.ensure_flrig()
