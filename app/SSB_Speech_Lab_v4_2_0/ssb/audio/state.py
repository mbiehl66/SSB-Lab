"""Recording singleton owned by audio, with no HTTP registration side effects."""
from .recorder import Recorder

RECORDER = Recorder()
