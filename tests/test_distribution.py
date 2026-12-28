"""Standalone installer regression tests; no network, hardware or macOS required."""
import hashlib
import importlib.util
import io
from pathlib import Path
import os
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

TOOLS = Path(__file__).resolve().parents[1]/'tools/distribution'


def module(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS/(name+'.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


manager = module('manager')
builder = module('build_manager')
BLANKER = 'ssb/interference/noise_blanking.js'


class SnapshotTests(unittest.TestCase):
    """Run the real publisher and Manager download against local Git repositories."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        env = {'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1',
               'GIT_AUTHOR_NAME': 'Test', 'GIT_AUTHOR_EMAIL': 'test@example.invalid',
               'GIT_COMMITTER_NAME': 'Test', 'GIT_COMMITTER_EMAIL': 'test@example.invalid'}
        environment = patch.dict(os.environ, env)
        environment.start()
        self.addCleanup(environment.stop)
        self.origin = self.temp/'origin.git'
        self.main = self.temp/'main'
        self.git('init', '--quiet', '--bare', self.origin, cwd=self.temp)
        self.git('config', 'uploadpack.allowFilter', 'true', cwd=self.origin)
        self.git('init', '--quiet', self.main, cwd=self.temp)
        self.git('checkout', '--quiet', '-b', 'main')
        self.git('remote', 'add', 'origin', self.origin.as_uri())
        tools = self.main/'tools/distribution'
        tools.mkdir(parents=True)
        for name in ('runtime_policy.py', 'build_app.py', 'publish_app_branch.py'):
            shutil.copy(TOOLS/name, tools/name)
        self.app = self.main/manager.APP
        for name in ('app.py', 'build_worklets.py', 'Run.command', 'Update.command',
                     'Rollback.command', 'Update_or_Run_v4_2.command', BLANKER):
            self.write(self.app/name, 'original ' + name + '\n')
        self.write(self.app/'VERSION', '4.6.02\n')
        shutil.copy(TOOLS.parents[1]/manager.APP/'release_update.py', self.app/'release_update.py')
        self.write(self.main/'README.md', '# SSB Speech Lab\n')
        self.first = self.commit()
        subprocess.run([sys.executable, tools/'publish_app_branch.py'], check=True, capture_output=True)

    def git(self, *args, cwd=None):
        return subprocess.run(['git', *map(str, args)], cwd=cwd or self.main, check=True,
                              capture_output=True, text=True).stdout.strip()

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '--quiet', '-m', 'change')
        self.git('push', '--quiet', 'origin', 'main')
        return self.git('rev-parse', 'HEAD')

    def download(self):
        """Return the manifest, files and branches cloned with file contents."""
        clones = []
        original = manager.run

        def run(*args, **kwargs):
            if 'clone' in args and '--filter=blob:none' not in args:
                clones.append(args[args.index('--branch')+1])
            return original(*args, **kwargs)

        with tempfile.TemporaryDirectory(dir=self.temp) as work, \
                patch.object(manager, 'REPO', self.origin.as_uri()), patch.object(manager, 'run', run), \
                patch('socket.socket.connect_ex', return_value=1), \
                patch.dict(sys.modules), patch('sys.stdout', io.StringIO()):
            _, _, manifest, data = manager.clone_runtime(Path(work))
        return manifest, data, clones

    def test_current_snapshot_is_used(self):
        manifest, _, clones = self.download()
        self.assertEqual((manifest['commit'], clones), (self.first, ['app-only']))

    def test_documentation_change_keeps_snapshot(self):
        self.write(self.main/'docs/NOTES.md', 'research only\n')
        self.commit()
        manifest, _, clones = self.download()
        self.assertEqual((manifest['commit'], clones), (self.first, ['app-only']))

    def test_one_character_algorithm_change_is_delivered(self):
        self.write(self.app/BLANKER, 'const threshold = 3.1;\n')
        self.commit()
        subprocess.run([sys.executable, self.main/'tools/distribution/publish_app_branch.py'],
                       check=True, capture_output=True)
        self.write(self.app/BLANKER, 'const threshold = 3.2;\n')
        latest = self.commit()  # the snapshot still holds 3.1
        manifest, data, clones = self.download()
        self.assertEqual(data[BLANKER], b'const threshold = 3.2;\n')
        self.assertEqual((manifest['commit'], clones), (latest, ['app-only', 'main']))

    def test_added_and_deleted_algorithm_files_are_delivered(self):
        (self.app/BLANKER).unlink()
        self.write(self.app/'ssb/interference/new_blanker.js', 'new\n')
        self.commit()
        _, data, _ = self.download()
        self.assertNotIn(BLANKER, data)
        self.assertEqual(data['ssb/interference/new_blanker.js'], b'new\n')


class DistributionTests(unittest.TestCase):
    def test_installer_archive(self):
        data = builder.bundle()
        self.assertEqual(data, builder.bundle())
        self.assertEqual(data, builder.DOWNLOAD.read_bytes())
        self.assertEqual(hashlib.sha256(data).hexdigest(), builder.DOWNLOAD.with_name(builder.ASSET+'.sha256').read_text().split()[0])
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(len(z.namelist()), 6)
            prefix = builder.NAME+'/Contents/'
            self.assertEqual(z.read(prefix+'Resources/ensure_python.zsh'), (TOOLS/'ensure_python.zsh').read_bytes())
            self.assertEqual(z.read(prefix+'Resources/manager.py'), (TOOLS/'manager.py').read_bytes())
            self.assertEqual(z.read(prefix+'Resources/Manage.command'), (TOOLS/'Manage.command').read_bytes())
            self.assertEqual(plistlib.loads(z.read(prefix+'Info.plist'))['CFBundleExecutable'], 'launch')
            self.assertEqual(plistlib.loads(z.read(prefix+'Info.plist'))['LSMinimumSystemVersion'], '10.15')
            for name in ('MacOS/launch', 'Resources/Manage.command'):
                self.assertTrue(stat.S_IMODE(z.getinfo(prefix+name).external_attr >> 16) & 0o111)
            self.assertFalse(any(n.endswith(('.onnx', '.pt')) or 'experiments/' in n for n in z.namelist()))

    def test_default_action(self):
        with patch.object(manager.sys,'platform','darwin'), patch.object(manager,'installed_copies', return_value=[Path('/x/SSB Speech Lab.app')]), patch.object(manager,'target_receiver'), patch.object(manager,'install_or_update') as install, patch('builtins.input', return_value=''):
            manager.main()
            install.assert_called_once_with(Path('/x/SSB Speech Lab.app'))

    def test_original_checkpoint_not_retained(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for name, digest in manager.ARCHIVED_CHECKPOINTS.items():
                p = root/name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b'placeholder')
                old = {'files': {name: {'sha256': digest}}}
                new = {'files': {}}
                data = {}
                manager.retain_local_models(root,old,new,data)
                self.assertEqual(new['files'], {})
                self.assertEqual(data, {})

    def test_custom_checkpoint_retained(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            name = next(iter(manager.LOCAL_MODELS))
            p = root/name
            p.parent.mkdir(parents=True)
            p.write_bytes(b'custom')
            old = {'files': {name: {'sha256': hashlib.sha256(b'custom').hexdigest()}}}
            new, data = {'files': {}}, {}
            manager.retain_local_models(root,old,new,data)
            self.assertEqual(data[name], b'custom')
            self.assertEqual(new['files'][name], old['files'][name])

    def test_failed_command_message_is_short(self):
        error = subprocess.CalledProcessError(128, ['git', 'checkout', 'HEAD', '--', *map(str, range(200))])
        self.assertEqual(manager.describe(error), 'git checkout failed with exit code 128. See the message above.')

    def test_cleanup_moves_only_old_files_to_trash(self):
        model = 'ssb/suppression/neural/models/my_own.onnx'
        keep = {'app.py', 'ssb/config.py', model, 'hamlib/bin/darwin-x86_64/rigctld', '.venv/lib/module.py',
                '.ssb-update/previous.zip', '.setup-status.json', 'RELEASE.json'}
        old = {'ssb/interference/old_blanker.js', 'removed_feature/notes/readme.md',
               '.ssb-venv-backup-abc/venv/pyvenv.cfg', '.ssb-git-updater/old.zip'}
        caches = {'ssb/__pycache__/config.pyc', 'ssb/gone/__pycache__/gone.pyc'}
        with tempfile.TemporaryDirectory() as td:
            home = Path(td).resolve()
            target = home/'SSB Speech Lab.app'
            root = target/manager.REL
            for name in keep | old | caches:
                (root/name).parent.mkdir(parents=True, exist_ok=True)
                (root/name).write_text(name)
            (root/'RELEASE.json').write_text('{"files": {"app.py": {}, "ssb/config.py": {}}}')

            def files(folder):
                return {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()}

            with patch.object(manager.Path, 'home', return_value=home), \
                    patch('builtins.input', side_effect=AssertionError('cleanup must not ask')), \
                    patch('sys.stdout', io.StringIO()):
                manager.cleanup(target, module('runtime_policy'))
                manager.cleanup(target, module('runtime_policy'))  # nothing left to do
            self.assertEqual(files(root), keep)
            trashed, = (home/'.Trash').iterdir()
            self.assertEqual(files(trashed/manager.REL), old)
            for name in ('removed_feature', 'ssb/gone'):
                self.assertFalse((root/name).exists())

    def test_install_location(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            applications, home = root/'Applications', root/'home'
            applications.mkdir()
            app = manager.APP_NAME

            def add(target):
                (target/manager.REL).mkdir(parents=True)
                (target/manager.REL/'app.py').touch()
                return target

            moved = add(root/'Radio'/app)
            trashed = add(home/'.Trash'/app)
            spotlight = subprocess.CompletedProcess([], 0, '')
            with patch.object(manager, 'APPLICATIONS', applications), \
                    patch.object(manager.Path, 'home', return_value=home), \
                    patch.object(manager.subprocess, 'run', side_effect=lambda *a, **k: spotlight):
                self.assertEqual(manager.installed_copies(), [])
                self.assertEqual(manager.default_target(), applications/app)
                with patch.object(manager.os, 'access', return_value=False):
                    self.assertEqual(manager.default_target(), home/'Applications'/app)
                spotlight.stdout = f'{trashed}\n{moved}\n'
                self.assertEqual(manager.installed_copies(), [moved])
                media = add(applications/'Media'/app)
                spotlight.stdout += f'{media}\n'
                self.assertEqual(manager.installed_copies(), [media, moved])

    def test_uninstall_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td)/'SSB Speech Lab.app'
            (target/manager.REL).mkdir(parents=True)
            (target/manager.REL/'app.py').touch()
            with patch.object(manager, 'load_module'), patch.object(manager, 'trash') as trash, patch('builtins.input',return_value=''):
                manager.uninstall(target)
                trash.assert_not_called()


if __name__ == '__main__':
    unittest.main()
