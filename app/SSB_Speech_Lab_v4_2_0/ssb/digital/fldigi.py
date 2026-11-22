"""XML-RPC adapter to fldigi's receiving text buffer."""
from __future__ import annotations
import xmlrpc.client

class FldigiAdapter:
    """Read decoded text from a running fldigi over its XML-RPC interface."""

    def __init__(self, host='127.0.0.1', port=7362):
        self.url = f'http://{host}:{int(port)}/RPC2'
        self.last_error = ''
        self._seen = 0

    def _client(self):
        return xmlrpc.client.ServerProxy(self.url, allow_none=True)

    def status(self):
        try:
            v = self._client().fldigi.version()
            mode = ''
            try:
                mode = str(self._client().modem.get_name())
            except Exception:
                pass
            return {'available': True, 'version': str(v), 'mode': mode, 'url': self.url}
        except Exception as e:
            self.last_error = str(e)
            return {'available': False, 'error': str(e), 'url': self.url}

    def set_mode(self, name):
        # The operator selects the mode in fldigi. Issuing set_by_name has
        # crashed recent fldigi builds, so never drive it from here.
        return

    def read(self):
        try:
            n = int(self._client().text.get_rx_length())
            if n <= 0:
                return ''
            if n < self._seen:
                self._seen = 0
            take = n - self._seen
            if take <= 0:
                return ''
            raw = self._client().text.get_rx(self._seen, take)
            self._seen = n
            if isinstance(raw, xmlrpc.client.Binary):
                raw = raw.data
            if isinstance(raw, bytes):
                raw = raw.decode('utf-8', 'replace')
            return str(raw or '')
        except Exception as e:
            self.last_error = str(e)
            return ''


FLDIGI = FldigiAdapter()
