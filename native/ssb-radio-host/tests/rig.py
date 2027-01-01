"""Radio control of the program, against a simulated IC-7300, rigctld and flrig.

The same requests go to the application's own radio modules and to the program.
Answers and CI-V commands must be the same. Then: safe transmit, reconnection,
settings and the end of both programs. The application is a stand-in that uses
the real radio modules, so nothing has to be installed.

Needs the program (cargo build --release) and Linux or macOS.
Run with: python3 tests/rig.py
"""
import faulthandler, http.client, json, os, pty, select, shutil, signal, stat, subprocess, sys, tempfile, threading, time, tty, unittest
from pathlib import Path
from xmlrpc.server import SimpleXMLRPCServer

HERE = Path(__file__).resolve().parent
APP = HERE.parents[2] / 'app/SSB_Speech_Lab_v4_2_0'
PROGRAM = HERE.parent / 'target/release/ssb-radio-host'
PORT, APP_PORT = 50152, 50153
FOLDER = Path(tempfile.mkdtemp(prefix='ssb-rig-'))
os.environ.update(SSB_LAB_DATA_DIR=str(FOLDER / 'data'), SSB_LAB_CAPTURE_DIR=str(FOLDER / 'data'), SSB_LAB_PORT=str(APP_PORT))


class Radio:
    """An IC-7300 on a pseudo serial port."""

    def __init__(self, link):
        self.link = link
        self.settings = {(0x14, 0x0A): b'\x01\x28', (0x14, 0x02): b'\x02\x55', (0x14, 0x0B): b'\x01\x28', (0x14, 0x0E): b'\x00\x51',
                         (0x16, 0x02): b'\x01', (0x16, 0x44): b'\x00', (0x1C, 0x00): b'\x00', (0x1C, 0x01): b'\x00',
                         (0x15, 0x02): b'\x01\x32', (0x15, 0x12): b'\x00\x64', (0x15, 0x13): b'\x00\x45', (0x15, 0x14): b'\x01\x77'}
        self.vfo, self.mode, self.att = bytes.fromhex('0040071400'), b'\x01\x01', b'\x00'
        self.span, self.scope, self.log = bytes.fromhex('0050000000'), [0, 0], []
        self.silent = self.refuse = False
        self.plug()

    def plug(self):
        self.master, slave = pty.openpty()
        tty.setraw(slave)
        os.set_blocking(self.master, False)  # nobody may be reading
        self.link.unlink(missing_ok=True)
        self.link.symlink_to(os.ttyname(slave))
        self.slave = slave
        self.running = True
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def unplug(self):
        self.running = False
        self.thread.join()
        self.link.unlink()
        os.close(self.slave)
        os.close(self.master)

    def send(self, data):
        try:
            os.write(self.master, b'\xfe\xfe\xe0\x94' + data + b'\xfd')
        except OSError:
            pass

    def run(self):
        held, sweep = b'', 0
        while self.running:
            if select.select([self.master], [], [], .02)[0]:
                try:
                    held += os.read(self.master, 4096)
                except OSError:
                    time.sleep(.02)  # nobody has the port open
            while b'\xfd' in held:
                frame, held = held.split(b'\xfd', 1)
                if frame.startswith(b'\xfe\xfe\x94\xe0'):
                    self.answer(frame[4:])
            if all(self.scope) and time.monotonic() > sweep:
                sweep = time.monotonic() + .1
                levels = bytes(i % 160 for i in range(475))
                self.send(b'\x27\x00\x00\x01\x11\x00' + self.vfo + b'\x00\x50\x02\x00\x00\x00')
                for part in range(2, 12):
                    number = part // 10 * 16 + part % 10
                    self.send(bytes([0x27, 0, 0, number, 0x11]) + levels[(part - 2) * 50:(part - 1) * 50])

    def answer(self, c):
        self.log.append(c.hex(' '))
        ok = lambda: None if self.silent else self.send(b'\xfa' if self.refuse else b'\xfb')
        key, data = (c[0], c[1] if len(c) > 1 else None), c[2:]
        if c[0] == 0x25:
            if not data:
                return self.send(c + self.vfo)
            if not self.refuse:
                self.vfo = data
        elif c[0] == 0x04:
            return self.send(c + self.mode)
        elif c[0] == 0x06:
            if not self.refuse:
                self.mode = c[1:]
        elif c[0] == 0x11:
            if len(c) == 1:
                return self.send(c + self.att)
            self.att = c[1:]
        elif key == (0x27, 0x15):
            if len(data) == 1:
                return self.send(c + self.span)
            self.span = data[1:]
        elif key in ((0x27, 0x10), (0x27, 0x11)):
            self.scope[c[1] - 0x10] = data[0]
        elif key in self.settings:
            if not data:
                return self.send(c + self.settings[key])
            if not self.refuse:
                self.settings[key] = data
        ok()

    @property
    def on_air(self):
        return self.settings[(0x1C, 0x00)] == b'\x01'


RIGCTLD = '''#!%s
import socketserver, sys
state = {'f': '7074000', 'm': 'LSB\\n2400', 'l RFPOWER': '0.5', 'l SWR': '1.234', 'l STRENGTH': '-12', 'u TUNER': '0', 'T': '0'}
class Talk(socketserver.StreamRequestHandler):
    def handle(self):
        for line in self.rfile:
            c = line.decode().strip(); name, _, rest = c.partition(' ')
            open(%r, 'a').write(c + '\\n')
            if c in state: out = state[c]
            elif name == 'F': state['f'] = rest; out = 'RPRT 0'
            elif name == 'M' and rest.startswith('BAD'): out = 'RPRT -1'
            elif name == 'M': state['m'] = rest.replace(' 0', '\\n0'); out = 'RPRT 0'
            elif name in 'LU': state[name.lower() + ' ' + rest.split()[0]] = rest.split()[1]; out = 'RPRT 0'
            else: out = 'RPRT 0'
            self.wfile.write((out + '\\n').encode())
socketserver.ThreadingTCPServer.allow_reuse_address = True
socketserver.ThreadingTCPServer(('127.0.0.1', int(sys.argv[sys.argv.index('-t') + 1])), Talk).serve_forever()
'''

STAND_IN = '''
import json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from ssb import server
from ssb.radio import flrig
from ssb.support.router import ROUTER
import ssb.interface.routes
class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def log_message(self, *a): pass
    def reply(self, v, kind='application/json'):
        b = v if isinstance(v, bytes) else json.dumps(v).encode()
        self.send_response(200); self.send_header('Content-Type', kind); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/api/version': return self.reply({'app_directory': os.getcwd()})
        if path in ROUTER.gets: return ROUTER.gets[path](self, urlparse(self.path))
        self.reply({'path': path})
    def do_POST(self):
        path = urlparse(self.path).path
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or '{}')
        if path == '/api/voice/ptt': return self.reply({'ok': flrig.FLRIG.key(body['on'])})
        if path == '/api/voice/stop': return self.reply({'ok': flrig.FLRIG.key(False)})
        if path == '/api/digital/status': return self.reply(flrig.FLRIG.status())
        self.reply({'path': path})
class Server(ThreadingHTTPServer):
    def server_bind(self):  # without the look-up of the computer's name, which is slow on some Macs
        import socketserver
        socketserver.TCPServer.server_bind(self); self.server_name, self.server_port = self.server_address
httpd = Server(('127.0.0.1', int(os.environ['SSB_LAB_PORT'])), Handler)
httpd.daemon_threads = True
try: httpd.serve_forever(.1)
except KeyboardInterrupt: pass
server._shutdown_started.set()
flrig.FLRIG.key(False)
open('ended', 'w').close()
os._exit(0)
'''


def install():
    """The application's folder, as the Manager makes it, but small."""
    app = FOLDER / 'receiver'
    (app / '.venv/bin').mkdir(parents=True)
    (app / '.venv/bin/python').symlink_to(sys.executable)
    for name in ('ssb/radio', 'ssb/support', 'hamlib/profiles'):
        shutil.copytree(APP / name, app / name)
    for name in ('VERSION', 'ssb/config.py', 'ssb/__init__.py'):
        shutil.copy(APP / name, app / name)
    for name, text in {'ssb/server/__init__.py': 'import threading\n_shutdown_started = threading.Event()\n', 'ssb/interface/__init__.py': '', 'app.py': STAND_IN,
                       'ssb/interface/routes.py': "from ssb.support.router import ROUTER\nROUTER.get('/')(lambda self, u: self.reply(b'<html><script>let live={};</script></html>', 'text/html'))\nROUTER.get('/index.html')(ROUTER.gets['/'])\n"}.items():
        (app / name).parent.mkdir(exist_ok=True)
        (app / name).write_text(text)
    rigctld = app / 'hamlib/bin/rigctld'
    rigctld.parent.mkdir()
    rigctld.write_text(RIGCTLD % (sys.executable, str(FOLDER / 'rigctld-commands')))
    rigctld.chmod(rigctld.stat().st_mode | stat.S_IXUSR)
    return app


def ask(path, body=None, port=PORT, headers=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=20)
    c.request('GET' if body is None else 'POST', path, None if body is None else json.dumps(body), headers or {})
    r = c.getresponse()
    text = r.read()
    c.close()
    return r.status, json.loads(text) if 'json' in (r.getheader('Content-Type') or '') else (r.getheader('Location') or text.decode())


def until(condition, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(.05)
    return False


class Host:
    def __init__(self, app):
        (app / 'ended').unlink(missing_ok=True)
        self.output = FOLDER / 'output'
        self.process = subprocess.Popen([str(PROGRAM), '--app', str(app), '--port', str(PORT)], stdout=self.output.open('w'), stderr=subprocess.STDOUT,
                                        env={**os.environ, 'SSB_LAB_CIV_PORT': str(FOLDER / 'port'), 'SSB_LAB_NO_BROWSER': '1'}, start_new_session=True)
        if not until(lambda: 'Close this window' in self.output.read_text() or self.process.poll() is not None, 40) or self.process.poll() is not None:
            self.process.kill()
            log = FOLDER / 'data/radio-host-application.log'
            raise AssertionError(self.output.read_text() + '\nApplication:\n' + (log.read_text() if log.exists() else 'no messages'))

    def stop(self, how=signal.SIGTERM):
        self.process.send_signal(how)
        return self.process.wait(20)


REQUESTS = [
    ('/api/rig',), ('/api/radio/owner',), ('/api/rig/mode',), ('/api/rig/meter',), ('/api/rig/rx-controls',), ('/api/rig/tx-controls',), ('/api/rig/swr',),
    ('/api/rig/set', {'hz': 7123456.7}), ('/api/rig',), ('/api/rig/set', {'hz': 5}), ('/api/rig/set', {}),
    ('/api/rig/mode', {'mode': 'LSB'}), ('/api/rig/mode',), ('/api/rig/mode', {'mode': 'cw-r', 'filter': 9}), ('/api/rig/mode', {'mode': 'xyz'}),
    *[('/api/rig/power', {'percent': p}) for p in (0, 33, '50', 100, 250)], ('/api/rig/power', {'percent': 'x'}),
    ('/api/rig/tuner', {'on': False}), ('/api/rig/tuner', {'on': True, 'start': False}), ('/api/rig/tuner', {'on': True}), ('/api/rig',),
    *[('/api/rig/rx-controls', {'name': 'gain_mode', 'value': v}) for v in ('pre1', 'pre2', 'att', 'off', 'no')],
    *[('/api/rig/rx-controls', {'name': n, 'value': v}) for n, v in (('rf_gain', 128), ('rf_gain', 255), ('rf_gain', 256), ('att', True), ('preamp', 2), ('att', 1), ('x', 1))],
    *[('/api/rig/tx-controls', {'name': n, 'value': v}) for n, v in (('mic_gain', 37), ('mic_gain', 101), ('comp_level', 7), ('comp_on', True), ('comp_on', 1))],
    ('/api/scope/window', {'lo': 28000000, 'hi': 28350000, 'edge': 2}), ('/api/scope/window', {'lo': 5, 'hi': 1}), ('/api/scope/window', {'auto': True}),
    ('/api/rig/ensure', {}), ('/api/radio/owner', {'owner': 'other'}), ('/api/scope',),
]


class Application:
    """The application's own route functions, without its server."""

    def __init__(self, app):
        sys.path.insert(0, str(app))
        from ssb.radio import flrig, ownership, routes  # noqa: F401
        from ssb.support.router import ROUTER
        self.router, self.civ, self.flrig = ROUTER, ownership.CIV, flrig

    def ask(self, path, body=None):
        out = []

        class Request:
            _read_json = staticmethod(lambda: body)
            _respond_json = staticmethod(out.append)
        try:
            (self.router.gets if body is None else self.router.posts)[path](Request, None)
            return 200, json.loads(json.dumps(out[0]))
        except Exception as e:
            return 400, {'error': str(e)}


class RigTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = install()
        cls.old = Application(cls.app)

    def setUp(self):
        self.host = None
        (FOLDER / 'data/settings.json').unlink(missing_ok=True)
        self.radio = Radio(FOLDER / 'port')

    def tearDown(self):
        if self.host and self.host.process.poll() is None:
            self.host.stop()
        if self.radio.running:
            self.radio.unplug()

    def both(self, prepare, requests):
        """Answers and commands of the application, then of the program."""
        results = []
        for new in (False, True):
            self.radio.unplug()
            self.radio = Radio(FOLDER / 'port')
            if new:
                self.host = Host(self.app)
            else:
                self.assertTrue(self.old.civ.start(str(FOLDER / 'port')))
            run = ask if new else self.old.ask
            self.assertTrue(until(lambda: run('/api/scope')[1]['available']))
            prepare(self.radio)
            answers = []
            for r in requests:
                status, v = run(*r)
                for name in ('updated', 'port'):
                    v.pop(name, None)
                answers.append((r, status, v))
            # The frequency is also asked for at regular times.
            commands = [c for c in self.radio.log if c != '25 00']
            results.append((answers, commands))
            if new:
                self.assertEqual(self.host.stop(), 0)
            else:
                self.old.civ.close()
        (old, old_commands), (new, new_commands) = results
        for a, b in zip(old, new):
            self.assertEqual(a, b)
        self.assertEqual(old_commands, new_commands)

    def test_same_as_the_application(self):
        self.both(lambda radio: None, REQUESTS)

    def test_same_while_transmitting_and_without_confirmation(self):
        def prepare(radio):
            radio.settings[(0x1C, 0x00)] = b'\x01'
            radio.silent = True
        self.both(prepare, [('/api/rig/meter',), ('/api/rig/swr',), ('/api/rig/set', {'hz': 14200000}), ('/api/rig/mode', {'mode': 'usb'}), ('/api/rig/power', {'percent': 20}), ('/api/rig/rx-controls', {'name': 'preamp', 'value': 1})])

    def test_same_when_the_radio_refuses(self):
        self.both(lambda radio: setattr(radio, 'refuse', True), [('/api/rig/set', {'hz': 14200000}), ('/api/rig/mode', {'mode': 'am'}), ('/api/rig/power', {'percent': 80}), ('/api/rig/tx-controls', {'name': 'comp_on', 'value': True}), ('/api/scope/window', {'lo': 14000000, 'hi': 14350000})])

    def test_many_pages_ask_the_radio_once(self):
        self.host = Host(self.app)
        self.radio.log.clear()
        threads = [threading.Thread(target=ask, args=('/api/rig/meter',)) for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertLessEqual(self.radio.log.count('15 02'), 2)

    def test_transmit_ends_safely(self):
        self.host = Host(self.app)
        self.assertEqual(ask('/api/digital/status', {})[1]['host'], 'ci-v')
        self.assertTrue(ask('/api/voice/ptt', {'on': True})[1]['ok'])
        self.assertTrue(self.radio.on_air)
        self.assertTrue(ask('/api/voice/ptt', {'on': False})[1]['ok'])
        self.assertFalse(self.radio.on_air)
        # Ctrl+C or a closed Terminal while transmitting.
        ask('/api/voice/ptt', {'on': True})
        self.assertEqual(self.host.stop(signal.SIGHUP), 0)
        self.assertFalse(self.radio.on_air)
        self.assertTrue((self.app / 'ended').exists())
        # The program is killed: the application ends the transmission.
        self.host = Host(self.app)
        ask('/api/voice/ptt', {'on': True})
        self.assertTrue(self.radio.on_air)
        self.host.stop(signal.SIGKILL)
        self.assertTrue(until(lambda: (self.app / 'ended').exists()))
        self.assertFalse(self.radio.on_air)
        # The application is killed: the program ends the transmission.
        self.host = Host(self.app)
        ask('/api/voice/ptt', {'on': True})
        self.assertTrue(self.radio.on_air)
        subprocess.run(['pkill', '-9', '-P', str(self.host.process.pid)], check=True)
        self.assertTrue(until(lambda: not self.radio.on_air))

    def test_unplugged_radio_comes_back(self):
        self.host = Host(self.app)
        ask('/api/voice/ptt', {'on': True})
        self.radio.unplug()
        self.assertTrue(until(lambda: ask('/api/rig')[1]['source'] != 'ci-v'))
        self.radio.plug()  # still transmitting
        self.assertTrue(until(lambda: ask('/api/rig')[1]['source'] == 'ci-v'))
        self.assertTrue(until(lambda: not self.radio.on_air))

    def test_hamlib(self):
        for new in (False, True):
            if new:
                old = answers
                (FOLDER / 'data/settings.json').unlink()
                self.host = Host(self.app)
            run = ask if new else self.old.ask
            answers = [run(*r) for r in [('/api/radio/owner', {'owner': 'kx3', 'device': '/dev/kx3'}), ('/api/rig',), ('/api/rig/meter',), ('/api/rig/mode',), ('/api/rig/set', {'hz': 7100000}), ('/api/rig',),
                                         ('/api/rig/mode', {'mode': 'usb'}), ('/api/rig/mode',), ('/api/rig/mode', {'mode': 'bad'}), ('/api/rig/power', {'percent': 70}), ('/api/rig/tuner', {'on': True}), ('/api/rig/rx-controls',), ('/api/radio/hamlib',)]]
            if not new:
                from ssb.radio import hamlib
                self.assertTrue(self.old.flrig.FLRIG.key(True))
                hamlib.HAMLIB.stop()
        for a, b in zip(old, answers):
            if a[0] == 200:
                self.assertEqual(a, b)
            else:
                self.assertEqual((a[0], a[1]['error'][:35]), (b[0], b[1]['error'][:35]))
        self.assertTrue(ask('/api/voice/ptt', {'on': True})[1]['ok'])
        self.assertEqual((FOLDER / 'rigctld-commands').read_text().split('\n')[-2], 'T 1')
        self.assertEqual(json.loads((FOLDER / 'data/settings.json').read_text())['hamlib_device'], '/dev/kx3')
        self.host.stop()
        self.assertIn('T 0', (FOLDER / 'rigctld-commands').read_text().split('\n')[-3:])

    def test_flrig(self):
        calls, server = [], SimpleXMLRPCServer(('127.0.0.1', 12345), logRequests=False, allow_none=True)
        values = {'get_info': 'R:FT-891', 'get_vfo': '7050000', 'get_power': 40, 'get_tuner': 0, 'get_swr': 1.456, 'get_mode': 'LSB', 'get_Sunits': 'S7'}
        for name in [*values, 'set_vfo', 'set_mode', 'set_ptt', 'set_power', 'set_tuner']:
            server.register_function(lambda *a, name=name: calls.append((name, *a)) or values.get(name, 0), 'rig.' + name)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            self.radio.unplug()
            (FOLDER / 'data').mkdir(exist_ok=True)
            requests = [('/api/rig',), ('/api/rig/meter',), ('/api/rig/mode',), ('/api/rig/set', {'hz': 7060000}), ('/api/rig/mode', {'mode': 'usb'}), ('/api/rig/power', {'percent': 30}), ('/api/rig/tuner', {'on': True}), ('/api/radio/owner',), ('/api/scope/window', {'auto': True})]
            (FOLDER / 'data/settings.json').write_text('{"radio_owner": "flrig"}')
            old = [self.old.ask(*r) for r in requests]
            old_calls = [c for c in calls if c[0].startswith('set')]
            calls.clear()
            self.host = Host(self.app)
            self.assertEqual(old, [ask(*r) for r in requests])
            self.assertEqual(old_calls, [c for c in calls if c[0].startswith('set')])
            ask('/api/voice/ptt', {'on': True})
            ask('/api/voice/ptt', {'on': False})
            self.assertEqual([c for c in calls if c[0] == 'set_ptt'], [('set_ptt', 1), ('set_ptt', 0)])
        finally:
            server.shutdown()
            server.server_close()

    def test_settings_and_the_application_page(self):
        self.host = Host(self.app)
        self.assertEqual(ask('/', port=APP_PORT)[1], f'http://127.0.0.1:{PORT}/')
        self.assertEqual(ask('/native/settings', {'ssb_x': '1</script>\u2028', 'ssbGone': None})[0], 200)
        for wrong in ({'other': 'x'}, {'ssb': 1}, [1]):
            self.assertEqual(ask('/native/settings', wrong)[0], 400)
        page = ask('/')[1]
        self.assertIn('"ssb_x":"1\\u003c/script>\\u2028"', page)
        self.assertIn('"ssbGone":null', page)
        self.assertEqual(ask('/native/rig/key', {'on': True}, headers={'Host': 'elsewhere.example'})[0], 403)


if __name__ == '__main__':
    faulthandler.dump_traceback_later(240, exit=True)
    try:
        unittest.main(verbosity=2, warnings='ignore')
    finally:
        shutil.rmtree(FOLDER, ignore_errors=True)
