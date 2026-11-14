"""Which side owns the radio's serial port, and how the app hands it over.

Neither side can share it: two readers corrupt each other's frames. CI-V
releases the port the moment flrig appears, and takes it back when flrig
exits and the saved preference is not flrig.
"""
from __future__ import annotations

import time

from ssb import config
from ssb.radio import flrig
from ssb.radio.ic7300 import civ

# CI-V owns the serial port when it is free; flrig is the fallback when it is not.
CIV = civ.CIV()


def radio_owner():
    """Which side holds the radio's serial port right now."""
    return 'civ' if CIV.available else 'flrig'


def set_radio_owner(owner):
    """Hand the serial port to CI-V, or release it and start flrig."""
    if owner == 'civ':
        if flrig.flrig_process_running() and not flrig.quit_flrig():
            raise RuntimeError('flrig would not quit; close it and try again')
        if not CIV.available and not CIV.start():
            raise RuntimeError('Cannot open the CI-V port: ' + (CIV.error or 'no serial device'))
    else:
        CIV.close()
        flrig.ensure_flrig()
    config.save_settings({'radio_owner': owner})
    return owner


def radio_watch():
    """Keep exactly one owner of the serial port."""
    while True:
        time.sleep(3.0)
        try:
            pref = str(config.setting('radio_owner', 'auto'))
            running = flrig.flrig_process_running()
            if CIV.available and running:
                print('[rig] flrig started; releasing the serial port to it', flush=True)
                CIV.close()
            elif not CIV.available and not running and pref != 'flrig':
                if CIV.start():
                    print('[rig] CI-V reconnected on', CIV.path, '· band scope enabled', flush=True)
        except Exception as e:
            print('[rig] watch failed:', e, flush=True)


def rig_status():
    if CIV.available:
        return {'available': True, 'hz': CIV.vfo, 'source': 'ci-v', 'port': CIV.path}
    st = flrig.FLRIG.status()
    return {'available': bool(st.get('available')), 'hz': st.get('vfo_hz'), 'source': 'flrig'}


def startup():
    """Pick the initial serial-port owner; called once when the server starts."""
    pref = str(config.setting('radio_owner', 'auto'))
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
