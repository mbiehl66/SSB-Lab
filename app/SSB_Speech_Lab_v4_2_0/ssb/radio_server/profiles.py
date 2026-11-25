"""Latency requirements and provisional transport settings."""
from dataclasses import dataclass
import struct

RATE = 48000
# sequence, estimated first-sample monotonic ns (0 if unknown),
# callback monotonic ns, flags; followed by little-endian float32 mono PCM.
HEADER = struct.Struct("<QQQI")
FLAG_OVERFLOW = 1
FLAG_DISCONTINUITY = 2  # processed-stream sideband change, not a hardware overflow

@dataclass(frozen=True)
class Profile:
    mode: str
    limit_ms: int
    block: int
    queue_blocks: int
    max_queue_ms: int

PROFILES = {
    "contest": Profile("contest", 60, 256, 2, 15),
    "normal": Profile("normal", 150, 512, 4, 50),
}
