#!/usr/bin/env python3
"""Mac SSB Speech Lab: offline, local comparison of radio speech denoisers.

Input: WAV recorded from IC-7300 USB AF or audio output (not 12 kHz IF).
Conventional DSP only; RNNoise and DPDFNet-2 are provided through the live streaming interface.

Algorithms are experimental. Persistence-based spectral notches are NOT a
full comb-pattern tracker and should be checked for speech-harmonic damage.
"""
from __future__ import annotations

import argparse
import html
import os
from pathlib import Path
import sys
import warnings

import numpy as np
from scipy import ndimage, signal
import soundfile as sf

PROC_FS = 16000
EPS = 1.0e-12


def to_rate(x: np.ndarray, from_sr: int, to_sr: int) -> np.ndarray:
    if from_sr == to_sr:
        return np.asarray(x, dtype=np.float32)
    from math import gcd
    g = gcd(from_sr, to_sr)
    return signal.resample_poly(x, to_sr // g, from_sr // g).astype(np.float32)


def read_mono(path: Path) -> tuple[np.ndarray, int]:
    info = sf.info(str(path))
    if info.samplerate < 7000:
        raise ValueError("Sample rate below 7 kHz not supported.")
    y, sr = sf.read(str(path), dtype="float32", always_2d=True)
    y = y.mean(axis=1).astype(np.float32)
    if not np.isfinite(y).all():
        raise ValueError("Input has NaN or infinite samples.")
    if np.max(np.abs(y)) < 1.e-8:
        raise ValueError("Input appears silent.")
    return y, sr


def bandpass(x: np.ndarray, sr: int, lo=180, hi=3100, order=4) -> np.ndarray:
    hi = min(hi, 0.44 * sr)
    sos = signal.butter(order, [lo, hi], btype="bandpass", fs=sr, output="sos")
    return signal.sosfiltfilt(sos, x).astype(np.float32)


def time_gate(x: np.ndarray, sr: int, threshold_dbfs: float = -34,
              depth_db: float = 16, hold_ms: float = 80,
              release_ms: float = 140) -> np.ndarray:
    """Short-time RMS-gated attenuation, not time deletion.

    Uses 5 ms RMS windows, 3 dB hysteresis, hold, a 3 ms reopening time,
    and a variable release. Audio duration is preserved. This is a time
    gate/downward expander, NOT speech-activity classification; strong noise
    can open the gate and very weak speech can be attenuated.
    """
    y = np.asarray(x, dtype=np.float32)
    if len(y) == 0 or depth_db <= 0:
        return y.copy()
    step = max(1, round(sr * 0.005))
    n = (len(y)+step-1)//step
    padded = np.pad(y, (0, n*step-len(y))).reshape(n, step)
    rms = np.sqrt(np.mean(padded.astype(np.float64)**2, axis=1)+1e-14)
    threshold = 10**(threshold_dbfs/20)
    close_threshold = threshold*10**(-3/20)
    dt = step/sr
    rise = 1-np.exp(-dt/0.006)
    fall = 1-np.exp(-dt/0.035)
    open_rate = 1-np.exp(-dt/0.003)
    shut_rate = 1-np.exp(-dt/max(0.020,release_ms/1000))
    floor = 10**(-min(80,depth_db)/20)
    env = 0.0
    gain = 1.0
    hold_time = 0.0
    opened = True
    gains = np.empty(n, dtype=np.float32)
    for i, power in enumerate(rms):
        env += (power-env)*(rise if power>env else fall)
        if env >= threshold:
            opened = True
            hold_time = 0.0
        elif opened and env < close_threshold:
            hold_time += dt
            if hold_time >= hold_ms/1000:
                opened = False
        elif opened:
            hold_time = 0.0
        target = 1.0 if opened else floor
        gain += (target-gain)*(open_rate if target>gain else shut_rate)
        gains[i] = gain
    # Interpolate between block decisions to avoid discontinuities/clicks.
    centers = np.arange(n,dtype=np.float64)*step + step/2
    gain_per_sample = np.interp(np.arange(len(y)),centers,gains,left=1.0,right=float(gains[-1]))
    return (y*gain_per_sample).astype(np.float32)


def impulse_blank(x: np.ndarray, sr: int, threshold: float, max_ms: float) -> tuple[np.ndarray, int]:
    """Detect rare brief high-excursion samples; interpolate short events only."""
    if threshold <= 0:
        return x.copy(), 0
    # Robust RMS-like envelope, estimated in 10 ms windows, smoothed over 90 ms.
    block = max(8, round(sr * 0.010))
    nblocks = (len(x) + block - 1) // block
    padded = np.pad(x, (0, nblocks * block - len(x)))
    blocks = np.abs(padded.reshape(-1, block))
    # Median absolute amplitude is robust to isolated spikes.
    typical = np.median(blocks, axis=1).astype(np.float32)
    typical = ndimage.median_filter(typical, size=9, mode="nearest")
    typical = np.maximum(typical, 1e-5)
    ref = np.repeat(typical, block)[:len(x)]
    candidates = np.abs(x) > threshold * ref
    # Join a few samples of impulse ringing.
    candidates = ndimage.binary_dilation(candidates, iterations=max(1, round(sr * 0.00015)))
    labels, n = ndimage.label(candidates)
    out = x.copy()
    changed = 0
    max_len = max(1, round(sr * max_ms / 1000))
    for segment in ndimage.find_objects(labels):
        if segment is None:
            continue
        start, stop = segment[0].start, segment[0].stop
        if stop - start > max_len:
            continue
        a = max(1, start - 2)
        b = min(len(x) - 2, stop + 1)
        if b - a > max_len + 5:
            continue
        out[a:b+1] = np.interp(np.arange(a, b+1),
                                [a-1, b+1], [out[a-1], out[b+1]])
        changed += 1
    return out, changed


def stft_process(x: np.ndarray, sr: int, notch: float, noise: float,
                 fftsize: int, prominence_db: float, notch_hz: float,
                 max_peaks: int) -> tuple[np.ndarray, dict]:
    """Spectral tone detector + smoothed Wiener-like gain (offline prototype).

    Persistent peaks above a neighbouring-frequency median are candidates.
    This may suppress speech harmonics: conservative thresholds essential.
    """
    hop = 512
    f, t, z = signal.stft(x, fs=sr, window="hann", nperseg=fftsize,
                          noverlap=fftsize-hop, boundary="zeros", padded=True)
    S = z.T  # time x frequency
    P = np.abs(S)**2
    nframes, nbins = P.shape
    stats = {"frames": int(nframes), "notch_frames": 0, "peak_candidates": 0}

    if notch > 0 and max_peaks > 0:
        local = ndimage.median_filter(P, size=(1, 31), mode="nearest")
        ratio_db = 10.0 * np.log10((P + EPS) / (local + EPS))
        persistent = ndimage.median_filter(ratio_db, size=(9, 1), mode="nearest")
        # At least a ~0.29s persistent prominent peak.
        maxima = ndimage.maximum_filter1d(persistent, size=5, axis=1, mode="nearest")
        candidate = (persistent >= prominence_db) & (persistent >= maxima - 1e-6)
        candidate[:, (f < 150) | (f > 3800)] = False
        mask = np.ones_like(P, dtype=np.float32)
        fft_hz = sr / fftsize
        for frame in range(nframes):
            peaks = np.flatnonzero(candidate[frame])
            if peaks.size == 0:
                continue
            if peaks.size > max_peaks:
                peaks = peaks[np.argpartition(persistent[frame, peaks], -max_peaks)[-max_peaks:]]
            stats["notch_frames"] += 1
            stats["peak_candidates"] += int(len(peaks))
            for k in peaks:
                # Infer width from persistence above the local spectral floor.
                # STFT resolution sets a lower bound; overlapping speech harmonics
                # can still be mistaken for interfering lines.
                half = max(3.0, 0.50 * float(persistent[frame, k]))
                ka = k
                kb = k
                while ka > 1 and k - ka < 12 and persistent[frame, ka-1] >= half:
                    ka -= 1
                while kb < nbins-2 and kb-k < 12 and persistent[frame, kb+1] >= half:
                    kb += 1
                measured_width = max(fft_hz * (kb-ka+1), fft_hz)
                effective_width = min(55.0, max(notch_hz, measured_width))
                sigma = max(.7, effective_width / fft_hz / 2.355)
                reach = max(2, round(3.0*sigma))
                left, right = max(0, k-reach), min(nbins, k+reach+1)
                ks = np.arange(left, right)
                dip = np.exp(-0.5 * ((ks-k)/sigma)**2)
                # Confident, strong interference earns more removal; 'notch' is
                # the maximum allowed strength, never an enforced attenuation.
                confidence = np.clip((float(persistent[frame,k])-prominence_db)/12.0, .15, 1.)
                mask[frame, left:right] *= (1.0 - notch*confidence*dip)
        # Avoid rapid interframe coefficient changes.
        mask = ndimage.uniform_filter1d(mask, size=5, axis=0)
        S = S * mask

    if noise > 0:
        P2 = np.abs(S)**2
        local_power = ndimage.uniform_filter1d(P2, size=5, axis=0)
        # For stationary complex Gaussian noise, the STFT power in a single
        # frame is approximately exponentially distributed. Its 20th percentile
        # is only -ln(.8) = 0.223 of the mean power. The earlier version used
        # the raw percentile, grossly underestimating background noise power.
        quantile = 0.20
        noise_psd = np.quantile(P2, quantile, axis=0)[None, :] / (-np.log1p(-quantile))
        # Smooth across neighbouring frequency bins to stabilize estimation.
        noise_psd = ndimage.median_filter(noise_psd, size=(1, 5), mode="nearest")
        # v3.4: a stronger, nonlinear range that is audible at maximum.
        # Preserve a controllable residual floor to avoid full bin gating;
        # 100% permits -30 dB, not guaranteed -30 dB for all signal bins.
        over_subtract = 3.0 * noise ** 1.5
        raw_gain = np.sqrt(np.maximum(0.0, 1.0 - over_subtract * noise_psd/(local_power + EPS)))
        floor = 10.0 ** (-30.0 * noise / 20.0)
        gain = np.maximum(floor, raw_gain)
        gain = ndimage.uniform_filter1d(gain, size=7, axis=0)
        S = S * gain
        stats['mean_spectral_gain'] = round(float(np.mean(gain)), 3)

    _, out = signal.istft(S.T, fs=sr, window="hann", nperseg=fftsize,
                          noverlap=fftsize-hop, input_onesided=True,
                          boundary=True)
    return out[:len(x)].astype(np.float32), stats


def match_level(x: np.ndarray, reference: np.ndarray, gain: float) -> np.ndarray:
    """Match global RMS for fair comparison, apply user gain, avoid clipping."""
    rms_ref = float(np.sqrt(np.mean(np.square(reference.astype(np.float64))) + EPS))
    rms_x = float(np.sqrt(np.mean(np.square(x.astype(np.float64))) + EPS))
    y = x * min(30.0, rms_ref / rms_x) * gain
    peak = float(np.max(np.abs(y)))
    if peak > 0.96:
        y = y * (0.96 / peak)
    return y.astype(np.float32)


def write_audio(file: Path, y: np.ndarray, sr: int) -> None:
    sf.write(str(file), np.clip(y, -1, 1), sr, subtype="PCM_16")


def html_comparator(directory: Path, tracks: list[tuple[str, str]], title: str) -> None:
    options = '\n'.join(f'<option value="{html.escape(fn)}">{html.escape(name)}</option>'
                         for name, fn in tracks)
    labels = ''.join(f'<li><strong>{html.escape(name)}</strong> — {html.escape(fn)}</li>' for name, fn in tracks)
    page = '''<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>SSB Speech Lab</title>
    <style>body{background:#151a21;color:#edf2f5;font:16px system-ui,-apple-system,sans-serif;
    margin:2rem auto;max-width:760px;padding:0 1rem;line-height:1.6}select,button{padding:9px;
    font-size:16px;border-radius:7px;background:#fff;color:#111}audio{width:100%;margin:12px 0}
    aside{color:#b9c5d0}fieldset{border:1px solid #475667;border-radius:10px;padding:1rem}
    </style><h1>SSB Speech Lab — A/B listening</h1>
    <p>Choose another track while playing. The comparison player attempts to preserve
    playback position. Do not infer intelligibility from how quiet the background sounds.</p>
    <fieldset><label>Version <select id="selector">__OPTIONS__</select></label>
    <audio id="player" controls preload="metadata"></audio>
    <button id="toggle">Play / Pause</button></fieldset>
    <p id="status"></p><p>Files:</p><ol>__LABELS__</ol>
    <aside>For genuine intelligibility testing, use different short excerpts per condition,
    randomize order, and transcribe unfamiliar callsigns or words before revealing the reference.</aside>
    <script>
    const s=document.querySelector('#selector'),p=document.querySelector('#player');
    const status=document.querySelector('#status');
    function change(){const oldTime=p.currentTime||0;const wasPlaying=!p.paused;
      p.src=s.value;p.load();p.addEventListener('loadedmetadata',function once(){
      p.removeEventListener('loadedmetadata',once);p.currentTime=Math.min(oldTime,Math.max(0,p.duration-.05));
      if(wasPlaying)p.play().catch(()=>{});},{once:true});status.textContent=s.selectedOptions[0].text;}
    s.addEventListener('change',change); document.querySelector('#toggle').onclick=()=>p.paused?p.play():p.pause();change();
    </script></html>'''.replace('__OPTIONS__', options).replace('__LABELS__', labels)
    (directory / 'compare.html').write_text(page, encoding='utf8')


def main():
    p = argparse.ArgumentParser(description='Compare classical DSP and local AI on recorded SSB audio.')
    p.add_argument('wav', type=Path, help='Mono/stereo WAV recording from radio AF output')
    p.add_argument('--output', type=Path, default=Path('ssb_results'))
    p.add_argument('--blank-threshold', type=float, default=11., help='Impulse magnitude/local median ratio; 0 disables')
    p.add_argument('--blank-max-ms', type=float, default=2.0, help='Largest interpolated event in ms')
    p.add_argument('--notch', type=float, default=0.70, help='Spectral notch strength 0..1')
    p.add_argument('--notch-width', type=float, default=8., help='Approx. FWHM width in Hz')
    p.add_argument('--notch-threshold', type=float, default=14.0, help='Persistence prominence threshold in dB')
    p.add_argument('--max-notches', type=int, default=8, help='Max notch candidates per STFT frame')
    p.add_argument('--nr', type=float, default=0.4, help='Classical spectral suppression 0..1')
    p.add_argument('--fft', type=int, default=4096, choices=[2048,4096,8192])
    p.add_argument('--gain', type=float, default=1.0, help='Audio output gain after level matching')
    args = p.parse_args()
    for field in ('notch','nr'):
        if not 0 <= getattr(args,field) <= 1:
            p.error(f'--{field} must be between 0 and 1')
    if args.gain <= 0 or args.notch_width <= 0 or args.blank_max_ms <= 0:
        p.error('Gain, notch width and blank max milliseconds must be positive')
    if args.max_notches < 0:
        p.error('max-notches must be nonnegative')
    outdir: Path = args.output.expanduser().resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    raw, input_sr = read_mono(args.wav.expanduser())
    print(f'Input: {len(raw)/input_sr:.1f}s, {input_sr} Hz; mono downmix')
    x = to_rate(raw, input_sr, PROC_FS)
    write_audio(outdir/'00_unprocessed.wav', x, PROC_FS)
    blank, count = impulse_blank(x, PROC_FS, args.blank_threshold, args.blank_max_ms)
    print(f'Impulse candidate events interpolated: {count}')
    write_audio(outdir/'01_impulse_blank.wav', match_level(blank, x,args.gain), PROC_FS)
    notched, stats = stft_process(blank, PROC_FS, args.notch, 0, args.fft,
                                args.notch_threshold, args.notch_width,args.max_notches)
    write_audio(outdir/'02_impulse_notch.wav', match_level(notched,x,args.gain), PROC_FS)
    classic, _ = stft_process(blank, PROC_FS, args.notch,args.nr,args.fft,
                               args.notch_threshold,args.notch_width,args.max_notches)
    classic = bandpass(classic, PROC_FS)
    write_audio(outdir/'03_classical_all.wav', match_level(classic,x,args.gain), PROC_FS)
    print('Notch diagnostics:',stats)
    tracks = [('Original (no processing)','00_unprocessed.wav'),
              ('Impulse blanker only','01_impulse_blank.wav'),
              ('Blanker + adaptive peak notches','02_impulse_notch.wav'),
              ('All conventional DSP (blank/notch/noise)','03_classical_all.wav')]
    html_comparator(outdir, tracks, args.wav.name)
    print('Results:',outdir)
    print('Open comparison page:',outdir/'compare.html')


if __name__=='__main__':
    main()
