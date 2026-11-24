import asyncio
import threading
import time
import unittest
from dataclasses import replace
import numpy as np
from ssb.radio_server.capture import Capture
from ssb.radio_server.continuity import LoopMailbox
from ssb.radio_server.dsp_worker import DSPWorker
from ssb.radio_server.profiles import PROFILES, HEADER, FLAG_OVERFLOW


class StatefulReceiver:
    mode = 'af'

    def __init__(self):
        self.calls = []
        self.resets = 0
        self.entered = threading.Event()
        self.release = threading.Event()
        self.block_on = None

    def process(self, x):
        i = int(x[0])
        if i == self.block_on:
            self.entered.set()
            if not self.release.wait(2):
                raise RuntimeError('Test did not release receiver')
        self.calls.append(i)
        return x

    def reset(self):
        self.resets += 1


def packet(i, flags=0):
    now = time.monotonic_ns()
    return HEADER.pack(i, 0, now, flags)+np.full(256, i, dtype='<f4').tobytes(), now


class ContinuityTest(unittest.IsolatedAsyncioTestCase):
    async def setup_capture(self, backlog_ms=80, transport_ms=15):
        p = replace(PROFILES['contest'], max_queue_ms=transport_ms,
                    queue_blocks=max(2, int(transport_ms*48/256)))
        r = StatefulReceiver()
        c = Capture(p, r)
        c.running = True
        c.raw_handoff = LoopMailbox(asyncio.get_running_loop(), p.queue_blocks, c.publish_raw)
        c.worker = DSPWorker(c, backlog_ms)
        c.worker.start()
        self.addAsyncCleanup(c.worker.stop)
        self.addCleanup(c.raw_handoff.close)
        self.addCleanup(r.release.set)
        return c, r

    async def until(self, check):
        deadline = time.monotonic()+2
        while not check():
            if time.monotonic()>deadline:
                self.fail('Timed out waiting for DSP')
            await asyncio.sleep(.001)

    async def test_loop_stall_does_not_reset_receiver(self):
        c, r = await self.setup_capture()
        c.ingest(*packet(0))
        await self.until(lambda: len(r.calls)==1)
        def producer():
            for i in range(1,11):
                c.ingest(*packet(i))
                time.sleep(.005)
        t = threading.Thread(target=producer)
        t.start()
        # Deliberately block the network/event-loop owner, not DSP.
        t.join(1)
        self.assertFalse(t.is_alive())
        await self.until(lambda: len(r.calls)==11)
        c.ingest(*packet(11))
        await self.until(lambda: len(r.calls)==12)
        self.assertEqual(r.calls, list(range(12)))
        self.assertEqual(c.receiver_resets, 0)
        self.assertGreater(c.raw_handoff.state()['evicted'], 0)
        self.assertGreater(c.worker.outbox.state()['evicted'], 0)
        self.assertEqual(c.worker.state()['input_evicted'], 0)

    async def test_short_dsp_stall_advances_state_but_does_not_replay_old_audio(self):
        c, r = await self.setup_capture()
        q = c.subscribe(processed=True)
        r.block_on = 0
        c.ingest(*packet(0))
        await self.until(r.entered.is_set)
        for i in range(1,6):
            c.ingest(*packet(i))
            await asyncio.sleep(.005)
        await asyncio.sleep(.020)
        r.release.set()
        await self.until(lambda: c.worker.state()['state_processed']==6)
        self.assertEqual(r.calls, list(range(6)))
        self.assertEqual(c.receiver_resets, 0)
        self.assertEqual(c.worker.state()['input_expired'], 0)
        self.assertEqual(c.worker.state()['delivery_expired'], 6)
        self.assertTrue(q.empty())
        c.ingest(*packet(6))
        await self.until(lambda: not q.empty())
        self.assertEqual(HEADER.unpack_from(q.get_nowait()[0])[0], 6)
        self.assertEqual(c.worker.state()['state_only'], 6)

    async def test_real_backlog_loss_resets_once_and_resumes(self):
        c, r = await self.setup_capture(backlog_ms=20)
        r.block_on = 0
        c.ingest(*packet(0))
        await self.until(r.entered.is_set)
        for i in range(1,10):
            c.ingest(*packet(i))
        self.assertEqual(c.worker.state()['queue_capacity'], 4)
        self.assertEqual(c.worker.state()['input_evicted'], 5)
        r.release.set()
        await self.until(lambda: c.worker.state()['state_processed']==5)
        self.assertEqual(r.calls, [0,6,7,8,9])
        self.assertEqual(c.receiver_resets, 1)
        self.assertEqual(c.input_missing_packets, 5)
        c.ingest(*packet(10))
        await self.until(lambda: len(r.calls)==6)
        self.assertEqual(c.receiver_resets, 1)

    async def test_slow_client_cannot_reset_dsp_or_drop_for_fast_client(self):
        c, r = await self.setup_capture()
        slow, fast = c.subscribe(True), c.subscribe(True)
        for i in range(8):
            c.ingest(*packet(i))
            await self.until(lambda: not fast.empty())
            self.assertEqual(HEADER.unpack_from(fast.get_nowait()[0])[0], i)
        self.assertEqual(c.client_evictions['processed'], 6)
        self.assertEqual(c.worker.state()['input_evicted'], 0)
        self.assertEqual(c.receiver_resets, 0)
        self.assertEqual(r.calls, list(range(8)))
        self.assertEqual(slow.qsize(), 2)

    async def test_hardware_overflow_resets_even_when_sequence_continuous(self):
        c, r = await self.setup_capture()
        c.ingest(*packet(0))
        c.ingest(*packet(1, FLAG_OVERFLOW))
        c.ingest(*packet(2))
        await self.until(lambda: len(r.calls)==3)
        self.assertEqual(c.receiver_resets, 1)
        self.assertEqual(c.overflow_resets, 1)
        self.assertEqual(c.input_gap_resets, 0)

    async def test_handoff_bounds_and_single_wakeup(self):
        seen = []
        m = LoopMailbox(asyncio.get_running_loop(), 3, seen.append)
        for i in range(100):
            m.offer((i,))
        self.assertEqual(m.state(), dict(depth=3,capacity=3,high_water=3,evicted=97,wakeups=1))
        await self.until(lambda: len(seen)==3)
        self.assertEqual(seen, [97,98,99])
        m.close()
        self.assertFalse(m.offer((100,)))


if __name__=='__main__':
    unittest.main()
