#!/usr/bin/env python3
"""Standalone macOS manager. No experiment checkout, no global pip changes."""
import importlib.util
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time

REPO = 'https://github.com/mbiehl66/SSB-Lab.git'
APP = 'app/SSB_Speech_Lab_v4_2_0/'
TARGET = Path('/Applications/Media/SSB Speech Lab.app')
REL = Path('Contents/Resources/Receiver')
ARCHIVED_CHECKPOINTS = {
    'ssb/suppression/neural/models/vad_v7_cnn_gru.pt': 'e5b5b7eb56dc6278c689cb2f6811fad000580ec4ea82bacd617ec194b7eb63f0',
    'ssb/suppression/neural/models/vad_v12_norm.pt': '4e4c99475f4a06bab4df27ab5672ac3fd1bdefa2c64f164a60a1b69a00b40605',
}
LOCAL_MODELS = set(ARCHIVED_CHECKPOINTS)


def run(*args, cwd=None, capture=False):
    return subprocess.run([str(x) for x in args], cwd=cwd, check=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def target_receiver(target):
    if any(p.is_symlink() for p in (target, *target.parents, target/'Contents', target/'Contents/Resources', target/REL)):
        raise RuntimeError('Refusing symlinked application path')
    root = target/REL
    if target.exists() and not (root/'app.py').is_file():
        raise RuntimeError('Existing target is not the expected SSB Speech Lab installation')
    return root


def trash(path, label=''):
    if not path.exists() and not path.is_symlink():
        return
    dest = Path.home()/'.Trash'/('SSB-'+time.strftime('%Y%m%d-%H%M%S')+'-'+label+path.name)
    dest.parent.mkdir(exist_ok=True)
    n = 0
    while dest.exists() or dest.is_symlink():
        n += 1
        dest = dest.with_name(dest.name+'-'+str(n))
    shutil.move(str(path), str(dest))
    print('Moved to Trash:', path)


def clone_runtime(work):
    if not shutil.which('git'):
        raise RuntimeError('Git is required. Install the macOS Command Line Tools with xcode-select --install.')
    # Prefer an authenticated GitHub CLI when available. Standard Git
    # credentials and terminal prompts also work on older macOS releases.
    use_gh = bool(shutil.which('gh')) and subprocess.run(
        ['gh', 'auth', 'status', '--hostname', 'github.com'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    repo = work/'repo'
    os.environ['GIT_TERMINAL_PROMPT'] = '1'
    git = ['git']
    if use_gh:
        git += ['-c', 'credential.helper=', '-c', 'credential.helper=!gh auth git-credential']
    else:
        print('Using Git credentials. Sign in with an account that has SSB-Lab access if prompted.')
    main_sha = run(*git, 'ls-remote', REPO, 'refs/heads/main', capture=True).decode().split()[0]
    # A shallow checkout of app-only contains no research blobs or history.
    # If publication is stale, use a shallow clone of main and check out only the
    # allowlisted runtime files. Do not use --filter=blob:none: Git may then
    # fetch every file separately and exceed the macOS limit of 256 open files.
    try:
        run(*git, 'clone', '--depth=1', '--single-branch', '--branch', 'app-only', REPO, repo)
        if (repo/'SOURCE_COMMIT').read_text().strip() != main_sha:
            raise RuntimeError('App-only snapshot is not current')
        sha = main_sha
    except (OSError, RuntimeError, subprocess.CalledProcessError):
        if repo.exists():
            shutil.rmtree(repo)
        print('App-only snapshot unavailable or stale; downloading the current main snapshot instead.')
        run(*git, 'clone', '--no-checkout', '--depth=1', '--single-branch', '--branch', 'main', REPO, repo)
        if use_gh:
            run('git', 'config', 'credential.helper', '!gh auth git-credential', cwd=repo)
        sha = run('git', 'rev-parse', 'HEAD', cwd=repo, capture=True).decode().strip()
        run('git', 'checkout', 'HEAD', '--', 'tools/distribution/runtime_policy.py', 'tools/distribution/build_app.py', cwd=repo)
    tools = ['tools/distribution/runtime_policy.py', 'tools/distribution/build_app.py']
    policy = load_module('runtime_policy', repo/tools[0])
    sys.modules['runtime_policy'] = policy
    rows = run('git', 'ls-tree', '-r', '-z', 'HEAD', '--', APP, cwd=repo, capture=True)
    paths = []
    for row in filter(None, rows.split(b'\0')):
        meta, path = row.decode().split('\t', 1)
        if policy.runtime_file(path[len(APP):]):
            if meta.split()[0] not in ('100644', '100755'):
                raise RuntimeError('Unsupported runtime entry: '+path)
            paths.append(path)
    run('git', 'checkout', 'HEAD', '--', *paths, cwd=repo)
    source = repo/APP
    version = (source/'VERSION').read_text().strip()
    bundle = work/'runtime.zip'
    run(sys.executable, repo/tools[1], '--build', 'v'+version+'-build.git.'+sha[:12], '--output', bundle, cwd=repo)
    updater = load_module('release_update', source/'release_update.py')
    updater.ensure_stopped()
    m, data = updater.read_bundle(bundle)
    if any(not policy.runtime_file(n) for n in data):
        raise RuntimeError('Runtime manifest verification failed')
    m['commit'] = sha  # source revision, not distribution snapshot revision
    m['build'] = 'v'+version+'-build.git.'+sha[:12]
    return updater, policy, m, data


def version_tuple(text):
    return tuple(int(x) for x in text.strip().split('.'))


def retain_local_models(root, old, new, data):
    # Existing local VAD checkpoints may be managed by the older Git updater.
    for name in LOCAL_MODELS:
        p = root/name
        if name not in data and name in old['files'] and p.is_file():
            if p.is_symlink():
                raise RuntimeError('Refusing symlinked local model')
            # The exact original weights are archived on GitHub; only keep
            # user-modified/custom checkpoints in the managed runtime.
            if old['files'][name]['sha256'] != ARCHIVED_CHECKPOINTS[name]:
                data[name] = p.read_bytes()
                new['files'][name] = dict(old['files'][name])


def fresh_install(target, updater, manifest, data):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix='.ssb-install-') as tmp:
        stage = Path(tmp)/target.name
        root = stage/REL
        root.mkdir(parents=True)
        updater.install_files(root, {'files': {}}, manifest, data)
        updater.current(root)
        run(sys.executable, root/'build_worklets.py', '--check')
        macos = stage/'Contents/MacOS'
        macos.mkdir()
        launch = macos/'launch'
        launch.write_text('#!/bin/zsh\nHERE="${0:A:h}"\nexec /usr/bin/open -a Terminal "$HERE/../Resources/Receiver/Run.command"\n')
        launch.chmod(0o755)
        (stage/'Contents/Info.plist').write_bytes(plistlib.dumps({'CFBundleExecutable':'launch','CFBundleIdentifier':'org.ssblab.receiver','CFBundleName':'SSB Speech Lab','CFBundleDisplayName':'SSB Speech Lab','CFBundlePackageType':'APPL','CFBundleShortVersionString':manifest['version'],'CFBundleVersion':manifest['version'],'LSMinimumSystemVersion':'10.15'}))
        if target.exists():
            raise RuntimeError('Install target appeared during staging')
        stage.rename(target)


def cleanup(target, policy):
    root = target_receiver(target)
    # Protect user-provided models, the active virtualenv, and one managed rollback.
    preserve = {'.venv', '.ssb-update', '.setup-status.json', 'RELEASE.json'}
    candidates = []
    for directory, dirs, files in os.walk(root, followlinks=False):
        folder = Path(directory)
        for d in list(dirs):
            if folder == root and (d in preserve | {'.ssb-git-updater'} or d.startswith('.ssb-venv-backup-')):
                dirs.remove(d)
            elif (folder/d).is_symlink():
                dirs.remove(d)
                files.append(d)
        for f in files:
            p = folder/f
            rel = p.relative_to(root)
            if rel.parts[0] in preserve:
                continue
            name = rel.as_posix()
            if policy.runtime_file(name):
                continue
            if name.startswith('ssb/suppression/neural/models/') and p.suffix in ('.pt','.onnx','.pth'):
                import hashlib
                if p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest() != ARCHIVED_CHECKPOINTS.get(name):
                    continue  # preserve custom model weights; archived originals are removable
            candidates.append(p)
    old_backups = root/'.ssb-git-updater'
    if old_backups.exists():
        candidates.append(old_backups)
    exp = target/'Contents/Resources/ExperimentalVAD'
    if exp.exists():
        if (root/'ssb/suppression/neural/models/vad_v12_norm.onnx').is_file():
            candidates.append(exp)
        else:
            print('Preserving ExperimentalVAD because the active v12 ONNX graph is not present in Receiver/models.')
    if candidates:
        print('Non-runtime files to move to Trash:')
        for p in candidates:
            print('  ', p.relative_to(target))
        if input('Move these listed files to Trash? [y/N] ').strip().lower() == 'y':
            for i, p in enumerate(candidates):
                trash(p, str(i)+'-')
    py = root/'.venv/bin/python'
    if py.is_file():
        prefix = run(py, '-c', 'import sys; print(sys.prefix)', capture=True).decode().strip()
        if Path(prefix).resolve() != (root/'.venv').resolve() or (root/'.venv').is_symlink():
            raise RuntimeError('Not a verified app-local Python environment')
        installed = run(py, '-c',
                        'import importlib.metadata as m; '
                        'print(int(any((d.metadata.get("Name") or "").lower() == "pyrnnoise" '
                        'for d in m.distributions())))', capture=True).decode().strip()
        if installed == '1':
            run(py, '-m', 'pip', 'uninstall', '-y', 'pyrnnoise')
        elif installed != '0':
            raise RuntimeError('Unexpected RNNoise package status')


def install_or_update(target):
    root = target_receiver(target)
    with tempfile.TemporaryDirectory(prefix='ssb-manager-') as temp:
        work = Path(temp)
        updater, policy, new, data = clone_runtime(work)
        if target.exists():
            old, _ = updater.current(root)
            if version_tuple(new['version']) < version_tuple(old['version']):
                raise RuntimeError('Refusing to downgrade the installed application')
            retain_local_models(root, old, new, data)
            bundle = work/'incoming.zip'
            updater.write_bundle(bundle, new, data)
            import fcntl
            with (updater.update_state(root)/'lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                updater.apply(root, bundle)
        else:
            fresh_install(target, updater, new, data)
        run(sys.executable, root/'bootstrap_environment.py', '--mode', 'launch')
        cleanup(target, policy)
        print('Application commit:', new['commit'])


def uninstall(target):
    root = target_receiver(target)
    if not target.exists():
        print('Application is not installed.'); return
    updater = load_module('release_update', root/'release_update.py')
    updater.ensure_stopped()
    print('This moves the complete application bundle, including its private environment, to Trash. Personal recordings and settings outside the bundle remain untouched.')
    if input('Type UNINSTALL to confirm: ').strip() == 'UNINSTALL':
        trash(target)


def main():
    if sys.platform != 'darwin':
        raise RuntimeError('This management app is for macOS')
    target_receiver(TARGET)
    print('SSB Speech Lab Manager 1.5\nLocation:', TARGET)
    print('1. Install / Update and clean unused files\n2. Uninstall application\n3. Exit')
    choice = input('Choose action [1]: ').strip() or '1'
    if choice == '1':
        install_or_update(TARGET)
    elif choice == '2':
        uninstall(TARGET)
    elif choice != '3':
        print('No changes made.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print('Manager error:', exc, file=sys.stderr)
        sys.exit(1)
