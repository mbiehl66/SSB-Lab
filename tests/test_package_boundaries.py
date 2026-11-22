"""Enforce public import boundaries for the SSB application feature packages."""
import ast
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app" / "SSB_Speech_Lab_v4_2_0"
PACKAGE = APP / 'ssb'


def external_imports(path):
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            yield node.module or ''
        elif isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name


class PackageBoundaryTests(unittest.TestCase):
    def test_feature_packages_never_import_implementation_state(self):
        violations = []
        for path in PACKAGE.rglob('*.py'):
            rel = path.relative_to(PACKAGE).parts
            for target in external_imports(path):
                if target.startswith('ssb.suppression.cf.job') and rel[:2] != ('suppression', 'cf'):
                    violations.append((str(path), target))
                if target.startswith('ssb.server.state') and rel[0] != 'server':
                    violations.append((str(path), target))
                if target.startswith('ssb.radio.ic7300.if_auto') and rel[0] != 'radio':
                    violations.append((str(path), target))
                if target.startswith('ssb.radio.ic7300.civ') and rel[0] != 'radio':
                    violations.append((str(path), target))
                if target.startswith('ssb.audio.sources') and rel[0] not in ('audio', 'server'):
                    violations.append((str(path), target))
        self.assertFalse(violations, 'Cross-package private imports: ' + str(violations))

    def test_services_exist_as_explicit_public_modules(self):
        for rel in ('audio/service.py', 'radio/service.py', 'radio/if_audio.py',
                    'suppression/cf/service.py', 'server/network.py', 'server/control.py'):
            with self.subTest(module=rel):
                self.assertTrue((PACKAGE / rel).is_file())


if __name__ == '__main__':
    unittest.main()
