#!/usr/bin/env python3
"""Standalone macOS manager. No experiment checkout, no global pip changes."""
import importlib.util
import json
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
APP_NAME = 'SSB Speech Lab.app'
OLD_TARGET = Path('/Applications/Media')/APP_NAME  # used by Manager 1.4 and earlier
REL = Path('Contents/Resources/Receiver')
ARCHIVED_CHECKPOINTS = {
    'ssb/suppression/neural/models/vad_v7_cnn_gru.pt': 'e5b5b7eb56dc6278c689cb2f6811fad000580ec4ea82bacd617ec194b7eb63f0',
    'ssb/suppression/neural/models/vad_v12_norm.pt': '4e4c99475f4a06bab4df27ab5672ac3fd1bdefa2c64f164a60a1b69a00b40605',
}
LOCAL_MODELS = set(ARCHIVED_CHECKPOINTS)


def run(*args, cwd=None, capture=False):
    return subprocess.run([str(x) for x in args], cwd=cwd, check=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def describe(exc):
    """Keep failed commands short; their own output is already on screen."""
    if isinstance(exc, subprocess.CalledProcessError):
        command = ' '.join(str(x) for x in exc.cmd[:2])
        return f'{command} failed with exit code {exc.returncode}. See the message above.'
    return str(exc)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def translocation_path(function, path, *options):
    """Call a Security framework App Translocation function (macOS 10.12+).

    The C arguments are the path, any function-specific options and an error.
    """
    import ctypes
    frameworks = '/System/Library/Frameworks/'
    cf = ctypes.CDLL(frameworks+'CoreFoundation.framework/CoreFoundation')
    cf.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
    cf.CFURLCreateFromFileSystemRepresentation.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_ubyte]
    cf.CFURLGetFileSystemRepresentation.restype = ctypes.c_ubyte
    cf.CFURLGetFileSystemRepresentation.argtypes = [
        ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_char_p, ctypes.c_long]
    call = getattr(ctypes.CDLL(frameworks+'Security.framework/Security'), function)
    call.restype = ctypes.c_void_p
    call.argtypes = [ctypes.c_void_p]*(len(options)+2)
    cf.CFErrorGetCode.restype = ctypes.c_long
    cf.CFErrorGetCode.argtypes = [ctypes.c_void_p]
    error = ctypes.c_void_p()
    raw = os.fsencode(path)
    url = cf.CFURLCreateFromFileSystemRepresentation(None, raw, len(raw), 1)
    result = call(url, *options, ctypes.addressof(error)) if url else None
    buffer = ctypes.create_string_buffer(4096)
    if not result or not cf.CFURLGetFileSystemRepresentation(result, 1, buffer, len(buffer)):
        code = cf.CFErrorGetCode(error) if error else 'unknown'
        raise OSError(f'{function} failed (error {code})')
    return Path(os.fsdecode(buffer.value))


def original_path(app):
    """Return where a downloaded app really is.

    macOS can run a newly downloaded app from a hidden read-only copy.
    """
    if '/AppTranslocation/' not in str(app):
        return app
    try:
        found = translocation_path('SecTranslocateCreateOriginalPathForURL', app)
    except (OSError, AttributeError):
        found = app
    if '/AppTranslocation/' in str(found):
        raise RuntimeError('macOS is hiding the Manager\'s folder. In Finder, move the Manager to the '
                           'folder where you want the application, then open it again.')
    return found


def install_target(script=__file__):
    """The application is installed next to the Manager."""
    script = Path(script).resolve()
    app = next((p for p in script.parents if p.suffix == '.app'), None)
    if app is None:
        raise RuntimeError('Run the packaged SSB Speech Lab Manager.app.')
    return original_path(app).parent/APP_NAME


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


TOOLS = ('tools/distribution/runtime_policy.py', 'tools/distribution/build_app.py')


def runtime_rows(repo, policy):
    """Return {path: Git mode and object id} for the files that define an install."""
    rows = run('git', 'ls-tree', '-r', '-z', 'HEAD', '--', APP, *TOOLS, cwd=repo, capture=True)
    found = {}
    for row in filter(None, rows.split(b'\0')):
        meta, path = row.decode().split('\t', 1)
        if path in TOOLS or policy.runtime_file(path[len(APP):]):
            found[path] = meta
    return found


def snapshot_commit(repo, main_sha, work):
    """Return the snapshot's source commit if it still matches main, else None."""
    source = (repo/'SOURCE_COMMIT').read_text().strip()
    if source == main_sha:
        return source
    # main may only have gained documentation or research. Compare file ids using
    # a clone without file contents; listing the tree never fetches any.
    index = work/'main-index'
    run('git', 'clone', '--quiet', '--filter=blob:none', '--no-checkout', '--depth=1',
        '--single-branch', '--branch', 'main', REPO, index)
    policy = load_module('snapshot_policy', repo/TOOLS[0])
    return source if runtime_rows(repo, policy) == runtime_rows(index, policy) else None


def clone_runtime(work):
    if not shutil.which('git'):
        raise RuntimeError('Git is required. Install the macOS Command Line Tools with xcode-select --install.')
    repo = work/'repo'
    main_sha = run('git', 'ls-remote', REPO, 'refs/heads/main', capture=True).decode().split()[0]
    # A shallow checkout of app-only contains no research blobs or history.
    sha = None
    try:
        run('git', 'clone', '--depth=1', '--single-branch', '--branch', 'app-only', REPO, repo)
        sha = snapshot_commit(repo, main_sha, work)
    except (OSError, RuntimeError, subprocess.CalledProcessError):
        pass
    if sha is None:
        # Use a shallow clone of main and check out only the allowlisted runtime
        # files. Do not use --filter=blob:none here: Git may then fetch every file
        # separately and exceed the macOS limit of 256 open files.
        if repo.exists():
            shutil.rmtree(repo)
        print('App-only snapshot unavailable or out of date; downloading the current main snapshot instead.')
        run('git', 'clone', '--no-checkout', '--depth=1', '--single-branch', '--branch', 'main', REPO, repo)
        sha = run('git', 'rev-parse', 'HEAD', cwd=repo, capture=True).decode().strip()
        run('git', 'checkout', '--quiet', 'HEAD', '--', *TOOLS, cwd=repo)
    policy = load_module('runtime_policy', repo/TOOLS[0])
    sys.modules['runtime_policy'] = policy
    paths = []
    for path, meta in runtime_rows(repo, policy).items():
        if path in TOOLS:
            continue
        if meta.split()[0] not in ('100644', '100755'):
            raise RuntimeError('Unsupported runtime entry: '+path)
        paths.append(path)
    run('git', 'checkout', '--quiet', 'HEAD', '--', *paths, cwd=repo)
    source = repo/APP
    version = (source/'VERSION').read_text().strip()
    bundle = work/'runtime.zip'
    run(sys.executable, repo/TOOLS[1], '--build', 'v'+version+'-build.git.'+sha[:12], '--output', bundle, cwd=repo)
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


def trash_old_files(target, paths):
    """Move paths into one recoverable Trash folder, keeping their layout."""
    folder = Path.home()/'.Trash'/('SSB Speech Lab old files '+time.strftime('%Y-%m-%d %H.%M.%S'))
    n = 1
    while folder.exists():
        n += 1
        folder = folder.with_name(folder.name.split(' (')[0]+f' ({n})')
    print('Moving old files to the Trash:')
    for path in paths:
        print('  ', path.relative_to(target))
        dest = folder/path.relative_to(target)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(dest))


def cleanup(target, policy):
    root = target_receiver(target)
    # Protect user-provided models, the active virtualenv, and one managed rollback.
    preserve = {'.venv', '.ssb-update', '.setup-status.json', 'RELEASE.json'}
    installed_files = set(json.loads((root/'RELEASE.json').read_text())['files'])
    candidates = []
    folders = []
    for directory, dirs, files in os.walk(root, followlinks=False):
        folder = Path(directory)
        for d in list(dirs):
            if (folder/d).is_symlink():
                dirs.remove(d)
                files.append(d)
            elif d == '__pycache__':
                shutil.rmtree(folder/d)  # Python recreates current entries
                dirs.remove(d)
            elif folder == root and d.startswith('.ssb-venv-backup-'):
                dirs.remove(d)
                candidates.append(folder/d)  # replaced environment; setup has succeeded
            elif folder == root and d in preserve | {'.ssb-git-updater'}:
                dirs.remove(d)
        folders += [folder/d for d in dirs]
        for f in files:
            p = folder/f
            rel = p.relative_to(root)
            if rel.parts[0] in preserve:
                continue
            name = rel.as_posix()
            if name in installed_files:
                continue
            if name.startswith('hamlib/bin/') and policy.runtime_file(name):
                continue  # preserve Hamlib programs added for this computer
            if 'models' in rel.parts and p.suffix in ('.pt','.onnx','.pth'):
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
        trash_old_files(target, candidates)
    for folder in reversed(folders):
        if not any(folder.iterdir()):
            folder.rmdir()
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
    fresh = not target.exists()
    if not os.access(target.parent, os.W_OK):
        raise RuntimeError(f'Cannot write to {target.parent}. Move the Manager to another folder and open it again.')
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
    print('\nFinished. Open the application here:\n  ', target)
    if fresh:
        subprocess.run(['/usr/bin/open', '-R', str(target)], check=False)


def uninstall(target):
    root = target_receiver(target)
    if not target.exists():
        print('The application is not installed in', target.parent); return
    updater = load_module('release_update', root/'release_update.py')
    updater.ensure_stopped()
    print('This moves the complete application bundle, including its private environment, to Trash. Personal recordings and settings outside the bundle remain untouched.')
    if input('Type UNINSTALL to confirm: ').strip() == 'UNINSTALL':
        trash(target)


def main():
    if sys.platform != 'darwin':
        raise RuntimeError('This management app is for macOS')
    target = install_target()
    target_receiver(target)
    print('SSB Speech Lab Manager 1.5\nThe application is installed next to this Manager:\n  ', target)
    if OLD_TARGET.exists() and OLD_TARGET != target:
        print('Another copy is installed and will not be changed:\n  ', OLD_TARGET,
              '\nTo update or uninstall that copy, move the Manager into its folder first.')
    print('1. Install / Update and clean unused files\n2. Uninstall application\n3. Exit')
    choice = input('Choose action [1]: ').strip() or '1'
    if choice == '1':
        install_or_update(target)
    elif choice == '2':
        uninstall(target)
    elif choice != '3':
        print('No changes made.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print('Manager error:', describe(exc), file=sys.stderr)
        sys.exit(1)
