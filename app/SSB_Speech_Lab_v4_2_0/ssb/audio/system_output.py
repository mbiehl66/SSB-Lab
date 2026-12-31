"""The macOS sound output that the browser plays through. Read only."""
from __future__ import annotations
import json
import subprocess
import sys

from ssb.audio.pa_lifecycle import USB_CODEC


def default_output_name(report):
    """Name of the default output in ``system_profiler -json SPAudioDataType``."""
    for group in report.get('SPAudioDataType') or []:
        for device in group.get('_items') or []:
            if device.get('coreaudio_default_audio_output_device') == 'spaudio_yes':
                return str(device.get('_name') or '').strip()
    return ''


def system_output():
    # PortAudio only knows the default from when it started, and macOS changes
    # it when a USB device is connected, so ask macOS itself.
    name = ''
    if sys.platform == 'darwin':
        try:
            out = subprocess.run(['/usr/sbin/system_profiler', '-json', 'SPAudioDataType'],
                                 capture_output=True, timeout=10, check=True).stdout
            name = default_output_name(json.loads(out))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return {'name': name, 'radio': bool(USB_CODEC.search(name))}
