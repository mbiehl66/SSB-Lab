"""The single offline processing job: source, progress and last result."""
from __future__ import annotations

from threading import Lock


class Job:
    def __init__(self):
        self.lock = Lock()
        self.selected = None
        self.busy = False
        self.status = 'Ready'
        self.result = None
        self.output_dir = None
        self.error = ''


JOB = Job()
