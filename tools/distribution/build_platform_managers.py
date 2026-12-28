#!/usr/bin/env python3
"""Generate standalone installers from the maintained launcher and manager sources."""
import argparse
import base64
from pathlib import Path

HERE = Path(__file__).resolve().parent


def build(platform, output):
    if platform == 'linux':
        launcher = (HERE / 'Manage_Linux.sh').read_text()
        manager = (HERE / 'linux_manager.py').read_bytes()
        payload = base64.b64encode(manager).decode('ascii')
        needle = '"$HERE/linux_manager.py"'
        assert launcher.count(needle) == 3
        launcher = launcher.replace(needle, '-c "$manager_code"')
        launcher = launcher.replace('set -eu\n', 'set -eu\n[ "$#" -gt 0 ] || set -- install\n' +
            'manager_code="exec(__import__(\'base64\').b64decode(\'' + payload + '\'))"\n', 1)
        path = output / 'SSB_Speech_Lab_Installer.sh'
    else:
        launcher = (HERE / 'Manage_Windows.ps1').read_text()
        manager = (HERE / 'windows_manager.py').read_bytes()
        payload = base64.b64encode(manager).decode('ascii')
        needle = "@((Join-Path $PSScriptRoot 'windows_manager.py'), $Action)"
        assert launcher.count(needle) == 1
        launcher = launcher.replace(needle, '@(\'-c\', "exec(__import__(\'base64\').b64decode(\'' +
                                    payload + '\'))", $Action)')
        path = output / 'SSB_Speech_Lab_Installer.ps1'
    assert base64.b64decode(payload) == manager
    compile(manager, '<embedded manager>', 'exec')
    path.write_bytes(launcher.encode('utf-8'))
    if platform == 'linux':
        path.chmod(0o755)
    print(path)
    return path


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, default=Path('.'))
    p.add_argument('--platform', choices=('linux', 'windows'))
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for platform in ([args.platform] if args.platform else ('linux', 'windows')):
        build(platform, args.output)
