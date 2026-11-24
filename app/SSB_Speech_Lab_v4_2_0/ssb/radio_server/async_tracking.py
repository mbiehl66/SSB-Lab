"""Bounded, independent tracker analysis; newest valid result wins.

Only the background thread owns FFT state and tracker IPC. Audio submits
immutable sample copies and reads a small mailbox, never waiting for scans.
"""
from collections import deque
from threading import Condition, Thread
import time
from .node_ipc import NodeIPC
from .tracker_spectrum import FurnaceSpectrum, solar_spectrum_class, AutoNotchSpectrum

class AsyncTracking:
    def __init__(self, config, max_blocks=8, max_age_ms=250):
        self.config = config
        self.max_blocks = max_blocks
        self.max_age = max_age_ms/1000
        self.cv = Condition()
        self.queue = deque()
        self.generation = 0
        self.latest = None
        self.version = 0
        self.stopped = False
        self.error = None
        self.dropped = self.completed = self.resets = 0
        self.ipc = NodeIPC('tracker_worker.js')
        try: self.ipc.request({'op':'init','config':config})
        except BaseException:
            self.ipc.close(); raise
        self.thread = Thread(target=self.run, name='ssb-tracking', daemon=True)
        self.thread.start()

    def _invalidate(self):
        self.dropped += len(self.queue)
        self.queue.clear()
        self.generation += 1
        self.version += 1
        self.latest = None
        self.resets += 1

    def reset(self):
        with self.cv:
            self._invalidate()

    def submit(self, samples):
        at = time.monotonic()
        with self.cv:
            if self.stopped or self.error: return
            if len(self.queue)>=self.max_blocks or (self.queue and at-self.queue[0][1]>self.max_age):
                self._invalidate()
            self.queue.append((self.generation,at,samples.copy()))
            self.cv.notify()

    def snapshot(self):
        with self.cv:
            # Results are immutable after publication. Invalidate stale results
            # once so the audio worker can retire its old notch list.
            if self.latest and time.monotonic()-self.latest[0]>self.max_age:
                self.latest=None
                self.version+=1
            return self.version, self.latest[1] if self.latest else None

    def state(self):
        with self.cv:
            return dict(queued=len(self.queue), dropped=self.dropped, completed=self.completed,
                        resets=self.resets, error=self.error)

    def run(self):
        spectra = {k: cls() for k, cls, enabled in [('furnace',FurnaceSpectrum,self.config.get('furnace')),
                   ('solar',solar_spectrum_class(self.config),self.config.get('solar')),('auto',AutoNotchSpectrum,self.config.get('auto_notch'))] if enabled}
        generation = 0
        try:
            while True:
                with self.cv:
                    self.cv.wait_for(lambda:self.stopped or self.queue)
                    if self.stopped:return
                    gen, at, samples=self.queue.popleft()
                    if time.monotonic()-at>self.max_age:
                        self.dropped+=1
                        self._invalidate()
                        continue
                if gen!=generation:
                    self.ipc.request({'op':'reset'})
                    for s in spectra.values():s.reset()
                    generation=gen
                scans=sorted([(i,k,db) for k,s in spectra.items() for i,db in s.scans(samples)],key=lambda x:x[0])
                result=self.ipc.request({'op':'scans','scans':[[k,db] for _,k,db in scans]})['tracker'] if scans else None
                with self.cv:
                    if gen!=self.generation or self.stopped:
                        self.dropped+=1
                        continue
                    self.completed+=1
                    if result is not None and time.monotonic()-at<=self.max_age:
                        self.latest=(at,result)
                        self.version+=1
        except Exception as exc:
            with self.cv:
                self.error=str(exc)
                self._invalidate()
        finally:self.ipc.close()

    def close(self):
        with self.cv:
            self.stopped=True
            self.queue.clear()
            self.cv.notify_all()
        self.thread.join(timeout=5)
        if self.thread.is_alive():raise RuntimeError('Tracker thread failed to stop')
