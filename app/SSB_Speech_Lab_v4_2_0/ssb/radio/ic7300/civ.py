"""Minimal Icom CI-V transport: VFO control and the radio's band-scope stream.

The IC-7300 emits 475-point scope frames (CI-V 27 00) while its own scope screen
is open. The same serial port carries CAT, so either this module or flrig drives
the radio, never both.
"""
from __future__ import annotations

import glob
import os
import select
if os.name != 'nt':
    import termios
import threading
import time

IC7300_ADDR = 0x94
CONTROLLER = 0xE0
# Set while this process owns the serial port; flrig must not be started then.
STARTED = threading.Event()
_INSTANCE = None


def instance():
    return _INSTANCE
# IC-7300 scope levels run 0..160; the sweep header carries the real axis.
LEVEL_MAX = 160

# IC-7300 CI-V mode byte values (06 command).
MODE_CODES = {'lsb': 0x00, 'usb': 0x01, 'am': 0x02, 'cw': 0x03, 'rtty': 0x04,
              'fm': 0x05, 'cw-r': 0x07, 'rtty-r': 0x08, 'dv': 0x17}
MODE_NAMES = {v: k for k, v in MODE_CODES.items()}


def hz_to_bcd(hz):
    """5 CI-V bytes, least significant decimal pair first."""
    v = int(hz) & 0xFFFFFFFF
    out = bytearray(5)
    for i in range(5):
        out[i] = ((v % 100) // 10 << 4) | (v % 10)
        v //= 100
    return bytes(out)


def bcd_to_hz(b):
    v = 0
    for byte in reversed(bytes(b[:5])):
        v = v * 100 + ((byte >> 4) * 10 + (byte & 0x0F))
    return v


def bcd_byte(b):
    return ((b >> 4) & 0x0F) * 10 + (b & 0x0F)


def bcd_freq(buf, off=0):
    """5-byte Icom frequency; the IC-7300 marks a negative edge with F in the top nibble."""
    hz, mul, negative = 0, 1, False
    for i in range(5):
        byte = buf[off + i]
        hi, lo = (byte >> 4) & 0x0F, byte & 0x0F
        if i == 4 and hi == 0x0F:
            negative, hi = True, 0
        hz += lo * mul + hi * mul * 10
        mul *= 100
    return -hz if negative else hz


class CIV:
    def __init__(self, addr=IC7300_ADDR):
        global _INSTANCE
        _INSTANCE = self
        self.addr = addr
        self.lock = threading.RLock()
        self.fd = -1
        self._serial = None
        self.path = ''
        self.error = ''
        self.vfo = None
        self.mode = None
        self.filter = 1
        self.power = None
        self.tuner = None
        self.swr = None
        self.swr_raw = None
        self._sweep = {}
        self.scope = {'ok': False, 'reason': 'CI-V not connected', 'vfo': None,
                      'lo': None, 'hi': None, 'span_hz': None, 'points': [],
                      'updated': 0.0}
        self._buf = b''
        self._stop = threading.Event()
        self._thread = None

    @property
    def available(self):
        return self._serial is not None or self.fd >= 0

    # ---- port ----------------------------------------------------------
    @staticmethod
    def candidates():
        if os.name == 'nt':
            # Do not probe arbitrary COM ports: require an explicitly selected radio.
            return [os.environ['SSB_LAB_CIV_PORT']] if os.environ.get('SSB_LAB_CIV_PORT') else []
        return sorted(glob.glob('/dev/cu.usbserial-*')) + sorted(glob.glob('/dev/tty.usbserial-*'))

    def open(self, path=None):
        if os.name == 'nt':
            import serial
            for dev in ([path] if path else []) + self.candidates():
                if not dev:
                    continue
                try:
                    port = serial.Serial(port=None, baudrate=115200, timeout=0.05,
                                         write_timeout=0.5, rtscts=False, dsrdtr=False)
                    port.dtr = False
                    port.rts = False
                    port.port = dev
                    port.open()
                    self._serial = port
                    self.path = dev
                    self.error = ''
                    return True
                except (OSError, ValueError) as e:
                    self.error = str(e)
            return False
        for dev in ([path] if path else []) + self.candidates():
            if not dev or not os.path.exists(dev):
                continue
            try:
                fd = os.open(dev, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
            except OSError as e:
                self.error = str(e)
                continue
            try:
                attr = termios.tcgetattr(fd)
                attr[0] = 0
                attr[1] = 0
                attr[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
                attr[3] = 0
                attr[4] = termios.B115200
                attr[5] = termios.B115200
                attr[6][termios.VMIN] = 0
                attr[6][termios.VTIME] = 0
                termios.tcsetattr(fd, termios.TCSANOW, attr)
                termios.tcflush(fd, termios.TCIOFLUSH)
            except termios.error as e:
                os.close(fd)
                self.error = str(e)
                continue
            self.fd = fd
            self.path = dev
            self.error = ''
            return True
        return False

    def close(self):
        STARTED.clear()
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
            self._thread = None
        with self.lock:
            if self._serial is not None:
                try:
                    self._serial.close()
                except OSError:
                    pass
                self._serial = None
            if self.fd >= 0:
                try:
                    os.close(self.fd)
                except OSError:
                    pass
            self.fd = -1

    # ---- frames --------------------------------------------------------
    def _take_frames(self):
        frames = []
        while True:
            start = self._buf.find(b'\xfe\xfe')
            if start < 0:
                self._buf = b''
                break
            end = self._buf.find(b'\xfd', start + 2)
            if end < 0:
                self._buf = self._buf[start:]
                break
            frames.append(self._buf[start + 2:end])
            self._buf = self._buf[end + 1:]
        return frames

    def _frames(self, timeout):
        frames = []
        end = time.monotonic() + timeout
        while True:
            remaining = end - time.monotonic()
            if remaining <= 0 or not self.available:
                break
            if self._serial is not None:
                try:
                    self._serial.timeout = min(0.05, remaining)
                    chunk = self._serial.read(min(8192, max(1, self._serial.in_waiting)))
                except OSError:
                    break
                if chunk:
                    self._buf += chunk
                    frames.extend(self._take_frames())
                continue
            ready, _, _ = select.select([self.fd], [], [], remaining)
            if not ready:
                break
            try:
                chunk = os.read(self.fd, 8192)
            except OSError:
                break
            if not chunk:
                break
            self._buf += chunk
            frames.extend(self._take_frames())
        return frames

    def _ingest(self, f):
        """Handle any frame, whoever read it: scope sweeps and VFO replies."""
        if len(f) >= 5 and f[2] == 0x27 and f[3] == 0x00:
            self._parse_scope(f[4:])
        elif len(f) >= 9 and f[2] == 0x25 and f[3] == 0x00:
            self.vfo = bcd_to_hz(f[4:9])

    def request(self, payload, timeout=0.5, expect=None):
        """Send one CI-V frame and return the replies (fe/fe and fd stripped).

        Returns as soon as a frame matching `expect` arrives, and feeds every
        frame through _ingest so a CAT poll never swallows a scope division.
        """
        with self.lock:
            if not self.available:
                return []
            try:
                frame = b'\xfe\xfe' + bytes([self.addr, CONTROLLER]) + bytes(payload) + b'\xfd'
                if self._serial is not None:
                    self._serial.write(frame)
                else:
                    os.write(self.fd, frame)
            except OSError as e:
                self.error = str(e)
                return []
            frames = []
            end = time.monotonic() + timeout
            while True:
                remaining = end - time.monotonic()
                if remaining <= 0:
                    break
                got = self._frames(min(0.05, remaining))
                for f in got:
                    self._ingest(f)
                frames.extend(got)
                if expect:
                    codes, sub = expect if len(expect) == 2 else (expect, None)
                    if not isinstance(codes, (tuple, list)):
                        codes = (codes,)
                    if any(len(f) > 2 and f[2] in codes and
                           (sub is None or (len(f) > 3 and f[3] == sub)) for f in frames):
                        break
            return [f for f in frames if len(f) >= 3]

    # ---- CAT -----------------------------------------------------------
    def get_vfo(self):
        for f in self.request([0x25, 0x00], 0.5, (0x25, 0x00)):
            if len(f) >= 9 and f[2] == 0x25 and f[3] == 0x00:
                self.vfo = bcd_to_hz(f[4:9])
                return self.vfo
        return self.vfo

    def set_vfo(self, hz):
        hz = int(hz)
        self.error = ''
        for f in self.request([0x25, 0x00] + list(hz_to_bcd(hz)), 0.9, ((0xFB, 0xFA), None)):
            if f[2] == 0xFB:
                self.vfo = hz
                return True
            if f[2] == 0xFA:
                self.error = 'radio rejected the frequency'
                return False
        # Some IC-7300 configurations apply a CAT write but do not acknowledge
        # it. Read the VFO back before reporting a failure; the scope stream can
        # also bury the acknowledgement frame.
        for _ in range(2):
            for f in self.request([0x25, 0x00], 0.4, (0x25, 0x00)):
                if len(f) >= 9 and f[2] == 0x25 and f[3] == 0x00 and bcd_to_hz(f[4:9]) == hz:
                    self.vfo = hz
                    return True
            time.sleep(0.1)
        self.error = 'no acknowledgement from the radio'
        return False

    def get_mode(self):
        for f in self.request([0x04], 0.6, (0x04, None)):
            if len(f) >= 5 and f[2] == 0x04:
                self.mode = MODE_NAMES.get(f[3], 'mode-%02x' % f[3])
                self.filter = f[4]
                return {'mode': self.mode, 'code': f[3], 'filter': f[4]}
        if self.mode:
            return {'mode': self.mode, 'code': MODE_CODES.get(self.mode),
                    'filter': self.filter, 'cached': True}
        return None

    def set_mode(self, mode, filt=1):
        code = MODE_CODES.get(str(mode).lower())
        if code is None:
            raise ValueError('unknown mode: ' + str(mode))
        for f in self.request([0x06, code, max(1, min(3, int(filt)))], 0.9, ((0xFB, 0xFA), None)):
            if f[2] == 0xFB:
                self.mode = str(mode).lower()
                return True
            if f[2] == 0xFA:
                self.error = 'radio rejected the mode'
                return False
        # As with the frequency, some IC-7300 configurations apply a CAT write
        # without acknowledging it. Read the mode back before failing; the scope
        # stream can bury one reply, so give it a second chance.
        for _ in range(2):
            for f in self.request([0x04], 0.6, (0x04, None)):
                if len(f) >= 5 and f[2] == 0x04 and f[3] == code:
                    self.mode = str(mode).lower()
                    self.filter = f[4]
                    return True
            time.sleep(0.1)
        self.error = 'no acknowledgement from the radio'
        return False

    def get_data(self):
        for f in self.request([0x1A, 0x06], 0.6, (0x1A, 0x06)):
            if len(f) >= 5 and f[2] == 0x1A and f[3] == 0x06:
                return bool(f[4])
        return None

    def set_data(self, on):
        for f in self.request([0x1A, 0x06, 0x01 if on else 0x00], 0.8, ((0xFB, 0xFA), None)):
            if f[2] == 0xFB:
                return True
            if f[2] == 0xFA:
                return False
        return False

    def get_split(self):
        for f in self.request([0x0F], 0.6, (0x0F, None)):
            if len(f) >= 4 and f[2] == 0x0F:
                return bool(f[3])
        return None

    def set_split(self, on):
        for f in self.request([0x0F, 0x01 if on else 0x00], 0.8, ((0xFB, 0xFA), None)):
            if f[2] == 0xFB:
                return True
            if f[2] == 0xFA:
                return False
        return False

    def _read_meter_counts(self, subcommand):
        """Read a two-byte BCD meter; reject malformed or missing replies."""
        for frame in self.request([0x15, subcommand], 0.5, (0x15, subcommand)):
            if len(frame) < 6 or tuple(frame[2:4]) != (0x15, subcommand):
                continue
            a, b = frame[4:6]
            if any(n > 9 for n in (a >> 4, a & 15, b >> 4, b & 15)):
                continue
            raw = bcd_byte(a) * 100 + bcd_byte(b)
            if 0 <= raw <= 255:
                return raw
        return None

    def get_meter(self):
        """IC-7300 scale: 0=S0, 120=S9, 241=S9+60 dB."""
        raw = self._read_meter_counts(0x02)
        if raw is None:
            return None
        return {'raw': raw, 's': round(min(9, raw * 9 / 120), 1),
                'over_s9': round(max(0, raw - 120) * 60 / 121, 1)}

    def get_tx_status(self):
        """Read actual radio RX/TX status without changing PTT."""
        for frame in self.request([0x1C, 0x00], 0.4, (0x1C, 0x00)):
            if len(frame) >= 5 and tuple(frame[2:4]) == (0x1C, 0x00):
                if frame[4] in (0, 1):
                    return bool(frame[4])
        return None

    def get_display_meters(self):
        """Poll RX S or TX SWR/ALC/COMP, never query SWR in confirmed RX."""
        tx = self.get_tx_status()
        result = {'raw': None, 's': None, 'over_s9': None, 'tx': tx,
                  'alc_pct': None, 'comp_db': None, 'swr': None, 'source': 'ci-v'}
        if tx is True:
            alc = self._read_meter_counts(0x13)
            comp = self._read_meter_counts(0x14)
            result['swr'] = self.get_swr()
            if alc is not None:
                # 120 is the manual's maximum ALC reference; do not hide overrange.
                result['alc_pct'] = round(100 * alc / 120)
            if comp is not None:
                # Interpolate between 0, 130 (15 dB), 241 (30 dB).
                result['comp_db'] = round(comp * 15 / 130 if comp <= 130
                                          else 15 + (comp - 130) * 15 / 111, 1)
        elif tx is False:
            result.update(self.get_meter() or {})
        else:
            # Some firmware/settings may not answer the status query. Preserve
            # the existing receive-meter query, but do not guess TX readings.
            result.update(self.get_meter() or {})
        return result

    def set_ptt(self, on):
        for f in self.request([0x1C, 0x00, 0x01 if on else 0x00], 0.8, ((0xFB, 0xFA), None)):
            if f[2] in (0xFB, 0xFA):
                return f[2] == 0xFB
        return False

    # Receiver hardware controls (IC-7300 CI-V table, section 19).
    def _read_rx_control(self, command, size):
        expect = (command[0], command[1] if len(command) > 1 else None)
        prefix = bytes([CONTROLLER, self.addr] + command)
        for frame in self.request(command, 0.4, expect):
            if len(frame) == len(prefix) + size and bytes(frame).startswith(prefix):
                return frame[len(prefix):]
        return None

    def get_rx_controls(self):
        rf = self._read_rx_control([0x14, 0x02], 2)
        preamp = self._read_rx_control([0x16, 0x02], 1)
        att = self._read_rx_control([0x11], 1)
        def decode_level(data):
            if data is None:
                return None
            a, b = data
            if all(n <= 9 for n in (a >> 4, a & 15, b >> 4, b & 15)):
                value = bcd_byte(a) * 100 + bcd_byte(b)
                if value <= 255:
                    return value
            return None
        return {'rf_gain': decode_level(rf),
                'preamp': preamp[0] if preamp and preamp[0] in (0, 1, 2) else None,
                'att': {0: False, 0x20: True}.get(att[0]) if att else None}

    def set_rx_control(self, name, value):
        if name == 'rf_gain' and type(value) is int and 0 <= value <= 255:
            hundred, rest = divmod(value, 100)
            payload = [0x14, 0x02, hundred, ((rest // 10) << 4) | (rest % 10)]
        elif name == 'preamp' and type(value) is int and value in (0, 1, 2):
            payload = [0x16, 0x02, value]
        elif name == 'att' and type(value) is bool:
            payload = [0x11, 0x20 if value else 0x00]
        else:
            raise ValueError('Invalid receiver control or value')
        for frame in self.request(payload, 0.5, ((0xFB, 0xFA), None)):
            if len(frame) == 3 and bytes(frame[:2]) == bytes([CONTROLLER, self.addr]):
                if frame[2] == 0xFB:
                    return True
                if frame[2] == 0xFA:
                    return False
        return False

    def set_rx_gain_mode(self, mode):
        """Set the mutually exclusive front-end gain selection, safely ordered."""
        if mode not in ('off', 'pre1', 'pre2', 'att'):
            raise ValueError('Invalid receiver gain mode')
        # Disable the opposing stage before enabling a preamp or attenuator.
        # Keep the two writes together on the shared transport.
        with self.lock:
            if mode == 'att':
                return (self.set_rx_control('preamp', 0)
                        and self.set_rx_control('att', True))
            return (self.set_rx_control('att', False)
                    and self.set_rx_control('preamp', {'off': 0, 'pre1': 1, 'pre2': 2}[mode]))

    # IC-7300 manual section 19: 14 0B MIC position, 14 0E COMP
    # level (0–10), 16 44 compressor enable. Keep settings distinct
    # from the 15 13/14 live meters.
    def get_tx_control(self, name):
        commands = {'mic_gain': [0x14, 0x0B], 'comp_level': [0x14, 0x0E],
                    'comp_on': [0x16, 0x44]}
        command = commands[name]
        data = self._read_rx_control(command, 1 if name == 'comp_on' else 2)
        if data is None:
            return None
        if name == 'comp_on':
            return {0: False, 1: True}.get(data[0])
        a, b = data
        if any(n > 9 for n in (a >> 4, a & 15, b >> 4, b & 15)):
            return None
        raw = bcd_byte(a) * 100 + bcd_byte(b)
        if not 0 <= raw <= 255:
            return None
        return round(raw * (100 if name == 'mic_gain' else 10) / 255)

    def set_tx_control(self, name, value):
        if name == 'comp_on' and type(value) is bool:
            payload = [0x16, 0x44, int(value)]
        elif name in ('mic_gain', 'comp_level') and type(value) is int:
            maximum = 100 if name == 'mic_gain' else 10
            if not 0 <= value <= maximum:
                raise ValueError('TX level out of range')
            raw = round(value * 255 / maximum)
            hundred, rest = divmod(raw, 100)
            payload = [0x14, 0x0B if name == 'mic_gain' else 0x0E,
                       hundred, ((rest // 10) << 4) | (rest % 10)]
        else:
            raise ValueError('Invalid TX control or value')
        for frame in self.request(payload, 0.5, ((0xFB, 0xFA), None)):
            if len(frame) == 3 and bytes(frame[:2]) == bytes([CONTROLLER, self.addr]):
                return frame[2] == 0xFB
        return False

    def get_power(self):
        """RF power output as a percentage (CI-V 14 0A, two-byte BCD 000-255)."""
        for f in self.request([0x14, 0x0A], 0.6, (0x14, 0x0A)):
            if len(f) >= 6 and f[2] == 0x14 and f[3] == 0x0A:
                raw = bcd_byte(f[4]) * 100 + bcd_byte(f[5])
                self.power = round(raw * 100 / 255)
                return self.power
        return self.power

    def set_power(self, percent):
        value = max(0, min(100, int(round(float(percent)))))
        raw = max(0, min(255, int(round(value * 255 / 100))))
        # The IC-7300 uses two BCD data bytes: 00 00 to 02 55 (0-255).
        hundred, rest = divmod(raw, 100)
        self.request([0x14, 0x0A, hundred, ((rest // 10) << 4) | (rest % 10)],
                     0.8, ((0xFB, 0xFA), None))
        for _ in range(2):
            got = self.get_power()
            if got is not None and abs(got - value) <= 1:
                return got
            time.sleep(0.08)
        self.error = 'no RF-power acknowledgement from the radio'
        return self.power

    def get_swr(self):
        """SWR meter (CI-V 15 12). 00 00 is SWR 1.0 while receiving."""
        for f in self.request([0x15, 0x12], 0.5, (0x15, 0x12)):
            if len(f) >= 6 and f[2] == 0x15 and f[3] == 0x12:
                raw = bcd_byte(f[4]) * 100 + bcd_byte(f[5])
                self.swr_raw = raw
                if raw <= 0:
                    self.swr = 1.0
                elif raw <= 48:
                    self.swr = 1.0 + raw / 48.0 * 0.5
                elif raw <= 80:
                    self.swr = 1.5 + (raw - 48) / 32.0 * 0.5
                elif raw <= 120:
                    self.swr = 2.0 + (raw - 80) / 40.0
                else:
                    self.swr = min(99.0, 3.0 + (raw - 120) / 135.0 * 7.0)
                return round(self.swr, 2)
        # A missed response is not a new sample for the display's peak hold.
        return None

    def get_tuner(self):
        """0 off, 1 on, 2 tuning (CI-V 1C 01)."""
        for f in self.request([0x1C, 0x01], 0.6, (0x1C, 0x01)):
            if len(f) >= 5 and f[2] == 0x1C and f[3] == 0x01:
                self.tuner = f[4]
                return self.tuner
        return self.tuner

    def set_tuner(self, on, start=False):
        # 0 off, 1 on, 2 start a tune cycle. Turning on from the UI starts a
        # cycle directly; the status then reports 1 when the ATU is engaged.
        raw = 0 if not on else (2 if start else 1)
        self.request([0x1C, 0x01, raw], 0.8, ((0xFB, 0xFA), None))
        for _ in range(3):
            got = self.get_tuner()
            if got is not None and (got != 0) == bool(on):
                return got
            time.sleep(0.2)
        self.error = 'no tuner acknowledgement from the radio'
        return self.tuner

    # ---- scope ---------------------------------------------------------
    # Command 27, per Icom's CI-V reference:
    #   27 00  waveform data, sent by the radio while 27 10 and 27 11 are ON
    #   27 10  scope on/off
    #   27 11  waveform data output on/off   <- without this nothing streams
    #   27 14  mode  [id, 00 center | 01 fixed | ...]
    #   27 15  span  [id, 5-byte BCD of HALF the span]
    #   27 16  fixed edge [id, 00, edge 1..4]
    #   27 1A  sweep speed [id, 00 fast | 01 mid | 02 slow]
    #   27 1E  fixed edges [id, edge, 5-byte BCD lower, 5-byte BCD upper]
    # Fixed mode is what lets the scope show exactly the band viewport the
    # interface draws (for example 28.000-28.350 MHz for 10 m digital).
    def read_span(self):
        for f in self.request([0x27, 0x15, 0x00], 0.6, (0x27, 0x15)):
            if len(f) >= 10 and f[2] == 0x27 and f[3] == 0x15:
                return bcd_freq(f, 5) * 2          # radio sends half the span
        return None

    def set_span(self, full_hz):
        half = max(2500, min(500000, int(full_hz) // 2))
        for f in self.request([0x27, 0x15, 0x00] + list(hz_to_bcd(half)), 0.8, ((0xFB, 0xFA), None)):
            if f[2] == 0xFB:
                return True
        return False

    def set_scope_fixed_edges(self, edge, lo, hi):
        """27 1E: lower and upper edges of fixed mode, 5-byte BCD each."""
        payload = ([0x27, 0x1E, max(1, min(4, int(edge)))] +
                   list(hz_to_bcd(int(lo))) + list(hz_to_bcd(int(hi))))
        for f in self.request(payload, 0.8, ((0xFB, 0xFA), None)):
            if f[2] == 0xFB:
                return True
            if f[2] == 0xFA:
                self.error = 'radio rejected the scope edges'
                return False
        self.error = 'no scope-edge acknowledgement from the radio'
        return False

    def set_scope_edge(self, edge):
        """27 16 00 <edge>: which fixed edge (1..4) the scope display follows."""
        payload = [0x27, 0x16, 0x00, max(1, min(4, int(edge)))]
        for f in self.request(payload, 0.6, ((0xFB, 0xFA), None)):
            if f[2] == 0xFB:
                return True
            if f[2] == 0xFA:
                self.error = 'radio rejected the scope edge'
                return False
        self.error = 'no scope-edge acknowledgement from the radio'
        return False

    def set_scope_mode(self, mode):
        """27 14: 00 centre, 01 fixed."""
        for f in self.request([0x27, 0x14, int(mode)], 0.6, ((0xFB, 0xFA), None)):
            if f[2] == 0xFB:
                return True
            if f[2] == 0xFA:
                self.error = 'radio rejected the scope mode'
                return False
        self.error = 'no scope-mode acknowledgement from the radio'
        return False

    def set_scope_window(self, lo, hi, edge=1):
        """Scope exactly lo..hi. Every step must be acknowledged."""
        lo, hi = int(lo), int(hi)
        if not (100_000 <= lo < hi <= 150_000_000):
            raise ValueError('Invalid scope window')
        if not self.set_scope_fixed_edges(edge, lo, hi):
            return False
        if not self.set_scope_edge(edge):
            return False
        return self.set_scope_mode(0x01)

    def clear_scope_window(self):
        """Back to centre mode with a usable span; reports the mode result."""
        ok = self.set_scope_mode(0x00)
        self._ensure_span(50_000)
        return ok

    def _ensure_span(self, want_full=50_000):
        span = self.read_span()
        if span is None or span < 20_000:
            self.set_span(want_full)

    def _parse_scope(self, payload):
        """One 27 00 payload: a header on division 1, then data divisions."""
        if len(payload) < 3:
            return
        sid = payload[0]
        division = bcd_byte(payload[1])
        divisions = bcd_byte(payload[2])
        if not division or not divisions or division > divisions:
            return
        if division == 1:
            if len(payload) < 15:
                return
            mode = payload[3]
            a = bcd_freq(payload, 4)
            b = bcd_freq(payload, 9)
            if mode == 0:                     # centre mode: centre and half span
                center = a
                span = b * 2
                lo, hi = center - span / 2, center + span / 2
            else:                             # fixed/scroll: lower and upper edges
                lo, hi = a, b
                span = hi - lo
                center = lo + span / 2
            self._sweep[sid] = {'header': {'mode': mode, 'center': center, 'span': span,
                                           'lo': lo, 'hi': hi,
                                           'out_of_range': payload[14] == 0x01},
                                'parts': [], 'divisions': divisions, 'next': 2}
            if len(payload) > 15:
                self._sweep[sid]['parts'].append(bytes(payload[15:]))
        else:
            st = self._sweep.get(sid)
            if not st or division != st['next'] or divisions != st['divisions']:
                self._sweep.pop(sid, None)    # lost the header: wait for the next sweep
                return
            st['parts'].append(bytes(payload[3:]))
            st['next'] = division + 1
        if division != divisions:
            return
        st = self._sweep.pop(sid, None)
        if not st or not st['parts']:
            return
        levels = b''.join(st['parts'])
        h = st['header']
        if h['out_of_range'] or not levels:
            return
        self.scope = {'ok': True, 'reason': '', 'vfo': self.vfo,
                      'lo': h['lo'], 'hi': h['hi'], 'span_hz': h['span'],
                      'points': list(levels), 'updated': time.monotonic()}

    def _run(self):
        last_vfo = 0.0
        while not self._stop.is_set():
            try:
                # The same lock guards request/response, so the scope listener can
                # never swallow the radio's reply to a CAT command.
                with self.lock:
                    frames = self._frames(0.2)
            except Exception:
                frames = []
            for f in frames:
                self._ingest(f)
            now = time.monotonic()
            if now - last_vfo > 2.0:
                last_vfo = now
                self.get_vfo()
            if now - self.scope['updated'] > 3.0:
                self.scope['ok'] = False
                self.scope['reason'] = ('no scope data — the radio is not sending 27 00 frames; '
                                        'check Set > Connectors > CI-V USB Port = Unlink from [REMOTE] '
                                        'and CI-V Transceive = ON')

    def start(self, path=None):
        if self.available:
            return True
        if not self.open(path):
            return False
        self.request([0x27, 0x10, 0x01], 0.4)  # scope on
        self.request([0x27, 0x11, 0x01], 0.4)  # waveform data output on
        self._ensure_span()
        self.get_vfo()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        STARTED.set()
        return True
