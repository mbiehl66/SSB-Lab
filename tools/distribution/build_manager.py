#!/usr/bin/env python3
"""Reproducible standalone macOS installer/updater/uninstaller ZIP."""
import argparse
import hashlib
import io
from pathlib import Path
import plistlib
import stat
import zipfile

HERE = Path(__file__).resolve().parent
VERSION = '1.5'
NAME = 'SSB Speech Lab Manager.app'
ASSET = 'SSB_Speech_Lab_Manager.zip'
DOWNLOAD = HERE / 'download' / ASSET


def bundle():
    contents = NAME + '/Contents/'
    plist = plistlib.dumps({
        'CFBundleExecutable': 'launch', 'CFBundleIdentifier': 'org.ssblab.manager',
        'CFBundleName': 'SSB Speech Lab Manager', 'CFBundleDisplayName': 'SSB Speech Lab Manager',
        'CFBundlePackageType': 'APPL', 'CFBundleShortVersionString': VERSION,
        'CFBundleVersion': VERSION, 'LSMinimumSystemVersion': '10.15',
    })
    launcher = b'#!/bin/zsh\nHERE="${0:A:h}"\nexec /usr/bin/open -a Terminal "$HERE/../Resources/Manage.command"\n'
    readme = b'''SSB Speech Lab Manager (macOS)\n\nExtract this ZIP, move SSB Speech Lab Manager.app to the folder where you want\nthe application, such as Applications, and open it. Quit the receiver before\ninstalling, updating or uninstalling. Press Enter for Install/Update. The same\nManager handles future application updates; no other project download is needed.\n\nThe Manager obtains application runtime files and inference models from GitHub,\nnot the research repository's datasets, experiments or training checkpoints.\nIt uses a private app-local Python environment. Both VAD models run on ONNX;\nPyTorch is no longer required. The application is installed\nin the folder that contains the Manager, so move the Manager there first.\n\nThe launcher checks macOS and CPU architecture. If compatible Python is\nmissing, it downloads a checksum-verified private Python 3.11 runtime. Git is\nrequired. No GitHub account or sign-in is needed.\nIf the unsigned local launcher is blocked, use the normal macOS approval flow\nfor a trusted app, or run Contents/Resources/Manage.command in Terminal.\nDo not disable macOS security features.\n\nPersonal data outside the app bundle is not removed. Uninstall moves the app\nbundle to Trash. Existing custom models and modified managed files are protected.\n'''
    entries = {
        contents+'Info.plist': (plist, 0o644),
        contents+'MacOS/launch': (launcher, 0o755),
        contents+'Resources/ensure_python.zsh': ((HERE/'ensure_python.zsh').read_bytes(), 0o644),
        contents+'Resources/Manage.command': ((HERE/'Manage.command').read_bytes(), 0o755),
        contents+'Resources/manager.py': ((HERE/'manager.py').read_bytes(), 0o644),
        'README.txt': (readme, 0o644),
    }
    buf = io.BytesIO()
    # Stored entries are deterministic even across Python/zlib versions; the
    # standalone installer is only about 16 KB without compression.
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_STORED) as z:
        for name, (data, mode) in sorted(entries.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | mode) << 16
            z.writestr(info, data)
    return buf.getvalue()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, default=DOWNLOAD)
    p.add_argument('--check', action='store_true')
    args = p.parse_args()
    data = bundle()
    checksum = hashlib.sha256(data).hexdigest() + '  ' + args.output.name + '\n'
    checkfile = args.output.with_name(args.output.name+'.sha256')
    if args.check:
        if args.output.read_bytes() != data or checkfile.read_text() != checksum:
            raise SystemExit('Stale Manager ZIP: rebuild with tools/distribution/build_manager.py')
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(data)
        checkfile.write_text(checksum)
    print('Verified' if args.check else 'Built', args.output, len(data), 'bytes')


if __name__ == '__main__':
    main()
