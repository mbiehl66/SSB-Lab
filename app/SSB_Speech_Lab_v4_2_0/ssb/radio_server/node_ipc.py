"""Single-owner persistent JSON-lines Node subprocess."""
import json
import os
from pathlib import Path
import select
import subprocess
import time

class NodeIPC:
    def __init__(self, script, *args):
        self.proc = subprocess.Popen(['node', str(Path(__file__).with_name(script)), *args],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        # Bound writes as well as reads. Only one request is in flight.
        os.set_blocking(self.proc.stdin.fileno(), False)

    def request(self, message):
        if self.proc.poll() is not None:
            raise RuntimeError('Node worker stopped')
        deadline = time.monotonic()+2
        payload = memoryview((json.dumps(message, allow_nan=False)+'\n').encode())
        response = bytearray()
        try:
            while payload:
                remaining = deadline-time.monotonic()
                if remaining <= 0 or not select.select([], [self.proc.stdin], [], remaining)[1]:
                    raise TimeoutError('Node input timed out')
                try: n = os.write(self.proc.stdin.fileno(), payload)
                except BlockingIOError: continue
                if not n: raise RuntimeError('Node input closed')
                payload = payload[n:]
            while not response.endswith(b'\n'):
                remaining = deadline-time.monotonic()
                if remaining <= 0 or not select.select([self.proc.stdout], [], [], remaining)[0]:
                    raise TimeoutError('Node output timed out')
                chunk = os.read(self.proc.stdout.fileno(), 8192)
                if not chunk: raise RuntimeError('Node output closed')
                response.extend(chunk)
                if len(response)>65536: raise RuntimeError('Node output too large')
            result = json.loads(response)
        except Exception:
            self.close()
            raise
        if not result.get('ok'): raise RuntimeError(result.get('error','Node error'))
        return result

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.proc.kill(); self.proc.wait()
        self.proc.stdin.close(); self.proc.stdout.close()
