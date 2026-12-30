"""The host page learns at once whether a remote page is open or listening."""
import sys
import threading
import time
import unittest
from unittest import mock
from urllib.parse import urlparse

# Loading the routes lists the sound devices; a test computer may have none.
_real = sys.modules.get('sounddevice')
sys.modules['sounddevice'] = mock.MagicMock(query_devices=lambda *a, **k: [])
try:
    from ssb import config
    from ssb.interface import monitor, routes
    from ssb.interface.bridge import BRIDGE, host_claim
finally:
    if _real is None:
        del sys.modules['sounddevice']
    else:
        sys.modules['sounddevice'] = _real


class FakeRequest:
    def _is_local(self):
        return True

    def _respond_json(self, data, status=200):
        self.data = data


def commands(query):
    request = FakeRequest()
    routes.remote_commands(request, urlparse('/api/remote/commands?id=host&build='
                                             f'{config.ui_build()}&since={BRIDGE.cmd_seq}{query}'))
    return request.data


class RemoteDemandTest(unittest.TestCase):
    def setUp(self):
        BRIDGE.viewed_at = None
        monitor.MONITOR.listeners = 0
        self.assertTrue(host_claim('host', force=True))

    def test_reports_demand_and_answers_at_once_when_it_differs(self):
        self.assertEqual((commands('')['watching'], commands('')['listening']), (False, False))
        monitor.MONITOR.listeners = 1
        start = time.monotonic()
        self.assertTrue(commands('&wait=1&watching=0&listening=0')['listening'])
        self.assertLess(time.monotonic() - start, .5)

    def test_opening_a_remote_page_wakes_the_waiting_host(self):
        result = {}
        waiting = threading.Thread(target=lambda: result.update(commands('&wait=1&watching=0&listening=0')))
        start = time.monotonic()
        waiting.start()
        time.sleep(.1)
        routes.remote_state(FakeRequest(), None)
        waiting.join(3)
        self.assertTrue(result['watching'])
        self.assertLess(time.monotonic() - start, .4)

    def test_a_closed_remote_page_expires(self):
        BRIDGE.viewed()
        self.assertTrue(BRIDGE.watching())
        BRIDGE.viewed_at -= 6
        self.assertFalse(BRIDGE.watching())


if __name__ == '__main__':
    unittest.main()
