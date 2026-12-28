"""Hamlib rig backend over `rigctld`.

CI-V keeps the IC-7300 serial port for band-scope frames, which Hamlib does not
expose. This adapter therefore covers rigs without a CI-V transport (KX2/KX3)
and refuses to start an Icom profile while the app's CI-V transport owns the
port. Hamlib is not part of the application: the operator installs it. The
profiles in ``hamlib/profiles/`` are only settings (model number, speed); the
operator can add others in the ``Hamlib`` folder of the user data directory.
"""
from __future__ import annotations

import json
import os
import platform as platform_module
import shutil
import socket
import subprocess
import time
from pathlib import Path
from threading import Lock

from ssb import config
from ssb.radio.ic7300 import civ

APP_DIR = config.APP_DIR
PROFILE_DIR = APP_DIR / 'hamlib' / 'profiles'
USER_PROFILE_DIR = config.USER_DATA / 'Hamlib'
LOG_FILE = APP_DIR / 'hamlib' / 'rigctld.log'
BIN_DIR = APP_DIR / 'hamlib' / 'bin'
# Programs kept from earlier versions, which included Hamlib for some Macs.
PLATFORM = '%s-%s' % (platform_module.system().lower(), platform_module.machine().lower())
# Homebrew, MacPorts and the Hamlib installers; the app may start without these in PATH.
PROGRAM_DIRS = [Path(p) for p in ('/opt/homebrew/bin', '/usr/local/bin', '/opt/local/bin', '/usr/bin')]
if os.name == 'nt':
    PROGRAM_DIRS = sorted((d / 'bin' for root in ('ProgramFiles', 'ProgramFiles(x86)', 'SystemDrive')
                           if os.environ.get(root)
                           for d in Path(os.environ[root] + '\\').glob('hamlib*')), reverse=True)
INSTALL_HINT = 'Hamlib is not installed. Choose "Set up Hamlib…" in the Interface menu.'
HOST = '127.0.0.1'
PORT = 4532


class HamlibError(RuntimeError):
    pass


class HamlibRig:
    def __init__(self, host=HOST, port=PORT):
        self.host = host
        self.port = int(port)
        self.lock = Lock()
        self._proc = None
        self.last_error = ''
        self._version = None

    # -- installation and profiles -----------------------------------------
    @staticmethod
    def _binary(name):
        suffix = '.exe' if os.name == 'nt' else ''
        found = shutil.which(name)
        if found:
            return found
        for base in (*PROGRAM_DIRS, BIN_DIR / PLATFORM, BIN_DIR):
            local = base / (name + suffix)
            if local.is_file() and os.access(local, os.X_OK):
                return str(local)
        return None

    @property
    def installed(self):
        return bool(self._binary('rigctld'))

    def version(self):
        if self._version is None:
            exe = self._binary('rigctl') or self._binary('rigctld')
            if not exe:
                self._version = ''
            else:
                try:
                    out = subprocess.run([exe, '-V'], capture_output=True, text=True,
                                         timeout=4).stdout.strip()
                    self._version = out.splitlines()[0] if out else ''
                except Exception:
                    self._version = ''
        return self._version

    def profiles(self):
        items = {}
        for folder in (PROFILE_DIR, USER_PROFILE_DIR):  # the operator's own replace ours
            for path in sorted(folder.glob('*.json')):
                name = path.stem.lower()
                if name in ('civ', 'flrig', 'auto'):
                    continue  # names of the other interfaces
                try:
                    data = json.loads(path.read_text(encoding='utf-8'))
                    data['model'] = int(data['model'])
                    data['baud'] = int(data.get('baud', 38400))
                except Exception as e:
                    data = {'error': 'Cannot read %s: %s' % (path, e)}
                items[name] = {**data, 'profile': name}
        return list(items.values())

    def profile(self, name):
        for item in self.profiles():
            if item['profile'] == name:
                if 'error' in item:
                    raise HamlibError(item['error'])
                return item
        raise HamlibError('Unknown Hamlib profile: %s' % name)

    def selected_profile(self):
        return str(config.setting('hamlib_profile', ''))

    def select(self, name):
        self.profile(name)
        config.save_settings({'hamlib_profile': name})
        return name

    # -- daemon ------------------------------------------------------------
    def running(self):
        try:
            with socket.create_connection((self.host, self.port), timeout=0.35):
                return True
        except OSError:
            return False

    def status(self):
        name = self.selected_profile()
        profile = None
        if name:
            try:
                profile = self.profile(name)
            except HamlibError as e:
                self.last_error = str(e)
        return {
            'installed': self.installed,
            'version': self.version(),
            'host': self.host,
            'port': self.port,
            'selected': name,
            'profile': profile,
            'running': self.running(),
            'owned': self._proc is not None and self._proc.poll() is None,
            'error': self.last_error,
            'profiles': [p.get('profile') for p in self.profiles()],
        }

    def start(self, name=None, device=None):
        name = name or self.selected_profile()
        if not name:
            raise HamlibError('Select a Hamlib profile first')
        profile = self.profile(name)
        if not self.installed:
            raise HamlibError(INSTALL_HINT)
        if str(profile.get('backend', '')) == 'icom' and civ.STARTED.is_set():
            raise HamlibError('CI-V owns the IC-7300 serial port for band scope; '
                              'release it before starting Hamlib on this rig')
        dev = device or str(config.setting('hamlib_device', '') or profile.get('device', ''))
        if not dev:
            raise HamlibError('Set the serial device for %s' % profile.get('name', name))
        with self.lock:
            if self.running():
                try:
                    answer = self._cmd('f')
                except Exception as e:
                    self.last_error = 'rigctld is listening but cannot reach %s: %s' % (dev, e)
                    raise HamlibError(self.last_error)
                if not answer:
                    self.last_error = 'rigctld is listening but %s did not answer' % dev
                    raise HamlibError(self.last_error)
                self.last_error = ''
                config.save_settings({'hamlib_profile': name, 'hamlib_device': str(dev)})
                return self.status()
            cmd = [self._binary('rigctld'), '-m', str(int(profile['model'])),
                   '-r', str(dev), '-s', str(int(profile.get('baud', 38400))),
                   '-t', str(self.port), '-T', self.host]
            if profile.get('civ_address') is not None:
                cmd += ['-c', str(int(profile['civ_address']))]
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            log = open(LOG_FILE, 'ab')
            try:
                self._proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT,
                                              start_new_session=True)
            finally:
                log.close()
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                if self.running():
                    break
                if self._proc.poll() is not None:
                    break
                time.sleep(0.1)
            else:
                self.last_error = 'rigctld did not listen on %s:%s' % (self.host, self.port)
                self._stop_process()
                raise HamlibError(self.last_error)
            # A listening rigctld can still have failed to open the serial port;
            # ask for the frequency before declaring the switch successful.
            try:
                answer = self._cmd('f')
            except Exception as e:
                self.last_error = 'rigctld cannot reach %s: %s' % (dev, e)
                self._stop_process()
                raise HamlibError(self.last_error)
            if not answer:
                self.last_error = 'rigctld is running but %s did not answer' % dev
                self._stop_process()
                raise HamlibError(self.last_error)
            self.last_error = ''
            config.save_settings({'hamlib_profile': name, 'hamlib_device': str(dev)})
            return self.status()

    def _stop_process(self):
        proc, self._proc = self._proc, None
        if proc is None:
            return
        try:
            proc.terminate()
            proc.wait(timeout=4)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def stop(self):
        with self.lock:
            self._stop_process()
        return self.status()

    # -- rigctld protocol --------------------------------------------------
    def _cmd(self, command, multi=False):
        try:
            with socket.create_connection((self.host, self.port), timeout=1.0) as sock:
                sock.sendall((command + '\n').encode())
                sock.settimeout(0.45)
                data = b''
                while True:
                    try:
                        chunk = sock.recv(4096)
                    except socket.timeout:
                        break
                    if not chunk:
                        break
                    data += chunk
                    if b'\n' in data and not multi:
                        break
        except OSError as e:
            self.last_error = 'rigctld connection failed: %s' % e
            raise HamlibError(self.last_error)
        text = data.decode('utf-8', 'replace').strip()
        if text.startswith('RPRT') and text.split()[-1] != '0':
            self.last_error = 'rigctld rejected %r: %s' % (command, text)
            raise HamlibError(self.last_error)
        self.last_error = ''
        return text

    def vfo(self):
        return float(self._cmd('f').splitlines()[0])

    def set_vfo(self, hz):
        self._cmd('F %d' % int(hz))
        return True

    def mode(self):
        lines = self._cmd('m', multi=True).splitlines()
        mode = lines[0].strip().lower() if lines else ''
        passband = int(lines[1]) if len(lines) > 1 and lines[1].strip().lstrip('-').isdigit() else 0
        return {'mode': mode, 'passband': passband}

    def set_mode(self, mode, passband=0):
        self._cmd('M %s %d' % (str(mode).upper(), int(passband)))
        return True

    def ptt(self, on):
        self._cmd('T %d' % (1 if on else 0))
        return True

    def meter(self, level='STRENGTH'):
        return self._cmd('l %s' % str(level).upper())

    def power(self):
        """RF power as a percentage (rigctl level RFPOWER is 0..1)."""
        return round(float(self._cmd('l RFPOWER').splitlines()[0]) * 100)

    def set_power(self, percent):
        self._cmd('L RFPOWER %.4f' % (max(0, min(100, float(percent))) / 100.0))
        return self.power()

    def tuner(self):
        """0 off, 1 on (rigctl function TUNER)."""
        text = self._cmd('u TUNER').splitlines()[0].strip()
        return 1 if text == '1' else 0

    def swr(self):
        return round(float(self._cmd('l SWR').splitlines()[0]), 2)

    def set_tuner(self, on):
        self._cmd('U TUNER %d' % (1 if on else 0))
        return self.tuner()


HAMLIB = HamlibRig()
