"""flrig / hamlib client: VFO, mode, PTT and process lifetime.

CI-V wins when this process owns the serial port; flrig is the fallback and
the only path for rigs without a CI-V transport here.
"""
from __future__ import annotations

import subprocess
import time
import xmlrpc.client
from threading import Lock, Thread

from ssb.radio.ic7300 import civ
from ssb.support import tools


def _ci_v():
    """The CI-V transport when this process owns the serial port, else None."""
    return civ.instance() if civ.STARTED.is_set() else None


def _hamlib():
    """The Hamlib backend when its rigctld daemon is running, else None."""
    try:
        from ssb.radio import hamlib
        return hamlib.HAMLIB if hamlib.HAMLIB.running() else None
    except Exception:
        return None


class PTT:
    """flrig / hamlib PTT over XML-RPC."""

    def __init__(self, host='127.0.0.1', port=12345, timeout=0.6):
        self.url = f'http://{host}:{int(port)}/RPC2'
        self.timeout = timeout
        self._proxy = None
        self.last_error = ''
        self._status_cache = None
        self._status_at = 0.0

    def _client(self):
        if self._proxy is None:
            self._proxy = xmlrpc.client.ServerProxy(self.url, allow_none=True)
        return self._proxy

    def status(self):
        ci = _ci_v()
        if ci is not None:
            return {'available': True, 'host': 'ci-v', 'info': 'Icom CI-V', 'vfo_hz': ci.vfo}
        hm = _hamlib()
        if hm is not None:
            result = {'available': True, 'host': 'hamlib', 'info': 'Hamlib'}
            try:
                result['info'] = 'Hamlib ' + str(hm.status().get('selected') or '')
                result['vfo_hz'] = hm.vfo()
            except Exception:
                pass
            self._status_cache = result
            self._status_at = time.monotonic()
            return result
        now = time.monotonic()
        if (self._status_cache is not None and now - self._status_at < 2.0
                and self._status_cache.get('host') != 'hamlib'):
            return self._status_cache
        try:
            info = self._client().rig.get_info()
            result = {'available': True, 'host': self.url, 'info': str(info)}
            try:
                result['vfo_hz'] = float(self._client().rig.get_vfo())
            except Exception:
                pass
        except Exception as e:
            self._proxy = None
            self.last_error = str(e)
            result = {'available': False, 'host': self.url, 'error': str(e)}
        self._status_cache = result
        self._status_at = now
        return result

    def set_vfo(self, hz):
        ci = _ci_v()
        if ci is not None:
            return ci.set_vfo(hz)
        hm = _hamlib()
        if hm is not None:
            try:
                hm.set_vfo(hz)
                self._status_cache = None
                return True
            except Exception as e:
                self.last_error = str(e)
                return False
        try:
            self._client().rig.set_vfo(float(hz))
            self._status_cache = None
            return True
        except Exception as e:
            self._proxy = None
            self.last_error = str(e)
            return False

    def key(self, on):
        ci = _ci_v()
        if ci is not None:
            return ci.set_ptt(on)
        hm = _hamlib()
        if hm is not None:
            try:
                hm.ptt(on)
                return True
            except Exception as e:
                self.last_error = str(e)
                return False
        try:
            self._client().rig.set_ptt(1 if on else 0)
            return True
        except Exception as e:
            self._proxy = None
            self.last_error = str(e)
            return False

    def power(self):
        try:
            return round(float(self._client().rig.get_power()))
        except Exception as e:
            self.last_error = str(e)
            return None

    def set_power(self, percent):
        value = max(0, min(100, float(percent)))
        try:
            self._client().rig.set_power(value)
            return self.power()
        except Exception as e:
            self._proxy = None
            self.last_error = str(e)
            return None

    def tuner(self):
        try:
            return int(self._client().rig.get_tuner())
        except Exception as e:
            self.last_error = str(e)
            return None

    def swr(self):
        try:
            return round(float(self._client().rig.get_swr()), 2)
        except Exception as e:
            self.last_error = str(e)
            return None

    def set_tuner(self, on, start=False):
        try:
            self._client().rig.set_tuner(1 if on else 0)
            return self.tuner()
        except Exception as e:
            self._proxy = None
            self.last_error = str(e)
            return None


FLRIG = PTT()

# flrig owns the VFO when CI-V is not in use. The app brings it up on start and
# on every page load so band switching works without a separate launch step.
FLRIG_LOCK = Lock()
FLRIG_START = {'active': False, 'error': ''}


def flrig_process_running():
    """True when a live flrig process exists (reaped children stay as zombies)."""
    try:
        pids = subprocess.run(['/usr/bin/pgrep', '-x', 'flrig'], capture_output=True,
                              text=True, timeout=2).stdout.split()
        if not pids:
            return False
        stat = subprocess.run(['/bin/ps', '-o', 'stat=', '-p', ','.join(pids)],
                              capture_output=True, text=True, timeout=2).stdout
        return any(not line.strip().startswith('Z') for line in stat.splitlines())
    except Exception:
        return False


def quit_flrig(timeout=6.0):
    """Ask flrig to exit over XML-RPC, then wait for it to release the port."""
    if not flrig_process_running():
        return True
    try:
        FLRIG._client().rig.shutdown()
    except Exception:
        pass
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not flrig_process_running():
            return True
        time.sleep(0.25)
    try:
        subprocess.run(['/usr/bin/pkill', '-x', 'flrig'], timeout=3)
    except Exception:
        pass
    time.sleep(0.5)
    return not flrig_process_running()


def ensure_flrig():
    """Start flrig in the background when it is installed but not answering."""
    if FLRIG.status().get('available'):
        return
    with FLRIG_LOCK:
        if FLRIG_START['active']:
            return
        FLRIG_START['active'] = True

    def run():
        try:
            if flrig_process_running():
                # Already launched and still opening its XML-RPC port: wait for
                # it instead of starting a second copy that cannot bind 12345.
                deadline = time.monotonic() + 12.0
                while time.monotonic() < deadline and not FLRIG.status().get('available'):
                    time.sleep(0.5)
                FLRIG_START['error'] = ''
                return
            if tools.find_tool('flrig') is None:
                FLRIG_START['error'] = 'flrig is not installed (looked in /Applications/Media)'
                return
            tools.ensure_tool('flrig', FLRIG.status, timeout=15.0)
            FLRIG_START['error'] = ''
        except Exception as e:
            FLRIG_START['error'] = str(e)
            print('[flrig]', e, flush=True)
        finally:
            FLRIG_START['active'] = False

    Thread(target=run, daemon=True).start()
