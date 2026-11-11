"""Port of the app's conventional three-stage suppressor (live_worklet.js).

Stages: spectral (Berouti-style), mask (presence-mask), multi (multi-frame
Wiener). Same constants, N=2048, hop=512, Hann analysis+synthesis, 48 kHz, as the
browser worklet. Input/output are 8 kHz clips, resampled to the worklet rate.
"""
import numpy as np
from scipy.signal import resample_poly

FS = 48000
N = 2048
H = 512
EPS = 1e-13
STAGES = ('spectral', 'mask', 'multi')
WIN = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N)


def _noise_update(noise, smooth, p):
    """Same PSD tracker as the worklet (no wide-rise, no VAD guidance)."""
    if smooth is None:
        return p, p
    sm = 0.85 * smooth + 0.15 * p
    ratio = sm / max(noise, 1e-12)
    if ratio < 1:
        speed = 0.035
    elif ratio < 1.6:
        speed = 0.014
    elif ratio < 2.5:
        speed = 0.003
    else:
        speed = 0.0003
    return max(1e-12, noise + speed * (sm - noise)), sm


def process(x8, order=('spectral', 'mask', 'multi'), strengths=None,
            enable=None, return_meta=False):
    """Run the chain on an 8 kHz clip; returns 8 kHz output of the same length."""
    strengths = strengths or {'spectral': 0.5, 'mask': 0.25, 'multi': 0.10}
    enable = enable or {'spectral': True, 'mask': True, 'multi': True}
    order = tuple(order)

    x48 = resample_poly(np.asarray(x8, dtype=np.float64), 6, 1)
    n = len(x48)
    pad = np.zeros(n + N + H, dtype=np.float64)
    pad[N // 2: N // 2 + n] = x48
    y = np.zeros_like(pad)
    norm = np.zeros_like(pad)

    state = {}
    for s in STAGES:
        nb = N // 2 + 1
        state[s] = {'noise': None, 'smooth': None, 'gain': np.ones(nb),
                    'p0': np.zeros(nb), 'p1': np.zeros(nb),
                    'cov_re': np.zeros(nb), 'cov_im': np.zeros(nb),
                    'old_re': [np.zeros(nb) for _ in range(4)],
                    'old_im': [np.zeros(nb) for _ in range(4)], 'count': 0}

    for start in range(0, len(pad) - N, H):
        seg = pad[start:start + N] * WIN
        spec = np.fft.rfft(seg)
        re, im = spec.real.copy(), spec.imag.copy()

        for stage in order:
            if stage not in STAGES or not enable.get(stage, False):
                continue
            strength = float(np.clip(strengths.get(stage, 0.0), 0.0, 1.0))
            if not strength:
                continue
            st = state[stage]
            p = re * re + im * im + EPS
            nb = len(p)
            if st['count'] == 0:
                st['noise'] = p.copy()
                st['smooth'] = p.copy()
                st['p0'] = p.copy()
                st['p1'] = p.copy()
            else:
                sm = 0.85 * st['smooth'] + 0.15 * p
                ratio = sm / np.maximum(st['noise'], 1e-12)
                speed = np.where(ratio < 1.0, 0.035,
                                 np.where(ratio < 1.6, 0.014,
                                          np.where(ratio < 2.5, 0.003, 0.0003)))
                st['noise'] = np.maximum(1e-12, st['noise'] + speed * (sm - st['noise']))
                st['smooth'] = sm

            noise = st['noise']

            if stage == 'spectral':
                over = 5 * strength ** 1.5
                floor = 10 ** (-30 * strength / 20)
                g = np.maximum(floor, np.sqrt(np.maximum(0, 1 - over * noise / np.maximum(st['smooth'], 1e-12))))
                st['gain'] = 0.75 * st['gain'] + 0.25 * g
                re, im = re * st['gain'], im * st['gain']
            elif stage == 'mask':
                # 5-bin neighbourhood average of the observed power
                ker = np.ones(5) / 5
                local = np.convolve(p, ker, mode='same')
                db = 10 * np.log10(np.maximum(local, 1e-12) / np.maximum(noise, 1e-12))
                presence = 1 / (1 + np.exp(-np.clip((db - 2) / 2.2, -30, 30)))
                floor = 10 ** (-25 * strength / 20)
                g = 1 - strength * (1 - np.maximum(floor, presence))
                st['gain'] = 0.55 * st['gain'] + 0.45 * g
                re, im = re * st['gain'], im * st['gain']
            else:  # multi
                slot = st['count'] % 4
                a = 0.025
                st['p0'] = (1 - a) * st['p0'] + a * p
                st['p1'] = (1 - a) * st['p1'] + a * (st['old_re'][slot] ** 2 + st['old_im'][slot] ** 2 + EPS)
                if st['count'] >= 4:
                    cr = re * st['old_re'][slot] + im * st['old_im'][slot]
                    ci = im * st['old_re'][slot] - re * st['old_im'][slot]
                    st['cov_re'] = (1 - a) * st['cov_re'] + a * cr
                    st['cov_im'] = (1 - a) * st['cov_im'] + a * ci
                st['old_re'][slot] = re.copy()
                st['old_im'][slot] = im.copy()
                if st['count'] >= 4:
                    P0, P1 = st['p0'], st['p1']
                    cc = st['cov_re'] ** 2 + st['cov_im'] ** 2
                    den = np.maximum(0, P0 * P1 - cc) + 0.08 * np.maximum(P0 * P1, 1e-20)
                    a0 = np.clip((P0 - noise) * P1 - cc, 0, None) / den
                    a0 = np.clip(a0, 0, 1)
                    br = noise * st['cov_re'] / den
                    bi = noise * st['cov_im'] / den
                    cap = np.minimum(1, 0.75 / (np.hypot(br, bi) + 1e-12))
                    br, bi = br * cap, bi * cap
                    fr = a0 * re + br * st['old_re'][slot] - bi * st['old_im'][slot]
                    fi = a0 * im + br * st['old_im'][slot] + bi * st['old_re'][slot]
                    re = (1 - strength) * re + strength * fr
                    im = (1 - strength) * im + strength * fi
            st['count'] += 1

        frame = np.fft.irfft(re + 1j * im, n=N)
        y[start:start + N] += frame * WIN
        norm[start:start + N] += WIN ** 2

    out48 = y / np.maximum(norm, 1e-9)
    out48 = out48[N // 2: N // 2 + n]
    y8 = resample_poly(out48, 1, 6)[:len(x8)].astype(np.float32)
    if return_meta:
        return y8, {'latency_samples_48k': N, 'n': len(x8)}
    return y8
