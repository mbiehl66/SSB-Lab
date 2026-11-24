"""Bounded, generation-tagged FIFO for stateful inference; audio never waits."""
from collections import deque
from threading import Condition, Thread
import time
from .metrics import LatencyWindow

class OrderedWorker:
    def __init__(self, process, reset, close=lambda:None, capacity=4, name='inference'):
        self.process,self.reset_model,self.close_model=process,reset,close
        self.capacity=capacity;self.cv=Condition();self.jobs=deque();self.results=deque()
        self.generation=0;self.inflight=False;self.stopped=False;self.error=None
        self.submitted=self.completed=self.discarded=self.overflows=0
        self.processing=LatencyWindow()
        self.thread=Thread(target=self.run,daemon=True,name=name);self.thread.start()

    def submit(self,key,value):
        with self.cv:
            if self.stopped or self.error:return False
            if len(self.jobs)+len(self.results)+int(self.inflight)>=self.capacity:
                self.overflows+=1;self.error='Inference queue capacity exceeded';self.discarded+=len(self.jobs)+len(self.results);self.jobs.clear();self.results.clear();return False
            self.jobs.append((self.generation,key,value));self.submitted+=1;self.cv.notify();return True

    def drain(self):
        with self.cv:
            out=list(self.results);self.results.clear();return out

    def reset(self):
        with self.cv:
            self.generation+=1;self.discarded+=len(self.jobs)+len(self.results);self.jobs.clear();self.results.clear();self.error=None;self.cv.notify_all()

    def health(self):
        with self.cv:
            return self.error, self.inflight

    def state(self):
        with self.cv:
            state=dict(generation=self.generation,submitted=self.submitted,completed=self.completed,
                       discarded=self.discarded,overflows=self.overflows,
                       pending=len(self.jobs)+int(self.inflight),ready=len(self.results),
                       capacity=self.capacity,error=self.error)
        state['processing_ms']=self.processing.state()
        return state

    def run(self):
        gen=0
        try:
            while True:
                with self.cv:
                    self.cv.wait_for(lambda:self.stopped or gen!=self.generation or (self.jobs and not self.error))
                    if self.stopped:return
                    target=self.generation
                    if target==gen:
                        _,key,value=self.jobs.popleft();self.inflight=True
                    else:key=None;self.inflight=True
                try:
                    if target!=gen:self.reset_model();gen=target;result=None
                    else:
                        start=time.perf_counter();result=self.process(value);elapsed=(time.perf_counter()-start)*1000
                        self.processing.observe(elapsed)
                    with self.cv:
                        if key is not None:
                            if target!=self.generation or self.error:self.discarded+=1
                            else:self.results.append((key,result,elapsed));self.completed+=1
                except Exception as exc:
                    with self.cv:
                        if target==self.generation:
                            self.error=str(exc);self.discarded+=len(self.jobs)+len(self.results);self.jobs.clear();self.results.clear()
                        gen=target
                finally:
                    with self.cv:self.inflight=False
        finally:self.close_model()

    def close(self):
        with self.cv:self.stopped=True;self.jobs.clear();self.results.clear();self.cv.notify_all()
        self.thread.join(5)
        if self.thread.is_alive():raise RuntimeError('Inference worker did not stop')
