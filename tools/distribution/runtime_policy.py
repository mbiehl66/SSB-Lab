"""Runtime-only application distribution policy (no research datasets or results)."""
from pathlib import PurePosixPath

ROOT_FILES = frozenset({
    'app.py', 'VERSION', 'README.md', 'CHANGELOG.md', 'LICENSE.md', 'THIRD_PARTY_NOTICES.md', 'DPDFNET_LICENSE',
    'bootstrap_environment.py', 'build_worklets.py', 'release_update.py',
    'requirements-core.txt', 'requirements-neural.txt', 'python_for_bootstrap.zsh',
    'Run.command', 'Update.command', 'Rollback.command',
    'Run_with_Network_Access.command', 'Update_or_Run_v4_2.command',
})
MODELS = frozenset({
    'ssb/digital/models/deepcw/model.onnx',
    'ssb/digital/models/deepcw/model.onnx.json',
    'ssb/digital/models/deepcw/model_narrow.onnx',
    'ssb/digital/models/deepcw/model_narrow.onnx.json',
    'ssb/digital/models/deepcw/LICENSE',
    'ssb/suppression/neural/models/dpdfnet8_ssb_step1000.onnx',
    'ssb/suppression/neural/models/dpdfnet2_highrange_step25.onnx',
    'ssb/suppression/neural/models/vad_v7_cnn_gru.onnx',
    'ssb/suppression/neural/models/vad_v12_norm.onnx',
})
LOCAL_MODELS = frozenset(x for x in MODELS if x.endswith('.pt'))

def runtime_file(name):
    p = PurePosixPath(name)
    if p.is_absolute() or str(p) != name or not p.parts or any(x.startswith('.') or x == '__pycache__' for x in p.parts):
        return False
    if name in ROOT_FILES or name in MODELS:
        return True
    if any(x in {'models', 'tests', 'experiments', 'research', 'datasets', 'results'} for x in p.parts):
        return False
    if p.parts[0] == 'ssb':
        return p.suffix in {'.py', '.js', '.html', '.css'}
    if p.parts[0] == 'worklets':
        return p.suffix == '.js'
    if p.parts[0] == 'plugins':
        return p.suffix == '.py' or len(p.parts) == 3 and p.name in {'LICENSE', 'README.md'}
    if p.parts[0] == 'hamlib':
        return (name.startswith('hamlib/profiles/') and p.suffix == '.json'
                or name.startswith('hamlib/bin/licenses/')
                or name.startswith('hamlib/bin/') and (p.name in {'rigctl','rigctld','rigctl.exe','rigctld.exe'} or p.suffix in {'.dylib','.dll','.so'}))
    return False
