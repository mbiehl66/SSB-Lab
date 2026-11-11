"""Speaker-disjoint SSB speech denoiser evaluation harness.

Generates matched-Gaussian mixtures exactly as specified in the protocol
(300-3100 Hz bandpass, scored-interval RMS calibration, 3 seeds), processes each
mixture through every requested condition, decodes the scored region with
Faster-Whisper base.en, and writes per-observation and pooled CSVs.

Cases run in parallel worker processes (``--jobs``); each worker owns one
CTranslate2 model instance because CTranslate2 and forked children do not mix.
``--noise-file`` swaps the synthetic Gaussian noise for a real recording
(bandpassed, random window per seed, RMS-calibrated on the scored interval).

Engine specs:
  unprocessed | dpdfnet2 | wdsp_standard | wdsp_premium
  wdsp_standard:mask_floor_db=-16,att_ms=10,rel_ms=50[,tau=..,alpha=..,knee_db=..]
"""
import sys, os, csv, io, time, hashlib, argparse, json, re, subprocess, zipfile, zlib
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfilt, resample_poly
import soundfile as sf
from faster_whisper import WhisperModel
from dpdfnet import StreamEnhancer

# ── Configuration ───────────────────────────────────────────────
LAB = Path(__file__).resolve().parent.parent.parent
ROOT = LAB / 'work' / 'gaussian_eval'
ARCHIVE = Path('/Users/mbiehl/Downloads/LibriSpeech/flac version/SSB_LibriSpeech_FLAC_part_04.zip')
DPDF_MODELS = {
    'dpdfnet2_8khz': Path('/Users/mbiehl/Library/Caches/dpdfnet/models/dpdfnet2_8khz.onnx'),
    'dpdfnet8_8khz': Path('/Users/mbiehl/Library/Caches/dpdfnet/models/dpdfnet8_8khz.onnx'),
}
DPDF_MODEL = DPDF_MODELS['dpdfnet2_8khz']
WHISPER_DIR = ROOT / 'whisper_local/models--Systran--faster-whisper-base.en/snapshots/3d3d5dee26484f91867d81cb899cfcf72b96be6c'
WDSP_DIR = LAB / 'experiments/wdsp-gaussian-20261107/linux'

PREV_SPEAKERS = {'260', '3729', '7127'}

DEVELOPMENT_SPEAKERS = [
    ('121', ['test_121_121726_0000', 'test_121_123852_0000']),
    ('1221', ['test_1221_135767_0001', 'test_1221_135767_0000']),
    ('1284', ['test_1284_134647_0000', 'test_1284_1181_0001']),
    ('1995', ['test_1995_1837_0000', 'test_1995_1837_0001']),
    ('2830', ['test_2830_3980_0000', 'test_2830_3980_0001']),
    ('2961', ['test_2961_961_0001', 'test_2961_961_0000']),
]
CONFIRMATION_SPEAKERS = [
    ('3570', ['test_3570_5695_0001', 'test_3570_5695_0000']),
    ('4077', ['test_4077_13751_0000', 'test_4077_13751_0002']),
]
SMOKE_TEST_CLIP = 'test_121_121726_0000'

SNR_LEVELS = [-10, -7.5, -5, -2.5, 0, 2.5, 5]
NOISE_SEEDS_PER_SNR = 3
BAND_SOS = butter(5, [300, 3100], btype='bandpass', fs=8000, output='sos')


# ── Text normalization & scoring ───────────────────────────────
def canonical(s):
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", str(s).lower().replace('\u2019', "'"))


def edits(ref, hyp):
    """Levenshtein edits with S/D/I attribution (same tie-breaking as published benchmark)."""
    m, n = len(ref), len(hyp)
    if m == 0:
        return {'S': 0, 'D': 0, 'I': n, 'WER_pct': 100.0 if n else 0.0}
    prev = [(j, 0, 0, j) for j in range(n + 1)]
    for i, x in enumerate(ref, 1):
        cur = [(i, 0, i, 0)]
        for j, y in enumerate(hyp, 1):
            c, s, d, ins = prev[j - 1]
            diag = (c + 1, s + 1, d, ins) if x != y else (c, s, d, ins)
            c2, s2, d2, ins2 = prev[j]
            delete = (c2 + 1, s2, d2 + 1, ins2)
            c3, s3, d3, ins3 = cur[j - 1]
            insert = (c3 + 1, s3, d3, ins3 + 1)
            cur.append(min((diag, delete, insert), key=lambda t: (t[0], t[3], t[2])))
        prev = cur
    _, s, d, ins = prev[-1]
    return {'S': s, 'D': d, 'I': ins, 'WER_pct': 100 * (s + d + ins) / m}


# ── Corpus access ──────────────────────────────────────────────
_manifest = None
_bounds = None
_clip_cache = {}


def _corpus():
    global _manifest, _bounds
    if _manifest is None:
        z = zipfile.ZipFile(str(ARCHIVE))
        _manifest = list(csv.DictReader(io.TextIOWrapper(
            z.open('SSB_LibriSpeech_FLAC_75s/manifest.csv'), encoding='utf-8')))
        _bounds = list(csv.DictReader(io.TextIOWrapper(
            z.open('SSB_LibriSpeech_FLAC_75s/utterance_boundaries.csv'), encoding='utf-8')))
    return _manifest, _bounds


def load_clip_from_zip(clip_id):
    """Decode a FLAC clip to 8 kHz float32 (deterministic)."""
    if clip_id in _clip_cache:
        return _clip_cache[clip_id]
    z = zipfile.ZipFile(str(ARCHIVE))
    x, sr = sf.read(io.BytesIO(z.read(f'SSB_LibriSpeech_FLAC_75s/test/{clip_id}.flac')), dtype='float32')
    assert sr == 16000 and x.ndim == 1
    y = resample_poly(x, 1, 2).astype(np.float32)
    _clip_cache[clip_id] = y
    return y


def clip_metadata(clip_id):
    mani, bnd = _corpus()
    row = next(r for r in mani if r['clip_id'] == clip_id and r['split'] == 'test')
    scored = [b for b in bnd if b['clip_id'] == clip_id and b.get('scored') == '1']
    if not scored:
        raise ValueError(f'no scored segments for {clip_id}')
    return {
        'speaker_id': row['speaker_id'],
        'eval_start_s': float(scored[0]['start_s']),
        'reference_text': ' '.join(b['reference_text'] for b in scored),
    }


# ── Mixtures ───────────────────────────────────────────────────
_noise_files = {}


def load_noise_file(path):
    """Load an 8 kHz mono noise recording, bandpass it, and cache it."""
    key = str(path)
    buf = _noise_files.get(key)
    if buf is None:
        x, sr = sf.read(key, dtype='float32', always_2d=False)
        if x.ndim > 1:
            x = x.mean(axis=1)
        if sr != 8000:
            g = np.gcd(int(sr), 8000)
            x = resample_poly(x, 8000 // g, int(sr) // g)
        buf = sosfilt(BAND_SOS, np.asarray(x, dtype=np.float32)).astype(np.float32)
        _noise_files[key] = buf
    return buf


def prepare_mixed(clean, snr_db, rng, interval_start=None, noise_file=None):
    """Bandpass speech + noise at target SNR.

    Noise is bandlimited Gaussian, or a real recording tiled/windowed to the
    clip length when ``noise_file`` is given. Calibration is on the scored
    interval when interval_start is given (protocol), else on the full signal
    (legacy parity mode).
    """
    speech = sosfilt(BAND_SOS, clean).astype(np.float32)
    if snr_db is None:
        return speech
    if noise_file:
        buf = load_noise_file(noise_file)
        if len(buf) >= len(speech):
            off = int(rng.integers(0, len(buf) - len(speech) + 1))
            noise = buf[off:off + len(speech)]
        else:
            off = int(rng.integers(0, len(buf)))
            noise = np.tile(buf, int(np.ceil((len(speech) + off) / len(buf))))[off:off + len(speech)]
        noise = np.array(noise, dtype=np.float32)
    else:
        noise = sosfilt(BAND_SOS, rng.standard_normal(len(speech)).astype(np.float32)).astype(np.float32)
    a = 0 if interval_start is None else int(interval_start)
    rms_speech = float(np.sqrt(np.mean(speech[a:].astype(np.float64) ** 2)))
    rms_noise = float(np.sqrt(np.mean(noise[a:].astype(np.float64) ** 2)))
    out = speech + noise * (rms_speech / max(rms_noise, 1e-12) * 10 ** (-snr_db / 20.0))
    return np.asarray(out, dtype=np.float32)


def mixture_seed(sid, clip_id, snr, seed_i, seed_mode):
    if seed_mode == 'reference':
        return 20261106 + int(clip_id.split('_')[1]) * 53
    return zlib.crc32(f'{sid}|{clip_id}|{snr}|{seed_i}'.encode())


# ── Denoisers ──────────────────────────────────────────────────
def dpdf_process(x, model_path=None, model_name='dpdfnet2_8khz'):
    """DPDFNet-2/8, byte-identical to the published harness (800-sample hops, 400-sample alignment)."""
    path = model_path or DPDF_MODELS.get(model_name, DPDF_MODEL)
    eng = StreamEnhancer(model=model_name, onnx_path=str(path))
    out = []
    padded = np.pad(np.asarray(x, dtype=np.float32), (0, 400))
    for off in range(0, len(padded), 800):
        out.append(eng.process(padded[off:off + 800], sample_rate=8000))
    z = np.concatenate(out)
    missing = len(padded) - len(z)
    if not 0 <= missing <= 160:
        raise RuntimeError(f'unexpected DPDF startup deficit {missing}')
    return np.pad(z, (missing, 0)).astype(np.float32)[400:400 + len(x)]


_torch_models = {}
_wdsp = {'lib': None}


def wdsp_init():
    if _wdsp['lib'] is not None:
        return
    import ctypes as C
    P = C.c_double
    lib = C.CDLL(str(WDSP_DIR / 'libwdsp_nnr.so'))
    lib.create_nnr.argtypes = [C.c_int, C.c_int, C.c_int, C.POINTER(P), C.POINTER(P), C.c_int, P, C.c_int]
    lib.create_nnr.restype = C.c_void_p
    lib.setModel_nnr.argtypes = [C.c_void_p, C.c_int]
    lib.setModel_nnr.restype = C.c_int
    lib.getDelay_nnr.argtypes = [C.c_void_p]
    lib.getDelay_nnr.restype = C.c_int
    lib.xnnr.argtypes = [C.c_void_p, C.c_int]
    lib.destroy_nnr.argtypes = [C.c_void_p]
    lib.wdsp_set_params_nnr.argtypes = [C.c_void_p] + [P] * 6
    lib.wdsp_set_params_nnr.restype = None
    lib.SetNNRModelPathSlot.argtypes = [C.c_int, C.c_char_p]
    for slot in (0, 1):
        lib.SetNNRModelPathSlot(slot, str(WDSP_DIR / f'wdsp_nnr_{slot}.bin').encode())
    _wdsp['lib'] = lib


def wdsp_process_8khz(x, slot=0, mask_floor_db=-20.0, block=256,
                      att_ms=0.0, rel_ms=0.0, tau=2.0, alpha=1.0, knee_db=10.0):
    """WDSP 2.11 neural NR at native 16 kHz, delay-compensated, returned at 8 kHz."""
    import ctypes as C
    wdsp_init()
    lib = _wdsp['lib']
    P = C.c_double
    x16 = resample_poly(np.asarray(x, dtype=np.float64), 2, 1)
    inp = np.zeros(2 * block)
    out = np.zeros_like(inp)
    h = lib.create_nnr(1, 0, block,
                       inp.ctypes.data_as(C.POINTER(P)),
                       out.ctypes.data_as(C.POINTER(P)), 16000, mask_floor_db, 0)
    if not h:
        raise RuntimeError('create_nnr returned NULL')
    try:
        lib.wdsp_set_params_nnr(h, float(mask_floor_db), float(att_ms), float(rel_ms),
                                float(tau), float(alpha), float(knee_db))
        if slot:
            if lib.setModel_nnr(h, int(slot)) != slot:
                raise RuntimeError('model slot unavailable')
        delay = lib.getDelay_nnr(h) - block
        n = len(x16)
        padded = np.pad(x16, (0, delay + block + ((block - (n + delay) % block) % block)))
        buf = np.zeros(len(padded))
        for j in range(0, len(padded), block):
            inp[::2] = padded[j:j + block]
            inp[1::2] = 0.0
            lib.xnnr(h, 0)
            buf[j:j + block] = out[::2]
        return resample_poly(buf[delay:delay + n], 1, 2)[:len(x)].astype(np.float32)
    finally:
        lib.destroy_nnr(h)


def parse_engine(spec):
    """'wdsp_standard:mask_floor_db=-16,att_ms=10' -> ('wdsp_standard', {kwargs})."""
    name, _, rest = spec.partition(':')
    kw = {}
    if rest:
        for part in rest.split(','):
            k, _, v = part.partition('=')
            try:
                kw[k.strip()] = float(v)
            except ValueError:
                kw[k.strip()] = v
    return name, kw


def apply_engine(spec, x):
    name, kw = parse_engine(spec)
    if name == 'unprocessed':
        return x
    if name == 'dpdfnet2':
        return dpdf_process(x)
    if name == 'dpdfnet8_ft8k':
        step_k = int(kw.get('step', 0) or 0)
        onnx = LAB / f'experiments/dpdfnet-ssb-finetune-20261109/checkpoints/8k_{step_k}.onnx'
        return dpdf_process(x, model_path=onnx, model_name='dpdfnet8_8khz')
    if name == 'dpdfnet8_16k_stream':
        step_k = int(kw.get('step', 0) or 0)
        onnx = LAB / f'experiments/dpdfnet-ssb-finetune-20261109/checkpoints/step{step_k}.onnx'
        return dpdf_process(x, model_path=onnx, model_name='dpdfnet8')
    if name == 'dpdfnet8_16k':
        # 16 kHz PyTorch DPDFNet-8 (the trainable variant). step=0 uses the
        # pretrained checkpoint; step=N loads checkpoints/dpdfnet8_ssb_stepN.pth.
        import torch
        from scipy.signal import resample_poly
        import importlib.util
        sys.path.insert(0, str(LAB / 'experiments/dpdfnet-ssb-finetune-20261109/vendor/DPDFNet/model'))
        _spec = importlib.util.spec_from_file_location(
            'dpdfnet_train_model',
            LAB / 'experiments/dpdfnet-ssb-finetune-20261109/vendor/DPDFNet/model/dpdfnet.py')
        _mod = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_mod)
        DPDFNet = _mod.DPDFNet
        step_k = int(kw.get('step', 0) or 0)
        key = f'base' if step_k == 0 else f'step{step_k}'
        model = _torch_models.get(key)
        if model is None:
            model = DPDFNet(dprnn_num_blocks=8)
            if step_k == 0:
                from huggingface_hub import hf_hub_download
                ck = hf_hub_download('Ceva-IP/DPDFNet', 'checkpoints/dpdfnet8.pth',
                                     cache_dir='/Users/mbiehl/.cache/dpdfnet-train')
            else:
                ck = LAB / f'experiments/dpdfnet-ssb-finetune-20261109/checkpoints/dpdfnet8_ssb_step{step_k}.pth'
            model.load_state_dict(torch.load(ck, map_location='cpu', weights_only=True), strict=True)
            model.eval()
            _torch_models[key] = model
        up = resample_poly(np.asarray(x, dtype=np.float32), 2, 1).astype(np.float32)
        with torch.no_grad():
            y16 = model(torch.from_numpy(up)[None])[0][0].numpy()
        down = resample_poly(y16, 1, 2).astype(np.float32)
        if len(down) < len(x):
            down = np.pad(down, (0, len(x) - len(down)))
        return down[:len(x)]
    if name == 'dpdfnet2_8khz':
        return dpdf_process(x, model_name='dpdfnet2_8khz')
    if name == 'dpdfnet8':
        return dpdf_process(x, model_name='dpdfnet8_8khz')
    if name == 'dpdfnet8_attn':
        import sys as _sys, types as _types
        if 'librosa' not in _sys.modules:
            _stub = _types.ModuleType('librosa')
            def _no_resample(*a, **k):
                raise RuntimeError('resample not used at native 8 kHz')
            _stub.resample = _no_resample
            _sys.modules['librosa'] = _stub
        import dpdfnet as _d
        attn = kw.get('attn', 'none')
        limit = None if attn is None or str(attn).lower() == 'none' else float(attn)
        return np.asarray(_d.enhance(np.asarray(x, dtype=np.float32), 8000,
                                    model='dpdfnet8_8khz', attn_limit_db=limit), dtype=np.float32)
    if name == 'dpdfnet8_blend':
        wet = float(kw.get('wet', 1.0))
        y = dpdf_process(x, model_name='dpdfnet8_8khz')
        return np.asarray(wet * y + (1.0 - wet) * x, dtype=np.float32)
    if name in ('wdsp_standard', 'wdsp_premium'):
        return wdsp_process_8khz(x, slot=0 if name == 'wdsp_standard' else 1, **kw)
    if name == 'cf3':
        sys.path.insert(0, str(LAB / 'experiments/cf3-tuning-20261108'))
        import cf3
        params = dict(kw)
        order = tuple(str(params.pop('order', 'spectral|mask|multi')).split('|'))
        strengths = {k[2:]: v for k, v in params.items() if k.startswith('s_')}
        return cf3.process(x, order=order, strengths=strengths or None)
    if name in ('dpdfnet8_floor', 'floor_then_dpdfnet8'):
        snr_db = float(kw.get('snr', 20.0))

        def add_floor(y, ref_rms):
            y = np.asarray(y, dtype=np.float32)
            seed = int(hashlib.sha256(y.tobytes()).hexdigest()[:8], 16)
            rng = np.random.default_rng(seed)
            n = sosfilt(BAND_SOS, rng.standard_normal(len(y)).astype(np.float32)).astype(np.float32)
            noi = float(np.sqrt(np.mean(n.astype(np.float64) ** 2))) + 1e-12
            target = ref_rms * 10 ** (-snr_db / 20)
            return (y + n * (target / noi)).astype(np.float32)

        ref = float(np.sqrt(np.mean(np.asarray(x, dtype=np.float64) ** 2))) + 1e-12
        if name == 'dpdfnet8_floor':
            return add_floor(dpdf_process(x, model_name='dpdfnet8_8khz'), ref)
        return dpdf_process(add_floor(x, ref), model_name='dpdfnet8_8khz')
    if name == 'cf3_then_dpdf8':
        sys.path.insert(0, str(LAB / 'experiments/cf3-tuning-20261108'))
        import cf3
        params = dict(kw)
        order = tuple(str(params.pop('order', 'spectral|multi|mask')).split('|'))
        strengths = {k[2:]: v for k, v in params.items() if k.startswith('s_')}
        y = cf3.process(x, order=order, strengths=strengths or None)
        return dpdf_process(y, model_name='dpdfnet8_8khz')
    if name == 'specbleach':
        sys.path.insert(0, str(LAB / 'experiments/specbleach-gaussian-20261108'))
        import sb
        return sb.process(x, sample_rate=8000, **kw)
    raise ValueError(f'unknown engine {spec!r}')


# ── ASR ────────────────────────────────────────────────────────
_asr = {}


def transcribe(y_8k, start_s, beam_size=5):
    """Decode the scored region only (matches the published harness exactly)."""
    mod = _asr.get('m')
    if mod is None:
        mod = WhisperModel(str(WHISPER_DIR), device='cpu', compute_type='int8',
                           cpu_threads=1, num_workers=1)
        _asr['m'] = mod
    y16 = resample_poly(y_8k.astype(np.float64), 2, 1).astype(np.float32)
    y16 = y16[round(start_s * 16000):]
    segs, _ = mod.transcribe(y16, language='en', task='transcribe', beam_size=beam_size,
                             temperature=0, condition_on_previous_text=False,
                             vad_filter=False, word_timestamps=False)
    return ' '.join(s.text.strip() for s in segs)


# ── One case = one (clip, SNR, seed) across all engines ────────
def run_case(spec):
    clip_id, snr, seed_i, seed_mode, engines, beam_size, max_seconds, noise_file = spec
    meta = clip_metadata(clip_id)
    sid = meta['speaker_id']
    clean = load_clip_from_zip(clip_id)
    istart = round(meta['eval_start_s'] * 8000)
    ref_text = meta['reference_text']
    if max_seconds:
        # A window shorter than one utterance cannot be scored against
        # utterance-level references: snapping is required, otherwise the
        # reference silently falls back to the whole passage and every
        # hypothesis looks like ~95% deletions.
        cut = meta['eval_start_s'] + max_seconds
        _, bnd = _corpus()
        scored = [b for b in bnd if b['clip_id'] == clip_id and b.get('scored') == '1']
        keep = [b for b in scored if float(b['start_s']) < cut]
        if keep:
            # Extend audio to the end of the last overlapping utterance so the
            # hypothesis and reference cover exactly the same speech.
            limit = round(float(keep[-1]['end_s']) * 8000)
            if len(clean) > limit:
                clean = clean[:limit]
            ref_text = ' '.join(b['reference_text'] for b in keep)
        else:
            limit = istart + int(max_seconds * 8000)
            if len(clean) > limit:
                clean = clean[:limit]
    cal_start = None if seed_mode == 'reference' else istart

    seed = mixture_seed(sid, clip_id, snr, seed_i, seed_mode)
    mixed = prepare_mixed(clean, snr, np.random.default_rng(seed),
                          interval_start=cal_start, noise_file=noise_file)
    ih = hashlib.sha256(mixed.tobytes()).hexdigest()

    speech = prepare_mixed(clean, None, None)
    noise_actual = mixed - speech
    actual = 20 * np.log10(
        np.sqrt(np.mean(speech[istart:].astype(np.float64) ** 2)) /
        np.sqrt(np.mean(noise_actual[istart:].astype(np.float64) ** 2)))

    ref_words = canonical(ref_text)
    rows = []
    for eng in engines:
        t0 = time.time()
        y = apply_engine(eng, mixed)
        hyp = transcribe(y, meta['eval_start_s'], beam_size=beam_size)
        hyp_words = canonical(hyp)
        r = edits(ref_words, hyp_words)
        rows.append({
            'clip_id': clip_id, 'speaker_id': sid, 'snr_db': snr,
            'actual_eval_snr_db': round(float(actual), 4),
            'noise_seed': seed_i, 'rng_seed': seed, 'condition': eng,
            'eval_start_s': meta['eval_start_s'], 'input_sha256': ih,
            'S': r['S'], 'D': r['D'], 'I': r['I'], 'WER_pct': round(r['WER_pct'], 4),
            'reference_words': len(ref_words),
            'first_word_hit': int(bool(hyp_words) and bool(ref_words) and hyp_words[0] == ref_words[0]),
            'hypothesis': hyp, 'reference_text': ref_text,
            'seconds': round(time.time() - t0, 2),
        })
    return rows


# ── Orchestration ──────────────────────────────────────────────
def run_evaluation(eval_mode, engines=None, beam_size=2, snrs=None,
                   only_clips=None, seed_mode='disjoint', n_seeds=None,
                   jobs=4, out_name=None, max_cases=None, max_seconds=None,
                   noise_file=None):
    global NOISE_SEEDS_PER_SNR
    if engines is None:
        engines = ['unprocessed', 'dpdfnet2', 'wdsp_standard', 'wdsp_premium']
    if snrs is None:
        snrs = SNR_LEVELS
    if n_seeds is not None:
        NOISE_SEEDS_PER_SNR = int(n_seeds)

    if eval_mode == 'develop':
        speakers = DEVELOPMENT_SPEAKERS
    elif eval_mode == 'confirm':
        speakers = CONFIRMATION_SPEAKERS
    elif eval_mode == 'smoke':
        speakers = [('TEST', list(only_clips) if only_clips else [SMOKE_TEST_CLIP])]
    else:
        raise ValueError(eval_mode)

    cases = []
    for sid, clips in speakers:
        for clip_id in clips:
            if only_clips and clip_id not in only_clips:
                continue
            for snr in snrs:
                for seed_i in range(NOISE_SEEDS_PER_SNR):
                    cases.append((clip_id, snr, seed_i, seed_mode, tuple(engines),
                                  beam_size, max_seconds, noise_file))
    if max_cases:
        cases = cases[:max_cases]

    if noise_file and not out_name:
        out_name = f'{eval_mode}_beam{beam_size}_noise-{Path(noise_file).stem}'
    out_dir = ROOT / 'ssb_disjoint_results' / (out_name or f'{eval_mode}_beam{beam_size}')
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / 'observations.csv'

    print(f"\n{'='*66}\nEVALUATION {eval_mode} | engines={engines} | beam={beam_size}\n"
          f"cases={len(cases)} | seeds/SNR={NOISE_SEEDS_PER_SNR} | jobs={jobs} | seed_mode={seed_mode}\n{'='*66}", flush=True)

    rows = []

    def persist():
        if not rows:
            return
        with open(csv_path, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    t0 = time.time()
    if jobs == 1:
        wdsp_init()
        for i, c in enumerate(cases, 1):
            rows += run_case(c)
            persist()
            print(f'  case {i}/{len(cases)} {c[0]} snr={c[1]:+.1f} seed={c[2]} '
                  f'({time.time()-t0:.0f}s)', flush=True)
    else:
        import concurrent.futures as cf
        with cf.ProcessPoolExecutor(max_workers=jobs) as pool:
            futs = {pool.submit(run_case, c): c for c in cases}
            for i, fut in enumerate(cf.as_completed(futs), 1):
                c = futs[fut]
                try:
                    rows += fut.result()
                except Exception as e:
                    print('ERROR', c[0], c[1], c[2], repr(e), flush=True)
                persist()
                if i % 5 == 0 or i == len(cases):
                    print(f'  case {i}/{len(cases)} ({time.time()-t0:.0f}s)', flush=True)

    persist()
    import pandas as pd
    df = pd.DataFrame(rows)
    agg = df.groupby(['snr_db', 'condition'], as_index=False).agg(
        n_clips=('clip_id', lambda x: x.nunique()),
        n_ref=('reference_words', 'sum'),
        S=('S', 'sum'), D=('D', 'sum'), I=('I', 'sum'),
        first_word=('first_word_hit', 'mean'))
    agg['WER_pct'] = 100 * (agg['S'] + agg['D'] + agg['I']) / agg['n_ref']
    agg.to_csv(out_dir / 'pooled_wer.csv', index=False)

    print(f"\nSaved {csv_path}")
    print(agg.to_string(index=False))
    print(f'elapsed {time.time()-t0:.0f}s', flush=True)
    return rows, agg


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='Speaker-disjoint SSB denoiser evaluation')
    p.add_argument('--eval', choices=['develop', 'confirm', 'smoke'], default='smoke')
    p.add_argument('--engines', nargs='+', default=['unprocessed', 'dpdfnet2', 'wdsp_standard', 'wdsp_premium'])
    p.add_argument('--snrs', type=float, nargs='+', default=None)
    p.add_argument('--clips', nargs='+', default=None)
    p.add_argument('--beam', type=int, default=2)
    p.add_argument('--seed-mode', choices=['disjoint', 'reference'], default='disjoint')
    p.add_argument('--seeds', type=int, default=None)
    p.add_argument('--jobs', type=int, default=4)
    p.add_argument('--out-name', default=None)
    p.add_argument('--max-cases', type=int, default=None)
    p.add_argument('--max-seconds', type=float, default=None,
                   help='truncate clip to eval_start + N seconds (screening only)')
    p.add_argument('--noise-file', default=None,
                   help='real noise recording (8 kHz mono preferred) instead of Gaussian')
    a = p.parse_args()
    run_evaluation(a.eval, a.engines, a.beam, a.snrs, a.clips, a.seed_mode,
                   a.seeds, a.jobs, a.out_name, a.max_cases, a.max_seconds,
                   a.noise_file)
