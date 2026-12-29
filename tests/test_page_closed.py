"""The app outlives its page, but never keeps transmitting without one."""
import http.server
import importlib.util
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1] / 'app/SSB_Speech_Lab_v4_2_0'
sys.path.insert(0, str(APP))
from ssb.digital import manual_ptt  # noqa: E402

# Load lifecycle.py alone: the ssb.server package needs audio libraries.
lifecycle = types.ModuleType('lifecycle')
exec((APP / 'ssb/server/lifecycle.py').read_text(), lifecycle.__dict__)


class Radio:
    def __init__(self, replies=()):
        self.replies = list(replies)
        self.log = []

    def key(self, on):
        self.log.append(on)
        return self.replies.pop(0) if self.replies else True


class ManualPttTest(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        patch = mock.patch.object(manual_ptt.time, 'monotonic', lambda: self.now)
        patch.start()
        self.addCleanup(patch.stop)

    def test_released_when_page_stops_reporting(self):
        radio = Radio()
        ptt = manual_ptt.ManualPTT(radio)
        ptt.key(True)
        for _ in range(4):
            self.now += 5
            ptt.renew()
            ptt.check(15)
        self.assertEqual(radio.log, [True])
        self.now += 16
        ptt.check(15)
        self.assertEqual(radio.log, [True, False])
        ptt.check(15)
        self.assertEqual(radio.log, [True, False])

    def test_hard_limit(self):
        radio = Radio()
        ptt = manual_ptt.ManualPTT(radio)
        ptt.key(True)
        self.now += 121
        ptt.renew()
        ptt.check(15)
        self.assertEqual(radio.log, [True, False])

    def test_failed_release_is_retried(self):
        radio = Radio([True, False, False, True])
        ptt = manual_ptt.ManualPTT(radio)
        ptt.key(True)
        self.assertFalse(ptt.key(False))
        for _ in range(5):
            ptt.check(15)
        self.assertEqual(radio.log, [True, False, False, False])

    def test_unconfirmed_key_is_released(self):
        radio = Radio([False, True])
        self.assertFalse(manual_ptt.ManualPTT(radio).key(True))
        self.assertEqual(radio.log, [True, False])


class SuperviseTest(unittest.TestCase):
    def run_pass(self, silent, active=True, subscribers=()):
        lifecycle.ACTIVITY.active = active
        lifecycle.ACTIVITY.last_seen = None if silent is None else time.monotonic() - silent
        voice, text, manual, audio = (mock.Mock() for _ in range(4))
        voice.keyed = text.active = True
        audio.subscribers = dict.fromkeys(subscribers)
        lifecycle.supervise(voice, text, manual, audio)
        manual.check.assert_called_once()
        return voice.stop.called, text.stop.called, audio.stop.called

    def test_transmit_stops_without_a_page(self):
        self.assertEqual(self.run_pass(5), (False, False, False))
        self.assertEqual(self.run_pass(20), (True, True, False))
        self.assertEqual(self.run_pass(20, active=False), (False, False, False))
        self.assertEqual(self.run_pass(80, active=False), (True, True, False))
        self.assertEqual(self.run_pass(None), (False, False, False))

    def test_unused_audio_input_is_released_but_not_a_recording(self):
        self.assertTrue(self.run_pass(700)[2])
        self.assertFalse(self.run_pass(700, subscribers=[1])[2])


# The real app with a stand-in radio that logs every key and unkey, and no
# audio devices: build machines have no sound system.
SIM = '''
import sys
from unittest import mock
sys.modules['sounddevice'] = mock.MagicMock(query_devices=lambda *a, **k: [])
sys.path.insert(0, sys.argv[1])
from ssb.radio import flrig, ownership
def key(on):
    print('KEY', bool(on), flush=True)
    return True
flrig.FLRIG.key = key
flrig.FLRIG.status = lambda: {'available': True}
ownership.startup = ownership.radio_watch = lambda: None
from ssb.server import main
main()
'''


def available():
    return all(importlib.util.find_spec(name) for name in ('scipy', 'soundfile', 'wsproto'))


@unittest.skipUnless(available(), 'application dependencies are not installed')
class RunningAppTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            self.port = s.getsockname()[1]

    def launch(self, name):
        log = open(self.folder / name, 'w')
        self.addCleanup(log.close)
        env = {**os.environ, 'SSB_LAB_NO_BROWSER': '1', 'SSB_LAB_LAN': '0',
               'SSB_LAB_PORT': str(self.port), 'SSB_LAB_DATA_DIR': str(self.folder / 'data'),
               'SSB_LAB_CAPTURE_DIR': str(self.folder / 'capture')}
        process = subprocess.Popen([sys.executable, '-c', SIM, str(APP)], env=env,
                                   stdout=log, stderr=subprocess.STDOUT)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def call(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f'http://127.0.0.1:{self.port}{path}', data, timeout=5) as r:
            return json.loads(r.read())

    def start(self):
        process = self.launch('first.log')
        for _ in range(150):
            try:
                self.call('/api/app/instance')
                return process
            except OSError:
                time.sleep(0.2)
        self.fail((self.folder / 'first.log').read_text())

    def test_second_launch_returns_to_the_running_app(self):
        first = self.start()
        second = self.launch('second.log')
        self.assertEqual(second.wait(30), 0)
        self.assertIn(f'already running at http://127.0.0.1:{self.port}/',
                      (self.folder / 'second.log').read_text())
        self.assertIsNone(first.poll())
        self.call('/api/quit', {})
        self.assertEqual(first.wait(15), 0)

    def test_two_launches_at_once_leave_one_app(self):
        processes = [self.launch(f'{n}.log') for n in range(2)]
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline and all(p.poll() is None for p in processes):
            time.sleep(0.2)
        self.assertEqual(sorted(str(p.poll()) for p in processes), ['0', 'None'])
        self.call('/api/app/instance')
        logs = ''.join((self.folder / f'{n}.log').read_text() for n in range(2))
        self.assertEqual(logs.count('available at'), 1)
        self.assertIn('already running at', logs)

    def test_another_program_on_the_port_is_not_mistaken_for_the_app(self):
        class Other(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = b'{"app_directory": "/somewhere/else"}'
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass
        server = http.server.ThreadingHTTPServer(('127.0.0.1', self.port), Other)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.launch('other.log')
        for _ in range(150):
            text = (self.folder / 'other.log').read_text()
            if 'available at' in text:
                break
            time.sleep(0.2)
        self.assertIn('available at', text)
        self.assertNotIn(f':{self.port}/', text)

    @unittest.skipUnless(hasattr(signal, 'SIGHUP'), 'no Terminal hangup on Windows')
    def test_closing_terminal_releases_the_radio(self):
        process = self.start()
        self.call('/api/digital/ptt', {'on': True})
        process.send_signal(signal.SIGHUP)
        self.assertEqual(process.wait(15), 0)
        log = (self.folder / 'first.log').read_text()
        self.assertIn('KEY False', log.split('KEY True')[1])
        self.assertNotIn('Traceback', log)


if __name__ == '__main__':
    unittest.main()
