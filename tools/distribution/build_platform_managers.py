#!/usr/bin/env python3
"""Build one downloadable manager ZIP per non-macOS platform."""
import argparse
from pathlib import Path
import stat
import zipfile

HERE = Path(__file__).resolve().parent
PLATFORMS = {
    'linux': ('Linux', 'Manage_Linux.sh', 'linux_manager.py',
              'sh Manage_Linux.sh install\nsh Manage_Linux.sh run'),
    'windows': ('Windows', 'Manage_Windows.ps1', 'windows_manager.py',
                'powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\\Manage_Windows.ps1 install\n'
                'powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\\Manage_Windows.ps1 run'),
}


def build(platform, output):
    label, launcher, manager, commands = PLATFORMS[platform]
    path = output / f'SSB_Speech_Lab_Manager_{label}.zip'
    entries = {launcher: ((HERE / launcher).read_bytes(), 0o755),
               manager: ((HERE / manager).read_bytes(), 0o644),
               'README.txt': ((
                   f'SSB Speech Lab Manager for {label}\n\n'
                   'Extract all files into the same folder. Open a terminal in that folder.\n'
                   'Install and launch using:\n\n' + commands +
                   '\n\nOnly this project download is needed. The manager downloads the app, '
                   'Python if needed, and dependencies. Internet access and GitHub CLI '
                   'authentication are required for online installation. Native system '
                   'prerequisites may need to be installed separately.\n'
                   'See https://github.com/mbiehl66/SSB-Lab/blob/main/docs/' +
                   label.upper() + '_INSTALL.md for details.\n'
               ).encode(), 0o644)}
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_STORED) as z:
        for name, (data, mode) in sorted(entries.items()):
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | mode) << 16
            z.writestr(info, data)
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == set(entries)
        for name, (data, _) in entries.items():
            assert z.read(name) == data
    print(path)
    return path


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, default=Path('.'))
    p.add_argument('--platform', choices=PLATFORMS)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for platform in ([args.platform] if args.platform else PLATFORMS):
        build(platform, args.output)
