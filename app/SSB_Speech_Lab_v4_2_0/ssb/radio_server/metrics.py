"""Small bounded rolling latency summaries for radio-server state."""
from collections import deque
from threading import Lock
import math
import statistics


class LatencyWindow:
    def __init__(self, capacity=4096):
        if type(capacity) is not int or capacity <= 0:
            raise ValueError('Latency window capacity must be a positive integer')
        self.values = deque(maxlen=capacity)
        self.count = 0
        self.lock = Lock()

    def observe(self, milliseconds):
        value = float(milliseconds)
        if math.isfinite(value) and value >= 0:
            with self.lock:
                self.values.append(value)
                self.count += 1

    def state(self):
        with self.lock:
            snapshot = tuple(self.values)
            count = self.count
        values = sorted(snapshot)
        if not values:
            return {'count': count, 'window_samples': 0, 'p50_ms': None,
                    'p95_ms': None, 'p99_ms': None, 'max_ms': None}

        def percentile(p):
            return round(values[min(len(values)-1, math.ceil(p*len(values))-1)], 3)

        return {'count': count, 'window_samples': len(values),
                'p50_ms': round(statistics.median(values), 3),
                'p95_ms': percentile(.95), 'p99_ms': percentile(.99),
                'max_ms': round(values[-1], 3)}


class SignalLevelWindow:
    """Bounded distribution of block-level signal levels in dBFS."""
    def __init__(self, capacity=4096):
        if type(capacity) is not int or capacity <= 0:
            raise ValueError('Signal-level window capacity must be positive')
        self.values = deque(maxlen=capacity)
        self.count = 0
        self.lock = Lock()

    def observe(self, dbfs):
        value = float(dbfs)
        if math.isfinite(value):
            with self.lock:
                self.values.append(value)
                self.count += 1

    def state(self):
        with self.lock:
            snapshot = tuple(self.values)
            count = self.count
        values = sorted(snapshot)
        if not values:
            return {'count': count, 'window_samples': 0, 'p50_dbfs': None,
                    'p95_dbfs': None, 'p99_dbfs': None, 'min_dbfs': None,
                    'max_dbfs': None}

        def percentile(p):
            return round(values[min(len(values)-1, math.ceil(p*len(values))-1)], 3)

        return {'count': count, 'window_samples': len(values),
                'p50_dbfs': round(statistics.median(values), 3),
                'p95_dbfs': percentile(.95), 'p99_dbfs': percentile(.99),
                'min_dbfs': round(values[0], 3), 'max_dbfs': round(values[-1], 3)}
