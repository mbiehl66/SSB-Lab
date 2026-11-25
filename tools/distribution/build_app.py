#!/usr/bin/env python3
"""Package tracked app files, preserving modes and excluding untracked user data."""
import argparse
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[2]
APP = 'app/SSB_Speech_Lab_v4_2_0/'
PREFIX = 'SSB_Speech_Lab_v4_2_0/'


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--build', required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    version = (ROOT / APP / 'VERSION').read_text().strip()
    if not args.build.startswith('v' + version + '-build.'):
        raise ValueError('Build tag does not match application version')
    rows = subprocess.check_output(['git', 'ls-tree', '-r', '-z', 'HEAD', '--', APP], cwd=ROOT).split(b'\0')
    manifest = {'schema': 1, 'version': version, 'build': args.build, 'commit': sha, 'files': {}}
    with zipfile.ZipFile(args.output, 'w', zipfile.ZIP_DEFLATED) as z:
        for row in filter(None, rows):
            meta, full = row.decode().split('\t', 1)
            mode, kind, oid = meta.split()
            name = full[len(APP):]
            if kind != 'blob' or mode not in ('100644', '100755'):
                raise ValueError(f'Unsupported Git entry: {full}')
            # Historical tracked setup state and empty-directory placeholders are not application files.
            if name == '.setup-status.json' or Path(name).name == '.gitkeep':
                continue
            if any(s.startswith('.') or s == '__pycache__' for s in Path(name).parts) or name == 'RELEASE.json':
                raise ValueError(f'Unexpected tracked hidden/cache or generated file: {full}')
            data = subprocess.check_output(['git', 'cat-file', 'blob', oid], cwd=ROOT)
            perm = 0o755 if mode == '100755' or name.endswith('.command') else 0o644
            manifest['files'][name] = {'sha256': hashlib.sha256(data).hexdigest(), 'mode': perm}
            entry = zipfile.ZipInfo(PREFIX + name)
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | perm) << 16
            entry.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(entry, data)
        z.writestr(PREFIX + 'RELEASE.json', json.dumps(manifest, indent=2) + '\n')
    args.output.with_name(args.output.name + '.sha256').write_text(hashlib.sha256(args.output.read_bytes()).hexdigest() + '  ' + args.output.name + '\n')
    print(f"{len(manifest['files'])} tracked application files; {args.build}; {sha}")


if __name__ == '__main__':
    main()
