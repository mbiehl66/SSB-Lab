import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

P = Path(__file__).resolve().parents[1] / 'app/SSB_Speech_Lab_v4_2_0/release_update.py'
spec = importlib.util.spec_from_file_location('release_update', P)
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)

class Updates(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.root = Path(self.t.name) / 'app'
        self.root.mkdir()
        self.old = self.release('one', {'obsolete.py': b'old'})
        self.new = self.release('two', {'new.py': b'new'})
        m, data = u.read_bundle(self.old)
        u.install_files(self.root, {'files': {}}, m, data)
        self.local = self.root / 'ssb/suppression/neural/models/personal.onnx'
        self.local.parent.mkdir(parents=True)
        self.local.write_bytes(b'private')
        (self.root / '.venv').mkdir()
        (self.root / '.venv/marker').write_bytes(b'env')

    def release(self, build, extra, broken=False):
        f = {n: b'# dummy' for n in u.REQUIRED}
        f.update({'app.py': build.encode(), 'VERSION': b'4.6.00\n', 'build_worklets.py': b'raise SystemExit(1)\n' if broken else b'raise SystemExit(0)\n', **extra})
        m = {'schema': 1, 'build': build, 'commit': build, 'files': {n: {'sha256': u.digest(v), 'mode': 0o755 if n.endswith('.command') else 0o644} for n,v in f.items()}}
        p = Path(self.t.name) / (build + '.zip')
        u.write_bundle(p,m,f)
        return p

    def test_update_rollback_preserve(self):
        self.assertTrue(u.apply(self.root,self.new))
        self.assertEqual((self.root/'app.py').read_bytes(),b'two')
        self.assertFalse((self.root/'obsolete.py').exists())
        self.assertEqual(self.local.read_bytes(),b'private')
        self.assertEqual((self.root/'.venv/marker').read_bytes(),b'env')
        self.assertFalse(u.apply(self.root,self.new))
        u.rollback(self.root)
        self.assertTrue((self.root/'obsolete.py').is_file())
        self.assertFalse((self.root/'new.py').exists())
        self.assertEqual(self.local.read_bytes(),b'private')
        u.rollback(self.root)
        self.assertEqual((self.root/'app.py').read_bytes(),b'two')

    def test_collision(self):
        (self.root/'new.py').write_bytes(b'my code')
        with self.assertRaises(RuntimeError):u.apply(self.root,self.new)
        self.assertEqual((self.root/'new.py').read_bytes(),b'my code')

    def test_modified(self):
        (self.root/'app.py').write_bytes(b'my code')
        with self.assertRaises(RuntimeError):u.apply(self.root,self.new)

    def test_failed_check_restores(self):
        bad=self.release('bad',{'new.py':b'new'},broken=True)
        with self.assertRaises(Exception):u.apply(self.root,bad)
        self.assertEqual(u.current(self.root)[0]['build'],'one')
        self.assertFalse((self.root/'new.py').exists())

    def test_interrupted_recovery(self):
        state=self.root/u.STATE;state.mkdir()
        (state/'transaction.zip').write_bytes(self.old.read_bytes())
        m,data=u.read_bundle(self.new)
        (state/'incoming.json').write_text(json.dumps(m))
        u.install_files(self.root,u.read_bundle(self.old)[0],m,data)
        u.rollback(self.root)
        self.assertEqual(u.current(self.root)[0]['build'],'one')
        self.assertEqual(self.local.read_bytes(),b'private')

    def test_bad_archive(self):
        p=Path(self.t.name)/'badpath.zip'
        with zipfile.ZipFile(p,'w') as z:z.writestr(u.PREFIX+'../escape',b'bad')
        with self.assertRaises(ValueError):u.read_bundle(p)

    def test_symlink(self):
        (self.root/'new.py').symlink_to(self.local)
        with self.assertRaises(ValueError):u.apply(self.root,self.new)
        self.assertEqual(self.local.read_bytes(),b'private')

    def test_bad_checksum(self):
        m,data=u.read_bundle(self.new);data['app.py']=b'tampered'
        p=Path(self.t.name)/'tampered.zip';u.write_bundle(p,m,data)
        with self.assertRaises(ValueError):u.apply(self.root,p)
        self.assertEqual(u.current(self.root)[0]['build'],'one')

if __name__=='__main__':unittest.main()
