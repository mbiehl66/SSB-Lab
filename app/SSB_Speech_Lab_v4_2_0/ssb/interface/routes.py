"""The served page, build identity, remote control and shutdown."""
from __future__ import annotations

import hashlib
import json
import sys
import time
from threading import Thread
from urllib.parse import parse_qs

from ssb import config
from ssb.audio.sources import RECORDER
from ssb.interface import monitor  # registers /api/monitor/*
from ssb.interface.bridge import BRIDGE, host_claim, host_free, host_touch
from ssb.server import lan
from ssb.server.state import SERVERS
from ssb.suppression.cf.job import JOB
from ssb.suppression.neural import sessions as neural_sessions
from ssb.suppression.neural.neural_stream import installed_models
from ssb.support.router import ROUTER
from ssb.server.lifecycle import ACTIVITY


def _page_bytes():
    page = (config.INTERFACE_DIR / 'interface.html').read_bytes()
    return page.replace(b'__UI_BUILD__', str(config.ui_build()).encode())


@ROUTER.get('/')
def index(self, u):
    page = _page_bytes()
    if self._is_local():
        return self._send_text(page, 'text/html; charset=utf-8')
    if not self._key_ok(u):
        return self._send_key_page()
    return self._send_html_with_cookie(page)


@ROUTER.get('/index.html')
def index_alias(self, u):
    return index(self, u)


@ROUTER.get('/tls-cert.crt')
def tls_cert(self, u):
    if not config.TLS_ENABLED:
        raise ValueError('This instance is not using TLS')
    cert = (config.USER_DATA / 'tls-cert.pem').read_bytes()
    self.send_response(200)
    self.send_header('Content-Type', 'application/x-x509-ca-cert')
    self.send_header('Content-Length', str(len(cert)))
    self.send_header('Content-Disposition', 'attachment; filename="ssb-lab.crt"')
    self.end_headers()
    return self.wfile.write(cert)


@ROUTER.post('/api/app/heartbeat')
def app_heartbeat(self, u):
    obj = self._read_json()
    active = bool(obj.get('active'))
    ACTIVITY.touch(active)
    # Heartbeats release the microphone when the browser is unfocused; the
    # inactivity watchdog terminates the app after ten minutes without focus.
    if not active:
        from ssb.audio.voice import VOICE
        VOICE.stop()
    return self._respond_json({'ok': True, 'active': active})


@ROUTER.get('/api/app/timeout')
def app_timeout_get(self, u):
    return self._respond_json({'minutes': ACTIVITY.timeout_minutes(), 'active': ACTIVITY.active})


@ROUTER.post('/api/app/timeout')
def app_timeout_post(self, u):
    if not self._is_local():
        raise PermissionError('Only the local window can change auto-off')
    obj = self._read_json()
    try:
        minutes = float(obj.get('minutes'))
    except (TypeError, ValueError):
        raise ValueError('Auto-off must be a number of minutes')
    if not 1 <= minutes <= 1440:
        raise ValueError('Auto-off must be between 1 and 1440 minutes')
    ACTIVITY.set_timeout(minutes * 60)
    config.save_settings({'auto_off_minutes': minutes})
    return self._respond_json({'minutes': ACTIVITY.timeout_minutes()})


@ROUTER.get('/api/client-error')
def client_error_get(self, u):
    obj = self._read_json()
    print('[CLIENT ERROR]', json.dumps(obj)[:1200], flush=True)
    return self._respond_json({'logged': True})


@ROUTER.post('/api/client-error')
def client_error_post(self, u):
    return client_error_get(self, u)


@ROUTER.get('/api/version')
def version(self, u):
    """Fingerprint every source and served asset, so a stale page is visible."""
    hashes = {}
    files = [config.APP_DIR / 'app.py', config.APP_DIR / 'build_worklets.py']
    app = config.APP_DIR
    for path in sorted((app / 'ssb').rglob('*')):
        if path.is_file() and (path.suffix in ('.py', '.html', '.js', '.css') or 'models' in path.parts):
            files.append(path)
    files.extend(path for path in ROUTER.asset_paths().values() if path.is_file())
    for path in files:
        try:
            rel = str(path.relative_to(app))
            hashes[rel] = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        except OSError:
            continue
    return self._respond_json({'version': '4.5.13', 'app_directory': str(app),
                               'python': sys.executable, 'asset_hashes': hashes,
                               **lan.state(), 'ui_build': config.ui_build()})


@ROUTER.post('/api/lan/start')
def lan_start(self, u):
    """Open the LAN listener from the local window, once, on the fixed port."""
    if not self._is_local():
        raise PermissionError('Only the local window can enable network access')
    from ssb.server import start_network_listener
    start_network_listener(tls=True)
    return self._respond_json(lan.state())


@ROUTER.post('/api/lan/stop')
def lan_stop(self, u):
    """Close the LAN listener; the local window keeps running."""
    if not self._is_local():
        raise PermissionError('Only the local window can disable network access')
    from ssb.server import stop_network_listener
    stop_network_listener()
    return self._respond_json(lan.state())


@ROUTER.get('/api/capabilities')
def capabilities(self, u):
    engines = installed_models()
    return self._respond_json({'engines': engines,
                               'neural_ready': any(v['installed'] for v in engines.values()),
                               'neural_mode': 'live_streaming', 'python': sys.executable})


@ROUTER.get('/api/status')
def status(self, u):
    with JOB.lock:
        data = {'selected': str(JOB.selected) if JOB.selected else '',
                'busy': JOB.busy, 'status': JOB.status, 'error': JOB.error,
                'result': JOB.result}
    data['recording'] = RECORDER.status()
    data['data_dir'] = str(config.USER_DATA)
    return self._respond_json(data)


@ROUTER.get('/api/remote/state')
def remote_state(self, u):
    snap = BRIDGE.snapshot()
    snap['host_connected'] = not host_free()
    snap['ui_build'] = config.ui_build()
    return self._respond_json(snap)


@ROUTER.get('/api/remote/host')
def remote_host_get(self, u):
    return self._respond_json({'free': host_free()})


@ROUTER.post('/api/remote/host')
def remote_host_post(self, u):
    if not self._is_local():
        raise PermissionError('Only a localhost page can claim the host role')
    obj = self._read_json()
    host_id = str(obj.get('id', ''))
    if str(obj.get('build', '')) != str(config.ui_build()):
        return self._respond_json({'owner': False, 'stale': True})
    return self._respond_json({'owner': bool(host_id) and host_claim(host_id, force=bool(obj.get('force')))})


@ROUTER.post('/api/remote/state')
def remote_state_post(self, u):
    if not self._is_local():
        raise PermissionError('Only the host browser may publish interface state')
    obj = self._read_json()
    host_id = str(obj.get('id', ''))
    if str(obj.get('build', '')) != str(config.ui_build()):
        return self._respond_json({'ok': False, 'owner': False, 'stale': True})
    if not host_touch(host_id) and not (not host_id and host_free()):
        return self._respond_json({'ok': False, 'owner': False})
    BRIDGE.publish(obj)
    return self._respond_json({'ok': True, 'owner': True})


@ROUTER.get('/api/remote/commands')
def remote_commands(self, u):
    if not self._is_local():
        raise PermissionError('Only the host browser may collect remote commands')
    q = parse_qs(u.query)
    host_id = q.get('id', [''])[0]
    if q.get('build', [''])[0] != str(config.ui_build()):
        _, seq = BRIDGE.commands_since(0)
        return self._respond_json({'commands': [], 'seq': seq, 'owner': False, 'stale': True})
    # A page loaded before the lease existed has no id; let it serve only while
    # no leased owner is active.
    if not host_touch(host_id) and not (not host_id and host_free()):
        _, seq = BRIDGE.commands_since(0)
        return self._respond_json({'commands': [], 'seq': seq, 'owner': False})
    since = int(q.get('since', ['0'])[0] or 0)
    if q.get('wait', [''])[0] in ('1', 'true'):
        # Long-poll: deliver instantly even when the host tab's JavaScript
        # timers are throttled in the background.
        deadline = time.monotonic() + 5.0
        with BRIDGE.cond:
            while BRIDGE.cmd_seq <= since and time.monotonic() < deadline:
                BRIDGE.cond.wait(0.5)
    cmds, seq = BRIDGE.commands_since(since)
    return self._respond_json({'commands': cmds, 'seq': seq, 'owner': True})


@ROUTER.post('/api/remote/command')
def remote_command(self, u):
    obj = self._read_json()
    seq = BRIDGE.command(obj)
    return self._respond_json({'queued': True, 'seq': seq})


@ROUTER.post('/api/quit')
def quit_app(self, u):
    neural_sessions.close_all()
    if RECORDER.status()['active']:
        RECORDER.stop()
    self._respond_json({'stopped': True})
    for srv in SERVERS:
        Thread(target=srv.shutdown, daemon=True).start()


# Experimental automatic receive policy and host bridge.
ROUTER.asset('/adaptive_rx.js', config.INTERFACE_DIR / 'adaptive_rx.js')
ROUTER.asset('/adaptive_rx_bridge.js', config.INTERFACE_DIR / 'adaptive_rx_bridge.js')

ROUTER.asset('/snr_meter.js', config.INTERFACE_DIR / 'snr_meter.js')
ROUTER.asset('/snr_meter_bridge.js', config.INTERFACE_DIR / 'snr_meter_bridge.js')

ROUTER.asset('/raw_snr_spectrum.js', config.INTERFACE_DIR / 'raw_snr_spectrum.js')
ROUTER.asset('/raw_snr_vad_bridge.js', config.INTERFACE_DIR / 'raw_snr_vad_bridge.js')
ROUTER.asset('/raw_snr_vad_worklet.js', config.WORKLET_DIR / 'raw_snr_vad_worklet.js')

ROUTER.asset('/output_contrast_meter.js', config.INTERFACE_DIR / 'output_contrast_meter.js')
ROUTER.asset('/output_contrast_bridge.js', config.INTERFACE_DIR / 'output_contrast_bridge.js')

ROUTER.asset('/cf_output_snr_bridge.js', config.INTERFACE_DIR / 'cf_output_snr_bridge.js')
