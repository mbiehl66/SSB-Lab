"""Archive exact environment provenance for the run (Step 1 acceptance artifact)."""
import hashlib, json, platform, subprocess, sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent.parent
WDSP_DIR = LAB / 'experiments/wdsp-gaussian-20261107/linux'
OUT = LAB / 'work/gaussian_eval/ssb_disjoint_results/protocol'


def sha(p, limit=None):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def cmd(*args):
    try:
        return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT).strip()
    except Exception as e:
        return f'ERROR {e}'


def main():
    import numpy, scipy, soundfile, faster_whisper, ctranslate2, onnxruntime
    import dpdfnet
    mods = {
        'python': sys.version.split()[0],
        'python_executable': sys.executable,
        'platform': platform.platform(),
        'machine': platform.machine(),
        'numpy': numpy.__version__,
        'scipy': scipy.__version__,
        'soundfile': soundfile.__version__,
        'faster_whisper': faster_whisper.__version__,
        'ctranslate2': ctranslate2.__version__,
        'onnxruntime': onnxruntime.__version__,
        'ffmpeg': cmd('ffmpeg', '-version').splitlines()[0],
        'gcc': cmd('gcc', '--version').splitlines()[0],
        'fftw3': cmd('brew', 'list', '--versions', 'fftw'),
    }
    artifacts = {}
    for name in ('libwdsp_nnr.so', 'wdsp_nnr_0.bin', 'wdsp_nnr_1.bin'):
        p = WDSP_DIR / name
        artifacts[name] = {'bytes': p.stat().st_size, 'sha256': sha(p)}
    wh = LAB / 'work/gaussian_eval/whisper_local/models--Systran--faster-whisper-base.en/snapshots/3d3d5dee26484f91867d81cb899cfcf72b96be6c/model.bin'
    artifacts['whisper_model.bin'] = {'bytes': wh.stat().st_size, 'sha256': sha(wh)}
    dpdf = Path('/Users/mbiehl/Library/Caches/dpdfnet/models/dpdfnet2_8khz.onnx')
    artifacts['dpdfnet2_8khz.onnx'] = {'bytes': dpdf.stat().st_size, 'sha256': sha(dpdf)}

    payload = {'modules': mods, 'artifacts': artifacts}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'environment.json').write_text(json.dumps(payload, indent=2))
    print(json.dumps(payload, indent=2))


if __name__ == '__main__':
    main()
