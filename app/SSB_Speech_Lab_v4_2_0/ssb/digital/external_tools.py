"""External digital-mode tool installation helpers."""
from __future__ import annotations
import os
from pathlib import Path
from ssb.support.tools import find_tool

JS8CALL_DMG = 'https://github.com/JS8Call-improved/JS8Call-improved/releases/download/v3.0.3/JS8Call_3.0.3.dmg'


def install_js8call(timeout=900):
    """Download and install JS8Call into /Applications (or ~/Applications)."""
    import tempfile
    import urllib.request
    import shutil
    import subprocess as sp
    if find_tool('js8call'):
        return {'installed': True, 'path': find_tool('js8call')}
    tmp = Path(tempfile.mkdtemp(prefix='js8call-'))
    dmg = tmp / 'JS8Call.dmg'
    urllib.request.urlretrieve(JS8CALL_DMG, dmg)
    mount = tmp / 'mnt'
    mount.mkdir()
    attach = sp.run(['hdiutil', 'attach', str(dmg), '-nobrowse', '-readonly', '-mountpoint', str(mount)],
                    input='y\n', text=True, stdout=sp.PIPE, stderr=sp.PIPE, timeout=120)
    if attach.returncode != 0:
        raise RuntimeError('Cannot mount the JS8Call image: ' + attach.stderr.strip()[:200])
    try:
        apps = list(mount.glob('*.app'))
        if not apps:
            raise RuntimeError('No .app found in the JS8Call image')
        media = Path('/Applications/Media')
        if media.is_dir() and os.access(media, os.W_OK):
            dest_root = media
        else:
            dest_root = Path('/Applications')
            if not os.access(dest_root, os.W_OK):
                dest_root = Path.home() / 'Applications'
                dest_root.mkdir(exist_ok=True)
        dest = dest_root / apps[0].name
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(apps[0], dest)
        sp.run(['xattr', '-dr', 'com.apple.quarantine', str(dest)],
               check=False, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
    finally:
        sp.run(['hdiutil', 'detach', str(mount), '-force'],
               check=False, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        shutil.rmtree(tmp, ignore_errors=True)
    path = find_tool('js8call')
    return {'installed': bool(path), 'path': path or str(dest)}
