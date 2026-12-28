"""LAN access rules: only real loopback connections may skip the access key."""
import http.client
import importlib
from pathlib import Path
import sys
import threading
import types
import unittest
from unittest import mock

APP = Path(__file__).resolve().parents[1] / 'app/SSB_Speech_Lab_v4_2_0'
KEY = 'test-access-key'
LAN_IP = '192.168.1.50'


def load_transport():
    """Load the transport without ssb.server's audio and radio dependencies."""
    package = types.ModuleType('ssb.server')
    package.__path__ = [str(APP / 'ssb/server')]
    with mock.patch.dict(sys.modules, {'ssb.server': package}), \
            mock.patch.object(sys, 'path', [str(APP), *sys.path]):
        return importlib.import_module('ssb.server.http')


transport = load_transport()


class LanAccessTest(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def ptt(handler, u):
            self.calls.append(handler.client_address[0])
            handler._respond_json({'local': handler._is_local()})

        for patch in (mock.patch.object(transport.lan, 'ACCESS_KEY', KEY),
                      mock.patch.dict(transport.ROUTER.posts, {'/api/voice/ptt': ptt})):
            patch.start()
            self.addCleanup(patch.stop)
        transport.set_logging(False)
        self.addCleanup(transport.set_logging, True)

    def post(self, peer, host, path='/api/voice/ptt', headers=None):
        class Handler(transport.Handler):
            def setup(self):
                self.client_address = (peer, 40000)
                super().setup()

        server = transport.Server(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01},
                         daemon=True).start()
        connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
        try:
            connection.putrequest('POST', path, skip_host=True)
            if host is not None:
                connection.putheader('Host', host)
            for name, value in {'Content-Length': '0', **(headers or {})}.items():
                connection.putheader(name, value)
            connection.endheaders()
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()
            server.shutdown()
            server.server_close()

    def test_host_computer_needs_no_key(self):
        for host in ('127.0.0.1:50029', 'localhost:50029'):
            with self.subTest(host=host):
                status, body = self.post('127.0.0.1', host)
                self.assertEqual(status, 200)
                self.assertIn(b'true', body)

    def test_lan_device_with_key_or_cookie_is_accepted_as_remote(self):
        host = '192.168.1.10:50030'
        for path, headers in ((f'/api/voice/ptt?key={KEY}', {}),
                              ('/api/voice/ptt', {'Cookie': f'ssbkey={KEY}'})):
            with self.subTest(path=path):
                status, body = self.post(LAN_IP, host, path, headers)
                self.assertEqual(status, 200)
                self.assertIn(b'false', body)

    def test_lan_device_without_key_is_refused(self):
        self.assertEqual(self.post(LAN_IP, '192.168.1.10:50030')[0], 403)
        self.assertEqual(self.calls, [])

    def test_lan_device_cannot_claim_to_be_local(self):
        for host in ('localhost', '127.0.0.1:50030', '[::1]:50030', '', None):
            with self.subTest(host=host):
                self.assertEqual(self.post(LAN_IP, host)[0], 403)
        self.assertEqual(self.calls, [])

    def test_foreign_host_name_on_loopback_is_refused(self):
        self.assertEqual(self.post('127.0.0.1', 'rebind.example:50029')[0], 403)
        self.assertEqual(self.calls, [])


if __name__ == '__main__':
    unittest.main()
