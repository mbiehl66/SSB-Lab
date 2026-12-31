# Starts the installed application under the control of the Rust program: the
# Rust program holds the radio's serial port, and the application's own voice and
# digital transmitters key the radio through it. Nothing is written to the
# application's folder. Given to Python by app.rs.
import json, runpy, signal, sys, threading, time, _thread, urllib.error, urllib.request

PORT = int(sys.argv[1])
sys.path.insert(0, '')
from ssb.radio import flrig, ownership
from ssb.radio.ic7300 import civ
from ssb.support.router import ROUTER
from ssb.interface import routes as interface_routes  # registers the page

direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ask(path, body):
    request = urllib.request.Request('http://127.0.0.1:%d/native/rig/%s' % (PORT, path), json.dumps(body).encode(),
                                     {'Content-Type': 'application/json'})
    with direct.open(request, timeout=12) as answer:
        return json.loads(answer.read())


last_port = None
own_key = flrig.PTT.key


def key(self, on):
    global last_port
    try:
        answer = ask('key', {'on': bool(on)})
        last_port = answer.get('port')
        return bool(answer['ok'])
    except (OSError, ValueError, KeyError) as e:
        self.last_error = str(e)
        if on:
            return False
    # The Rust program has gone and with it the serial port: end the
    # transmission from here.
    try:
        if not last_port:
            civ.STARTED.clear()  # through rigctld or flrig, which still run
            return own_key(self, False)
        port = civ.CIV()
        if not port.open(last_port):
            return False
        try:
            return port.set_ptt(False)
        finally:
            port.close()
    except Exception as e:
        self.last_error = str(e)
        return False


def status(self):
    try:
        return ask('status', {})
    except (OSError, ValueError) as e:
        return {'available': False, 'host': 'rust', 'error': str(e)}


def set_vfo(self, hz):
    try:
        ask('set', {'hz': float(hz)})
        return True
    except (OSError, ValueError) as e:
        self.last_error = str(e)
        return False


flrig.PTT.key, flrig.PTT.status, flrig.PTT.set_vfo = key, status, set_vfo
flrig.ensure_flrig = lambda: None
ownership.startup = ownership.radio_watch = lambda: None
ownership.CIV.start = lambda path=None: False
civ.STARTED.set()  # nothing here may start flrig for the serial port


def only_through_program(page):
    def show(self, u):
        if self.headers.get('X-Radio-Host'):
            return page(self, u)
        # The application's own icon or address: show the page of the program.
        self.send_response(302)
        self.send_header('Location', 'http://127.0.0.1:%d/' % PORT)
        self.send_header('Content-Length', '0')
        self.end_headers()
    return show


for path in ('/', '/index.html'):
    ROUTER.gets[path] = only_through_program(ROUTER.gets[path])


def follow():
    """Ends the application when the program has ended, however it ended."""
    try:
        while sys.stdin.buffer.read(1):
            pass
    except (OSError, ValueError):
        pass
    time.sleep(1)  # Ctrl+C has already reached both
    from ssb import server
    if not server._shutdown_started.is_set():
        _thread.interrupt_main()


# Some shells start programs with this switched off, and follow() needs it.
signal.signal(signal.SIGINT, signal.default_int_handler)
threading.Thread(target=follow, daemon=True).start()
sys.argv = ['app.py']
runpy.run_path('app.py', run_name='__main__')
