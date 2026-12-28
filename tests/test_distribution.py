"""Standalone installer regression tests; no network, hardware or macOS required."""
import hashlib
import importlib.util
import io
from pathlib import Path
import plistlib
import stat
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
        with patch.object(manager.sys,'platform','darwin'), patch.object(manager,'target_receiver'), patch.object(manager,'install_or_update') as install, patch('builtins.input', return_value=''):
            manager.main()
            install.assert_called_once_with(manager.TARGET)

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

    def test_stale_snapshot_uses_one_complete_download(self):
        # A blob-filtered clone makes Git fetch each file separately, which
        # exceeds the default macOS open-file limit.
        calls = []

        class Stop(Exception):
            pass

        def run(*args, cwd=None, capture=False):
            calls.append([str(a) for a in args])
            if 'ls-remote' in args:
                return b'current\trefs/heads/main\n'
            if 'clone' in args and 'app-only' in args:
                args[-1].mkdir()
                (args[-1]/'SOURCE_COMMIT').write_text('stale\n')
            elif 'clone' in args:
                raise Stop

        with tempfile.TemporaryDirectory() as td, patch.object(manager, 'run', run), \
                patch.object(manager.shutil, 'which', lambda name: None if name == 'gh' else '/usr/bin/git'):
            with self.assertRaises(Stop):
                manager.clone_runtime(Path(td))
        fallback = calls[-1]
        self.assertIn('main', fallback)
        self.assertIn('--depth=1', fallback)
        self.assertFalse([a for a in fallback if a.startswith('--filter')])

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
