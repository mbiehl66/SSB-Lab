"""The served page, build identity, processing status and shutdown."""
from __future__ import annotations

import hashlib
import sys
from threading import Thread

from ssb import config
from ssb.audio.sources import RECORDER
from ssb.suppression.cf.job import JOB
from ssb.suppression.neural import sessions as neural_sessions
from ssb.suppression.neural.neural_stream import installed_models
from ssb.support.router import ROUTER


@ROUTER.get('/')
def index(self, u):
    return self._send_text((config.INTERFACE_DIR / 'interface.html').read_bytes(),
                           'text/html; charset=utf-8')


@ROUTER.get('/index.html')
def index_alias(self, u):
    return index(self, u)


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
    return self._respond_json({'version': '4.2.4', 'app_directory': str(app),
                               'python': sys.executable, 'asset_hashes': hashes})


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


@ROUTER.post('/api/quit')
def quit_app(self, u):
    neural_sessions.close_all()
    if RECORDER.status()['active']:
        RECORDER.stop()
    self._respond_json({'stopped': True})
    Thread(target=self.server.shutdown, daemon=True).start()
