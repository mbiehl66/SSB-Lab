"""Credits for the models, adapted code and programs used by the application.

The programming language and general libraries are not listed here.
THIRD_PARTY_NOTICES.md records those and the full provenance.
"""
from __future__ import annotations
from pathlib import Path
import plistlib
from ssb.digital import modem_plugin
from ssb.radio.hamlib import HAMLIB
from ssb.support.tools import find_tool

def app_version(name):
    path=find_tool(name)
    if not path: return 'not installed'
    for part in Path(path).parents:
        if part.suffix=='.app':
            try:
                data=plistlib.loads((part/'Contents/Info.plist').read_bytes())
                return str(data.get('CFBundleShortVersionString') or data.get('CFBundleVersion') or 'version unavailable')
            except Exception: break
    return 'installed; version unavailable'

def credits():
    from ssb.suppression.neural.dpdf_native import VERSION
    rows=[]
    def add(name,ver,url,role):
        rows.append(dict(name=name,version=str(ver),url=url,role=role))
    # Models and code that are included or adapted.
    add('DPDFNet',VERSION,'https://github.com/ceva-ip/DPDFNet','Neural noise suppression. Apache-2.0, adapted.')
    add('DeepCW engine','79104fbe1ea0','https://github.com/e04/deepcw-engine/tree/79104fbe1ea0abd09eb27c6ebf9c6bab364d0d7f','CW decoding models. MIT.')
    add('Web Deep CW decoder','f3bea57f7ccb','https://github.com/e04/web-deep-cw-decoder/tree/f3bea57f7ccb2aa817b7810a20bd60bb85087edb','CW text decoding. MIT, adapted.')
    if modem_plugin.available():
        add('pydigi','99646af82ab2','https://github.com/ckoval7/pydigi/tree/99646af82ab2ddb7b274bc731ace64ec792bc883','RTTY and PSK plugin, a separate program. GPL-3.0-or-later, adapted.')
    # Separate programs that the application can connect to. None is included.
    add('fldigi',app_version('fldigi'),'https://sourceforge.net/projects/fldigi/','Digital modes. Separate program.')
    add('flrig',app_version('flrig'),'https://sourceforge.net/projects/fldigi/files/flrig/','Radio control. Separate program.')
    add('Hamlib',HAMLIB.version() or 'not installed','https://github.com/Hamlib/Hamlib','Radio control. Separate program.')
    add('BlackHole','','https://github.com/ExistentialAudio/BlackHole','Virtual audio driver. Separate program.')
    add('RUMlogNG','','https://dl2rum.de/RUMlogNG/','Logging. Separate program.')
    return rows
